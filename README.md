<div align="center">

# VendorGate

### Vendor onboarding that explains its decisions

A new supplier submits company, tax and bank details with three documents. VendorGate reads the documents (PDF text or OCR), cross‑checks them against each other and against the existing vendor master, and returns **Approved**, **Pending** or **Rejected**, with the exact reason, the evidence and a drafted follow‑up message.

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](backend/requirements.txt)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.162-009688?logo=fastapi&logoColor=white)](backend/app/main.py)
[![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)](frontend/package.json)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](frontend/package.json)
[![Tests](https://img.shields.io/badge/tests-36%20passing-0aac23)](backend/tests)
[![OCR](https://img.shields.io/badge/OCR-RapidOCR%20(ONNX)-f18a59)](backend/app/pipeline/extraction.py)
[![Data](https://img.shields.io/badge/data-100%25%20synthetic-dc3c3d)](#-security-privacy--honesty)

**Zamp ASA case study · Problem statement 2: Vendor onboarding**

[Quick start](#-quick-start) · [Architecture](#-architecture) · [How a decision is made](#-how-a-decision-is-made) · [Demo scenarios](#-demo-scenarios) · [API](#-api) · [Design decisions](DECISIONS.md)

<img src="docs/images/approved.jpg" alt="A clean vendor approved after 43 checks, with the 9-stage processing run on the left" width="100%">

</div>

---

## ✨ Highlights

| | |
|---|---|
| 🧾 **Reads real documents** | Every upload is actually processed: the PDF text layer first, then **OCR** for scanned pages (RapidOCR, 98% confidence on the demo bank letter). Nothing is pre‑extracted or hard‑coded. |
| 🔗 **Cross‑checks, not just format checks** | An Indian GSTIN contains a checksum, a state code **and the company's PAN**. VendorGate uses that to detect a GST certificate that belongs to a *different* legal entity, with no external API. |
| ⚖️ **Deterministic decisions** | A pure rule function (R1 → R4) maps 34 checks to an outcome. The same input always gives the same result, and every result names the rule and the checks that drove it. |
| 🧭 **Three kinds of "not approved"** | **Rejected** (identity conflict or fraud signal), **Pending · vendor** (they can fix it) and **Pending · manual review** (a human must judge). Only three rules can reject. |
| 📡 **Live processing view** | Nine stages stream to the browser over Server‑Sent Events as they run. The same records become the audit trail. |
| 👤 **Human review is never overwritten** | Reviewers add notes and actions beside the automated decision. The original status, reason and checks stay as they were. |
| 🤖 **AI that cannot decide** | Gemini is optional and only rephrases text, with guardrails that reject output which drops a required item. Without a key, the app runs entirely on templates. |
| 🔒 **Safe by default** | File type is detected from the file's content, size is capped, stored files get generated names, PAN / GSTIN / bank account are masked in all output, and nothing claims a verification it didn't do. |

---

## 🎬 See it working

> **3‑minute demo video:** `demo-video/VendorGate-demo.mp4`, with a timed voiceover script in `demo-video/VOICEOVER_SCRIPT.md`. The video is shared separately (the folder is excluded from Git); you can also drag it into this README on GitHub to embed it.

<table>
<tr>
<td width="50%"><img src="docs/images/live-run.jpg" alt="Live processing view"><br><b>Live run.</b> Each of the 9 stages updates as it executes; the scanned bank letter goes through OCR.</td>
<td width="50%"><img src="docs/images/extraction-ocr.jpg" alt="Extraction with provenance"><br><b>Provenance.</b> Every value shows its document, page, method (text layer or OCR) and confidence.</td>
</tr>
<tr>
<td><img src="docs/images/manual-review.jpg" alt="Pending manual review"><br><b>Pending · manual review.</b> The bank account is held by another party: both names side by side, similarity 0.04, and why the policy says a human decides.</td>
<td><img src="docs/images/rejected.jpg" alt="Rejected"><br><b>Rejected.</b> The PAN embedded in the certificate's GSTIN isn't the company's PAN, so the certificate belongs to another taxpayer.</td>
</tr>
<tr>
<td><img src="docs/images/reviewer-note.jpg" alt="Reviewer workflow"><br><b>Reviewer workflow.</b> The review is recorded next to the decision, never instead of it.</td>
<td><img src="docs/images/overview.jpg" alt="Overview dashboard"><br><b>Operations view.</b> Queue, outcome mix, most frequent issues and recent activity.</td>
</tr>
</table>

---

## 🏗 Architecture

<img src="docs/images/hld.png" alt="VendorGate high-level architecture" width="100%">

<sub>Diagram source: <a href="docs/diagrams/hld.html">docs/diagrams/hld.html</a> (re‑render with <code>node docs/diagrams/render.mjs docs/diagrams/hld.html docs/images/hld.png</code>). An Eraser.io version of the same design is in <a href="docs/diagrams/hld.eraser">docs/diagrams/hld.eraser</a>; paste it into a new Eraser diagram.</sub>

**A modular monolith, on purpose.** One FastAPI process, one database and one background task per submission. At this scale, microservices, queues and vector stores would add failure modes without adding capability. The boundaries live in the code instead:

| Layer | Where | Responsibility |
|---|---|---|
| Intake | [`services.py`](backend/app/services.py), [`storage.py`](backend/app/storage.py) | **One entry point** for the web form *and* the demo scenarios. Validates input, detects the file type from its content, stores files safely, creates the case and its 9 queued steps |
| Pipeline | [`pipeline/runner.py`](backend/app/pipeline/runner.py), [`stages.py`](backend/app/pipeline/stages.py) | Runs the stages in order and commits each one, so the live view, the dashboard and the audit trail all read the same data. A failing stage is contained: `SYSTEM_ERROR` → manual review |
| Extraction | [`extraction.py`](backend/app/pipeline/extraction.py), [`parsers.py`](backend/app/pipeline/parsers.py) | Text layer per page; OCR fallback for pages with fewer than 40 characters; document classification; field parsing with provenance |
| Rules | [`rules/policy.py`](backend/app/rules/policy.py), [`validators.py`](backend/app/rules/validators.py), [`normalize.py`](backend/app/rules/normalize.py) | The whole policy in one file: 34 checks, thresholds, and the outcome of each failure. GSTIN checksum, PAN / CIN / IFSC / PIN, name normalisation |
| Decision | [`pipeline/decision.py`](backend/app/pipeline/decision.py) | A pure function: checks → status, pending owner, rule, reason |
| Explanation | [`explain.py`](backend/app/pipeline/explain.py), [`llm.py`](backend/app/llm.py) | Reviewer summary and vendor email from templates; optional, guarded LLM rephrasing |
| Output | [`serializers.py`](backend/app/serializers.py) | **All** masking happens here, so no endpoint can leak a raw identifier |

### One submission, end to end

```mermaid
sequenceDiagram
    autonumber
    actor V as Vendor
    participant W as Web app (Next.js)
    participant A as API (FastAPI)
    participant P as Pipeline (background)
    participant D as Database
    V->>W: Fill form, attach 3 documents
    W->>A: POST /api/cases (multipart)
    A->>A: Validate input · detect file type · cap size · safe file names
    A->>D: Case VG-xxxxx + 9 queued stages
    A-->>W: 201 {id, ref}
    A->>P: Schedule run
    W->>A: GET /api/cases/{id}/stream (SSE)
    loop 9 stages
        P->>D: Stage RUNNING → checks → PASSED / WARNING / ISSUES
        A-->>W: progress event (steps + checks so far)
    end
    P->>D: Decision + explanation + audit event
    A-->>W: done
    W->>A: GET /api/cases/{id} (identifiers masked)
```

Full diagrams (component graph, decision workflow, ER model) are in [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 🧠 How a decision is made

Validation runs in **layers**, and each one is honest about what it proves:

| Layer | What it checks | What it does *not* prove |
|---|---|---|
| 1 · Document checks | All 3 present, real PDF / PNG / JPG (by content), ≤ 10 MB, ≤ 10 pages, not corrupt, the right document in the right slot | That the document is authentic |
| 2 · Extraction & OCR | Text is readable, key fields found, OCR confidence ≥ 80% | — |
| 3 · Field validation | GSTIN checksum, GSTIN contains the PAN, GSTIN state = address state, PAN format (4th letter = company), CIN, IFSC, PIN, email, phone, bank letter ≤ 180 days old | That the number is registered |
| 4 · Cross‑document | Legal name across form, incorporation certificate, GST certificate and bank proof; CIN, PAN, GSTIN, account, IFSC, address | — |
| 5 · Duplicates | GSTIN, bank account and PAN against the vendor master and earlier cases | — |
| 6 · External verification | **Not implemented.** No GST portal, MCA registry, bank penny‑drop or sanctions call is made, and the UI and every summary say so | — |

Then **one pure function** decides, first match wins ([`decision.py`](backend/app/pipeline/decision.py)):

| Rule | Condition | Outcome |
|---|---|---|
| **R1** | Any failed check whose policy outcome is *reject*: a GST certificate issued to a different PAN, a GSTIN already active in the vendor master, or a bank account that belongs to another vendor | 🟥 **Rejected** |
| **R2** | Any failure the vendor can fix: a missing document or field, an invalid format, a mismatch between form and document | 🟨 **Pending · awaiting vendor** |
| **R3** | Any failure that needs judgement: name mismatch, "similar" names, low OCR confidence, a key field not found, a system error | 🟧 **Pending · manual review** |
| **R4** | Nothing blocking | 🟩 **Approved** |

**Name matching is conservative.** "Northwind Analytics Pvt. Ltd." equals "NORTHWIND ANALYTICS PRIVATE LIMITED" only after documented normalisation (case, punctuation, legal suffixes, an "M/s" prefix, OCR spacing). A name that is merely *similar* still goes to a human, with its similarity score shown.

---

## 🧪 Demo scenarios

Five fictional vendors, generated as **real PDF and scanned files** and submitted through the **same service as the web form**; there is no separate demo mode. Run any of them from the *Demo scenarios* page, or load one into the submission form.

| # | Scenario | Result | What it shows |
|---|---|---|---|
| 1 | Clean vendor (the bank letter is a **scan**) | 🟩 Approved | OCR, provenance, "Pvt Ltd" ≡ "Private Limited", matching that tolerates OCR spacing |
| 2 | GST certificate not uploaded | 🟨 Pending · vendor | The follow‑up email names exactly what is missing |
| 3 | Bank account held by "Harbourline Traders" | 🟧 Pending · review | A payment‑redirection pattern goes to a human, never auto‑decided |
| 4 | GST certificate of another taxpayer | 🟥 Rejected | The GSTIN's embedded PAN reveals a different legal entity |
| 5 | Bank account already used by vendor V‑1007 | 🟥 Rejected | Duplicate detection; the notice does not reveal the other vendor |

Also covered by tests and reproducible through the form: a GSTIN typo (checksum fails) → *Pending · vendor*; a corrupt PDF or an `.exe` renamed as a PDF → *Pending · vendor* with no crash; a bank letter uploaded in the GST slot → *Pending · vendor*; a server restart mid‑run → *Pending · review*, never stuck in "Processing".

---

## 🚀 Quick start

**Prerequisites:** Python 3.10+, Node.js 20+. No database server, OCR binary or API key is needed.

```bash
# 1 · Backend (http://localhost:8000)
cd backend
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt          # macOS/Linux: .venv/bin/pip
.venv/Scripts/python -m pytest -q                       # 36 tests
.venv/Scripts/python -m uvicorn app.main:app --port 8000

# 2 · Frontend (http://localhost:3000), in a second terminal
cd frontend
npm install       # if registry.npmjs.org is blocked: npm install --registry=https://registry.yarnpkg.com/
npm run dev
```

Open **http://localhost:3000** → *Demo scenarios* → **Run through pipeline**, or *New submission* → **Fill with a sample vendor**.

<details>
<summary><b>Configuration (all optional)</b></summary>

Copy `backend/.env.example` to `backend/.env`. Existing environment variables take precedence.

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///backend/vendorgate.db` | e.g. `postgresql+psycopg://user:pass@localhost:5432/vendorgate` |
| `STORAGE_DIR` | `backend/storage` | Where uploads are stored (per case, generated names) |
| `MAX_UPLOAD_MB` | `10` | Per‑file size cap, enforced while reading the upload |
| `GEMINI_API_KEY` | *(empty)* | Enables optional LLM rephrasing; empty = templates only |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Model used when a key is set |
| `LLM_EXTRACTION_ASSIST` | `false` | Opt‑in: ask the LLM for *missing* key fields (values must appear verbatim in the document) |
| `LLM_TIMEOUT_S` | `20` | LLM request timeout |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma‑separated allowed origins |
| `STAGE_DELAY_MS` | `350` | Short pause per stage so the live view is watchable; `0` in tests |
| `NEXT_PUBLIC_API_URL` *(frontend)* | `http://localhost:8000` | API base URL for the web app |

</details>

<details>
<summary><b>Useful commands</b></summary>

```bash
# Run from the repository root.

# Export the synthetic documents to upload by hand → demo-documents/<scenario>/
(cd backend && .venv/Scripts/python -m app.demo.export)

# Reset demo data: stop the API first; both are recreated (and the vendor master re-seeded) on start
rm backend/vendorgate.db && rm -r backend/storage

# Frontend type check and production build
(cd frontend && npm run typecheck && npm run build)
```

</details>

<details>
<summary><b>Docker (written, not yet verified)</b></summary>

```bash
docker compose up --build      # PostgreSQL 17 + API + web → http://localhost:3000
```

The compose file and both Dockerfiles exist, but they have not been run, because the Docker engine was not available on the build machine.

</details>

---

## 🔌 API

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Status, database type, OCR engine, LLM mode, policy version |
| `GET` | `/api/policy` | Decision rules, thresholds and the full 34‑check catalogue |
| `POST` | `/api/cases` | Multipart submission: `data` (JSON form) + `coi`, `gst_cert`, `bank_proof` files |
| `GET` | `/api/cases?status=&q=` | List and search (`APPROVED`, `PENDING_VENDOR`, `PENDING_REVIEW`, `REJECTED`, …) |
| `GET` | `/api/cases/{id}` | Full case: decision, checks, comparison, documents, fields, follow‑up, audit, reviews |
| `GET` | `/api/cases/{id}/stream` | Server‑Sent Events: `progress` per stage, then `done` |
| `POST` | `/api/cases/{id}/reviews` | Record a reviewer action (the automated status is unchanged) |
| `GET` | `/api/documents/{id}/file` | Original upload (`nosniff`, restrictive CSP) |
| `GET` | `/api/scenarios` · `/{key}/form` · `/{key}/documents/{slot}` | Demo vendors and their generated files |
| `POST` | `/api/scenarios/{key}/run` | Submit a scenario through the normal pipeline |
| `GET` | `/api/stats` · `/api/vendors` | Dashboard figures · vendor master |

Interactive docs: **http://localhost:8000/docs**

---

## 🛡 Security, privacy & honesty

- **Uploads:** an allow‑list of PDF, PNG and JPG, checked against the file's **magic bytes** (not its name); size capped while reading; page limit; files stored under generated names in a per‑case folder; path‑traversal guard; never executed; served back with `nosniff` and a restrictive CSP.
- **Input:** pydantic models with types and maximum lengths on the backend; the frontend hints are convenience only.
- **Masking:** PAN and bank account show the last 4 characters; GSTIN shows the state code and the last 4. Snippets for sensitive fields are never returned. This happens in one place, and a test asserts the raw account number never appears in API output.
- **Logs:** no document contents, prompts or LLM responses are logged.
- **Secrets:** environment variables only; `.env` is git‑ignored and an `.env.example` is provided.
- **Errors:** corrupt PDFs, unreadable scans, unsupported formats and LLM failures each become a normal check result. The app doesn't crash, and a case is never approved after an error.
- **Audit:** every stage, decision and human action is an `audit_events` row.
- **No false claims:** "format valid" is never presented as "verified". No government, bank or sanctions service is called.

---

## 📂 Project structure

```
backend/
  app/
    main.py              REST + SSE endpoints
    services.py          single submission entry point (form + demo scenarios)
    storage.py           magic-byte sniffing, size cap, safe names, traversal guard
    serializers.py       all output masking + field-comparison table
    llm.py               optional Gemini client (returns None on any failure)
    pipeline/            runner · stages · extraction (PyMuPDF + RapidOCR) · parsers · decision · explain
    rules/               policy (34 checks, R1–R4) · validators (GSTIN/PAN/CIN/IFSC…) · name/address normalisation
    demo/                synthetic PDF/scan generator · 5 scenarios · 10-vendor master · export CLI
  tests/                 rules · end-to-end pipeline · API & masking · LLM guardrails
frontend/
  app/                   overview · submit · cases · cases/[id] (live run) · scenarios · vendors · policy
  components/            UI kit · charts · case views (timeline, comparison, documents, review)
docs/
  images/                README screenshots + architecture diagram
  diagrams/              diagram sources (HTML renderer, Eraser code)
ARCHITECTURE.md · DECISIONS.md · PROJECT_STATUS.md
```

---

## ✅ What's verified, and what isn't

| Area | Status |
|---|---|
| Rules, pipeline, API, masking, LLM guardrails | ✅ 36 automated tests passing |
| All 5 scenarios reach their expected status on the running app | ✅ Verified end to end, including OCR of the scanned bank letter |
| Real browser submission, live SSE view, every screen | ✅ Verified (screenshots and the demo recording) |
| Frontend type check and production build | ✅ Clean |
| PostgreSQL | ⚠️ Written for it (portable types only), not yet run against it |
| Docker Compose | ⚠️ Written, not yet run |
| Live Gemini call | ⚠️ Not run against the real API; fallback and guardrails are tested with a mocked model |

## 🗺 Roadmap

1. **External verification:** GST portal (GSTIN status and legal name), MCA (CIN), bank penny‑drop (account holder name), sanctions screening.
2. **Vendor resubmission link** that versions the existing case instead of creating a new one.
3. **Authentication and roles** (submitter, reviewer, approver) with four‑eyes approval for rejections.
4. **Alembic migrations** and a production deployment profile.
5. **Layout‑robust extraction** for unfamiliar document templates (the grounded LLM assist is already built in, behind a flag).

---

## 📚 Further reading

| Document | Contents |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Component diagram, decision workflow, ER model, component table |
| [DECISIONS.md](DECISIONS.md) | 24 design decisions, each with its reasoning |
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | Current status, run instructions, 5‑minute demo script, limitations |

<div align="center">
<br>
<sub>All companies, people, banks and identifiers in this repository are <b>fictional synthetic demo data</b>. Every generated document is stamped "SYNTHETIC — DEMO DATA — NOT A REAL DOCUMENT".</sub>
</div>
