"""The end-to-end invoice processing pipeline.

Each of the 11 stages is persisted as a ProcessingStep row and updated as it really
executes (pending -> running -> completed | warning | failed | skipped), so the live
view in the UI reflects actual backend state. If a stage raises, the run is marked
failed, later stages are skipped, the results so far are kept, and the invoice goes
to NEEDS_REVIEW. A failed run is never reported as successful.
"""
from __future__ import annotations

import logging
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import (DecisionReport, Invoice, InvoiceItem, ProcessingRun, ProcessingStep,
                                 ValidationResult, utcnow)
from app.schemas.extraction import ExtractedInvoice, ExtractedLineItem
from app.services import ocr_service, pdf_extractor
from app.services.ai_extractor import (METHOD_GEMINI, ExtractionOutcome, GeminiExtractor,
                                       RuleBasedExtractor)
from app.services.checks import FAIL, REVIEW, WARN, Check, fmt, jsonable
from app.services.decision_engine import NEEDS_REVIEW, decide
from app.services.duplicate_detector import detect_duplicates
from app.services.po_matcher import match_po
from app.services.validation_engine import validate_fields, validate_financials
from app.services.vendor_matcher import match_vendor

logger = logging.getLogger(__name__)

STAGES = [
    ("received", "Invoice received"),
    ("text_extraction", "PDF text extraction"),
    ("ocr", "OCR processing"),
    ("ai_extraction", "AI information extraction"),
    ("data_validation", "Data validation"),
    ("vendor_verification", "Vendor verification"),
    ("po_matching", "Purchase order matching"),
    ("duplicate_detection", "Duplicate detection"),
    ("financial_validation", "Financial validation"),
    ("decision", "Decision generation"),
    ("audit", "Audit record saved"),
]


class StageFailed(Exception):
    def __init__(self, key: str, message: str):
        super().__init__(message)
        self.key = key


@dataclass
class Ctx:
    invoice: Invoice
    run: ProcessingRun
    text: str = ""
    text_source: str | None = None
    ocr_confidence: float | None = None
    outcome: ExtractionOutcome | None = None
    data: ExtractedInvoice | None = None
    checks: list[Check] = field(default_factory=list)
    vendor_match: object = None
    po_match: object = None
    dup: object = None
    financial_summary: dict = field(default_factory=dict)
    decision: object = None

    @property
    def confidence(self) -> float:
        # Reviewer-corrected values are human-verified.
        if self.text_source == "reviewer_corrected":
            return 1.0
        return self.invoice.extraction_confidence or 0.0


def create_run(db: Session, invoice: Invoice, run_type: str = "initial") -> ProcessingRun:
    run = ProcessingRun(invoice_id=invoice.id, run_type=run_type, status="queued")
    db.add(run)
    db.flush()
    for i, (key, name) in enumerate(STAGES, start=1):
        db.add(ProcessingStep(run_id=run.id, order=i, key=key, name=name, status="pending"))
    invoice.status = "processing"
    db.commit()
    return run


def execute_run(run_id: int) -> None:
    """Entry point for the background worker. Owns its own DB session."""
    db = SessionLocal()
    try:
        _execute(db, run_id)
    finally:
        db.close()


def _status_from_checks(checks: list[Check]) -> str:
    return "warning" if any(c.status in (FAIL, WARN) and c.severity != "info" for c in checks) else "completed"


