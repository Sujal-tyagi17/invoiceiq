"use client";

import { useState } from "react";
import { ArrowRight, ChevronDown, UserCheck } from "lucide-react";
import type { DecisionRecord } from "@/types";
import { DECISION_META } from "@/components/status";
import { CheckList } from "@/components/checks";
import { cn, dateTime, money } from "@/lib/utils";

export function DecisionHero({ decision, compact }: { decision: DecisionRecord; compact?: boolean }) {
  const m = DECISION_META[decision.status];
  const Icon = m.icon;
  const actions: string[] = decision.report?.recommended_actions ?? [];
  return (
    <div className={cn("rounded-xl border p-4", m.tone)}>
      <div className="flex items-start gap-3">
        <Icon className="mt-0.5 size-6 shrink-0" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-lg font-semibold tracking-tight">{m.label.toUpperCase()}</span>
            {decision.decision_type === "human" ? (
              <span className="inline-flex items-center gap-1 rounded bg-white/70 px-1.5 py-0.5 text-[11px] font-medium text-slate-700">
                <UserCheck className="size-3" /> Manual decision by {decision.actor}
              </span>
            ) : (
              <span className="rounded bg-white/70 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">Automated decision</span>
            )}
          </div>
          <p className="mt-1 text-sm leading-relaxed text-slate-800">{decision.reason}</p>
          {!compact && actions.length > 0 && (
            <div className="mt-3 rounded-lg bg-white/70 p-3">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Recommended next action</div>
              <ul className="mt-1.5 space-y-1">
                {actions.map((a) => (
                  <li key={a} className="flex gap-2 text-sm text-slate-800">
                    <ArrowRight className="mt-0.5 size-3.5 shrink-0 text-slate-400" /> {a}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div className="mt-2 text-[11px] text-slate-500">{dateTime(decision.created_at)}</div>
        </div>
      </div>
    </div>
  );
}

function Section({ title, count, children, defaultOpen = true }: { title: string; count: number; children: React.ReactNode; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  if (!count) return null;
  return (
    <div className="border-t border-slate-100 pt-2">
      <button onClick={() => setOpen(!open)} className="flex w-full items-center justify-between py-1 text-left">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          {title} <span className="ml-1 rounded bg-slate-100 px-1.5 text-slate-600">{count}</span>
        </span>
        <ChevronDown className={cn("size-4 text-slate-400 transition-transform", open && "rotate-180")} />
      </button>
      {open && <div className="pb-1">{children}</div>}
    </div>
  );
}

export function AmountDifferences({ financial, currency }: { financial: any; currency?: string | null }) {
  if (!financial) return null;
  const rows: [string, any, any, any, string?][] = [];
  if (financial.subtotal_vs_lines) rows.push(["Subtotal vs sum of lines", financial.subtotal_vs_lines.subtotal, financial.subtotal_vs_lines.sum_of_lines, financial.subtotal_vs_lines.difference]);
  if (financial.tax) rows.push(["Tax stated vs printed rates", financial.tax.stated, financial.tax.expected_from_rates, financial.tax.difference]);
  if (financial.total) rows.push(["Total vs subtotal + tax", financial.total.stated, financial.total.subtotal_plus_tax, financial.total.difference]);
  const po = financial.po_comparison;
  if (po) rows.push([`Subtotal vs ${po.po_number} remaining`, po.invoice_subtotal, po.po_remaining_before, po.difference, po.difference_percent ? `${po.difference_percent}%` : undefined]);
  if (!rows.length) return null;
  return (
    <div className="overflow-x-auto rounded-md border border-slate-200">
      <table className="w-full text-xs">
        <thead className="bg-slate-50 text-slate-500">
          <tr>
            <th className="px-3 py-1.5 text-left font-medium">Comparison</th>
            <th className="px-3 py-1.5 text-right font-medium">Invoice</th>
            <th className="px-3 py-1.5 text-right font-medium">Expected</th>
            <th className="px-3 py-1.5 text-right font-medium">Difference</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map(([label, a, b, diff, p]) => (
            <tr key={label}>
              <td className="px-3 py-1.5 text-slate-700">{label}</td>
              <td className="px-3 py-1.5 text-right tabular">{money(a, currency)}</td>
              <td className="px-3 py-1.5 text-right tabular">{money(b, currency)}</td>
              <td className={cn("px-3 py-1.5 text-right tabular font-medium", Number(diff) === 0 ? "text-slate-500" : Number(diff) > 0 ? "text-rose-600" : "text-slate-700")}>
                {money(diff, currency)} {p && <span className="font-normal text-slate-400">({p})</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {po && (
        <div className="border-t border-slate-100 bg-slate-50/50 px-3 py-1.5 text-[11px] text-slate-500">
          Tolerance {money(po.tolerance, currency)} ({po.tolerance_rule}) · Result: <b className="text-slate-700">{String(po.result).replace(/_/g, " ")}</b>
          {Number(po.already_billed) > 0 && <> · {money(po.already_billed, currency)} already billed on this PO</>}
        </div>
      )}
    </div>
  );
}

export function DecisionDetails({ report }: { report: Record<string, any> }) {
  const warnings = report.warnings ?? [];
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-3 gap-2 text-center">
        <div className="rounded-lg bg-emerald-50 py-2"><div className="text-lg font-semibold text-emerald-700 tabular">{report.counts?.passed ?? 0}</div><div className="text-[11px] text-emerald-700">passed</div></div>
        <div className="rounded-lg bg-rose-50 py-2"><div className="text-lg font-semibold text-rose-700 tabular">{report.counts?.failed ?? 0}</div><div className="text-[11px] text-rose-700">failed</div></div>
        <div className="rounded-lg bg-amber-50 py-2"><div className="text-lg font-semibold text-amber-700 tabular">{report.counts?.warnings ?? 0}</div><div className="text-[11px] text-amber-700">warnings</div></div>
      </div>
      <Section title="Checks failed" count={report.checks_failed?.length ?? 0}><CheckList checks={report.checks_failed} compact /></Section>
      <Section title="Warnings" count={warnings.length}><CheckList checks={warnings} compact /></Section>
      <Section title="Amount differences" count={report.financial && (report.financial.po_comparison || report.financial.tax || report.financial.total) ? 1 : 0} defaultOpen={false}>
        <AmountDifferences financial={report.financial} currency={report.currency} />
      </Section>
      <Section title="Checks passed" count={report.checks_passed?.length ?? 0} defaultOpen={false}><CheckList checks={report.checks_passed} compact /></Section>
    </div>
  );
}
