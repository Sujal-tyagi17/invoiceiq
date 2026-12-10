# InvoiceIQ

**AI-assisted invoice processing for accounts payable.** Upload a vendor invoice PDF and get an explained decision of **Approved**, **Needs review** or **Rejected**. You can follow every step as it runs.

![Live processing](docs/screenshot-live-processing.png)

## How it works

The AI only **reads** the invoice. Every check and every decision is a deterministic rule computed with exact decimal arithmetic, so each outcome can be explained and reproduced.

| # | Stage | What happens |
|---|---|---|
| 1 | Invoice received | Validates the PDF and fingerprints it (SHA-256) |
| 2 | Text extraction | Reads the PDF text layer with PyMuPDF |
| 3 | OCR | Runs Tesseract only when the PDF is a scanned image |
| 4 | AI extraction | Gemini returns structured JSON, validated against a strict schema. Missing values stay empty and are never guessed |
| 5 | Data validation | Required fields, dates and confidence thresholds |
| 6 | Vendor verification | Checks the vendor master by GSTIN, then name. Catches blocked or unknown vendors and GSTIN mismatches |
| 7 | PO matching | Matches the PO number and compares each line's description, quantity and unit price. An ambiguous PO is never auto-selected |
| 8 | Duplicate detection | Same file, same vendor and invoice number, or same amount within a few days |
| 9 | Financial validation | Line maths, subtotal, tax at the printed rates, total, currency, and the PO balance within tolerance |
| 10 | Decision | Approve, review or reject, with reasons and recommended next actions |
| 11 | Audit | Saves every check, decision and stage log |

### Decision rules

- **Rejected:** a confirmed duplicate, or a vendor that is unregistered or blocked.
- **Needs review:** missing or uncertain data, an ambiguous or unknown PO, amount or price differences beyond tolerance, tax or arithmetic errors, a GSTIN mismatch, or a possible duplicate.
- **Approved:** all checks pass.

Tolerance is **1% of the PO value or ₹500, whichever is higher**, and can be changed in configuration. Invoices are compared with the PO's *remaining* balance, so partial billing works and over-billing spread across several invoices is caught.

### Human in the loop

Reviewers can correct extracted fields and re-run validation, or approve or reject manually with a required reason. The automated decision is never overwritten; both are kept in the audit trail. A duplicate of an already-approved invoice cannot be approved.

### Reliability

Temporary Gemini errors (overload, rate limits) are retried, then backup models are tried in order. If extraction still fails, the run is marked **failed**, results so far are kept, the invoice goes to review, and it can be retried with one click. A failed run is never shown as a success.

## Features

- **Overview:** KPIs, processing trend, outcome mix, invoice amounts over time and the most common exceptions. All figures come from the database.
- **Process invoice:** drag-and-drop upload, or run one of the sample invoices.
- **Live processing:** real stage-by-stage status with durations and details.
- **Invoice report:** the document next to the extracted data, PO match, financial comparison, vendor check and audit trail.
- **Invoices:** search and filter by status, vendor, date and amount.
- **Purchase orders:** search, filter, view line items and remaining balance, create and edit.

![Overview](docs/screenshot-overview.png)

## Tech stack

**Frontend:** Next.js 15 (App Router), TypeScript, Tailwind CSS, Recharts, Lucide
**Backend:** Python, FastAPI, Pydantic, SQLAlchemy, SQLite (PostgreSQL-ready)
**Documents and AI:** Google Gemini, PyMuPDF, Tesseract OCR
**Tests:** pytest (55 tests: unit and end-to-end)

## Run locally

Requires Python 3.11+ and Node 20+. Tesseract is optional and only used for scanned PDFs: [Windows installer](https://github.com/UB-Mannheim/tesseract/wiki) (detected automatically), `brew install tesseract` on Mac, or `apt install tesseract-ocr` on Linux.

```bash
# Backend
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example .env          # then add GEMINI_API_KEY
python seed.py --reset           # creates tables and loads sample vendors and POs
uvicorn app.main:app --reload --port 8000
```

```bash
# Frontend (new terminal)
cd frontend
npm install
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local
npm run dev
```

Open http://localhost:3000. API docs are at http://localhost:8000/docs.

Get a free Gemini key at [Google AI Studio](https://aistudio.google.com/apikey). Without a key, the app runs in a clearly labelled **test mode** that reads invoices with a rule-based parser instead of AI.

## Deploy

The repo includes a Render Blueprint (`render.yaml`) that deploys both services:

1. In Render, choose **New → Blueprint** and select this repo.
2. Enter `GEMINI_API_KEY` when prompted, then click **Apply**.
3. When both services are live, open the `invoiceiq-web` URL.

On the free tier, services sleep when idle and the SQLite data resets on restart. Vendors and POs are reloaded automatically. Set `DATABASE_URL` to a hosted Postgres database for persistent data.

## Sample data

Synthetic, fictional data only.

- `sample_data/purchase_orders/master_data.json`: 6 vendors (one blocked) and 12 purchase orders
- `sample_data/invoices/`: 12 invoices in three layouts: happy path, duplicate, amount mismatch, missing number, missing date, scanned, unregistered vendor, multi-line, tax mismatch, ambiguous PO, within tolerance, partial billing
- `sample_data/test_invoices/`: 9 invoices in a fourth layout with split CGST and SGST: blocked vendor, GSTIN mismatch, quantity over PO, near-duplicate, line arithmetic error, currency mismatch, skewed scan

Regenerate them with `python sample_data/generate_invoices.py` and `python sample_data/generate_test_invoices.py`.

## Tests

```bash
cd backend
pytest -q
```

The tests cover extraction and OCR, AI response parsing, vendor and PO matching, decimal financial checks, the tolerance rule, duplicate detection, decision rules, reviewer corrections and overrides, Gemini retries and fallback (mocked), stage-failure handling, and end-to-end runs of the main scenarios.

## Configuration

All settings are environment variables, listed in `.env.example`. The main ones:

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | none | Enables AI extraction |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Main model |
| `GEMINI_FALLBACK_MODELS` | `gemini-3.5-flash-lite,gemini-3.8-flash,gemini-2.5-flash-lite` | Tried in order when the main model is unavailable |
| `TOLERANCE_PERCENT` / `TOLERANCE_ABSOLUTE` | `1` / `500` | Allowed difference from the PO |
| `MIN_EXTRACTION_CONFIDENCE` | `0.75` | Below this, the invoice goes to review |
| `DATABASE_URL` | SQLite | Any SQLAlchemy URL |
| `STAGE_DELAY_MS` | `200` | Short pause between stages so the live view is easy to follow |

## Project structure

```
invoiceiq/
├── backend/
│   ├── app/
│   │   ├── api/        REST endpoints
│   │   ├── core/       config, database, logging
│   │   ├── models/     SQLAlchemy tables
│   │   ├── schemas/    extraction schema
│   │   └── services/   pipeline, extraction, OCR, matching, validation, duplicates, decisions
│   ├── tests/
│   ├── seed.py
│   └── Dockerfile
├── frontend/           Next.js app (pages, components, hooks, lib, types)
├── sample_data/        invoices, test invoices, vendors and POs, generators
├── docs/               screenshots
├── render.yaml
└── .env.example
```

## Limitations

- Single demo user; there is no login or roles.
- Background processing runs in-process. A production version would use a job queue and object storage.
- The test-mode parser is tuned to common Indian invoice layouts and is a fallback only.
- Multi-page invoices where line items span pages have not been tested.
