from decimal import Decimal

import pytest

from app.services import ocr_service, pdf_extractor
from app.services.ai_extractor import ExtractionError, RuleBasedExtractor, normalize_date, parse_model_json
from tests.conftest import sample


def test_pdf_text_extraction_reads_text_layer():
    result = pdf_extractor.extract_text(str(sample("01")))
    assert result.page_count == 1
    assert result.char_count > 200
    assert "INV-NC-2026-0411" in result.text


def test_scanned_pdf_has_no_text_layer():
    assert pdf_extractor.extract_text(str(sample("06"))).char_count < 80


@pytest.mark.skipif(not ocr_service.is_available(), reason="tesseract not installed")
def test_ocr_fallback_reads_scanned_invoice():
    result = ocr_service.ocr_pdf(str(sample("06")))
    assert result.mean_confidence > 60
    data = RuleBasedExtractor().extract(result.text, source="ocr", ocr_confidence=result.mean_confidence).data
    assert data.invoice_number == "KL/INV/7781"
    assert data.total_amount == Decimal("82880.00")


def test_rule_parser_extracts_all_fields():
    text = pdf_extractor.extract_text(str(sample("08"))).text
    out = RuleBasedExtractor().extract(text)
    d = out.data
    assert d.vendor_name == "Sahyadri Office Supplies LLP"
    assert d.vendor_tax_id == "27AAPFS7310K1ZQ"
    assert d.po_number == "PO-1002"
    assert d.invoice_date == "2026-12-04"
    assert (d.subtotal, d.tax_amount, d.total_amount) == (Decimal("88000.00"), Decimal("12480.00"), Decimal("100480.00"))
    assert len(d.line_items) == 2 and d.line_items[0].tax_rate == Decimal("12")
    assert out.method == "rule_based_test_mode"


def test_rule_parser_never_invents_missing_values():
    d = RuleBasedExtractor().extract(pdf_extractor.extract_text(str(sample("04"))).text).data
    assert d.invoice_number is None
    assert "invoice_number" in d.missing_fields
    d = RuleBasedExtractor().extract(pdf_extractor.extract_text(str(sample("05"))).text).data
    assert d.invoice_date is None and "invoice_date" in d.missing_fields


@pytest.mark.parametrize("raw,iso", [("28-Nov-2026", "2026-11-28"), ("02/12/2026", "2026-12-02"),
                                     ("2026-12-01", "2026-12-01"), ("Nov 5, 2026", "2026-11-05"), ("garbage", None)])
def test_date_normalization(raw, iso):
    assert normalize_date(raw) == iso


def test_ai_response_parsing_valid_and_fenced():
    raw = '```json\n{"invoice_number": "A-1", "invoice_date": "2026-11-01", "vendor_name": "X Ltd", "total_amount": "1,180.00", "subtotal": 1000, "tax_amount": 0, "currency": "inr", "line_items": [{"description": "a", "quantity": 1, "unit_price": 1000, "tax_rate": "18%", "line_total": 1000}]}\n```'
    d = parse_model_json(raw)
    assert d.total_amount == Decimal("1180.00")
    assert d.tax_amount == Decimal("0")  # zero kept distinct from missing
    assert d.currency == "INR"
    assert d.line_items[0].tax_rate == Decimal("18")
    assert d.missing_fields == []


def test_ai_response_missing_fields_are_null_not_zero():
    d = parse_model_json('{"invoice_number": null, "vendor_name": "X", "total_amount": null}')
    assert d.total_amount is None
    assert set(d.missing_fields) >= {"invoice_number", "invoice_date", "total_amount"}


@pytest.mark.parametrize("raw", ["not json", "[1,2]", '{"invoice_date": "15/11/2026"}', '{"total_amount": "abc"}'])
def test_ai_response_malformed_is_rejected(raw):
    with pytest.raises(ExtractionError):
        parse_model_json(raw)


def test_gemini_request_disables_thinking_for_25_models():
    """Speed: Gemini 2.5 'thinking' is switched off for extraction; older models get no thinking config."""
    from types import SimpleNamespace

    from app.services.ai_extractor import GeminiExtractor

    sent = {}

    class Models:
        def generate_content(self, model, contents, config):
            sent[model] = config
            return SimpleNamespace(text="{}")

    ex = GeminiExtractor.__new__(GeminiExtractor)
    ex._client = SimpleNamespace(models=Models())
    ex.model = "gemini-2.5-flash"
    for model in ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite"):
        ex._call(model, b"%PDF-1.4", "text")
    assert sent["gemini-2.5-flash"].thinking_config.thinking_budget == 0
    assert sent["gemini-2.5-flash"].temperature == 0
    assert sent["gemini-2.0-flash"].thinking_config is None
    # Gemini 3+: thinking level instead of budget, no sampling parameters
    for m in ("gemini-3.8-flash", "gemini-3.5-flash-lite"):
        assert str(sent[m].thinking_config.thinking_level).lower().endswith("low")
        assert sent[m].thinking_config.thinking_budget is None
        assert sent[m].temperature is None
    assert sent["gemini-2.5-flash"].response_mime_type == "application/json"
