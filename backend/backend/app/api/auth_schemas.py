from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.entities import OrgRole


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str = Field(min_length=1, max_length=255)
    organization_name: str = Field(min_length=1, max_length=255)
    swift_bic: str | None = Field(default=None, max_length=32)
    bank_code: str | None = Field(default=None, max_length=32)
    branch_name: str | None = Field(default=None, max_length=255)
    # Org RBAC policy chosen at create-organization time (editable later in Settings)
    employee_trade_visibility: str = Field(default="assigned", description="assigned | all")
    admin_sees_all_trades: bool = True
    require_maker_checker: bool = True
    employees_can_invite: bool = False


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    message: str
    # Present only in development when SMTP is unset — so local testing works.
    reset_url: str | None = None


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8)


class VerifyEmailRequest(BaseModel):
    token: str


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


class KeepPasswordRequest(BaseModel):
    """Dismiss the one-time first-login password prompt without changing the password."""


class MessageResponse(BaseModel):
    message: str


class MembershipOut(BaseModel):
    organization_id: str
    organization_name: str
    organization_slug: str
    swift_bic: str | None = None
    bank_code: str | None = None
    branch_name: str | None = None
    role: OrgRole
    custom_role_id: str | None = None
    role_label: str | None = None


class UserOut(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    is_active: bool
    email_verified: bool
    must_choose_password: bool = False
    created_at: datetime | None
    memberships: list[MembershipOut]


class InviteRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    # System role (operator|reviewer|admin|owner) or a custom role id from the org.
    role: str = Field(default="operator", min_length=1, max_length=64)
    password: str | None = Field(default=None, min_length=8)


class InviteResponse(BaseModel):
    user_id: str
    email: EmailStr
    role: OrgRole
    custom_role_id: str | None = None
    role_label: str | None = None
    temporary_password: str | None = None
    created_new_user: bool