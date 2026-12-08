from __future__ import annotations

import shutil
import threading
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.core.security import decode_access_token

from app.api.schemas import (
    AttestResponse,
    CompareField,
    CompareResponse,
    FieldOut,
    PackDetail,
    PackStatusOut,
    PackSummary,
    PageOut,
    ProcessResponse,
)
from app.core.config import settings
from app.core.db import get_db
from app.core.deps import AuthContext, get_auth_context, get_org_pack, require_role
from app.core.mongo import transaction
from app.core.store import Store
from app.models.entities import DocType, DocumentPage, ExtractedField, OrgRole, PackStatus, TradePack, new_id
from app.services.attestation import attest_hashes, get_on_chain_record
from app.services.pipeline import process_pack, sha256_file

router = APIRouter()

_active_jobs: set[str] = set()
_jobs_lock = threading.Lock()

ALLOWED_DOC_TYPES = {d.value for d in DocType} | {"auto"}
ALLOWED_PARTIES = {"single", "seller", "buyer", "shared"}


def _try_begin_job(pack_id: str) -> bool:
    with _jobs_lock:
        if pack_id in _active_jobs:
            return False
        _active_jobs.add(pack_id)
        return True


def _end_job(pack_id: str) -> None:
    with _jobs_lock:
        _active_jobs.discard(pack_id)


def _run_process(pack_id: str) -> None:
    try:
        process_pack(Store(), pack_id)
    finally:
        _end_job(pack_id)


def _to_summary(pack: TradePack) -> PackSummary:
    return PackSummary(
        id=pack.id,
        domain=pack.domain,
        filename=pack.filename,
        sha256=pack.sha256,
        status=PackStatusOut(pack.status.value),
        page_count=pack.page_count,
        created_at=pack.created_at,
        attestation_tx=pack.attestation_tx,
        attestation_explorer_url=pack.attestation_explorer_url,
        declared_doc_type=pack.declared_doc_type or "auto",
        detected_doc_type=pack.detected_doc_type,
        doc_type_mismatch=bool(pack.doc_type_mismatch),
        party=pack.party or "single",
        deal_id=pack.deal_id,
        trade_id=getattr(pack, "trade_id", None),
        is_clubbed=bool(getattr(pack, "is_clubbed", False)),
        detected_doc_types=list(getattr(pack, "detected_doc_types", None) or []),
        parent_pack_id=getattr(pack, "parent_pack_id", None),
        progress_stage=pack.progress_stage,
        progress_current=pack.progress_current or 0,
        progress_total=pack.progress_total or 0,
        progress_message=pack.progress_message,
    )


def _to_detail(pack: TradePack) -> PackDetail:
    pages = [
        PageOut(
            id=p.id,
            page_number=p.page_number,
            doc_type=p.doc_type.value,
            status=p.status.value,
            ocr_confidence=p.ocr_confidence,
            ocr_engine=p.ocr_engine,
            ocr_text_preview=(p.ocr_text or "")[:400] or None,
        )
        for p in sorted(pack.pages, key=lambda x: x.page_number)
    ]
    fields = [
        FieldOut(
            id=f.id,
            key=f.key,
            value=f.value,
            confidence=f.confidence,
            source_model=f.source_model,
            needs_review=f.needs_review,
            page_id=f.page_id,
        )
        for f in pack.fields
    ]
    return PackDetail(
        **_to_summary(pack).model_dump(),
        error_message=pack.error_message,
        result_hash=pack.result_hash,
        attestation_record_id=pack.attestation_record_id,
        approved_by_user_id=getattr(pack, "approved_by_user_id", None),
        created_by_user_id=pack.created_by_user_id,
        pages=pages,
        fields=fields,
    )


def _audit(store: Store, ctx: AuthContext, action: str, pack_id: str, meta: dict | None = None) -> None:
    store.add_audit(
        action=action,
        entity_type="pack",
        entity_id=pack_id,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        meta=meta,
    )


def _field_map(pack: TradePack) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for field in pack.fields:
        if field.key == "line_items":
            continue
        if field.key not in out:
            out[field.key] = field.value
    return out


