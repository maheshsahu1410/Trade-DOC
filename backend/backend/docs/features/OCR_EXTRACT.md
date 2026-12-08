# OCR and extraction

Status: **implemented**

- Upload declares doc type or `auto`; system classifies; mismatch flagged
- Line items extracted; header fields deduped across pages
- Seller/buyer compare via `deal_id` + party
- Progress fields on pack for realtime UI polling
- Groq multi-key fallback via `GROQ_API_KEY` + `GROQ_API_KEYS_FALLBACK` (comma-separated, same provider)
- Hard cap `MAX_PAGES_PER_PACK` (default 200) — split huge presentations across packs in one Trade
