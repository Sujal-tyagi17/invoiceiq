# InvoiceIQ: AI-assisted invoice processing and decision automation

*Zamp AI Solutions Associate case study, PS-1 (Finance / Accounts Payable)*

InvoiceIQ takes a vendor invoice PDF and turns it into a clear, explained decision: **APPROVED**, **NEEDS REVIEW** or **REJECTED**. Every stage in between is visible while it runs and is stored for audit.

> **Design principle:** the AI only reads the document. Every check and every decision is a deterministic rule computed with `Decimal` arithmetic, so every outcome can be explained and reproduced.

---

## 1. Problem

An AP team receives hundreds of PDF invoices a month. For each one, someone opens it, finds the PO, compares amounts, checks tax and the vendor, looks for duplicates and decides what to do. Invoices are messy: different layouts, scanned pages, missing fields, bundled lines and amounts that are close but not exact. Mistakes are expensive, especially duplicate payments and paying unapproved vendors.

## 2. Solution overview

| Stage | What happens | Where |
|---|---|---|
| 1 Invoice received | File validated (type, size, `%PDF` magic bytes), SHA-256 fingerprint, stored for audit | `api/invoices.py` |
| 2 PDF text extraction | PyMuPDF reads the text layer and rebuilds visual lines so table rows stay intact | `services/pdf_extractor.py` |
| 3 OCR | Runs only if the text layer is too thin (< 80 chars): Tesseract at 300 dpi with orientation fix and confidence score | `services/ocr_service.py` |
| 4 AI extraction | Gemini returns strict JSON, validated by Pydantic; bad JSON is retried once and then the stage **fails** (no value is ever made up) | `services/ai_extractor.py` |
| 5 Data validation | Required fields, date sanity, extraction and OCR confidence thresholds | `services/validation_engine.py` |
| 6 Vendor verification | Match by GSTIN, then normalized name, then fuzzy name; blocked, unknown and tax-ID mismatch handling | `services/vendor_matcher.py` |
| 7 PO matching | Explicit PO number → verify vendor and status → compare lines (description similarity, qty, unit price). No PO number → candidates are listed, **never auto-selected** | `services/po_matcher.py` |
| 8 Duplicate detection | File fingerprint, vendor + normalized invoice number, near-duplicates (same vendor + amount, close dates) | `services/duplicate_detector.py` |
| 9 Financial validation | qty × price, subtotal = Σ lines, tax from printed rates, total = subtotal + tax, currency, PO remaining balance vs tolerance | `services/validation_engine.py` |
| 10 Decision | Pure function over all check results | `services/decision_engine.py` |
| 11 Audit record | Every check result, decision and stage log saved | `services/processing_pipeline.py` |

### Decision rules

- **REJECTED:** a check with severity *reject* failed. Only two hard rules: a **confirmed duplicate**, or a **vendor that is unregistered or blocked**.
- **NEEDS REVIEW:** any check with severity *review* failed or warned: missing or uncertain data, low confidence, PO missing or ambiguous, price or amount beyond tolerance, tax or arithmetic errors, GSTIN mismatch.
- **APPROVED:** everything else.
- Missing information or low AI confidence **never** causes an automatic rejection.
- Every decision carries: reason, checks passed, checks failed, warnings, amount differences, PO comparison and recommended next actions.

### Tolerance

The default is **1% of the PO value or ₹500, whichever is higher**. It is configurable through `TOLERANCE_PERCENT` and `TOLERANCE_ABSOLUTE`. Invoices are compared with the PO's **remaining** balance, meaning the PO amount minus invoices already approved against it, so split or partial invoices work and over-billing across several invoices is caught.

### Human in the loop

- Reviewers can **correct extracted fields** and **re-validate**. A new run uses the corrected data and skips stages 2–4. The original machine extraction is kept unchanged in `extracted_json`.
- Reviewers can **approve or reject manually**. A reason of at least 10 characters is required, and the reviewer identity and timestamp are recorded. The automated decision is **never overwritten**; both are stored, and `is_current` marks the one in force.
- Approving a duplicate of an already-approved invoice is blocked with HTTP 409, so a duplicate can never create a second payable record.

## 3. Architecture

