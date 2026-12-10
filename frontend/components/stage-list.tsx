"use client";

import Link from "next/link";
import { useState } from "react";
import { ChevronDown } from "lucide-react";
import type { Step } from "@/types";
import { STEP_LABEL, StepIcon } from "@/components/status";
import { CheckList } from "@/components/checks";
import { Badge } from "@/components/ui/badge";
import { checkLabel, cn, date, money, pct } from "@/lib/utils";

const FIELD_LABELS: [string, string][] = [
  ["invoice_number", "Invoice number"], ["invoice_date", "Invoice date"], ["due_date", "Due date"], ["vendor_name", "Vendor"],
  ["vendor_tax_id", "Vendor tax ID"], ["po_number", "PO number"], ["currency", "Currency"], ["subtotal", "Subtotal"],
  ["tax_amount", "Tax"], ["total_amount", "Total"], ["payment_terms", "Payment terms"],
];

function KV({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-1.5 text-sm sm:grid-cols-2">
      {rows.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-3 border-b border-dashed border-slate-100 pb-1">
          <dt className="text-slate-500">{k}</dt>
          <dd className="text-right font-medium text-slate-800">{v ?? <span className="font-normal italic text-rose-600">not found</span>}</dd>
        </div>
      ))}
    </dl>
  );
}

