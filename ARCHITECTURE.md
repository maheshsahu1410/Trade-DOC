# BCT Trade Document OCR Platform: Architecture Reference

A multi-tenant platform that ingests trade-document PDFs (Letters of Credit, invoices, bills of lading), runs a multi-stage OCR and LLM extraction pipeline, then commits tamper-proof SHA-256 hashes of the document and its extracted fields onto an Ethereum smart contract.

---

## 1. Project Layout

```
BCT/
├── backend/backend/
│   ├── app/
│   │   ├── main.py               <- FastAPI app, CORS, router registration
│   │   ├── api/
│   │   │   ├── auth.py           <- /api/v1/auth/* routes
│   │   │   ├── auth_schemas.py   <- Pydantic models for auth
│   │   │   ├── attestation.py    <- /api/v1/attestation/status
│   │   │   ├── orgs.py           <- /api/v1/orgs/invite
│   │   │   ├── packs.py          <- /api/v1/packs/*
│   │   │   └── schemas.py        <- Pydantic response models for packs
│   │   ├── core/
│   │   │   ├── config.py         <- Pydantic-settings (reads .env)
│   │   │   ├── db.py             <- FastAPI dep: get_db() -> Store
│   │   │   ├── deps.py           <- Auth deps: get_current_user, require_role
│   │   │   ├── email.py          <- SMTP / dev-mode email
│   │   │   ├── mongo.py          <- MongoClient, indexes, transaction() ctx-mgr
│   │   │   ├── security.py       <- bcrypt, JWT, token hashing, slugify
│   │   │   └── store.py          <- Repository: all MongoDB CRUD
│   │   ├── models/
│   │   │   └── entities.py       <- Dataclasses: User, TradePack, DocumentPage
│   │   ├── services/
│   │   │   ├── pipeline.py       <- PDF->OCR->Extract->Hash pipeline
│   │   │   ├── ocr.py            <- PaddleOCR / Tesseract / stub chain
│   │   │   ├── llm_router.py     <- Groq (primary) + Gemini (fallback)
│   │   │   └── attestation.py    <- web3.py -> DocumentAttestation.attest()
│   │   └── scripts/
│   │       └── seed.py           <- CLI: seed admin user + demo org
│   ├── .env / .env.example
│   ├── requirements.txt
│   ├── Dockerfile
│   └── docker-compose.yml
│
├── contracts/contracts/
│   ├── contracts/
│   │   └── DocumentAttestation.sol   <- THE smart contract
│   ├── scripts/deploy.js             <- Hardhat deploy script
│   ├── test/DocumentAttestation.js   <- Mocha/Chai test
│   ├── artifacts/                    <- Compiled ABI + bytecode
│   └── hardhat.config.js             <- Network config (localhost/Sepolia)
│
├── frontend/frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── page.jsx              <- / dashboard (cases list)
│   │   │   ├── layout.jsx            <- Root layout + ThemeProvider
│   │   │   ├── upload/page.jsx       <- File upload UI
│   │   │   ├── cases/[id]/           <- Per-pack review desk
│   │   │   ├── audit/page.jsx        <- Audit log viewer
│   │   │   ├── settings/             <- User settings
│   │   │   ├── login/                <- Login form
│   │   │   ├── register/             <- Registration form
│   │   │   ├── forgot-password/      <- Password reset start
│   │   │   ├── reset-password/       <- Password reset confirm
│   │   │   └── verify-email/         <- Email verification handler
│   │   ├── components/
│   │   │   ├── app-shell.jsx         <- Authenticated layout + sidebar
│   │   │   ├── auth-guard.jsx        <- Fetches /me, gates child render
│   │   │   ├── auth-shell.jsx        <- Centered card for auth pages
│   │   │   ├── pipeline-visual.jsx   <- 5-step pipeline progress visual
│   │   │   ├── status-badge.jsx      <- Color-coded status pill
│   │   │   ├── info-tip.jsx          <- Popover tooltip helper
│   │   │   └── ui/                   <- Shadcn/Radix primitives
│   │   └── lib/
│   │       ├── api.js                <- All backend fetch calls + token refresh
│   │       ├── auth.js               <- localStorage session helpers
│   │       └── utils.js              <- cn() className utility
│   ├── package.json
│   └── next.config.mjs
│
└── packages/packages/            <- Shared workspace (mirrors contracts/)
```