```
Next.js 15 (App Router, TS, Tailwind v4, Recharts, Lucide)
   │  REST + polling (400 ms) for the live view
FastAPI ─ Pydantic ─ SQLAlchemy 2 ─ SQLite (portable to PostgreSQL via DATABASE_URL)
   │
   ├─ PyMuPDF (text layer, page render)   ├─ Tesseract (OCR)   └─ Google Gemini (structured JSON)
```

Processing runs in a background task. Each stage writes its own status (`pending → running → completed | warning | failed | skipped`), message, details and duration to `processing_steps`, so the UI shows real backend state rather than an animation. If a stage throws, the run is marked **failed**, later stages are marked skipped, earlier results are kept, and the invoice goes to NEEDS REVIEW.

**Tables:** `vendors, purchase_orders, purchase_order_items, invoices, invoice_items, processing_runs, processing_steps, validation_results, decision_reports`.

**UI pages:** Overview dashboard (KPIs and 4 charts from the database) · Process invoice (drag-and-drop upload plus sample invoices) · Live processing view · Invoice details (document preview and extracted data on the left; decision, review, PO match, financial comparison, vendor and audit trail on the right) · Invoice history (search plus status, vendor, date and amount filters) · Purchase orders (search, filters, expandable lines, create and edit).

## 4. Edge cases (all run through the same pipeline)

