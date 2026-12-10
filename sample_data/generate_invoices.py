"""Generate realistic synthetic invoice PDFs for the demo and tests.

Three different vendor layouts (label wording, date formats and positions differ),
plus one scanned (image-only) invoice. All companies and tax IDs are fictional.

    python sample_data/generate_invoices.py
"""
from __future__ import annotations

import io
import random
from decimal import Decimal
from pathlib import Path

import pymupdf
from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parent / "invoices"
W, H = A4

BUYER = ["Meridian Retail Pvt Ltd", "Accounts Payable, 3rd Floor, Prestige Tower", "Bengaluru 560001", "GSTIN: 29AAHCM5550Q1Z3"]

VENDORS = {
    "nimbus": ("Nimbus Cloud Solutions Pvt Ltd", "4th Floor, 88 Residency Road, Bengaluru 560025", "29AAKCN4821M1Z5"),
    "sahyadri": ("Sahyadri Office Supplies LLP", "Plot 12, Bhosari MIDC, Pune 411026", "27AAPFS7310K1ZQ"),
    "kaveri": ("Kaveri Logistics Pvt Ltd", "21 GST Road, Guindy, Chennai 600032", "33AAGCK5528L1Z2"),
    "vertex": ("Vertex Facility Services Pvt Ltd", "B-44 Okhla Phase II, New Delhi 110020", "07AACCV9014H1ZM"),
    "indigo": ("Indigo Print & Packaging Co.", "7 Naroda GIDC, Ahmedabad 382330", "24AAEFI2267R1Z9"),
    "apex": ("Apex Digital Traders Pvt Ltd", "Unit 5, Udyog Vihar Phase IV, Gurugram 122015", "06AAPCA4410F1Z7"),
}


def m(x) -> str:
    return f"{Decimal(str(x)):,.2f}"


def totals(lines, tax_override=None):
    sub = sum(Decimal(str(q)) * Decimal(str(u)) for _, q, u, _ in lines)
    tax = sum(Decimal(str(q)) * Decimal(str(u)) * Decimal(str(r)) / 100 for _, q, u, r in lines)
    if tax_override is not None:
        tax = Decimal(str(tax_override))
    return sub, tax.quantize(Decimal("0.01")), (sub + tax).quantize(Decimal("0.01"))


# --------------------------------------------------------------------------- #
# Layout A: classic, labels "Invoice No:", dd-Mon-yyyy, "Total Amount Due"
# --------------------------------------------------------------------------- #
def layout_a(c, v, inv):
    name, addr, gst = VENDORS[v]
    c.setFillColor(colors.HexColor("#1f3a5f"))
    c.rect(0, H - 22, W, 22, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#1f3a5f"))
    c.setFont("Helvetica-Bold", 20)
    c.drawRightString(W - 40, H - 60, "TAX INVOICE")
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, H - 95, name)
    c.setFont("Helvetica", 9.5)
    c.drawString(40, H - 111, addr)
    c.drawString(40, H - 125, f"GSTIN: {gst}")

    y = H - 95
    c.setFont("Helvetica", 9.5)
    for label, value in inv["header"]:
        c.drawString(360, y, f"{label}:")
        c.drawString(450, y, value)
        y -= 15

    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(40, H - 175, "Bill To:")
    c.setFont("Helvetica", 9.5)
    for i, line in enumerate(BUYER):
        c.drawString(40, H - 190 - i * 13, line)
    _table(c, inv, H - 270, ["#", "Description", "Qty", "Unit Price", "Tax %", "Amount"], serial=True)


# --------------------------------------------------------------------------- #
# Layout B: modern, "Invoice #", ISO dates, "Grand Total", "Your PO Ref"
# --------------------------------------------------------------------------- #
def layout_b(c, v, inv):
    name, addr, gst = VENDORS[v]
    c.setFillColor(colors.HexColor("#0f766e"))
    c.rect(40, H - 70, 6, 34, fill=1, stroke=0)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(54, H - 52, name)
    c.setFillColor(colors.HexColor("#475569"))
    c.setFont("Helvetica", 9)
    c.drawString(54, H - 66, addr)
    c.drawString(54, H - 79, f"GSTIN {gst}  |  {inv.get('email', 'accounts@vendor.example')}")
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(40, H - 120, "INVOICE")
    c.setFont("Helvetica", 9.5)
    y = H - 140
    for label, value in inv["header"]:
        c.drawString(40, y, f"{label}")
        c.drawString(150, y, value)
        y -= 14
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(330, H - 140, "Billed To")
    c.setFont("Helvetica", 9.5)
    for i, line in enumerate(BUYER):
        c.drawString(330, H - 155 - i * 13, line)
    _table(c, inv, H - 250, ["Item", "Qty", "Rate", "GST %", "Line Total"], serial=False)


