from __future__ import annotations

import re
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.api.schemas import FieldOut, PackStatusOut, PackSummary, PageOut
from app.core.db import get_db
from app.core.deps import AuthContext, get_auth_context, require_role
from app.core.mongo import transaction
from app.core.store import Store
from app.models.entities import Organization, OrgRole, PackStatus, ROLE_RANK, Trade, TradeStatus, utcnow
from app.services.attestation import attest_hashes
from app.services.discrepancy_memo import build_discrepancy_memo_docx
from app.services.domain_rules import (
    build_doc_matrix,
    get_rule_pack,
    pack_doc_types,
    parse_numeric_value,
    run_trade_discrepancies,
)
from app.core.config import settings
import logging

logger = logging.getLogger("tradedoc.trades")

router = APIRouter()

ALLOWED_DOMAINS = {"electronics", "engineering", "oil", "general"}
ALLOWED_EXTRA_DOCS = {
    "letter_of_credit",
    "commercial_invoice",
    "packing_list",
    "bill_of_lading",
    "certificate_of_origin",
    "insurance",
    "bis_certificate",
    "wpc_eta",
    "test_certificate",
    "qq_certificate",
    "arai_type_approval",
    "other",
}


class TradeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    domain: str = Field(default="electronics")
    notes: str | None = None
    assignee_ids: list[str] = Field(default_factory=list)


class TradeAssign(BaseModel):
    assignee_ids: list[str] = Field(default_factory=list)


class ExtraDocRequest(BaseModel):
    doc_type: str = Field(min_length=1, max_length=64)
    label: str | None = Field(default=None, max_length=120)
    # shared = one file for both sides; dual = separate seller + buyer uploads
    upload_mode: str = Field(default="dual")


class DocMatrixRow(BaseModel):
    doc_type: str
    label: str
    required: bool = True
    upload_mode: str = "dual"
    seller: bool = False
    buyer: bool = False
    seller_pack_id: str | None = None
    buyer_pack_id: str | None = None
    comparison_status: str | None = None
    comparison_summary: str | None = None


class DiscrepancyAcknowledge(BaseModel):
    party: str = "buyer"  # "buyer" | "seller" | "both"
    action: str = "acknowledge"  # "acknowledge" | "reject" | "reset" | "unacknowledge"
    note: str | None = None


class DiscrepancyBulkAcknowledge(BaseModel):
    party: str = "buyer"  # "buyer" | "seller" | "both"
    action: str = "acknowledge"  # "acknowledge" | "reject" | "reset" | "unacknowledge"
    only_hard: bool = True
    note: str | None = None


class CounterpartyInvite(BaseModel):
    recipient_email: str = Field(min_length=3, max_length=255)
    recipient_bic: str | None = Field(default=None, max_length=64)
    target_org_id: str | None = Field(default=None, max_length=64)
    recipient_org_name: str | None = Field(default=None, max_length=255)
    note: str | None = None


class IncomingTradeInviteOut(BaseModel):
    trade_id: str
    trade_name: str
    domain: str
    deal_id: str | None = None
    issuing_bank_name: str | None = None
    issuing_bank_bic: str | None = None
    issuing_bank_org_id: str
    target_advising_bank_bic: str | None = None
    target_advising_bank_name: str | None = None
    notes: str | None = None
    dispatched_at: datetime | None = None


class JoinTradeByInvite(BaseModel):
    token: str = Field(min_length=8)


class BankApprovalRequest(BaseModel):
    party: str | None = None  # "buyer" | "seller" | None
    note: str | None = None


class TradeOut(BaseModel):
    id: str
    name: str
    status: str
    domain: str = "electronics"
    organization_id: str
    created_by_user_id: str
    created_by_name: str | None = None
    created_by_email: str | None = None
    assignee_ids: list[str]
    notes: str | None = None
    deal_id: str | None = None
    extra_required_docs: list[str] = Field(default_factory=list)
    extra_doc_rows: list[dict] = Field(default_factory=list)
    removed_doc_types: list[str] = Field(default_factory=list)
    pack_count: int = 0
    discrepancy_count: int = 0
    progress_stage: str | None = None
    progress_current: int = 0
    progress_total: int = 0
    progress_message: str | None = None
    advising_bank_org_id: str | None = None
    advising_bank_name: str | None = None
    counterparty_invite_token: str | None = None
    counterparty_invite_email: str | None = None
    counterparty_joined_at: datetime | None = None
    target_advising_bank_bic: str | None = None
    target_advising_bank_org_id: str | None = None
    target_advising_bank_name: str | None = None
    issuing_bank_name: str | None = None
    issuing_bank_bic: str | None = None
    buyer_approved_by_user_id: str | None = None
    buyer_approved_at: datetime | None = None
    seller_approved_by_user_id: str | None = None
    seller_approved_at: datetime | None = None
    custom_tolerances: dict = Field(default_factory=dict)
    user_bank_party: str = "buyer"
    created_at: datetime | None = None
    updated_at: datetime | None = None


class TradeUpdate(BaseModel):
    name: str | None = None
    notes: str | None = None
    custom_tolerances: dict | None = None


class TradeDetail(TradeOut):
    packs: list[PackSummary] = Field(default_factory=list)
    doc_types_present: list[str] = Field(default_factory=list)
    doc_checklist: dict[str, bool] = Field(default_factory=dict)
    doc_matrix: list[DocMatrixRow] = Field(default_factory=list)
    discrepancies: list[dict] = Field(default_factory=list)
    rule_pack: dict = Field(default_factory=dict)


def _user_sees_all_trades(ctx: AuthContext) -> bool:
    rbac = ctx.membership.organization.rbac if ctx.membership.organization else None
    if ctx.role in {OrgRole.owner, OrgRole.admin}:
        return bool(rbac.admin_sees_all_trades) if rbac else True
    if rbac and rbac.employee_trade_visibility == "all":
        return True
    return False


def _can_access_trade(ctx: AuthContext, trade: Trade) -> bool:
    is_issuing = trade.organization_id == ctx.organization_id
    is_advising = bool(trade.advising_bank_org_id and trade.advising_bank_org_id == ctx.organization_id)
    if not (is_issuing or is_advising):
        return False
    if is_advising:
        return True
    if _user_sees_all_trades(ctx):
        return True
    if trade.created_by_user_id == ctx.user.id:
        return True
    return ctx.user.id in (trade.assignee_ids or [])



def _require_trade(store: Store, ctx: AuthContext, trade_id: str) -> Trade:
    trade = store.get_trade(trade_id)
    if not trade or not _can_access_trade(ctx, trade):
        raise HTTPException(404, "Trade not found")
    return trade


