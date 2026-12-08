from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from pymongo.errors import DuplicateKeyError

from app.api.auth_schemas import InviteRequest, InviteResponse
from app.core.config import settings
from app.core.db import get_db
from app.core.deps import AuthContext, get_auth_context, require_role
from app.core.email import send_invite_email, send_verification_email
from app.core.mongo import transaction
from app.core.security import hash_password, hash_token, new_raw_token, validate_password_strength
from app.core.store import Store
from app.models.entities import (
    TOKEN_EMAIL_VERIFICATION,
    AuthToken,
    CUSTOM_ROLE_BASES,
    CustomOrgRole,
    ROLE_RANK,
    SYSTEM_ROLE_LABELS,
    Membership,
    Organization,
    OrgRole,
    User,
)

router = APIRouter()


class OrgMemberOut(BaseModel):
    membership_id: str
    user_id: str
    email: EmailStr | None = None
    full_name: str | None = None
    role: str
    custom_role_id: str | None = None
    role_label: str | None = None
    is_active: bool = True
    email_verified: bool = False
    joined_at: datetime | None = None


class OrgRoleOut(BaseModel):
    id: str
    name: str
    description: str = ""
    base_role: str
    system: bool = False
    label: str


class CustomRoleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=160)
    base_role: str = Field(default="operator", description="operator | reviewer | admin")


class CustomRoleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=160)
    base_role: str | None = Field(default=None, description="operator | reviewer | admin")


def _parse_base_role(value: str) -> OrgRole:
    try:
        role = OrgRole(value.strip().lower())
    except ValueError as exc:
        raise HTTPException(400, "base_role must be operator, reviewer, or admin") from exc
    if role not in CUSTOM_ROLE_BASES:
        raise HTTPException(400, "Custom roles cannot use the owner permission level")
    return role


def _role_out(role_id: str, name: str, description: str, base_role: OrgRole, *, system: bool) -> OrgRoleOut:
    label = f"{name} — {description}" if description else name
    return OrgRoleOut(
        id=role_id,
        name=name,
        description=description or "",
        base_role=base_role.value,
        system=system,
        label=label,
    )


def _system_roles(*, include_owner: bool) -> list[OrgRoleOut]:
    roles = [OrgRole.operator, OrgRole.reviewer, OrgRole.admin]
    if include_owner:
        roles.append(OrgRole.owner)
    out: list[OrgRoleOut] = []
    for role in roles:
        label = SYSTEM_ROLE_LABELS.get(role, role.value)
        if " — " in label:
            name, description = label.split(" — ", 1)
        else:
            name, description = label, ""
        out.append(_role_out(role.value, name, description, role, system=True))
    return out


def resolve_invite_role(org: Organization, role_key: str) -> tuple[OrgRole, str | None, str]:
    """Map invite role key → (permission rank, custom_role_id, display label)."""
    key = (role_key or "").strip()
    if not key:
        raise HTTPException(400, "Role is required")

    custom = org.find_custom_role(key)
    if custom:
        return custom.base_role, custom.id, org.role_label(custom.base_role, custom.id)

    try:
        system = OrgRole(key.lower())
    except ValueError as exc:
        raise HTTPException(400, "Unknown role") from exc
    return system, None, org.role_label(system, None)