# --------------------------------------------------------------------------- #
# Layout C: compact, "Bill No.", dd/mm/yyyy, "Invoice Total", "P.O. No."
# --------------------------------------------------------------------------- #
def layout_c(c, v, inv):
    name, addr, gst = VENDORS[v]
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(W / 2, H - 50, name.upper())
    c.setFont("Helvetica", 9)
    c.drawCentredString(W / 2, H - 64, addr)
    c.drawCentredString(W / 2, H - 77, f"GSTIN: {gst}")
    c.line(40, H - 88, W - 40, H - 88)
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(W / 2, H - 106, "TAX INVOICE")
    c.setFont("Helvetica", 9.5)
    y = H - 130
    for i, (label, value) in enumerate(inv["header"]):
        x = 40 if i % 2 == 0 else 320
        c.drawString(x, y, f"{label}: {value}")
        if i % 2 == 1:
            y -= 15
    yb = y - 30
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(40, yb, "Buyer (Bill To)")
    c.setFont("Helvetica", 9.5)
    for i, line in enumerate(BUYER):
        c.drawString(40, yb - 14 - i * 13, line)
    _table(c, inv, yb - 90, ["S.No", "Particulars", "Qty", "Rate", "Tax %", "Amount"], serial=True)


def _table(c, inv, top, headers, serial):
    xs = [40, 70, 330, 380, 455, 555] if serial else [40, 320, 375, 450, 555]
    c.setFillColor(colors.HexColor("#eef2f7"))
    c.rect(36, top - 5, W - 72, 18, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 9)
    for i, h in enumerate(headers):
        if i >= len(headers) - 3:
            c.drawRightString(xs[i] if i == len(headers) - 1 else xs[i] + 40, top, h)
        else:
            c.drawString(xs[i], top, h)
    c.setFont("Helvetica", 9)
    y = top - 22
    for n, (desc, q, u, r) in enumerate(inv["lines"], start=1):
        amount = Decimal(str(q)) * Decimal(str(u))
        cells = ([str(n)] if serial else []) + [desc, str(q), m(u), f"{r}%", m(amount)]
        off = 1 if serial else 0
        if serial:
            c.drawString(xs[0], y, cells[0])
        c.drawString(xs[off], y, cells[off])
        c.drawRightString(xs[off + 1] + 20, y, cells[off + 1])
        c.drawRightString(xs[off + 2] + 40, y, cells[off + 2])
        c.drawRightString(xs[off + 3] + 40, y, cells[off + 3])
        c.drawRightString(xs[off + 4], y, cells[off + 4])
        y -= 18
    c.line(36, y + 8, W - 36, y + 8)
    y -= 12
    for label, value, bold in inv["totals"]:
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 10 if bold else 9.5)
        c.drawRightString(440, y, label)
        c.drawRightString(555, y, f"INR {value}")
        y -= 16
    c.setFont("Helvetica", 9)
    y -= 20
    for line in inv.get("footer", []):
        c.drawString(40, y, line)
        y -= 13
    c.setFont("Helvetica-Oblique", 8)
    c.setFillColor(colors.HexColor("#64748b"))
    c.drawString(40, 40, "This is a computer generated invoice. Fictional data for demonstration only.")
    c.setFillColor(colors.black)


def build(filename, vendor, layout, header, lines, tax_label="GST", total_label="Total Amount Due",
          sub_label="Subtotal", terms="Net 30", tax_override=None, extra_footer=None):
    sub, tax, total = totals(lines, tax_override)
    inv = {
        "header": header,
        "lines": lines,
        "totals": [(sub_label, m(sub), False), (tax_label, m(tax), False), (total_label, m(total), True)],
        "footer": ([f"Payment Terms: {terms}"] if terms else []) + (extra_footer or []) +
                  ["Bank: Fictional Bank of India, A/C ending 0000 (demo)"],
    }
    path = OUT / filename
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(filename)
    {"a": layout_a, "b": layout_b, "c": layout_c}[layout](c, vendor, inv)
    c.showPage()
    c.save()
    return path


