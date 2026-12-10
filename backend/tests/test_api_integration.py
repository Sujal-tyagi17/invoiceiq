"""End-to-end tests through the real API and pipeline (rule-based extraction, no network)."""
import pytest

from app.services import ocr_service
from tests.conftest import sample


def run(client, name, filename=None):
    path = sample(name)
    with path.open("rb") as fh:
        r = client.post("/api/invoices/upload", files={"file": (filename or path.name, fh, "application/pdf")})
    assert r.status_code == 201, r.text
    inv_id = r.json()["id"]
    r = client.post(f"/api/invoices/{inv_id}/process")
    assert r.status_code == 202
    # TestClient runs background tasks before returning, so the run is finished here.
    proc = client.get(f"/api/invoices/{inv_id}/processing").json()
    decision = client.get(f"/api/invoices/{inv_id}/decision").json()
    return inv_id, proc["run"], decision["current"]


def test_health(fresh):
    body = fresh.get("/api/health").json()
    assert body["database"] == "ok"
    assert body["extraction_mode"] == "rule_based_test_mode"
    assert "GEMINI_API_KEY" in body["message"]


def test_happy_path(fresh):
    inv_id, run_, decision = run(fresh, "01")
    assert run_["status"] == "completed"
    assert [s["status"] for s in run_["steps"]].count("failed") == 0
    assert all(s["duration_ms"] is not None for s in run_["steps"] if s["status"] != "skipped")
    assert decision["status"] == "APPROVED"
    detail = fresh.get(f"/api/invoices/{inv_id}").json()
    assert detail["purchase_order"]["po_number"] == "PO-1001"
    assert detail["extraction_method"] == "rule_based_test_mode"
    assert len(detail["validations"]) >= 10


def test_duplicate_invoice_rejected_and_cannot_be_approved(fresh):
    first, _, d1 = run(fresh, "01")
    dup, _, d2 = run(fresh, "02")
    assert d1["status"] == "APPROVED"
    assert d2["status"] == "REJECTED"
    assert f"#{first}" in d2["reason"]
    assert fresh.get(f"/api/invoices/{dup}").json()["duplicate_of"]["id"] == first
    r = fresh.post(f"/api/invoices/{dup}/override", json={"decision": "APPROVED", "reason": "vendor says it is new"})
    assert r.status_code == 409


def test_same_file_detected_by_fingerprint_not_filename(fresh):
    run(fresh, "01")
    _, _, d = run(fresh, "01", filename="totally_different_name.pdf")
    assert d["status"] == "REJECTED" and "SHA-256" in d["reason"]


def test_amount_mismatch_needs_review(fresh):
    _, _, d = run(fresh, "03")
    assert d["status"] == "NEEDS_REVIEW"
    comp = d["report"]["financial"]["po_comparison"]
    assert comp["result"] == "outside_tolerance"
    assert comp["difference"] == "9750.00" and comp["difference_percent"] == "9.56"


def test_missing_information_needs_review(fresh):
    _, _, d = run(fresh, "04")
    assert d["status"] == "NEEDS_REVIEW"
    assert any(c["key"] == "required_invoice_number" for c in d["report"]["checks_failed"])
    _, _, d = run(fresh, "05")
    assert d["status"] == "NEEDS_REVIEW" and "invoice date" in d["reason"]


@pytest.mark.skipif(not ocr_service.is_available(), reason="tesseract not installed")
def test_scanned_invoice_uses_ocr(fresh):
    inv_id, run_, d = run(fresh, "06")
    steps = {s["key"]: s for s in run_["steps"]}
    assert steps["text_extraction"]["status"] == "warning"
    assert steps["ocr"]["status"] in ("completed", "warning")
    assert fresh.get(f"/api/invoices/{inv_id}").json()["text_source"] == "ocr"
    assert d["status"] in ("APPROVED", "NEEDS_REVIEW")


def test_other_scenarios(fresh):
    assert run(fresh, "07")[2]["status"] == "REJECTED"      # unregistered vendor
    assert run(fresh, "08")[2]["status"] == "APPROVED"      # multi-line, mixed GST
    assert run(fresh, "09")[2]["status"] == "NEEDS_REVIEW"  # tax mismatch
    assert run(fresh, "10")[2]["status"] == "NEEDS_REVIEW"  # ambiguous PO
    assert run(fresh, "11")[2]["status"] == "APPROVED"      # within tolerance
    assert run(fresh, "12")[2]["status"] == "APPROVED"      # partial PO billing


def test_review_corrections_revalidate_and_keep_history(fresh):
    inv_id, _, d = run(fresh, "04")
    assert d["status"] == "NEEDS_REVIEW"
    r = fresh.post(f"/api/invoices/{inv_id}/review", json={"corrections": {"invoice_number": "VFS-2026-1192"}, "note": "confirmed"})
    assert r.status_code == 202
    detail = fresh.get(f"/api/invoices/{inv_id}").json()
    assert detail["current_decision"]["status"] == "APPROVED"
    assert detail["extracted_json"]["invoice_number"] is None  # original machine extraction preserved
    assert detail["corrections"]["history"][0]["changes"]["invoice_number"]["new"] == "VFS-2026-1192"
    assert [x["status"] for x in detail["decisions"]] == ["NEEDS_REVIEW", "APPROVED"]


