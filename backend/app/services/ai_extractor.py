"""Invoice field extraction.

Two engines, both returning the same strict `ExtractedInvoice` schema:

* GeminiExtractor - live AI extraction (used when GEMINI_API_KEY is set). The PDF
  itself plus any extracted/OCR text is sent to Gemini, which must return JSON.
  The JSON is validated with Pydantic; malformed output is retried once, then
  the stage fails (it is never silently "fixed" with made-up values).
* RuleBasedExtractor - deterministic label/regex parser over the PDF or OCR text.
  Used only when no API key is configured, and always labelled TEST MODE in the
  UI and reports. It never fabricates values: anything it cannot read is null.

The AI only reads the document. All arithmetic and decisions happen elsewhere.
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime

from pydantic import ValidationError

from app.core.config import settings
from app.schemas.extraction import KEY_FIELDS, ExtractedInvoice, to_decimal

logger = logging.getLogger(__name__)

METHOD_GEMINI = "gemini"
METHOD_RULES = "rule_based_test_mode"


class ExtractionError(Exception):
    pass


@dataclass
class ExtractionOutcome:
    data: ExtractedInvoice
    method: str
    confidence: float
    model: str | None = None
    attempts: int = 1
    notes: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Gemini
# --------------------------------------------------------------------------- #
GEMINI_PROMPT = """You are an accounts-payable document reader. Extract the fields of
this vendor invoice and return ONLY a JSON object with exactly these keys:

invoice_number (string|null), invoice_date (YYYY-MM-DD|null), due_date (YYYY-MM-DD|null),
vendor_name (string|null; the SELLER issuing the invoice, not the bill-to customer),
vendor_address (string|null), vendor_tax_id (string|null; seller GSTIN/VAT/tax id),
po_number (string|null; only if a purchase order number is printed),
currency (ISO 4217 code|null), subtotal (number|null), tax_amount (number|null),
total_amount (number|null), payment_terms (string|null),
line_items (array of {description, quantity, unit_price, tax_rate (percent number), line_total}),
missing_fields (array of key names you could not find),
extraction_warnings (array of short strings: illegible text, ambiguous values, etc.),
field_confidence (object mapping each top-level key above to a 0-1 confidence).

