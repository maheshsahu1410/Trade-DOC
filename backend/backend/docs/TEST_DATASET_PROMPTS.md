# Synthetic LC test dataset — design + AI prompts

Use these prompts with ChatGPT / Claude / Gemini to generate **realistic but fake** trade documents as PDF/text. Then render to PDF (Word → PDF, or HTML → PDF). Keep one **shared deal identity** across a pack so cross-doc checks can pass or fail deliberately.

---

## Design principles

1. **One Trade = one LC presentation** under one goods domain.
2. Every pack shares: `LC number`, parties (seller/buyer), ports, currency, approx amounts.
3. Build **golden** packs (consistent) and **dirty** packs (1–3 planted discrepancies).
4. Keep each PDF **1–8 pages**. Do **not** generate 1000-page files — our pipeline caps at `MAX_PAGES_PER_PACK` (default 200) and expects you to split large presentations across multiple uploads in one Trade.
5. Mark every file `SYNTHETIC / FOR TESTING ONLY` in a footer so it cannot be mistaken for real banking docs.

---

## What each PDF is (name → scope)

| Filename pattern | Doc type (`declared_doc_type`) | Scope / what it must contain |
|------------------|--------------------------------|------------------------------|
| `01_letter_of_credit.pdf` | `letter_of_credit` | SWIFT-style MT700 excerpt: 20 LC no., 32B amount/currency, 43P/43T shipment, 44A/44B ports, 46A docs required, 47A additional conditions |
| `02_commercial_invoice.pdf` | `commercial_invoice` | Seller, buyer, invoice no., date, line items (part/HS/qty/price), totals, Incoterms, LC reference |
| `03_packing_list.pdf` | `packing_list` | Same parties + invoice ref; packages, gross/net weight, marks; quantities must match invoice (or deliberately diverge in dirty packs) |
| `04_bill_of_lading.pdf` | `bill_of_lading` | Ocean BL: shipper, consignee, vessel/voyage, POL/POD, container/seal, goods description, freight terms |
| `05_certificate_of_origin.pdf` | `certificate_of_origin` | Origin country, exporter, goods description, Chamber/authority stamp block (fake) |
| `06_insurance.pdf` | `insurance` | Cargo policy/certificate: insured value, voyage, coverage (ICC), policy no. |
| `07_bis_or_wpc.pdf` | `bis_certificate` | **Electronics only**: BIS CRS or WPC/ETA style certificate referencing model/HS |
| `08_qq_certificate.pdf` | `other` (or future `qq_certificate`) | **Oil only**: inspector quantity/quality certificate |
| `09_test_certificate.pdf` | `other` | **Engineering only**: NABL/ARAI-style conformity / test cert |

Suggested folder layout:

```
testdata/
  electronics_golden_01/
  electronics_dirty_01/
  electronics_clubbed_golden_01/
  oil_golden_01/
  oil_dirty_01/
  oil_clubbed_golden_01/
  engineering_auto_clubbed_golden_01/   # automobile seller/buyer packs below
  compare_invoice_*/                    # single-doc seller vs buyer pairs
```

---

## Shared deal card (paste into every prompt)

Use one fixed card per pack, e.g.:

```
DEAL CARD (keep identical unless this pack is intentionally dirty):
- LC number: LC/2026/TD-004821
- Currency / amount: USD 128,450.00
- Seller (beneficiary): Meridian Components Pte Ltd, Singapore
- Buyer (applicant): Bharat Circuit Systems Pvt Ltd, Pune, India
- Goods: Multilayer PCB assemblies, HS 8534.00
- Qty: 12,000 pcs
- POL: Singapore
- POD: Nhava Sheva, India
- Vessel / voyage: MV PACIFIC STAR / 26E09
- Invoice number: MCI-INV-88421
- Invoice date: 12 Mar 2026
- Incoterms: CIF Nhava Sheva
- Domain: electronics
FOOTER ON EVERY PAGE: "SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY"
```

---

## Master prompt — generate a full golden electronics pack