def _to_out(
    trade: Trade,
    pack_count: int = 0,
    *,
    created_by_name: str | None = None,
    created_by_email: str | None = None,
    user_bank_party: str = "buyer",
) -> TradeOut:
    return TradeOut(
        id=trade.id,
        name=trade.name,
        status=trade.status.value,
        domain=trade.domain or "electronics",
        organization_id=trade.organization_id,
        created_by_user_id=trade.created_by_user_id,
        created_by_name=created_by_name,
        created_by_email=created_by_email,
        assignee_ids=list(trade.assignee_ids or []),
        notes=trade.notes,
        deal_id=trade.deal_id,
        extra_required_docs=list(trade.extra_required_docs or []),
        extra_doc_rows=list(trade.extra_doc_rows or []),
        removed_doc_types=list(trade.removed_doc_types or []),
        pack_count=pack_count,
        discrepancy_count=len(trade.discrepancies or []),
        progress_stage=trade.progress_stage,
        progress_current=trade.progress_current or 0,
        progress_total=trade.progress_total or 0,
        progress_message=trade.progress_message,
        advising_bank_org_id=trade.advising_bank_org_id,
        advising_bank_name=trade.advising_bank_name,
        counterparty_invite_token=trade.counterparty_invite_token,
        counterparty_invite_email=trade.counterparty_invite_email,
        counterparty_joined_at=trade.counterparty_joined_at,
        target_advising_bank_bic=trade.target_advising_bank_bic,
        target_advising_bank_org_id=trade.target_advising_bank_org_id,
        target_advising_bank_name=trade.target_advising_bank_name,
        issuing_bank_name=trade.issuing_bank_name,
        issuing_bank_bic=trade.issuing_bank_bic,
        buyer_approved_by_user_id=trade.buyer_approved_by_user_id,
        buyer_approved_at=trade.buyer_approved_at,
        seller_approved_by_user_id=trade.seller_approved_by_user_id,
        seller_approved_at=trade.seller_approved_at,
        custom_tolerances=dict(getattr(trade, "custom_tolerances", None) or {}),
        user_bank_party=user_bank_party,
        created_at=trade.created_at,
        updated_at=trade.updated_at,
    )


def _creator_fields(store: Store, user_id: str, cache: dict | None = None) -> tuple[str | None, str | None]:
    if cache is not None and user_id in cache:
        return cache[user_id]
    user = store.get_user(user_id)
    fields = (user.full_name if user else None, user.email if user else None)
    if cache is not None:
        cache[user_id] = fields
    return fields


def _trade_out(
    store: Store,
    trade: Trade,
    pack_count: int = 0,
    cache: dict | None = None,
    user_bank_party: str = "buyer",
) -> TradeOut:
    name, email = _creator_fields(store, trade.created_by_user_id, cache)
    return _to_out(trade, pack_count=pack_count, created_by_name=name, created_by_email=email, user_bank_party=user_bank_party)


def _trade_detail(store: Store, ctx: AuthContext, trade: Trade, packs: list | None = None) -> TradeDetail:
    packs = packs if packs is not None else store.list_packs_by_trade(ctx.organization_id, trade.id)
    present: list[str] = []
    seen: set[str] = set()
    for pack in packs:
        for label in pack_doc_types(pack):
            if label not in seen:
                seen.add(label)
                present.append(label)
    rule_pack = get_rule_pack(trade.domain)
    matrix = build_doc_matrix(
        trade.domain,
        packs,
        trade.extra_required_docs,
        getattr(trade, "extra_doc_rows", None),
        getattr(trade, "removed_doc_types", None),
        discrepancies=list(trade.discrepancies or []),
    )
    checklist = {row["doc_type"]: bool(row["seller"] or row["buyer"]) for row in matrix}
    user_party = "seller" if (trade.advising_bank_org_id and trade.advising_bank_org_id == ctx.organization_id) else "buyer"
    return TradeDetail(
        **_trade_out(store, trade, pack_count=len(packs), user_bank_party=user_party).model_dump(),
        packs=[_pack_summary(p) for p in packs],
        doc_types_present=present,
        doc_checklist=checklist,
        doc_matrix=[DocMatrixRow(**row) for row in matrix],
        discrepancies=list(trade.discrepancies or []),
        rule_pack=rule_pack,
    )


def _pack_summary(pack) -> PackSummary:
    return PackSummary(
        id=pack.id,
        domain=pack.domain,
        filename=pack.filename,
        sha256=pack.sha256,
        status=PackStatusOut(pack.status.value),
        page_count=pack.page_count,
        created_at=pack.created_at,
        attestation_tx=pack.attestation_tx,
        attestation_explorer_url=getattr(pack, "attestation_explorer_url", None),
        declared_doc_type=getattr(pack, "declared_doc_type", None) or "auto",
        detected_doc_type=getattr(pack, "detected_doc_type", None),
        doc_type_mismatch=bool(getattr(pack, "doc_type_mismatch", False)),
        party=getattr(pack, "party", None) or "single",
        deal_id=getattr(pack, "deal_id", None),
        trade_id=getattr(pack, "trade_id", None),
        is_clubbed=bool(getattr(pack, "is_clubbed", False)),
        detected_doc_types=list(getattr(pack, "detected_doc_types", None) or []),
        parent_pack_id=getattr(pack, "parent_pack_id", None),
        progress_stage=pack.progress_stage,
        progress_current=pack.progress_current or 0,
        progress_total=pack.progress_total or 0,
        progress_message=pack.progress_message,
    )


@router.get("", response_model=list[TradeOut])
def list_trades(
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    trades = store.list_trades_visible(
        organization_id=ctx.organization_id,
        user_id=ctx.user.id,
        see_all=_user_sees_all_trades(ctx),
    )
    # Pack counts in one aggregation-friendly pass (projection query per trade is OK for MVP volumes).
    out: list[TradeOut] = []
    creators: dict = {}
    for trade in trades:
        packs = store.list_packs_by_trade(ctx.organization_id, trade.id)
        user_party = "seller" if (trade.advising_bank_org_id and trade.advising_bank_org_id == ctx.organization_id) else "buyer"
        out.append(_trade_out(store, trade, pack_count=len(packs), cache=creators, user_bank_party=user_party))
    return out


@router.post("", response_model=TradeOut, status_code=201)
def create_trade(
    body: TradeCreate,
    ctx: AuthContext = Depends(require_role(OrgRole.operator)),
    store: Store = Depends(get_db),
):
    domain = (body.domain or "electronics").strip().lower()
    if domain not in ALLOWED_DOMAINS:
        raise HTTPException(400, f"domain must be one of {sorted(ALLOWED_DOMAINS)}")
    assignees = list(dict.fromkeys(body.assignee_ids or []))
    if ctx.user.id not in assignees:
        assignees.insert(0, ctx.user.id)
    trade = Trade(
        name=body.name.strip(),
        organization_id=ctx.organization_id,
        created_by_user_id=ctx.user.id,
        assignee_ids=assignees,
        notes=(body.notes or None),
        domain=domain,
        status=TradeStatus.draft,
        progress_message="Trade created — upload documents",
    )
    with transaction():
        store.insert_trade(trade)
        store.add_audit(
            action="trade_create",
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"name": trade.name},
        )
    return _trade_out(store, trade, pack_count=0)