---

## 2. Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Smart Contract | Solidity ^0.8.24 | Immutable on-chain hash registry |
| Contract Toolchain | Hardhat + ethers.js v6 | Compile, test, deploy |
| Chain | Ethereum Sepolia or local Hardhat node | Target network |
| Backend | Python 3.12 + FastAPI 0.115+ | Async HTTP API + pipeline |
| ASGI Server | Uvicorn (standard) | Production server |
| Database | MongoDB Atlas or local mongod | Documents + TTL auth tokens |
| DB Access | PyMongo (raw) + custom dataclasses | Lightweight, no ORM magic |
| Auth | JWT PyJWT HS256 + bcrypt passlib | Access + refresh tokens |
| PDF Rasterization | PyMuPDF (primary) then pdf2image (fallback) | PDF pages to PNG |
| Classic OCR | PaddleOCR (primary) then Tesseract (fallback) then stub | Image to text |
| LLM Text | Groq llama-3.1-8b-instant + gpt-oss-20b | Classify + extract fields |
| LLM Vision | Gemini 2.5 Flash (primary) then Groq qwen3.6-27b | Low-confidence page re-OCR |
| Blockchain Client | web3.py + eth-account | Sign + submit Ethereum transactions |
| Email | SMTP optional | Verification and reset emails |
| Frontend | Next.js 14 App Router | React SSR + file-system routing |
| UI Components | Shadcn/ui + Radix UI | Accessible component primitives |
| CSS | Tailwind CSS | Utility-first styling |
| Containers | Docker + Docker Compose | Backend + MongoDB |

---

## 3. System Architecture

```
+--------------------------------------------------------------+
|                   USER BROWSER                              |
|         Next.js 14 App  (localhost:3000)                    |
+---------------------+----------------------------------------+
                      |  REST API (Bearer JWT + X-Org-Id)
                      v
+--------------------------------------------------------------+
|          FastAPI Backend  (localhost:8000)                  |
|  /auth/*   /packs/*   /orgs/*   /attestation/*             |
|                 |                                           |
|      +----------v-------------------------------+           |
|      |       OCR Pipeline                      |           |
|      |  PDF->Rasterize->OCR->Classify          |           |
|      |  ->Extract->Hash->needs_review          |           |
|      +----------+-------------------------------+           |
|                 |                                           |
|  +-------------------------------------------------+        |
|  |         Store (MongoDB Repository)             |        |
|  |  users, organizations, memberships             |        |
|  |  auth_tokens, audit_events                     |        |
|  |  trade_packs (embeds pages[] + fields[])       |        |
|  +-------------------------------------------------+        |
|                 |                                           |
|      +----------v---------------------+                     |
|      |   Attestation Service          |                     |
|      |   web3.py -> sign -> submit    |                     |
|      +----------+---------------------+                     |
+------------------+-------------------------------------------+
                   |  JSON-RPC EIP-1559 transaction
                   v
+--------------------------------------------------------------+
|   Ethereum Network  (Sepolia / Local Hardhat)               |
|                                                              |
|   DocumentAttestation Contract                              |
|   mapping(bytes32 packId => Record {                        |
|     docHash, resultHash, timestamp, attester, exists        |
|   })                                                         |
|   attest(packId, docHash, resultHash)  <- write-once        |
|   getRecord(packId) view               <- public verify     |
+--------------------------------------------------------------+

External APIs:
  Groq Cloud    <- classify_document() / extract_fields() / vision_ocr()
  Google Gemini <- vision_ocr() primary, _gemini_extract() fallback
```

---

## 4. Smart Contract Deep Dive

### DocumentAttestation.sol

Location: `contracts/contracts/contracts/DocumentAttestation.sol`

```solidity
pragma solidity ^0.8.24;

contract DocumentAttestation {
    struct Record {
        bytes32 docHash;      // SHA-256 of the raw uploaded file bytes
        bytes32 resultHash;   // SHA-256 of JSON-serialised extracted fields
        uint64  timestamp;    // block.timestamp at attestation time
        address attester;     // msg.sender (the backend hot wallet)
        bool    exists;       // prevents zero-value false-positives
    }

    address public owner;
    mapping(bytes32 => Record) private records;  // packId => Record

    event Attested(
        bytes32 indexed packId, bytes32 docHash, bytes32 resultHash,
        address indexed attester, uint64 timestamp
    );

    error NotOwner();
    error AlreadyAttested();  // WRITE-ONCE enforcement
    error EmptyHash();

    function attest(bytes32 packId, bytes32 docHash, bytes32 resultHash) external;
    function getRecord(bytes32 packId) external view returns (...);
    function transferOwnership(address newOwner) external onlyOwner;
}
```

