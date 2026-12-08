from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.db import get_db
from app.core.deps import AuthContext, get_auth_context, require_role
from app.core.mongo import transaction
from app.core.store import Store
from app.models.entities import OrgRole, OrgRbacSettings, Organization

router = APIRouter()


class OrgRbacOut(BaseModel):
    employee_trade_visibility: str
    admin_sees_all_trades: bool
    require_maker_checker: bool
    employees_can_invite: bool


class OrgSettingsOut(BaseModel):
    organization_id: str
    name: str
    slug: str
    swift_bic: str | None = None
    bank_code: str | None = None
    branch_name: str | None = None
    contact_email: str | None = None
    rbac: OrgRbacOut


class OrgRbacUpdate(BaseModel):
    name: str | None = None
    swift_bic: str | None = None
    bank_code: str | None = None
    branch_name: str | None = None
    contact_email: str | None = None
    employee_trade_visibility: str | None = Field(
        default=None, description="assigned | all"
    )
    admin_sees_all_trades: bool | None = None
    require_maker_checker: bool | None = None
    employees_can_invite: bool | None = None


def _rbac_out(settings: OrgRbacSettings) -> OrgRbacOut:
    return OrgRbacOut(
        employee_trade_visibility=settings.employee_trade_visibility,
        admin_sees_all_trades=settings.admin_sees_all_trades,
        require_maker_checker=settings.require_maker_checker,
        employees_can_invite=settings.employees_can_invite,
    )


def _settings_out(org: Organization) -> OrgSettingsOut:
    return OrgSettingsOut(
        organization_id=org.id,
        name=org.name,
        slug=org.slug,
        swift_bic=org.swift_bic,
        bank_code=org.bank_code,
        branch_name=org.branch_name,
        contact_email=org.contact_email,
        rbac=_rbac_out(org.rbac),
    )


@router.get("/settings", response_model=OrgSettingsOut)
def get_org_settings(
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    org = store.get_organization(ctx.organization_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    return _settings_out(org)


@router.patch("/settings", response_model=OrgSettingsOut)
def update_org_settings(
    body: OrgRbacUpdate,
    ctx: AuthContext = Depends(require_role(OrgRole.admin)),
    store: Store = Depends(get_db),
):
    org = store.get_organization(ctx.organization_id)
    if not org:
        raise HTTPException(404, "Organization not found")

    if body.name is not None and body.name.strip():
        org.name = body.name.strip()
    if body.swift_bic is not None:
        org.swift_bic = body.swift_bic.strip().upper() if body.swift_bic.strip() else None
    if body.bank_code is not None:
        org.bank_code = body.bank_code.strip().upper() if body.bank_code.strip() else None
    if body.branch_name is not None:
        org.branch_name = body.branch_name.strip() if body.branch_name.strip() else None
    if body.contact_email is not None:
        org.contact_email = body.contact_email.strip().lower() if body.contact_email.strip() else None

    rbac = org.rbac
    if body.employee_trade_visibility is not None:
        visibility = body.employee_trade_visibility.strip().lower()
        if visibility not in {"assigned", "all"}:
            raise HTTPException(400, "employee_trade_visibility must be 'assigned' or 'all'")
        rbac.employee_trade_visibility = visibility
    if body.admin_sees_all_trades is not None:
        rbac.admin_sees_all_trades = body.admin_sees_all_trades
    if body.require_maker_checker is not None:
        rbac.require_maker_checker = body.require_maker_checker
    if body.employees_can_invite is not None:
        rbac.employees_can_invite = body.employees_can_invite
    org.rbac = rbac

    with transaction():
        store.save_organization(org)
        store.add_audit(
            action="org_settings_update",
            entity_type="organization",
            entity_id=org.id,
            organization_id=org.id,
            actor_user_id=ctx.user.id,
            meta=rbac.to_doc(),
        )
    return _settings_out(org)


@router.get("/dashboard")
def org_dashboard(
    ctx: AuthContext = Depends(require_role(OrgRole.admin)),
    store: Store = Depends(get_db),
):
    """Org KPIs for owners/admins."""
    packs = store.list_packs(ctx.organization_id)
    trades = store.list_trades_visible(
        organization_id=ctx.organization_id,
        user_id=ctx.user.id,
        see_all=True,
    )
    pack_by_status: dict[str, int] = {}
    for p in packs:
        key = p.status.value if hasattr(p.status, "value") else str(p.status)
        pack_by_status[key] = pack_by_status.get(key, 0) + 1
    trade_by_status: dict[str, int] = {}
    open_findings = 0
    for t in trades:
        key = t.status.value if hasattr(t.status, "value") else str(t.status)
        trade_by_status[key] = trade_by_status.get(key, 0) + 1
        open_findings += sum(1 for d in (t.discrepancies or []) if d.get("status") != "resolved")
    return {
        "organization_id": ctx.organization_id,
        "packs_total": len(packs),
        "packs_by_status": pack_by_status,
        "trades_total": len(trades),
        "trades_by_status": trade_by_status,
        "open_discrepancy_findings": open_findings,
        "attested_packs": pack_by_status.get("attested", 0),
        "needs_review_packs": pack_by_status.get("needs_review", 0),
    }
