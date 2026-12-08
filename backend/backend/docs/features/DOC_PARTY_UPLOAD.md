# Document upload modes — Seller / Buyer / Shared

Status: **current**

Trade workbench rows use either:

| Mode | UI | Meaning |
|------|-----|---------|
| `shared` | One upload button | One file covers both Seller and Buyer cells |
| `dual` | + Seller and + Buyer | Separate files (presentation vs working copy / compare) |

## Defaults (research-backed)

| Document | Default | Why |
|----------|---------|-----|
| Letter of credit | **shared** | One documentary credit; both parties operate under the same LC terms (ICC **UCP 600** Articles 1–2). |
| Commercial invoice | **dual** | Must appear issued by the **beneficiary** (seller) under **UCP 600 Article 18(a)(i)**; buyer/bank often holds a working copy that can diverge — dual upload supports compare. |
| Packing list | **dual** | Beneficiary presentation document; importer copy may differ. |
| Bill of lading | **dual** | Carrier-issued transport document examined under UCP 600 Arts. 19–25; originals vs copies / bank working sets often compared. |
| Certificate of origin | **dual** | Usually one original in the presentation; buyer may hold a copy — dual when comparing sets. |
| Insurance | **dual** | Under **Incoterms® 2020**, **CIF/CIP** require the **seller** to arrange cargo insurance; under **FOB/FCA** the **buyer** typically insures — so each side may legitimately have different certificates. |
| BIS / WPC / test / Q&Q | **dual** | Domain compliance certificates usually sit in the seller presentation; allow dual if the receiving bank keeps a separate working copy. |

Users can override mode when adding a custom row (1 file vs 2 files).

## Sources

1. ICC UCP 600 (documentary credits), especially Art. 1–2 (credit as undertaking) and Art. 18 (commercial invoice issued by beneficiary) — [ICC Digital Library / UCP 600](https://library.iccwbo.org/content/tfb/RULES/tfb-ucp600-rules.htm)
2. ISBP (International Standard Banking Practice) aligned with UCP 600 — banking examination practice for presentation docs
3. Incoterms® 2020 (ICC) — CIF/CIP seller insurance obligations vs FOB/FCA buyer insurance — [ICC Incoterms® 2020](https://iccwbo.org/business-solutions/incoterms-rules/incoterms-2020/) and [ICC Academy: CIP or CIF?](https://academy.iccwbo.org/incoterms/article/incoterms-2020-cip-or-cif/)

## Product note

LC examination is still a **beneficiary presentation** to the bank. Dual columns exist so TradeDoc can compare seller presentation vs buyer/receiving-bank working copies (and clubbed packs), not because UCP requires the applicant to present a second original set.
