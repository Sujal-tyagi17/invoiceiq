"use client";

import Link from "next/link";
import { use } from "react";
import { ArrowLeft, Copy, ExternalLink, History, ListChecks, UserCheck, Bot, PencilLine } from "lucide-react";
import { useApi } from "@/hooks/use-api";
import { apiSend, fileUrl, previewUrl } from "@/lib/api";
import type { InvoiceDetail } from "@/types";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DecisionBadge, MethodBadge } from "@/components/status";
import { DecisionDetails, DecisionHero, AmountDifferences } from "@/components/decision-report";
import { Candidates, LineComparison } from "@/components/stage-list";
import { ReviewPanel } from "@/components/review-panel";
import { DetailSkeleton, ErrorState } from "@/components/states";
import { useNav } from "@/hooks/use-nav";
import { useState } from "react";
import { bytes, cn, date, dateTime, money, pct } from "@/lib/utils";

function Field({ label, value, corrected, original }: { label: string; value: React.ReactNode; corrected?: boolean; original?: string | null }) {
  const missing = value === null || value === undefined || value === "" || value === "—";
  return (
    <div className="flex items-start justify-between gap-3 border-b border-dashed border-slate-100 py-1.5 text-sm">
      <span className="text-slate-500">{label}</span>
      <span className="text-right font-medium text-slate-900">
        {missing ? <span className="font-normal italic text-rose-600">not on document</span> : value}
        {corrected && (
          <span className="ml-1.5 inline-block" title={`Originally extracted: ${original ?? "empty"}`}>
            <Badge variant="info">corrected</Badge>
          </span>
        )}
      </span>
    </div>
  );
}

