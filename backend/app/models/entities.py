"""SQLAlchemy models. Money is stored as Numeric(14, 2) and handled as Decimal."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

MONEY = Numeric(14, 2, asdecimal=True)


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Vendor(Base):
    __tablename__ = "vendors"
    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    normalized_name: Mapped[str] = mapped_column(String(200), index=True)
    tax_id: Mapped[str | None] = mapped_column(String(30), index=True)
    address: Mapped[str | None] = mapped_column(String(300))
    email: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), default="approved")  # approved | blocked
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    po_number: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"))
    po_date: Mapped[str] = mapped_column(String(10))
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    # Approved amount is the pre-tax value of the PO.
    approved_amount: Mapped[object] = mapped_column(MONEY)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | closed
    description: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    vendor: Mapped[Vendor] = relationship()
    items: Mapped[list["PurchaseOrderItem"]] = relationship(
        back_populates="purchase_order", cascade="all, delete-orphan", order_by="PurchaseOrderItem.id"
    )


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"))
    description: Mapped[str] = mapped_column(String(300))
    quantity: Mapped[object] = mapped_column(MONEY)
    unit_price: Mapped[object] = mapped_column(MONEY)
    tax_rate: Mapped[object] = mapped_column(MONEY)
    line_total: Mapped[object] = mapped_column(MONEY)
    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="items")


class Invoice(Base):
    __tablename__ = "invoices"
    id: Mapped[int] = mapped_column(primary_key=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(500))
    file_hash: Mapped[str] = mapped_column(String(64), index=True)
    file_size: Mapped[int] = mapped_column(Integer)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # uploaded | processing | processed | failed
    status: Mapped[str] = mapped_column(String(20), default="uploaded")

    # Extracted (and possibly reviewer-corrected) header fields
    invoice_number: Mapped[str | None] = mapped_column(String(60), index=True)
    invoice_date: Mapped[str | None] = mapped_column(String(10))
    due_date: Mapped[str | None] = mapped_column(String(10))
    vendor_name: Mapped[str | None] = mapped_column(String(200))
    vendor_address: Mapped[str | None] = mapped_column(String(300))
    vendor_tax_id: Mapped[str | None] = mapped_column(String(30))
    po_number: Mapped[str | None] = mapped_column(String(40))
    currency: Mapped[str | None] = mapped_column(String(3))
    subtotal: Mapped[object | None] = mapped_column(MONEY)
    tax_amount: Mapped[object | None] = mapped_column(MONEY)
    total_amount: Mapped[object | None] = mapped_column(MONEY)
    payment_terms: Mapped[str | None] = mapped_column(String(100))

    # Document + extraction metadata
    page_count: Mapped[int | None] = mapped_column(Integer)
    text_source: Mapped[str | None] = mapped_column(String(20))  # pdf_text | ocr
    ocr_confidence: Mapped[float | None] = mapped_column(Float)
    extraction_method: Mapped[str | None] = mapped_column(String(40))  # gemini | heuristic_test_mode
    extraction_confidence: Mapped[float | None] = mapped_column(Float)
    extracted_json: Mapped[dict | None] = mapped_column(JSON)  # original machine extraction, never overwritten
    corrections_json: Mapped[dict | None] = mapped_column(JSON)  # reviewer corrections (field -> {old, new})

    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("vendors.id"))
    purchase_order_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_orders.id"))
    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id"))

    automated_decision: Mapped[str | None] = mapped_column(String(20))
    final_decision: Mapped[str | None] = mapped_column(String(20))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime)

    vendor: Mapped[Vendor | None] = relationship()
    purchase_order: Mapped[PurchaseOrder | None] = relationship()
    items: Mapped[list["InvoiceItem"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", order_by="InvoiceItem.id"
    )


class InvoiceItem(Base):
    __tablename__ = "invoice_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"))
    description: Mapped[str | None] = mapped_column(String(300))
    quantity: Mapped[object | None] = mapped_column(MONEY)
    unit_price: Mapped[object | None] = mapped_column(MONEY)
    tax_rate: Mapped[object | None] = mapped_column(MONEY)
    line_total: Mapped[object | None] = mapped_column(MONEY)
    invoice: Mapped[Invoice] = relationship(back_populates="items")


class ProcessingRun(Base):
    __tablename__ = "processing_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), index=True)
    run_type: Mapped[str] = mapped_column(String(20), default="initial")  # initial | revalidation
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued | running | completed | failed
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    steps: Mapped[list["ProcessingStep"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="ProcessingStep.order"
    )


class ProcessingStep(Base):
    __tablename__ = "processing_steps"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("processing_runs.id"), index=True)
    order: Mapped[int] = mapped_column(Integer)
    key: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(80))
    # pending | running | completed | warning | failed | skipped
    status: Mapped[str] = mapped_column(String(20), default="pending")
    message: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict | None] = mapped_column(JSON)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    run: Mapped[ProcessingRun] = relationship(back_populates="steps")


class ValidationResult(Base):
    __tablename__ = "validation_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("processing_runs.id"), index=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), index=True)
    check_key: Mapped[str] = mapped_column(String(60))
    category: Mapped[str] = mapped_column(String(30))  # extraction | vendor | po | duplicate | financial
    status: Mapped[str] = mapped_column(String(10))  # pass | warn | fail
    severity: Mapped[str] = mapped_column(String(10))  # info | review | reject
    message: Mapped[str] = mapped_column(Text)
    details: Mapped[dict | None] = mapped_column(JSON)


class DecisionReport(Base):
    __tablename__ = "decision_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), index=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("processing_runs.id"))
    decision_type: Mapped[str] = mapped_column(String(20))  # automated | human
    status: Mapped[str] = mapped_column(String(20))  # APPROVED | NEEDS_REVIEW | REJECTED
    reason: Mapped[str] = mapped_column(Text)
    report: Mapped[dict | None] = mapped_column(JSON)
    actor: Mapped[str] = mapped_column(String(120))
    override_reason: Mapped[str | None] = mapped_column(Text)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