def scan(path: Path, out: Path, angle: float = 0.7, seed: int = 7):
    """Turn a PDF into an image-only 'scanned' PDF: rasterise, grey, slight skew, noise."""
    random.seed(seed)
    with pymupdf.open(path) as doc:
        pix = doc[0].get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
        img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("L")
    img = img.rotate(angle, expand=True, fillcolor=245)
    px = img.load()
    w, h = img.size
    for _ in range(w * h // 300):
        x, y = random.randrange(w), random.randrange(h)
        px[x, y] = random.choice([170, 200, 230])
    img = img.filter(ImageFilter.GaussianBlur(0.5))
    img.save(out, "PDF", resolution=200)
    path.unlink()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.pdf"):
        old.unlink()

    # 01 Happy path
    build("01_happy_path_nimbus.pdf", "nimbus", "a",
          [("Invoice No", "INV-NC-2026-0411"), ("Invoice Date", "28-Nov-2026"), ("Due Date", "28-Dec-2026"), ("PO Number", "PO-1001")],
          [("Cloud hosting - standard tier (monthly)", 10, 5000, 18)], tax_label="GST (18%)")

    # 02 Duplicate: same vendor + invoice number, re-sent as a different-looking PDF
    build("02_duplicate_nimbus_resent.pdf", "nimbus", "b",
          [("Invoice #", "INV-NC-2026-0411"), ("Invoice Date", "2026-11-28"), ("Due Date", "2026-12-28"), ("Your PO Ref", "PO-1001")],
          [("Cloud hosting - standard tier (monthly)", 10, 5000, 18)], tax_label="Total GST", total_label="Grand Total",
          extra_footer=["Reminder copy - please process at the earliest."])

    # 03 Amount mismatch: unit price higher than PO
    build("03_amount_mismatch_sahyadri.pdf", "sahyadri", "c",
          [("Bill No.", "SOS/26-27/0198"), ("Date", "02/12/2026"), ("P.O. No.", "PO-1007"), ("Due Date", "01/01/2027")],
          [("Ergonomic office chair with headrest", 15, 7450, 18)], tax_label="IGST", total_label="Invoice Total",
          sub_label="Taxable Value")

    # 04 Missing invoice number
    build("04_missing_invoice_number_vertex.pdf", "vertex", "a",
          [("Invoice Date", "01-Dec-2026"), ("Due Date", "31-Dec-2026"), ("PO Number", "PO-1009")],
          [("Pest control treatment (quarterly)", 1, 18000, 18)], tax_label="GST (18%)")

    # 05 Missing invoice date
    build("05_missing_date_indigo.pdf", "indigo", "b",
          [("Invoice #", "IPP-2611-045"), ("Your PO Ref", "PO-1010")],
          [("Printed product brochure A5 (4 page)", 5000, 12, 18)], tax_label="Total GST", total_label="Grand Total", terms="Net 45")

    # 06 Scanned (image-only) invoice
    tmp = build("_tmp_scan.pdf", "kaveri", "c",
                [("Bill No.", "KL/INV/7781"), ("Date", "25/11/2026"), ("P.O. No.", "PO-1003"), ("Due Date", "25/12/2026")],
                [("Freight Chennai to Bengaluru (full truck load)", 4, 18500, 12)], tax_label="IGST", total_label="Invoice Total",
                sub_label="Taxable Value")
    scan(tmp, OUT / "06_scanned_kaveri.pdf")

    # 07 Unregistered vendor (not in vendor master), quoting another vendor's PO
    build("07_invalid_vendor_apex.pdf", "apex", "a",
          [("Invoice No", "ADT-2026-0091"), ("Invoice Date", "03-Dec-2026"), ("Due Date", "02-Jan-2027"), ("PO Number", "PO-1011")],
          [("Collaboration suite licence (annual, per user)", 25, 2400, 18)], tax_label="GST (18%)")

    # 08 Multiple line items with mixed GST rates (should approve)
    build("08_multi_line_sahyadri.pdf", "sahyadri", "a",
          [("Invoice No", "SOS/26-27/0204"), ("Invoice Date", "04-Dec-2026"), ("Due Date", "03-Jan-2027"), ("PO Number", "PO-1002")],
          [("A4 copier paper 75 GSM (ream)", 200, 280, 12), ("Laser toner cartridge 88A", 10, 3200, 18)], tax_label="Total GST")

    # 09 Tax calculation mismatch: 18% printed but 20% charged
    build("09_tax_mismatch_vertex.pdf", "vertex", "b",
          [("Invoice #", "VFS-2026-1187"), ("Invoice Date", "2026-12-01"), ("Due Date", "2026-12-31"), ("Your PO Ref", "PO-1004")],
          [("Housekeeping services - November 2026", 1, 125000, 18)], tax_label="Total GST", total_label="Grand Total",
          tax_override=25000)

    # 10 Ambiguous PO: no PO number, two open warehousing POs fit
    build("10_ambiguous_po_kaveri.pdf", "kaveri", "a",
          [("Invoice No", "KL/INV/7802"), ("Invoice Date", "05-Dec-2026"), ("Due Date", "04-Jan-2027"), ("Reference", "Warehousing agreement")],
          [("Warehousing services - December 2026", 1, 60000, 18)], tax_label="GST (18%)")

    # 11 Within tolerance: +0.48% unit price, +INR 400 (tolerance INR 840)
    build("11_within_tolerance_indigo.pdf", "indigo", "c",
          [("Bill No.", "IPP-2611-031"), ("Date", "27/11/2026"), ("P.O. No.", "PO-1005"), ("Due Date", "11/01/2027")],
          [("Corrugated shipping box 5-ply (large)", 2000, "42.20", 18)], tax_label="IGST", total_label="Invoice Total",
          sub_label="Taxable Value", terms="Net 45")

    # 12 Partial billing of a PO (10 of 25 licences)
    build("12_partial_po_nimbus.pdf", "nimbus", "b",
          [("Invoice #", "NC-2026-0433"), ("Invoice Date", "2026-12-02"), ("Due Date", "2027-01-01"), ("Your PO Ref", "PO-1011")],
          [("Collaboration suite licence (annual, per user)", 10, 2400, 18)], tax_label="Total GST", total_label="Grand Total")

    for p in sorted(OUT.glob("*.pdf")):
        print(f"  {p.name}  ({p.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