def test_human_override_requires_reason_and_keeps_automated(fresh):
    inv_id, _, _ = run(fresh, "09")
    assert fresh.post(f"/api/invoices/{inv_id}/override", json={"decision": "APPROVED", "reason": "ok"}).status_code == 422
    r = fresh.post(f"/api/invoices/{inv_id}/override", json={"decision": "APPROVED", "reason": "Credit note CN-44 received for excess tax"})
    assert r.status_code == 200 and r.json()["decision_type"] == "human"
    decisions = fresh.get(f"/api/invoices/{inv_id}/decision").json()
    assert decisions["automated"][0]["status"] == "NEEDS_REVIEW"
    assert decisions["human"][0]["actor"]
    assert decisions["current"]["status"] == "APPROVED"


def test_processing_history_and_dashboard_from_db(fresh):
    run(fresh, "01")
    run(fresh, "03")
    run(fresh, "07")
    rows = fresh.get("/api/invoices").json()["items"]
    assert len(rows) == 3
    assert len(fresh.get("/api/invoices?status=REJECTED").json()["items"]) == 1
    s = fresh.get("/api/dashboard/summary").json()
    assert (s["total_processed"], s["approved"], s["needs_review"], s["rejected"]) == (3, 1, 1, 1)
    a = fresh.get("/api/dashboard/analytics").json()
    assert sum(x["count"] for x in a["distribution"]) == 3


def test_upload_validation(fresh):
    assert fresh.post("/api/invoices/upload", files={"file": ("a.txt", b"hello", "text/plain")}).status_code == 415
    assert fresh.post("/api/invoices/upload", files={"file": ("a.pdf", b"hello", "application/pdf")}).status_code == 415
    assert fresh.post("/api/invoices/upload", files={"file": ("a.pdf", b"", "application/pdf")}).status_code == 400


def test_stage_failure_is_reported_not_hidden(fresh, monkeypatch):
    """If AI extraction fails, the run is FAILED, later stages are skipped and the invoice goes to review."""
    from app.services import processing_pipeline
    from app.services.ai_extractor import ExtractionError

    def boom(*a, **k):
        raise ExtractionError("Gemini API call failed: 503 UNAVAILABLE")

    monkeypatch.setattr(processing_pipeline.RuleBasedExtractor, "extract", boom)
    inv_id, run_, d = run(fresh, "01")
    statuses = {s["key"]: s["status"] for s in run_["steps"]}
    assert run_["status"] == "failed"
    assert statuses["ai_extraction"] == "failed"
    assert statuses["text_extraction"] == "completed"  # earlier results preserved
    assert statuses["decision"] == "skipped"
    assert d["status"] == "NEEDS_REVIEW"
    assert fresh.get(f"/api/invoices/{inv_id}").json()["status"] == "failed"


def test_purchase_order_create_and_edit(fresh):
    vendors = fresh.get("/api/vendors").json()["items"]
    body = {"po_number": "PO-2001", "vendor_id": vendors[0]["id"], "po_date": "2026-12-01",
            "items": [{"description": "Test item", "quantity": 2, "unit_price": 150.5, "tax_rate": 18}]}
    r = fresh.post("/api/purchase-orders", json=body)
    assert r.status_code == 201 and r.json()["approved_amount"] == 301.0
    assert fresh.post("/api/purchase-orders", json=body).status_code == 409
    body["items"][0]["quantity"] = 4
    r = fresh.put(f"/api/purchase-orders/{r.json()['id']}", json=body)
    assert r.json()["approved_amount"] == 602.0


def test_gemini_path_with_mocked_api(fresh, monkeypatch):
    """Exercises the live-AI branch (schema validation, retry on bad JSON, labelling) without network."""
    import json

    from app.core.config import settings
    from app.services import ai_extractor

    calls = {"n": 0}
    seen_pdf = []
    good = {"invoice_number": "INV-NC-2026-0411", "invoice_date": "2026-11-28", "due_date": "2026-12-28",
            "vendor_name": "Nimbus Cloud Solutions Pvt Ltd", "vendor_tax_id": "29AAKCN4821M1Z5", "po_number": "PO-1001",
            "currency": "INR", "subtotal": 50000, "tax_amount": 9000, "total_amount": 59000, "payment_terms": "Net 30",
            "line_items": [{"description": "Cloud hosting - standard tier (monthly)", "quantity": 10, "unit_price": 5000, "tax_rate": 18, "line_total": 50000}],
            "missing_fields": [], "extraction_warnings": [],
            "field_confidence": {k: 0.97 for k in ["invoice_number", "invoice_date", "vendor_name", "vendor_tax_id", "po_number", "currency", "subtotal", "tax_amount", "total_amount"]}}

    def fake_call(self, model, pdf_bytes, text_hint, extra=""):
        seen_pdf.append(pdf_bytes)
        calls["n"] += 1
        return "this is not json" if calls["n"] == 1 else json.dumps(good)

    monkeypatch.setattr(settings, "EXTRACTION_MODE", "auto")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(ai_extractor.GeminiExtractor, "__init__", lambda self, api_key, model: setattr(self, "model", model))
    monkeypatch.setattr(ai_extractor.GeminiExtractor, "_call", fake_call)
    inv_id, run_, d = run(fresh, "01")
    step = {s["key"]: s for s in run_["steps"]}["ai_extraction"]
    assert step["details"]["method"] == "gemini" and step["details"]["attempts"] == 2
    assert seen_pdf == [None, None]  # text-based PDF: only text is sent
    assert d["status"] == "APPROVED"
    assert fresh.get(f"/api/invoices/{inv_id}").json()["extraction_method"] == "gemini"


