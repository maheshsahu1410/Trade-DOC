# TradeDoc — Product Ideas, Design Changes & Open Questions

> **Living document** — updated as new ideas, corrections, or design decisions are made.  
> Each session's thinking goes in a dated section. Oldest at bottom, newest at top.

---

## Session: 2026-10-01 (Night) — Bank Unique Identifiers (SWIFT BIC) & Bilateral In-App Invitation Security

**User Insight:**  
Sending raw invite links over unencrypted channels (email, chat, messaging apps) poses a serious corporate security risk. In real-world trade banking, every bank and branch has a unique identifier (such as a **SWIFT BIC** like `SCBLSGSGXXX` or national branch code). When an Issuing Bank invites a counterparty, it should specify the target bank's unique identifier and contact email. The target bank should be notified **directly inside TradeDoc** on their workbench, allowing one-click acceptance while cryptographically gating the trade so unauthorized third parties cannot claim it.

### Completed Architectural Upgrades:

1. **Bank Identity & Unique Identifiers (ISO 9362 SWIFT BIC & Branch Codes):**
   - Added `swift_bic`, `bank_code`, `branch_name`, and `contact_email` to `Organization` and `MembershipOut`.
   - Auto-generates fallback Bank Identifiers (e.g. `BNK-XXXXXX`) so every organization is uniquely identified.
   - Updated Registration (`/register`) to capture Bank SWIFT BIC & Branch Codes upon onboarding.
   - Added a **Bank Network Identifiers** card in Settings (`/settings`) for viewing and updating bank profile credentials.

2. **Registered Bank Directory (`GET /api/v1/orgs/bank-directory`):**
   - Provides a verified network directory of registered counterparty banks.
   - Trade creation and invite forms can search and select counterparty banks directly.

3. **In-App Bilateral Dispatch (`GET /api/v1/trades/incoming-invites` & `POST /api/v1/trades/{id}/accept-invite`):**
   - Replaced raw link distribution with direct in-software bilateral routing.
   - When an Issuing Bank dispatches an invite, the Advising Bank sees an **"Incoming Bilateral Trade Invitations"** alert card directly on their Trades workbench (`/trades`).
   - One-click **"Accept & Join as Advising Bank"** links the bank organization directly to the trade without needing manual link transmission.

4. **Cryptographic & Role Security Gating:**
   - `Trade` stores `target_advising_bank_bic`, `target_advising_bank_org_id`, and `target_advising_bank_name`.
   - Both `/accept-invite` and `/join-by-invite` enforce strict authorization:
     - If the user's organization does not match the target bank's SWIFT BIC or Org ID, the request is rejected with `403 Forbidden` (`Bank Identity Security Alert`).
     - Prevents rogue third parties or intercepted links from accessing confidential trade finance presentations.

---

## Session: 2026-09-30 (Late)

---

### Big Idea: Co-Signed Document Verification + Tolerance-Based Discrepancy Detection

**Proposed by:** User
**Status:** Excellent insight — partially handled today, major upgrade needed

---

#### The Real Scenario the User Described

```
Seller creates document (e.g. Test Certificate / Q&Q / Commercial Invoice)
           |
      Seller signs it
           |
      Sends to Buyer
           |
      Buyer signs it and sends back
           |
   NOW BOTH PARTIES HOLD THE SAME DOCUMENT — signed by BOTH
           |
   ⚠️ This is where scams happen ⚠️
   Someone changes a value AFTER both signed
   (typing mistake OR deliberate fraud)
           |
   Both banks upload their copy into TradeDoc
           |
   System compares them field by field
           |
   EVEN SMALL CHANGES get flagged
           |
   Both banks notified simultaneously
   (neither bank has information the other does not)
```

---

#### Why This Matters — What Happens Without the System

Without TradeDoc, a fraudster can:
- Change `$500,000` to `$5,000,000` on one party's copy after both sign.
- Change a test result value from `12.4%` to `11.8%` (within legal tolerance — harder to detect).
- Change a port name, a shipment date, or a quantity subtly.

The receiving bank used to manually re-read every field on every page of every document.
With high volumes and time pressure, small changes get missed.

**TradeDoc cuts detection time from days to seconds.**

---

#### What Currently Exists in the System (v1)

The current `run_trade_discrepancies()` function in `domain_rules.py` does:

- Compares fields (`amount`, `seller`, `buyer`, `lc_number`, `vessel`, ports...) across documents.
- Flags `FIELD_MISMATCH` with severity `high` or `medium`.
- Result: binary — either values are identical (pass) or different (flag).