export function LineComparison({ rows, currency }: { rows: any[]; currency?: string | null }) {
  if (!rows?.length) return null;
  return (
    <div className="overflow-x-auto rounded-md border border-slate-200">
      <table className="w-full text-xs">
        <thead className="bg-slate-50 text-slate-500">
          <tr>
            <th className="px-3 py-1.5 text-left font-medium">Invoice line → PO line</th>
            <th className="px-3 py-1.5 text-right font-medium">Qty (inv / PO)</th>
            <th className="px-3 py-1.5 text-right font-medium">Unit price (inv / PO)</th>
            <th className="px-3 py-1.5 text-left font-medium">Result</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r) => (
            <tr key={r.line}>
              <td className="px-3 py-1.5">
                <div className="text-slate-800">{r.invoice_description}</div>
                <div className="text-slate-400">{r.po_description ? `→ ${r.po_description} (${Math.round(r.similarity * 100)}% match)` : "no matching PO line"}</div>
              </td>
              <td className="px-3 py-1.5 text-right tabular">{r.invoice_quantity != null ? Number(r.invoice_quantity) : "—"} / {r.po_quantity != null ? Number(r.po_quantity) : "—"}</td>
              <td className="px-3 py-1.5 text-right tabular">
                {money(r.invoice_unit_price, currency)} / {money(r.po_unit_price, currency)}
                {r.unit_price_difference_percent && Number(r.unit_price_difference_percent) !== 0 && (
                  <div className={Math.abs(Number(r.unit_price_difference_percent)) > 1 ? "text-rose-600" : "text-slate-400"}>
                    {Number(r.unit_price_difference_percent) > 0 ? "+" : ""}{r.unit_price_difference_percent}%
                  </div>
                )}
              </td>
              <td className="px-3 py-1.5">
                <Badge variant={r.status === "match" ? "success" : "warning"}>{r.status.replace(/_/g, " ")}</Badge>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Candidates({ items }: { items: any[] }) {
  if (!items?.length) return null;
  return (
    <div>
      <div className="mb-1.5 text-xs font-medium text-slate-500">Candidate purchase orders (not auto-selected)</div>
      <div className="overflow-x-auto rounded-md border border-slate-200">
        <table className="w-full text-xs">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              <th className="px-3 py-1.5 text-left font-medium">PO</th>
              <th className="px-3 py-1.5 text-left font-medium">Description</th>
              <th className="px-3 py-1.5 text-right font-medium">Remaining</th>
              <th className="px-3 py-1.5 text-left font-medium">Amount fits</th>
              <th className="px-3 py-1.5 text-right font-medium">Description match</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((c) => (
              <tr key={c.po_number}>
                <td className="px-3 py-1.5 font-medium">{c.po_number}</td>
                <td className="px-3 py-1.5">{c.description}</td>
                <td className="px-3 py-1.5 text-right tabular">{money(c.remaining)}</td>
                <td className="px-3 py-1.5">{c.amount_fits ? "Yes" : "No"}</td>
                <td className="px-3 py-1.5 text-right tabular">{Math.round(c.description_score * 100)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function StepDetails({ step }: { step: Step }) {
  const d = step.details ?? {};
  if (step.status === "failed") {
    return (
      <div className="rounded-md bg-rose-50 px-3 py-2 text-xs text-rose-800">
        This stage stopped with an error, so later stages did not run. Nothing was guessed or filled in. Use <b>Retry processing</b> once the cause is fixed
        (for a temporary AI-service error, simply retry in a minute).
      </div>
    );
  }
  switch (step.key) {
    case "received":
      return <KV rows={[["File", d.filename], ["Size", d.size_bytes ? `${(d.size_bytes / 1024).toFixed(1)} KB` : null], ["SHA-256", <code key="h" className="break-all font-mono text-[11px]">{d.sha256}</code>]]} />;
    case "text_extraction":
    case "ocr":
      return (
        <div className="space-y-2">
          <KV rows={step.key === "ocr" ? [["Words read", d.words], ["Mean confidence", d.mean_confidence != null ? `${d.mean_confidence}%` : null]] : [["Pages", d.pages], ["Characters", d.characters]]} />
          {d.preview && <pre className="max-h-40 overflow-auto rounded-md bg-slate-50 p-2 text-[11px] leading-relaxed text-slate-600">{d.preview}</pre>}
        </div>
      );
    case "ai_extraction": {
      const e = d.extracted ?? {};
      return (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2 text-xs">
            <Badge variant={d.method === "gemini" ? "violet" : "warning"}>{d.method === "gemini" ? `Gemini · ${d.model}` : "Rule-based parser · TEST MODE"}</Badge>
            <Badge>Confidence {pct(d.confidence)}</Badge>
            {d.attempts > 1 && <Badge variant="warning">{d.attempts} attempts</Badge>}
          </div>
          <KV rows={FIELD_LABELS.map(([k, label]) => [label, ["subtotal", "tax_amount", "total_amount"].includes(k) ? (e[k] != null ? money(e[k], e.currency) : null) : k.endsWith("date") ? (e[k] ? date(e[k]) : null) : e[k]])} />
          <div className="text-xs text-slate-500">{e.line_items?.length ?? 0} line item(s) extracted. Missing values are left empty, never guessed.</div>
          {d.notes?.map((n: string, i: number) => <div key={i} className="text-xs text-amber-700">{n}</div>)}
        </div>
      );
    }
    case "po_matching":
      return (
        <div className="space-y-3">
          <CheckList checks={d.checks} compact />
          <LineComparison rows={d.line_comparison} />
          <Candidates items={d.candidates} />
        </div>
      );
    case "duplicate_detection":
      return (
        <div className="space-y-2">
          <div className="text-xs text-slate-500">Match type: {String(d.kind).replace(/_/g, " ")}</div>
          {d.matches?.map((m: any) => (
            <Link key={m.invoice_id} href={`/invoices/${m.invoice_id}`} className="block rounded-md border border-slate-200 px-3 py-2 text-sm hover:bg-slate-50">
              Invoice #{m.invoice_id} · {m.invoice_number ?? "no number"} · {m.vendor_name} · {money(m.total_amount)} · decision {m.decision}
            </Link>
          ))}
        </div>
      );
    case "financial_validation":
      return <CheckList checks={d.checks} compact />;
    default:
      return d.checks ? <CheckList checks={d.checks} compact /> : null;
  }
}

export function StageList({ steps, defaultOpen = false }: { steps: Step[]; defaultOpen?: boolean }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  return (
    <ol className="relative">
      {steps.map((s, i) => {
        const hasDetails = s.details && Object.keys(s.details).length > 0 && s.status !== "skipped";
        const isOpen = open[s.key] ?? (defaultOpen ? false : s.status === "failed");
        return (
          <li key={s.key} className="stage-in relative flex gap-3 pb-1">
            {i < steps.length - 1 && <span className="absolute left-[9.5px] top-7 bottom-0 w-px bg-slate-200" />}
            <div className="relative z-10 mt-2.5 bg-white">
              <StepIcon status={s.status} />
            </div>
            <div className={cn("mb-1.5 min-w-0 flex-1 rounded-lg border px-3.5 py-2.5", s.status === "running" ? "border-blue-200 bg-blue-50/40" : s.status === "failed" ? "border-rose-200 bg-rose-50/40" : "border-slate-200 bg-white")}>
              <button
                type="button"
                disabled={!hasDetails}
                onClick={() => setOpen({ ...open, [s.key]: !isOpen })}
                className="flex w-full items-start justify-between gap-3 text-left disabled:cursor-default"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[11px] font-medium text-slate-400">{String(s.order).padStart(2, "0")}</span>
                    <span className={cn("text-sm font-medium", s.status === "pending" ? "text-slate-400" : "text-slate-900")}>{s.name}</span>
                    <span className={cn("text-[11px]", s.status === "failed" ? "text-rose-600" : s.status === "warning" ? "text-amber-700" : "text-slate-400")}>{STEP_LABEL[s.status]}</span>
                  </div>
                  {s.message && <div className="mt-0.5 text-[13px] text-slate-600">{s.message}</div>}
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  {s.duration_ms != null && <span className="tabular text-[11px] text-slate-400">{s.duration_ms < 1000 ? `${s.duration_ms} ms` : `${(s.duration_ms / 1000).toFixed(1)} s`}</span>}
                  {hasDetails && <ChevronDown className={cn("size-4 text-slate-400 transition-transform", isOpen && "rotate-180")} />}
                </div>
              </button>
              {hasDetails && isOpen && (
                <div className="mt-3 border-t border-slate-100 pt-3">
                  <StepDetails step={s} />
                </div>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export { checkLabel };