@router.get("/incoming-invites", response_model=list[IncomingTradeInviteOut])
def list_incoming_invites(
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    """Pending bilateral trade invitations dispatched to the caller's bank organization."""
    org = store.get_organization(ctx.organization_id)
    if not org:
        return []
    trades = store.list_incoming_trade_invites(organization=org, user_email=ctx.user.email)
    return [
        IncomingTradeInviteOut(
            trade_id=t.id,
            trade_name=t.name,
            domain=t.domain,
            deal_id=t.deal_id,
            issuing_bank_name=t.issuing_bank_name,
            issuing_bank_bic=t.issuing_bank_bic,
            issuing_bank_org_id=t.organization_id,
            target_advising_bank_bic=t.target_advising_bank_bic,
            target_advising_bank_name=t.target_advising_bank_name,
            notes=t.notes,
            dispatched_at=t.updated_at,
        )
        for t in trades
    ]


@router.get("/{trade_id}", response_model=TradeDetail)
def get_trade(
    trade_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    trade = _require_trade(store, ctx, trade_id)
    return _trade_detail(store, ctx, trade)


@router.post("/{trade_id}/docs", response_model=TradeDetail)
def add_extra_doc(
    trade_id: str,
    body: ExtraDocRequest,
    ctx: AuthContext = Depends(require_role(OrgRole.operator)),
    store: Store = Depends(get_db),
):
    """Add a custom checklist row (beyond the domain rule pack)."""
    trade = _require_trade(store, ctx, trade_id)
    key = body.doc_type.strip().lower().replace(" ", "_")
    # Allow known types or a custom slug (letters, numbers, underscore).
    if key not in ALLOWED_EXTRA_DOCS and not re.fullmatch(r"[a-z][a-z0-9_]{1,63}", key):
        raise HTTPException(
            400,
            "doc_type must be a known type or a custom name like 'inspection_report'",
        )
    mode = (body.upload_mode or "dual").strip().lower()
    if mode not in {"shared", "dual"}:
        raise HTTPException(400, "upload_mode must be 'shared' or 'dual'")
    label = (body.label or key.replace("_", " ")).strip()
    rule = get_rule_pack(trade.domain)
    rows = list(trade.extra_doc_rows or [])
    extras = list(trade.extra_required_docs or [])
    already = {r.get("doc_type") for r in rows} | set(extras) | set(rule["required_docs"]) | {
        "letter_of_credit"
    }
    if key in already:
        # Update mode/label if row already exists in extras
        for row in rows:
            if row.get("doc_type") == key:
                row["upload_mode"] = mode
                row["label"] = label
                break
        else:
            return _trade_detail(store, ctx, trade)
    else:
        rows.append({"doc_type": key, "label": label, "upload_mode": mode})
        if key not in extras:
            extras.append(key)
    trade.extra_doc_rows = rows
    trade.extra_required_docs = extras
    with transaction():
        store.save_trade(trade)
        store.add_audit(
            action="trade_add_doc_type",
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"doc_type": key, "label": label, "upload_mode": mode},
        )
    return _trade_detail(store, ctx, trade)


@router.delete("/{trade_id}/docs/{doc_type}", response_model=TradeDetail)
def remove_doc_row(
    trade_id: str,
    doc_type: str,
    ctx: AuthContext = Depends(require_role(OrgRole.operator)),
    store: Store = Depends(get_db),
):
    """Remove a checklist row (flexible). Does not delete uploaded packs by itself."""
    trade = _require_trade(store, ctx, trade_id)
    key = doc_type.strip().lower().replace(" ", "_")
    rows = [r for r in (trade.extra_doc_rows or []) if r.get("doc_type") != key]
    extras = [e for e in (trade.extra_required_docs or []) if e != key]
    removed = list(trade.removed_doc_types or [])
    if key not in removed:
        removed.append(key)
    trade.extra_doc_rows = rows
    trade.extra_required_docs = extras
    trade.removed_doc_types = removed
    with transaction():
        store.save_trade(trade)
        store.add_audit(
            action="trade_remove_doc_type",
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"doc_type": key},
        )
    return _trade_detail(store, ctx, trade)


@router.delete("/{trade_id}")
def delete_trade(
    trade_id: str,
    ctx: AuthContext = Depends(require_role(OrgRole.operator)),
    store: Store = Depends(get_db),
):
    """Delete a trade and all packs attached to it."""
    trade = _require_trade(store, ctx, trade_id)
    is_admin = ROLE_RANK[ctx.role] >= ROLE_RANK[OrgRole.admin]
    if trade.created_by_user_id != ctx.user.id and not is_admin:
        raise HTTPException(403, "Only the creator or an admin can delete this trade")
    with transaction():
        pack_ids = store.delete_trade(trade.id, ctx.organization_id)
        store.add_audit(
            action="trade_delete",
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"name": trade.name, "pack_ids": pack_ids},
        )
    return {"ok": True, "deleted_pack_count": len(pack_ids)}


@router.get("/{trade_id}/rule-pack")
def trade_rule_pack(
    trade_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    trade = _require_trade(store, ctx, trade_id)
    return get_rule_pack(trade.domain)


@router.post("/{trade_id}/run-discrepancy", response_model=TradeDetail)
def run_discrepancy(
    trade_id: str,
    ctx: AuthContext = Depends(require_role(OrgRole.operator)),
    store: Store = Depends(get_db),
):
    trade = _require_trade(store, ctx, trade_id)
    packs = store.list_packs_by_trade(ctx.organization_id, trade.id)
    if not packs:
        raise HTTPException(400, "Upload and OCR at least one document before running checks")

    # LC-Driven Checklist Auto-Population (P2-B):
    # If a Letter of Credit has been uploaded, inspect Article 46A / documents_required text
    # and automatically add referenced required document types to the trade checklist!
    lc_packs = [p for p in packs if (p.declared_doc_type or "").lower() == "letter_of_credit" or (p.detected_doc_type or "").lower() == "letter_of_credit"]
    for lc in lc_packs:
        doc_req_text = ""
        for f in lc.fields:
            if f.key in {"documents_required", "lc_documents_required", "clauses_46a", "special_conditions"} and f.value:
                doc_req_text += " " + str(f.value)
        for page in lc.pages:
            if getattr(page, "ocr_text", None):
                doc_req_text += " " + page.ocr_text
        doc_req_lower = doc_req_text.lower()

        candidate_map = {
            "commercial_invoice": ["commercial invoice", "invoice"],
            "packing_list": ["packing list"],
            "bill_of_lading": ["bill of lading", "ocean bill", "b/l"],
            "certificate_of_origin": ["certificate of origin", "origin certificate"],
            "insurance": ["insurance policy", "insurance certificate"],
            "bis_certificate": ["bis certificate", "bis crs"],
            "wpc_eta": ["wpc", "eta certificate"],
            "test_certificate": ["test certificate", "conformity certificate", "analysis report"],
            "qq_certificate": ["quality and quantity", "q&q", "dip test"],
            "arai_type_approval": ["arai"],
        }
        for dtype, keywords in candidate_map.items():
            if any(kw in doc_req_lower for kw in keywords):
                if dtype not in (trade.extra_required_docs or []):
                    trade.extra_required_docs.append(dtype)

    findings = run_trade_discrepancies(
        trade.domain, packs, custom_tolerances=getattr(trade, "custom_tolerances", None)
    )
    trade.discrepancies = findings
    trade.progress_message = f"Discrepancy check complete — {len(findings)} finding(s)"
    if findings:
        trade.status = TradeStatus.needs_review
    with transaction():
        store.save_trade(trade)
        store.add_audit(
            action="trade_discrepancy_run",
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"count": len(findings), "domain": trade.domain},
        )
    return _trade_detail(store, ctx, trade, packs)


@router.post("/{trade_id}/bilateral-compare", response_model=TradeDetail)
def bilateral_compare_trade(
    trade_id: str,
    ctx: AuthContext = Depends(require_role(OrgRole.operator)),
    store: Store = Depends(get_db),
):
    """Run bilateral field and tolerance comparisons for all dual-presented document types (P-Bilateral)."""
    trade = _require_trade(store, ctx, trade_id)
    packs = store.list_packs_by_trade(ctx.organization_id, trade.id)

    findings = run_trade_discrepancies(
        trade.domain, packs, custom_tolerances=getattr(trade, "custom_tolerances", None)
    )
    trade.discrepancies = findings
    bilateral_count = sum(
        1 for f in findings if f.get("code") in {"BILATERAL_MATCH", "TOLERANCE_FLAG", "HARD_MISMATCH", "SUSPICIOUS_CHANGE"}
    )
    trade.progress_message = f"Bilateral compare complete — {bilateral_count} bilateral finding(s)"
    if any(f.get("code") in {"HARD_MISMATCH", "TOLERANCE_FLAG", "SUSPICIOUS_CHANGE"} for f in findings):
        trade.status = TradeStatus.needs_review

    with transaction():
        store.save_trade(trade)
        store.add_audit(
            action="trade_bilateral_compare",
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"bilateral_findings_count": bilateral_count, "total_findings": len(findings)},
        )
    return _trade_detail(store, ctx, trade, packs)