**What is MISSING:**
1. It compares across DIFFERENT document types (e.g., invoice amount vs BL amount).
2. It does NOT compare the SAME document type uploaded by BOTH seller and buyer.
3. It has NO concept of regulatory tolerance bands.
4. It does NOT notify both banks simultaneously when a discrepancy is found.
5. It does NOT distinguish: "deliberate tampering" vs "typing error" vs "within tolerance change."

---

#### The New Feature: Bilateral Document Comparison with Tolerance Engine

**Name proposal:** `BILATERAL_COMPARE` check (in addition to existing `FIELD_MISMATCH`)

```
Seller uploads:  Commercial Invoice  →  seller_pack
Buyer uploads:   Commercial Invoice  →  buyer_pack
                       ↓
          SHA-256 hash comparison first:
          - Hashes match → VERIFIED_IDENTICAL (no further check needed)
          - Hashes differ → Run field-by-field comparison
                       ↓
          For each field that differs:
          - Is it a TEXT field?     → String comparison → flag if any change
          - Is it a NUMERIC field?  → Apply tolerance band
                       ↓
          Tolerance Classification:
          - |seller_val - buyer_val| = 0          → MATCH
          - |diff| within regulatory tolerance    → TOLERANCE_FLAG (warn, manual review, can still proceed)
          - |diff| outside regulatory tolerance   → HARD_MISMATCH (block attest until resolved)
                       ↓
          Notify BOTH banks simultaneously
          (bilateral notification — information symmetry)
```

---

#### Tolerance Bands (Regulatory Reference)

| Document Type | Field | Tolerance Source | Allowed Band |
|---|---|---|---|
| Commercial Invoice | Amount | UCP 600 Article 30 | ±10% unless credit specifies otherwise |
| Commercial Invoice | Quantity (bulk) | UCP 600 Article 30(b) | ±5% if no packaging, no credit prohibition |
| Test Certificate / Q&Q | Measured values | Regulatory body (e.g. BIS IS 13252, oil ASTM) | Per-spec (e.g. ±0.4% to ±0.8% for specific parameters) |
| Packing List | Net weight | ISBP practice | Minor tolerance acceptable; gross differences flagged |
| Bill of Lading | Quantity/weight | UCP 600 Art 30 + transport doc practice | Same as invoice tolerance |

**Design decision:** Tolerance bands should be configurable per domain and per document type field,
not hardcoded. A config table in the database or in domain_rules.py per field.

---

#### Three Categories of Finding (New Severity Model)

Replace the current binary `high / medium / low` with:

| Category | Code | Meaning | Gate Effect |
|---|---|---|---|
| Verified Identical | `BILATERAL_MATCH` | Same file, same values | No block |
| Within Tolerance | `TOLERANCE_FLAG` | Numeric diff within regulatory band | Warn, manual review required, can still attest |
| Outside Tolerance | `HARD_MISMATCH` | Diff beyond regulatory band OR text change | Block attest until both banks acknowledge |
| Suspicious Pattern | `SUSPICIOUS_CHANGE` | Value changed but stays close to threshold (e.g. 10.001% → 9.999%) | Flag for fraud review |

---

#### The Bilateral Notification Model

When a discrepancy is found between seller's copy and buyer's copy:

1. **Both banks see the finding at the exact same time** (no information asymmetry).
2. Finding shows:
   - Which field changed.
   - Seller's value vs Buyer's value.
   - Whether it is within or outside tolerance.
   - Severity classification.
3. Both banks must ACKNOWLEDGE the finding before it can be marked resolved.
4. Either bank can raise a DISPUTE on a finding.
5. Only after all findings are either RESOLVED or ACKNOWLEDGED can attestation proceed.

This mirrors the SWIFT MT799 / MT999 free-format exchange between banks in real trade —
both sides communicate discrepancy findings before honor or refusal.

---

#### What Needs to Be Built

**Backend Changes:**

1. New function `run_bilateral_comparison(seller_pack, buyer_pack, domain)` in `domain_rules.py`:
   - Takes two packs of the same document type (one seller, one buyer).
   - Returns list of `BILATERAL_COMPARE` findings with tolerance classification.

2. New tolerance config structure (add to `domain_rules.py`):
   ```python
   FIELD_TOLERANCES = {
       "amount":    {"type": "percent", "band": 10.0},   # UCP 600 Art 30
       "quantity":  {"type": "percent", "band": 5.0},    # UCP 600 Art 30(b)
       "net_weight": {"type": "percent", "band": 5.0},
       # Test cert fields (domain-specific, set per domain):
       "moisture_content":  {"type": "absolute", "band": 0.5},
       "ash_content":       {"type": "absolute", "band": 0.4},
       "density":           {"type": "percent",  "band": 1.0},
   }
   ```