### Key Design Decisions

| Decision | Why |
|----------|-----|
| bytes32 keys not string | Gas-efficient; SHA-256 always fits 32 bytes |
| Write-once via AlreadyAttested | Hashes are immutable proof; re-attestation requires a new pack |
| No PII on-chain | Only hashes stored; documents stay on server disk |
| onlyOwner only on transferOwnership | Any wallet can call attest() — simplifies key rotation |
| Custom errors not require(string) | Lower gas, cleaner ABI |

### Backend Transaction Flow

```
Backend wallet (ATTESTER_PRIVATE_KEY)
  |
  |  contract.functions.attest(
  |      packId     = sha256(pack.id)     as bytes32
  |      docHash    = sha256(file_bytes)  as bytes32
  |      resultHash = sha256(json_fields) as bytes32
  |  ).build_transaction({ EIP-1559 params })
  |
  v
sign_transaction -> send_raw_transaction -> wait_for_receipt
  |
  v
receipt.transactionHash stored in pack.attestation_tx (MongoDB)
pack.status = "attested"
```

### Mock vs On-Chain Mode

| Mode | Condition | Behaviour |
|------|-----------|-----------|
| Mock | Any of the three chain env vars is empty | Returns 0xmock... string, no web3 call |
| On-Chain | All three env vars set | Builds EIP-1559 tx, signs, submits, waits for receipt |

`GET /api/v1/attestation/status` tells the frontend which mode is active.

---

## 5. Backend Deep Dive

### 5.1 Entry Point

`main.py` lifespan: `init_db()` on startup (MongoDB connect + indexes), `close_db()` on shutdown.

CORS allows `settings.cors_origins` (default: `http://localhost:3000`).

Routers: `/health`, `/api/v1/auth`, `/api/v1/orgs`, `/api/v1/packs`, `/api/v1/attestation`

### 5.2 API Routes

**Auth** `/api/v1/auth/`

| Method | Path | Auth | Description |
|--------|------|:----:|-------------|
| POST | /register | No | Create user + org + owner membership |
| POST | /login | No | Validate credentials, issue tokens |
| POST | /refresh | No | Rotate refresh token, get new access token |
| POST | /logout | No | Revoke refresh token |
| GET | /me | Yes | Current user + org memberships |
| POST | /forgot-password | No | Send password reset email |
| POST | /reset-password | No | Consume reset token, set new password |
| POST | /verify-email | No | Consume email verification token |
| POST | /resend-verification | No | Throttled re-send (2-min cooldown) |
| POST | /change-password | Yes | Requires current + new password |

**Packs** `/api/v1/packs/`

| Method | Path | Min Role | Description |
|--------|------|----------|-------------|
| GET | / | operator | List all packs for active org |
| POST | / | operator | Upload file, create TradePack |
| GET | /{id} | operator | Full pack detail: pages + fields |
| POST | /{id}/process | operator | Enqueue async OCR pipeline |
| POST | /{id}/process-sync | operator | Run OCR pipeline synchronously |
| POST | /{id}/approve | reviewer | Mark pack approved |
| POST | /{id}/attest | admin | Submit hashes to blockchain |
| DELETE | /{id} | admin | Delete pack and files |

**Orgs** `/api/v1/orgs/`

| Method | Path | Min Role | Description |
|--------|------|----------|-------------|
| POST | /invite | admin | Invite or create user in org |

**Attestation** `/api/v1/attestation/`

| Method | Path | Auth | Description |
|--------|------|:----:|-------------|
| GET | /status | No | Returns configured, mode, contract address |

### 5.3 Auth System

