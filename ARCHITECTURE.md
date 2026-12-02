# ARCHITECTURE — VendorGate

VendorGate is a modular monolith: a **Next.js** front end and one **FastAPI** process that stores data in **SQLite or PostgreSQL**. One background pipeline per submission runs 9 stages. Each stage is saved to the database as it runs, which is what feeds the live view, the dashboard and the audit trail.

## 1. High-level design

```mermaid
flowchart LR
  subgraph Browser["Browser — Next.js 16 / React 19 / Tailwind"]
    UI_O[Overview dashboard]
    UI_S[New submission form]
    UI_L[Case page: live run view + decision]
    UI_H[Case history]
    UI_D[Demo scenarios]
    UI_P[Policy and vendor master]
  end

  subgraph API["FastAPI process (backend/app)"]
    R[REST endpoints<br/>main.py]
    SSE[SSE stream<br/>/api/cases/:id/stream]
    SVC[Submission service<br/>services.create_case]
    GEN[Synthetic document generator<br/>demo/documents.py + scenarios.py]
    ST[Safe file storage<br/>storage.py]
    subgraph PIPE["Pipeline (BackgroundTasks) — pipeline/runner.py"]
      S1[1 Intake] --> S2[2 Document checks] --> S3[3 Extraction / OCR] --> S4[4 Field validation]
      S4 --> S5[5 Cross-document] --> S6[6 Duplicates] --> S7[7 Decision engine] --> S8[8 Explanation] --> S9[9 Save]
    end
    EXT[Text layer: PyMuPDF<br/>OCR: RapidOCR ONNX]
    PAR[Classifier + field parsers<br/>pipeline/parsers.py]
    RULES[Rules: policy.py, validators.py, normalize.py]
    DEC[decision.py — rules R1–R4]
    EXP[explain.py — templates]
    SER[serializers.py — masking]
  end

  LLM[(Gemini API<br/>optional)]
  DB[(SQLite / PostgreSQL)]
  FS[(Document storage<br/>STORAGE_DIR/case_id/)]

  UI_S -- multipart form + files --> R
  UI_D -- run scenario --> R
  R --> SVC
  GEN -- generated PDF/PNG bytes --> SVC
  SVC --> ST --> FS
  SVC --> DB
  R -- schedules --> PIPE
  S3 --> EXT
  S3 --> PAR
  S4 & S5 & S6 --> RULES
  S6 -- vendor master + earlier cases --> DB
  S7 --> DEC
  S8 --> EXP
  EXP -. optional tone rewrite, masked facts only .-> LLM
  S3 -. optional, opt-in: locate missing key fields .-> LLM
  PIPE -- run_steps, checks, fields, audit --> DB
  SSE -- polls run_steps / checks --> DB
  UI_L <-- EventSource --> SSE
  UI_O & UI_H & UI_L & UI_P -- JSON --> R
  R --> SER --> DB
```

**Principle:** stages produce *findings* (checks). Only `decision.py` turns findings into a status, using a pure rule table. The LLM is never on the decision path, and every LLM use has a deterministic fallback.

## 2. Components

| Component | File(s) | Responsibility |
|---|---|---|
| REST API + SSE | `app/main.py` | Endpoints; multipart intake capped at `MAX_UPLOAD_MB`; SSE progress stream |
| Submission service | `app/services.py` | **Single entry point** for the web form *and* demo scenarios: validate input types and lengths, store files, create the case and its 9 queued steps, audit event |
| Storage | `app/storage.py` | Detects the file type from magic bytes, checks size and extension, stores files under generated names in a per-case folder, prevents path traversal |
| Runner | `app/pipeline/runner.py` | Runs the stages in order; saves each step's status, duration, summary and checks; contains exceptions (`SYSTEM_ERROR` → review) |
| Extraction | `app/pipeline/extraction.py` | PDF text layer per page; OCR fallback for pages with fewer than 40 characters; OCR for images; reading-order line rebuild; confidence |
| Parsers | `app/pipeline/parsers.py` | Keyword-based document classification; regex field parsing that tolerates OCR spacing; provenance (method, page, snippet, confidence) |
| Rules | `app/rules/policy.py`, `validators.py`, `normalize.py` | Policy table (required items, thresholds, check → outcome); GSTIN/PAN/CIN/IFSC/PIN/phone/email validators; name and address normalisation |
| Decision engine | `app/pipeline/decision.py` | R1 REJECT → R2 vendor action → R3 manual review → R4 approve |
| Explanation | `app/pipeline/explain.py`, `app/llm.py` | Reviewer summary and vendor message from templates; optional Gemini rewrite with guardrails |
| Serialization | `app/serializers.py` | All output masking; field-comparison table |
| Demo data | `app/demo/*` | Synthetic vendor master (10 vendors) and 5 scenarios rendered to real PDF and scanned files |

