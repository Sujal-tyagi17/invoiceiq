"""Turns check results into an explainable decision. Pure function, no AI.

REJECTED      any failed check with severity 'reject' (confirmed duplicate, unapproved/blocked vendor)
NEEDS_REVIEW  any failed or warning check with severity 'review'
APPROVED      everything else
"""
from __future__ import annotations

from dataclasses import dataclass

from app.services.checks import FAIL, PASS, REJECT, REVIEW, WARN, Check, jsonable

APPROVED, NEEDS_REVIEW, REJECTED = "APPROVED", "NEEDS_REVIEW", "REJECTED"

NEXT_ACTIONS = {
    "duplicate": "Do not pay. Inform the vendor this invoice was already received and link the original record.",
    "possible_duplicate": "Compare with the earlier invoice before paying: if it is the same bill, reject it; if it is a separate bill (e.g. a different month), approve it with a note.",
    "vendor_registered": "Do not pay. The vendor must complete onboarding with procurement before invoices can be accepted.",
    "vendor_status": "Do not pay. Vendor is blocked in the master; escalate to procurement.",
    "vendor_identified": "Identify the vendor from the document and correct the vendor fields.",
    "vendor_tax_id_missing": "Check the GSTIN on the document against the vendor master and enter it, then re-validate.",
    "vendor_tax_id_unreadable": "Read the GSTIN from the document image and correct the field, then re-validate.",
    "vendor_tax_id": "Verify the vendor's GSTIN with procurement before paying — a changed tax ID can indicate fraud.",
    "vendor_name_match": "Confirm the vendor identity against the vendor master.",
    "required_invoice_number": "Request a corrected invoice from the vendor showing an invoice number.",
    "required_invoice_date": "Request a corrected invoice showing the invoice date.",
    "required_vendor_name": "Identify the vendor and correct the vendor name.",
    "required_total_amount": "Request a corrected invoice with a clear total amount.",
    "extraction_confidence": "Verify the extracted values against the PDF and correct any that are wrong.",
    "ocr_quality": "Check the scanned values against the image and correct any misreads.",
    "po_reference": "Assign the correct PO (see candidates) or ask the vendor for the PO number.",
    "po_exists": "Ask the vendor for a valid PO number or assign the correct PO.",
    "po_vendor": "The PO belongs to a different vendor — confirm the correct PO with the buyer.",
    "po_status": "PO is closed — ask the buyer whether to reopen it or raise a new PO.",
    "po_unit_price": "Confirm the price change with the buyer, or request a credit note for the difference.",
    "po_quantity": "Confirm goods/services received with the requester before paying extra quantity.",
    "po_lines": "Confirm unlisted items with the buyer.",
    "po_amount": "Amount exceeds the PO beyond tolerance: get buyer approval for the extra amount or request a credit note.",
    "po_amount_unverified": "Once the PO is confirmed, re-validate so the amount is checked against it.",
    "line_arithmetic": "Ask the vendor to correct the line arithmetic.",
    "subtotal": "Ask the vendor to correct the subtotal.",
    "tax": "Ask the vendor for a corrected tax computation (credit/debit note).",
    "total": "Ask the vendor to correct the invoice total.",
    "currency": "Confirm the billing currency with the buyer.",
    "due_date": "Confirm the due date with the vendor.",
    "invoice_date_future": "Confirm the invoice date with the vendor.",
}


@dataclass
class Decision:
    status: str
    reason: str
    report: dict


def decide(checks: list[Check], context: dict | None = None) -> Decision:
    context = context or {}
    rejects = [c for c in checks if c.status == FAIL and c.severity == REJECT]
    reviews = [c for c in checks if c.status in (FAIL, WARN) and c.severity == REVIEW]
    failed_checks = [c for c in checks if c.status == FAIL]
    warnings = [c for c in checks if c.status == WARN]
    passed_checks = [c for c in checks if c.status == PASS]

    if rejects:
        status = REJECTED
        reason = " ".join(c.message for c in rejects)
        drivers = rejects
    elif reviews:
        status = NEEDS_REVIEW
        top = reviews[:3]
        reason = f"{len(reviews)} issue(s) need a human decision: " + " ".join(c.message for c in top)
        if len(reviews) > 3:
            reason += f" (+{len(reviews) - 3} more)"
        drivers = reviews
    else:
        status = APPROVED
        reason = f"All {len(passed_checks)} checks passed" + (
            f" with {len(warnings)} informational note(s)." if warnings else ".")
        po = context.get("po_number")
        if po:
            reason += f" Matched to {po}."
        drivers = []

    actions: list[str] = []
    for c in drivers:
        action = NEXT_ACTIONS.get(c.key)
        if action and action not in actions:
            actions.append(action)
    if status == APPROVED:
        due = context.get("due_date")
        terms = context.get("payment_terms")
        actions.append("Schedule payment" + (f" by {due}" if due else "") + (f" ({terms})" if terms else "") + ".")
    elif status == NEEDS_REVIEW:
        actions.append("A reviewer can correct fields and re-validate, or approve/reject with a recorded reason.")

    report = {
        "status": status,
        "reason": reason,
        "checks_passed": [c.to_dict() for c in passed_checks],
        "checks_failed": [c.to_dict() for c in failed_checks],
        "warnings": [c.to_dict() for c in warnings],
        "decision_drivers": [c.key for c in drivers],
        "recommended_actions": actions,
        "counts": {"passed": len(passed_checks), "failed": len(failed_checks), "warnings": len(warnings), "total": len(checks)},
        **jsonable(context),
    }
    return Decision(status, reason, report)
