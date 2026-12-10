import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function money(value: number | string | null | undefined, currency: string | null = "INR") {
  if (value === null || value === undefined || value === "") return "—";
  const n = typeof value === "string" ? Number(value) : value;
  if (Number.isNaN(n)) return String(value);
  const formatted = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(Math.abs(n));
  const symbol = currency === "INR" || !currency ? "₹" : `${currency} `;
  return `${n < 0 ? "−" : ""}${symbol}${formatted}`;
}

export function compactMoney(n: number) {
  if (Math.abs(n) >= 1e7) return `₹${(n / 1e7).toFixed(2)} Cr`;
  if (Math.abs(n) >= 1e5) return `₹${(n / 1e5).toFixed(2)} L`;
  if (Math.abs(n) >= 1e3) return `₹${(n / 1e3).toFixed(1)}K`;
  return `₹${n.toFixed(0)}`;
}

export function date(value: string | null | undefined) {
  if (!value) return "—";
  const d = new Date(value.length === 10 ? `${value}T00:00:00` : value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export function dateTime(value: string | null | undefined) {
  if (!value) return "—";
  const d = new Date(value);
  return d.toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function bytes(n: number) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(2)} MB`;
}

export function pct(n: number | null | undefined, digits = 0) {
  if (n === null || n === undefined) return "—";
  return `${(n * 100).toFixed(digits)}%`;
}

export const CHECK_LABELS: Record<string, string> = {
  required_fields: "Required fields",
  required_invoice_number: "Invoice number",
  required_invoice_date: "Invoice date",
  required_vendor_name: "Vendor name",
  required_total_amount: "Total amount",
  due_date: "Due date",
  invoice_date_future: "Invoice date",
  extraction_confidence: "Extraction confidence",
  ocr_quality: "OCR quality",
  extraction_warning: "Extraction note",
  vendor_status: "Vendor status",
  vendor_registered: "Vendor registration",
  vendor_identified: "Vendor identity",
  vendor_tax_id: "Vendor tax ID",
  vendor_name_match: "Vendor name",
  po_exists: "PO exists",
  po_status: "PO status",
  po_vendor: "PO vendor",
  po_reference: "PO reference",
  po_lines: "PO line items",
  po_quantity: "PO quantity",
  po_unit_price: "PO unit price",
  duplicate: "Duplicate check",
  possible_duplicate: "Possible duplicate",
  vendor_tax_id_unreadable: "Vendor tax ID (unreadable)",
  vendor_tax_id_missing: "Vendor tax ID (missing)",
  line_arithmetic: "Line arithmetic",
  subtotal: "Subtotal",
  tax: "Tax calculation",
  total: "Total",
  currency: "Currency",
  po_amount: "PO amount & tolerance",
  po_amount_unverified: "PO amount (no PO)",
};

export const checkLabel = (key: string) => CHECK_LABELS[key] ?? key.replace(/_/g, " ");