## 3. Workflow and decision flow

```mermaid
flowchart TD
  A([Vendor submits form + files]) --> B[Store files safely<br/>create case VG-xxxxx]
  B --> C{Required fields<br/>present?}
  C -- no --> C1[FAIL FORM_REQUIRED_FIELDS<br/>→ vendor action]
  C --> D{All 3 documents uploaded<br/>and valid type/size?}
  D -- no --> D1[FAIL DOC_REQUIRED / DOC_FILE_VALID<br/>→ vendor action]
  D --> E[Extract text: text layer,<br/>else OCR]
  E --> E1{Readable?}
  E1 -- no --> E2[FAIL DOC_READABLE → vendor action]
  E1 -- yes --> E3{Content matches<br/>upload slot?}
  E3 -- no --> E4[FAIL DOC_TYPE_MATCH → vendor action]
  E3 -- yes --> E5[Parse fields with provenance<br/>key field missing → review]
  E5 --> F[Format checks: GSTIN checksum, PAN, CIN,<br/>IFSC, account, PIN, email, phone<br/>GSTIN ⊃ PAN, GSTIN state, bank letter age]
  F --> G[Cross-document: names, CIN, PAN, GSTIN,<br/>account, IFSC, address]
  G --> H[Duplicates vs vendor master:<br/>GSTIN, bank account, PAN; repeat submissions]
  H --> I{Decision engine}
  I -- "R1 any REJECT failure<br/>(cert of other taxpayer, GSTIN exists,<br/>bank account of other vendor)" --> REJ([REJECTED])
  I -- "R2 any vendor-fixable failure" --> PV([PENDING · awaiting vendor])
  I -- "R3 any review failure<br/>(name mismatch, similar names,<br/>low OCR, system error)" --> PR([PENDING · manual review])
  I -- "R4 nothing blocking" --> APP([APPROVED])
  REJ & PV & PR & APP --> J[Reviewer summary + vendor message<br/>template, optional LLM polish]
  J --> K[(Case saved + audit event)]
  K --> L[Reviewer may record a review —<br/>a separate record; automated status unchanged]
```

## 4. Data model

