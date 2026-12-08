from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.errors import DuplicateKeyError

from app.api.auth_schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LogoutRequest,
    MembershipOut,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
    VerifyEmailRequest,
)
from app.core.config import settings
from app.core.db import get_db
from app.core.deps import get_current_user
from app.core.email import send_password_reset_email, send_verification_email
from app.core.mongo import transaction
from app.core.security import (
    create_access_token,
    ensure_utc,
    hash_password,
    hash_token,
    is_expired,
    new_raw_token,
    slugify,
    validate_password_strength,
    verify_password,
)
from app.core.store import Store
from app.models.entities import (
    TOKEN_EMAIL_VERIFICATION,
    TOKEN_PASSWORD_RESET,
    TOKEN_REFRESH,
    AuthToken,
    Membership,
    Organization,
    OrgRbacSettings,
    OrgRole,
    User,
)

router = APIRouter()


def _user_out(user: User) -> UserOut:
    memberships = []
    for m in user.memberships:
        org = m.organization
        memberships.append(
            MembershipOut(
                organization_id=m.organization_id,
                organization_name=org.name if org else "",
                organization_slug=org.slug if org else "",
                swift_bic=org.swift_bic if org else None,
                bank_code=org.bank_code if org else None,
                branch_name=org.branch_name if org else None,
                role=m.role,
                custom_role_id=m.custom_role_id,
                role_label=m.role_label,
            )
        )
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        email_verified=user.email_verified_at is not None,
        must_choose_password=bool(user.must_choose_password),
        created_at=user.created_at,
        memberships=memberships,
    )


def _issue_tokens(store: Store, user: User) -> TokenResponse:
    access = create_access_token(user.id, user.email)
    raw_refresh = new_raw_token()
    store.insert_token(
        AuthToken(
            kind=TOKEN_REFRESH,
            user_id=user.id,
            token_hash=hash_token(raw_refresh),
            expires_at=datetime.now(timezone.utc) + timedelta(days=settings.jwt_refresh_days),
        )
    )
    return TokenResponse(
        access_token=access,
        refresh_token=raw_refresh,
        expires_in=settings.jwt_access_minutes * 60,
    )


def _create_verification(store: Store, user: User) -> str:
    raw = new_raw_token()
    store.insert_token(
        AuthToken(
            kind=TOKEN_EMAIL_VERIFICATION,
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.email_verify_hours),
        )
    )
    return raw


def _unique_slug(store: Store, base: str) -> str:
    slug = slugify(base)
    candidate = slug
    n = 1
    while store.get_organization_by_slug(candidate):
        n += 1
        candidate = f"{slug}-{n}"
    return candidate


@router.post("/register", response_model=TokenResponse, status_code=201)
def register(body: RegisterRequest, store: Store = Depends(get_db)):
    err = validate_password_strength(body.password)
    if err:
        raise HTTPException(400, err)

    email = body.email.lower().strip()
    if store.get_user_by_email(email):
        raise HTTPException(409, "Email already registered")

    visibility = (body.employee_trade_visibility or "assigned").strip().lower()
    if visibility not in {"assigned", "all"}:
        raise HTTPException(400, "employee_trade_visibility must be 'assigned' or 'all'")

    user = User(
        email=email,
        password_hash=hash_password(body.password),
        full_name=body.full_name.strip(),
    )
    swift_bic = body.swift_bic.strip().upper() if body.swift_bic else None
    bank_code = body.bank_code.strip().upper() if body.bank_code else f"BNK-{secrets.token_hex(3).upper()}"
    branch_name = body.branch_name.strip() if body.branch_name else None

    org = Organization(
        name=body.organization_name.strip(),
        slug=_unique_slug(store, body.organization_name),
        swift_bic=swift_bic,
        bank_code=bank_code,
        branch_name=branch_name,
        contact_email=email,
        rbac=OrgRbacSettings(
            employee_trade_visibility=visibility,
            admin_sees_all_trades=bool(body.admin_sees_all_trades),
            require_maker_checker=bool(body.require_maker_checker),
            employees_can_invite=bool(body.employees_can_invite),
        ),
    )
    try:
        with transaction():
            store.insert_user(user)
            store.insert_organization(org)
            store.insert_membership(
                Membership(user_id=user.id, organization_id=org.id, role=OrgRole.owner)
            )
            store.add_audit(
                action="register",
                entity_type="user",
                entity_id=user.id,
                organization_id=org.id,
                actor_user_id=user.id,
            )
    except DuplicateKeyError as exc:
        raise HTTPException(409, "Email or organization already exists") from exc

    raw_verify = _create_verification(store, user)
    send_verification_email(user.email, raw_verify)
    return _issue_tokens(store, user)


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, store: Store = Depends(get_db)):
    email = body.email.lower().strip()
    user = store.get_user_by_email(email)
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account disabled")
    return _issue_tokens(store, user)


