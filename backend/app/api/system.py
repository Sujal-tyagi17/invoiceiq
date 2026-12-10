from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.entities import DecisionReport, Invoice, InvoiceItem, ProcessingRun, ProcessingStep, ValidationResult
from app.services import ocr_service
from app.services.ai_extractor import get_extractor_mode

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    mode = get_extractor_mode()
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "ok" if db_ok else "error",
        "extraction_mode": mode,
        "gemini_configured": settings.gemini_enabled,
        "gemini_model": settings.GEMINI_MODEL if settings.gemini_enabled else None,
        "ocr_available": ocr_service.is_available(),
        "message": None if settings.gemini_enabled else
        "GEMINI_API_KEY is not set. Invoices are read by the deterministic rule-based parser and labelled TEST MODE. "
        "Add GEMINI_API_KEY to backend/.env and restart the backend to enable live AI extraction.",
    }


@router.get("/config")
def config():
    return {
        "tolerance_percent": float(settings.TOLERANCE_PERCENT),
        "tolerance_absolute": float(settings.TOLERANCE_ABSOLUTE),
        "tolerance_rule": "whichever is higher",
        "min_extraction_confidence": settings.MIN_EXTRACTION_CONFIDENCE,
        "min_ocr_confidence": settings.MIN_OCR_CONFIDENCE,
        "possible_duplicate_window_days": settings.POSSIBLE_DUPLICATE_WINDOW_DAYS,
        "max_upload_mb": settings.MAX_UPLOAD_MB,
        "demo_user": settings.DEMO_USER,
    }


@router.post("/admin/reset-invoices")
def reset_invoices(db: Session = Depends(get_db)):
    """Demo helper: remove processed invoices so the demo can be repeated.
    Vendors and purchase orders are kept."""
    if os.getenv("ALLOW_DEMO_RESET", "true").lower() != "true":
        raise HTTPException(403, "Demo reset is disabled")
    paths = [i.stored_path for i in db.query(Invoice)]
    for model in (ValidationResult, DecisionReport, ProcessingStep, ProcessingRun, InvoiceItem):
        db.query(model).delete()
    db.query(Invoice).update({Invoice.duplicate_of_id: None})
    db.query(Invoice).delete()
    db.commit()
    for p in paths:
        Path(p).unlink(missing_ok=True)
    return {"deleted_invoices": len(paths)}


# --------------------------------------------------------------------------- #
# Sample invoices (demo convenience: same upload + pipeline path as a real file)
# --------------------------------------------------------------------------- #
from fastapi import BackgroundTasks  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402

from app.core.config import PROJECT_DIR  # noqa: E402

SAMPLES_DIR = PROJECT_DIR / "sample_data" / "invoices"
SAMPLE_INFO = {
    "01": ("Happy path", "Clean invoice matching PO-1001 exactly", "APPROVED"),
    "02": ("Duplicate", "Re-sent copy of invoice 01 in a different layout", "REJECTED"),
    "03": ("Amount mismatch", "Chairs billed at INR 7,450 vs PO price INR 6,800", "NEEDS_REVIEW"),
    "04": ("Missing invoice number", "No invoice number printed", "NEEDS_REVIEW"),
    "05": ("Missing invoice date", "No invoice date printed", "NEEDS_REVIEW"),
    "06": ("Scanned invoice", "Image-only PDF, requires OCR", "APPROVED"),
    "07": ("Unregistered vendor", "Vendor not in the vendor master", "REJECTED"),
    "08": ("Multiple line items", "Two lines with 12% and 18% GST", "APPROVED"),
    "09": ("Tax mismatch", "20% charged although 18% is printed", "NEEDS_REVIEW"),
    "10": ("Ambiguous PO", "No PO number; two open POs fit", "NEEDS_REVIEW"),
    "11": ("Within tolerance", "+INR 400 vs PO, inside the INR 840 tolerance", "APPROVED"),
    "12": ("Partial billing", "10 of 25 licences billed against PO-1011", "APPROVED"),
}


def _sample_path(name: str) -> Path:
    path = (SAMPLES_DIR / name).resolve()
    if path.parent != SAMPLES_DIR.resolve() or not path.exists() or path.suffix != ".pdf":
        raise HTTPException(404, "Sample not found")
    return path


@router.get("/samples")
def list_samples():
    items = []
    for p in sorted(SAMPLES_DIR.glob("*.pdf")):
        title, desc, expected = SAMPLE_INFO.get(p.name[:2], (p.stem, "", None))
        items.append({"filename": p.name, "title": title, "description": desc, "expected": expected,
                      "size": p.stat().st_size})
    return {"items": items}


@router.get("/samples/{name}/file")
def sample_file(name: str):
    return FileResponse(_sample_path(name), media_type="application/pdf", filename=name)


@router.post("/samples/{name}/process", status_code=202)
def process_sample(name: str, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Uploads the sample file exactly like a user upload, then starts processing."""
    import hashlib

    from app.models.entities import utcnow
    from app.services.processing_pipeline import create_run, execute_run

    path = _sample_path(name)
    content = path.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    stored = settings.UPLOAD_DIR / f"{utcnow():%Y%m%d%H%M%S%f}_{digest[:10]}_{name}"
    stored.write_bytes(content)
    inv = Invoice(original_filename=name, stored_path=str(stored), file_hash=digest, file_size=len(content))
    db.add(inv)
    db.commit()
    run = create_run(db, inv, "initial")
    background.add_task(execute_run, run.id)
    return {"invoice_id": inv.id, "run_id": run.id}
