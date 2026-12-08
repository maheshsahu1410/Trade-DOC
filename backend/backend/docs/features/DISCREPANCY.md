# Discrepancy engine

Status: **shipped (deterministic v1 + .docx memo)**

## What it does

When you create a **Trade**, you pick a **goods domain** (`electronics` | `engineering` | `oil` | `general`).
That selects a **rule pack** (`app/services/domain_rules.py`):

| Layer | Same across domains? | What it checks |
|-------|----------------------|----------------|
| Core UCP/ISBP-inspired | **Yes** | Required core docs + cross-doc field consistency (`amount`, `seller`, `buyer`, ports, `lc_number`, …) |
| Domain extras | **No** | Electronics: BIS/WPC checklist; engineering/oil: different required docs / guidelines |

**Answer for product:** Core LC rules are the same (UCP 600 / ISBP practice). Domain changes *which supporting certificates and guidelines* apply — e.g. electronics often need BIS/WPC; oil often needs Q&Q. Users must pick domain at trade create so the UI shows the right pack.

## API

- `GET /api/v1/trades/{id}` — includes `rule_pack`, `doc_checklist`, `discrepancies`
- `GET /api/v1/trades/{id}/rule-pack`
- `POST /api/v1/trades/{id}/run-discrepancy` — runs checks, stores findings on the Trade
- `GET /api/v1/trades/{id}/discrepancy-memo` — download `.docx` memo (`python-docx`)

## Frontend

Trade detail shows:

1. Rule pack summary + guidelines
2. Required-doc checklist (Present / Missing)
3. **Run checks** → discrepancy findings list
4. **Download memo** / **Attest trade**

## Not yet

- LLM narrative explanations per finding
- Full LC 46A/47A clause parsing against presentation docs
