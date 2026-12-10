"""Extra test invoices in a NEW layout (different labels, split CGST/SGST) for checking
the system on documents it was not built around. Fictional data only.

    python sample_data/generate_test_invoices.py   ->  sample_data/test_invoices/*.pdf
"""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from generate_invoices import BUYER, m, scan

OUT = Path(__file__).resolve().parent / "test_invoices"
W, H = A4

V = {
    "nimbus": ("Nimbus Cloud Solutions Pvt Ltd", "4th Floor, 88 Residency Road, Bengaluru 560025", "29AAKCN4821M1Z5"),
    "kaveri": ("Kaveri Logistics Pvt Ltd", "21 GST Road, Guindy, Chennai 600032", "33AAGCK5528L1Z2"),
    "vertex": ("Vertex Facility Services Pvt Ltd", "B-44 Okhla Phase II, New Delhi 110020", "07AACCV9014H1ZM"),
    "vertex_bad_gst": ("Vertex Facility Services Pvt Ltd", "B-44 Okhla Phase II, New Delhi 110020", "07AACCV7777H1ZM"),
    "indigo": ("Indigo Print & Packaging Co.", "7 Naroda GIDC, Ahmedabad 382330", "24AAEFI2267R1Z9"),
    "orbit": ("Orbit Electricals Traders", "C-9 Sector 63, Noida 201301", "09ABCFO1123P1Z4"),
}


