from __future__ import annotations

import hashlib
import re
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.serializers import decision_json, invoice_detail, invoice_row, run_json
from app.core.config import settings
from app.core.database import get_db
from app.models.entities import DecisionReport, Invoice, InvoiceItem, ProcessingRun, utcnow
from app.schemas.extraction import ExtractedInvoice, ExtractedLineItem
from app.services.processing_pipeline import HEADER_FIELDS, create_run, execute_run

router = APIRouter(prefix="/api/invoices", tags=["invoices"])


def _get(db: Session, invoice_id: int) -> Invoice:
    inv = db.get(Invoice, invoice_id)
    if inv is None:
        raise HTTPException(404, f"Invoice {invoice_id} not found")
    return inv


@router.post("/upload", status_code=201)
async def upload_invoice(file: UploadFile = File(...), db: Session = Depends(get_db)):
    name = file.filename or "invoice.pdf"
    if not name.lower().endswith(".pdf"):
        raise HTTPException(415, "Only PDF files are accepted")
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(400, "The file is empty")
    if len(content) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File exceeds the {settings.MAX_UPLOAD_MB} MB limit")
    if not content.startswith(b"%PDF"):
        raise HTTPException(415, "File content is not a valid PDF")
    digest = hashlib.sha256(content).hexdigest()
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)[-120:]
    path = settings.UPLOAD_DIR / f"{utcnow():%Y%m%d%H%M%S%f}_{digest[:10]}_{safe}"
    path.write_bytes(content)
    inv = Invoice(original_filename=name, stored_path=str(path), file_hash=digest, file_size=len(content))
    db.add(inv)
    db.commit()
    return invoice_row(inv)


@router.post("/{invoice_id}/process", status_code=202)
def process_invoice(invoice_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    inv = _get(db, invoice_id)
    if inv.status == "processing":
        raise HTTPException(409, "Invoice is already being processed")
    run = create_run(db, inv, "initial")
    background.add_task(execute_run, run.id)
    return {"invoice_id": inv.id, "run_id": run.id, "status": "queued"}


@router.get("")
def list_invoices(
    db: Session = Depends(get_db),
    status: str | None = Query(None, description="APPROVED | NEEDS_REVIEW | REJECTED"),
    vendor: str | None = None,
    q: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_amount: float | None = None,
    max_amount: float | None = None,
    limit: int = Query(200, le=500),
):
    query = db.query(Invoice)
    if status:
        query = query.filter(Invoice.final_decision == status.upper())
    if vendor:
        query = query.filter(Invoice.vendor_name.ilike(f"%{vendor}%"))
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Invoice.invoice_number.ilike(like), Invoice.vendor_name.ilike(like),
                                 Invoice.original_filename.ilike(like), Invoice.po_number.ilike(like)))
    if date_from:
        query = query.filter(Invoice.invoice_date >= date_from.isoformat())
    if date_to:
        query = query.filter(Invoice.invoice_date <= date_to.isoformat())
    if min_amount is not None:
        query = query.filter(Invoice.total_amount >= Decimal(str(min_amount)))
    if max_amount is not None:
        query = query.filter(Invoice.total_amount <= Decimal(str(max_amount)))
    rows = query.order_by(Invoice.id.desc()).limit(limit).all()
    return {"items": [invoice_row(r) for r in rows], "count": len(rows)}


@router.get("/{invoice_id}")
def get_invoice(invoice_id: int, db: Session = Depends(get_db)):
    return invoice_detail(db, _get(db, invoice_id))


