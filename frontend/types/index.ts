export type Decision = "APPROVED" | "NEEDS_REVIEW" | "REJECTED";
export type StepStatus = "pending" | "running" | "completed" | "warning" | "failed" | "skipped";

export interface Vendor {
  id: number;
  vendor_code: string;
  name: string;
  tax_id: string | null;
  address: string | null;
  email: string | null;
  status: string;
}

export interface POItem {
  id?: number;
  description: string;
  quantity: number;
  unit_price: number;
  tax_rate: number;
  line_total?: number;
}

export interface PurchaseOrder {
  id: number;
  po_number: string;
  vendor: Vendor;
  po_date: string;
  currency: string;
  approved_amount: number;
  billed_amount: number;
  remaining_amount: number;
  approved_invoice_count: number;
  status: string;
  description: string | null;
  items: POItem[];
  invoices?: InvoiceRow[];
}

export interface InvoiceRow {
  id: number;
  invoice_number: string | null;
  vendor_name: string | null;
  vendor_verified: boolean;
  invoice_date: string | null;
  po_number: string | null;
  matched_po_number: string | null;
  currency: string | null;
  total_amount: number | null;
  status: string;
  decision: Decision | null;
  automated_decision: Decision | null;
  is_duplicate: boolean;
  processed_at: string | null;
  uploaded_at: string;
  original_filename: string;
  extraction_method: string | null;
}

export interface CheckResult {
  key: string;
  category: string;
  status: "pass" | "warn" | "fail";
  severity: "info" | "review" | "reject";
  message: string;
  details: Record<string, unknown>;
}

export interface DecisionRecord {
  id: number;
  run_id: number | null;
  decision_type: "automated" | "human";
  status: Decision;
  reason: string;
  report: Record<string, any> | null;
  actor: string;
  override_reason: string | null;
  is_current: boolean;
  created_at: string;
}

export interface Step {
  order: number;
  key: string;
  name: string;
  status: StepStatus;
  message: string | null;
  details: Record<string, any> | null;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
}

export interface Run {
  id: number;
  invoice_id: number;
  run_type: string;
  status: "queued" | "running" | "completed" | "failed";
  error: string | null;
  started_at: string;
  finished_at: string | null;
  steps: Step[];
}

export interface InvoiceLine {
  id?: number;
  description: string | null;
  quantity: number | null;
  unit_price: number | null;
  tax_rate: number | null;
  line_total: number | null;
}

export interface InvoiceDetail extends InvoiceRow {
  due_date: string | null;
  vendor_address: string | null;
  vendor_tax_id: string | null;
  vendor_name_extracted: string | null;
  subtotal: number | null;
  tax_amount: number | null;
  payment_terms: string | null;
  file_hash: string;
  file_size: number;
  page_count: number | null;
  text_source: string | null;
  ocr_confidence: number | null;
  extraction_confidence: number | null;
  extracted_json: Record<string, any> | null;
  corrections: { history?: { by: string; at: string; note: string | null; changes: Record<string, { old: any; new: any }> }[] };
  items: InvoiceLine[];
  vendor: Vendor | null;
  purchase_order: PurchaseOrder | null;
  duplicate_of: InvoiceRow | null;
  decisions: DecisionRecord[];
  current_decision: DecisionRecord | null;
  latest_run: Run | null;
  runs: { id: number; run_type: string; status: string; started_at: string }[];
  validations: { check_key: string; category: string; status: string; severity: string; message: string; details: any }[];
}

export interface Health {
  status: string;
  database: string;
  extraction_mode: string;
  gemini_configured: boolean;
  gemini_model: string | null;
  ocr_available: boolean;
  message: string | null;
}

export interface Summary {
  total_processed: number;
  approved: number;
  needs_review: number;
  rejected: number;
  total_value: number;
  approved_value: number;
  duplicates: number;
  failed_runs: number;
  human_overrides: number;
  auto_approval_rate: number;
  avg_processing_seconds: number | null;
  currency: string;
  recent: InvoiceRow[];
}

export interface Analytics {
  trend: { date: string; label: string; APPROVED: number; NEEDS_REVIEW: number; REJECTED: number; total: number; amount: number }[];
  distribution: { status: Decision; count: number }[];
  amounts_over_time: { date: string; amount: number }[];
  exception_drivers: { check: string; category: string; count: number }[];
  by_vendor: { vendor: string; count: number; amount: number }[];
}

export interface Sample {
  filename: string;
  title: string;
  description: string;
  expected: Decision | null;
  size: number;
}
