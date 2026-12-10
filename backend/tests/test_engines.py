from decimal import Decimal

from app.models.entities import PurchaseOrder
from app.schemas.extraction import ExtractedInvoice
from app.services.checks import Check, failed, passed, warn
from app.services.decision_engine import decide
from app.services.po_matcher import match_po, normalize_po
from app.services.validation_engine import tolerance_for, validate_financials
from app.services.vendor_matcher import match_vendor, normalize_name


def inv(**kw) -> ExtractedInvoice:
    base = dict(invoice_number="T-1", invoice_date="2026-11-30", vendor_name="Nimbus Cloud Solutions Pvt Ltd",
                vendor_tax_id="29AAKCN4821M1Z5", po_number="PO-1001", currency="INR", subtotal="50000",
                tax_amount="9000", total_amount="59000",
                line_items=[{"description": "Cloud hosting - standard tier (monthly)", "quantity": 10,
                             "unit_price": 5000, "tax_rate": 18, "line_total": 50000}])
    base.update(kw)
    return ExtractedInvoice.model_validate(base)


# ---------------- tolerance & financial ----------------
def test_tolerance_is_higher_of_percent_and_absolute():
    assert tolerance_for(Decimal("10000")) == Decimal("500.00")       # 1% = 100 < 500
    assert tolerance_for(Decimal("84000")) == Decimal("840.00")       # 1% = 840 > 500
    assert tolerance_for(Decimal("125000")) == Decimal("1250.00")


def _by_key(checks):
    return {c.key: c for c in checks}


def test_financials_pass_for_clean_invoice(db):
    po = db.query(PurchaseOrder).filter_by(po_number="PO-1001").one()
    checks, summary = validate_financials(db, inv(), po, None)
    assert all(c.status == "pass" for c in checks), [c.message for c in checks if c.status != "pass"]
    assert summary["po_comparison"]["result"] == "exact"


def test_tax_mismatch_detected(db):
    po = db.query(PurchaseOrder).filter_by(po_number="PO-1001").one()
    checks, summary = validate_financials(db, inv(tax_amount="10000", total_amount="60000"), po, None)
    tax = _by_key(checks)["tax"]
    assert tax.status == "fail"
    assert summary["tax"]["difference"] == Decimal("1000.00")


def test_line_arithmetic_error_detected(db):
    bad = inv(line_items=[{"description": "Cloud hosting", "quantity": 10, "unit_price": 5000, "tax_rate": 18, "line_total": 52000}])
    checks, _ = validate_financials(db, bad, None, None)
    assert _by_key(checks)["line_arithmetic"].status == "fail"


def test_amount_outside_and_within_tolerance(db):
    po = db.query(PurchaseOrder).filter_by(po_number="PO-1001").one()
    over = inv(subtotal="50600", tax_amount="9108", total_amount="59708",
               line_items=[{"description": "Cloud hosting", "quantity": 10, "unit_price": 5060, "tax_rate": 18, "line_total": 50600}])
    c = _by_key(validate_financials(db, over, po, None)[0])["po_amount"]
    assert c.status == "fail" and c.details["difference"] == Decimal("600.00")  # tolerance is 500
    ok = inv(subtotal="50400", tax_amount="9072", total_amount="59472",
             line_items=[{"description": "Cloud hosting", "quantity": 10, "unit_price": 5040, "tax_rate": 18, "line_total": 50400}])
    c = _by_key(validate_financials(db, ok, po, None)[0])["po_amount"]
    assert c.status == "pass" and c.details["result"] == "within_tolerance"


def test_missing_financial_info_is_not_assumed(db):
    checks, _ = validate_financials(db, inv(tax_amount=None, subtotal=None), None, None)
    k = _by_key(checks)
    assert k["tax"].status == "warn" and k["subtotal"].status == "warn"


# ---------------- vendor ----------------
def test_vendor_name_normalization():
    assert normalize_name("Indigo Print & Packaging Co.") == "indigo print and packaging"


def test_vendor_match_by_tax_id_and_fuzzy(db):
    assert match_vendor(db, inv()).method == "tax_id"
    vm = match_vendor(db, inv(vendor_tax_id=None, vendor_name="Nimbus Cloud Solution Pvt. Ltd."))
    assert vm.vendor is not None and vm.method in ("exact_name", "fuzzy_name")


def test_unknown_vendor_rejected_and_blocked_vendor_rejected(db):
    vm = match_vendor(db, inv(vendor_name="Shadow Traders", vendor_tax_id="06AAPCA4410F1Z7"))
    assert vm.vendor is None and vm.checks[0].severity == "reject"
    vm = match_vendor(db, inv(vendor_name="Orbit Electricals Traders", vendor_tax_id="09ABCFO1123P1Z4"))
    assert any(c.key == "vendor_status" and c.severity == "reject" for c in vm.checks)