```
You are a trade-finance document specialist. Generate a COMPLETE synthetic Letter of Credit presentation pack for software OCR testing.

Constraints:
- All documents must be consistent with the DEAL CARD below (no contradictions).
- Output one document at a time as clean plain text laid out like a real PDF page (use monospace-friendly alignment, clear labels).
- Include realistic stamps/signature blocks as text (do not claim they are real).
- Every page footer: SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY
- Do not invent bank SWIFT addresses that look like real live banks; use fictional bank names (e.g. "Northern Trade Bank Ltd").

DEAL CARD:
[paste deal card]

Generate these documents in order, each under a clear heading with the filename:
1) 01_letter_of_credit.txt  (MT700-style fields 20, 31C, 32B, 39A, 41a, 43P, 43T, 44A, 44B, 45A, 46A, 47A, 71B)
2) 02_commercial_invoice.txt
3) 03_packing_list.txt
4) 04_bill_of_lading.txt
5) 05_certificate_of_origin.txt
6) 06_insurance.txt
7) 07_bis_certificate.txt  (BIS CRS style for PCB assemblies)

After all docs, print a MACHINE CHECKLIST JSON:
{
  "expected_doc_types": [...],
  "expected_fields": { "lc_number", "amount", "currency", "seller", "buyer", "ports", ... },
  "planted_discrepancies": []
}
```

---

## Prompt — dirty pack (amount / quantity mismatch)

```
Take the DEAL CARD and golden pack rules above, but plant EXACTLY these discrepancies:
1) Commercial invoice amount = USD 128,450.00
2) Bill of lading / packing list imply a different total or quantity (invoice qty 12,000; packing list qty 11,850)
3) Port of discharge on BL = "Mundra" while LC and invoice say "Nhava Sheva"

Keep seller/buyer/LC number identical otherwise.
At the end, output planted_discrepancies JSON listing each mismatch with left_doc, right_doc, field, left_value, right_value.
Filename prefix: electronics_dirty_qty_port_01_
```

---

## Prompt — missing required doc (electronics)

```
Generate the same DEAL CARD pack BUT omit BIS/WPC entirely.
All other docs consistent.
expected planted finding: MISSING_DOC bis_certificate and/or DOMAIN_COMPLIANCE.
```

---

## Prompt — engineering domain pack (single-doc set)

```
Same structure as the golden pack, but:
- Domain: engineering
- Goods: CNC spindle motors, HS 8501.xx
- Replace BIS with a fictional NABL test / conformity certificate (09_test_certificate.txt)
- 46A should require commercial invoice, packing list, BL, COO, insurance, test certificate
- No BIS/WPC docs
```

---

## Prompt — oil / commodity pack (single-doc set)

```
Domain: oil
Goods: Indian Standard Diesel, quantity in MT
Replace packing list emphasis with shore tank / inspector Q&Q certificate
Include BL, invoice, COO, insurance, 08_qq_certificate.txt
Plant one dirty variant where BL quantity (MT) disagrees with Q&Q certificate.
```

---

## Electronics — full domain packs (seller / buyer + Trade workbench)

Use these for **domain = electronics**. Upload either as separate PDFs on a Trade (row + Seller / + Buyer), or as **Clubbed PDF · Seller / Buyer** so OCR page-classify marks the checklist green.

### DEAL CARD — Electronics PCB corridor (India import)

```
DEAL CARD (electronics):
- LC number: LC/2026/ELE-009114
- Currency / amount: USD 128,450.00
- Seller (beneficiary / exporter): Meridian Components Pte Ltd, 18 Science Park Drive, Singapore 118226
  UEN 201234567K | IEC (demo) SG-MC-88421
- Buyer (applicant / importer): Bharat Circuit Systems Pvt Ltd, Hinjewadi Phase 2, Pune 411057, India
  GSTIN 27AABCB1234D1Z5 | IEC 0318091122
- Issuing bank (fictional): Northern Trade Bank Ltd, Pune
- Advising bank (fictional): Pacific Trade Bank Ltd, Singapore
- Goods: Multilayer PCB assemblies, HS 8534.00
  Line: PCB-ML-8L-FR4 — Qty 12,000 pcs @ USD 10.70 = USD 128,400.00
  Freight + insurance to CIF = USD 50.00 → Grand total USD 128,450.00
- Invoice number: MCI-INV-88421 | Invoice date: 12 Mar 2026
- Packing list number: MCI-PL-88421
- PO: BCS-PO-2026-441 | 28 Feb 2026
- Incoterms: CIF Nhava Sheva
- POL: Singapore | POD: Nhava Sheva, India
- Vessel / voyage: MV PACIFIC STAR / 26E09
- Containers: 2x40'HC FCL | Marks: BCS/PUNE/LC9114
- BIS CRS certificate (demo): R-41123456 for model PCB-ML-8L-FR4
- WPC / ETA (demo): ETA-2026-WPC-77881 (wireless module on board — include if LC 46A requires)
- Domain: electronics
FOOTER every page: SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY
```

### PROMPT E1 — Golden electronics pack (separate PDFs)