**Login flow:**
1. `verify_password()` — bcrypt comparison
2. `create_access_token()` — JWT HS256, 15-min TTL, payload: `{ sub: user_id, email, type:"access", exp }`
3. `new_raw_token()` — 32-byte URL-safe random secret for refresh/reset/verify
4. `hash_token()` — SHA-256 hex — stored in `auth_tokens` collection
5. TTL index on `expires_at` — MongoDB auto-deletes expired tokens

**Request auth pattern:**
```
Authorization: Bearer <access_token>
X-Org-Id: <organization_id>    optional; defaults to first membership

deps.get_current_user()
  -> decode_access_token(jwt)
  -> store.get_user(payload["sub"])
  -> assert user.is_active

deps.get_auth_context()
  -> get_current_user()
  -> store.memberships_for_user()
  -> resolve active org from X-Org-Id or first membership

deps.require_role(minimum_role)
  -> ROLE_RANK: operator(1) < reviewer(2) < admin(3) < owner(4)
```

**Token types in `auth_tokens` collection:**

| kind | TTL | One-time | Use |
|------|-----|:-------:|-----|
| refresh | 7 days | No (revokable) | Silent session renewal |
| password_reset | 1 hour | Yes (used_at) | Password reset link |
| email_verification | 24 hours | Yes (used_at) | Email confirm link |

### 5.4 Core Pipeline

File: `services/pipeline.py` — triggered by `/process` (async BackgroundTasks) or `/process-sync`.

**Stage 1 — PREPROCESSING** (status: preprocessing)
```
_pdf_to_images(pdf_path, pack_dir)
  Try PyMuPDF: 200 DPI rasterize, no Poppler needed, Windows compatible
  Try pdf2image: Poppler-based fallback
  If input is already an image: copy as single page
Returns list of PNG paths, sets pack.page_count
```

**Stage 2 — OCR** (status: ocr)
```
For each page image:
  run_ocr(image_path) -> (text, confidence, engine)
    PaddleOCR  (primary)
    Tesseract  (fallback)
    stub       (offline, confidence=0.1 to force vision upgrade)

  if confidence < 0.75 AND vision budget remaining:
    llm_router.vision_ocr()
      Gemini 2.5 Flash  (primary, multimodal)
      Groq qwen3.6-27b  (fallback, base64 image_url)
    page.status = vision_fallback

  llm_router.classify_document(text)
    Groq llama-3.1-8b-instant  (primary)
    _heuristic_classify()       (keyword matching, offline)
  -> DocType for this page

  store.save_pack(pack)  saves progress after each page
```

**Stage 3 — EXTRACTION** (status: extracting)
```
For each page:
  llm_router.extract_fields(doc_type, ocr_text)
    Groq gpt-oss-20b     (JSON mode, primary)
    Gemini 2.5 Flash     (text fallback, secondary)
    _heuristic_extract() (regex: invoice#, amount, date, bl#, offline)
  -> dict of field_key -> value

  append_extracted_field(...)
    Header fields: first-writer-wins per key (no overwrite)
    line_items: accumulated across all pages into one array

-> pack.fields: list[ExtractedField]
```

**Stage 4 — HASHING**
```
field_payload = sorted list of {key, value, page_id}
pack.result_hash = sha256(json.dumps(field_payload, sort_keys=True))

pack.sha256 was already computed at upload from the raw file bytes
```

**Stage 5 — COMPLETE**
```
pack.status = needs_review
store.save_pack(pack)
Frontend polls GET /packs/{id} watching progress_stage / progress_message
```

**Deduplication guard:** `_active_jobs: set[str]` + `threading.Lock` — prevents two concurrent pipeline runs for the same pack.

### 5.5 OCR Layer

File: `services/ocr.py`

```
run_ocr(image_path) -> (text, confidence 0-1, engine_name)
  _paddle_ocr()
    PaddleOCR.ocr() -> mean confidence of bounding-box detection scores
    engine = "paddleocr"

  _tesseract_ocr()
    pytesseract.image_to_data() -> per-word conf / 100
    engine = "tesseract"

  _stub_ocr()
    placeholder text, confidence = 0.1
    Low confidence triggers vision fallback when API keys are configured

Module-level booleans _paddle_unavailable / _tesseract_unavailable
cache import failures so each engine is only tried once per process.
```

### 5.6 LLM Router

File: `services/llm_router.py`

