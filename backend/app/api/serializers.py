"""Model -> JSON helpers. Money is computed as Decimal and sent to the UI as numbers."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.entities import (DecisionReport, Invoice, ProcessingRun, PurchaseOrder, ValidationResult,
                                 Vendor)
from app.services.checks import money
from app.services.validation_engine import already_billed


def num(v):
    if v is None:
        return None
    return float(money(Decimal(v)))


def dt(v):
    return v.isoformat() + "Z" if v else None


def vendor_json(v: Vendor | None) -> dict | None:
    if v is None:
        return None
    return {"id": v.id, "vendor_code": v.vendor_code, "name": v.name, "tax_id": v.tax_id, "address": v.address,
            "email": v.email, "status": v.status}


def po_json(db: Session, po: PurchaseOrder | None, with_items: bool = True, exclude_invoice_id: int | None = None) -> dict | None:
    if po is None:
        return None
    billed, prior = already_billed(db, po, exclude_invoice_id)
    data = {
        "id": po.id, "po_number": po.po_number, "vendor": vendor_json(po.vendor), "po_date": po.po_date,
        "currency": po.currency, "approved_amount": num(po.approved_amount), "status": po.status,
        "description": po.description, "billed_amount": num(billed), "remaining_amount": num(po.approved_amount - billed),
        "approved_invoice_count": len(prior), "updated_at": dt(po.updated_at),
    }
    if with_items:
        data["items"] = [{"id": i.id, "description": i.description, "quantity": num(i.quantity), "unit_price": num(i.unit_price),
                          "tax_rate": num(i.tax_rate), "line_total": num(i.line_total)} for i in po.items]
    return data


def invoice_row(inv: Invoice) -> dict:
    return {
        "id": inv.id, "invoice_number": inv.invoice_number, "vendor_name": inv.vendor.name if inv.vendor else inv.vendor_name,
        "vendor_verified": inv.vendor_id is not None, "invoice_date": inv.invoice_date, "po_number": inv.po_number,
        "matched_po_number": inv.purchase_order.po_number if inv.purchase_order else None,
        "currency": inv.currency, "total_amount": num(inv.total_amount), "status": inv.status,
        "decision": inv.final_decision, "automated_decision": inv.automated_decision,
        "is_duplicate": inv.duplicate_of_id is not None, "processed_at": dt(inv.processed_at),
        "uploaded_at": dt(inv.uploaded_at), "original_filename": inv.original_filename,
        "extraction_method": inv.extraction_method,
    }


def decision_json(d: DecisionReport) -> dict:
    return {"id": d.id, "run_id": d.run_id, "decision_type": d.decision_type, "status": d.status, "reason": d.reason,
            "report": d.report, "actor": d.actor, "override_reason": d.override_reason, "is_current": d.is_current,
            "created_at": dt(d.created_at)}


def run_json(run: ProcessingRun | None) -> dict | None:
    if run is None:
        return None
    return {
        "id": run.id, "invoice_id": run.invoice_id, "run_type": run.run_type, "status": run.status, "error": run.error,
        "started_at": dt(run.started_at), "finished_at": dt(run.finished_at),
        "steps": [{"order": s.order, "key": s.key, "name": s.name, "status": s.status, "message": s.message,
                   "details": s.details, "started_at": dt(s.started_at), "finished_at": dt(s.finished_at),
                   "duration_ms": s.duration_ms} for s in run.steps],
    }


def validation_json(v: ValidationResult) -> dict:
    return {"check_key": v.check_key, "category": v.category, "status": v.status, "severity": v.severity,
            "message": v.message, "details": v.details}


def invoice_detail(db: Session, inv: Invoice) -> dict:
    runs = db.query(ProcessingRun).filter(ProcessingRun.invoice_id == inv.id).order_by(ProcessingRun.id.desc()).all()
    decisions = db.query(DecisionReport).filter(DecisionReport.invoice_id == inv.id).order_by(DecisionReport.id.asc()).all()
    latest_run = runs[0] if runs else None
    validations = []
    if latest_run:
        validations = [validation_json(v) for v in db.query(ValidationResult).filter(ValidationResult.run_id == latest_run.id)]
    dup = db.get(Invoice, inv.duplicate_of_id) if inv.duplicate_of_id else None
    return {
        **invoice_row(inv),
        "due_date": inv.due_date, "vendor_address": inv.vendor_address, "vendor_tax_id": inv.vendor_tax_id,
        "vendor_name_extracted": inv.vendor_name, "subtotal": num(inv.subtotal), "tax_amount": num(inv.tax_amount),
        "payment_terms": inv.payment_terms, "file_hash": inv.file_hash, "file_size": inv.file_size,
        "page_count": inv.page_count, "text_source": inv.text_source, "ocr_confidence": inv.ocr_confidence,
        "extraction_confidence": inv.extraction_confidence, "extracted_json": inv.extracted_json,
        "corrections": inv.corrections_json or {},
        "items": [{"id": i.id, "description": i.description, "quantity": num(i.quantity), "unit_price": num(i.unit_price),
                   "tax_rate": num(i.tax_rate), "line_total": num(i.line_total)} for i in inv.items],
        "vendor": vendor_json(inv.vendor),
        "purchase_order": po_json(db, inv.purchase_order, exclude_invoice_id=inv.id),
        "duplicate_of": invoice_row(dup) if dup else None,
        "decisions": [decision_json(d) for d in decisions],
        "current_decision": next((decision_json(d) for d in reversed(decisions) if d.is_current), None),
        "latest_run": run_json(latest_run),
        "runs": [{"id": r.id, "run_type": r.run_type, "status": r.status, "started_at": dt(r.started_at)} for r in runs],
        "validations": validations,
    }
