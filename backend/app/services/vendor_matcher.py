"""Vendor verification against the approved vendor master."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from sqlalchemy.orm import Session

from app.models.entities import Vendor
from app.schemas.extraction import ExtractedInvoice
from app.services.checks import REJECT, REVIEW, Check, failed, passed, warn

GSTIN_FORMAT = re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]")
_SUFFIXES = {"pvt", "private", "ltd", "limited", "llp", "inc", "co", "company", "the", "corp", "corporation"}


def normalize_name(name: str | None) -> str:
    if not name:
        return ""
    text = name.lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    tokens = [t for t in text.split() if t not in _SUFFIXES]
    return " ".join(tokens)


def normalize_tax_id(tax_id: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (tax_id or "").upper())


def name_similarity(a: str | None, b: str | None) -> float:
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    return SequenceMatcher(None, na, nb).ratio()


@dataclass
class VendorMatch:
    vendor: Vendor | None
    method: str  # tax_id | exact_name | fuzzy_name | none
    checks: list[Check] = field(default_factory=list)
    similarity: float | None = None


def match_vendor(db: Session, data: ExtractedInvoice, low_confidence: bool = False) -> VendorMatch:
    vendors = db.query(Vendor).all()
    tax = normalize_tax_id(data.vendor_tax_id)
    norm = normalize_name(data.vendor_name)

    vendor, method, sim = None, "none", None
    if tax:
        vendor = next((v for v in vendors if normalize_tax_id(v.tax_id) == tax), None)
        method = "tax_id" if vendor else method
    if vendor is None and norm:
        vendor = next((v for v in vendors if v.normalized_name == norm), None)
        method = "exact_name" if vendor else method
    if vendor is None and norm:
        scored = sorted(((name_similarity(data.vendor_name, v.name), v) for v in vendors), key=lambda x: -x[0])
        if scored and scored[0][0] >= 0.88:
            sim, vendor = scored[0]
            method = "fuzzy_name"

    checks: list[Check] = []
    if vendor is None:
        if not data.vendor_name and not tax:
            checks.append(failed("vendor_identified", "vendor", "Vendor could not be identified from the invoice (no name or tax ID found)."))
        else:
            severity = REVIEW if low_confidence else REJECT
            checks.append(failed(
                "vendor_registered", "vendor",
                f"Vendor '{data.vendor_name or 'unknown'}'"
                + (f" (tax ID {data.vendor_tax_id})" if data.vendor_tax_id else "")
                + " is not in the approved vendor master.",
                severity=severity, vendor_name=data.vendor_name, vendor_tax_id=data.vendor_tax_id,
                downgraded_for_low_confidence=low_confidence,
            ))
        return VendorMatch(None, "none", checks)

    detail = {"vendor_id": vendor.id, "vendor_code": vendor.vendor_code, "master_name": vendor.name, "match_method": method}
    if vendor.status != "approved":
        checks.append(failed("vendor_status", "vendor", f"Vendor {vendor.name} is {vendor.status.upper()} in the vendor master and cannot be paid.",
                             severity=REJECT, **detail))
    else:
        checks.append(passed("vendor_status", "vendor", f"{vendor.name} ({vendor.vendor_code}) is an approved vendor.", **detail))

    if method == "fuzzy_name":
        checks.append(warn("vendor_name_match", "vendor",
                           f"Vendor matched by approximate name ({sim:.0%} similar to '{vendor.name}'). Confirm identity.",
                           severity=REVIEW, similarity=round(sim, 3), **detail))

    master_tax = normalize_tax_id(vendor.tax_id)
    if tax and vendor.tax_id and master_tax != tax and not GSTIN_FORMAT.fullmatch(tax) and GSTIN_FORMAT.fullmatch(master_tax):
        close = SequenceMatcher(None, tax, master_tax).ratio() >= 0.85
        checks.append(warn("vendor_tax_id_unreadable", "vendor",
                           f"Tax ID on invoice reads '{data.vendor_tax_id}', which is not a valid 15-character GSTIN"
                           + (f" and is one or two characters off the vendor master ({vendor.tax_id}) — most likely a scanning or reading error." if close else ".")
                           + " Verify it against the document.",
                           severity=REVIEW, invoice_tax_id=data.vendor_tax_id, master_tax_id=vendor.tax_id))
    elif tax and vendor.tax_id and master_tax != tax:
        checks.append(failed("vendor_tax_id", "vendor",
                             f"Tax ID on invoice ({data.vendor_tax_id}) does not match the vendor master ({vendor.tax_id}). Possible identity or bank-detail fraud.",
                             invoice_tax_id=data.vendor_tax_id, master_tax_id=vendor.tax_id))
    elif not tax:
        checks.append(warn("vendor_tax_id_missing", "vendor",
                           "No readable vendor tax ID (GSTIN) was found on the invoice, so the vendor's identity is confirmed by name only.",
                           severity=REVIEW))
    else:
        checks.append(passed("vendor_tax_id", "vendor", f"Tax ID {vendor.tax_id} matches the vendor master."))

    if method == "tax_id" and data.vendor_name and name_similarity(data.vendor_name, vendor.name) < 0.6:
        checks.append(warn("vendor_name_match", "vendor",
                           f"Tax ID belongs to '{vendor.name}' but invoice name is '{data.vendor_name}'.", severity=REVIEW))
    return VendorMatch(vendor, method, checks, sim)
