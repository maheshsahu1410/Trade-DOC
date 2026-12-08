# Organization RBAC

Status: **implemented (v1)** — 2026-09-29

## Idea

Each bank is an **Organization**. The owner configures access when creating the org, and can edit later in Settings.

## Settings (`Organization.rbac`)

| Field | Values | Meaning |
|-------|--------|---------|
| `employee_trade_visibility` | `assigned` (default) \| `all` | Employees see only assigned/created trades, or all org trades |
| `admin_sees_all_trades` | bool (default true) | Owner/admin see every trade in the org |
| `require_maker_checker` | bool (default true) | Four-eyes: uploader cannot approve their own pack (**owners** may self-approve for solo orgs) |
| `employees_can_invite` | bool (default false) | Reserved for invite policy |

System permission ranks remain: `owner > admin > reviewer > operator`.

## Custom roles (owner)

Owners can define **custom role labels** on the organization (`Organization.custom_roles`). Each custom role has:

| Field | Meaning |
|-------|---------|
| `id` | Stable id used in invites / memberships |
| `name` | Display name (e.g. “Trade Ops”) |
| `description` | Optional short hint |
| `base_role` | Inherited permission: `operator` \| `reviewer` \| `admin` (not `owner`) |

Memberships store:

- `role` — effective permission rank used by `require_role`
- `custom_role_id` — optional pointer to a custom role for display

## Maker–checker enforcement

When `require_maker_checker` is true, `POST /api/v1/packs/{id}/approve` returns **403** if `ctx.user.id == pack.created_by_user_id`, unless the actor is an **owner** (solo-org / break-glass). Approval stores `approved_by_user_id`.

## APIs

| Method | Path | Who |
|--------|------|-----|
| POST | `/api/v1/auth/register` | body includes RBAC fields |
| GET | `/api/v1/orgs/settings` | any member |
| PATCH | `/api/v1/orgs/settings` | admin+ |
| GET | `/api/v1/orgs/roles` | any member (invite dropdown) |
| POST | `/api/v1/orgs/roles` | owner |
| PATCH | `/api/v1/orgs/roles/{id}` | owner |
| DELETE | `/api/v1/orgs/roles/{id}` | owner |
| POST | `/api/v1/orgs/invite` | admin+ (or operator+ when `employees_can_invite`); `role` = system key or custom role id |
| GET | `/api/v1/orgs/dashboard` | admin+ |

## UI

- Register: “Access policy” section
- Settings: edit RBAC toggles, **Custom roles** (owner), **Add employee** (role dropdown includes custom roles), Employees list
- Dashboard: KPIs