@router.get("/{invoice_id}/file")
def get_invoice_file(invoice_id: int, db: Session = Depends(get_db)):
    inv = _get(db, invoice_id)
    return FileResponse(inv.stored_path, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="{inv.original_filename}"'})


@router.get("/{invoice_id}/preview")
def get_invoice_preview(invoice_id: int, page: int = 1, db: Session = Depends(get_db)):
    """PNG render of a page, so the preview works in every browser (incl. mobile)."""
    import pymupdf
    from fastapi.responses import Response

    inv = _get(db, invoice_id)
    with pymupdf.open(inv.stored_path) as doc:
        if not 1 <= page <= doc.page_count:
            raise HTTPException(404, "Page not found")
        png = doc[page - 1].get_pixmap(dpi=110).tobytes("png")
    return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=3600"})


@router.get("/{invoice_id}/processing")
def get_processing(invoice_id: int, run_id: int | None = None, db: Session = Depends(get_db)):
    inv = _get(db, invoice_id)
    query = db.query(ProcessingRun).filter(ProcessingRun.invoice_id == inv.id)
    run = query.filter(ProcessingRun.id == run_id).one_or_none() if run_id else query.order_by(ProcessingRun.id.desc()).first()
    if run is None:
        raise HTTPException(404, "No processing run found for this invoice")
    return {"invoice": invoice_row(inv), "run": run_json(run)}


@router.get("/{invoice_id}/decision")
def get_decision(invoice_id: int, db: Session = Depends(get_db)):
    inv = _get(db, invoice_id)
    decisions = db.query(DecisionReport).filter(DecisionReport.invoice_id == inv.id).order_by(DecisionReport.id).all()
    if not decisions:
        raise HTTPException(404, "Invoice has not been processed yet")
    current = next((d for d in reversed(decisions) if d.is_current), decisions[-1])
    return {
        "invoice": invoice_row(inv),
        "current": decision_json(current),
        "automated": [decision_json(d) for d in decisions if d.decision_type == "automated"],
        "human": [decision_json(d) for d in decisions if d.decision_type == "human"],
    }


# --------------------------------------------------------------------------- #
# Human in the loop
# --------------------------------------------------------------------------- #
class LineItemIn(BaseModel):
    description: str | None = None
    quantity: float | None = None
    unit_price: float | None = None
    tax_rate: float | None = None
    line_total: float | None = None


class ReviewIn(BaseModel):
    corrections: dict[str, str | float | None] = Field(default_factory=dict)
    line_items: list[LineItemIn] | None = None
    reviewer: str | None = None
    note: str | None = None


class OverrideIn(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    reason: str = Field(min_length=10, max_length=1000)
    reviewer: str | None = None


@router.post("/{invoice_id}/review", status_code=202)
def review_invoice(invoice_id: int, body: ReviewIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Apply reviewer corrections to extracted fields and re-run validation.
    The original machine extraction is kept untouched in extracted_json."""
    inv = _get(db, invoice_id)
    if inv.status == "processing":
        raise HTTPException(409, "Invoice is being processed")
    if inv.extracted_json is None:
        raise HTTPException(409, "Invoice has no extraction to correct; process it first")
    unknown = set(body.corrections) - set(HEADER_FIELDS)
    if unknown:
        raise HTTPException(422, f"Unknown field(s): {', '.join(sorted(unknown))}")

    proposed = {f: getattr(inv, f) for f in HEADER_FIELDS}
    proposed.update({k: (None if v in ("", None) else v) for k, v in body.corrections.items()})
    try:
        validated = ExtractedInvoice.model_validate(proposed)
        items = [ExtractedLineItem.model_validate(li.model_dump()) for li in body.line_items] if body.line_items is not None else None
    except ValidationError as exc:
        raise HTTPException(422, f"Invalid correction: {exc.errors()[0]['msg']}") from exc

    reviewer = body.reviewer or settings.DEMO_USER
    log = dict(inv.corrections_json or {})
    entries = log.get("history", [])
    changed = {}
    for f in body.corrections:
        old, new = getattr(inv, f), getattr(validated, f)
        if str(old) != str(new):
            changed[f] = {"old": None if old is None else str(old), "new": None if new is None else str(new)}
            setattr(inv, f, new)
    if items is not None:
        changed["line_items"] = {"old": len(inv.items), "new": len(items)}
        inv.items = [InvoiceItem(**i.model_dump()) for i in items]
    if not changed:
        raise HTTPException(422, "No changes to apply")
    entries.append({"by": reviewer, "at": utcnow().isoformat() + "Z", "note": body.note, "changes": changed})
    log["history"] = entries
    inv.corrections_json = log
    db.commit()
    run = create_run(db, inv, "revalidation")
    background.add_task(execute_run, run.id)
    return {"invoice_id": inv.id, "run_id": run.id, "changes": changed}


@router.post("/{invoice_id}/override")
def override_decision(invoice_id: int, body: OverrideIn, db: Session = Depends(get_db)):
    inv = _get(db, invoice_id)
    if inv.status == "processing":
        raise HTTPException(409, "Invoice is being processed")
    if inv.automated_decision is None:
        raise HTTPException(409, "Invoice has no automated decision yet")
    if body.decision == "APPROVED" and inv.duplicate_of_id:
        original = db.get(Invoice, inv.duplicate_of_id)
        if original and original.final_decision == "APPROVED":
            raise HTTPException(409, f"Cannot approve: this is a duplicate of invoice #{original.id} ({original.invoice_number}), "
                                     "which is already approved. Approving would create a second payable record.")
    reviewer = body.reviewer or settings.DEMO_USER
    previous = inv.final_decision
    for d in db.query(DecisionReport).filter(DecisionReport.invoice_id == inv.id, DecisionReport.is_current.is_(True)):
        d.is_current = False
    report = DecisionReport(
        invoice_id=inv.id, decision_type="human", status=body.decision, actor=reviewer, override_reason=body.reason,
        reason=f"Manual {body.decision.lower()} by {reviewer}: {body.reason}",
        report={"previous_decision": previous, "automated_decision": inv.automated_decision},
    )
    db.add(report)
    inv.final_decision = body.decision
    db.commit()
    return decision_json(report)