```
You are a trade-finance document specialist. Generate a COMPLETE synthetic electronics LC presentation pack for TradeDoc OCR testing.

Constraints:
- All documents consistent with the DEAL CARD (no contradictions).
- Output one document at a time as clean plain text (PDF-ready layout).
- Fictional banks only (Northern Trade Bank Ltd / Pacific Trade Bank Ltd).
- Footer every page: SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY

DEAL CARD:
[paste Electronics DEAL CARD]

Generate under clear filename headings:
1) 01_letter_of_credit.txt — MT700-style 20, 31C, 32B, 39A, 41a, 43P, 43T, 44A, 44B, 45A, 46A, 47A, 71B
   46A MUST require: commercial invoice, packing list, bill of lading, certificate of origin, insurance, BIS CRS (and optionally WPC/ETA).
2) 02_commercial_invoice.txt
3) 03_packing_list.txt
4) 04_bill_of_lading.txt
5) 05_certificate_of_origin.txt — origin Singapore / ASEAN form-style (fictional)
6) 06_insurance.txt — ICC (A) cargo, insured value ≥ CIF
7) 07_bis_certificate.txt — BIS CRS style referencing R-41123456 and model PCB-ML-8L-FR4
8) 07b_wpc_eta.txt — optional short WPC/ETA style for onboard wireless module

End with MACHINE CHECKLIST JSON:
{
  "domain": "electronics",
  "expected_doc_types": ["letter_of_credit","commercial_invoice","packing_list","bill_of_lading","certificate_of_origin","insurance","bis_certificate"],
  "expected_fields": ["lc_number","amount","currency","seller","buyer","invoice_number","port_of_loading","port_of_discharge","vessel"],
  "planted_discrepancies": []
}
```

### PROMPT E2 — Dirty electronics pack (planted findings)

```
Same DEAL CARD and document list as E1, but plant EXACTLY:
1) Invoice amount USD 128,450.00 ; packing list / BL imply qty 11,850 pcs (not 12,000)
2) BL port of discharge = "Mundra" while LC + invoice = "Nhava Sheva"
3) Omit BIS and WPC entirely (expect MISSING_DOC / DOMAIN_COMPLIANCE for electronics)

Keep LC number, seller, buyer, invoice number otherwise identical.
Filename prefix: electronics_dirty_qty_port_nobis_01_
End with planted_discrepancies JSON (field, left_doc, right_doc, left_value, right_value) plus missing_docs: ["bis_certificate"].
```

### PROMPT E3 — Electronics seller clubbed PDF (one multi-doc file)

```
Generate ONE synthetic multi-document PDF as plain text with <<<PAGE_BREAK>>> between sections for TradeDoc Trade upload: Clubbed PDF · Seller (party=seller, domain=electronics).

=== COVER / INDEX (page 1) ===
Title: SELLER DOCUMENTARY PRESENTATION PACK — ELECTRONICS (PCB)
Party: Seller / Exporter presentation
List documents with page ranges:
  1. Letter of Credit (MT700 excerpt)
  2. Commercial Invoice
  3. Packing List
  4. Bill of Lading
  5. Certificate of Origin
  6. Marine Cargo Insurance
  7. BIS CRS Certificate
State clearly: "Documents included: LC, Commercial Invoice, Packing List, Bill of Lading, Certificate of Origin, Insurance, BIS CRS."

Then generate each section in full matching DEAL CARD.
Clear section headers so page-classify OCR can detect doc types.
All KEY VALUES identical (golden).
Footer: SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY

DEAL CARD:
[paste Electronics DEAL CARD]

Filename: electronics_seller_clubbed_pack.txt
JSON end:
{
  "domain": "electronics",
  "party": "seller",
  "documents_included": ["letter_of_credit","commercial_invoice","packing_list","bill_of_lading","certificate_of_origin","insurance","bis_certificate"],
  "upload": { "is_clubbed": true, "party": "seller", "declared_doc_type": "auto" }
}
```

### PROMPT E4 — Electronics buyer clubbed PDF (golden + dirty variants)

```
Generate ONE synthetic multi-document PDF (<<<PAGE_BREAK>>>) for Clubbed PDF · Buyer (party=buyer), SAME electronics deal.

=== COVER ===
Title: BUYER / RECEIVING BANK WORKING PACK — ELECTRONICS (PCB)
Same document types as seller clubbed pack.

VARIANT A — GOLDEN: all key fields match seller DEAL CARD exactly (layout may differ; "COPY — FOR EXAMINATION" OK).

VARIANT B — DIRTY (only if asked):
On buyer copy only:
1) Invoice grand total USD 118,450.00 (not 128,450.00)
2) Packing list qty 11,850 pcs
3) BL POD = Mundra
4) Keep LC no, seller/buyer names, invoice number otherwise same

Footer: SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY
DEAL CARD: [paste same Electronics DEAL CARD]

Filename: electronics_buyer_clubbed_pack.txt (or ..._dirty.txt)
JSON: documents_included + planted_mismatches (empty for golden).
```