@router.patch("/{trade_id}", response_model=TradeDetail)
def update_trade(
    trade_id: str,
    body: TradeUpdate,
    ctx: AuthContext = Depends(require_role(OrgRole.operator)),
    store: Store = Depends(get_db),
):
    """Update trade parameters including custom tolerance configuration."""
    trade = _require_trade(store, ctx, trade_id)
    if body.name is not None and body.name.strip():
        trade.name = body.name.strip()
    if body.notes is not None:
        trade.notes = body.notes.strip()
    if body.custom_tolerances is not None:
        trade.custom_tolerances = body.custom_tolerances

    with transaction():
        store.save_trade(trade)
        store.add_audit(
            action="trade_update",
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"custom_tolerances": bool(body.custom_tolerances)},
        )
    packs = store.list_packs_by_trade(ctx.organization_id, trade.id)
    return _trade_detail(store, ctx, trade, packs)


@router.post("/{trade_id}/invite-seller-bank")
def invite_seller_bank(
    trade_id: str,
    body: CounterpartyInvite,
    ctx: AuthContext = Depends(require_role(OrgRole.admin)),
    store: Store = Depends(get_db),
):
    """Issuing Bank invites the Seller's Bank to join the trade (P1-A)."""
    trade = _require_trade(store, ctx, trade_id)
    if trade.organization_id != ctx.organization_id:
        raise HTTPException(403, "Only the Issuing Bank (trade creator) can invite the counterparty bank")

    issuing_org = store.get_organization(ctx.organization_id)
    if issuing_org:
        trade.issuing_bank_name = issuing_org.name
        trade.issuing_bank_bic = issuing_org.swift_bic or issuing_org.bank_code

    # Targeted Bank Resolution:
    target_org: Organization | None = None
    if body.target_org_id:
        target_org = store.get_organization(body.target_org_id)
    elif body.recipient_bic:
        target_org = store.get_organization_by_bic_or_code(body.recipient_bic)

    if target_org:
        if target_org.id == ctx.organization_id:
            raise HTTPException(400, "Cannot invite your own bank organization as counterparty")
        trade.target_advising_bank_org_id = target_org.id
        trade.target_advising_bank_bic = target_org.swift_bic or target_org.bank_code or (body.recipient_bic.strip().upper() if body.recipient_bic else None)
        trade.target_advising_bank_name = target_org.name
    else:
        trade.target_advising_bank_org_id = None
        trade.target_advising_bank_bic = body.recipient_bic.strip().upper() if body.recipient_bic else None
        trade.target_advising_bank_name = body.recipient_org_name.strip() if body.recipient_org_name else None

    if body.note:
        trade.notes = body.note.strip()

    invite_token = secrets.token_urlsafe(24)
    trade.counterparty_invite_token = invite_token
    trade.counterparty_invite_email = body.recipient_email.strip().lower()
    if body.recipient_org_name and not trade.advising_bank_name:
        trade.advising_bank_name = body.recipient_org_name.strip()

    with transaction():
        store.save_trade(trade)
        store.add_audit(
            action="counterparty_bank_invited",
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={
                "email": body.recipient_email,
                "target_org_id": trade.target_advising_bank_org_id,
                "target_bic": trade.target_advising_bank_bic,
                "target_org_name": trade.target_advising_bank_name,
            },
        )

    try:
        from app.core.email import send_bilateral_trade_invite_email
        full_invite_url = f"{settings.app_public_url.rstrip('/')}/trades/join?token={invite_token}"
        send_bilateral_trade_invite_email(
            to=body.recipient_email.strip(),
            trade_name=trade.name,
            issuing_bank_name=trade.issuing_bank_name or "Issuing Bank",
            issuing_bank_bic=trade.issuing_bank_bic,
            target_bank_name=trade.target_advising_bank_name,
            target_bank_bic=trade.target_advising_bank_bic,
            invite_url=full_invite_url,
            note=body.note,
        )
    except Exception as ex:
        logger.warning("Failed to dispatch bilateral trade invite email: %s", ex)

    target_display = trade.target_advising_bank_name or body.recipient_email
    bic_display = f" (BIC: {trade.target_advising_bank_bic})" if trade.target_advising_bank_bic else ""
    return {
        "ok": True,
        "trade_id": trade.id,
        "target_bank_bic": trade.target_advising_bank_bic,
        "target_bank_name": trade.target_advising_bank_name,
        "invite_token": invite_token,
        "invite_url": f"/trades/join?token={invite_token}",
        "message": f"Counterparty invite dispatched to {target_display}{bic_display} inside TradeDoc.",
    }


@router.post("/{trade_id}/accept-invite", response_model=TradeDetail)
def accept_trade_invite(
    trade_id: str,
    ctx: AuthContext = Depends(require_role(OrgRole.operator)),
    store: Store = Depends(get_db),
):
    """Target counterparty bank accepts bilateral trade invitation in-app."""
    trade = store.get_trade(trade_id)
    if not trade:
        raise HTTPException(404, "Trade not found")
    if trade.organization_id == ctx.organization_id:
        raise HTTPException(400, "Cannot join as counterparty bank of your own organization")

    if trade.advising_bank_org_id:
        if trade.advising_bank_org_id == ctx.organization_id:
            packs = store.list_packs_by_trade(ctx.organization_id, trade.id)
            return _trade_detail(store, ctx, trade, packs)
        raise HTTPException(409, "Trade already has a designated advising bank")

    user_org = store.get_organization(ctx.organization_id)
    if trade.target_advising_bank_org_id and trade.target_advising_bank_org_id != ctx.organization_id:
        raise HTTPException(
            403,
            f"Security Violation: This bilateral trade invitation is strictly restricted to {trade.target_advising_bank_name or 'the designated target bank'}.",
        )

    if trade.target_advising_bank_bic:
        user_bics = {b.upper() for b in [user_org.swift_bic, user_org.bank_code] if b} if user_org else set()
        if user_bics and trade.target_advising_bank_bic.upper() not in user_bics:
            raise HTTPException(
                403,
                f"Security Violation: This trade is restricted to Bank with SWIFT BIC / Code '{trade.target_advising_bank_bic}'. Your bank identifier is '{user_org.swift_bic or user_org.bank_code or 'Unregistered'}'.",
            )

    trade.advising_bank_org_id = ctx.organization_id
    if user_org and user_org.name:
        trade.advising_bank_name = user_org.name
    trade.counterparty_joined_at = utcnow()
    trade.counterparty_invite_token = None

    with transaction():
        store.save_trade(trade)
        store.add_audit(
            action="counterparty_bank_accepted_in_app",
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"bank_org_id": ctx.organization_id},
        )

    packs = store.list_packs_by_trade(ctx.organization_id, trade.id)
    return _trade_detail(store, ctx, trade, packs)


