"""Unit tests for owner-defined custom org roles."""

from app.api.orgs import resolve_invite_role
from app.models.entities import CustomOrgRole, Organization, OrgRole
from fastapi import HTTPException
import pytest


def _org_with_roles() -> Organization:
    return Organization(
        name="Bank",
        slug="bank",
        custom_roles=[
            CustomOrgRole(
                id="role-checker",
                name="Doc Checker",
                description="LC review only",
                base_role=OrgRole.reviewer,
            )
        ],
    )


def test_resolve_system_role():
    org = _org_with_roles()
    role, custom_id, label = resolve_invite_role(org, "operator")
    assert role == OrgRole.operator
    assert custom_id is None
    assert "Operator" in label


def test_resolve_custom_role():
    org = _org_with_roles()
    role, custom_id, label = resolve_invite_role(org, "role-checker")
    assert role == OrgRole.reviewer
    assert custom_id == "role-checker"
    assert label.startswith("Doc Checker")


def test_resolve_unknown_role():
    org = _org_with_roles()
    with pytest.raises(HTTPException) as exc:
        resolve_invite_role(org, "not-a-role")
    assert exc.value.status_code == 400