```
LLMRouter (singleton: llm_router)
  |
  +-- classify_document(text) -> (doc_type, confidence, model)
  |     Groq llama-3.1-8b-instant [primary]
  |       Classify into: commercial_invoice | packing_list | bill_of_lading |
  |       certificate_of_origin | insurance | bis_certificate | wpc_eta | other
  |       temperature=0, max_tokens=32
  |     _heuristic_classify() [fallback - keyword matching, conf=0.65]
  |
  +-- extract_fields(doc_type, text) -> (fields dict, model)
  |     Groq gpt-oss-20b [primary, JSON response_format mode]
  |       Rules: seller vs signatory, line_items array per goods row,
  |       port_of_loading rules, FOB vs CIF amounts, lc_number, bl_number
  |     Gemini 2.5 Flash [secondary - strips json code fences]
  |     _heuristic_extract() [offline regex]
  |
  +-- vision_ocr(image_path) -> (text, confidence, model)
        Gemini 2.5 Flash [primary - PIL.Image multimodal]
        Groq qwen3.6-27b  [fallback - base64 image_url]
        ("", 0.0, "unavailable") if no API keys configured

_with_retries(): exponential back-off on 429/rate-limit errors
                 llm_max_retries=3, llm_backoff_base_seconds=1.0
```

### 5.7 Attestation Service

File: `services/attestation.py`

The `DocumentAttestation.attest()` ABI is embedded inline — no compiled artifact file needed at runtime.

```
attest_hashes(pack_id, doc_hash, result_hash)
  Mock mode (any chain env var missing):
    return { tx_hash: "0xmock...", mocked: True }

  On-chain mode (all env vars set):
    w3 = Web3(HTTPProvider(CHAIN_RPC_URL))
    account = Account.from_key(ATTESTER_PRIVATE_KEY)
    contract = w3.eth.contract(address=..., abi=[attest ABI only])

    packId  = sha256(pack_id.encode()).digest()[:32]   UUID -> bytes32
    docH    = hex_to_bytes32(doc_hash)
    resH    = hex_to_bytes32(result_hash)

    tx = contract.functions.attest(packId, docH, resH).build_transaction({
      from, nonce, gas=200000,
      maxFeePerGas=50 gwei, maxPriorityFeePerGas=2 gwei, chainId
    })
    signed  = account.sign_transaction(tx)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    return { tx_hash: receipt.transactionHash.hex(), mocked: False }
```

### 5.8 Data Models

File: `models/entities.py` — all plain Python `@dataclass` with `to_doc()` / `from_doc()` for MongoDB serialization.

```
User:            id, email, password_hash, full_name, is_active,
                 email_verified_at, created_at
                 memberships: list[Membership]  (not stored in Mongo)

Organization:    id, name, slug, created_at

Membership:      id, user_id, organization_id,
                 role: OrgRole (owner|admin|reviewer|operator)
                 organization: Organization  (joined at query time)

AuthToken:       id, kind, user_id, token_hash, expires_at,
                 used_at, revoked_at, created_at

AuditEvent:      id, action, entity_type, entity_id,
                 organization_id, actor_user_id, meta, created_at

TradePack:       id, organization_id, created_by_user_id
                 domain, filename, storage_path, sha256
                 status: PackStatus
                 page_count, progress_stage, progress_current,
                 progress_total, progress_message
                 error_message, result_hash, attestation_tx
                 created_at, updated_at
                 pages: list[DocumentPage]      (embedded)
                 fields: list[ExtractedField]   (embedded)

DocumentPage:    id, pack_id, page_number, image_path,
                 ocr_text, ocr_confidence, doc_type: DocType,
                 status: PageStatus, ocr_engine

ExtractedField:  id, pack_id, page_id,
                 key, value, confidence, source_model, needs_review
```

**PackStatus state machine:**
```
uploaded -> queued -> preprocessing -> ocr -> extracting
                                                  |
                                         needs_review -> approved -> attested
                                                  |
                                               failed
```

**DocType values:**
commercial_invoice | packing_list | bill_of_lading | certificate_of_origin |
insurance | bis_certificate | wpc_eta | other | unknown

**OrgRole hierarchy:**
operator(1) < reviewer(2) < admin(3) < owner(4)

### 5.9 MongoDB Layer

**mongo.py** manages the process-wide `MongoClient` (pool=50). On init it:
- Pings to verify connectivity
- Runs `hello` command to detect replica-set support (enables ACID transactions)
- Calls `_ensure_schema()` — creates JSON Schema validators and all indexes