@router.post("/join-by-invite", response_model=TradeDetail)
def join_trade_by_invite(
    body: JoinTradeByInvite,
    ctx: AuthContext = Depends(require_role(OrgRole.operator)),
    store: Store = Depends(get_db),
):
    """Advising Bank redeems invitation token and joins the trade workspace (P1-A)."""
    token = body.token.strip()
    trade = store.get_trade_by_invite(token)
    if not trade:
        raise HTTPException(404, "Invalid or expired trade invite token")

    if trade.organization_id == ctx.organization_id:
        raise HTTPException(400, "Cannot join as counterparty bank of your own organization")

    # Security verification against target binding
    user_org = store.get_organization(ctx.organization_id)
    if trade.target_advising_bank_org_id and trade.target_advising_bank_org_id != ctx.organization_id:
        raise HTTPException(
            403,
            f"Security Violation: This invitation is strictly restricted to {trade.target_advising_bank_name or 'the designated target bank'}.",
        )
    if trade.target_advising_bank_bic:
        user_bics = {b.upper() for b in [user_org.swift_bic, user_org.bank_code] if b} if user_org else set()
        if user_bics and trade.target_advising_bank_bic.upper() not in user_bics:
            raise HTTPException(
                403,
                f"Security Violation: This trade invitation is restricted to Bank with SWIFT BIC / Code '{trade.target_advising_bank_bic}'. Your bank identifier is '{user_org.swift_bic or user_org.bank_code or 'Unregistered'}'.",
            )

    trade.advising_bank_org_id = ctx.organization_id
    if ctx.membership.organization and ctx.membership.organization.name:
        trade.advising_bank_name = ctx.membership.organization.name
    trade.counterparty_joined_at = utcnow()
    trade.counterparty_invite_token = None

    with transaction():
        store.save_trade(trade)
        store.add_audit(
            action="counterparty_bank_joined",
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"bank_org_id": ctx.organization_id},
        )

    packs = store.list_packs_by_trade(ctx.organization_id, trade.id)
    return _trade_detail(store, ctx, trade, packs)


@router.post("/{trade_id}/bank-approve", response_model=TradeDetail)
def bank_approve_trade(
    trade_id: str,
    body: BankApprovalRequest,
    ctx: AuthContext = Depends(require_role(OrgRole.reviewer)),
    store: Store = Depends(get_db),
):
    """Formal bank sign-off by either Buyer's Bank or Seller's Bank (P1-C)."""
    trade = _require_trade(store, ctx, trade_id)
    is_buyer_org = trade.organization_id == ctx.organization_id
    is_seller_org = bool(trade.advising_bank_org_id and trade.advising_bank_org_id == ctx.organization_id)
    is_trade_owner = is_buyer_org or trade.created_by_user_id == ctx.user.id or ctx.role in {OrgRole.owner, OrgRole.admin}

    if not (is_buyer_org or is_seller_org or is_trade_owner):
        raise HTTPException(403, "Not authorized to approve this trade")

    req_party = (body.party or "").strip().lower()
    is_buyer_bank = False
    is_seller_bank = False

    if req_party == "seller":
        is_seller_bank = True
    elif req_party == "buyer":
        is_buyer_bank = True
    elif req_party in {"both", "all"}:
        is_buyer_bank = True
        is_seller_bank = True
    else:
        is_buyer_bank = is_buyer_org
        is_seller_bank = is_seller_org
        if not (is_buyer_bank or is_seller_bank) and is_trade_owner:
            is_buyer_bank = True

    now = utcnow()
    if is_buyer_bank:
        trade.buyer_approved_by_user_id = ctx.user.id
        trade.buyer_approved_at = now
    if is_seller_bank:
        trade.seller_approved_by_user_id = ctx.user.id
        trade.seller_approved_at = now

    # Bilateral progression (P3-A)
    if trade.buyer_approved_at and (not trade.advising_bank_org_id or trade.seller_approved_at):
        trade.status = TradeStatus.approved
        trade.progress_message = "Mutual approval complete — ready for blockchain attestation"
    elif trade.buyer_approved_at:
        trade.status = TradeStatus.buyer_approved
        trade.progress_message = "Buyer's Bank approved — awaiting Seller's Bank sign-off"
    elif trade.seller_approved_at:
        trade.status = TradeStatus.seller_approved
        trade.progress_message = "Seller's Bank approved — awaiting Buyer's Bank sign-off"

    with transaction():
        store.save_trade(trade)
        store.add_audit(
            action="trade_bank_approved",
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={
                "party": "both" if (is_buyer_bank and is_seller_bank) else "buyer" if is_buyer_bank else "seller",
                "note": body.note,
            },
        )

    packs = store.list_packs_by_trade(ctx.organization_id, trade.id)
    return _trade_detail(store, ctx, trade, packs)


@router.post("/{trade_id}/discrepancies/{discrepancy_id}/acknowledge", response_model=TradeDetail)
def acknowledge_discrepancy(
    trade_id: str,
    discrepancy_id: str,
    body: DiscrepancyAcknowledge,
    ctx: AuthContext = Depends(require_role(OrgRole.reviewer)),
    store: Store = Depends(get_db),
):
    """Acknowledge, reject, or reset a discrepancy finding from the perspective of the buyer bank or seller bank."""
    trade = _require_trade(store, ctx, trade_id)
    findings = list(trade.discrepancies or [])
    found = False
    action = (body.action or "acknowledge").strip().lower()
    is_trade_owner = trade.organization_id == ctx.organization_id or trade.created_by_user_id == ctx.user.id or ctx.role in {OrgRole.owner, OrgRole.admin}
    is_advising_org = bool(trade.advising_bank_org_id and trade.advising_bank_org_id == ctx.organization_id)

    for f in findings:
        if f.get("id") == discrepancy_id:
            found = True
            party = (body.party or "buyer").strip().lower()
            if not (is_trade_owner or is_advising_org):
                raise HTTPException(403, "Not authorized to modify findings on this trade.")

            if action == "acknowledge":
                if party in {"buyer", "both"}:
                    f["acknowledged_by_buyer"] = True
                    f["rejected_by_buyer"] = False
                if party in {"seller", "both"}:
                    f["acknowledged_by_seller"] = True
                    f["rejected_by_seller"] = False
            elif action == "reject":
                if party in {"buyer", "both"}:
                    f["acknowledged_by_buyer"] = False
                    f["rejected_by_buyer"] = True
                if party in {"seller", "both"}:
                    f["acknowledged_by_seller"] = False
                    f["rejected_by_seller"] = True
            elif action in {"unacknowledge", "reset", "undo"}:
                if party in {"buyer", "both"}:
                    f["acknowledged_by_buyer"] = False
                    f["rejected_by_buyer"] = False
                if party in {"seller", "both"}:
                    f["acknowledged_by_seller"] = False
                    f["rejected_by_seller"] = False

            if f.get("rejected_by_buyer") or f.get("rejected_by_seller"):
                f["status"] = "rejected"
            elif f.get("acknowledged_by_buyer") and f.get("acknowledged_by_seller"):
                f["status"] = "acknowledged"
            elif f.get("acknowledged_by_buyer") or f.get("acknowledged_by_seller"):
                f["status"] = "partially_acknowledged"
            else:
                f["status"] = "pending"

            if body.note:
                f["action_note"] = body.note
            break
    if not found:
        raise HTTPException(404, "Discrepancy finding not found")

    trade.discrepancies = findings
    action_type = (
        "discrepancy_rejected" if action == "reject"
        else "discrepancy_reset" if action in {"unacknowledge", "reset", "undo"}
        else "discrepancy_acknowledged"
    )
    with transaction():
        store.save_trade(trade)
        store.add_audit(
            action=action_type,
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"discrepancy_id": discrepancy_id, "party": body.party, "action": action, "note": body.note},
        )
    packs = store.list_packs_by_trade(ctx.organization_id, trade.id)
    return _trade_detail(store, ctx, trade, packs)