### PROMPT E5 — Electronics seller vs buyer invoice-only compare

```
Generate TWO commercial invoices only (seller + buyer) for electronics DEAL CARD LC/2026/ELE-009114.

GOLDEN: identical values, different layout OK.
DIRTY (buyer only): amount off by USD 10,000; invoice_number suffix "-A"; POD Mundra vs Nhava Sheva.

Filenames: electronics_seller_invoice.txt / electronics_buyer_invoice.txt
Upload: party seller + buyer, declared_doc_type=commercial_invoice.
```

Suggested folders:

```
testdata/
  electronics_golden_01/          # separate PDFs from E1
  electronics_dirty_01/           # E2
  electronics_clubbed_golden_01/  # E3 + E4A
  electronics_clubbed_dirty_01/   # E3 + E4B
  electronics_compare_invoice_01/ # E5
```

---

## Petroleum / oil — full domain packs (seller / buyer + Trade workbench)

Use **domain = oil**. Required presentation docs typically: commercial invoice, bill of lading, certificate of origin, insurance; packing list may be light or replaced by shore-tank / inspector docs. Always include a **Q&Q (quantity & quality)** inspector certificate for demos.

### DEAL CARD — Petroleum (gasoil / diesel CIF India)

```
DEAL CARD (oil / petroleum):
- LC number: LC/2026/OIL-005502
- Currency / amount: USD 4,875,000.00
- Seller (beneficiary / exporter): Caspian Fuel Trading LLC, Dubai, UAE
  Trade license (demo) CN-884421 | Address: JLT Cluster Y, Dubai
- Buyer (applicant / importer): Bharat Energy Fuels Pvt Ltd, Navi Mumbai, India
  GSTIN 27AABBE9988F1Z2 | IEC 0399004421
- Issuing bank (fictional): Coastal Trade Bank Ltd, Mumbai
- Advising bank (fictional): Gulf Documentary Bank Ltd, Dubai
- Goods: Indian Standard Diesel (Gasoil 10 ppm), HS 2710.19
- Contract quantity: 7,500 MT ±10% (tolerance)
- Unit price: USD 650.00 / MT CFR/CIF basis as below
- Invoice number: CFT-INV-5502 | Invoice date: 03 Apr 2026
- B/L number: MEDU5502BL8821 | B/L date: 05 Apr 2026
- Incoterms: CIF Mundra
- POL: Fujairah, UAE | POD: Mundra, India
- Vessel / voyage: MT GULF HORIZON / GH-26-11
- Shore tank / loadport figures (demo): Gross 7,512.340 MT | Net 7,498.110 MT
- Q&Q inspector (fictional): Apex Marine Inspectors LLC, Fujairah
  Certificate No: AMI-QQ-2026-5502 | Spec: IS 1460 / EN 590 style (demo labels only)
- Quality highlights (demo): Sulphur 8 ppm, Density @15°C 0.832 kg/L, Flash point 58°C
- Domain: oil
FOOTER every page: SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY
```

### PROMPT O1 — Golden petroleum pack (separate PDFs)

```
You are a trade-finance / commodity documentary specialist. Generate a COMPLETE synthetic oil LC presentation pack for TradeDoc OCR testing.

Constraints:
- Consistent with DEAL CARD; quantities in MT with 3 decimals where typical.
- Fictional banks and inspector only.
- Footer every page: SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY

DEAL CARD:
[paste Petroleum DEAL CARD]

Generate:
1) 01_letter_of_credit.txt — MT700-style; 46A requires commercial invoice, BL (full set), COO, insurance, independent Q&Q certificate; 47A notes ±10% quantity tolerance and IS/EN diesel specs (demo).
2) 02_commercial_invoice.txt — MT quantity, USD/MT, LC ref, vessel, ports, Incoterms CIF Mundra
3) 03_packing_list_or_cargo_manifest.txt — short cargo / tank summary OK (or label as cargo declaration)
4) 04_bill_of_lading.txt — tanker BL: shipper=Caspian Fuel Trading, consignee=Bharat Energy Fuels / to order issuing bank; same vessel/ports; quantity ~7,500 MT
5) 05_certificate_of_origin.txt — UAE origin (fictional chamber)
6) 06_insurance.txt — marine cargo, insured value ≥ 110% of CIF (state clearly)
7) 08_qq_certificate.txt — Apex Marine Inspectors quantity & quality certificate AMI-QQ-2026-5502 with shore tank figures and quality table

End with JSON expected_doc_types + planted_discrepancies: [].
```

