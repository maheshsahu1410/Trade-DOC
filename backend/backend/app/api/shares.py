"""Counterparty pack shares + public attestation verify."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr, Field

from app.core.config import settings
from app.core.db import get_db
from app.core.deps import AuthContext, get_auth_context, get_org_pack, require_role
from app.core.email import send_pack_share_email
from app.core.mongo import transaction
from app.core.security import hash_token, is_expired, new_raw_token
from app.core.store import Store
from app.models.entities import OrgRole, PackShare, PackStatus, utcnow
from app.services.attestation import chain_configured, get_on_chain_record

router = APIRouter()


class ShareCreate(BaseModel):
    recipient_email: EmailStr | None = None
    recipient_org_name: str | None = Field(default=None, max_length=255)
    allow_download: bool = True
    note: str | None = Field(default=None, max_length=500)
    ttl_days: int | None = Field(default=None, ge=1, le=90)


class ShareOut(BaseModel):
    id: str
    pack_id: str
    recipient_email: str | None = None
    recipient_org_name: str | None = None
    allow_download: bool
    note: str | None = None
    expires_at: datetime
    revoked_at: datetime | None = None
    access_count: int = 0
    last_accessed_at: datetime | None = None
    created_at: datetime | None = None
    share_url: str | None = None
    # Only returned once at create time:
    token: str | None = None


def _share_url(raw_token: str) -> str:
    return f"{settings.app_public_url.rstrip('/')}/share/{raw_token}"


def _to_share_out(share: PackShare, *, token: str | None = None) -> ShareOut:
    return ShareOut(
        id=share.id,
        pack_id=share.pack_id,
        recipient_email=share.recipient_email,
        recipient_org_name=share.recipient_org_name,
        allow_download=share.allow_download,
        note=share.note,
        expires_at=share.expires_at,
        revoked_at=share.revoked_at,
        access_count=share.access_count,
        last_accessed_at=share.last_accessed_at,
        created_at=share.created_at,
        share_url=_share_url(token) if token else None,
        token=token,
    )


def _require_active_share(store: Store, raw_token: str) -> PackShare:
    share = store.get_pack_share_by_token_hash(hash_token(raw_token))
    if not share:
        raise HTTPException(404, "Share not found")
    if share.revoked_at:
        raise HTTPException(410, "Share has been revoked")
    if is_expired(share.expires_at):
        raise HTTPException(410, "Share has expired")
    return share


def _touch_share(store: Store, share: PackShare) -> None:
    share.access_count = int(share.access_count or 0) + 1
    share.last_accessed_at = utcnow()
    store.save_pack_share(share)


@router.post("/packs/{pack_id}/shares", response_model=ShareOut, status_code=201)
def create_pack_share(
    pack_id: str,
    body: ShareCreate,
    ctx: AuthContext = Depends(require_role(OrgRole.reviewer)),
    store: Store = Depends(get_db),
):
    pack = get_org_pack(pack_id, ctx, store)
    if pack.status != PackStatus.attested:
        raise HTTPException(400, "Attest the pack on-chain before sharing with a counterparty")
    if not pack.attestation_record_id and not pack.attestation_tx:
        raise HTTPException(400, "Missing attestation record — re-attest before sharing")

    ttl = body.ttl_days or settings.pack_share_ttl_days
    raw = new_raw_token(32)
    share = PackShare(
        pack_id=pack.id,
        organization_id=ctx.organization_id,
        token_hash=hash_token(raw),
        created_by_user_id=ctx.user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=ttl),
        recipient_email=(body.recipient_email or None),
        recipient_org_name=(body.recipient_org_name or None),
        allow_download=bool(body.allow_download),
        note=(body.note or None),
    )
    org = store.get_organization(ctx.organization_id)
    org_name = org.name if org else "TradeDoc organization"
    with transaction():
        store.insert_pack_share(share)
        store.add_audit(
            action="pack_share_create",
            entity_type="pack_share",
            entity_id=share.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={
                "pack_id": pack.id,
                "recipient_email": share.recipient_email,
                "allow_download": share.allow_download,
                "ttl_days": ttl,
            },
        )

    if share.recipient_email:
        send_pack_share_email(
            share.recipient_email,
            org_name=org_name,
            filename=pack.filename,
            share_url=_share_url(raw),
            record_id=pack.attestation_record_id,
            tx_hash=pack.attestation_tx,
            expires_note=f"expires in {ttl} day(s)",
        )
    return _to_share_out(share, token=raw)


@router.get("/packs/{pack_id}/shares", response_model=list[ShareOut])
def list_pack_shares(
    pack_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    get_org_pack(pack_id, ctx, store)
    return [_to_share_out(s) for s in store.list_pack_shares(ctx.organization_id, pack_id)]


@router.post("/packs/{pack_id}/shares/{share_id}/revoke", response_model=ShareOut)
def revoke_pack_share(
    pack_id: str,
    share_id: str,
    ctx: AuthContext = Depends(require_role(OrgRole.reviewer)),
    store: Store = Depends(get_db),
):
    get_org_pack(pack_id, ctx, store)
    share = store.get_pack_share(share_id)
    if not share or share.organization_id != ctx.organization_id or share.pack_id != pack_id:
        raise HTTPException(404, "Share not found")
    share.revoked_at = utcnow()
    with transaction():
        store.save_pack_share(share)
        store.add_audit(
            action="pack_share_revoke",
            entity_type="pack_share",
            entity_id=share.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"pack_id": pack_id},
        )
    return _to_share_out(share)


@router.get("/shares/{token}")
def redeem_share_meta(token: str, store: Store = Depends(get_db)):
    """Public: counterparty opens share link — metadata + hashes, no login required."""
    share = _require_active_share(store, token)
    pack = store.get_pack(share.pack_id)
    if not pack:
        raise HTTPException(404, "Shared pack no longer available")
    org = store.get_organization(share.organization_id)
    _touch_share(store, share)
    store.add_audit(
        action="pack_share_view",
        entity_type="pack_share",
        entity_id=share.id,
        organization_id=share.organization_id,
        actor_user_id=None,
        meta={"pack_id": pack.id},
    )
    return {
        "share_id": share.id,
        "filename": pack.filename,
        "producer_org": org.name if org else None,
        "recipient_org_name": share.recipient_org_name,
        "allow_download": share.allow_download,
        "note": share.note,
        "expires_at": share.expires_at,
        "doc_sha256": pack.sha256,
        "result_hash": pack.result_hash,
        "attestation_record_id": pack.attestation_record_id,
        "attestation_tx": pack.attestation_tx,
        "attestation_explorer_url": pack.attestation_explorer_url,
        "status": pack.status.value if hasattr(pack.status, "value") else str(pack.status),
        "verify_hint": (
            "Upload this PDF on /verify with the record id to confirm Sepolia hashes match, "
            "or use Verify on this page after download."
        ),
    }


@router.get("/shares/{token}/download")
def redeem_share_download(token: str, store: Store = Depends(get_db)):
    share = _require_active_share(store, token)
    if not share.allow_download:
        raise HTTPException(403, "Download is disabled for this share")
    pack = store.get_pack(share.pack_id)
    if not pack or not pack.storage_path:
        raise HTTPException(404, "Shared file not available")
    path = Path(pack.storage_path)
    if not path.exists():
        raise HTTPException(404, "Shared file missing from storage")
    _touch_share(store, share)
    store.add_audit(
        action="pack_share_download",
        entity_type="pack_share",
        entity_id=share.id,
        organization_id=share.organization_id,
        actor_user_id=None,
        meta={"pack_id": pack.id, "filename": pack.filename},
    )
    return FileResponse(
        path,
        filename=pack.filename or "attested_document.pdf",
        media_type="application/pdf",
    )


@router.post("/attestation/verify-file")
async def verify_file_public(
    file: UploadFile = File(...),
    record_id: str | None = Form(None),
    result_hash: str | None = Form(None),
    store: Store = Depends(get_db),
):
    """
    Public Bank-B flow: upload a PDF received offline + optional on-chain record_id.
    Computes SHA-256 and compares to Sepolia (and optionally local pack metadata).
    """
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file")
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(400, f"File exceeds {settings.max_upload_mb}MB")

    doc_hash = hashlib.sha256(data).hexdigest()
    local = store.get_pack_by_sha256(doc_hash)

    on_chain = None
    doc_match = None
    result_match = None
    rid = (record_id or "").strip() or (local.attestation_record_id if local else None)
    rhash = (result_hash or "").strip() or (local.result_hash if local else None)

    if rid and rhash and chain_configured():
        try:
            # get_on_chain_record needs pack_id+result_hash for record id derivation —
            # if caller passes full record_id, look up by reconstructing via stored pack
            # or by using pack.id when local match exists.
            pack_id_for_chain = local.id if local else None
            if pack_id_for_chain:
                on_chain = get_on_chain_record(pack_id_for_chain, rhash)
            else:
                # Direct getRecord by bytes32 of provided record_id
                from app.services.attestation import _web3_contract, to_bytes32

                w3, _account, contract = _web3_contract()
                doc_h, res_h, timestamp, attester, exists = contract.functions.getRecord(
                    to_bytes32(rid)
                ).call()
                on_chain = {
                    "record_id": rid,
                    "exists": bool(exists),
                    "doc_hash": "0x" + doc_h.hex() if isinstance(doc_h, (bytes, bytearray)) else str(doc_h),
                    "result_hash": "0x" + res_h.hex() if isinstance(res_h, (bytes, bytearray)) else str(res_h),
                    "timestamp": int(timestamp),
                    "attester": attester,
                    "contract": settings.attestation_contract_address,
                }
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(502, f"On-chain lookup failed: {exc}") from exc

        if on_chain and on_chain.get("exists"):
            chain_doc = (on_chain.get("doc_hash") or "").replace("0x", "").lower()
            chain_res = (on_chain.get("result_hash") or "").replace("0x", "").lower()
            doc_match = chain_doc == doc_hash.lower()
            if rhash:
                result_match = chain_res == rhash.replace("0x", "").lower()

    return {
        "filename": file.filename,
        "computed_doc_sha256": doc_hash,
        "provided_record_id": rid,
        "provided_result_hash": rhash,
        "local_pack_found": bool(local),
        "local_attestation_tx": local.attestation_tx if local else None,
        "local_attestation_explorer_url": local.attestation_explorer_url if local else None,
        "chain_configured": chain_configured(),
        "on_chain": on_chain,
        "doc_hash_matches_chain": doc_match,
        "result_hash_matches_chain": result_match,
        "integrity_ok": bool(doc_match) if doc_match is not None else None,
        "message": (
            "Document hash matches on-chain attestation"
            if doc_match
            else (
                "Document hash does NOT match on-chain record"
                if doc_match is False
                else (
                    "Provide record_id (and result_hash if known) to verify against Sepolia"
                    if not rid
                    else "Could not complete on-chain verification"
                )
            )
        ),
    }