def _execute(db: Session, run_id: int) -> None:
    run = db.get(ProcessingRun, run_id)
    invoice = db.get(Invoice, run.invoice_id)
    steps = {s.key: s for s in run.steps}
    run.status = "running"
    db.commit()
    ctx = Ctx(invoice=invoice, run=run)
    revalidation = run.run_type == "revalidation"

    def stage(key: str, fn: Callable[[], tuple[str, str, dict]]) -> None:
        step = steps[key]
        step.status, step.started_at = "running", utcnow()
        db.commit()
        t0 = time.perf_counter()
        try:
            status, message, details = fn()
        except Exception as exc:  # stage failure: record and stop
            step.status, step.message = "failed", f"{type(exc).__name__}: {exc}"
            step.details = {"error": str(exc)}
            step.finished_at, step.duration_ms = utcnow(), int((time.perf_counter() - t0) * 1000)
            db.commit()
            logger.error("Run %s stage %s failed: %s\n%s", run.id, key, exc, traceback.format_exc())
            raise StageFailed(key, str(exc)) from exc
        step.status, step.message, step.details = status, message, jsonable(details)
        step.finished_at, step.duration_ms = utcnow(), int((time.perf_counter() - t0) * 1000)
        db.commit()
        if settings.STAGE_DELAY_MS:
            time.sleep(settings.STAGE_DELAY_MS / 1000)

    try:
        stage("received", lambda: _received(invoice, revalidation))
        if revalidation:
            for key in ("text_extraction", "ocr", "ai_extraction"):
                steps[key].status = "skipped"
                steps[key].message = "Re-validation run: using reviewer-corrected data, document not re-read."
            db.commit()
            ctx.data = invoice_to_extracted(invoice)
            ctx.text_source = "reviewer_corrected" if invoice.corrections_json else invoice.text_source
            ctx.ocr_confidence = invoice.ocr_confidence
        else:
            stage("text_extraction", lambda: _text_extraction(ctx))
            stage("ocr", lambda: _ocr(ctx))
            stage("ai_extraction", lambda: _ai_extraction(db, ctx))
        stage("data_validation", lambda: _data_validation(ctx))
        stage("vendor_verification", lambda: _vendor(db, ctx))
        stage("po_matching", lambda: _po(db, ctx))
        stage("duplicate_detection", lambda: _duplicates(db, ctx))
        stage("financial_validation", lambda: _financial(db, ctx))
        stage("decision", lambda: _decision(ctx))
        stage("audit", lambda: _audit(db, ctx))
        run.status, run.finished_at = "completed", utcnow()
        db.commit()
    except StageFailed as failure:
        db.rollback()
        run = db.get(ProcessingRun, run_id)
        invoice = db.get(Invoice, run.invoice_id)
        for s in run.steps:
            if s.status in ("pending", "running"):
                s.status, s.message = "skipped", f"Not run because '{failure.key}' failed."
        stage_name = dict(STAGES)[failure.key]
        reason = f"Processing failed at '{stage_name}': {failure}. Results up to that stage are preserved; a human must review this invoice."
        _supersede_automated(db, invoice.id)
        db.add(DecisionReport(
            invoice_id=invoice.id, run_id=run.id, decision_type="automated", status=NEEDS_REVIEW,
            reason=reason, actor="system", report={"status": NEEDS_REVIEW, "reason": reason, "failed_stage": failure.key,
                                                   "recommended_actions": ["Fix the cause (e.g. API key, unreadable file) and re-process, or enter values manually."]},
        ))
        invoice.status = "failed"
        invoice.automated_decision = invoice.final_decision = NEEDS_REVIEW
        invoice.processed_at = utcnow()
        run.status, run.error, run.finished_at = "failed", str(failure), utcnow()
        db.commit()


# --------------------------------------------------------------------------- #
# Stages
# --------------------------------------------------------------------------- #
def _received(inv: Invoice, revalidation: bool):
    if not Path(inv.stored_path).exists():
        raise FileNotFoundError("stored PDF is missing")
    msg = f"{inv.original_filename} ({inv.file_size / 1024:.1f} KB) received."
    if revalidation:
        msg += " Re-validating with reviewer corrections."
    return "completed", msg, {"filename": inv.original_filename, "size_bytes": inv.file_size, "sha256": inv.file_hash}


def _text_extraction(ctx: Ctx):
    result = pdf_extractor.extract_text(ctx.invoice.stored_path)
    ctx.invoice.page_count = result.page_count
    ctx.text = result.text
    sufficient = result.char_count >= settings.MIN_TEXT_CHARS
    ctx.text_source = "pdf_text" if sufficient else None
    details = {"pages": result.page_count, "characters": result.char_count, "preview": result.text[:400]}
    if sufficient:
        return "completed", f"Machine-readable text found: {result.char_count} characters on {result.page_count} page(s).", details
    return "warning", f"Only {result.char_count} characters of text — looks like a scanned image. OCR required.", details


def _ocr(ctx: Ctx):
    if ctx.text_source == "pdf_text":
        return "skipped", "Not needed: the PDF has a usable text layer.", {}
    if not ocr_service.is_available():
        if settings.gemini_enabled:
            ctx.text_source = "ocr_unavailable"
            return "warning", "Tesseract is not installed; Gemini will read the scanned image directly.", {}
        raise RuntimeError("Document has no text layer and Tesseract OCR is not installed")
    result = ocr_service.ocr_pdf(ctx.invoice.stored_path)
    ctx.text, ctx.text_source, ctx.ocr_confidence = result.text, "ocr", result.mean_confidence
    status = "completed" if result.mean_confidence >= settings.MIN_OCR_CONFIDENCE else "warning"
    return status, f"OCR read {result.word_count} words at {result.mean_confidence:.0f}% mean confidence.", {
        "words": result.word_count, "mean_confidence": result.mean_confidence, "preview": result.text[:400]}