Rules:
- NEVER invent or infer values that are not printed. Use null when absent.
- null means missing; 0 means the document literally shows zero.
- Copy amounts exactly as printed (no recalculation). Numbers without separators.
- Convert dates to ISO format; for numeric dates assume day/month/year (India).
- Do not compute missing totals or tax.
"""


_TRANSIENT = ("503", "429", "500", "502", "504", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "overloaded",
              "high demand", "DEADLINE", "timed out", "timeout", "Connection", "INTERNAL")
_MODEL_MISSING = ("404", "NOT_FOUND", "not found", "is not supported")


def _is_transient(exc: Exception) -> bool:
    text = f"{type(exc).__name__} {exc}"
    return any(t.lower() in text.lower() for t in _TRANSIENT)


def gemini_config(model: str) -> dict:
    """Request settings per model family. Reading fields off a page needs little reasoning,
    so 'thinking' is kept to the minimum each family allows (it was most of the latency).
    Gemini 3+ uses thinking levels and ignores sampling parameters such as temperature."""
    config: dict = {"response_mime_type": "application/json"}
    m = re.match(r"gemini-(\d+)(?:\.(\d+))?", model)
    major, minor = (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)
    if major >= 3:
        config["thinking"] = {"thinking_level": settings.GEMINI_THINKING_LEVEL}
    else:
        config["temperature"] = 0
        if (major, minor) == (2, 5) and settings.GEMINI_THINKING_BUDGET >= 0:
            config["thinking"] = {"thinking_budget": settings.GEMINI_THINKING_BUDGET}
    return config


class GeminiExtractor:
    """Calls Gemini with retries on temporary errors (503 overload, 429 rate limit, timeouts)
    and falls back to the configured backup models before giving up."""

    def __init__(self, api_key: str, model: str):
        from google import genai  # imported lazily so tests run without the SDK configured

        self._client = genai.Client(api_key=api_key)
        self.model = model

    def _call(self, model: str, pdf_bytes: bytes | None, text_hint: str, extra: str = "") -> str:
        from google.genai import types

        prompt = GEMINI_PROMPT + extra
        if pdf_bytes is None:
            # Text-based PDF: the extracted text (with table rows rebuilt line by line) is enough
            # and is much faster than uploading the file.
            contents = [prompt + "\n\nInvoice text, extracted from the PDF text layer line by line:\n" + text_hint[:12000]]
        else:
            contents = [
                types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"),
                prompt + ("\n\nOCR text of the document. It may contain misread characters: always read values from the "
                          "document image itself and use this text only as a hint.\n" + text_hint[:12000] if text_hint else ""),
            ]
        config = gemini_config(model)
        if "thinking" in config:
            config["thinking_config"] = types.ThinkingConfig(**config.pop("thinking"))
        response = self._client.models.generate_content(
            model=model, contents=contents, config=types.GenerateContentConfig(**config),
        )
        return response.text or ""

    def _models(self) -> list[str]:
        chain = [self.model] + [m.strip() for m in settings.GEMINI_FALLBACK_MODELS.split(",") if m.strip()]
        return list(dict.fromkeys(chain))

    def extract(self, pdf_bytes: bytes | None, text_hint: str) -> ExtractionOutcome:
        notes: list[str] = []
        calls = 0
        last_api_error = ""
        for model in self._models():
            last_json_error = ""
            json_attempt = 0
            transient_attempt = 0
            while True:
                extra = "" if not last_json_error else f"\n\nYour previous answer was invalid ({last_json_error}). Return valid JSON only."
                calls += 1
                try:
                    raw = self._call(model, pdf_bytes, text_hint, extra)
                except Exception as exc:  # network / quota / auth / overload
                    last_api_error = f"{model}: {exc}"[:400]
                    if _is_transient(exc) and transient_attempt < settings.GEMINI_MAX_RETRIES:
                        transient_attempt += 1
                        wait = settings.GEMINI_RETRY_BACKOFF_S * (2 ** (transient_attempt - 1))
                        logger.warning("Gemini %s temporary error, retry %d in %.1fs: %s", model, transient_attempt, wait, exc)
                        notes.append(f"{model}: temporary error, retried ({str(exc)[:80]})")
                        time.sleep(wait)
                        continue
                    if _is_transient(exc) or any(t.lower() in str(exc).lower() for t in _MODEL_MISSING):
                        notes.append(f"{model}: unavailable after retries, trying backup model")
                        break  # next model
                    raise ExtractionError(f"Gemini API call failed: {exc}") from exc
                try:
                    data = parse_model_json(raw)
                    if model != self.model:
                        notes.append(f"Primary model unavailable; extracted with backup model {model}.")
                    return ExtractionOutcome(data=data, method=METHOD_GEMINI, confidence=overall_confidence(data),
                                             model=model, attempts=calls, notes=notes)
                except ExtractionError as exc:
                    json_attempt += 1
                    last_json_error = str(exc)[:300]
                    logger.warning("Gemini returned invalid JSON (attempt %d): %s", json_attempt, last_json_error)
                    if json_attempt >= 2:
                        raise ExtractionError(f"Gemini returned invalid structured output twice: {last_json_error}")
        raise ExtractionError(f"Gemini is temporarily unavailable (tried {', '.join(self._models())}). Last error: {last_api_error}")


def parse_model_json(raw: str) -> ExtractedInvoice:
    """Parse and strictly validate a model response. Tolerates ```json fences."""
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ExtractionError(f"malformed JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ExtractionError("expected a JSON object")
    try:
        data = ExtractedInvoice.model_validate(payload)
    except ValidationError as exc:
        raise ExtractionError(f"schema validation failed: {exc.errors()[:3]}") from exc
    data.missing_fields = sorted(set(data.missing_fields) | set(data.compute_missing()))
    return data


def overall_confidence(data: ExtractedInvoice) -> float:
    if data.field_confidence:
        vals = [float(data.field_confidence.get(k, 0.0)) for k in KEY_FIELDS if getattr(data, k) is not None]
        return round(min(vals), 2) if vals else 0.0
    found = sum(1 for k in KEY_FIELDS if getattr(data, k) is not None)
    return round(found / len(KEY_FIELDS), 2)


# --------------------------------------------------------------------------- #
# Rule-based parser (TEST MODE)
# --------------------------------------------------------------------------- #
GSTIN_RE = re.compile(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9])\b")
AMOUNT = r"(?:INR|USD|EUR|Rs\.?|₹|\$)?\s*([\d,]+\.\d{2})"
DATE = (
    r"(\d{4}-\d{2}-\d{2}|\d{1,2}[\-/\. ](?:\d{1,2}|[A-Za-z]{3,9})[\-/\. ]\d{4}"
    r"|[A-Za-z]{3,9}\.?\s+\d{1,2},?\s+\d{4})"
)
INVNO = r"((?=[A-Za-z\-/]*\d)[A-Za-z0-9][A-Za-z0-9\-/]{2,})"
COMPANY_RE = re.compile(r"(?i)\b(pvt|private|ltd|limited|llp|inc|co|company|traders|corporation|corp)\b\.?")
SEP = r"\s*(?:[:#\-]|no\.?:?)?\s*"

LABELS = {
    "invoice_number": [r"(?i:invoice\s*(?:no\.?|number|#)|bill\s*(?:no\.?|number|#)|inv\.?\s*no\.?)"],
    "invoice_date": [r"(?i:invoice\s*date|bill\s*date|date\s*of\s*issue|issue\s*date|dated)",
                     r"(?i:(?<!due )(?<!order )\bdate)(?=\s*:)"],
    "due_date": [r"(?i:due\s*date|payment\s*due(?:\s*date)?)"],
    "po_number": [r"(?i:p\.?\s*o\.?\s*(?:no\.?|number|ref(?:erence)?|#)|purchase\s*order(?:\s*(?:no\.?|number|#|ref))?|your\s*(?:po|order)\s*(?:ref\.?|no\.?)?)"],
    "subtotal": [r"(?i:sub\s*-?\s*total|taxable\s*(?:value|amount)|amount\s*before\s*tax)"],
    "tax_amount": [r"(?i:total\s*tax|tax\s*amount|total\s*gst|gst\s*amount|igst|cgst\s*\+\s*sgst|gst|tax)(?:\s*\([^)]*\))?"],
    "total_amount": [r"(?i:grand\s*total|total\s*amount(?:\s*(?:due|payable))?|amount\s*(?:due|payable)|invoice\s*total|balance\s*due)",
                     r"(?i:(?<!sub)(?<!sub )(?<!sub-)\btotal)"],
    "payment_terms": [r"(?i:payment\s*terms|terms\s*of\s*payment)"],
}
VALUE = {
    "invoice_number": INVNO, "invoice_date": DATE, "due_date": DATE,
    "po_number": r"(PO[\s\-]?\d{3,6})", "subtotal": AMOUNT, "tax_amount": AMOUNT,
    "total_amount": AMOUNT, "payment_terms": r"([A-Za-z0-9 ]{3,40}?)(?=\s{2,}|$)",
}
LINE_ITEM_RE = re.compile(
    r"^(?:\d{1,2}[.)]?\s+)?(?P<desc>.*?[A-Za-z].*?)\s+(?P<qty>\d+(?:\.\d+)?)\s+(?:INR\s*)?(?P<unit>[\d,]+\.\d{2})"
    r"(?:\s+(?P<rate>\d+(?:\.\d+)?)\s*%)?\s+(?:INR\s*)?(?P<total>[\d,]+\.\d{2})\s*$"
)

_DATE_FORMATS = ["%Y-%m-%d", "%d-%b-%Y", "%d %b %Y", "%d-%B-%Y", "%d %B %Y", "%d/%m/%Y", "%d-%m-%Y",
                 "%d.%m.%Y", "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y", "%d/%b/%Y"]


def normalize_date(raw: str | None) -> str | None:
    if not raw:
        return None
    text = re.sub(r"\s+", " ", raw.strip().replace(".,", ",")).rstrip(".")
    text = re.sub(r"^([A-Za-z]{3,9})\.", r"\1", text)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _first_label_value(lines: list[str], key: str, last: bool = False) -> str | None:
    found: list[str] = []
    for pattern in LABELS[key]:
        rx = re.compile(pattern + SEP + VALUE[key])
        for line in lines:
            for m in rx.finditer(line):
                found.append(m.group(1).strip())
        if found:
            return found[-1] if last else found[0]
    return None


class RuleBasedExtractor:
    """Deterministic parser for text-layer or OCR text. TEST MODE only."""

    def extract(self, text: str, source: str = "pdf_text", ocr_confidence: float | None = None) -> ExtractionOutcome:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        warnings: list[str] = []
        data: dict = {}

        # Seller block = everything before the bill-to / buyer block.
        cut = next((i for i, ln in enumerate(lines) if re.search(r"(?i)\b(bill(ed)?\s*to|buyer|customer|ship\s*to)\b", ln)), len(lines))
        seller = lines[:cut]

        for i, ln in enumerate(seller):
            first_col = re.split(r"\s{2,}", ln)[0]
            if COMPANY_RE.search(first_col) and not re.search(r"(?i)invoice", first_col):
                data["vendor_name"] = first_col.strip()
                if i + 1 < len(seller):
                    addr = re.split(r"\s{2,}", seller[i + 1])[0]
                    if not GSTIN_RE.search(addr) and not re.search(r"(?i)invoice|date", addr):
                        data["vendor_address"] = addr.strip()
                break
        seller_text = "\n".join(seller)
        # Only the seller block: falling back to the whole page would pick up the buyer's GSTIN.
        gst = GSTIN_RE.search(seller_text)
        if gst:
            data["vendor_tax_id"] = gst.group(1)
        elif re.search(r"(?i)gstin", seller_text):
            warnings.append("Seller GSTIN is printed but could not be read reliably")

        for key in ("invoice_number", "po_number", "subtotal", "tax_amount", "payment_terms"):
            value = _first_label_value(lines, key)
            if value is not None:
                data[key] = value
        data["total_amount"] = _first_label_value(lines, "total_amount", last=False)

        for key in ("invoice_date", "due_date"):
            raw = _first_label_value(lines, key)
            if raw:
                iso = normalize_date(raw)
                if iso:
                    data[key] = iso
                else:
                    warnings.append(f"Could not interpret {key.replace('_', ' ')} '{raw}'")

        if data.get("po_number"):
            data["po_number"] = re.sub(r"(?i)^po[\s\-]?", "PO-", data["po_number"].upper())

        if re.search(r"\bUSD\b|\$", text):
            data["currency"] = "USD"
        elif re.search(r"(?i)\bINR\b|Rs\.|₹", text):
            data["currency"] = "INR"

        items = []
        for ln in lines:
            m = LINE_ITEM_RE.match(ln)
            if m and not re.search(r"(?i)total|tax\b|gst", m.group("desc")):
                items.append({
                    "description": re.sub(r"\s{2,}", " ", m.group("desc")).strip(),
                    "quantity": m.group("qty"), "unit_price": m.group("unit"),
                    "tax_rate": m.group("rate"), "line_total": m.group("total"),
                })
        data["line_items"] = items
        if not items:
            warnings.append("No line items could be read")

        base = 0.95 if source == "pdf_text" else 0.95 * min(1.0, (ocr_confidence or 0) / 100)
        data["field_confidence"] = {k: round(base, 2) for k in KEY_FIELDS if data.get(k) is not None}
        data["extraction_warnings"] = warnings

        try:
            parsed = ExtractedInvoice.model_validate(data)
        except ValidationError as exc:
            raise ExtractionError(f"rule-based parser produced invalid data: {exc.errors()[:3]}") from exc
        parsed.missing_fields = parsed.compute_missing()
        found = sum(1 for k in KEY_FIELDS if getattr(parsed, k) is not None)
        confidence = round(base * found / len(KEY_FIELDS), 2)
        return ExtractionOutcome(
            data=parsed, method=METHOD_RULES, confidence=confidence,
            notes=["Rule-based parser (TEST MODE): GEMINI_API_KEY is not configured, so no AI was used."],
        )


def get_extractor_mode() -> str:
    return METHOD_GEMINI if settings.gemini_enabled else METHOD_RULES


__all__ = [
    "ExtractionError", "ExtractionOutcome", "GeminiExtractor", "RuleBasedExtractor",
    "parse_model_json", "normalize_date", "get_extractor_mode", "METHOD_GEMINI", "METHOD_RULES", "to_decimal",
]