### PROMPT O2 — Dirty petroleum pack

```
Same as O1 DEAL CARD documents, but plant EXACTLY:
1) BL shows 7,350.000 MT while Q&Q / invoice use ~7,498–7,512 MT loadport figures
2) Invoice amount still USD 4,875,000.00 (as if 7,500 MT × 650) — create tension with BL qty
3) POD on COO = "Kandla" while LC/invoice/BL = "Mundra"

Keep LC number, seller, buyer, vessel name otherwise identical.
Filename prefix: oil_dirty_qty_pod_01_
End with planted_discrepancies JSON.
```

### PROMPT O3 — Petroleum seller clubbed PDF

```
Generate ONE multi-document PDF text (<<<PAGE_BREAK>>>) for Trade upload Clubbed PDF · Seller, domain=oil.

=== COVER ===
Title: SELLER DOCUMENTARY PRESENTATION PACK — PETROLEUM (GASOIL)
List: LC, Commercial Invoice, Cargo Declaration, Bill of Lading, Certificate of Origin, Insurance, Q&Q Certificate
State documents included explicitly for OCR.

Then full sections matching Petroleum DEAL CARD (golden).
Clear headers: "COMMERCIAL INVOICE", "BILL OF LADING", "CERTIFICATE OF QUANTITY AND QUALITY", etc.
Footer: SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY

Filename: oil_seller_clubbed_pack.txt
JSON:
{
  "domain": "oil",
  "party": "seller",
  "documents_included": ["letter_of_credit","commercial_invoice","packing_list","bill_of_lading","certificate_of_origin","insurance","qq_certificate"],
  "upload": { "is_clubbed": true, "party": "seller", "declared_doc_type": "auto" }
}
```

### PROMPT O4 — Petroleum buyer clubbed PDF (golden + dirty)

```
ONE multi-doc PDF for Clubbed PDF · Buyer, same petroleum deal.

VARIANT A — GOLDEN: values match seller DEAL CARD.
VARIANT B — DIRTY (buyer only):
1) Q&Q net quantity 7,200.000 MT (vs seller ~7,498 MT)
2) Invoice unit price USD 640/MT (seller USD 650)
3) BL POD "Kandla" vs Mundra
4) Keep LC number and party names

Filename: oil_buyer_clubbed_pack.txt (or ..._dirty.txt)
```

### PROMPT O5 — Petroleum seller vs buyer Q&Q + invoice compare pair

```
Generate FOUR files for a focused oil compare demo:
1) seller_commercial_invoice.txt
2) buyer_commercial_invoice.txt
3) seller_qq_certificate.txt
4) buyer_qq_certificate.txt

GOLDEN: matching MT, USD/MT, sulphur, density, LC no.
DIRTY buyer: MT and sulphur ppm disagree; invoice amount disagrees.

Upload invoices as party seller/buyer declared commercial_invoice;
Upload Q&Q as party seller/buyer declared other (or auto) under same Trade.
```

Suggested folders:

```
testdata/
  oil_golden_01/
  oil_dirty_01/
  oil_clubbed_golden_01/
  oil_clubbed_dirty_01/
  oil_compare_invoice_qq_01/
```

---

## Prompt — LC-only stress (long but under page cap)

```
Generate a single 01_letter_of_credit.pdf text that is long (aim 8–12 pages of clauses) with repetitive 47A conditions, still SYNTHETIC.
Do NOT exceed content that would render beyond ~15 PDF pages.
This tests OCR pagination — not a 1000-page dump.
```

---

## Seller PDF vs Buyer PDF (Upload → Compare mode)

This is what the Upload page uses when mode = **Seller PDF vs buyer PDF (compare)**.
You upload **two commercial invoices** (or two packs of the same doc type) under one `deal_id`:

| File | Upload as | `party` | Purpose |
|------|-----------|---------|---------|
| `seller_commercial_invoice.pdf` | Seller PDF | `seller` | Exporter’s presentation copy |
| `buyer_commercial_invoice.pdf` | Buyer PDF | `buyer` | Importer / bank copy of the “same” deal |

