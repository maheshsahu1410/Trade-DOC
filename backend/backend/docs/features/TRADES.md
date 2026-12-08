# Trades

Status: **implemented (v1)** — 2026-09-29

## Idea

A **Trade** is a bank project for one LC presentation (e.g. “Trade 1” / “VW shipment”). Documents (packs) belong to a trade. Employees see only trades they created or are assigned to, unless org RBAC allows all.

## Data model

`trades` collection (`Trade` in `apps/api/app/models/entities.py`):

- `name`, `organization_id`, `created_by_user_id`, `assignee_ids[]`
- `domain`: electronics | engineering | oil | general — selects LC rule pack
- `discrepancies[]`: last run findings from `domain_rules`
- `status`: draft | processing | needs_review | approved | attested | closed
- progress fields for realtime UI

`trade_packs.trade_id` links uploads into a trade.

## APIs

| Method | Path | Who |
|--------|------|-----|
| GET | `/api/v1/trades` | members (ACL filtered) |
| POST | `/api/v1/trades` | operator+ (body includes `domain`) |
| GET | `/api/v1/trades/{id}` | accessible members (+ rule_pack, checklist, discrepancies) |
| GET | `/api/v1/trades/{id}/rule-pack` | accessible members |
| POST | `/api/v1/trades/{id}/run-discrepancy` | operator+ |
| GET | `/api/v1/trades/{id}/discrepancy-memo` | accessible members (`.docx`) |
| POST | `/api/v1/trades/{id}/attest` | admin+ (attest all approved packs, mark trade attested) |
| POST | `/api/v1/trades/{id}/assign` | admin+ |

Upload pack with `trade_id` form field: `POST /api/v1/packs`.

## ACL

See [ORG_RBAC.md](./ORG_RBAC.md). Helper logic in `apps/api/app/api/trades.py`.

## UI

- `/trades` — list + create (domain select)
- `/trades/[id]` — rule pack, checklist, upload, run discrepancy, documents
- Sidebar nav: Trades

## Indexes

- `trades_org_created`, `trades_org_creator`, `trades_org_assignees`
- `trade_packs_org_trade`
