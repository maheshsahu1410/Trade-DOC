"""Domain documents stored in MongoDB.

Packs embed their pages and extracted fields because those records are always
read and replaced with the pack. Users, organizations, memberships, auth
tokens, and audit events stay in their own collections so they can be queried
and constrained independently.
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PackStatus(str, enum.Enum):
    uploaded = "uploaded"
    queued = "queued"
    preprocessing = "preprocessing"
    ocr = "ocr"
    extracting = "extracting"
    needs_review = "needs_review"
    approved = "approved"
    attested = "attested"
    failed = "failed"


class PageStatus(str, enum.Enum):
    pending = "pending"
    ocr_done = "ocr_done"
    vision_fallback = "vision_fallback"
    failed = "failed"
    reviewed = "reviewed"


class DocType(str, enum.Enum):
    unknown = "unknown"
    letter_of_credit = "letter_of_credit"
    commercial_invoice = "commercial_invoice"
    packing_list = "packing_list"
    bill_of_lading = "bill_of_lading"
    certificate_of_origin = "certificate_of_origin"
    insurance = "insurance"
    bis_certificate = "bis_certificate"
    wpc_eta = "wpc_eta"
    test_certificate = "test_certificate"
    qq_certificate = "qq_certificate"
    arai_type_approval = "arai_type_approval"
    other = "other"


# Stable order used for clubbed multi-label detection prompts / heuristics.
CLASSIFY_LABELS = (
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
)


class OrgRole(str, enum.Enum):
    owner = "owner"
    admin = "admin"
    reviewer = "reviewer"
    operator = "operator"


ROLE_RANK = {
    OrgRole.operator: 1,
    OrgRole.reviewer: 2,
    OrgRole.admin: 3,
    OrgRole.owner: 4,
}

# Permission levels a custom org role may inherit (owner stays system-only).
CUSTOM_ROLE_BASES = (OrgRole.operator, OrgRole.reviewer, OrgRole.admin)

SYSTEM_ROLE_LABELS = {
    OrgRole.operator: "Operator — upload / process",
    OrgRole.reviewer: "Reviewer — approve",
    OrgRole.admin: "Admin — manage org",
    OrgRole.owner: "Owner",
}

TOKEN_REFRESH = "refresh"
TOKEN_PASSWORD_RESET = "password_reset"
TOKEN_EMAIL_VERIFICATION = "email_verification"


def _as_enum(enum_cls: type[enum.Enum], value, default):
    if isinstance(value, enum_cls):
        return value
    if value is None:
        return default
    try:
        return enum_cls(value)
    except ValueError:
        return default


def _enum_value(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, enum.Enum):
        return value.value
    return str(value)


@dataclass
class OrgRbacSettings:
    """Per-organization access policy (set at create, editable in Settings)."""

    employee_trade_visibility: str = "assigned"  # assigned | all
    admin_sees_all_trades: bool = True
    require_maker_checker: bool = True
    employees_can_invite: bool = False

    def to_doc(self) -> dict:
        return {
            "employee_trade_visibility": self.employee_trade_visibility,
            "admin_sees_all_trades": self.admin_sees_all_trades,
            "require_maker_checker": self.require_maker_checker,
            "employees_can_invite": self.employees_can_invite,
        }

    @classmethod
    def from_doc(cls, doc: dict | None) -> OrgRbacSettings:
        doc = doc or {}
        visibility = doc.get("employee_trade_visibility") or "assigned"
        if visibility not in {"assigned", "all"}:
            visibility = "assigned"
        return cls(
            employee_trade_visibility=visibility,
            admin_sees_all_trades=bool(doc.get("admin_sees_all_trades", True)),
            require_maker_checker=bool(doc.get("require_maker_checker", True)),
            employees_can_invite=bool(doc.get("employees_can_invite", False)),
        )


@dataclass
class CustomOrgRole:
    """Owner-defined role label that inherits a system permission rank."""

    name: str
    base_role: OrgRole = OrgRole.operator
    id: str = field(default_factory=new_id)
    description: str = ""

    def to_doc(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description or "",
            "base_role": _enum_value(self.base_role),
        }

    @classmethod
    def from_doc(cls, doc: dict | None) -> CustomOrgRole | None:
        if not doc or not doc.get("name"):
            return None
        base = _as_enum(OrgRole, doc.get("base_role"), OrgRole.operator)
        if base not in CUSTOM_ROLE_BASES:
            base = OrgRole.operator
        return cls(
            id=str(doc.get("id") or new_id()),
            name=str(doc["name"]).strip(),
            description=str(doc.get("description") or "").strip(),
            base_role=base,
        )


@dataclass
class Organization:
    name: str
    slug: str
    id: str = field(default_factory=new_id)
    swift_bic: str | None = None
    bank_code: str | None = None
    branch_name: str | None = None
    contact_email: str | None = None
    created_at: datetime = field(default_factory=utcnow)
    rbac: OrgRbacSettings = field(default_factory=OrgRbacSettings)
    custom_roles: list[CustomOrgRole] = field(default_factory=list)

    def to_doc(self) -> dict:
        return {
            "_id": self.id,
            "name": self.name,
            "slug": self.slug,
            "swift_bic": self.swift_bic,
            "bank_code": self.bank_code,
            "branch_name": self.branch_name,
            "contact_email": self.contact_email,
            "created_at": self.created_at,
            "rbac": self.rbac.to_doc(),
            "custom_roles": [r.to_doc() for r in self.custom_roles],
        }

    @classmethod
    def from_doc(cls, doc: dict) -> Organization:
        roles: list[CustomOrgRole] = []
        for row in doc.get("custom_roles") or []:
            parsed = CustomOrgRole.from_doc(row)
            if parsed:
                roles.append(parsed)
        return cls(
            id=doc["_id"],
            name=doc["name"],
            slug=doc["slug"],
            swift_bic=doc.get("swift_bic"),
            bank_code=doc.get("bank_code"),
            branch_name=doc.get("branch_name"),
            contact_email=doc.get("contact_email"),
            created_at=doc.get("created_at") or utcnow(),
            rbac=OrgRbacSettings.from_doc(doc.get("rbac")),
            custom_roles=roles,
        )

    def find_custom_role(self, role_id: str | None) -> CustomOrgRole | None:
        if not role_id:
            return None
        return next((r for r in self.custom_roles if r.id == role_id), None)

    def role_label(self, role: OrgRole, custom_role_id: str | None = None) -> str:
        custom = self.find_custom_role(custom_role_id)
        if custom:
            desc = f" — {custom.description}" if custom.description else ""
            return f"{custom.name}{desc}"
        return SYSTEM_ROLE_LABELS.get(role, role.value if hasattr(role, "value") else str(role))


class TradeStatus(str, enum.Enum):
    draft = "draft"
    processing = "processing"
    under_examination = "under_examination"
    needs_review = "needs_review"
    buyer_approved = "buyer_approved"
    seller_approved = "seller_approved"
    approved = "approved"
    attested = "attested"
    closed = "closed"


@dataclass
class Trade:
    name: str
    organization_id: str
    created_by_user_id: str
    id: str = field(default_factory=new_id)
    status: TradeStatus = TradeStatus.draft
    domain: str = "electronics"  # electronics | engineering | oil | general
    assignee_ids: list[str] = field(default_factory=list)
    notes: str | None = None
    # Extra checklist rows the user adds beyond the domain rule pack.
    extra_required_docs: list[str] = field(default_factory=list)
    # Structured extras: [{doc_type, label, upload_mode: shared|dual}]
    extra_doc_rows: list[dict] = field(default_factory=list)
    # Doc types the user removed from the checklist (flexible hide).
    removed_doc_types: list[str] = field(default_factory=list)
    # Stable seller/buyer deal id for packs under this trade.
    deal_id: str | None = None
    discrepancies: list[dict] = field(default_factory=list)
    progress_stage: str | None = None
    progress_current: int = 0
    progress_total: int = 0
    progress_message: str | None = None

    # Two-Org Trade Access:
    # organization_id is the Issuing Bank (Buyer's Bank) who controls LC.
    # advising_bank_org_id is the Advising Bank (Seller's Bank).
    advising_bank_org_id: str | None = None
    advising_bank_name: str | None = None
    counterparty_invite_token: str | None = None
    counterparty_invite_email: str | None = None
    counterparty_joined_at: datetime | None = None

    # Targeted Bank Security Binding:
    target_advising_bank_bic: str | None = None
    target_advising_bank_org_id: str | None = None
    target_advising_bank_name: str | None = None
    issuing_bank_name: str | None = None
    issuing_bank_bic: str | None = None

    # Dual bank approvals before attestation:
    buyer_approved_by_user_id: str | None = None
    buyer_approved_at: datetime | None = None
    seller_approved_by_user_id: str | None = None
    seller_approved_at: datetime | None = None

    custom_tolerances: dict = field(default_factory=dict)

    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)

    def to_doc(self) -> dict:
        return {
            "_id": self.id,
            "name": self.name,
            "organization_id": self.organization_id,
            "created_by_user_id": self.created_by_user_id,
            "status": _enum_value(self.status),
            "domain": self.domain or "electronics",
            "assignee_ids": list(self.assignee_ids or []),
            "notes": self.notes,
            "extra_required_docs": list(self.extra_required_docs or []),
            "extra_doc_rows": list(self.extra_doc_rows or []),
            "removed_doc_types": list(self.removed_doc_types or []),
            "deal_id": self.deal_id,
            "discrepancies": list(self.discrepancies or []),
            "progress_stage": self.progress_stage,
            "progress_current": self.progress_current,
            "progress_total": self.progress_total,
            "progress_message": self.progress_message,
            "advising_bank_org_id": self.advising_bank_org_id,
            "advising_bank_name": self.advising_bank_name,
            "counterparty_invite_token": self.counterparty_invite_token,
            "counterparty_invite_email": self.counterparty_invite_email,
            "counterparty_joined_at": self.counterparty_joined_at,
            "target_advising_bank_bic": self.target_advising_bank_bic,
            "target_advising_bank_org_id": self.target_advising_bank_org_id,
            "target_advising_bank_name": self.target_advising_bank_name,
            "issuing_bank_name": self.issuing_bank_name,
            "issuing_bank_bic": self.issuing_bank_bic,
            "buyer_approved_by_user_id": self.buyer_approved_by_user_id,
            "buyer_approved_at": self.buyer_approved_at,
            "seller_approved_by_user_id": self.seller_approved_by_user_id,
            "seller_approved_at": self.seller_approved_at,
            "custom_tolerances": dict(self.custom_tolerances or {}),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_doc(cls, doc: dict) -> Trade:
        return cls(
            id=doc["_id"],
            name=doc.get("name") or "Untitled trade",
            organization_id=doc["organization_id"],
            created_by_user_id=doc.get("created_by_user_id") or "",
            status=_as_enum(TradeStatus, doc.get("status"), TradeStatus.draft),
            domain=doc.get("domain") or "electronics",
            assignee_ids=list(doc.get("assignee_ids") or []),
            notes=doc.get("notes"),
            extra_required_docs=list(doc.get("extra_required_docs") or []),
            extra_doc_rows=list(doc.get("extra_doc_rows") or []),
            removed_doc_types=list(doc.get("removed_doc_types") or []),
            deal_id=doc.get("deal_id"),
            discrepancies=list(doc.get("discrepancies") or []),
            progress_stage=doc.get("progress_stage"),
            progress_current=int(doc.get("progress_current") or 0),
            progress_total=int(doc.get("progress_total") or 0),
            progress_message=doc.get("progress_message"),
            advising_bank_org_id=doc.get("advising_bank_org_id"),
            advising_bank_name=doc.get("advising_bank_name"),
            counterparty_invite_token=doc.get("counterparty_invite_token"),
            counterparty_invite_email=doc.get("counterparty_invite_email"),
            counterparty_joined_at=doc.get("counterparty_joined_at"),
            target_advising_bank_bic=doc.get("target_advising_bank_bic"),
            target_advising_bank_org_id=doc.get("target_advising_bank_org_id"),
            target_advising_bank_name=doc.get("target_advising_bank_name"),
            issuing_bank_name=doc.get("issuing_bank_name"),
            issuing_bank_bic=doc.get("issuing_bank_bic"),
            buyer_approved_by_user_id=doc.get("buyer_approved_by_user_id"),
            buyer_approved_at=doc.get("buyer_approved_at"),
            seller_approved_by_user_id=doc.get("seller_approved_by_user_id"),
            seller_approved_at=doc.get("seller_approved_at"),
            custom_tolerances=dict(doc.get("custom_tolerances") or {}),
            created_at=doc.get("created_at") or utcnow(),
            updated_at=doc.get("updated_at") or utcnow(),
        )



@dataclass
class Membership:
    user_id: str
    organization_id: str
    role: OrgRole = OrgRole.operator
    id: str = field(default_factory=new_id)
    created_at: datetime = field(default_factory=utcnow)
    custom_role_id: str | None = None
    organization: Organization | None = None

    def to_doc(self) -> dict:
        return {
            "_id": self.id,
            "user_id": self.user_id,
            "organization_id": self.organization_id,
            "role": _enum_value(self.role),
            "custom_role_id": self.custom_role_id,
            "created_at": self.created_at,
        }

    @classmethod
    def from_doc(cls, doc: dict, organization: Organization | None = None) -> Membership:
        return cls(
            id=doc["_id"],
            user_id=doc["user_id"],
            organization_id=doc["organization_id"],
            role=_as_enum(OrgRole, doc.get("role"), OrgRole.operator),
            custom_role_id=doc.get("custom_role_id"),
            created_at=doc.get("created_at") or utcnow(),
            organization=organization,
        )

    @property
    def role_label(self) -> str:
        if self.organization:
            return self.organization.role_label(self.role, self.custom_role_id)
        return SYSTEM_ROLE_LABELS.get(self.role, self.role.value)


@dataclass
class User:
    email: str
    password_hash: str
    full_name: str
    id: str = field(default_factory=new_id)
    is_active: bool = True
    email_verified_at: datetime | None = None
    # Invited employees see a one-time keep/change password prompt on first login.
    must_choose_password: bool = False
    created_at: datetime = field(default_factory=utcnow)
    memberships: list[Membership] = field(default_factory=list)

    def to_doc(self) -> dict:
        return {
            "_id": self.id,
            "email": self.email,
            "password_hash": self.password_hash,
            "full_name": self.full_name,
            "is_active": self.is_active,
            "email_verified_at": self.email_verified_at,
            "must_choose_password": self.must_choose_password,
            "created_at": self.created_at,
        }

    @classmethod
    def from_doc(cls, doc: dict) -> User:
        return cls(
            id=doc["_id"],
            email=doc["email"],
            password_hash=doc["password_hash"],
            full_name=doc["full_name"],
            is_active=bool(doc.get("is_active", True)),
            email_verified_at=doc.get("email_verified_at"),
            must_choose_password=bool(doc.get("must_choose_password", False)),
            created_at=doc.get("created_at") or utcnow(),
        )


@dataclass
class AuthToken:
    kind: str
    user_id: str
    token_hash: str
    expires_at: datetime
    id: str = field(default_factory=new_id)
    used_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime = field(default_factory=utcnow)

    def to_doc(self) -> dict:
        return {
            "_id": self.id,
            "kind": self.kind,
            "user_id": self.user_id,
            "token_hash": self.token_hash,
            "expires_at": self.expires_at,
            "used_at": self.used_at,
            "revoked_at": self.revoked_at,
            "created_at": self.created_at,
        }

    @classmethod
    def from_doc(cls, doc: dict) -> AuthToken:
        return cls(
            id=doc["_id"],
            kind=doc["kind"],
            user_id=doc["user_id"],
            token_hash=doc["token_hash"],
            expires_at=doc["expires_at"],
            used_at=doc.get("used_at"),
            revoked_at=doc.get("revoked_at"),
            created_at=doc.get("created_at") or utcnow(),
        )


@dataclass
class AuditEvent:
    action: str
    entity_type: str
    id: str = field(default_factory=new_id)
    organization_id: str | None = None
    actor_user_id: str | None = None
    entity_id: str | None = None
    meta: dict | None = None
    created_at: datetime = field(default_factory=utcnow)

    def to_doc(self) -> dict:
        return {
            "_id": self.id,
            "organization_id": self.organization_id,
            "actor_user_id": self.actor_user_id,
            "action": self.action,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "meta": self.meta,
            "created_at": self.created_at,
        }


@dataclass
class DocumentPage:
    pack_id: str
    page_number: int
    id: str = field(default_factory=new_id)
    image_path: str | None = None
    ocr_text: str | None = None
    ocr_confidence: float | None = None
    doc_type: DocType = DocType.unknown
    status: PageStatus = PageStatus.pending
    ocr_engine: str | None = None

    def to_doc(self) -> dict:
        return {
            "id": self.id,
            "pack_id": self.pack_id,
            "page_number": self.page_number,
            "image_path": self.image_path,
            "ocr_text": self.ocr_text,
            "ocr_confidence": self.ocr_confidence,
            "doc_type": _enum_value(self.doc_type),
            "status": _enum_value(self.status),
            "ocr_engine": self.ocr_engine,
        }

    @classmethod
    def from_doc(cls, doc: dict) -> DocumentPage:
        return cls(
            id=doc["id"],
            pack_id=doc["pack_id"],
            page_number=doc["page_number"],
            image_path=doc.get("image_path"),
            ocr_text=doc.get("ocr_text"),
            ocr_confidence=doc.get("ocr_confidence"),
            doc_type=_as_enum(DocType, doc.get("doc_type"), DocType.unknown),
            status=_as_enum(PageStatus, doc.get("status"), PageStatus.pending),
            ocr_engine=doc.get("ocr_engine"),
        )


@dataclass
class ExtractedField:
    pack_id: str
    key: str
    id: str = field(default_factory=new_id)
    page_id: str | None = None
    value: str | None = None
    confidence: float = 0.0
    source_model: str | None = None
    needs_review: bool = False

    def to_doc(self) -> dict:
        return {
            "id": self.id,
            "pack_id": self.pack_id,
            "page_id": self.page_id,
            "key": self.key,
            "value": self.value,
            "confidence": self.confidence,
            "source_model": self.source_model,
            "needs_review": self.needs_review,
        }

    @classmethod
    def from_doc(cls, doc: dict) -> ExtractedField:
        return cls(
            id=doc["id"],
            pack_id=doc["pack_id"],
            page_id=doc.get("page_id"),
            key=doc["key"],
            value=doc.get("value"),
            confidence=float(doc.get("confidence") or 0.0),
            source_model=doc.get("source_model"),
            needs_review=bool(doc.get("needs_review", False)),
        )


@dataclass
class TradePack:
    filename: str
    id: str = field(default_factory=new_id)
    organization_id: str | None = None
    created_by_user_id: str | None = None
    domain: str = "electronics"
    storage_path: str = ""
    sha256: str = ""
    status: PackStatus = PackStatus.uploaded
    page_count: int = 0
    progress_stage: str | None = None
    progress_current: int = 0
    progress_total: int = 0
    progress_message: str | None = None
    error_message: str | None = None
    result_hash: str | None = None
    attestation_tx: str | None = None
    attestation_explorer_url: str | None = None
    attestation_record_id: str | None = None
    declared_doc_type: str = "auto"
    detected_doc_type: str | None = None
    doc_type_mismatch: bool = False
    party: str = "single"  # single | seller | buyer
    deal_id: str | None = None
    trade_id: str | None = None
    # Clubbed multi-doc PDF: AI classifies pages; detected_doc_types drives the checklist.
    is_clubbed: bool = False
    detected_doc_types: list[str] = field(default_factory=list)
    parent_pack_id: str | None = None
    approved_by_user_id: str | None = None
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    pages: list[DocumentPage] = field(default_factory=list)
    fields: list[ExtractedField] = field(default_factory=list)

    def to_doc(self) -> dict:
        return {
            "_id": self.id,
            "organization_id": self.organization_id,
            "created_by_user_id": self.created_by_user_id,
            "domain": self.domain,
            "filename": self.filename,
            "storage_path": self.storage_path,
            "sha256": self.sha256,
            "status": _enum_value(self.status),
            "page_count": self.page_count,
            "progress_stage": self.progress_stage,
            "progress_current": self.progress_current,
            "progress_total": self.progress_total,
            "progress_message": self.progress_message,
            "error_message": self.error_message,
            "result_hash": self.result_hash,
            "attestation_tx": self.attestation_tx,
            "attestation_explorer_url": self.attestation_explorer_url,
            "attestation_record_id": self.attestation_record_id,
            "declared_doc_type": self.declared_doc_type,
            "detected_doc_type": self.detected_doc_type,
            "doc_type_mismatch": self.doc_type_mismatch,
            "party": self.party,
            "deal_id": self.deal_id,
            "trade_id": self.trade_id,
            "is_clubbed": bool(self.is_clubbed),
            "detected_doc_types": list(self.detected_doc_types or []),
            "parent_pack_id": self.parent_pack_id,
            "approved_by_user_id": self.approved_by_user_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "pages": [p.to_doc() for p in self.pages],
            "fields": [f.to_doc() for f in self.fields],
        }

    @classmethod
    def from_doc(cls, doc: dict) -> TradePack:
        return cls(
            id=doc["_id"],
            organization_id=doc.get("organization_id"),
            created_by_user_id=doc.get("created_by_user_id"),
            domain=doc.get("domain") or "electronics",
            filename=doc.get("filename") or "",
            storage_path=doc.get("storage_path") or "",
            sha256=doc.get("sha256") or "",
            status=_as_enum(PackStatus, doc.get("status"), PackStatus.uploaded),
            page_count=int(doc.get("page_count") or 0),
            progress_stage=doc.get("progress_stage"),
            progress_current=int(doc.get("progress_current") or 0),
            progress_total=int(doc.get("progress_total") or 0),
            progress_message=doc.get("progress_message"),
            error_message=doc.get("error_message"),
            result_hash=doc.get("result_hash"),
            attestation_tx=doc.get("attestation_tx"),
            attestation_explorer_url=doc.get("attestation_explorer_url"),
            attestation_record_id=doc.get("attestation_record_id"),
            declared_doc_type=doc.get("declared_doc_type") or "auto",
            detected_doc_type=doc.get("detected_doc_type"),
            doc_type_mismatch=bool(doc.get("doc_type_mismatch", False)),
            party=doc.get("party") or "single",
            deal_id=doc.get("deal_id"),
            trade_id=doc.get("trade_id"),
            is_clubbed=bool(doc.get("is_clubbed", False)),
            detected_doc_types=list(doc.get("detected_doc_types") or []),
            parent_pack_id=doc.get("parent_pack_id"),
            approved_by_user_id=doc.get("approved_by_user_id"),
            created_at=doc.get("created_at") or utcnow(),
            updated_at=doc.get("updated_at") or utcnow(),
            pages=[DocumentPage.from_doc(p) for p in doc.get("pages") or []],
            fields=[ExtractedField.from_doc(f) for f in doc.get("fields") or []],
        )


@dataclass
class PackShare:
    """Time-limited counterparty share for an attested pack (Bank A → Bank B)."""

    pack_id: str
    organization_id: str
    token_hash: str
    created_by_user_id: str
    expires_at: datetime
    id: str = field(default_factory=new_id)
    recipient_email: str | None = None
    recipient_org_name: str | None = None
    allow_download: bool = True
    note: str | None = None
    revoked_at: datetime | None = None
    access_count: int = 0
    last_accessed_at: datetime | None = None
    created_at: datetime = field(default_factory=utcnow)

    def to_doc(self) -> dict:
        return {
            "_id": self.id,
            "pack_id": self.pack_id,
            "organization_id": self.organization_id,
            "token_hash": self.token_hash,
            "created_by_user_id": self.created_by_user_id,
            "expires_at": self.expires_at,
            "recipient_email": self.recipient_email,
            "recipient_org_name": self.recipient_org_name,
            "allow_download": bool(self.allow_download),
            "note": self.note,
            "revoked_at": self.revoked_at,
            "access_count": int(self.access_count or 0),
            "last_accessed_at": self.last_accessed_at,
            "created_at": self.created_at,
        }

    @classmethod
    def from_doc(cls, doc: dict) -> PackShare:
        return cls(
            id=doc["_id"],
            pack_id=doc["pack_id"],
            organization_id=doc["organization_id"],
            token_hash=doc["token_hash"],
            created_by_user_id=doc.get("created_by_user_id") or "",
            expires_at=doc["expires_at"],
            recipient_email=doc.get("recipient_email"),
            recipient_org_name=doc.get("recipient_org_name"),
            allow_download=bool(doc.get("allow_download", True)),
            note=doc.get("note"),
            revoked_at=doc.get("revoked_at"),
            access_count=int(doc.get("access_count") or 0),
            last_accessed_at=doc.get("last_accessed_at"),
            created_at=doc.get("created_at") or utcnow(),
        )
