# PROJECT_STATUS — VendorGate (Zamp ASA case study, PS-2 Vendor onboarding)

_Last updated: 2026-12-02_

## What it is
A vendor onboarding operations app. A vendor submits company, tax, bank and contact details plus 3 documents. A 9-stage pipeline reads the documents (PDF text layer or OCR), validates formats, cross-checks the documents against each other and against an internal vendor master, and a **deterministic rule engine** returns **APPROVED / PENDING (vendor or review) / REJECTED** with visible reasoning. It also drafts the vendor follow-up message and keeps a full audit trail.

See [ARCHITECTURE.md](ARCHITECTURE.md) for diagrams (HLD, workflow, ER) and [DECISIONS.md](DECISIONS.md) for design choices.

## Status

| Area | State | Evidence |
|---|---|---|
| Rules: validators, normalisation, policy | ✅ Done | `tests/test_rules.py` (9 tests) |
| Synthetic documents (PDF, scanned PDF) + 5 scenarios + vendor master | ✅ Done | `python -m app.demo.export` writes real files |
| Extraction: text layer + RapidOCR fallback, classification, field parsing with provenance | ✅ Done | Scanned bank letter: 98% OCR confidence, exact account number and IFSC |
| Pipeline (9 stages), decision engine, explanations, error containment | ✅ Done | `tests/test_pipeline.py` (14 tests: every scenario, re-run determinism, GSTIN typo, corrupt or `.exe` file, wrong document in slot, recovery of runs interrupted by a restart) |
| API (REST + SSE), masking, reviews, stats | ✅ Done | `tests/test_api.py` (6 tests incl. "raw account number never in API output") |
| LLM guardrails (optional Gemini) | ✅ Done | `tests/test_llm_guardrails.py` (6 tests: unavailable, malformed, dropped item, hallucinated value) |
| Frontend: overview, submission form, live run view, case details, history, scenarios, vendor master, policy | ✅ Done | Type check and `next build` clean; every screen checked by screenshot, including the live view mid-run and a real browser form submission |
| PostgreSQL | ⚠️ **Written for it, not yet run against it** | Uses only portable types; tests and dev run on SQLite. Needs a run with `DATABASE_URL=postgresql+psycopg://…` |
| Docker Compose | ⚠️ **Not verified** | Files written; the Docker engine was not running on the build machine |
| Gemini live call | ⚠️ **Not verified against the real API** (no key used) | Guardrail and fallback paths are tested with a mocked LLM |

**Test suite:** 36 passed (`pytest -q`, about 20 s).

## Run it locally (Windows / macOS / Linux)

**Backend** (Python 3.10+):
```bash
cd backend
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt        # macOS/Linux: .venv/bin/pip
.venv/Scripts/python -m pytest -q                     # 36 tests
.venv/Scripts/python -m uvicorn app.main:app --port 8000
```
Optional settings are in `backend/.env` (copy `backend/.env.example`). With no settings it uses SQLite (`backend/vendorgate.db`) and template explanations.

**Frontend** (Node 20+):
```bash
cd frontend
npm install        # if registry.npmjs.org is blocked on your network, add: --registry=https://registry.yarnpkg.com/
npm run dev        # http://localhost:3000   (API URL: NEXT_PUBLIC_API_URL, default http://localhost:8000)
```

**Reset demo data:** stop the API, then delete `backend/vendorgate.db` and `backend/storage/`. They are recreated (and the vendor master re-seeded) on start.

**PostgreSQL:** create a database, then set `DATABASE_URL=postgresql+psycopg://USER:PASS@localhost:5432/vendorgate` in `backend/.env`. Tables are created on start.

**Docker (unverified):** `docker compose up --build` → http://localhost:3000.

## Demo scenarios (deterministic)

| # | Scenario | Expected | What it shows |
|---|---|---|---|
| 1 | Clean vendor (bank letter is a **scan**) | APPROVED | OCR, provenance, "PVT LTD" ≡ "Private Limited", spacing-insensitive matching |
| 2 | Missing GST certificate | PENDING · vendor | Completeness check; the follow-up names the exact document |
| 3 | Bank account held by "Harbourline Traders" | PENDING · manual review | Conservative name matching; both values side by side; never auto-approve or auto-reject |
| 4 | GST certificate of another taxpayer | REJECTED | GSTIN embeds a PAN → the certificate belongs to a different legal entity (hard-failure rule) |
| 5 | Bank account already used by vendor V-1007 | REJECTED | Duplicate detection vs vendor master; the vendor notice does not leak the other vendor |

Extra cases covered by tests (can be shown live through the form): GSTIN typo (checksum fails) → PENDING · vendor; corrupt PDF or `.exe` upload → PENDING · vendor, no crash; bank letter uploaded in the GST slot → PENDING · vendor.

## 5-minute demo script

1. **0:00 Overview (20 s).** "Procurement's queue: what's approved, what's waiting on the vendor, and what's waiting on us." Point at the status bar and top issues.
2. **0:20 Happy path via the real form (80 s).** *New submission → Fill with a sample vendor → Clean vendor.* Show that real files are attached, then **Submit**. Narrate the live run: stage 3 OCRs the scanned bank letter. → **Approved**. Open **Documents & extraction**: "account number read by OCR at 98% confidence, with page and method". Open **Field comparison**.
3. **1:40 Edge case: bank holder mismatch (60 s).** *Demo scenarios → Run.* → **Pending · manual review**. Show the side-by-side values and similarity 0.04, and the *Why this policy* line. "Paying a different party is the classic fraud pattern, so the system neither approves nor rejects; a human decides." Record a review note and point out that the automated status stays the same.
4. **2:40 Edge case: certificate of a different taxpayer (50 s).** → **Rejected**. "The GSTIN embeds the PAN; the certificate's PAN isn't this company's. That's an identity conflict, not a typo, so it is one of only three hard-failure rules."
5. **3:30 Edge case: missing document (30 s).** → **Pending · vendor**, with the follow-up request naming the exact document.
6. **4:00 Design (45 s).** *Onboarding policy* page: every rule in one file; the decision is a pure function; the LLM only phrases text and the app works without it; identifiers are masked; "format valid ≠ verified, and we say so".
7. **4:45 Close (15 s).** Next steps: GST portal / MCA / penny-drop verification, a vendor resubmission link, sanctions screening.

## Known limitations / next steps
- No external verification (GST portal, MCA, bank penny-drop, sanctions). Shown in the UI and every summary.
- No authentication or roles (single internal reviewer persona).
- Vendor resubmission creates a new case rather than versioning the old one.
- Emails are drafts and are not sent.
- Regex parsers are tuned to the generated layouts plus common OCR artefacts. Unfamiliar real-world layouts would fall to `DOC_KEY_FIELDS` → manual review, or to the opt-in LLM-assisted extraction (grounded in the text).