3. New API endpoint: `POST /api/v1/trades/{id}/bilateral-compare`
   - Runs comparison for all doc types where both seller and buyer packs exist.

4. New finding status field: `acknowledged_by_buyer`, `acknowledged_by_seller`.

5. Attest gate upgrade: block if any `HARD_MISMATCH` findings unacknowledged by both parties.

**Frontend Changes:**

1. Document matrix row shows a new column: `Comparison Status`.
   - GREEN checkmark: `BILATERAL_MATCH` (hashes identical).
   - YELLOW warning: `TOLERANCE_FLAG` (within band, needs acknowledgement).
   - RED flag: `HARD_MISMATCH` (outside tolerance, block attest).

2. Finding card in Discrepancy view shows:
   - Seller value / Buyer value / Difference / Tolerance band.
   - "Acknowledge" button (each bank acknowledges separately).
   - "Raise Dispute" button.

3. Notification banner on Seller's Bank dashboard when Buyer's Bank flags a discrepancy.

---

#### Example: Test Certificate Scam Caught by System

```
Seller's copy:   Moisture Content = 12.4%
Buyer's copy:    Moisture Content = 11.8%
Difference:      0.6%
BIS tolerance:   ±0.5% allowed

Result:
  → HARD_MISMATCH (0.6% > 0.5% tolerance)
  → System flags it
  → Both banks notified simultaneously
  → Attest BLOCKED
  → Human review required from both sides
  → Either: typo corrected and re-uploaded, or fraud escalated

Without system: bank officer reads both certificates manually,
                may miss 12.4 vs 11.8 under time pressure.
With system:    caught in milliseconds.
```

---

#### What Does NOT Change

- The blockchain still stores HASHES only (not the document content).
- Once both banks agree and acknowledge all findings, attestation proceeds normally.
- The public /verify endpoint still works — anyone with the PDF can verify it.
- SHA-256 file hash check still runs first (cheapest operation, catches byte-identical files immediately).

---

#### Open Questions from This Idea

| # | Question | Decision Needed |
|---|----------|-----------------|
| 1 | Who sets the tolerance bands — the system default, or the LC terms per trade? | LC 47A (additional conditions) often overrides UCP defaults |
| 2 | Should tolerance bands be editable by Buyer's Bank admin per trade? | Configurable per trade vs global config |
| 3 | If a TOLERANCE_FLAG exists, can one bank attest and the other can't? | Need joint acknowledgement policy |
| 4 | Should "suspicious pattern" (value nudged just under threshold) trigger a separate alert type? | Fraud detection pattern |
| 5 | Should the system log who acknowledged what and when, on the blockchain? | Adds audit trail to on-chain record |

---

*Added: 2026-09-30 (late session)*

---

## Session: 2026-09-30 (Earlier)

---

### Big Idea: Two-Bank Access Model

**Proposed by:** User  
**Status:** Correct in intent — needs implementation design below

---

#### The Real-World Flow (How International Trade Works)

```
[Buyer]  ←— applies to →  [Buyer's Bank / Issuing Bank]
                                     |
                        Issues the Letter of Credit
                                     |
                                     ↓
                        [Seller's Bank / Advising Bank]
                                     |
                        Advises/Confirms LC to Seller
                                     ↓
                              [Seller ships goods]
                                     |
                          Presents document pack
                              (invoice, BL, certs...)
                                     ↓
                        [Seller's Bank checks docs]
                                     |
                         Sends to [Buyer's Bank]
                                     |
                         Buyer's Bank approves and pays
```

---

#### What the User Correctly Identified

1. **Buyer's Bank (Issuing Bank) = Primary Controller**
   - YES. The buyer's bank issues the Letter of Credit.
   - Buyer's Bank creates the Trade and defines the LC requirements.

2. **LC is SHARED — one file for both sides**
   - YES. Already handled as upload_mode = "shared" in the current system.

3. **Some Documents are the SAME (no two uploads needed)**
   - YES. Commercial Invoice, Bill of Lading, Certificate of Origin are
     prepared by the Seller and presented once.
   - We use "dual" mode to catch any version differences — they SHOULD be
     identical; if they are not, that is a discrepancy.

4. **Some Documents Legitimately Differ Between Parties**
   - YES. BIS / Test / Q&Q / Insurance certificates can genuinely differ.
   - Seller commissions their own inspector; buyer may commission separately.
   - Insurance: FOB/FCA = buyer insures; CIF/CIP = seller insures.
   - These correctly use dual upload mode.

