"""Dashboard metrics. Every number is computed from database records."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.serializers import invoice_row, num
from app.core.database import get_db
from app.models.entities import Invoice, ProcessingRun, ValidationResult

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

STATUSES = ["APPROVED", "NEEDS_REVIEW", "REJECTED"]


def _processed(db: Session):
    return db.query(Invoice).filter(Invoice.status.in_(["processed", "failed"])).all()


@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    rows = _processed(db)
    counts = Counter(r.final_decision for r in rows)
    total_value = sum((Decimal(r.total_amount) for r in rows if r.total_amount is not None), Decimal(0))
    approved_value = sum((Decimal(r.total_amount) for r in rows if r.total_amount is not None and r.final_decision == "APPROVED"), Decimal(0))
    runs = db.query(ProcessingRun).filter(ProcessingRun.finished_at.isnot(None)).all()
    durations = [(r.finished_at - r.started_at).total_seconds() for r in runs]
    overrides = sum(1 for r in rows if r.final_decision != r.automated_decision)
    recent = sorted(rows, key=lambda r: r.processed_at or r.uploaded_at, reverse=True)[:8]
    return {
        "total_processed": len(rows),
        "approved": counts.get("APPROVED", 0),
        "needs_review": counts.get("NEEDS_REVIEW", 0),
        "rejected": counts.get("REJECTED", 0),
        "total_value": num(total_value),
        "approved_value": num(approved_value),
        "duplicates": sum(1 for r in rows if r.duplicate_of_id is not None),
        "failed_runs": sum(1 for r in runs if r.status == "failed"),
        "human_overrides": overrides,
        "auto_approval_rate": round(counts.get("APPROVED", 0) / len(rows) * 100, 1) if rows else 0,
        "avg_processing_seconds": round(sum(durations) / len(durations), 1) if durations else None,
        "currency": "INR",
        "recent": [invoice_row(r) for r in recent],
    }


@router.get("/analytics")
def analytics(db: Session = Depends(get_db), days: int = 14):
    rows = _processed(db)
    today = date.today()
    start = today - timedelta(days=days - 1)
    by_day = {start + timedelta(days=i): {s: 0 for s in STATUSES} | {"amount": Decimal(0)} for i in range(days)}
    for r in rows:
        d = (r.processed_at or r.uploaded_at).date()
        if d in by_day:
            by_day[d][r.final_decision or "NEEDS_REVIEW"] += 1
            by_day[d]["amount"] += Decimal(r.total_amount or 0)
    trend = [{"date": d.isoformat(), "label": d.strftime("%d %b"), **{s: v[s] for s in STATUSES},
              "total": sum(v[s] for s in STATUSES), "amount": num(v["amount"])} for d, v in sorted(by_day.items())]

    distribution = [{"status": s, "count": sum(1 for r in rows if r.final_decision == s)} for s in STATUSES]

    # Invoice amounts by invoice date (what was billed when)
    amounts = defaultdict(Decimal)
    for r in rows:
        if r.invoice_date and r.total_amount is not None:
            amounts[r.invoice_date] += Decimal(r.total_amount)
    amounts_over_time = [{"date": k, "amount": num(v)} for k, v in sorted(amounts.items())]

    # Processing outcomes: which checks drive exceptions (latest run per invoice)
    latest_runs = {}
    for run in db.query(ProcessingRun).order_by(ProcessingRun.id):
        latest_runs[run.invoice_id] = run.id
    issues = Counter()
    labels = {}
    if latest_runs:
        for v in db.query(ValidationResult).filter(ValidationResult.run_id.in_(latest_runs.values()),
                                                   ValidationResult.status != "pass", ValidationResult.severity != "info"):
            issues[v.check_key] += 1
            labels.setdefault(v.check_key, v.category)
    outcomes = [{"check": k, "category": labels[k], "count": c} for k, c in issues.most_common(8)]

    by_vendor = defaultdict(lambda: {"count": 0, "amount": Decimal(0)})
    for r in rows:
        key = r.vendor.name if r.vendor else (r.vendor_name or "Unknown")
        by_vendor[key]["count"] += 1
        by_vendor[key]["amount"] += Decimal(r.total_amount or 0)
    vendors = sorted(({"vendor": k, "count": v["count"], "amount": num(v["amount"])} for k, v in by_vendor.items()),
                     key=lambda x: -x["amount"])[:6]
    return {"trend": trend, "distribution": distribution, "amounts_over_time": amounts_over_time,
            "exception_drivers": outcomes, "by_vendor": vendors}