```mermaid
erDiagram
  CASES ||--o{ DOCUMENTS : has
  CASES ||--o{ EXTRACTED_FIELDS : has
  DOCUMENTS ||--o{ EXTRACTED_FIELDS : "source of"
  CASES ||--o{ CHECKS : has
  CASES ||--o{ RUN_STEPS : has
  CASES ||--o{ AUDIT_EVENTS : has
  CASES ||--o{ REVIEWS : has
  VENDOR_MASTER }o..o{ CASES : "duplicate lookup (by value)"

  CASES {
    int id PK
    string ref UK "VG-00001"
    string status "PROCESSING|APPROVED|PENDING|REJECTED"
    string pending_owner "VENDOR|REVIEW"
    text decision_reason
    json decision_codes
    string policy_version
    string legal_name
    string gstin
    json form
    string source "web-form|demo-scenario"
    string scenario_key
    text reviewer_summary
    json follow_up
    bool llm_used
    string review_state "NONE|REVIEWED"
    datetime created_at
    datetime completed_at
    int processing_ms
  }
  DOCUMENTS {
    int id PK
    int case_id FK
    string slot "COI|GST_CERT|BANK_PROOF"
    string original_filename
    string stored_path
    string mime "sniffed"
    int size_bytes
    string sha256
    string upload_error
    string detected_type
    json classification_scores
    string extraction_method "text-layer|ocr|mixed"
    float ocr_confidence
    int text_chars
    int pages
    string status
    text error
  }
  EXTRACTED_FIELDS {
    int id PK
    int case_id FK
    int document_id FK
    string field
    text value
    float confidence
    string method "text-layer|ocr|llm-assisted"
    int page
    text snippet
  }
  CHECKS {
    int id PK
    int case_id FK
    int seq
    string stage
    string code
    string category
    string title
    string result "PASS|WARN|FAIL|SKIP"
    string outcome "PENDING_VENDOR|PENDING_REVIEW|REJECT|NONE"
    text message
    json details "masked compared values"
  }
  RUN_STEPS {
    int id PK
    int case_id FK
    int seq
    string key
    string name
    string status "QUEUED|RUNNING|PASSED|WARNING|ISSUES|ERROR"
    datetime started_at
    datetime finished_at
    int duration_ms
    text summary
    json output
  }
  AUDIT_EVENTS {
    int id PK
    int case_id FK
    datetime at
    string actor "system|vendor|reviewer name"
    string event
    json details
  }
  REVIEWS {
    int id PK
    int case_id FK
    string reviewer
    string action "REVIEWED_OK|REQUEST_INFO|ESCALATE|NOTE"
    text note
    datetime created_at
  }
  VENDOR_MASTER {
    int id PK
    string vendor_code UK
    string legal_name
    string gstin
    string pan
    string bank_account
    string bank_ifsc
    string city
    string status
    string onboarded_on
  }
```

## 5. API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | DB, OCR, LLM status, policy version |
| GET | `/api/policy` | Required documents and fields, thresholds, check catalogue, decision rules |
| POST | `/api/cases` | Multipart: `data` (form JSON) + `coi`, `gst_cert`, `bank_proof` files → `{id, ref}`; pipeline starts in the background |
| GET | `/api/cases?status=&q=` | History; `status` also accepts `PENDING_VENDOR` / `PENDING_REVIEW` |
| GET | `/api/cases/{id}` | Full detail (masked): steps, checks, documents, fields, comparison, follow-up, audit, reviews |
| GET | `/api/cases/{id}/stream` | SSE `progress` events until `done` |
| POST | `/api/cases/{id}/reviews` | Record a human review (does not change the status) |
| GET | `/api/documents/{id}/file` | Original file, served inline with `nosniff` and a strict CSP |
| GET | `/api/stats` | Dashboard counts, top issues, recent cases, activity |
| GET | `/api/vendors` | Vendor master (masked) |
| GET | `/api/scenarios` | Demo scenario catalogue |
| GET | `/api/scenarios/{key}/form` / `/documents/{slot}` | Prefill data / generated file for the normal form |
| POST | `/api/scenarios/{key}/run` | Generate files and submit them through `create_case` |

## 6. What is and is not verified

| Layer | Implemented | How |
|---|---|---|
| Document presence and file validity | ✅ | Slot presence, extension + magic bytes, size, PDF open/encryption |
| Extraction and OCR confidence | ✅ | PyMuPDF text layer; RapidOCR with mean confidence per page and per field |
| Field and format validation | ✅ | Regex + GSTIN mod-36 checksum, PAN type, state codes, IFSC, CIN, PIN, phone, email |
| Cross-document consistency | ✅ | Normalised name/address comparison, identifier equality, GSTIN-embedded PAN |
| Duplicate detection | ✅ | Synthetic internal vendor master + earlier cases |
| **External verification** (GST portal, MCA registry, bank penny-drop, sanctions) | ❌ **Not implemented** | Shown as out of scope in the UI and in every reviewer summary |
