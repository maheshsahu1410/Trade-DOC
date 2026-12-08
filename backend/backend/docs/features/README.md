# Feature docs (living)

These files describe **what the product does today**. When you change behavior in code, **update the matching MD in the same PR/session**.

| Doc | Covers |
|-----|--------|
| [TRADES.md](./TRADES.md) | Trade entity, ACL, APIs, UI |
| [ORG_RBAC.md](./ORG_RBAC.md) | Org-configurable roles/visibility at register + Settings |
| [ATTESTATION.md](./ATTESTATION.md) | Sepolia on-chain attest / verify |
| [OCR_EXTRACT.md](./OCR_EXTRACT.md) | Upload, classify, extract, line items |
| [DISCREPANCY.md](./DISCREPANCY.md) | Domain rule packs + cross-doc discrepancy checks (deterministic v1 shipped; `.docx` memo pending) |
| [UX.md](./UX.md) | Progress bars, motion, shadcn/ui standards |
| [INTERBANK_SHARE.md](./INTERBANK_SHARE.md) | Counterparty share links + public Sepolia verify |
| [DOC_PARTY_UPLOAD.md](./DOC_PARTY_UPLOAD.md) | Shared vs dual seller/buyer uploads (UCP / Incoterms sources) |

**Primary runtime code:** `backend/` (FastAPI) and `frontend/` (Next.js). Contracts live in `contracts/` (mirrored under `packages/contracts/`).

`apps/api` and `apps/web` are optional mirrors — do not treat them as the source of truth. Port changes into `backend/` / `frontend/` first.
