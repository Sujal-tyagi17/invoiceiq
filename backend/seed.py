"""Create tables and load sample vendors and purchase orders.

    python seed.py            # create tables, upsert vendors and POs
    python seed.py --reset    # drop everything first (deletes processed invoices too)
"""
from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.core.config import PROJECT_DIR, settings  # noqa: E402
from app.core.database import Base, SessionLocal, engine, init_db  # noqa: E402
from app.models.entities import PurchaseOrder, PurchaseOrderItem, Vendor  # noqa: E402
from app.services.checks import money  # noqa: E402
from app.services.vendor_matcher import normalize_name  # noqa: E402

DATA = PROJECT_DIR / "sample_data" / "purchase_orders" / "master_data.json"


def seed(reset: bool = False) -> dict:
    if reset:
        Base.metadata.drop_all(bind=engine)
        for f in settings.UPLOAD_DIR.glob("*"):
            f.unlink()
    init_db()
    data = json.loads(DATA.read_text())
    db = SessionLocal()
    try:
        by_code = {}
        for v in data["vendors"]:
            row = db.query(Vendor).filter(Vendor.vendor_code == v["vendor_code"]).one_or_none() or Vendor(vendor_code=v["vendor_code"])
            row.name, row.tax_id, row.address = v["name"], v["tax_id"], v["address"]
            row.email, row.status, row.normalized_name = v["email"], v["status"], normalize_name(v["name"])
            db.add(row)
            by_code[v["vendor_code"]] = row
        db.flush()
        for p in data["purchase_orders"]:
            po = db.query(PurchaseOrder).filter(PurchaseOrder.po_number == p["po_number"]).one_or_none()
            if po is None:
                po = PurchaseOrder(po_number=p["po_number"])
                db.add(po)
            po.vendor_id = by_code[p["vendor_code"]].id
            po.po_date, po.description, po.currency, po.status = p["po_date"], p["description"], "INR", p.get("status", "open")
            items = []
            for it in p["items"]:
                q, u = Decimal(str(it["quantity"])), Decimal(str(it["unit_price"]))
                items.append(PurchaseOrderItem(description=it["description"], quantity=q, unit_price=u,
                                               tax_rate=Decimal(str(it["tax_rate"])), line_total=money(q * u)))
            po.items = items
            po.approved_amount = money(sum((i.line_total for i in items), Decimal(0)))
        db.commit()
        return {"vendors": db.query(Vendor).count(), "purchase_orders": db.query(PurchaseOrder).count()}
    finally:
        db.close()


if __name__ == "__main__":
    result = seed(reset="--reset" in sys.argv)
    print(f"Seeded {result['vendors']} vendors and {result['purchase_orders']} purchase orders.")