@router.get("", response_model=list[PackSummary])
def list_packs(
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    return [_to_summary(p) for p in store.list_packs(ctx.organization_id)]


@router.get("/{pack_id}", response_model=PackDetail)
def get_pack(
    pack_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    return _to_detail(get_org_pack(pack_id, ctx, store))


@router.post("", response_model=PackSummary, status_code=201)
async def upload_pack(
    file: UploadFile = File(...),
    domain: str = Form("electronics"),
    declared_doc_type: str = Form("auto"),
    party: str = Form("single"),
    deal_id: str | None = Form(None),
    trade_id: str | None = Form(None),
    is_clubbed: str = Form("false"),
    ctx: AuthContext = Depends(require_role(OrgRole.operator)),
    store: Store = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(400, "Filename required")

    safe_name = Path(file.filename).name
    if not safe_name or safe_name in {".", ".."}:
        raise HTTPException(400, "Invalid filename")

    suffix = Path(safe_name).suffix.lower()
    if suffix not in {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".html", ".htm"}:
        raise HTTPException(400, "Unsupported file type")

    declared = (declared_doc_type or "auto").strip().lower()
    if declared not in ALLOWED_DOC_TYPES:
        raise HTTPException(400, f"Invalid declared_doc_type. Allowed: {sorted(ALLOWED_DOC_TYPES)}")

    party_val = (party or "single").strip().lower()
    if party_val not in ALLOWED_PARTIES:
        raise HTTPException(400, "party must be single, seller, buyer, or shared")

    clubbed = str(is_clubbed or "").strip().lower() in {"1", "true", "yes", "on"}
    if clubbed:
        declared = "auto"

    data = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(400, f"File exceeds {settings.max_upload_mb}MB")

    resolved_deal = deal_id.strip() if deal_id and deal_id.strip() else None
    resolved_trade = trade_id.strip() if trade_id and trade_id.strip() else None
    trade = None
    if resolved_trade:
        trade = store.get_trade(resolved_trade)
        if not trade:
            raise HTTPException(404, "Trade not found")
        is_issuing = trade.organization_id == ctx.organization_id
        is_advising = bool(trade.advising_bank_org_id and trade.advising_bank_org_id == ctx.organization_id)
        if not (is_issuing or is_advising):
            raise HTTPException(403, "Not authorized to upload to this trade")

        # Per-party column access control:
        # Advising bank (seller's bank) is restricted to seller-side presentation cells.
        if is_advising and not is_issuing:
            if party_val not in {"seller"}:
                raise HTTPException(403, "Seller's Bank (advising bank) can only upload into Seller presentation columns.")

        # Once an advising bank is connected, issuing bank (buyer's bank) cannot upload into seller-side cells.
        if is_issuing and trade.advising_bank_org_id:
            if party_val in {"seller"}:
                raise HTTPException(
                    403,
                    "Advising Bank (Seller's Bank) is connected. Only the Advising Bank can present documents on the Seller's behalf."
                )

        if not resolved_deal and trade.deal_id:
            resolved_deal = trade.deal_id
    if party_val in {"seller", "buyer", "shared"} and not resolved_deal:
        resolved_deal = new_id()
    if trade and resolved_deal and not trade.deal_id:
        trade.deal_id = resolved_deal
        store.save_trade(trade)

    pack = TradePack(
        domain=(trade.domain if trade else None) or domain or "electronics",
        filename=safe_name,
        organization_id=ctx.organization_id,
        created_by_user_id=ctx.user.id,
        status=PackStatus.uploaded,
        declared_doc_type=declared,
        party=party_val,
        deal_id=resolved_deal,
        trade_id=resolved_trade,
        is_clubbed=clubbed,
    )
    dest_dir = settings.upload_dir / ctx.organization_id / pack.id
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / safe_name
    if dest.resolve().parent != dest_dir.resolve():
        raise HTTPException(400, "Invalid filename")
    dest.write_bytes(data)

    pack.storage_path = str(dest)
    pack.sha256 = sha256_file(dest)

    # Smart SHA-256 match (P2-A): If file is byte-identical to a counterparty pack in this trade,
    # instantly reuse OCR extraction to eliminate duplicate AI processing costs.
    if trade and pack.sha256:
        sibling_packs = store.list_packs_by_trade(ctx.organization_id, trade.id)
        for sibling in sibling_packs:
            if sibling.id != pack.id and sibling.sha256 == pack.sha256 and sibling.status in {PackStatus.needs_review, PackStatus.approved, PackStatus.attested}:
                pack.pages = [DocumentPage.from_doc(p.to_doc()) for p in sibling.pages]
                pack.fields = [ExtractedField.from_doc(f.to_doc()) for f in sibling.fields]
                pack.page_count = sibling.page_count
                pack.detected_doc_type = sibling.detected_doc_type
                pack.detected_doc_types = list(sibling.detected_doc_types or [])
                pack.result_hash = sibling.result_hash
                pack.status = PackStatus.needs_review
                pack.progress_stage = "completed"
                pack.progress_message = "Instant match with counterparty document (SHA-256 match) — OCR reused"
                break

    try:
        with transaction():
            store.insert_pack(pack)
            _audit(
                store,
                ctx,
                "upload",
                pack.id,
                {
                    "filename": safe_name,
                    "declared_doc_type": declared,
                    "party": party_val,
                    "deal_id": resolved_deal,
                    "trade_id": resolved_trade,
                    "is_clubbed": clubbed,
                },
            )
    except Exception:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise
    return _to_summary(pack)


@router.post("/{pack_id}/process", response_model=ProcessResponse)
def enqueue_process(
    pack_id: str,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(require_role(OrgRole.operator)),
    store: Store = Depends(get_db),
):
    pack = get_org_pack(pack_id, ctx, store)
    if pack.result_hash and pack.pages and pack.status in {PackStatus.needs_review, PackStatus.approved, PackStatus.attested}:
        return ProcessResponse(
            pack_id=pack_id,
            status=PackStatusOut.needs_review,
            message="Smart SHA-256 match: OCR extraction reused from counterparty copy",
        )
    if not _try_begin_job(pack_id):
        raise HTTPException(409, "Pack already processing")

    pack.status = PackStatus.queued
    pack.progress_stage = "queued"
    pack.progress_current = 0
    pack.progress_total = 0
    pack.progress_message = "Queued — waiting to start OCR…"
    pack.error_message = None
    try:
        with transaction():
            store.save_pack(pack)
            _audit(store, ctx, "process_queued", pack.id)
    except Exception:
        _end_job(pack_id)
        raise
    background_tasks.add_task(_run_process, pack_id)
    return ProcessResponse(pack_id=pack_id, status=PackStatusOut.queued, message="OCR pipeline queued")


@router.post("/{pack_id}/process-sync", response_model=PackDetail)
def process_sync(
    pack_id: str,
    ctx: AuthContext = Depends(require_role(OrgRole.operator)),
    store: Store = Depends(get_db),
):
    pack = get_org_pack(pack_id, ctx, store)
    if pack.result_hash and pack.pages and pack.status in {PackStatus.needs_review, PackStatus.approved, PackStatus.attested}:
        return _to_detail(pack)
    if not _try_begin_job(pack_id):
        raise HTTPException(409, "Pack already processing")
    try:
        pack = process_pack(store, pack_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Processing failed: {exc}") from exc
    finally:
        _end_job(pack_id)
    _audit(store, ctx, "process_sync", pack.id)
    return _to_detail(pack)


@router.post("/{pack_id}/approve", response_model=PackDetail)
def approve_pack(
    pack_id: str,
    ctx: AuthContext = Depends(require_role(OrgRole.reviewer)),
    store: Store = Depends(get_db),
):
    pack = get_org_pack(pack_id, ctx, store)
    if pack.status not in {PackStatus.needs_review, PackStatus.approved}:
        raise HTTPException(400, f"Cannot approve from status {pack.status.value}")

    org = store.get_organization(ctx.organization_id)
    rbac = org.rbac if org else None
    if rbac and rbac.require_maker_checker and ctx.role != OrgRole.owner:
        # Owner may self-approve (solo-org / break-glass). Other roles cannot.
        maker_id = pack.created_by_user_id
        if maker_id and maker_id == ctx.user.id:
            raise HTTPException(
                403,
                "Maker–checker: the user who uploaded this pack cannot approve it. "
                "A different reviewer must approve.",
            )

    pack.status = PackStatus.approved
    pack.approved_by_user_id = ctx.user.id
    with transaction():
        store.save_pack(pack)
        _audit(
            store,
            ctx,
            "approve",
            pack.id,
            {"approved_by_user_id": ctx.user.id, "maker_checker": bool(rbac and rbac.require_maker_checker)},
        )
    return _to_detail(pack)


@router.post("/{pack_id}/attest", response_model=AttestResponse)
def attest_pack(
    pack_id: str,
    ctx: AuthContext = Depends(require_role(OrgRole.admin)),
    store: Store = Depends(get_db),
):
    pack = get_org_pack(pack_id, ctx, store)
    if pack.status not in {PackStatus.approved, PackStatus.attested}:
        raise HTTPException(400, "Approve pack before attestation")
    if not pack.result_hash:
        raise HTTPException(400, "Missing result hash — run OCR first")

    # Mock or failed prior receipts must not block a real on-chain attest.
    if pack.attestation_tx and str(pack.attestation_tx).startswith(("0xmock", "0xfallback")):
        pack.attestation_tx = None
        pack.attestation_explorer_url = None

    result = attest_hashes(pack.id, pack.sha256, pack.result_hash)
    tx_hash = result.get("tx_hash") or pack.attestation_tx or ""
    if result.get("already_on_chain") and not tx_hash:
        tx_hash = pack.attestation_tx or f"onchain:{result.get('record_id', '')[:16]}"

    pack.attestation_tx = tx_hash
    pack.attestation_record_id = result.get("record_id")
    pack.attestation_explorer_url = result.get("explorer_url")
    if not pack.attestation_explorer_url and tx_hash and not str(tx_hash).startswith(("0xmock", "0xfallback", "onchain:")):
        pack.attestation_explorer_url = f"{settings.sepolia_explorer_tx_base}{tx_hash}"
    pack.status = PackStatus.attested
    with transaction():
        store.save_pack(pack)
        _audit(
            store,
            ctx,
            "attest",
            pack.id,
            {
                "tx_hash": tx_hash,
                "mocked": bool(result.get("mocked")),
                "already_on_chain": bool(result.get("already_on_chain")),
                "record_id": result.get("record_id"),
            },
        )
    return AttestResponse(
        pack_id=pack.id,
        doc_hash=pack.sha256,
        result_hash=pack.result_hash,
        tx_hash=tx_hash,
        mocked=bool(result.get("mocked")),
        already_on_chain=bool(result.get("already_on_chain")),
        record_id=result.get("record_id"),
        explorer_url=pack.attestation_explorer_url,
    )


@router.get("/{pack_id}/verify-onchain")
def verify_onchain(
    pack_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    pack = get_org_pack(pack_id, ctx, store)
    if not pack.result_hash:
        raise HTTPException(400, "Pack has no result hash yet")
    record = get_on_chain_record(pack.id, pack.result_hash)
    expected_doc = pack.sha256.lower().removeprefix("0x")
    on_doc = str(record["doc_hash"]).lower().removeprefix("0x")
    expected_res = pack.result_hash.lower().removeprefix("0x")
    on_res = str(record["result_hash"]).lower().removeprefix("0x")
    matches = bool(record["exists"] and on_doc == expected_doc and on_res == expected_res)
    return {
        **record,
        "matches_pack": matches,
        "pack_attestation_tx": pack.attestation_tx,
        "explorer_url": pack.attestation_explorer_url,
    }


bearer_optional = HTTPBearer(auto_error=False)


@router.get("/{pack_id}/pages/{page_number}/image")
def get_page_image(
    pack_id: str,
    page_number: int,
    token: str | None = Query(default=None),
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_optional),
    store: Store = Depends(get_db),
):
    """Serve rasterized page PNG image for live document viewing."""
    raw_token = token or (creds.credentials if creds else None)
    if not raw_token:
        raise HTTPException(401, "Not authenticated")
    try:
        payload = decode_access_token(raw_token)
        user_id = payload.get("sub")
        user = store.get_user(user_id) if user_id else None
        if not user or not user.is_active:
            raise HTTPException(401, "User inactive or not found")
        memberships = store.memberships_for_user(user.id)
        if not memberships:
            raise HTTPException(403, "No organization membership")
        caller_org_id = memberships[0].organization_id
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(401, "Invalid token") from exc

    pack = store.get_pack(pack_id)
    if not pack:
        raise HTTPException(404, "Pack not found")

    has_access = False
    if pack.organization_id == caller_org_id:
        has_access = True
    elif getattr(pack, "trade_id", None):
        trade = store.get_trade(pack.trade_id)
        if trade and caller_org_id in (trade.organization_id, trade.advising_bank_org_id):
            has_access = True

    if not has_access:
        raise HTTPException(403, "Access to pack denied")

    page = next((p for p in pack.pages if p.page_number == page_number), None)
    if not page or not page.image_path:
        raise HTTPException(404, "Page image not available")

    img_path = Path(page.image_path)
    if not img_path.is_file():
        raise HTTPException(404, "Page image file not found on disk")

    return FileResponse(
        path=img_path,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get("/{pack_id}/compare", response_model=CompareResponse)
def compare_deal_packs(
    pack_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    pack = get_org_pack(pack_id, ctx, store)
    if not pack.deal_id:
        raise HTTPException(400, "This pack is not part of a seller/buyer deal. Re-upload in compare mode.")

    peers = store.list_packs_by_deal(ctx.organization_id, pack.deal_id)
    seller = next((p for p in peers if p.party == "seller"), None)
    buyer = next((p for p in peers if p.party == "buyer"), None)
    if not seller or not buyer:
        raise HTTPException(400, "Deal needs both a seller PDF and a buyer PDF before compare")

    # Ensure fields are loaded (list_by_deal returns full docs)
    seller_map = _field_map(seller)
    buyer_map = _field_map(buyer)
    keys = sorted(set(seller_map) | set(buyer_map))
    rows: list[CompareField] = []
    matches = 0
    mismatches = 0
    for key in keys:
        left = seller_map.get(key)
        right = buyer_map.get(key)
        same = (left or "").strip().lower() == (right or "").strip().lower() and bool(left or right)
        if same:
            matches += 1
        else:
            mismatches += 1
        rows.append(CompareField(key=key, seller_value=left, buyer_value=right, match=same))

    return CompareResponse(
        deal_id=pack.deal_id,
        seller_pack_id=seller.id,
        buyer_pack_id=buyer.id,
        matches=matches,
        mismatches=mismatches,
        fields=rows,
    )


@router.delete("/{pack_id}", status_code=204)
def delete_pack(
    pack_id: str,
    ctx: AuthContext = Depends(require_role(OrgRole.operator)),
    store: Store = Depends(get_db),
):
    pack = get_org_pack(pack_id, ctx, store)
    with transaction():
        _audit(store, ctx, "delete", pack.id)
        store.delete_pack(pack.id)
    if pack.storage_path:
        _safe_rmtree(Path(pack.storage_path).parent, settings.upload_dir)
    _safe_rmtree(settings.ocr_dir / pack.id, settings.ocr_dir)
    return None


def _safe_rmtree(path: Path, root: Path) -> None:
    """Delete a directory only when it sits inside the expected storage root."""
    try:
        resolved = path.resolve()
        root_resolved = root.resolve()
    except OSError:
        return
    if resolved == root_resolved or root_resolved not in resolved.parents:
        return
    if resolved.exists() and resolved.is_dir():
        shutil.rmtree(resolved, ignore_errors=True)