| # | Sample file | Scenario | Result |
|---|---|---|---|
| 01 | `01_happy_path_nimbus.pdf` | Clean invoice, exact PO match | APPROVED |
| 02 | `02_duplicate_nimbus_resent.pdf` | **Duplicate:** same vendor and invoice number, different layout and filename | REJECTED (links the original) |
| 03 | `03_amount_mismatch_sahyadri.pdf` | **Amount mismatch:** ₹7,450 vs PO ₹6,800 (+9.56%, ₹9,750 over, tolerance ₹1,020) | NEEDS REVIEW |
| 04 | `04_missing_invoice_number_vertex.pdf` | **Missing information:** no invoice number | NEEDS REVIEW |
| 05 | `05_missing_date_indigo.pdf` | Missing invoice date | NEEDS REVIEW |
| 06 | `06_scanned_kaveri.pdf` | **Scanned PDF:** no text layer → OCR at ~91% confidence | APPROVED (with OCR note) |
| 07 | `07_invalid_vendor_apex.pdf` | Vendor not in the vendor master (also quotes another vendor's PO) | REJECTED |
| 08 | `08_multi_line_sahyadri.pdf` | 2 lines, 12% + 18% GST | APPROVED |
| 09 | `09_tax_mismatch_vertex.pdf` | 18% printed but ₹25,000 charged (should be ₹22,500) | NEEDS REVIEW |
| 10 | `10_ambiguous_po_kaveri.pdf` | No PO number; two open POs fit | NEEDS REVIEW (candidates listed) |
| 11 | `11_within_tolerance_indigo.pdf` | +₹400 vs PO, inside the ₹840 tolerance | APPROVED |
| 12 | `12_partial_po_nimbus.pdf` | 10 of 25 licences billed | APPROVED (₹36,000 left on PO) |

Run 01 before 02 so the duplicate has an original. Uploading 01 a second time under any filename is caught by the file fingerprint.

## 5. Setup

Requirements: Python 3.11+, Node 20+, and optionally Tesseract for scanned PDFs: on Windows run the UB Mannheim installer (https://github.com/UB-Mannheim/tesseract/wiki); the default install folder is found automatically, no PATH change needed. Mac: `brew install tesseract`; Linux: `apt install tesseract-ocr`. Without Tesseract, Gemini reads scanned pages directly.

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example .env                                 # then set GEMINI_API_KEY
python ../sample_data/generate_invoices.py              # (re)generate the 12 sample PDFs
python seed.py --reset                                  # tables + 6 vendors + 12 POs
uvicorn app.main:app --reload --port 8000               # API docs: http://localhost:8000/docs

# Frontend (new terminal)
cd frontend
npm install
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local
npm run dev                                             # http://localhost:3000
```

### Gemini key and test mode

Get a free key at <https://aistudio.google.com/apikey>, put it in `backend/.env` as `GEMINI_API_KEY=...` and restart the API. `/api/health` and the top banner show which mode is active.

Without a key, the app runs in **TEST MODE**: a deterministic, label-based parser reads the text or OCR layer. It is clearly labelled everywhere (banner, stage log, invoice badge, stored `extraction_method = rule_based_test_mode`) and is **never presented as AI**. It also never invents values: anything it cannot read stays `null`.

### Environment variables

`GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_FALLBACK_MODELS`, `GEMINI_THINKING_BUDGET` (Gemini 2.5, 0 = fast), `GEMINI_THINKING_LEVEL` (Gemini 3+, low = fast), `TESSERACT_CMD`, `DATABASE_URL`, `FRONTEND_ORIGIN`, `NEXT_PUBLIC_API_URL` (frontend), `TOLERANCE_PERCENT`, `TOLERANCE_ABSOLUTE`, `MIN_EXTRACTION_CONFIDENCE`, `MIN_OCR_CONFIDENCE`, `POSSIBLE_DUPLICATE_WINDOW_DAYS`, `MAX_UPLOAD_MB`, `STAGE_DELAY_MS`, `DEMO_USER`, `ALLOW_DEMO_RESET`. See `.env.example`.

`STAGE_DELAY_MS` (default 200) adds a short pause between stages so a live audience can follow them. The pause is excluded from the measured durations. Set it to 0 for full speed.

### Deploying (to get a live link)

**Everything on Render (one click, recommended):** the repo includes `render.yaml`.
Render dashboard → **New → Blueprint** → select this repo → enter `GEMINI_API_KEY` when asked → **Apply**.
It creates `invoiceiq-api` (Docker, includes Tesseract) and `invoiceiq-web` (Next.js), and passes the API address to the frontend automatically. Open the `invoiceiq-web` URL when both show *Live*.

Free-tier notes: services sleep after ~15 min idle (first request then takes ~1 min, so open the site a few minutes before a demo); the SQLite database resets on restart (vendors and POs are re-seeded automatically). For persistence, set `DATABASE_URL` to a free Postgres (Neon/Supabase) and add `psycopg[binary]` to requirements.

**Alternative:** backend on Render (Docker, build context = repo root) and frontend on Vercel (root `frontend`, env `NEXT_PUBLIC_API_URL=https://<api>.onrender.com`).

## 6. Testing

```bash
cd backend && pytest -q          # 48 tests
```

**Unit tests:** PDF text extraction, OCR fallback, AI response parsing (fenced, malformed, wrong schema, null vs 0), date normalization, required fields, vendor matching (GSTIN, fuzzy, unknown, blocked, GSTIN mismatch), PO matching (normalization, explicit, other vendor's PO, ambiguous, unknown), Decimal financial checks, tolerance rule, decision priority.

**Integration tests (real API and pipeline):** happy path, duplicate (number and fingerprint), amount mismatch, missing information, scanned invoice, all other scenarios, reviewer correction and re-validation, override with reason, blocked duplicate approval, dashboard from the database, upload validation, **stage failure reported as failure**, PO create and edit, and the Gemini branch with a mocked API (including the retry on invalid JSON).

## 7. Known limitations

- **Gemini was not called live during development** (no network access from the build environment). The Gemini branch is covered by a mocked test. Run one real invoice after adding your key before the demo.
- The test-mode parser is tuned to common Indian invoice labels and layouts. It is a fallback, not a general extractor.
- Multi-page OCR and line items that span pages are untested with the sample set.
- The UI components follow shadcn/ui conventions (cva variants, `cn` helper) but were written by hand, because the shadcn registry was unreachable from the build environment.
- Single demo user; no authentication or roles.
- Tolerance compares the pre-tax subtotal with the PO's remaining pre-tax balance. Tax is validated separately against the printed line rates; a tax rate is never assumed.
- Background work uses FastAPI background tasks (in-process). A production version would use a queue (Celery or RQ) and object storage for PDFs.

## 8. Project structure

```
invoiceiq/
├── backend/   app/{api,core,models,schemas,services}, tests/, seed.py, Dockerfile, requirements.txt
├── frontend/  app/ (pages), components/ (ui + domain), hooks/, lib/, types/
├── sample_data/  invoices/*.pdf, purchase_orders/master_data.json, generate_invoices.py
├── docs/      DEMO_SCRIPT.md
└── .env.example
```

All company names, GSTINs and amounts are fictional.