**store.py** `Store` class is the single point of contact with MongoDB. All API handlers get `Store` via `Depends(get_db)`.

**Transactions:** `with transaction():` context manager:
- Replica set / Atlas: real multi-document ACID transactions
- Standalone mongod: silently degrades to sequential writes (code-20 caught)

---

## 6. Frontend Deep Dive

### 6.1 Routing and Pages

Next.js 14 App Router. All pages use `"use client"`.

| Route | File | Description |
|-------|------|-------------|
| / | app/page.jsx | Dashboard, case list table with Next Step action buttons |
| /upload | app/upload/page.jsx | File drop/pick, POST to /packs |
| /cases/[id] | app/cases/[id]/page.jsx | Review desk: pages, doc types, fields, approve, attest |
| /audit | app/audit/page.jsx | Audit event log viewer |
| /settings | app/settings/ | User settings, password change |
| /login | app/login/ | Email + password login |
| /register | app/register/ | Sign up, creates org automatically |
| /forgot-password | app/forgot-password/ | Sends password reset email |
| /reset-password | app/reset-password/ | Token + new password form |
| /verify-email | app/verify-email/ | Consumes ?token= from email link |

**Auth gating pattern on every protected page:**
```jsx
// Step 1: fast localStorage check before any API call
useEffect(() => {
  if (!isAuthenticated()) router.replace("/login");
  else setBoot(true);
}, []);

// Step 2: AuthGuard fetches /me, provides user to children
return <AuthGuard>{(user) => <PageContent user={user} />}</AuthGuard>;
```

### 6.2 API Client and Session Management

Files: `src/lib/api.js` — `src/lib/auth.js`

**localStorage session keys:**

| Key | Value |
|-----|-------|
| tradedoc_access | JWT access token (15 min TTL) |
| tradedoc_refresh | Opaque refresh token (7 days TTL) |
| tradedoc_org | Active organization ID |

**apiFetch() transparent token refresh:**
```
apiFetch(path, options)
  |
  set Authorization: Bearer <access_token>
  set X-Org-Id: <org_id>
  |
  if HTTP 401 AND not a public auth path AND refresh token exists:
    refreshAccessToken()   singleton Promise, deduplicates concurrent calls
      POST /auth/refresh
      setSession(new tokens)
    retry original request  once only
  |
  if still 401 or refresh fails:
    clearSession()
    window.location.assign("/login")
```

### 6.3 Key Components

| Component | File | Purpose |
|-----------|------|---------|
| AppShell | components/app-shell.jsx | Sidebar nav + top bar for authenticated pages |
| AuthGuard | components/auth-guard.jsx | Fetches /me, renders children(user) |
| AuthShell | components/auth-shell.jsx | Centered card layout for login/register |
| PipelineVisual | components/pipeline-visual.jsx | 5-step pipeline progress bar |
| StatusBadge | components/status-badge.jsx | Color-coded status pill |
| InfoTip | components/info-tip.jsx | Popover tooltip for contextual help |
| ThemeToggle | components/theme-toggle.jsx | Dark / light mode switch |

---

## 7. End-to-End Flow Document to Blockchain

### Step 1 — UPLOAD
```
User drops PDF on /upload page
-> POST /api/v1/packs  (multipart/form-data)
-> Backend validates type (.pdf/.png/.jpg/.tiff/.webp) and size (<=50MB)
-> Write file to: data/uploads/{org_id}/{pack_id}/{filename}
-> sha256_file(dest) -> pack.sha256
-> MongoDB: insert TradePack (status=uploaded) + AuditEvent(upload)
-> Return PackSummary to frontend
```

### Step 2 — OCR PIPELINE (async background)
```
User clicks "Run OCR"
-> POST /packs/{id}/process
-> BackgroundTasks.add_task(_run_process, pack_id)
-> Returns immediately: { status: "queued" }

Background thread: process_pack(store, pack_id)
  Stage 1: PDF -> PNG pages  (PyMuPDF / pdf2image)
  Stage 2: Classic OCR  (PaddleOCR / Tesseract / stub)
           If conf < 0.75: Vision OCR  (Gemini / Groq)
           LLM classify -> DocType per page
  Stage 3: LLM extract fields per page
           Merge: header fields first-wins, line_items accumulated
  Stage 4: sha256(sorted_json(fields)) -> pack.result_hash
  Status -> needs_review

Frontend polls GET /packs/{id} watching progress_stage / progress_message
```

