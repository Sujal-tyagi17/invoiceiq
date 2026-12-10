"""Strict schema for invoice extraction output (AI or rule-based parser).

Missing values must be null, never zero or invented. Money is Decimal."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

REQUIRED_FIELDS = ["invoice_number", "invoice_date", "vendor_name", "total_amount"]
KEY_FIELDS = [
    "invoice_number", "invoice_date", "vendor_name", "vendor_tax_id", "po_number",
    "currency", "subtotal", "tax_amount", "total_amount",
]


def to_decimal(value: Any) -> Decimal | None:
    """Parse '1,23,456.70', 'INR 500', 500 -> Decimal. None/'' -> None."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise ValueError("boolean is not a valid amount")
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    text = str(value).strip()
    if text == "" or text.lower() in {"null", "none", "n/a", "na", "-"}:
        return None
    cleaned = re.sub(r"(?i)(inr|rs\.?|₹|usd|\$|eur|€)", "", text).replace(",", "").strip()
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"not a valid amount: {value!r}") from exc


class ExtractedLineItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    description: str | None = None
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    tax_rate: Decimal | None = None
    line_total: Decimal | None = None

    @field_validator("quantity", "unit_price", "tax_rate", "line_total", mode="before")
    @classmethod
    def _money(cls, v: Any) -> Decimal | None:
        if isinstance(v, str):
            v = v.replace("%", "")
        return to_decimal(v)


class ExtractedInvoice(BaseModel):
    model_config = ConfigDict(extra="ignore")

    invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    vendor_name: str | None = None
    vendor_address: str | None = None
    vendor_tax_id: str | None = None
    po_number: str | None = None
    currency: str | None = None
    subtotal: Decimal | None = None
    tax_amount: Decimal | None = None
    total_amount: Decimal | None = None
    payment_terms: str | None = None
    line_items: list[ExtractedLineItem] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)
    field_confidence: dict[str, float] = Field(default_factory=dict)

    @field_validator("subtotal", "tax_amount", "total_amount", mode="before")
    @classmethod
    def _money(cls, v: Any) -> Decimal | None:
        return to_decimal(v)

    @field_validator("invoice_date", "due_date", mode="before")
    @classmethod
    def _iso_date(cls, v: Any) -> str | None:
        if v in (None, ""):
            return None
        text = str(v).strip()
        try:
            return date.fromisoformat(text).isoformat()
        except ValueError as exc:
            raise ValueError(f"date must be ISO YYYY-MM-DD, got {v!r}") from exc

    @field_validator(
        "invoice_number", "vendor_name", "vendor_address", "vendor_tax_id",
        "po_number", "payment_terms", mode="before",
    )
    @classmethod
    def _blank_to_none(cls, v: Any) -> str | None:
        if v is None:
            return None
        text = str(v).strip()
        return None if text == "" or text.lower() in {"null", "none", "n/a"} else text

    @field_validator("currency", mode="before")
    @classmethod
    def _currency(cls, v: Any) -> str | None:
        if v in (None, ""):
            return None
        text = str(v).strip().upper()
        aliases = {"RS": "INR", "RS.": "INR", "₹": "INR", "$": "USD", "€": "EUR"}
        text = aliases.get(text, text)
        if not re.fullmatch(r"[A-Z]{3}", text):
            raise ValueError(f"currency must be ISO 4217, got {v!r}")
        return text

    def compute_missing(self) -> list[str]:
        return [f for f in REQUIRED_FIELDS if getattr(self, f) in (None, "")]

    def to_jsonable(self) -> dict:
        return self.model_dump(mode="json")