def _ai_extraction(db: Session, ctx: Ctx):
    inv = ctx.invoice
    if settings.gemini_enabled:
        extractor = GeminiExtractor(settings.GEMINI_API_KEY, settings.GEMINI_MODEL)
        send_pdf = settings.GEMINI_SEND_PDF == "always" or ctx.text_source != "pdf_text"
        outcome = extractor.extract(Path(inv.stored_path).read_bytes() if send_pdf else None, ctx.text)
        outcome.notes.append("Gemini input: " + ("PDF file + text (scanned or low-text document)" if send_pdf else "extracted text only (text-based PDF, faster)"))
    else:
        if not ctx.text.strip():
            raise RuntimeError("No text available for the rule-based parser")
        outcome = RuleBasedExtractor().extract(ctx.text, source=ctx.text_source or "pdf_text", ocr_confidence=ctx.ocr_confidence)
    ctx.outcome, ctx.data = outcome, outcome.data
    save_extraction(db, inv, outcome, ctx.text_source, ctx.ocr_confidence)
    d = outcome.data
    label = f"Gemini ({outcome.model})" if outcome.method == METHOD_GEMINI else "Rule-based parser — TEST MODE (no GEMINI_API_KEY)"
    found = [k for k in ("invoice_number", "invoice_date", "vendor_name", "po_number", "total_amount") if getattr(d, k) is not None]
    msg = (f"{label}: {len(found)}/5 key fields, {len(d.line_items)} line item(s), confidence {outcome.confidence:.0%}. "
           f"Invoice {d.invoice_number or '—'} from {d.vendor_name or '—'} for {fmt(d.total_amount, d.currency)}.")
    status = "warning" if d.missing_fields or outcome.confidence < settings.MIN_EXTRACTION_CONFIDENCE else "completed"
    return status, msg, {"method": outcome.method, "model": outcome.model, "attempts": outcome.attempts,
                         "confidence": outcome.confidence, "missing_fields": d.missing_fields,
                         "extracted": d.to_jsonable(), "notes": outcome.notes}


def _data_validation(ctx: Ctx):
    checks = validate_fields(ctx.data, ctx.confidence, ctx.text_source, ctx.ocr_confidence)
    ctx.checks += checks
    missing = ctx.data.compute_missing()
    msg = "All required fields present." if not missing else "Missing: " + ", ".join(m.replace("_", " ") for m in missing) + " (not guessed)."
    return _status_from_checks(checks), msg, {"checks": [c.to_dict() for c in checks]}


def _vendor(db: Session, ctx: Ctx):
    low = ctx.confidence < settings.MIN_EXTRACTION_CONFIDENCE
    vm = match_vendor(db, ctx.data, low_confidence=low)
    ctx.vendor_match = vm
    ctx.invoice.vendor_id = vm.vendor.id if vm.vendor else None
    ctx.checks += vm.checks
    msg = (f"Matched {vm.vendor.name} ({vm.vendor.vendor_code}) by {vm.method.replace('_', ' ')}; status {vm.vendor.status}."
           if vm.vendor else vm.checks[0].message)
    return _status_from_checks(vm.checks), msg, {"vendor_id": vm.vendor.id if vm.vendor else None, "method": vm.method,
                                                 "checks": [c.to_dict() for c in vm.checks]}


def _po(db: Session, ctx: Ctx):
    pm = match_po(db, ctx.data, ctx.vendor_match.vendor, ctx.invoice.id)
    ctx.po_match = pm
    ctx.invoice.purchase_order_id = pm.po.id if pm.po else None
    ctx.checks += pm.checks
    if pm.po:
        msg = f"Matched {pm.po.po_number} ({pm.method}); {len(pm.line_comparison)} line(s) compared."
    else:
        msg = next((c.message for c in pm.checks if c.status != "pass"), "No PO matched.")
    return _status_from_checks(pm.checks), msg, {"po_number": pm.po.po_number if pm.po else None, "method": pm.method,
                                                 "candidates": pm.candidates, "line_comparison": pm.line_comparison,
                                                 "checks": [c.to_dict() for c in pm.checks]}


def _duplicates(db: Session, ctx: Ctx):
    dr = detect_duplicates(db, ctx.invoice, ctx.data, ctx.vendor_match.vendor)
    ctx.dup = dr
    ctx.invoice.duplicate_of_id = dr.duplicate_of.id if dr.duplicate_of else None
    ctx.checks += dr.checks
    return _status_from_checks(dr.checks), dr.checks[0].message, {"kind": dr.kind, "matches": dr.matches}


