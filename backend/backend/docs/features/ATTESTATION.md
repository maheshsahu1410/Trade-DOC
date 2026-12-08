# Attestation (blockchain)

Status: **implemented** — require on-chain by default

- Env: `CHAIN_RPC_URL`, `ATTESTATION_CONTRACT_ADDRESS`, `ATTESTER_PRIVATE_KEY`, `REQUIRE_ONCHAIN_ATTESTATION=true`
- Service: `backend/app/services/attestation.py`
- Record id: `sha256(pack_id:result_hash)` so re-OCR can re-attest
- Endpoints:
  - `POST /packs/{id}/attest`, `GET /packs/{id}/verify-onchain`, `GET /attestation/status`
  - `POST /trades/{id}/attest` — attest every approved pack in the trade, mark trade `attested`
- UI: case Integrity panel + trade **Attest trade** button + Etherscan links
- Inter-bank: create share link after attest; public `/verify` and `/share/[token]` — see [INTERBANK_SHARE.md](./INTERBANK_SHARE.md)