@router.post("/refresh", response_model=TokenResponse)
def refresh(body: RefreshRequest, store: Store = Depends(get_db)):
    row = store.get_token(TOKEN_REFRESH, hash_token(body.refresh_token))
    now = datetime.now(timezone.utc)
    if not row or row.revoked_at or is_expired(row.expires_at, now=now):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")

    row.revoked_at = now
    store.save_token(row)
    user = store.get_user(row.user_id)
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User inactive")
    return _issue_tokens(store, user)


@router.post("/logout", response_model=MessageResponse)
def logout(body: LogoutRequest, store: Store = Depends(get_db)):
    row = store.get_token(TOKEN_REFRESH, hash_token(body.refresh_token))
    if row and not row.revoked_at:
        row.revoked_at = datetime.now(timezone.utc)
        store.save_token(row)
    return MessageResponse(message="Logged out")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user), store: Store = Depends(get_db)):
    return _user_out(store.attach_memberships(user))


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(body: ForgotPasswordRequest, store: Store = Depends(get_db)):
    msg = "If that email exists, a reset link has been sent"
    email = body.email.lower().strip()
    user = store.get_user_by_email(email)
    if not user:
        return ForgotPasswordResponse(message=msg)

    raw = new_raw_token()
    store.insert_token(
        AuthToken(
            kind=TOKEN_PASSWORD_RESET,
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.password_reset_hours),
        )
    )
    send_password_reset_email(user.email, raw)
    reset_url = None
    if settings.app_env == "development" and not settings.smtp_host:
        reset_url = f"{settings.app_public_url.rstrip('/')}/reset-password?token={raw}"
    return ForgotPasswordResponse(message=msg, reset_url=reset_url)


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(body: ResetPasswordRequest, store: Store = Depends(get_db)):
    err = validate_password_strength(body.new_password)
    if err:
        raise HTTPException(400, err)

    row = store.get_token(TOKEN_PASSWORD_RESET, hash_token(body.token))
    now = datetime.now(timezone.utc)
    if not row or row.used_at or is_expired(row.expires_at, now=now):
        raise HTTPException(400, "Invalid or expired reset token")

    user = store.get_user(row.user_id)
    if not user:
        raise HTTPException(400, "Invalid or expired reset token")

    user.password_hash = hash_password(body.new_password)
    user.must_choose_password = False
    row.used_at = now
    with transaction():
        store.save_user(user)
        store.save_token(row)
        store.revoke_refresh_tokens(user.id, now=now)
        store.add_audit(
            action="password_reset",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
        )
    return MessageResponse(message="Password updated")


@router.post("/verify-email", response_model=MessageResponse)
def verify_email(body: VerifyEmailRequest, store: Store = Depends(get_db)):
    row = store.get_token(TOKEN_EMAIL_VERIFICATION, hash_token(body.token))
    now = datetime.now(timezone.utc)
    if not row or row.used_at or is_expired(row.expires_at, now=now):
        raise HTTPException(400, "Invalid or expired verification token")

    user = store.get_user(row.user_id)
    if not user:
        raise HTTPException(400, "Invalid or expired verification token")

    user.email_verified_at = now
    row.used_at = now
    with transaction():
        store.save_user(user)
        store.save_token(row)
    return MessageResponse(message="Email verified")


@router.post("/resend-verification", response_model=MessageResponse)
def resend_verification(body: ResendVerificationRequest, store: Store = Depends(get_db)):
    msg = MessageResponse(message="If that email exists and is unverified, a new link was sent")
    email = body.email.lower().strip()
    user = store.get_user_by_email(email)
    if not user or user.email_verified_at:
        return msg

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=2)
    recent = store.latest_unused_verification(user.id)
    created = ensure_utc(recent.created_at) if recent else None
    if created and created >= cutoff:
        return msg

    raw = _create_verification(store, user)
    send_verification_email(user.email, raw)
    return msg


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    body: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    store: Store = Depends(get_db),
):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    err = validate_password_strength(body.new_password)
    if err:
        raise HTTPException(400, err)

    user.password_hash = hash_password(body.new_password)
    user.must_choose_password = False
    with transaction():
        store.save_user(user)
        store.add_audit(
            action="change_password",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
        )
    return MessageResponse(message="Password changed")


@router.post("/keep-password", response_model=MessageResponse)
def keep_password(
    user: User = Depends(get_current_user),
    store: Store = Depends(get_db),
):
    """One-time: employee keeps the password set by admin / invite."""
    if not user.must_choose_password:
        return MessageResponse(message="No password choice pending")
    user.must_choose_password = False
    with transaction():
        store.save_user(user)
        store.add_audit(
            action="keep_password",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
        )
    return MessageResponse(message="Password kept")
