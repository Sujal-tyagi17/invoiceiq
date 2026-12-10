"""Duplicate detection: file fingerprint, vendor + invoice number, and near-duplicates
(same vendor and amount, close dates, different number). Never relies on filename."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import Invoice, Vendor
from app.schemas.extraction import ExtractedInvoice
from app.services.checks import REJECT, REVIEW, Check, failed, passed, warn
from app.services.vendor_matcher import normalize_name


def normalize_invoice_number(value: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


@dataclass
class DuplicateResult:
    duplicate_of: Invoice | None
    kind: str  # none | exact_file | vendor_invoice_number | possible
    checks: list[Check] = field(default_factory=list)
    matches: list[dict] = field(default_factory=list)


def _summary(inv: Invoice) -> dict:
    return {
        "invoice_id": inv.id, "invoice_number": inv.invoice_number, "vendor_name": inv.vendor_name,
        "invoice_date": inv.invoice_date, "total_amount": str(inv.total_amount) if inv.total_amount is not None else None,
        "decision": inv.final_decision, "processed_at": inv.processed_at.isoformat() if inv.processed_at else None,
        "original_filename": inv.original_filename,
    }


def detect_duplicates(db: Session, invoice: Invoice, data: ExtractedInvoice, vendor: Vendor | None) -> DuplicateResult:
    prior = (
        db.query(Invoice)
        .filter(Invoice.id != invoice.id, Invoice.status == "processed")
        .order_by(Invoice.id.asc())
        .all()
    )

    # 1. Identical document fingerprint (SHA-256 of file bytes)
    same_file = [p for p in prior if p.file_hash == invoice.file_hash]
    if same_file:
        original = same_file[0]
        return DuplicateResult(original, "exact_file", [failed(
            "duplicate", "duplicate",
            f"Identical document already processed as invoice #{original.id} ({original.invoice_number or 'no number'}) — same SHA-256 fingerprint.",
            severity=REJECT, previous=_summary(original), fingerprint=invoice.file_hash,
        )], [_summary(original)])

    def same_vendor(p: Invoice) -> bool:
        if vendor is not None and p.vendor_id is not None:
            return p.vendor_id == vendor.id
        return bool(data.vendor_name) and normalize_name(p.vendor_name) == normalize_name(data.vendor_name)

    # 2. Same vendor + same normalized invoice number
    num = normalize_invoice_number(data.invoice_number)
    if num:
        hits = [p for p in prior if same_vendor(p) and normalize_invoice_number(p.invoice_number) == num]
        if hits:
            original = hits[0]
            return DuplicateResult(original, "vendor_invoice_number", [failed(
                "duplicate", "duplicate",
                f"Invoice number {data.invoice_number} from this vendor was already processed as invoice #{original.id} "
                f"on {original.processed_at:%d %b %Y} (decision: {original.final_decision}).",
                severity=REJECT, previous=_summary(original),
            )], [_summary(p) for p in hits])

    # 3. Possible duplicate: same vendor, same total, dates close, different number
    if data.total_amount is not None and data.invoice_date:
        d0 = date.fromisoformat(data.invoice_date)
        near = []
        for p in prior:
            if not same_vendor(p) or p.total_amount is None or p.invoice_date is None:
                continue
            if p.total_amount == data.total_amount and abs((date.fromisoformat(p.invoice_date) - d0).days) <= settings.POSSIBLE_DUPLICATE_WINDOW_DAYS:
                near.append(p)
        if near:
            return DuplicateResult(None, "possible", [warn(
                "possible_duplicate", "duplicate",
                f"Possible duplicate: invoice #{near[0].id} from the same vendor has the same total and a date within "
                f"{settings.POSSIBLE_DUPLICATE_WINDOW_DAYS} days but a different invoice number ({near[0].invoice_number}).",
                severity=REVIEW, previous=_summary(near[0]),
            )], [_summary(p) for p in near])

    return DuplicateResult(None, "none", [passed(
        "duplicate", "duplicate",
        f"No duplicate found across {len(prior)} previously processed invoice(s) (checked fingerprint, vendor + invoice number, amount + date).",
        fingerprint=invoice.file_hash,
    )])