def test_tax_id_mismatch_goes_to_review(db):
    vm = match_vendor(db, inv(vendor_tax_id="29AAKCN0000M1Z5"))
    c = _by_key(vm.checks)["vendor_tax_id"]
    assert c.status == "fail" and c.severity == "review"


# ---------------- PO matching ----------------
def test_normalize_po_variants():
    assert normalize_po("P.O. No 1001") == "PO-1001"
    assert normalize_po("po1001") == "PO-1001"
    assert normalize_po("PO - 1001") == "PO-1001"


def test_po_explicit_match_and_line_comparison(db):
    vm = match_vendor(db, inv())
    pm = match_po(db, inv(), vm.vendor)
    assert pm.method == "explicit" and pm.po.po_number == "PO-1001"
    assert pm.line_comparison[0]["status"] == "match"


def test_po_of_other_vendor_is_not_used(db):
    data = inv(po_number="PO-1002")
    pm = match_po(db, data, match_vendor(db, data).vendor)
    assert pm.po is None and pm.method == "vendor_mismatch"


def test_ambiguous_po_never_auto_selected(db):
    data = inv(vendor_name="Kaveri Logistics Pvt Ltd", vendor_tax_id="33AAGCK5528L1Z2", po_number=None, subtotal="60000",
               tax_amount="10800", total_amount="70800",
               line_items=[{"description": "Warehousing services - December 2026", "quantity": 1, "unit_price": 60000, "tax_rate": 18, "line_total": 60000}])
    pm = match_po(db, data, match_vendor(db, data).vendor)
    assert pm.po is None and pm.method == "ambiguous"
    assert {c["po_number"] for c in pm.candidates if c["amount_fits"]} == {"PO-1008", "PO-1012"}


def test_unknown_po_number_goes_to_review(db):
    data = inv(po_number="PO-9999")
    pm = match_po(db, data, match_vendor(db, data).vendor)
    assert pm.po is None and pm.checks[0].severity == "review"


# ---------------- decision ----------------
def test_decision_priority():
    ok = passed("a", "x", "fine")
    review = failed("b", "x", "needs eyes")
    reject = failed("duplicate", "duplicate", "dup", severity="reject")
    info = warn("c", "x", "fyi")
    assert decide([ok, info]).status == "APPROVED"
    assert decide([ok, review]).status == "NEEDS_REVIEW"
    assert decide([ok, review, reject]).status == "REJECTED"
    d = decide([ok, reject])
    assert d.report["recommended_actions"][0].startswith("Do not pay")
    assert isinstance(d.report["checks_failed"], list) and d.report["counts"]["failed"] == 1


def test_missing_info_is_review_not_reject():
    d = decide([failed("required_invoice_number", "extraction", "missing")])
    assert d.status == "NEEDS_REVIEW"
    assert isinstance(Check, type)


def test_misread_gstin_is_unreadable_not_fraud(db):
    vm = match_vendor(db, inv(vendor_name="Kaveri Logistics Pvt Ltd", vendor_tax_id="33AAGCK5528L12Z2"))
    keys = {c.key: c for c in vm.checks}
    assert "vendor_tax_id_unreadable" in keys and "fraud" not in keys["vendor_tax_id_unreadable"].message
    assert keys["vendor_tax_id_unreadable"].severity == "review"


def test_currency_mismatch_skips_price_and_amount_comparison(db):
    po = db.query(PurchaseOrder).filter_by(po_number="PO-1011").one()
    usd = inv(po_number="PO-1011", currency="USD", subtotal="145", tax_amount="0", total_amount="145",
              line_items=[{"description": "Collaboration suite licence (annual, per user)", "quantity": 5, "unit_price": 29, "tax_rate": 0, "line_total": 145}])
    pm = match_po(db, usd, match_vendor(db, usd).vendor)
    assert not any(c.key == "po_unit_price" for c in pm.checks)
    checks, summary = validate_financials(db, usd, po, None)
    k = _by_key(checks)
    assert k["currency"].status == "fail" and "po_amount" not in k and "po_comparison" not in summary


def test_possible_duplicate_has_its_own_action():
    d = decide([warn("possible_duplicate", "duplicate", "maybe dup", severity="review")])
    assert d.status == "NEEDS_REVIEW" and d.report["recommended_actions"][0].startswith("Compare with the earlier invoice")