@router.post("/{trade_id}/discrepancies/acknowledge-all", response_model=TradeDetail)
def acknowledge_all_discrepancies(
    trade_id: str,
    body: DiscrepancyBulkAcknowledge,
    ctx: AuthContext = Depends(require_role(OrgRole.reviewer)),
    store: Store = Depends(get_db),
):
    """Acknowledge, reject, or reset discrepancy findings in bulk for a given bank party."""
    trade = _require_trade(store, ctx, trade_id)
    findings = list(trade.discrepancies or [])
    action = (body.action or "acknowledge").strip().lower()
    party = (body.party or "buyer").strip().lower()
    is_trade_owner = trade.organization_id == ctx.organization_id or trade.created_by_user_id == ctx.user.id or ctx.role in {OrgRole.owner, OrgRole.admin}
    is_advising_org = bool(trade.advising_bank_org_id and trade.advising_bank_org_id == ctx.organization_id)

    if not (is_trade_owner or is_advising_org):
        raise HTTPException(403, "Not authorized to modify findings on this trade.")

    updated_count = 0
    for f in findings:
        if body.only_hard and f.get("code") != "HARD_MISMATCH":
            continue
        updated_count += 1
        if action == "acknowledge":
            if party in {"buyer", "both"}:
                f["acknowledged_by_buyer"] = True
                f["rejected_by_buyer"] = False
            if party in {"seller", "both"}:
                f["acknowledged_by_seller"] = True
                f["rejected_by_seller"] = False
        elif action == "reject":
            if party in {"buyer", "both"}:
                f["acknowledged_by_buyer"] = False
                f["rejected_by_buyer"] = True
            if party in {"seller", "both"}:
                f["acknowledged_by_seller"] = False
                f["rejected_by_seller"] = True
        elif action in {"unacknowledge", "reset", "undo"}:
            if party in {"buyer", "both"}:
                f["acknowledged_by_buyer"] = False
                f["rejected_by_buyer"] = False
            if party in {"seller", "both"}:
                f["acknowledged_by_seller"] = False
                f["rejected_by_seller"] = False

        if f.get("rejected_by_buyer") or f.get("rejected_by_seller"):
            f["status"] = "rejected"
        elif f.get("acknowledged_by_buyer") and f.get("acknowledged_by_seller"):
            f["status"] = "acknowledged"
        elif f.get("acknowledged_by_buyer") or f.get("acknowledged_by_seller"):
            f["status"] = "partially_acknowledged"
        else:
            f["status"] = "pending"

    trade.discrepancies = findings
    action_type = (
        f"discrepancies_bulk_{action}"
    )
    with transaction():
        store.save_trade(trade)
        store.add_audit(
            action=action_type,
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"party": party, "action": action, "only_hard": body.only_hard, "updated_count": updated_count},
        )
    packs = store.list_packs_by_trade(ctx.organization_id, trade.id)
    return _trade_detail(store, ctx, trade, packs)


@router.post("/{trade_id}/assign", response_model=TradeOut)
def assign_trade(
    trade_id: str,
    body: TradeAssign,
    ctx: AuthContext = Depends(require_role(OrgRole.admin)),
    store: Store = Depends(get_db),
):
    trade = _require_trade(store, ctx, trade_id)
    trade.assignee_ids = list(dict.fromkeys(body.assignee_ids or []))
    with transaction():
        store.save_trade(trade)
        store.add_audit(
            action="trade_assign",
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"assignee_ids": trade.assignee_ids},
        )
    packs = store.list_packs_by_trade(ctx.organization_id, trade.id)
    return _trade_out(store, trade, pack_count=len(packs))


@router.get("/{trade_id}/discrepancy-memo")
def download_discrepancy_memo(
    trade_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    trade = _require_trade(store, ctx, trade_id)
    rule_pack = get_rule_pack(trade.domain)
    findings = list(trade.discrepancies or [])
    try:
        payload = build_discrepancy_memo_docx(
            trade_name=trade.name,
            trade_id=trade.id,
            domain=trade.domain or "electronics",
            findings=findings,
            rule_pack=rule_pack,
        )
    except RuntimeError as exc:
        raise HTTPException(500, str(exc)) from exc
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in trade.name)[:48] or "trade"
    return Response(
        content=payload,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{safe}_discrepancy_memo.docx"'},
    )


@router.post("/{trade_id}/attest", response_model=TradeDetail)
def attest_trade(
    trade_id: str,
    ctx: AuthContext = Depends(require_role(OrgRole.reviewer)),
    store: Store = Depends(get_db),
):
    """Attest every approved pack in the trade on Sepolia, then mark the trade attested."""
    trade = _require_trade(store, ctx, trade_id)
    packs = store.list_packs_by_trade(ctx.organization_id, trade.id)
    if not packs:
        raise HTTPException(400, "No documents in this trade to attest")

    # Hard discrepancy block: both banks must acknowledge hard mismatches exceeding tolerance
    unack_hard = [
        d
        for d in (trade.discrepancies or [])
        if d.get("code") == "HARD_MISMATCH"
        and not (d.get("acknowledged_by_buyer") and d.get("acknowledged_by_seller"))
    ]
    if unack_hard:
        field_names = [str(d.get("field") or d.get("name") or "field") for d in unack_hard]
        fields_str = ", ".join(dict.fromkeys(field_names))
        raise HTTPException(
            400,
            f"Cannot attest: {len(unack_hard)} discrepancy finding(s) [{fields_str}] exceed tolerance and require mutual acknowledgment from both buyer and seller banks.",
        )

    # Mutual sign-off gate (P1-C): If Seller Bank has joined this trade,
    # both Buyer Bank and Seller Bank must formally approve before on-chain attestation!
    if trade.advising_bank_org_id:
        missing_signoffs = []
        if not trade.buyer_approved_at:
            missing_signoffs.append("Buyer's Bank (Issuing Bank)")
        if not trade.seller_approved_at:
            missing_signoffs.append("Seller's Bank (Advising Bank)")
        if missing_signoffs:
            raise HTTPException(
                400,
                f"Mutual sign-off required: Both banks must click 'Sign Off' before on-chain attestation. Pending: {', '.join(missing_signoffs)}.",
            )
    elif not trade.buyer_approved_at:
        raise HTTPException(
            400,
            "Bank sign-off required: Click 'Sign Off as Buyer's Bank' before on-chain attestation.",
        )

    # Auto-promote reviewed/uploaded packs with result_hash to approved upon trade attestation
    for p in packs:
        if p.status in {PackStatus.needs_review, PackStatus.uploaded} and p.result_hash:
            p.status = PackStatus.approved
            store.save_pack(p)

    ready = [p for p in packs if p.status in {PackStatus.approved, PackStatus.attested}]

    if not ready:
        raise HTTPException(400, "Approve at least one pack before trade attestation")
    not_ready = [p for p in packs if p.status not in {PackStatus.approved, PackStatus.attested}]
    if not_ready:
        raise HTTPException(
            400,
            f"{len(not_ready)} pack(s) still need review/approve before trade attestation",
        )


    # Chain calls first (external); then persist DB updates together.
    pending_updates: list[tuple] = []
    attested_ids: list[str] = []
    for pack in ready:
        if pack.status == PackStatus.attested and pack.attestation_tx:
            attested_ids.append(pack.id)
            continue
        if not pack.result_hash:
            raise HTTPException(400, f"Pack {pack.filename} missing result hash — run OCR first")
        if pack.attestation_tx and str(pack.attestation_tx).startswith(("0xmock", "0xfallback")):
            pack.attestation_tx = None
            pack.attestation_explorer_url = None
        result = attest_hashes(pack.id, pack.sha256, pack.result_hash)
        pending_updates.append((pack, result))

    with transaction():
        for pack, result in pending_updates:
            tx_hash = result.get("tx_hash") or pack.attestation_tx or ""
            if result.get("already_on_chain") and not tx_hash:
                tx_hash = pack.attestation_tx or f"onchain:{result.get('record_id', '')[:16]}"
            pack.attestation_tx = tx_hash
            pack.attestation_record_id = result.get("record_id")
            pack.attestation_explorer_url = result.get("explorer_url")
            if not pack.attestation_explorer_url and tx_hash and not str(tx_hash).startswith(
                ("0xmock", "0xfallback", "onchain:")
            ):
                pack.attestation_explorer_url = f"{settings.sepolia_explorer_tx_base}{tx_hash}"
            pack.status = PackStatus.attested
            store.save_pack(pack)
            attested_ids.append(pack.id)

        trade.status = TradeStatus.attested
        trade.progress_message = f"Trade attested — {len(attested_ids)} pack(s) on-chain"
        store.save_trade(trade)
        store.add_audit(
            action="trade_attest",
            entity_type="trade",
            entity_id=trade.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"pack_ids": attested_ids},
        )

    refreshed = store.list_packs_by_trade(ctx.organization_id, trade.id)
    return _trade_detail(store, ctx, trade, refreshed)


