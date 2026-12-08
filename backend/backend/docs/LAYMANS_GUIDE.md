# TradeDoc — Layman’s Guide (blockchain-first)

Short picture of what this project is now.

---

## What are we building?

A **blockchain-backed trade document workbench**.

OCR and review exist so a human can trust the extraction. The **finish line** is on-chain attestation: fingerprints of the PDF and of the extracted result are written to a smart contract on **Sepolia**.

Think: **read → review → stamp on the public ledger**.

---

## Why blockchain is central here

Without the chain, this is “just OCR.” For this BCT project, the chain is the product’s proof layer:

1. Hash the exact PDF bytes  
2. Hash the structured extraction  
3. After human approve, **Attest on-chain**  
4. Anyone can open the Sepolia tx / contract and later verify the hashes still match  

Mock receipts are off by default (`REQUIRE_ONCHAIN_ATTESTATION=true`). If the chain is not configured, attest fails with a clear error instead of silently faking success.

---

## What problem does the rest of the stack solve?

Banks still open LC packs (invoice, packing list, BL, certificates) and re-type fields. Mistakes delay payment.

So we also:

- Let the user **declare** the document type (or auto-detect)  
- Extract fields (including line items)  
- Support **seller PDF vs buyer PDF** compare on a shared deal  
- Flag declared-vs-detected type mismatches  

Those steps feed a trustworthy payload into the blockchain stamp. They are not a replacement for the stamp.

---

## Terms

| Term | Meaning |
|------|---------|
| **Sepolia** | Free Ethereum **test** blockchain used here |
| **Ledger** | Shared history of records that is hard to rewrite quietly |
| **Smart contract** | `DocumentAttestation` — stores hashes only, never the PDF |
| **Attestation** | Writing those hashes + getting a transaction receipt |

---

## Upload flow

```text
Create organization (set access policy)
    ↓
Create Trade + pick goods domain (electronics / engineering / oil / general)
    ↓
Upload docs into Trade (declare type)
    ↓
OCR + classify + extract (live progress)
    ↓
Run domain LC rule pack (core UCP checks + domain extras)
    ↓
Human review / approve
    ↓
Attest on Sepolia  ← product completion
    ↓
Verify on-chain / open Etherscan
```

Domain rule packs: core LC documentary checks are the same (UCP/ISBP-style); extras differ (e.g. electronics may need BIS/WPC). See [`features/DISCREPANCY.md`](./features/DISCREPANCY.md).

Synthetic test PDF prompts: [`TEST_DATASET_PROMPTS.md`](./TEST_DATASET_PROMPTS.md).

Living feature docs for new sessions: [`backend/docs/features/`](./features/README.md).

---

## One sentence

**We turn trade PDFs into reviewed structured data, then lock their fingerprints on Sepolia so the approved version is publicly checkable.**
