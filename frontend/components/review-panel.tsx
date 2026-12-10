"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, Pencil, RefreshCw, XCircle } from "lucide-react";
import type { InvoiceDetail } from "@/types";
import { apiSend } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input, Label, Textarea } from "@/components/ui/input";
import { ErrorState } from "@/components/states";

const FIELDS: [keyof InvoiceDetail, string, string][] = [
  ["invoice_number", "invoice_number", "Invoice number"],
  ["invoice_date", "invoice_date", "Invoice date (YYYY-MM-DD)"],
  ["due_date", "due_date", "Due date (YYYY-MM-DD)"],
  ["vendor_name_extracted", "vendor_name", "Vendor name"],
  ["vendor_tax_id", "vendor_tax_id", "Vendor tax ID"],
  ["po_number", "po_number", "PO number"],
  ["currency", "currency", "Currency"],
  ["subtotal", "subtotal", "Subtotal"],
  ["tax_amount", "tax_amount", "Tax amount"],
  ["total_amount", "total_amount", "Total amount"],
];

export function ReviewPanel({ invoice, onChanged }: { invoice: InvoiceDetail; onChanged: () => void }) {
  const router = useRouter();
  const initial = Object.fromEntries(FIELDS.map(([src, , ]) => [src, invoice[src] == null ? "" : String(invoice[src])]));
  const [values, setValues] = useState<Record<string, string>>(initial);
  const [editing, setEditing] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const suggested = invoice.current_decision?.report?.po_candidates?.find?.((c: any) => c.amount_fits)?.po_number;

  const changed = FIELDS.filter(([src]) => (values[src] ?? "") !== (initial[src] ?? ""));

  const revalidate = async () => {
    setError(null);
    setBusy("review");
    try {
      const corrections = Object.fromEntries(changed.map(([src, key]) => [key, values[src] === "" ? null : values[src]]));
      const res = await apiSend<{ run_id: number }>(`/api/invoices/${invoice.id}/review`, "POST", { corrections, note: reason || null });
      router.push(`/invoices/${invoice.id}/processing?run=${res.run_id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(null);
    }
  };

  const override = async (decision: "APPROVED" | "REJECTED") => {
    setError(null);
    if (reason.trim().length < 10) {
      setError("Enter a reason of at least 10 characters. Manual decisions are recorded in the audit trail.");
      return;
    }
    setBusy(decision);
    try {
      await apiSend(`/api/invoices/${invoice.id}/override`, "POST", { decision, reason: reason.trim() });
      setReason("");
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-4">
      <div>
        <div className="mb-2 flex items-center justify-between">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">1 · Correct extracted fields</div>
          {!editing && (
            <Button size="sm" variant="outline" onClick={() => setEditing(true)} disabled={invoice.status === "processing"}>
              <Pencil /> Edit fields
            </Button>
          )}
        </div>
        {editing ? (
          <div className="space-y-3">
            {suggested && !invoice.purchase_order && (
              <div className="rounded-md bg-blue-50 px-3 py-2 text-xs text-blue-800">
                Tip: candidate {suggested} fits this invoice. Enter it as the PO number only if you have confirmed it with the buyer.
              </div>
            )}
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              {FIELDS.map(([src, , label]) => (
                <div key={src}>
                  <Label>{label}</Label>
                  <Input
                    value={values[src] ?? ""}
                    onChange={(e) => setValues({ ...values, [src]: e.target.value })}
                    className={(values[src] ?? "") !== (initial[src] ?? "") ? "border-blue-400 bg-blue-50/40" : ""}
                    placeholder="not on document"
                  />
                </div>
              ))}
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs text-slate-500">{changed.length} field(s) changed. The original extraction is kept for audit.</span>
              <div className="flex gap-2">
                <Button size="sm" variant="ghost" onClick={() => { setValues(initial); setEditing(false); }}>Cancel</Button>
                <Button size="sm" onClick={revalidate} disabled={!changed.length || (!!busy && busy !== "review")} loading={busy === "review"}>
                  <RefreshCw /> {busy === "review" ? "Starting…" : "Save & re-validate"}
                </Button>
              </div>
            </div>
          </div>
        ) : (
          <p className="text-sm text-slate-500">Fix values the extractor missed or misread, then re-run every validation on the corrected data.</p>
        )}
      </div>

      <div className="border-t border-slate-100 pt-4">
        <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">2 · Manual decision</div>
        <Label htmlFor="reason">Reason (required, recorded with your name and time)</Label>
        <Textarea id="reason" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Buyer approved the price increase by email on 5 Dec; credit note not required." />
        <div className="mt-2.5 flex flex-wrap justify-end gap-2">
          <Button size="sm" variant="destructive" onClick={() => override("REJECTED")} disabled={!!busy && busy !== "REJECTED"} loading={busy === "REJECTED"}>
            <XCircle /> {busy === "REJECTED" ? "Rejecting…" : "Reject"}
          </Button>
          <Button size="sm" variant="success" onClick={() => override("APPROVED")} disabled={!!busy && busy !== "APPROVED"} loading={busy === "APPROVED"}>
            <CheckCircle2 /> {busy === "APPROVED" ? "Approving…" : "Approve"}
          </Button>
        </div>
        <p className="mt-2 text-xs text-slate-500">The automated decision is never overwritten; both are stored.</p>
      </div>
      {error && <ErrorState message={error} />}
    </div>
  );
}