### Step 3 — REVIEW
```
User opens /cases/{id}
-> Sees pages list, doc types, OCR text previews, extracted fields
-> Fields with needs_review=true are flagged for attention
-> User clicks "Approve"
-> POST /packs/{id}/approve  (reviewer+ role required)
-> Status -> approved
```

### Step 4 — BLOCKCHAIN ATTESTATION
```
User clicks "Attest"
-> POST /packs/{id}/attest  (admin+ role required)
-> pack must be "approved" and have result_hash

attest_hashes(pack.id, pack.sha256, pack.result_hash)
  Mock mode:   returns 0xmock... string, mocked=True
  On-chain:
    packId     = sha256(pack.id)    as bytes32
    docHash    = sha256(file)       as bytes32  (== pack.sha256)
    resultHash = sha256(fields)     as bytes32  (== pack.result_hash)

    DocumentAttestation.attest(packId, docHash, resultHash)
    -> Emits Attested event on Ethereum (indexed by packId, attester)
    -> receipt.transactionHash stored in pack.attestation_tx
    -> pack.status -> attested

-> AuditEvent(attest) recorded with tx_hash and mocked flag
```

### Trustless Verification (anyone, anytime)
```
Call getRecord(sha256(pack_id)) on the contract
-> docHash must match SHA-256 of the original file
-> resultHash must match SHA-256 of the extraction JSON
-> timestamp shows when it was attested
-> attester shows which wallet submitted it
-> Any tampering with file or extraction output invalidates one or both hashes
```

---

## 8. Role-Based Access Control

```
OrgRole hierarchy:
  operator(1) < reviewer(2) < admin(3) < owner(4)

Permission matrix:
  Action                Minimum Role
  ---------------------------------------
  List / view packs     operator
  Upload pack           operator
  Run OCR pipeline      operator
  Approve pack          reviewer
  Attest pack           admin
  Delete pack           admin
  Invite org members    admin
  Assign owner role     owner only

Registration:  first user in a new org is automatically "owner"
Invite:        admins can invite with any role at or below their own
```

ROLE_RANK dict in `models/entities.py` is used by `deps.require_role()` for comparison.

---

## 9. File Connections Map

```
main.py
  -> api/auth.py, api/orgs.py, api/packs.py, api/attestation.py, api/health.py
  -> core/config.py, core/db.py

core/config.py       <- reads .env file
core/db.py           -> core/mongo.py (init_mongo, close_mongo)
core/mongo.py        -> core/config.py
core/security.py     -> core/config.py
core/email.py        -> core/config.py
core/store.py        -> core/mongo.py, models/entities.py
core/deps.py         -> core/security.py, core/store.py, models/entities.py
models/entities.py      no local imports (pure dataclasses)

api/auth.py          -> core/deps.py, core/security.py, core/store.py,
                        core/email.py, core/mongo.py, models/entities.py

api/packs.py         -> core/deps.py, core/store.py, core/mongo.py,
                        models/entities.py,
                        services/pipeline.py, services/attestation.py

api/orgs.py          -> core/deps.py, core/security.py,
                        core/email.py, core/store.py

services/pipeline.py -> core/config.py, core/store.py,
                        models/entities.py,
                        services/ocr.py, services/llm_router.py

services/llm_router.py  -> core/config.py
services/attestation.py -> core/config.py
services/ocr.py          no local imports

Frontend:
  lib/api.js    -> lib/auth.js
  app pages     -> lib/api.js, lib/auth.js, components/*, components/ui/*

Contracts:
  hardhat.config.js reads backend/.env for ATTESTER_PRIVATE_KEY
  services/attestation.py calls contract with ABI embedded inline
```

---

## 10. MongoDB Collections and Indexes

| Collection | Unique Indexes | Additional Indexes | TTL |
|-----------|:-------------:|:------------------:|:---:|
| users | email | none | none |
| organizations | slug | none | none |
| memberships | (user_id, organization_id) | organization_id, user_id | none |
| auth_tokens | token_hash | (user_id, kind, created_at DESC) | expires_at 0 seconds |
| trade_packs | none | (organization_id, created_at DESC), sha256 | none |
| audit_events | none | (organization_id, created_at DESC) | none |

