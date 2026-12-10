"""Deterministic field and financial validation. All money maths uses Decimal."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import Invoice, PurchaseOrder
from app.schemas.extraction import ExtractedInvoice
from app.services.checks import INFO, REVIEW, Check, failed, fmt, money, passed, warn

ROUNDING_ALLOWANCE = Decimal("1.00")  # rupee-level rounding on printed invoices

FIELD_LABELS = {
    "invoice_number": "invoice number", "invoice_date": "invoice date",
    "vendor_name": "vendor name", "total_amount": "total amount",
}


def tolerance_for(base: Decimal) -> Decimal:
    """Configured tolerance: TOLERANCE_PERCENT of the base or TOLERANCE_ABSOLUTE, whichever is higher."""
    pct = money(abs(base) * settings.TOLERANCE_PERCENT / Decimal(100))
    return max(pct, money(settings.TOLERANCE_ABSOLUTE))


def pct(diff: Decimal, base: Decimal) -> Decimal | None:
    if not base:
        return None
    return (diff / base * 100).quantize(Decimal("0.01"))


# --------------------------------------------------------------------------- #
# Stage 5: data validation
# --------------------------------------------------------------------------- #
def validate_fields(data: ExtractedInvoice, confidence: float, text_source: str | None,
                    ocr_confidence: float | None) -> list[Check]:
    checks: list[Check] = []
    missing = data.compute_missing()
    for f in missing:
        checks.append(failed(f"required_{f}", "extraction",
                             f"Required field missing: {FIELD_LABELS.get(f, f)}. Value was not found on the document and was not guessed.",
                             field=f))
    if not missing:
        checks.append(passed("required_fields", "extraction", "All required fields are present (invoice number, date, vendor, total)."))

    if data.due_date is None:
        checks.append(warn("due_date", "extraction", "Due date not printed; payment terms will be used.", severity=INFO))
    elif data.invoice_date and data.due_date < data.invoice_date:
        checks.append(failed("due_date", "extraction", f"Due date {data.due_date} is before invoice date {data.invoice_date}."))

    if data.invoice_date and data.invoice_date > date.today().isoformat():
        checks.append(failed("invoice_date_future", "extraction", f"Invoice date {data.invoice_date} is in the future."))

    if confidence < settings.MIN_EXTRACTION_CONFIDENCE:
        checks.append(warn("extraction_confidence", "extraction",
                           f"Extraction confidence {confidence:.0%} is below the {settings.MIN_EXTRACTION_CONFIDENCE:.0%} threshold. Verify values against the document.",
                           severity=REVIEW, confidence=confidence))
    else:
        checks.append(passed("extraction_confidence", "extraction", f"Extraction confidence {confidence:.0%}.", confidence=confidence))

    if text_source == "ocr":
        if ocr_confidence is not None and ocr_confidence < settings.MIN_OCR_CONFIDENCE:
            checks.append(warn("ocr_quality", "extraction",
                               f"Scanned document: OCR confidence {ocr_confidence:.0f}% is below {settings.MIN_OCR_CONFIDENCE:.0f}%. Values may be misread.",
                               severity=REVIEW, ocr_confidence=ocr_confidence))
        else:
            checks.append(warn("ocr_quality", "extraction",
                               f"Scanned document read with OCR (confidence {ocr_confidence or 0:.0f}%). Values cross-checked by the financial rules below.",
                               severity=INFO, ocr_confidence=ocr_confidence))
    for w in data.extraction_warnings:
        checks.append(warn("extraction_warning", "extraction", w, severity=INFO))
    return checks


# --------------------------------------------------------------------------- #
# Stage 9: financial validation
# --------------------------------------------------------------------------- #
def already_billed(db: Session, po: PurchaseOrder, exclude_invoice_id: int | None) -> tuple[Decimal, list[dict]]:
    """Pre-tax value of other invoices already approved against this PO."""
    rows = (
        db.query(Invoice)
        .filter(Invoice.purchase_order_id == po.id, Invoice.final_decision == "APPROVED")
        .filter(Invoice.id != (exclude_invoice_id or -1))
        .all()
    )
    total = sum((Decimal(r.subtotal or r.total_amount or 0) for r in rows), Decimal(0))
    return money(total), [{"invoice_id": r.id, "invoice_number": r.invoice_number, "subtotal": str(money(r.subtotal))} for r in rows]


def validate_financials(db: Session, data: ExtractedInvoice, po: PurchaseOrder | None,
                        invoice_id: int | None) -> tuple[list[Check], dict]:
    checks: list[Check] = []
    cur = data.currency or (po.currency if po else "INR")
    summary: dict = {"currency": cur}

    # Line arithmetic: quantity x unit price
    line_sum = Decimal(0)
    line_problems = []
    for i, li in enumerate(data.line_items, start=1):
        if li.line_total is not None:
            line_sum += li.line_total
        if li.quantity is not None and li.unit_price is not None and li.line_total is not None:
            expected = money(li.quantity * li.unit_price)
            if abs(expected - li.line_total) > ROUNDING_ALLOWANCE:
                line_problems.append(f"line {i}: {li.quantity} × {fmt(li.unit_price, cur)} = {fmt(expected, cur)}, invoice shows {fmt(li.line_total, cur)}")
    if not data.line_items:
        checks.append(warn("line_arithmetic", "financial", "No line items available; line-level arithmetic not verified.", severity=REVIEW))
    elif line_problems:
        checks.append(failed("line_arithmetic", "financial", "Line arithmetic error — " + "; ".join(line_problems), problems=line_problems))
    else:
        checks.append(passed("line_arithmetic", "financial", f"Quantity × unit price matches all {len(data.line_items)} line totals."))

    # Subtotal = sum of lines
    if data.subtotal is None:
        checks.append(warn("subtotal", "financial", "Subtotal not printed; cannot verify it against line items.", severity=REVIEW))
    elif data.line_items:
        diff = money(data.subtotal - line_sum)
        summary["subtotal_vs_lines"] = {"subtotal": data.subtotal, "sum_of_lines": line_sum, "difference": diff}
        if abs(diff) > ROUNDING_ALLOWANCE:
            checks.append(failed("subtotal", "financial", f"Subtotal {fmt(data.subtotal, cur)} does not equal sum of lines {fmt(line_sum, cur)} (difference {fmt(diff, cur)}).", difference=diff))
        else:
            checks.append(passed("subtotal", "financial", f"Subtotal {fmt(data.subtotal, cur)} equals the sum of line items."))

    # Tax: only verified when rates are printed on the lines (never assumed)
    rated = [li for li in data.line_items if li.tax_rate is not None and li.line_total is not None]
    if data.tax_amount is None:
        checks.append(warn("tax", "financial", "Tax amount not printed; tax could not be verified.", severity=REVIEW))
    elif rated and len(rated) == len(data.line_items):
        expected_tax = money(sum((li.line_total * li.tax_rate / 100 for li in rated), Decimal(0)))
        diff = money(data.tax_amount - expected_tax)
        summary["tax"] = {"stated": data.tax_amount, "expected_from_rates": expected_tax, "difference": diff}
        if abs(diff) > ROUNDING_ALLOWANCE:
            rates = sorted({str(li.tax_rate.normalize()) + "%" for li in rated})
            checks.append(failed("tax", "financial",
                                 f"Tax calculation mismatch: invoice charges {fmt(data.tax_amount, cur)} but the printed rates ({', '.join(rates)}) give {fmt(expected_tax, cur)} (difference {fmt(diff, cur)}).",
                                 expected=expected_tax, stated=data.tax_amount, difference=diff))
        else:
            checks.append(passed("tax", "financial", f"Tax {fmt(data.tax_amount, cur)} matches the printed line tax rates."))
    else:
        checks.append(warn("tax", "financial", "Tax rates are not printed per line, so tax was not independently recalculated.", severity=INFO))

    # Total = subtotal + tax
    if data.total_amount is not None and data.subtotal is not None and data.tax_amount is not None:
        expected_total = money(data.subtotal + data.tax_amount)
        diff = money(data.total_amount - expected_total)
        summary["total"] = {"stated": data.total_amount, "subtotal_plus_tax": expected_total, "difference": diff}
        if abs(diff) > ROUNDING_ALLOWANCE:
            checks.append(failed("total", "financial", f"Total {fmt(data.total_amount, cur)} ≠ subtotal + tax {fmt(expected_total, cur)} (difference {fmt(diff, cur)}).", difference=diff))
        else:
            checks.append(passed("total", "financial", f"Total {fmt(data.total_amount, cur)} = subtotal + tax."))
    elif data.total_amount is None:
        checks.append(failed("total", "financial", "Total amount missing — financial validation incomplete."))

    # Currency and PO amount
    if po is None:
        checks.append(warn("po_amount_unverified", "financial", "No confirmed purchase order, so amount could not be compared against a PO.", severity=REVIEW))
        return checks, summary

    if data.currency and data.currency != po.currency:
        checks.append(failed("currency", "financial",
                             f"Invoice currency {data.currency} differs from PO currency {po.currency}. Amounts in different currencies "
                             "are not compared; confirm the billing currency and exchange rate with the buyer."))
        return checks, summary
    elif not data.currency:
        checks.append(warn("currency", "financial", f"Currency not printed; assumed PO currency {po.currency} for comparison.", severity=INFO))
    else:
        checks.append(passed("currency", "financial", f"Currency {data.currency} matches the PO."))

    base = data.subtotal
    if base is None:
        checks.append(failed("po_amount", "financial", "Invoice subtotal missing, so it cannot be compared with the PO amount."))
        return checks, summary

    approved = money(po.approved_amount)
    billed, prior = already_billed(db, po, invoice_id)
    remaining = money(approved - billed)
    diff = money(base - remaining)
    tol = tolerance_for(approved)
    diff_pct = pct(diff, remaining if remaining else approved)
    comparison = {
        "po_number": po.po_number, "po_approved_amount": approved, "already_billed": billed,
        "prior_invoices": prior, "po_remaining_before": remaining, "invoice_subtotal": base,
        "difference": diff, "difference_percent": diff_pct, "tolerance": tol,
        "tolerance_rule": f"{settings.TOLERANCE_PERCENT}% of PO or {fmt(settings.TOLERANCE_ABSOLUTE, po.currency)}, whichever is higher",
        "remaining_after": money(remaining - base),
    }
    summary["po_comparison"] = comparison
    prior_note = f" ({fmt(billed, cur)} already billed on {len(prior)} earlier invoice(s))" if prior else ""

    if diff > tol:
        comparison["result"] = "outside_tolerance"
        checks.append(failed("po_amount", "financial",
                             f"Invoice subtotal {fmt(base, cur)} exceeds the remaining PO balance {fmt(remaining, cur)}{prior_note} by {fmt(diff, cur)} ({diff_pct}%), beyond the tolerance of {fmt(tol, cur)}.",
                             **comparison))
    elif diff > 0:
        comparison["result"] = "within_tolerance"
        checks.append(passed("po_amount", "financial",
                             f"Invoice is {fmt(diff, cur)} ({diff_pct}%) above the remaining PO balance — within the tolerance of {fmt(tol, cur)}.",
                             **comparison))
    elif diff == 0:
        comparison["result"] = "exact"
        checks.append(passed("po_amount", "financial", f"Invoice subtotal exactly matches the remaining PO balance {fmt(remaining, cur)}{prior_note}.", **comparison))
    else:
        comparison["result"] = "partial"
        checks.append(passed("po_amount", "financial",
                             f"Partial billing: invoice {fmt(base, cur)} is within the remaining PO balance {fmt(remaining, cur)}{prior_note}; {fmt(-diff, cur)} will remain open.",
                             **comparison))
    return checks, summary