@router.get("/roles", response_model=list[OrgRoleOut])
def list_org_roles(
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    """System + owner-defined roles available for invites."""
    org = store.get_organization(ctx.organization_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    include_owner = ctx.role == OrgRole.owner
    roles = _system_roles(include_owner=include_owner)
    for custom in org.custom_roles:
        roles.append(
            _role_out(
                custom.id,
                custom.name,
                custom.description,
                custom.base_role,
                system=False,
            )
        )
    return roles


@router.post("/roles", response_model=OrgRoleOut)
def create_org_role(
    body: CustomRoleCreate,
    ctx: AuthContext = Depends(require_role(OrgRole.owner)),
    store: Store = Depends(get_db),
):
    """Owner adds a custom role label that inherits a system permission rank."""
    org = store.get_organization(ctx.organization_id)
    if not org:
        raise HTTPException(404, "Organization not found")

    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Role name is required")
    if any(r.name.lower() == name.lower() for r in org.custom_roles):
        raise HTTPException(409, "A custom role with that name already exists")
    if name.lower() in {r.value for r in OrgRole}:
        raise HTTPException(400, "That name is reserved for a system role")

    base = _parse_base_role(body.base_role)
    custom = CustomOrgRole(
        name=name,
        description=(body.description or "").strip(),
        base_role=base,
    )
    org.custom_roles.append(custom)
    with transaction():
        store.save_organization(org)
        store.add_audit(
            action="org_role_create",
            entity_type="organization",
            entity_id=org.id,
            organization_id=org.id,
            actor_user_id=ctx.user.id,
            meta=custom.to_doc(),
        )
    return _role_out(custom.id, custom.name, custom.description, custom.base_role, system=False)


@router.patch("/roles/{role_id}", response_model=OrgRoleOut)
def update_org_role(
    role_id: str,
    body: CustomRoleUpdate,
    ctx: AuthContext = Depends(require_role(OrgRole.owner)),
    store: Store = Depends(get_db),
):
    org = store.get_organization(ctx.organization_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    custom = org.find_custom_role(role_id)
    if not custom:
        raise HTTPException(404, "Custom role not found")

    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise HTTPException(400, "Role name is required")
        if name.lower() in {r.value for r in OrgRole}:
            raise HTTPException(400, "That name is reserved for a system role")
        if any(r.id != custom.id and r.name.lower() == name.lower() for r in org.custom_roles):
            raise HTTPException(409, "A custom role with that name already exists")
        custom.name = name
    if body.description is not None:
        custom.description = body.description.strip()
    if body.base_role is not None:
        custom.base_role = _parse_base_role(body.base_role)

    with transaction():
        store.save_organization(org)
        store.add_audit(
            action="org_role_update",
            entity_type="organization",
            entity_id=org.id,
            organization_id=org.id,
            actor_user_id=ctx.user.id,
            meta=custom.to_doc(),
        )
    return _role_out(custom.id, custom.name, custom.description, custom.base_role, system=False)


@router.delete("/roles/{role_id}")
def delete_org_role(
    role_id: str,
    ctx: AuthContext = Depends(require_role(OrgRole.owner)),
    store: Store = Depends(get_db),
):
    org = store.get_organization(ctx.organization_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    custom = org.find_custom_role(role_id)
    if not custom:
        raise HTTPException(404, "Custom role not found")

    org.custom_roles = [r for r in org.custom_roles if r.id != role_id]
    with transaction():
        store.save_organization(org)
        cleared = store.clear_membership_custom_role(org.id, role_id)
        store.add_audit(
            action="org_role_delete",
            entity_type="organization",
            entity_id=org.id,
            organization_id=org.id,
            actor_user_id=ctx.user.id,
            meta={"role_id": role_id, "cleared_memberships": cleared},
        )
    return {"ok": True, "cleared_memberships": cleared}


@router.post("/invite", response_model=InviteResponse)
def invite_member(
    body: InviteRequest,
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    org = store.get_organization(ctx.organization_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    rbac = org.rbac
    is_admin = ROLE_RANK[ctx.role] >= ROLE_RANK[OrgRole.admin]
    employee_may_invite = bool(rbac and rbac.employees_can_invite) and ROLE_RANK[ctx.role] >= ROLE_RANK[
        OrgRole.operator
    ]
    if not is_admin and not employee_may_invite:
        raise HTTPException(403, "You do not have permission to invite members")

    assigned_role, custom_role_id, role_label = resolve_invite_role(org, body.role)

    if assigned_role == OrgRole.owner and ctx.role != OrgRole.owner:
        raise HTTPException(403, "Only owners can assign the owner role")
    if assigned_role in {OrgRole.admin, OrgRole.owner} and not is_admin:
        raise HTTPException(403, "Only admins can invite admin/owner roles")
    if custom_role_id and assigned_role == OrgRole.admin and not is_admin:
        raise HTTPException(403, "Only admins can invite admin-level custom roles")

    email = body.email.lower().strip()
    user = store.get_user_by_email(email)
    created_new = False
    temp_password: str | None = None
    invite_password: str | None = None

    if not user:
        if body.password:
            err = validate_password_strength(body.password)
            if err:
                raise HTTPException(400, err)
            raw_pw = body.password
        else:
            raw_pw = f"Tmp{new_raw_token(6)}1a"
        user = User(
            email=email,
            password_hash=hash_password(raw_pw),
            full_name=body.full_name.strip(),
            must_choose_password=True,
        )
        created_new = True
        invite_password = raw_pw
        # Only echo auto-generated passwords in the API response.
        temp_password = None if body.password else raw_pw
    elif store.get_membership(user.id, ctx.organization_id):
        raise HTTPException(409, "User is already a member of this organization")

    try:
        with transaction():
            if created_new:
                store.insert_user(user)
            store.insert_membership(
                Membership(
                    user_id=user.id,
                    organization_id=ctx.organization_id,
                    role=assigned_role,
                    custom_role_id=custom_role_id,
                )
            )
            store.add_audit(
                action="invite",
                entity_type="user",
                entity_id=user.id,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user.id,
                meta={
                    "role": assigned_role.value,
                    "custom_role_id": custom_role_id,
                    "role_label": role_label,
                    "email": email,
                },
            )
    except DuplicateKeyError as exc:
        raise HTTPException(409, "User is already a member of this organization") from exc

    org_name = ctx.membership.organization.name if ctx.membership.organization else "organization"
    verify_token: str | None = None
    if created_new and not user.email_verified_at:
        raw = new_raw_token()
        store.insert_token(
            AuthToken(
                kind=TOKEN_EMAIL_VERIFICATION,
                user_id=user.id,
                token_hash=hash_token(raw),
                expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.email_verify_hours),
            )
        )
        verify_token = raw
        send_verification_email(email, raw)
    send_invite_email(email, org_name, invite_password, verify_token=verify_token)

    return InviteResponse(
        user_id=user.id,
        email=email,
        role=assigned_role,
        custom_role_id=custom_role_id,
        role_label=role_label,
        temporary_password=temp_password,
        created_new_user=created_new,
    )


@router.get("/members", response_model=list[OrgMemberOut])
def list_org_members(
    ctx: AuthContext = Depends(require_role(OrgRole.admin)),
    store: Store = Depends(get_db),
):
    """Owners/admins see everyone in the organization."""
    rows = store.list_org_members(ctx.organization_id)
    return [OrgMemberOut(**row) for row in rows]


@router.post("/members/{user_id}/verify")
def verify_org_member(
    user_id: str,
    ctx: AuthContext = Depends(require_role(OrgRole.admin)),
    store: Store = Depends(get_db),
):
    """Admin marks a teammate's email as verified (org-trusted invite)."""
    membership = store.get_membership(user_id, ctx.organization_id)
    if not membership:
        raise HTTPException(404, "Member not found in this organization")
    user = store.get_user(user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if user.email_verified_at:
        return {"ok": True, "email_verified": True, "message": "Already verified"}
    user.email_verified_at = datetime.now(timezone.utc)
    with transaction():
        store.save_user(user)
        store.add_audit(
            action="member_verify",
            entity_type="user",
            entity_id=user.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            meta={"email": user.email},
        )
    return {"ok": True, "email_verified": True, "message": "Marked verified"}


@router.post("/members/{user_id}/resend-verification")
def resend_org_member_verification(
    user_id: str,
    ctx: AuthContext = Depends(require_role(OrgRole.admin)),
    store: Store = Depends(get_db),
):
    """Admin re-sends the email verification link to a teammate."""
    membership = store.get_membership(user_id, ctx.organization_id)
    if not membership:
        raise HTTPException(404, "Member not found in this organization")
    user = store.get_user(user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if user.email_verified_at:
        return {"ok": True, "message": "Already verified"}
    raw = new_raw_token()
    store.insert_token(
        AuthToken(
            kind=TOKEN_EMAIL_VERIFICATION,
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.email_verify_hours),
        )
    )
    send_verification_email(user.email, raw)
    store.add_audit(
        action="member_resend_verification",
        entity_type="user",
        entity_id=user.id,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        meta={"email": user.email},
    )
    return {"ok": True, "message": "Verification email sent"}


class BankDirectoryEntry(BaseModel):
    id: str
    name: str
    slug: str
    swift_bic: str | None = None
    bank_code: str | None = None
    branch_name: str | None = None
    contact_email: str | None = None


@router.get("/bank-directory", response_model=list[BankDirectoryEntry])
def list_bank_directory(
    q: str | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    store: Store = Depends(get_db),
):
    """Network directory of registered bank counterparties."""
    orgs = store.list_bank_directory(query=q, exclude_org_id=ctx.organization_id)
    return [
        BankDirectoryEntry(
            id=o.id,
            name=o.name,
            slug=o.slug,
            swift_bic=o.swift_bic,
            bank_code=o.bank_code,
            branch_name=o.branch_name,
            contact_email=o.contact_email,
        )
        for o in orgs
    ]