**Embedding strategy:**
- `trade_packs` embeds `pages[]` and `fields[]` as sub-documents
- `store.list_packs()` uses projection `{pages: 0, fields: 0}` to exclude them from list views
- Only `store.get_pack()` loads the full document with all embedded data

---

## 11. Environment Variables

| Variable | Required | Default | Purpose |
|----------|:--------:|---------|---------|
| MONGODB_URI | Yes | mongodb://localhost:27017 | Database connection |
| MONGODB_DATABASE | No | tradedoc | Database name |
| JWT_SECRET | Yes | insecure default | JWT signing key |
| JWT_ACCESS_MINUTES | No | 15 | Access token lifetime |
| JWT_REFRESH_DAYS | No | 7 | Refresh token lifetime |
| CORS_ORIGINS | No | ["http://localhost:3000"] | Allowed frontend origins |
| GROQ_API_KEY | Optional | empty | Enables Groq LLM calls |
| GEMINI_API_KEY | Optional | empty | Enables Gemini vision calls |
| GROQ_CLASSIFY_MODEL | No | llama-3.1-8b-instant | Classification model |
| GROQ_EXTRACT_MODEL | No | openai/gpt-oss-20b | Extraction model |
| GROQ_VISION_MODEL | No | qwen/qwen3.6-27b | Groq vision OCR model |
| GEMINI_VISION_MODEL | No | gemini-2.5-flash | Gemini vision OCR model |
| OCR_CONFIDENCE_THRESHOLD | No | 0.75 | Below this triggers vision OCR |
| MAX_VISION_PAGES_PER_PACK | No | 10 | Vision budget per pack |
| MAX_UPLOAD_MB | No | 50 | Max file upload size |
| CHAIN_RPC_URL | Optional | empty | Ethereum JSON-RPC endpoint |
| ATTESTATION_CONTRACT_ADDRESS | Optional | empty | Deployed contract address |
| ATTESTER_PRIVATE_KEY | Optional | empty | Wallet private key for signing |
| SMTP_HOST | Optional | empty | Email SMTP server |
| NEXT_PUBLIC_API_URL | No | http://127.0.0.1:8000 | Backend URL for frontend |

- **Mock mode:** If any chain env var is absent, attestation returns a mock tx hash with no blockchain call.
- **Offline mode:** If both GROQ_API_KEY and GEMINI_API_KEY are absent, heuristic classification and regex extraction are used with no external API calls.

---

## 12. Docker and Local Dev Setup

docker-compose.yml defines two services:
- `api` — FastAPI + Uvicorn on port 8000
- `mongo` — MongoDB on port 27017

### Local Development Start

```bash
# 1. Blockchain (optional - skip for mock mode)
cd contracts/contracts
npx hardhat node
npx hardhat run scripts/deploy.js --network localhost
# Copy printed contract address into backend/.env

# 2. Backend
cd backend/backend
cp .env.example .env        # edit: MONGODB_URI, JWT_SECRET, API keys
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
# OR: docker compose up -d

# 3. Seed admin user
python -m app.scripts.seed

# 4. Frontend
cd frontend/frontend
npm install
npm run dev                 # http://localhost:3000
```

### Contract Tests

```bash
cd contracts/contracts
npx hardhat test
# Tests: attests once successfully, verifies AlreadyAttested revert on second call
```

---

## Summary

| Step | Stage | What Happens |
|------|-------|-------------|
| 1 | Upload | File SHA-256 fingerprinted and stored |
| 2 | OCR | Multi-engine pipeline with AI vision upgrade for low-confidence pages |
| 3 | Classify | LLM identifies document type per page |
| 4 | Extract | Structured fields via LLM with heuristic offline fallback |
| 5 | Review | Human-in-the-loop approval enforced by RBAC |
| 6 | Attest | SHA-256 of file and extracted fields written immutably to Ethereum |
| 7 | Verify | Anyone calls getRecord() on-chain to validate without trusting the operator |

**The smart contract is the single source of truth for provenance.**
The platform can be modified or shut down, but the on-chain hashes remain permanently and publicly verifiable.