class LiveCompareObject(BaseModel):
    field_key: str
    label: str
    category: str
    seller_value: str | None = None
    buyer_value: str | None = None
    seller_doc: str | None = None
    buyer_doc: str | None = None
    status: str  # "match", "tolerance", "mismatch", "seller_only", "buyer_only"
    delta_display: str
    notes: str | None = None
    finding_id: str | None = None
    acknowledged_by_buyer: bool = False
    acknowledged_by_seller: bool = False
    rejected_by_buyer: bool = False
    rejected_by_seller: bool = False


class LiveCompareSummary(BaseModel):
    total_objects: int
    matched_count: int
    tolerance_count: int
    mismatch_count: int
    single_side_count: int
    health_score: int
    seller_pack_count: int
    buyer_pack_count: int
    all_clear: bool


class LiveCompareDocItem(BaseModel):
    id: str
    filename: str
    party: str
    declared_doc_type: str
    detected_doc_type: str | None = None
    status: str
    page_count: int
    sha256: str
    pages: list[PageOut] = Field(default_factory=list)
    fields: list[FieldOut] = Field(default_factory=list)


class LiveCompareResponse(BaseModel):
    trade_id: str
    trade_name: str
    domain: str
    user_bank_party: str
    issuing_bank_name: str | None = None
    issuing_bank_bic: str | None = None
    advising_bank_name: str | None = None
    target_advising_bank_bic: str | None = None
    summary: LiveCompareSummary
    seller_docs: list[LiveCompareDocItem] = Field(default_factory=list)
    buyer_docs: list[LiveCompareDocItem] = Field(default_factory=list)
    objects: list[LiveCompareObject] = Field(default_factory=list)


