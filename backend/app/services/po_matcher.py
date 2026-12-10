"""Purchase order matching. Never silently picks an unrelated PO: anything that is
not an explicit, consistent match is surfaced for human review with candidates."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from difflib import SequenceMatcher

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import PurchaseOrder, Vendor
from app.schemas.extraction import ExtractedInvoice
from app.services.checks import REVIEW, Check, failed, fmt, money, passed, warn
from app.services.validation_engine import already_billed, tolerance_for

_STOP = {"and", "for", "the", "of", "with", "services", "service", "charges", "-", "&"}


def normalize_po(raw: str | None) -> str | None:
    if not raw:
        return None
    m = re.search(r"(?i)p\.?\s*o\.?\s*[-#:]?\s*(\d{3,6})", raw)
    if m:
        return f"PO-{m.group(1)}"
    digits = re.sub(r"\D", "", raw)
    return f"PO-{digits}" if digits else raw.strip().upper()


def _tokens(text: str | None) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w.rstrip("s") for w in words if w not in _STOP and len(w) > 1}


def description_similarity(a: str | None, b: str | None) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    jaccard = len(ta & tb) / len(ta | tb)
    seq = SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio()
    return round(max(jaccard, seq * 0.9), 3)


@dataclass
class PoMatch:
    po: PurchaseOrder | None
    method: str  # explicit | inferred | ambiguous | not_found | none
    checks: list[Check] = field(default_factory=list)
    candidates: list[dict] = field(default_factory=list)
    line_comparison: list[dict] = field(default_factory=list)


def _candidate_summary(db: Session, po: PurchaseOrder, data: ExtractedInvoice, invoice_id: int | None) -> dict:
    billed, _ = already_billed(db, po, invoice_id)
    remaining = money(po.approved_amount - billed)
    desc_scores = [max((description_similarity(li.description, pi.description) for pi in po.items), default=0)
                   for li in data.line_items] or [0]
    amount_fit = data.subtotal is not None and abs(data.subtotal - remaining) <= tolerance_for(po.approved_amount)
    return {
        "po_number": po.po_number, "po_date": po.po_date, "approved_amount": str(money(po.approved_amount)),
        "remaining": str(remaining), "description": po.description,
        "description_score": round(sum(desc_scores) / len(desc_scores), 3), "amount_fits": bool(amount_fit),
    }


def compare_lines(data: ExtractedInvoice, po: PurchaseOrder) -> tuple[list[dict], list[Check]]:
    rows: list[dict] = []
    checks: list[Check] = []
    used: set[int] = set()
    cur = po.currency
    qty_issues, price_issues, unmatched = [], [], []
    for i, li in enumerate(data.line_items, start=1):
        best, best_score = None, 0.0
        for pi in po.items:
            if pi.id in used:
                continue
            s = description_similarity(li.description, pi.description)
            if s > best_score:
                best, best_score = pi, s
        row = {"line": i, "invoice_description": li.description, "invoice_quantity": li.quantity,
               "invoice_unit_price": li.unit_price, "invoice_line_total": li.line_total,
               "similarity": best_score}
        if best is None or best_score < 0.34:
            row["status"] = "not_on_po"
            unmatched.append(li.description or f"line {i}")
            rows.append(row)
            continue
        used.add(best.id)
        row.update({"po_description": best.description, "po_quantity": best.quantity,
                    "po_unit_price": best.unit_price, "po_line_total": best.line_total})
        status = "match"
        if li.quantity is not None and li.quantity > best.quantity:
            status = "quantity_exceeds_po"
            qty_issues.append(f"'{best.description}': invoiced {li.quantity} vs PO {best.quantity}")
        if data.currency and data.currency != po.currency:
            row["note"] = f"Prices not compared: invoice is in {data.currency}, PO is in {po.currency}"
        elif li.unit_price is not None and best.unit_price:
            price_diff = money(li.unit_price - best.unit_price)
            price_pct = (price_diff / best.unit_price * 100).quantize(Decimal("0.01"))
            row["unit_price_difference"] = price_diff
            row["unit_price_difference_percent"] = price_pct
            if abs(price_pct) > settings.TOLERANCE_PERCENT:
                status = "price_mismatch" if status == "match" else status
                price_issues.append(f"'{best.description}': {fmt(li.unit_price, cur)} vs PO {fmt(best.unit_price, cur)} ({price_pct:+}%)")
            elif price_diff != 0:
                row["note"] = f"Unit price differs by {price_pct:+}% (within {settings.TOLERANCE_PERCENT}%)"
        row["status"] = status
        rows.append(row)

    if not data.line_items:
        checks.append(warn("po_lines", "po", "Invoice has no readable line items; only header amounts can be compared.", severity=REVIEW))
    else:
        if qty_issues:
            checks.append(failed("po_quantity", "po", "Invoiced quantity exceeds PO — " + "; ".join(qty_issues)))
        if price_issues:
            checks.append(failed("po_unit_price", "po", f"Unit price differs from PO beyond {settings.TOLERANCE_PERCENT}% — " + "; ".join(price_issues)))
        if unmatched:
            checks.append(warn("po_lines", "po", "Line(s) not found on the PO: " + "; ".join(unmatched), severity=REVIEW))
        if not (qty_issues or price_issues or unmatched):
            checks.append(passed("po_lines", "po", f"All {len(data.line_items)} invoice line(s) match PO lines on description, quantity and unit price."))
    return rows, checks


def match_po(db: Session, data: ExtractedInvoice, vendor: Vendor | None, invoice_id: int | None = None) -> PoMatch:
    checks: list[Check] = []
    ref = normalize_po(data.po_number)

    if ref:
        po = db.query(PurchaseOrder).filter(PurchaseOrder.po_number == ref).one_or_none()
        if po is None:
            cands = []
            if vendor:
                cands = [_candidate_summary(db, p, data, invoice_id) for p in
                         db.query(PurchaseOrder).filter(PurchaseOrder.vendor_id == vendor.id, PurchaseOrder.status == "open")]
            checks.append(failed("po_exists", "po", f"PO reference '{data.po_number}' was not found in the PO register.",
                                 reference=data.po_number, candidates=cands))
            return PoMatch(None, "not_found", checks, cands)
        checks.append(passed("po_exists", "po", f"PO {po.po_number} found ({po.description or 'no description'}).",
                             po_number=po.po_number, reference_as_printed=data.po_number))
        if po.status != "open":
            checks.append(failed("po_status", "po", f"PO {po.po_number} is {po.status.upper()} and cannot accept new invoices."))
        if vendor is not None and po.vendor_id != vendor.id:
            checks.append(failed("po_vendor", "po", f"PO {po.po_number} belongs to {po.vendor.name}, not to the invoicing vendor {vendor.name}.",
                                 po_vendor=po.vendor.name, invoice_vendor=vendor.name))
            return PoMatch(None, "vendor_mismatch", checks)
        if vendor is None:
            checks.append(warn("po_vendor", "po", f"PO {po.po_number} exists but the invoicing vendor is unverified.", severity=REVIEW))
        else:
            checks.append(passed("po_vendor", "po", f"PO {po.po_number} is issued to {vendor.name}."))
        rows, line_checks = compare_lines(data, po)
        return PoMatch(po, "explicit", checks + line_checks, line_comparison=rows)

    # No PO number printed: look for candidates, never auto-select.
    if vendor is None:
        checks.append(failed("po_reference", "po", "No PO number on the invoice and the vendor is not verified, so no PO can be matched."))
        return PoMatch(None, "none", checks)

    open_pos = db.query(PurchaseOrder).filter(PurchaseOrder.vendor_id == vendor.id, PurchaseOrder.status == "open").all()
    cands = sorted((_candidate_summary(db, p, data, invoice_id) for p in open_pos),
                   key=lambda c: (-int(c["amount_fits"]), -c["description_score"]))
    strong = [c for c in cands if c["amount_fits"] and c["description_score"] >= 0.34]
    if len(strong) == 1:
        c = strong[0]
        checks.append(failed("po_reference", "po",
                             f"No PO number printed. One likely PO found by vendor, amount and description: {c['po_number']}. A reviewer must confirm before approval.",
                             candidates=cands, suggested=c["po_number"]))
        return PoMatch(None, "suggested", checks, cands)
    if len(strong) > 1:
        names = ", ".join(c["po_number"] for c in strong)
        checks.append(failed("po_reference", "po",
                             f"Ambiguous PO: no PO number printed and {len(strong)} open POs for {vendor.name} fit this invoice ({names}). Not auto-selected.",
                             candidates=cands))
        return PoMatch(None, "ambiguous", checks, cands)
    checks.append(failed("po_reference", "po", f"No PO number printed and no open PO for {vendor.name} matches the amount and description.",
                         candidates=cands))
    return PoMatch(None, "none", checks, cands)