def _financial(db: Session, ctx: Ctx):
    checks, summary = validate_financials(db, ctx.data, ctx.po_match.po, ctx.invoice.id)
    ctx.checks += checks
    ctx.financial_summary = summary
    bad = [c for c in checks if c.status == FAIL]
    msg = f"{len(checks) - len(bad)}/{len(checks)} financial checks passed." + (f" {bad[0].message}" if bad else "")
    return _status_from_checks(checks), msg, {"summary": summary, "checks": [c.to_dict() for c in checks]}


def _decision(ctx: Ctx):
    inv, d = ctx.invoice, ctx.data
    context = {
        "invoice_number": d.invoice_number, "vendor_name": ctx.vendor_match.vendor.name if ctx.vendor_match.vendor else d.vendor_name,
        "po_number": ctx.po_match.po.po_number if ctx.po_match.po else None, "po_match_method": ctx.po_match.method,
        "po_candidates": ctx.po_match.candidates, "line_comparison": ctx.po_match.line_comparison,
        "financial": ctx.financial_summary, "duplicate": {"kind": ctx.dup.kind, "matches": ctx.dup.matches},
        "due_date": d.due_date, "payment_terms": d.payment_terms, "currency": d.currency,
        "total_amount": d.total_amount, "extraction_method": inv.extraction_method,
        "extraction_confidence": inv.extraction_confidence, "text_source": inv.text_source,
    }
    ctx.decision = decide(ctx.checks, context)
    status = {"APPROVED": "completed", "NEEDS_REVIEW": "warning", "REJECTED": "warning"}[ctx.decision.status]
    return status, f"{ctx.decision.status.replace('_', ' ')} — {ctx.decision.reason}", {"status": ctx.decision.status}


def _audit(db: Session, ctx: Ctx):
    inv, run = ctx.invoice, ctx.run
    for c in ctx.checks:
        db.add(ValidationResult(run_id=run.id, invoice_id=inv.id, check_key=c.key, category=c.category,
                                status=c.status, severity=c.severity, message=c.message, details=c.to_dict()["details"]))
    _supersede_automated(db, inv.id)
    report = DecisionReport(invoice_id=inv.id, run_id=run.id, decision_type="automated", status=ctx.decision.status,
                            reason=ctx.decision.reason, report=ctx.decision.report, actor="system")
    db.add(report)
    inv.automated_decision = inv.final_decision = ctx.decision.status
    inv.status, inv.processed_at = "processed", utcnow()
    db.flush()
    return "completed", f"Saved decision #{report.id}, {len(ctx.checks)} check results and the full stage log for run #{run.id}.", {
        "decision_report_id": report.id, "checks_saved": len(ctx.checks)}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _supersede_automated(db: Session, invoice_id: int) -> None:
    for old in db.query(DecisionReport).filter(DecisionReport.invoice_id == invoice_id, DecisionReport.is_current.is_(True)):
        old.is_current = False


HEADER_FIELDS = ["invoice_number", "invoice_date", "due_date", "vendor_name", "vendor_address", "vendor_tax_id",
                 "po_number", "currency", "subtotal", "tax_amount", "total_amount", "payment_terms"]


def save_extraction(db: Session, inv: Invoice, outcome: ExtractionOutcome, text_source: str | None, ocr_conf: float | None) -> None:
    d = outcome.data
    for f in HEADER_FIELDS:
        setattr(inv, f, getattr(d, f))
    inv.items = [InvoiceItem(description=li.description, quantity=li.quantity, unit_price=li.unit_price,
                             tax_rate=li.tax_rate, line_total=li.line_total) for li in d.line_items]
    inv.extracted_json = {**d.to_jsonable(), "_method": outcome.method, "_model": outcome.model}
    inv.extraction_method = outcome.method
    inv.extraction_confidence = outcome.confidence
    inv.text_source = text_source
    inv.ocr_confidence = ocr_conf
    db.flush()


def invoice_to_extracted(inv: Invoice) -> ExtractedInvoice:
    payload = {f: getattr(inv, f) for f in HEADER_FIELDS}
    payload["line_items"] = [ExtractedLineItem(description=i.description, quantity=i.quantity, unit_price=i.unit_price,
                                               tax_rate=i.tax_rate, line_total=i.line_total) for i in inv.items]
    original = inv.extracted_json or {}
    payload["extraction_warnings"] = original.get("extraction_warnings", [])
    return ExtractedInvoice.model_validate(payload)
