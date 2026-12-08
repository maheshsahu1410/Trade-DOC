"""Lightweight ACL helper tests for trade visibility."""

from __future__ import annotations

from types import SimpleNamespace

from app.models.entities import OrgRole, OrgRbacSettings


def _sees_all(role: OrgRole, rbac: OrgRbacSettings) -> bool:
    if role in {OrgRole.owner, OrgRole.admin}:
        return bool(rbac.admin_sees_all_trades)
    return rbac.employee_trade_visibility == "all"


def _can_access(role: OrgRole, rbac: OrgRbacSettings, trade, user_id: str) -> bool:
    if _sees_all(role, rbac):
        return True
    if trade.created_by_user_id == user_id:
        return True
    return user_id in (trade.assignee_ids or [])


def test_employee_assigned_only():
    rbac = OrgRbacSettings(employee_trade_visibility="assigned", admin_sees_all_trades=True)
    trade = SimpleNamespace(created_by_user_id="u1", assignee_ids=["u2"])
    assert _can_access(OrgRole.operator, rbac, trade, "u2") is True
    assert _can_access(OrgRole.operator, rbac, trade, "u3") is False
    assert _can_access(OrgRole.admin, rbac, trade, "u3") is True


def test_employee_sees_all():
    rbac = OrgRbacSettings(employee_trade_visibility="all", admin_sees_all_trades=True)
    trade = SimpleNamespace(created_by_user_id="u1", assignee_ids=[])
    assert _can_access(OrgRole.operator, rbac, trade, "u9") is True
