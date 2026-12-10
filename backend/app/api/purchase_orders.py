from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.serializers import invoice_row, po_json, vendor_json
from app.core.database import get_db
from app.models.entities import Invoice, PurchaseOrder, PurchaseOrderItem, Vendor
from app.services.checks import money
from app.services.po_matcher import normalize_po

router = APIRouter(prefix="/api", tags=["purchase-orders"])


class POItemIn(BaseModel):
    description: str = Field(min_length=2)
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    tax_rate: Decimal = Field(default=Decimal(18), ge=0, le=100)


class POIn(BaseModel):
    po_number: str
    vendor_id: int
    po_date: str
    currency: str = "INR"
    status: str = "open"
    description: str | None = None
    items: list[POItemIn] = Field(min_length=1)

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v not in ("open", "closed"):
            raise ValueError("status must be open or closed")
        return v


def _apply(db: Session, po: PurchaseOrder, body: POIn) -> None:
    if db.get(Vendor, body.vendor_id) is None:
        raise HTTPException(422, "Vendor not found")
    po.po_number = normalize_po(body.po_number)
    po.vendor_id, po.po_date, po.currency = body.vendor_id, body.po_date, body.currency.upper()
    po.status, po.description = body.status, body.description
    po.items = [PurchaseOrderItem(description=i.description, quantity=i.quantity, unit_price=i.unit_price,
                                  tax_rate=i.tax_rate, line_total=money(i.quantity * i.unit_price)) for i in body.items]
    po.approved_amount = money(sum((money(i.quantity * i.unit_price) for i in body.items), Decimal(0)))


@router.get("/purchase-orders")
def list_pos(db: Session = Depends(get_db), q: str | None = None, status: str | None = None, vendor_id: int | None = None):
    query = db.query(PurchaseOrder).join(Vendor)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(PurchaseOrder.po_number.ilike(like), Vendor.name.ilike(like), PurchaseOrder.description.ilike(like)))
    if status:
        query = query.filter(PurchaseOrder.status == status)
    if vendor_id:
        query = query.filter(PurchaseOrder.vendor_id == vendor_id)
    return {"items": [po_json(db, p) for p in query.order_by(PurchaseOrder.po_number)]}


@router.get("/purchase-orders/{po_id}")
def get_po(po_id: int, db: Session = Depends(get_db)):
    po = db.get(PurchaseOrder, po_id)
    if po is None:
        raise HTTPException(404, "PO not found")
    invoices = db.query(Invoice).filter(Invoice.purchase_order_id == po.id).order_by(Invoice.id.desc()).all()
    return {**po_json(db, po), "invoices": [invoice_row(i) for i in invoices]}


@router.post("/purchase-orders", status_code=201)
def create_po(body: POIn, db: Session = Depends(get_db)):
    if db.query(PurchaseOrder).filter(PurchaseOrder.po_number == normalize_po(body.po_number)).count():
        raise HTTPException(409, f"PO {body.po_number} already exists")
    po = PurchaseOrder()
    _apply(db, po, body)
    db.add(po)
    db.commit()
    return po_json(db, po)


@router.put("/purchase-orders/{po_id}")
def update_po(po_id: int, body: POIn, db: Session = Depends(get_db)):
    po = db.get(PurchaseOrder, po_id)
    if po is None:
        raise HTTPException(404, "PO not found")
    clash = db.query(PurchaseOrder).filter(PurchaseOrder.po_number == normalize_po(body.po_number), PurchaseOrder.id != po_id).count()
    if clash:
        raise HTTPException(409, f"PO {body.po_number} already exists")
    _apply(db, po, body)
    db.commit()
    return po_json(db, po)


@router.get("/vendors")
def list_vendors(db: Session = Depends(get_db)):
    return {"items": [vendor_json(v) for v in db.query(Vendor).order_by(Vendor.name)]}
