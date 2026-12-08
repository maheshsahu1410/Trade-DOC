# Inter-bank attestation sharing

Status: **implemented (v1)**

## Problem

Sepolia stores **hashes only**. Bank B still needs a controlled way to:
1. Receive the PDF (or verify a PDF they already received offline)
2. See `record_id` / tx / hashes
3. Prove integrity against the chain

## What we built

### A. Time-limited pack shares (Bank A → Bank B)

| Method | Path | Auth |
|--------|------|------|
| POST | `/api/v1/packs/{id}/shares` | reviewer+ ; pack must be **attested** |
| GET | `/api/v1/packs/{id}/shares` | member |
| POST | `/api/v1/packs/{id}/shares/{share_id}/revoke` | reviewer+ |
| GET | `/api/v1/shares/{token}` | **public** — metadata + hashes |
| GET | `/api/v1/shares/{token}/download` | **public** if `allow_download` |

Share properties: recipient email/org name, TTL (default `PACK_SHARE_TTL_DAYS=14`), download flag, revoke, access count, audit (`pack_share_create|view|download|revoke`).

Raw token returned **once** at create; only SHA-256 of token is stored.

UI: Case → Blockchain integrity → **Share with counterparty bank**. Redeem: `/share/[token]`.

### B. Public verify-by-file (offline PDF + record id)

| Method | Path | Auth |
|--------|------|------|
| POST | `/api/v1/attestation/verify-file` | **public** |

Upload PDF (+ optional `record_id`, `result_hash`). API computes SHA-256 and compares to Sepolia `getRecord`. UI: `/verify`.

## What we still do not do

- Put PDF bytes on-chain
- Auto multi-tenant “join my Trade as Bank B org” workspace (future: org-to-org ACL on Trade)

## Data

Collection `pack_shares` (`PackShare` in `entities.py`).