export default function InvoicePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data: inv, error, reload } = useApi<InvoiceDetail>(`/api/invoices/${id}`);
  const nav = useNav();
  const [retrying, setRetrying] = useState(false);
  const [retryError, setRetryError] = useState<string | null>(null);
  const retry = async () => {
    setRetrying(true);
    setRetryError(null);
    try {
      await apiSend(`/api/invoices/${id}/process`, "POST");
      nav.go(`/invoices/${id}/processing`);
    } catch (e) {
      setRetryError((e as Error).message);
      setRetrying(false);
    }
  };

  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!inv) return <DetailSkeleton />;

  const corrected = new Set<string>();
  const originals: Record<string, any> = {};
  for (const h of inv.corrections?.history ?? []) for (const [k, v] of Object.entries(h.changes)) { corrected.add(k); if (!(k in originals)) originals[k] = v.old; }
  const automated = [...inv.decisions].reverse().find((d) => d.decision_type === "automated");
  const current = inv.current_decision ?? automated;
  const report = automated?.report ?? {};
  const po = inv.purchase_order;
  const cur = inv.currency ?? po?.currency ?? "INR";

  return (
    <>
      <Link href="/invoices" className="mb-3 inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800">
        <ArrowLeft className="size-3.5" /> Invoices
      </Link>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">{inv.invoice_number ?? <span className="italic text-slate-400">No invoice number</span>}</h1>
            <DecisionBadge status={inv.decision} />
            <MethodBadge method={inv.extraction_method} />
            {inv.status === "failed" && (
              <>
                <Badge variant="danger">processing failed</Badge>
                <Button size="sm" variant="outline" onClick={retry} loading={retrying}>
                  {retrying ? "Starting…" : "Retry processing"}
                </Button>
              </>
            )}
          </div>
          <p className="mt-1 text-sm text-slate-500">
            {inv.vendor_name ?? "Unknown vendor"} · {money(inv.total_amount, cur)} · invoice #{inv.id}
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => window.open(fileUrl(inv.id), "_blank")}><ExternalLink /> Open PDF</Button>
          <Button variant="outline" size="sm" onClick={() => nav.go(`/invoices/${inv.id}/processing`)} loading={nav.isGoing(`/invoices/${inv.id}/processing`)}><ListChecks /> Processing log</Button>
        </div>
      </div>

      {retryError && <div className="mb-4"><ErrorState message={retryError} /></div>}
      {inv.duplicate_of && (
        <div className="mb-4 flex items-center gap-3 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <Copy className="size-4 shrink-0" />
          <span className="flex-1">
            Duplicate of invoice <b>#{inv.duplicate_of.id}</b> ({inv.duplicate_of.invoice_number}, {money(inv.duplicate_of.total_amount)}), processed {dateTime(inv.duplicate_of.processed_at)} with decision{" "}
            <b>{inv.duplicate_of.decision?.replace("_", " ").toLowerCase()}</b>.
          </span>
          <Link href={`/invoices/${inv.duplicate_of.id}`} className="font-medium underline underline-offset-2">Open original</Link>
        </div>
      )}

      <div className="grid gap-4 xl:grid-cols-2">
        {/* LEFT: document */}
        <div className="min-w-0 space-y-4">
          <Card className="overflow-hidden">
            <CardHeader>
              <div>
                <CardTitle>Source document</CardTitle>
                <CardDescription>{inv.original_filename}</CardDescription>
              </div>
            </CardHeader>
            <div className="max-h-[760px] overflow-y-auto bg-slate-100 p-3">
              {Array.from({ length: inv.page_count ?? 1 }).map((_, i) => (
                // eslint-disable-next-line @next/next/no-img-element
                <img key={i} src={previewUrl(inv.id, i + 1)} alt={`Invoice page ${i + 1}`} className="mx-auto mb-3 w-full max-w-[640px] rounded border border-slate-200 bg-white shadow-sm" />
              ))}
            </div>
          </Card>

          <Card>
            <CardHeader><CardTitle>Document information</CardTitle></CardHeader>
            <CardContent className="grid grid-cols-1 gap-x-6 sm:grid-cols-2">
              <Field label="File size" value={bytes(inv.file_size)} />
              <Field label="Pages" value={inv.page_count} />
              <Field label="Text source" value={inv.text_source === "ocr" ? "OCR (scanned image)" : inv.text_source === "pdf_text" ? "PDF text layer" : inv.text_source} />
              <Field label="OCR confidence" value={inv.ocr_confidence != null ? `${inv.ocr_confidence}%` : "n/a"} />
              <Field label="Extraction method" value={inv.extraction_method === "gemini" ? "Gemini AI" : inv.extraction_method ? "Rule-based (test mode)" : null} />
              <Field label="Extraction confidence" value={pct(inv.extraction_confidence)} />
              <Field label="Uploaded" value={dateTime(inv.uploaded_at)} />
              <Field label="Processed" value={dateTime(inv.processed_at)} />
              <div className="col-span-full pt-2 text-[11px] text-slate-400">SHA-256 <code className="break-all font-mono">{inv.file_hash}</code></div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div>
                <CardTitle>Extracted invoice data</CardTitle>
                <CardDescription>Values read from the document. Missing values are left empty, never guessed.</CardDescription>
              </div>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 gap-x-6 sm:grid-cols-2">
                <Field label="Invoice number" value={inv.invoice_number} corrected={corrected.has("invoice_number")} original={originals.invoice_number} />
                <Field label="Invoice date" value={inv.invoice_date && date(inv.invoice_date)} corrected={corrected.has("invoice_date")} original={originals.invoice_date} />
                <Field label="Due date" value={inv.due_date && date(inv.due_date)} corrected={corrected.has("due_date")} original={originals.due_date} />
                <Field label="Payment terms" value={inv.payment_terms} />
                <Field label="Vendor name" value={inv.vendor_name_extracted} corrected={corrected.has("vendor_name")} original={originals.vendor_name} />
                <Field label="Vendor tax ID" value={inv.vendor_tax_id} corrected={corrected.has("vendor_tax_id")} original={originals.vendor_tax_id} />
                <Field label="Vendor address" value={inv.vendor_address} />
                <Field label="PO number" value={inv.po_number} corrected={corrected.has("po_number")} original={originals.po_number} />
                <Field label="Currency" value={inv.currency} />
                <Field label="Subtotal" value={inv.subtotal != null ? money(inv.subtotal, cur) : null} corrected={corrected.has("subtotal")} original={originals.subtotal} />
                <Field label="Tax amount" value={inv.tax_amount != null ? money(inv.tax_amount, cur) : null} corrected={corrected.has("tax_amount")} original={originals.tax_amount} />
                <Field label="Total amount" value={inv.total_amount != null ? money(inv.total_amount, cur) : null} corrected={corrected.has("total_amount")} original={originals.total_amount} />
              </div>
              <div className="mt-4 overflow-x-auto rounded-md border border-slate-200">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-3 py-1.5 text-left font-medium">Description</th>
                      <th className="px-3 py-1.5 text-right font-medium">Qty</th>
                      <th className="px-3 py-1.5 text-right font-medium">Unit price</th>
                      <th className="px-3 py-1.5 text-right font-medium">Tax</th>
                      <th className="px-3 py-1.5 text-right font-medium">Line total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {inv.items.length === 0 && <tr><td colSpan={5} className="px-3 py-3 text-center italic text-slate-400">No line items extracted</td></tr>}
                    {inv.items.map((li, i) => (
                      <tr key={i}>
                        <td className="px-3 py-1.5 text-slate-800">{li.description ?? "—"}</td>
                        <td className="px-3 py-1.5 text-right tabular">{li.quantity ?? "—"}</td>
                        <td className="px-3 py-1.5 text-right tabular">{money(li.unit_price, cur)}</td>
                        <td className="px-3 py-1.5 text-right tabular">{li.tax_rate != null ? `${li.tax_rate}%` : "—"}</td>
                        <td className="px-3 py-1.5 text-right tabular font-medium">{money(li.line_total, cur)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* RIGHT: analysis */}
        <div className="min-w-0 space-y-4">
          <Card>
            <CardHeader><CardTitle>Decision report</CardTitle></CardHeader>
            <CardContent className="space-y-3">
              {current ? <DecisionHero decision={current} /> : <p className="text-sm text-slate-500">Not processed yet.</p>}
              {current?.decision_type === "human" && automated && (
                <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
                  Original automated decision: <DecisionBadge status={automated.status} className="ml-1" /> — {automated.reason}
                </div>
              )}
              {automated?.report && <DecisionDetails report={report} />}
            </CardContent>
          </Card>

          {inv.status !== "processing" && inv.automated_decision && (
            <Card className={cn(inv.decision === "NEEDS_REVIEW" && "ring-2 ring-amber-200")}>
              <CardHeader>
                <div>
                  <CardTitle>Human review</CardTitle>
                  <CardDescription>
                    {inv.decision === "NEEDS_REVIEW" ? "This invoice is waiting for a reviewer." : "Reviewers can still correct data or record a manual decision."}
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent><ReviewPanel invoice={inv} onChanged={reload} /></CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <div>
                <CardTitle>Purchase order match</CardTitle>
                <CardDescription>{po ? `Matched ${report.po_match_method === "explicit" ? "by PO number on the invoice" : ""}` : "No PO confirmed"}</CardDescription>
              </div>
              {po && <Badge variant={po.status === "open" ? "success" : "default"}>{po.status}</Badge>}
            </CardHeader>
            <CardContent className="space-y-3">
              {po ? (
                <>
                  <div className="grid grid-cols-1 gap-x-6 sm:grid-cols-2">
                    <Field label="PO number" value={po.po_number} />
                    <Field label="PO date" value={date(po.po_date)} />
                    <Field label="Vendor" value={po.vendor.name} />
                    <Field label="Description" value={po.description} />
                    <Field label="Approved (pre-tax)" value={money(po.approved_amount, po.currency)} />
                    <Field label="Billed on other invoices" value={money(po.billed_amount, po.currency)} />
                    <Field label="Remaining before this invoice" value={money(po.remaining_amount, po.currency)} />
                    <Field label="This invoice subtotal" value={money(inv.subtotal, cur)} />
                  </div>
                  <LineComparison rows={report.line_comparison} currency={po.currency} />
                </>
              ) : (
                <>
                  <p className="text-sm text-slate-600">
                    {inv.po_number ? `The invoice quotes ${inv.po_number}, but it could not be confirmed for this vendor.` : "The invoice does not show a PO number."} The system never picks a PO on its own.
                  </p>
                  <Candidates items={report.po_candidates} />
                </>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle>Financial comparison</CardTitle></CardHeader>
            <CardContent>
              {report.financial ? <AmountDifferences financial={report.financial} currency={cur} /> : <p className="text-sm text-slate-500">No financial comparison available.</p>}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div>
                <CardTitle>Vendor</CardTitle>
                <CardDescription>Invoice details compared with the vendor master</CardDescription>
              </div>
              {inv.vendor ? <Badge variant={inv.vendor.status === "approved" ? "success" : "danger"}>{inv.vendor.status}</Badge> : <Badge variant="danger">not in master</Badge>}
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto rounded-md border border-slate-200">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 text-slate-500">
                    <tr><th className="px-3 py-1.5 text-left font-medium" /><th className="px-3 py-1.5 text-left font-medium">On invoice</th><th className="px-3 py-1.5 text-left font-medium">Vendor master</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    <tr><td className="px-3 py-1.5 text-slate-500">Name</td><td className="px-3 py-1.5">{inv.vendor_name_extracted ?? "—"}</td><td className="px-3 py-1.5">{inv.vendor?.name ?? "—"}</td></tr>
                    <tr><td className="px-3 py-1.5 text-slate-500">Tax ID</td><td className="px-3 py-1.5 font-mono">{inv.vendor_tax_id ?? "—"}</td><td className="px-3 py-1.5 font-mono">{inv.vendor?.tax_id ?? "—"}</td></tr>
                    <tr><td className="px-3 py-1.5 text-slate-500">Address</td><td className="px-3 py-1.5">{inv.vendor_address ?? "—"}</td><td className="px-3 py-1.5">{inv.vendor?.address ?? "—"}</td></tr>
                    <tr><td className="px-3 py-1.5 text-slate-500">Code</td><td className="px-3 py-1.5">—</td><td className="px-3 py-1.5">{inv.vendor?.vendor_code ?? "—"}</td></tr>
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div>
                <CardTitle>Audit trail</CardTitle>
                <CardDescription>Every automated and human decision, correction and processing run</CardDescription>
              </div>
              <History className="size-4 text-slate-400" />
            </CardHeader>
            <CardContent>
              <ol className="space-y-3">
                {[
                  ...inv.decisions.map((d) => ({ at: d.created_at, kind: "decision" as const, d })),
                  ...(inv.corrections?.history ?? []).map((h) => ({ at: h.at, kind: "correction" as const, h })),
                ]
                  .sort((a, b) => a.at.localeCompare(b.at))
                  .map((e, i) => (
                    <li key={i} className="flex gap-3">
                      <div className="mt-0.5 grid size-6 shrink-0 place-items-center rounded-full bg-slate-100 text-slate-500">
                        {e.kind === "correction" ? <PencilLine className="size-3.5" /> : e.d.decision_type === "human" ? <UserCheck className="size-3.5" /> : <Bot className="size-3.5" />}
                      </div>
                      <div className="min-w-0 flex-1 text-sm">
                        {e.kind === "decision" ? (
                          <>
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-medium text-slate-800">{e.d.decision_type === "human" ? `Manual decision by ${e.d.actor}` : `Automated decision${e.d.run_id ? ` (run #${e.d.run_id})` : ""}`}</span>
                              <DecisionBadge status={e.d.status} />
                              {e.d.is_current && <Badge variant="info">current</Badge>}
                            </div>
                            <div className="mt-0.5 text-slate-600">{e.d.override_reason ?? e.d.reason}</div>
                          </>
                        ) : (
                          <>
                            <div className="font-medium text-slate-800">Fields corrected by {e.h.by}</div>
                            <div className="mt-0.5 text-slate-600">
                              {Object.entries(e.h.changes).map(([k, v]) => `${k.replace(/_/g, " ")}: ${v.old ?? "empty"} → ${v.new ?? "empty"}`).join("; ")}
                              {e.h.note && ` — “${e.h.note}”`}
                            </div>
                          </>
                        )}
                        <div className="mt-0.5 text-[11px] text-slate-400">{dateTime(e.at)}</div>
                      </div>
                    </li>
                  ))}
              </ol>
              <div className="mt-4 border-t border-slate-100 pt-3 text-xs text-slate-500">
                Processing runs: {inv.runs.map((r) => `#${r.id} ${r.run_type} (${r.status})`).join(", ")}
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