def test_gemini_overload_retries_then_falls_back(fresh, monkeypatch):
    """503 'high demand' on the primary model: retried, then the backup model is used."""
    import json

    from app.core.config import settings
    from app.services import ai_extractor

    good = {"invoice_number": "INV-NC-2026-0411", "invoice_date": "2026-11-28", "vendor_name": "Nimbus Cloud Solutions Pvt Ltd",
            "vendor_tax_id": "29AAKCN4821M1Z5", "po_number": "PO-1001", "currency": "INR", "subtotal": 50000,
            "tax_amount": 9000, "total_amount": 59000,
            "line_items": [{"description": "Cloud hosting - standard tier (monthly)", "quantity": 10, "unit_price": 5000, "tax_rate": 18, "line_total": 50000}]}
    used = []

    def fake_call(self, model, pdf_bytes, text_hint, extra=""):
        used.append(model)
        if model == "primary-model":
            raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")
        return json.dumps(good)

    monkeypatch.setattr(settings, "EXTRACTION_MODE", "auto")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "primary-model")
    monkeypatch.setattr(settings, "GEMINI_FALLBACK_MODELS", "backup-model")
    monkeypatch.setattr(settings, "GEMINI_RETRY_BACKOFF_S", 0)
    monkeypatch.setattr(ai_extractor.GeminiExtractor, "__init__", lambda self, api_key, model: setattr(self, "model", model))
    monkeypatch.setattr(ai_extractor.GeminiExtractor, "_call", fake_call)
    _, run_, d = run(fresh, "01")
    assert used == ["primary-model"] * 3 + ["backup-model"]  # 1 try + 2 retries, then backup
    step = {s["key"]: s for s in run_["steps"]}["ai_extraction"]
    assert step["details"]["model"] == "backup-model"
    assert d["status"] == "APPROVED"


def test_gemini_auth_error_fails_fast(fresh, monkeypatch):
    from app.core.config import settings
    from app.services import ai_extractor

    used = []

    def fake_call(self, model, *a, **k):
        used.append(model)
        raise RuntimeError("400 INVALID_ARGUMENT. API key not valid.")

    monkeypatch.setattr(settings, "EXTRACTION_MODE", "auto")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "bad")
    monkeypatch.setattr(ai_extractor.GeminiExtractor, "__init__", lambda self, api_key, model: setattr(self, "model", model))
    monkeypatch.setattr(ai_extractor.GeminiExtractor, "_call", fake_call)
    _, run_, d = run(fresh, "01")
    assert len(used) == 1 and run_["status"] == "failed" and d["status"] == "NEEDS_REVIEW"


@pytest.mark.skipif(not ocr_service.is_available(), reason="tesseract not installed")
def test_gemini_gets_the_file_for_scanned_invoices(fresh, monkeypatch):
    import json

    from app.core.config import settings
    from app.services import ai_extractor

    seen = []

    def fake_call(self, model, pdf_bytes, text_hint, extra=""):
        seen.append(pdf_bytes)
        return json.dumps({"invoice_number": "KL/INV/7781", "invoice_date": "2026-11-25", "vendor_name": "Kaveri Logistics Pvt Ltd",
                           "vendor_tax_id": "33AAGCK5528L1Z2", "po_number": "PO-1003", "currency": "INR", "subtotal": 74000,
                           "tax_amount": 8880, "total_amount": 82880,
                           "line_items": [{"description": "Freight Chennai to Bengaluru (full truck load)", "quantity": 4, "unit_price": 18500, "tax_rate": 12, "line_total": 74000}]})

    monkeypatch.setattr(settings, "EXTRACTION_MODE", "auto")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(ai_extractor.GeminiExtractor, "__init__", lambda self, api_key, model: setattr(self, "model", model))
    monkeypatch.setattr(ai_extractor.GeminiExtractor, "_call", fake_call)
    _, _, d = run(fresh, "06")
    assert seen and seen[0] is not None and seen[0].startswith(b"%PDF")
    assert d["status"] == "APPROVED"