After OCR, Case → Compare shows field-by-field match/mismatch (`amount`, `invoice_number`, `seller`, `buyer`, ports, etc.).

### Prompt — golden pair (should mostly MATCH)

```
You are a trade-finance document specialist. Generate TWO synthetic commercial invoices for OCR + seller/buyer compare testing.

DEAL CARD (must be identical on BOTH invoices unless noted):
- LC number: LC/2026/TD-004821
- Invoice number: MCI-INV-88421
- Invoice date: 12 Mar 2026
- Currency / amount: USD 128,450.00
- Seller (beneficiary / exporter): Meridian Components Pte Ltd, 18 Science Park Drive, Singapore
- Buyer (applicant / importer): Bharat Circuit Systems Pvt Ltd, Hinjewadi Phase 2, Pune, India
- Goods: Multilayer PCB assemblies, HS 8534.00
- Qty: 12,000 pcs
- Unit price: USD 10.70
- Line total: USD 128,400.00 (+ freight/insurance to make CIF total USD 128,450.00)
- Incoterms: CIF Nhava Sheva
- Port of loading: Singapore
- Port of discharge: Nhava Sheva, India
- Vessel / voyage: MV PACIFIC STAR / 26E09
FOOTER ON EVERY PAGE: SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY

Output TWO separate documents as plain text ready to convert to PDF:

1) Filename: seller_commercial_invoice.txt
   - Layout as the EXPORTER's original commercial invoice
   - Header: "COMMERCIAL INVOICE" + Meridian letterhead-style block
   - All DEAL CARD fields present with clear labels (Invoice No, Date, Seller, Buyer, LC No, Amount, Currency, ports, vessel, line items table)

2) Filename: buyer_commercial_invoice.txt
   - Layout as the IMPORTER/bank working copy of the SAME invoice
   - Same field VALUES as the seller copy (must match for golden test)
   - Slightly different visual layout is OK (different spacing / "Received copy" stamp) but NOT different numbers or names

End with JSON:
{
  "deal_id_hint": "TD-004821",
  "upload": {
    "seller": {"file": "seller_commercial_invoice.pdf", "party": "seller", "declared_doc_type": "commercial_invoice"},
    "buyer": {"file": "buyer_commercial_invoice.pdf", "party": "buyer", "declared_doc_type": "commercial_invoice"}
  },
  "expect_compare": { "min_matches": 8, "max_mismatches": 0 }
}
```

### Prompt — dirty pair (planted mismatches for Compare UI)

```
Generate the same TWO invoices as the golden seller/buyer pair above, BUT plant EXACTLY these differences on the BUYER copy only:

1) amount: seller = USD 128,450.00 ; buyer = USD 118,450.00
2) invoice_number: seller = MCI-INV-88421 ; buyer = MCI-INV-88421-A
3) port_of_discharge: seller = Nhava Sheva ; buyer = Mundra
4) Keep seller name, buyer name, LC number, currency identical

Filenames:
- seller_commercial_invoice_dirty.txt
- buyer_commercial_invoice_dirty.txt

FOOTER: SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY

End with JSON planted_mismatches:
[
  {"field": "amount", "seller_value": "USD 128,450.00", "buyer_value": "USD 118,450.00"},
  {"field": "invoice_number", "seller_value": "MCI-INV-88421", "buyer_value": "MCI-INV-88421-A"},
  {"field": "port_of_discharge", "seller_value": "Nhava Sheva", "buyer_value": "Mundra"}
]
```

### How to use in the app

1. Convert both `.txt` → PDF (Word/print or HTML→PDF).
2. Upload → mode **Seller PDF vs buyer PDF (compare)**.
3. Declare type **Commercial invoice** (recommended).
4. Drop seller PDF in **Seller PDF**, buyer PDF in **Buyer PDF**, leave OCR checked.
5. Open the seller case → Compare panel — golden ≈ all match; dirty ≈ 3 mismatches.

Suggested folder:

```
testdata/
  compare_golden_01/
    seller_commercial_invoice.pdf
    buyer_commercial_invoice.pdf
    manifest.json
  compare_dirty_01/
    seller_commercial_invoice.pdf
    buyer_commercial_invoice.pdf
    manifest.json
```

---

## Seller pack vs Receiver pack — AUTOMOBILE / engineering (ONE multi-doc PDF each)

**Domain:** engineering (auto components). For electronics and petroleum clubbed packs, use the dedicated sections above (E3–E4, O3–O4).

**Use case:** Exporting bank / seller presents a full documentary set; importing bank / buyer holds their working copies. Upload mode = **Seller PDF vs buyer PDF (compare)** so fields and compliance can be checked across parties.