def build(filename, vendor, header, lines, *, split_tax=True, currency="INR", line_total_override=None,
          tax_override=None, terms="Net 30"):
    """Layout D: right-aligned header box, 'Inv. No.' style labels, CGST/SGST split."""
    name, addr, gst = V[vendor]
    sub = Decimal(0)
    tax = Decimal(0)
    rows = []
    for i, (desc, q, u, r) in enumerate(lines):
        amt = Decimal(str(q)) * Decimal(str(u))
        if line_total_override and i in line_total_override:
            amt = Decimal(str(line_total_override[i]))
        sub += amt
        tax += amt * Decimal(str(r)) / 100
        rows.append((desc, q, u, r, amt))
    if tax_override is not None:
        tax = Decimal(str(tax_override))
    tax = tax.quantize(Decimal("0.01"))
    total = sub + tax

    c = canvas.Canvas(str(OUT / filename), pagesize=A4)
    c.setTitle(filename)
    # Vendor block (left)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(40, H - 55, name)
    c.setFont("Helvetica", 9)
    c.drawString(40, H - 70, addr)
    c.drawString(40, H - 83, f"GSTIN/UIN: {gst}")
    # Title + header box (right)
    c.setFillColor(colors.HexColor("#7c3aed"))
    c.setFont("Helvetica-Bold", 18)
    c.drawRightString(W - 40, H - 120, "INVOICE")
    c.setFillColor(colors.black)
    c.setStrokeColor(colors.HexColor("#cbd5e1"))
    c.rect(330, H - 225, W - 370, 90, stroke=1, fill=0)
    c.setFont("Helvetica", 9.5)
    y = H - 152
    for label, value in header:
        c.drawString(340, y, f"{label}:")
        c.drawRightString(W - 50, y, value)
        y -= 16
    # Buyer
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(40, H - 152, "Customer")
    c.setFont("Helvetica", 9.5)
    for i, line in enumerate(BUYER):
        c.drawString(40, H - 167 - i * 13, line)
    # Table
    top = H - 270
    c.setFillColor(colors.HexColor("#f5f3ff"))
    c.rect(36, top - 5, W - 72, 18, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(40, top, "Description of Services")
    for x, h in [(360, "Units"), (430, "Price"), (480, "GST %"), (555, "Amount")]:
        c.drawRightString(x, top, h)
    c.setFont("Helvetica", 9)
    y = top - 22
    for desc, q, u, r, amt in rows:
        c.drawString(40, y, desc)
        c.drawRightString(360, y, str(q))
        c.drawRightString(430, y, m(u))
        c.drawRightString(480, y, f"{r}%")
        c.drawRightString(555, y, m(amt))
        y -= 18
    c.line(36, y + 8, W - 36, y + 8)
    y -= 12
    totals = [("Taxable Amount", sub, False)]
    if split_tax:
        rate = rows[0][3]
        totals += [(f"CGST @ {Decimal(str(rate)) / 2}%", tax / 2, False), (f"SGST @ {Decimal(str(rate)) / 2}%", tax / 2, False)]
    totals += [("Total Tax", tax, False), ("Amount Payable", total, True)]
    for label, value, bold in totals:
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 10 if bold else 9.5)
        c.drawRightString(440, y, label)
        c.drawRightString(555, y, f"{currency} {m(value)}")
        y -= 16
    c.setFont("Helvetica", 9)
    y -= 18
    if terms:
        c.drawString(40, y, f"Payment Terms: {terms}")
    c.setFont("Helvetica-Oblique", 8)
    c.setFillColor(colors.HexColor("#64748b"))
    c.drawString(40, 40, "Fictional invoice for software testing only.")
    c.showPage()
    c.save()
    return OUT / filename


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.pdf"):
        old.unlink()

    build("T01_new_layout_clean_nimbus.pdf", "nimbus",
          [("Inv. No.", "NC-2026-0520"), ("Issue Date", "05 Dec 2026"), ("Due Date", "04 Jan 2027"), ("Purchase Order #", "PO-1006")],
          [("Managed backup service (monthly)", 12, 3500, 18)])

    build("T02_po_resolves_ambiguity_kaveri.pdf", "kaveri",
          [("Inv. No.", "KL/INV/7815"), ("Issue Date", "06 Dec 2026"), ("Due Date", "05 Jan 2027"), ("Purchase Order #", "PO-1008")],
          [("Warehousing services - December 2026", 1, 60000, 18)])

    build("T03_blocked_vendor_orbit.pdf", "orbit",
          [("Inv. No.", "OET/1142"), ("Issue Date", "07 Dec 2026"), ("Due Date", "06 Jan 2027"), ("Purchase Order #", "PO-1009")],
          [("LED panel light 40W", 50, 850, 18)])

    build("T04_gstin_mismatch_vertex.pdf", "vertex_bad_gst",
          [("Inv. No.", "VFS-2026-1203"), ("Issue Date", "07 Dec 2026"), ("Due Date", "06 Jan 2027"), ("Purchase Order #", "PO-1009")],
          [("Pest control treatment (quarterly)", 1, 18000, 18)])

    build("T05_quantity_over_po_indigo.pdf", "indigo",
          [("Inv. No.", "IPP-2612-007"), ("Issue Date", "08 Dec 2026"), ("Due Date", "22 Jan 2027"), ("Purchase Order #", "PO-1010")],
          [("Printed product brochure A5 (4 page)", 6000, 12, 18)], terms="Net 45")

    build("T06_near_duplicate_nimbus.pdf", "nimbus",
          [("Inv. No.", "NC-2026-0527"), ("Issue Date", "08 Dec 2026"), ("Due Date", "07 Jan 2027"), ("Purchase Order #", "PO-1006")],
          [("Managed backup service (monthly)", 12, 3500, 18)])

    build("T07_line_math_error_vertex.pdf", "vertex",
          [("Inv. No.", "VFS-2026-1210"), ("Issue Date", "08 Dec 2026"), ("Due Date", "07 Jan 2027"), ("Purchase Order #", "PO-1004")],
          [("Housekeeping services - November 2026", 1, 125000, 18)], line_total_override={0: 125500})

    build("T08_currency_mismatch_nimbus.pdf", "nimbus",
          [("Inv. No.", "NC-US-2026-0031"), ("Issue Date", "09 Dec 2026"), ("Due Date", "08 Jan 2027"), ("Purchase Order #", "PO-1011")],
          [("Collaboration suite licence (annual, per user)", 5, 29, 0)], split_tax=False, currency="USD")

    tmp = build("_tmp.pdf", "kaveri",
                [("Inv. No.", "KL/INV/7820"), ("Issue Date", "09 Dec 2026"), ("Due Date", "08 Jan 2027"), ("Purchase Order #", "PO-1012")],
                [("Warehousing services - January 2027", 1, 60000, 18)])
    scan(tmp, OUT / "T09_scanned_skewed_kaveri.pdf", angle=1.6, seed=11)

    for p in sorted(OUT.glob("*.pdf")):
        print(f"  {p.name}  ({p.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