@router.get("/{trade_id}/live-compare", response_model=LiveCompareResponse)
def get_trade_live_compare(
    trade_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    """Retrieve full bilateral documents and object-by-object live comparison."""
    trade = _require_trade(store, ctx, trade_id)
    user_bank_party = "seller" if trade.advising_bank_org_id and ctx.organization_id == trade.advising_bank_org_id else "buyer"
    packs = store.list_packs_by_trade(ctx.organization_id, trade.id)

    seller_raw = [p for p in packs if p.party == "seller"]
    buyer_raw = [p for p in packs if p.party in {"buyer", "shared"}]

    def _to_doc_item(p) -> LiveCompareDocItem:
        pages = [
            PageOut(
                id=pg.id,
                page_number=pg.page_number,
                doc_type=pg.doc_type.value if hasattr(pg.doc_type, "value") else str(pg.doc_type),
                status=pg.status.value if hasattr(pg.status, "value") else str(pg.status),
                ocr_confidence=pg.ocr_confidence,
                ocr_engine=pg.ocr_engine,
                ocr_text_preview=(pg.ocr_text or "")[:400] if pg.ocr_text else None,
            )
            for pg in (p.pages or [])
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
            for f in (p.fields or [])
        ]
        return LiveCompareDocItem(
            id=p.id,
            filename=p.filename,
            party=p.party or "single",
            declared_doc_type=p.declared_doc_type,
            detected_doc_type=p.detected_doc_type,
            status=p.status.value if hasattr(p.status, "value") else str(p.status),
            page_count=p.page_count or len(pages),
            sha256=p.sha256,
            pages=pages,
            fields=fields,
        )

    seller_docs = [_to_doc_item(p) for p in seller_raw]
    buyer_docs = [_to_doc_item(p) for p in buyer_raw]

    # Map of all seller fields: key -> (value, doc_name, pack_id)
    seller_field_map: dict[str, tuple[str, str, str]] = {}
    for p in seller_raw:
        for f in (p.fields or []):
            if f.key == "line_items" or not f.value:
                continue
            if f.key not in seller_field_map:
                seller_field_map[f.key] = (str(f.value).strip(), p.filename, p.id)

    # Map of all buyer fields: key -> (value, doc_name, pack_id)
    buyer_field_map: dict[str, tuple[str, str, str]] = {}
    for p in buyer_raw:
        for f in (p.fields or []):
            if f.key == "line_items" or not f.value:
                continue
            if f.key not in buyer_field_map:
                buyer_field_map[f.key] = (str(f.value).strip(), p.filename, p.id)

    # Map existing findings from trade.discrepancies by field key
    findings_by_field: dict[str, dict] = {}
    for disc in (trade.discrepancies or []):
        fld = disc.get("field")
        if fld:
            findings_by_field[fld] = disc

    STANDARD_SPECS = [
        ("total_amount", "Total Commercial Amount", "Financial", ["total_amount", "amount", "invoice_amount", "total", "grand_total"]),
        ("currency", "Currency", "Financial", ["currency", "cur"]),
        ("invoice_number", "Invoice Number / Reference", "Parties & Identification", ["invoice_number", "invoice_no", "inv_num", "inv_no"]),
        ("invoice_date", "Invoice Issue Date", "Financial & Dates", ["invoice_date", "date", "issue_date"]),
        ("payment_terms", "Payment Terms / Tenor", "Financial & Terms", ["payment_terms", "tenor", "due_date"]),
        ("buyer_name", "Buyer / Applicant", "Parties & Identification", ["buyer_name", "buyer", "applicant", "consignee"]),
        ("seller_name", "Seller / Beneficiary", "Parties & Identification", ["seller_name", "seller", "beneficiary", "shipper", "exporter"]),
        ("incoterms", "Incoterms / Delivery Terms", "Shipping & Logistics", ["incoterms", "delivery_terms", "terms_of_delivery"]),
        ("port_of_loading", "Port of Loading / Departure", "Shipping & Logistics", ["port_of_loading", "loading_port", "pol"]),
        ("port_of_discharge", "Port of Discharge / Destination", "Shipping & Logistics", ["port_of_discharge", "discharge_port", "pod"]),
        ("bl_number", "Bill of Lading / Transport Doc #", "Shipping & Logistics", ["bill_of_lading_number", "bl_number", "waybill_number", "awb_number"]),
        ("vessel_name", "Vessel / Carrier Name", "Shipping & Logistics", ["vessel_name", "vessel", "carrier"]),
        ("gross_weight", "Gross Weight", "Shipping & Logistics", ["gross_weight", "gross_wt", "total_weight"]),
        ("net_weight", "Net Weight", "Shipping & Logistics", ["net_weight", "net_wt"]),
        ("quantity", "Total Quantity / Packages", "Shipping & Logistics", ["quantity", "total_quantity", "packages", "total_cartons", "units"]),
        ("goods_description", "Goods Description / HS Code", "Quality & Technical", ["goods_description", "description", "hs_code", "part_no"]),
        ("test_certificate_spec", "Technical Purity / Conformity Spec", "Quality & Technical", ["test_certificate_spec", "purity", "specification", "test_result", "tensile"]),
        ("lc_reference", "Letter of Credit (LC) Ref #", "Financial & Identification", ["lc_number", "lc_reference", "lc_ref", "documentary_credit_number"]),
    ]

    objects: list[LiveCompareObject] = []
    processed_keys: set[str] = set()

    for canon_key, label, category, aliases in STANDARD_SPECS:
        s_entry = None
        for a in aliases:
            if a in seller_field_map:
                s_entry = seller_field_map[a]
                processed_keys.add(a)
                break
        b_entry = None
        for a in aliases:
            if a in buyer_field_map:
                b_entry = buyer_field_map[a]
                processed_keys.add(a)
                break

        if not s_entry and not b_entry:
            continue

        s_val = s_entry[0] if s_entry else None
        s_doc = s_entry[1] if s_entry else None
        b_val = b_entry[0] if b_entry else None
        b_doc = b_entry[1] if b_entry else None

        f_disc = findings_by_field.get(canon_key)
        for a in aliases:
            if not f_disc and a in findings_by_field:
                f_disc = findings_by_field[a]

        finding_id = f_disc.get("id") if f_disc else None
        ack_buyer = bool(f_disc.get("acknowledged_by_buyer")) if f_disc else False
        ack_seller = bool(f_disc.get("acknowledged_by_seller")) if f_disc else False
        rej_buyer = bool(f_disc.get("rejected_by_buyer")) if f_disc else False
        rej_seller = bool(f_disc.get("rejected_by_seller")) if f_disc else False

        status = "match"
        delta = "Exact Match (0.00% variance)"
        notes = None

        if s_val and b_val:
            s_norm = s_val.strip().lower()
            b_norm = b_val.strip().lower()
            if s_norm == b_norm:
                status = "match"
                delta = "Exact Match (0.00% difference)"
            else:
                num_s = parse_numeric_value(s_val)
                num_b = parse_numeric_value(b_val)
                if num_s is not None and num_b is not None:
                    diff = abs(num_s - num_b)
                    base = abs(num_b) if abs(num_b) > 0 else (abs(num_s) if abs(num_s) > 0 else 1.0)
                    pct = (diff / base) * 100.0
                    if pct < 0.001 or diff == 0:
                        status = "match"
                        delta = "Exact Match (0.00% difference)"
                    elif pct <= 5.0:
                        status = "tolerance"
                        delta = f"Within tolerance ({pct:.2f}% variance)"
                        notes = f"Variance of {pct:.2f}% is within acceptable trade finance band (±5%)."
                    else:
                        status = "mismatch"
                        delta = f"Variance: {pct:.2f}% (Limit: ±5%)"
                        notes = f"Numerical variance of {pct:.2f}% exceeds acceptable tolerance threshold."
                else:
                    status = "mismatch"
                    delta = "Value mismatch between presentations"
                    notes = f"Seller text '{s_val}' differs from Buyer copy '{b_val}'."
        elif s_val and not b_val:
            status = "seller_only"
            delta = "Present in Seller docs; not specified in Buyer copy"
        elif b_val and not s_val:
            status = "buyer_only"
            delta = "Present in Buyer copy; not specified in Seller presentation"

        if f_disc:
            if f_disc.get("code") in {"HARD_MISMATCH", "SUSPICIOUS_CHANGE"}:
                status = "mismatch"
                if f_disc.get("diff_value"):
                    delta = f_disc["diff_value"]
                notes = f_disc.get("message")
            elif f_disc.get("code") == "TOLERANCE_FLAG":
                status = "tolerance"
                if f_disc.get("diff_value"):
                    delta = f_disc["diff_value"]
                notes = f_disc.get("message")
            elif f_disc.get("code") == "BILATERAL_MATCH":
                status = "match"
                delta = "Exact Match (0.00% variance)"

        objects.append(
            LiveCompareObject(
                field_key=canon_key,
                label=label,
                category=category,
                seller_value=s_val,
                buyer_value=b_val,
                seller_doc=s_doc,
                buyer_doc=b_doc,
                status=status,
                delta_display=delta,
                notes=notes,
                finding_id=finding_id,
                acknowledged_by_buyer=ack_buyer,
                acknowledged_by_seller=ack_seller,
                rejected_by_buyer=rej_buyer,
                rejected_by_seller=rej_seller,
            )
        )

    # Process remaining unmapped fields
    remaining_keys = sorted(
        (set(seller_field_map.keys()) | set(buyer_field_map.keys())) - processed_keys
    )
    for rk in remaining_keys:
        s_entry = seller_field_map.get(rk)
        b_entry = buyer_field_map.get(rk)
        s_val = s_entry[0] if s_entry else None
        s_doc = s_entry[1] if s_entry else None
        b_val = b_entry[0] if b_entry else None
        b_doc = b_entry[1] if b_entry else None

        f_disc = findings_by_field.get(rk)
        finding_id = f_disc.get("id") if f_disc else None
        ack_buyer = bool(f_disc.get("acknowledged_by_buyer")) if f_disc else False
        ack_seller = bool(f_disc.get("acknowledged_by_seller")) if f_disc else False
        rej_buyer = bool(f_disc.get("rejected_by_buyer")) if f_disc else False
        rej_seller = bool(f_disc.get("rejected_by_seller")) if f_disc else False

        status = "match"
        delta = "Exact Match"
        notes = None

        if s_val and b_val:
            if s_val.strip().lower() == b_val.strip().lower():
                status = "match"
                delta = "Exact Match"
            else:
                status = "mismatch"
                delta = "Values differ"
        elif s_val:
            status = "seller_only"
            delta = "Extracted from Seller document"
        else:
            status = "buyer_only"
            delta = "Extracted from Buyer document"

        objects.append(
            LiveCompareObject(
                field_key=rk,
                label=rk.replace("_", " ").title(),
                category="Extracted Document Data",
                seller_value=s_val,
                buyer_value=b_val,
                seller_doc=s_doc,
                buyer_doc=b_doc,
                status=status,
                delta_display=delta,
                notes=notes,
                finding_id=finding_id,
                acknowledged_by_buyer=ack_buyer,
                acknowledged_by_seller=ack_seller,
                rejected_by_buyer=rej_buyer,
                rejected_by_seller=rej_seller,
            )
        )

    matched_cnt = sum(1 for o in objects if o.status == "match")
    tol_cnt = sum(1 for o in objects if o.status == "tolerance")
    mis_cnt = sum(1 for o in objects if o.status == "mismatch")
    single_cnt = sum(1 for o in objects if o.status in {"seller_only", "buyer_only"})
    total_cnt = len(objects)
    health = round(((matched_cnt + 0.8 * tol_cnt) / max(total_cnt, 1)) * 100) if total_cnt > 0 else 100

    summary = LiveCompareSummary(
        total_objects=total_cnt,
        matched_count=matched_cnt,
        tolerance_count=tol_cnt,
        mismatch_count=mis_cnt,
        single_side_count=single_cnt,
        health_score=min(100, max(0, health)),
        seller_pack_count=len(seller_raw),
        buyer_pack_count=len(buyer_raw),
        all_clear=(mis_cnt == 0),
    )

    return LiveCompareResponse(
        trade_id=trade.id,
        trade_name=trade.name,
        domain=trade.domain,
        user_bank_party=user_bank_party,
        issuing_bank_name=trade.issuing_bank_name,
        issuing_bank_bic=trade.issuing_bank_bic,
        advising_bank_name=trade.advising_bank_name,
        target_advising_bank_bic=trade.target_advising_bank_bic,
        summary=summary,
        seller_docs=seller_docs,
        buyer_docs=buyer_docs,
        objects=objects,
    )