Each side is **one PDF** that contains every document as sequential sections, with a cover page listing what is inside.

Reference style (reuse parties / part numbers / amounts from these samples):
- `01_commercial_invoice_auto.html` — Mahindra → VW, INV-AUTO-2026-0031, EUR line items, ARAI/NABL mentions
- `02_arai_type_approval_certificate.html` — ARAI/CTA for EGR valve MCE-EGR-E6-VW
- `03_packing_list_auto.html` — PL-AUTO-2026-0031 matching invoice quantities

### Shared DEAL CARD (both packs)

```
DEAL CARD:
- Seller / Exporter: MAHINDRA COMPONENT EXPORTS PVT. LTD., Chakan, Pune, India
  CIN U34300MH2010PTC198234 | GSTIN 27AABCM5678K1ZM | IEC 0318098765
- Buyer / Consignee: VOLKSWAGEN INDIA COMPONENTS GMBH, Berliner Ring 2, 38440 Wolfsburg, Germany
  VAT DE115866021 | EORI DE7654321098000
- LC No: DB/EXP/2026/INR/00031 | Issuing bank: Deutsche Bank AG, Frankfurt (fictional use OK for synthetic)
- Invoice No: INV-AUTO-2026-0031 | Date: 12 September 2026
- Packing List No: PL-AUTO-2026-0031
- PO: VW-IN-COMP-2026-0031 | 15 August 2026
- Currency: EUR | Incoterms: CIF Hamburg
- POL: JNPT, Nhava Sheva, Mumbai | POD: Hamburg, Germany
- Vessel / Voyage: MV EUROPE EXPRESS / EE-2026-41N
- Goods (must appear on invoice + packing list):
  1) Forged Crankshaft 2.0L Diesel — MCE-CS-VW-2L-D — HS 8483.10.10 — Qty 2,500 NOS @ 87.50 = 218,750.00
  2) Brake Disc Rotor 295mm — MCE-BDR-295 — HS 8708.30.40 — Qty 10,000 NOS @ 22.80 = 228,000.00
  3) Aluminium Gearbox Housing — MCE-GBH-ALU-6SPD — HS 8708.40.90 — Qty 1,200 NOS @ 145.00 = 174,000.00
  4) EGR Valve Euro VI — MCE-EGR-E6-VW — HS 8409.91.90 — Qty 3,000 NOS @ 38.40 = 115,200.00
  (+ keep any additional lines consistent with the sample invoice if included)
- ARAI Certificate No: ARAI/CTA/2025/APC-08847 for part MCE-EGR-E6-VW
FOOTER every page: SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY
```

### PROMPT 1 — Seller complete presentation (one PDF)

```
You are a trade-finance document specialist. Generate ONE synthetic multi-document PDF as plain text (sections separated by form-feed markers <<<PAGE_BREAK>>>), for OCR testing.

This is the SELLER / EXPORTER presentation set for Upload mode "Seller PDF vs buyer PDF (compare)", party=seller.

Structure STRICTLY as follows:

=== COVER / INDEX (page 1) ===
Title: SELLER DOCUMENTARY PRESENTATION PACK — AUTOMOBILE COMPONENTS
Party: Seller / Exporter presentation
List every included document with page ranges, e.g.:
  1. Letter of Credit (MT700 excerpt) ........ pp. 2–3
  2. Commercial Invoice ...................... pp. 4–5
  3. Packing List ............................ pp. 6–7
  4. Bill of Lading (ocean) .................. pp. 8–9
  5. Certificate of Origin ................... p. 10
  6. Marine Cargo Insurance Certificate ...... p. 11
  7. ARAI Type Approval Certificate .......... pp. 12–13
  8. NABL / Lab test summary (EGR) ........... p. 14
State: "Documents included in this file: LC, Commercial Invoice, Packing List, Bill of Lading, Certificate of Origin, Insurance, ARAI Type Approval, NABL Test Summary."

Then generate each document section in full, matching DEAL CARD below.
Use the visual density and field richness of real auto-component export docs (Mahindra-style invoice / packing list / ARAI certificate).
LC section must be SWIFT-style field tags (20, 31C, 32B, 41a, 43P, 43T, 44A, 44B, 45A, 46A, 47A) listing required docs consistent with this pack.
BL must show same vessel, ports, shipper=Mahindra, consignee=VW, container note 4x40'HC FCL.
ARAI section must mirror certificate ARAI/CTA/2025/APC-08847 for EGR MCE-EGR-E6-VW with AIS-137 / Euro VI / BS VI references.
NABL section: short lab summary referencing TC-3109 and test report ARAI/TR/2025/CTA-08847-A.

Rules:
- All KEY VALUES identical to DEAL CARD (golden seller pack).
- Clear section headers so OCR can see document type names.
- Fictional banks only (Deutsche Bank AG Frankfurt is OK as demo label).
- Footer every page: SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY

DEAL CARD:
[paste DEAL CARD]

Filename: seller_full_presentation_pack.txt
End with JSON:
{
  "party": "seller",
  "documents_included": ["letter_of_credit","commercial_invoice","packing_list","bill_of_lading","certificate_of_origin","insurance","arai_type_approval","nabl_test_summary"],
  "declared_doc_type_upload": "auto"
}
```

