# Blockchain: why we use it, and what we are / are not doing

## What we do today

1. OCR PDF → structured fields (digital copy of paper).
2. Human reviews / approves.
3. On Sepolia we store **two hashes only**:
   - `docHash` = SHA-256 of the exact PDF bytes  
   - `resultHash` = SHA-256 of the approved extraction  
4. Anyone with the `record_id` (or Etherscan tx) can later prove: “this PDF + this extraction were attested at this time by this attester.”

We do **not** put the PDF, PII, or extracted fields on-chain. That is intentional (cost, privacy, GDPR, bank secrecy).

## Why blockchain (for this BCT scope)

Without the chain, TradeDoc is “OCR + a private database.” With attestation:

- **Integrity:** If someone swaps the PDF later, the hash no longer matches.
- **Non-repudiation of a version:** Bank A can show Bank B (or an auditor) the Sepolia record and say “we attested *this* byte-exact file and *this* result.”
- **Shared truth without shared storage:** Both banks do not need the same MongoDB; they only need the same public record + a copy of the file they already received through normal channels (SWIFT, email, portal).

So blockchain here is a **stamp / notary**, not a document vault.

## Would “make the attested file accessible to another bank” make sense?

**Partially — but not by putting the file on-chain.**

What makes sense for inter-bank:

| Approach | Sense? | Status in our app |
|----------|--------|-------------------|
| Share PDF offline / portal + give the other bank the **tx / record_id** to verify hashes | **Yes — classic** | Verify UI exists; no “send to Bank B” product yet |
| Encrypt PDF off-chain, put only ciphertext CID + hash on-chain (IPFS etc.) | Possible later | **Not built** |
| Put PDF bytes on Ethereum | **No** — expensive, public, leaks trade data | Correctly avoided |
| Role-gated download: Bank B org invited into same TradeDoc tenant | Useful SaaS feature | **Not built** (orgs are isolated) |
| Trade-level attest covering whole seller+buyer packs | Useful | **Shipped** (`POST /trades/{id}/attest`) |

**Recommendation for synopsis:** Position attestation as *proof of integrity for a presentation version*. Counterparty **share links + public verify** are implemented — see [`features/INTERBANK_SHARE.md`](./features/INTERBANK_SHARE.md). Org-to-org shared Trade workspace remains a later enhancement.

## Are we doing the full seller vs receiver compliance use case?

| Capability | Today |
|------------|--------|
| Seller PDF vs Buyer PDF compare (field match) | **Yes** — Upload compare mode |
| Multi-document LC pack checklist + discrepancy rules by domain | **Yes** — Trades + domain rule packs |
| One big PDF containing invoice+LC+BL+certs for each party | **Supported for OCR**; page-level classify; compare works best when both sides use the same DEAL CARD |
| Cross-bank access to the private attested file via chain alone | **No** — need an intentional sharing feature |

Test prompts for one seller pack PDF + one receiver pack PDF (all docs inside each file): [`TEST_DATASET_PROMPTS.md`](./TEST_DATASET_PROMPTS.md) section **Seller pack vs Receiver pack**.