5. **Seller's Bank Can Only See Their Side**
   - CORRECT in intent — NOT yet implemented.
   - Today: single org model. No multi-tenant Trade access yet.

6. **Both Banks Must Approve Before Attestation**
   - CORRECT and important.
   - Today: only Buyer's Bank approves. Seller's Bank approval is not yet required.
   - MISSING: joint sign-off before attest.

---

#### Corrections / Clarifications

| What User Said | Correction |
|----------------|------------|
| "Buyer has main control" | YES. But Seller presents the documents — seller's bank uploads seller-side docs. Buyer's bank has oversight. |
| "Commercial invoice is same for both" | Should be same — dual mode is to catch when it isn't. Seller's version is authoritative. |
| "Buyer bank uploads all docs" | In real trade: Seller's Bank gathers docs from Seller and forwards to Buyer's Bank. In future: two orgs upload their respective sides. |
| "Seller sees verification is ongoing" | Correct intent — not implemented yet. Future read-only feed for Seller's Bank. |

---

### Planned Changes / Feature Ideas

#### Priority 1 — Architecture (Design Before Code)

**P1-A: Two-Org Trade Access Model**
- Trade needs two org fields:
  - `issuing_bank_org_id` (Buyer's Bank) — full control
  - `advising_bank_org_id` (Seller's Bank) — invited, sees seller columns only
- New org-to-org invite mechanism required.

**P1-B: Per-Column Access Control**
- Seller's Bank org → can only upload into seller column cells.
- Buyer's Bank org → can upload into both columns (master examiner).
- Both orgs can VIEW the full document matrix.

**P1-C: Dual Approval Gate Before Attestation**
- Pack must be approved by someone from BOTH orgs before Attest unlocks.
- Currently: only one org approves.
- This is the "joint sign-off" that matches documentary credit examination.

**P1-D: Seller-Side Read-Only Progress Feed**
- Seller's Bank dashboard shows status:
  "Commercial Invoice — Under examination by Buyer's Bank"
- Mirrors SWIFT examination updates in real trade.

---

#### Priority 2 — Document Logic

**P2-A: Smart Hash-Match (Skip Double OCR)**
- If seller and buyer upload byte-identical files:
  - SHA-256 hashes match → mark as verified_identical, skip OCR.
- If hashes differ → run discrepancy check between the two versions.

**P2-B: LC-Driven Checklist Auto-Population**
- When LC is uploaded, parse Article 46A "Documents Required" field.
- Auto-add those document types to the Trade checklist.
- Today: user adds document types manually.

**P2-C: Dual Blockchain Attestation**
- Record Buyer's Bank attester address (already done).
- Also record Seller's Bank attester address as second signature.
- Both banks' sign-offs visible on Etherscan.
- Requires smart contract update.

---

#### Priority 3 — UX

**P3-A: Trade Status for Two-Bank Flow**
```
Draft → LC Uploaded → Seller Docs Submitted →
Under Examination → Buyer Approved → Seller Approved →
Attested → Closed
```

**P3-B: Party-Specific Discrepancy Views**
- Buyer's Bank sees: "Seller's invoice amount does not match LC terms."
- Seller's Bank sees: "Your invoice amount does not match the LC."

---

### Open Questions

| # | Question | Status | Decision Needed |
|---|----------|--------|-----------------|
| 1 | Seller's Bank: register on TradeDoc or just get a share link? | Share link exists | Full org = two-org model; share link = lightweight |
| 2 | Who invites Seller's Bank? Buyer's Bank admin or auto on trade create? | Not designed | Needs decision |
| 3 | Should both bank wallet addresses be recorded on-chain? | One attester today | Dual-signature needs contract change |
| 4 | What if Seller's Bank disputes the examination result? | No flow today | Dispute resolution workflow needed |
| 5 | Should LC parsing auto-populate required docs from Article 46A? | Manual today | Needs LLM field for documents_required |
| 6 | Should shared docs (LC, COO) only be uploadable by Buyer's Bank? | Dual allowed today | Policy decision needed |

---

### What Is Already Working Correctly

- Letter of Credit is upload_mode = "shared" (one upload, both sides). Done.
- Seller/Buyer column matrix exists in the Trade detail UI. Done.
- Maker-checker dual approval within one org works (RBAC). Done.
- Discrepancy memo (.docx download) works. Done.
- Share links for counterparty (Seller's Bank) to verify docs. Done.
- Public blockchain verify at /verify for anyone. Done.
- Attestation fails safely if blockchain is not configured. Done.

---

### Implementation Status (Completed in Full)

1. **Two-Org Trade Model & Schema Specification**: [entities.py](file:///c:/Users/mahes/Desktop/BCT/backend/backend/app/models/entities.py)
   - `Trade` stores `advising_bank_org_id`, `advising_bank_name`, `counterparty_invite_token`, `counterparty_joined_at`, and dual bank approval fields (`buyer_approved_at`, `seller_approved_at`).
   - `custom_tolerances` dictionary supported per trade to override standard defaults.
   - Status: **DONE**

2. **Seller's Bank Invite and Join Flow**: [trades.py](file:///c:/Users/mahes/Desktop/BCT/backend/backend/app/api/trades.py), [join/page.jsx](file:///c:/Users/mahes/Desktop/BCT/frontend/frontend/src/app/trades/join/page.jsx)
   - `POST /api/v1/trades/{id}/invite-seller-bank`: generates secure 24-byte URL-safe invite token.
   - `POST /api/v1/trades/join-by-invite`: counterparty bank joins workspace with organization check.
   - Status: **DONE**

3. **Per-Party Column Upload Access Control**: [packs.py](file:///c:/Users/mahes/Desktop/BCT/backend/backend/app/api/packs.py), [trade-docs-table.jsx](file:///c:/Users/mahes/Desktop/BCT/frontend/frontend/src/components/trade-docs-table.jsx)
   - Backend enforces that Advising Bank (`is_advising and not is_issuing`) can only upload to `party="seller"` cells (raises 403 otherwise).
   - Frontend disables buyer upload and buyer clubbed actions for seller bank users with explanatory tooltips.
   - Status: **DONE**

4. **Dual Approval Gate Before Blockchain Attestation**: [trades.py](file:///c:/Users/mahes/Desktop/BCT/backend/backend/app/api/trades.py)
   - `POST /api/v1/trades/{id}/bank-approve`: formal party sign-off.
   - `attest_trade`: blocks attestation if advising bank has joined and either bank has not signed off.
   - Blocks attestation if any `HARD_MISMATCH` discrepancy remains unacknowledged by both banks.
   - Status: **DONE**

5. **Smart SHA-256 Match (Bypass Redundant OCR)**: [packs.py](file:///c:/Users/mahes/Desktop/BCT/backend/backend/app/api/packs.py)
   - If an uploaded document is byte-identical to a counterparty copy in the same trade, reuses extracted OCR pages and fields immediately.
   - `enqueue_process` and `process_sync` bypass re-processing for instant ready state.
   - Status: **DONE**

6. **LC Article 46A Auto-Populate Checklist**: [trades.py](file:///c:/Users/mahes/Desktop/BCT/backend/backend/app/api/trades.py)
   - When running discrepancy check on trade with an LC, scans Article 46A keywords ("commercial invoice", "packing list", "bill of lading", "certificate of origin", "test certificate", "insurance", "bis certificate") and auto-adds missing types to `extra_required_docs`.
   - Status: **DONE**

7. **Bilateral Document Comparison with Tolerance Engine**: [domain_rules.py](file:///c:/Users/mahes/Desktop/BCT/backend/backend/app/services/domain_rules.py)
   - Percentage tolerances (UCP 600 Art 30 ±10% for amount, Art 30(b) ±5% for quantity, weights ±5%).
   - Absolute decimal tolerances (BIS/ASTM test certs: moisture ±0.5%, ash ±0.4%, purity ±0.2%).
   - Finding classification: `BILATERAL_MATCH`, `TOLERANCE_FLAG`, `HARD_MISMATCH`, and `SUSPICIOUS_CHANGE` (90-100% boundary variance alert).
   - Status: **DONE**

8. **Bilateral Matrix Badges & Mutual Acknowledgment UI**: [trade-docs-table.jsx](file:///c:/Users/mahes/Desktop/BCT/frontend/frontend/src/components/trade-docs-table.jsx), [[id]/page.jsx](file:///c:/Users/mahes/Desktop/BCT/frontend/frontend/src/app/trades/[id]/page.jsx)
   - Matrix row displays dynamic status badges (`Identical`, `Within Tolerance`, `Exceeds Tolerance`, `Both Presented`, `Shared Doc`).
   - Party-specific acknowledge actions (`POST /api/v1/trades/{id}/discrepancies/{discrepancy_id}/acknowledge`) and dedicated `POST /api/v1/trades/{id}/bilateral-compare` endpoint.
   - Status: **DONE**

---

*Last updated: 2026-09-30*
*Session notes by: User + AGY*