### PROMPT 2 — Receiver / Buyer complete presentation (one PDF)

```
Generate ONE synthetic multi-document PDF as plain text (<<<PAGE_BREAK>>> between sections) for the BUYER / RECEIVING BANK working copy of the SAME deal.

Upload as Buyer PDF, party=buyer, same deal_id as seller upload.

=== COVER / INDEX ===
Title: BUYER / RECEIVING BANK DOCUMENTARY WORKING PACK — AUTOMOBILE COMPONENTS
List the SAME document types as the seller pack with page ranges.
State: "Documents included in this file: LC, Commercial Invoice, Packing List, Bill of Lading, Certificate of Origin, Insurance, ARAI Type Approval, NABL Test Summary."

Then generate each section in full.

VARIANT A — GOLDEN (compliance match):
All key fields MUST match the seller DEAL CARD exactly (amounts, qty, HS, LC no, ports, vessel, ARAI cert no, invoice no).
Layout may differ slightly (buyer bank coversheet, "COPY — FOR EXAMINATION" stamps) but values must match.

VARIANT B — DIRTY (for compare + discrepancy demos) — produce ONLY if asked for dirty:
On buyer copy only, plant:
1) Invoice amount grand total off by EUR 10,000
2) Packing list crankshaft qty 2,450 instead of 2,500
3) BL port of discharge "Bremerhaven" instead of "Hamburg"
4) Keep LC number, seller/buyer names, invoice number otherwise same

Rules same as seller prompt. Footer: SYNTHETIC DOCUMENT — FOR TRADEDOC TESTING ONLY

DEAL CARD:
[paste same DEAL CARD]

Filename: buyer_full_presentation_pack.txt  (or ..._dirty.txt for Variant B)
End with JSON documents_included + planted_mismatches (empty for golden).
```

### How this maps to our product today

| Step | Supported? |
|------|------------|
| Trade → upload per doc type with **Seller / Buyer** | **Yes** |
| Trade → **Clubbed PDF · Seller / Buyer** (AI marks checklist) | **Yes** |
| Upload legacy compare mode (seller PDF + buyer PDF) | **Yes** (Cases path) |
| OCR + extract; Case Compare seller vs buyer | **Yes** |
| Trade domain rules / missing docs / field mismatches | **Yes** |
| On-chain hash of each pack after approve | **Yes** |
| Another bank opens our private PDF from the chain | **No** — chain stores hashes only; use pack share / verify |

---

## How to score the system

For each folder, maintain `manifest.json`:

```json
{
  "trade_name": "Electronics golden 01",
  "domain": "electronics",
  "files": [
    {"name": "02_commercial_invoice.pdf", "declared_doc_type": "commercial_invoice"},
    {"name": "03_packing_list.pdf", "declared_doc_type": "packing_list"}
  ],
  "expect": {
    "missing_docs": [],
    "field_mismatches": [],
    "min_findings": 0,
    "max_findings": 0
  }
}
```

Dirty packs set `expect.field_mismatches` / `min_findings` accordingly. After `run-discrepancy`, compare API findings to the manifest.

---

## Page volume reality check

| Goal | Approach |
|------|----------|
| Normal LC pack | 5–9 PDFs, 1–8 pages each |
| Stress OCR | One 10–15 page LC text |
| “1000s of pages” | **Not one upload** — split into many packs under one Trade; raise keys via `GROQ_API_KEYS_FALLBACK`; keep `MAX_PAGES_PER_PACK` as hard stop |

Groq fallback (already in API): set in `.env`

```
GROQ_API_KEY=gsk_primary_from_account_1
GROQ_API_KEYS_FALLBACK=gsk_from_account_2,gsk_from_account_3
```

Same provider (Groq); router rotates on 429 / auth errors.
