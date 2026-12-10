"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Copy, FileSearch, ListChecks, Search, UploadCloud, X } from "lucide-react";
import { useApi } from "@/hooks/use-api";
import type { InvoiceRow, Vendor } from "@/types";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label, Select } from "@/components/ui/input";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { DecisionBadge } from "@/components/status";
import { EmptyState, ErrorState, LoadingBlock, PageHeader, Refreshing } from "@/components/states";
import { useNav } from "@/hooks/use-nav";
import { cn, date, dateTime, money } from "@/lib/utils";

const STATUSES = [
  { value: "", label: "All" },
  { value: "APPROVED", label: "Approved" },
  { value: "NEEDS_REVIEW", label: "Needs review" },
  { value: "REJECTED", label: "Rejected" },
];

export default function InvoicesPage() {
  const nav = useNav();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [vendor, setVendor] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [min, setMin] = useState("");
  const [max, setMax] = useState("");
  const vendors = useApi<{ items: Vendor[] }>("/api/vendors");

  const query = useMemo(() => {
    const p = new URLSearchParams();
    if (q) p.set("q", q);
    if (status) p.set("status", status);
    if (vendor) p.set("vendor", vendor);
    if (from) p.set("date_from", from);
    if (to) p.set("date_to", to);
    if (min) p.set("min_amount", min);
    if (max) p.set("max_amount", max);
    return p.toString();
  }, [q, status, vendor, from, to, min, max]);

  const { data, error, loading, reload } = useApi<{ items: InvoiceRow[] }>(`/api/invoices${query ? `?${query}` : ""}`);
  const filtered = !!(q || status || vendor || from || to || min || max);
  const clear = () => { setQ(""); setStatus(""); setVendor(""); setFrom(""); setTo(""); setMin(""); setMax(""); };

  return (
    <>
      <PageHeader
        title="Invoices"
        description="Every processed invoice with its current decision. Open one to see the full report and audit trail."
        actions={<Button size="sm" onClick={() => nav.go("/process")} loading={nav.isGoing("/process")}><UploadCloud /> Process invoice</Button>}
      />

      <Card className="mb-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-[220px] flex-1">
            <Search className="absolute left-2.5 top-2.5 size-4 text-slate-400" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search invoice number, vendor, PO or filename" className="pl-8" />
          </div>
          <div className="flex rounded-md border border-slate-200 bg-slate-50 p-0.5">
            {STATUSES.map((s) => (
              <button
                key={s.value}
                onClick={() => setStatus(s.value)}
                className={cn("rounded px-3 py-1.5 text-xs font-medium transition-colors", status === s.value ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800")}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2 md:grid-cols-5">
          <div>
            <Label>Vendor</Label>
            <Select value={vendor} onChange={(e) => setVendor(e.target.value)}>
              <option value="">All vendors</option>
              {vendors.data?.items.map((v) => <option key={v.id} value={v.name}>{v.name}</option>)}
            </Select>
          </div>
          <div><Label>Invoice date from</Label><Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></div>
          <div><Label>Invoice date to</Label><Input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></div>
          <div><Label>Min amount (₹)</Label><Input type="number" min={0} value={min} onChange={(e) => setMin(e.target.value)} placeholder="0" /></div>
          <div><Label>Max amount (₹)</Label><Input type="number" min={0} value={max} onChange={(e) => setMax(e.target.value)} placeholder="Any" /></div>
        </div>
        <div className="mt-3 flex items-center justify-between">
        {filtered ? (
          <button onClick={clear} className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-800">
            <X className="size-3.5" /> Clear filters
          </button>
        ) : <span />}
        <Refreshing show={loading && !!data} />
        </div>
      </Card>

      {error && <ErrorState message={error} onRetry={reload} />}
      <Card>
        {loading && !data ? (
          <div className="p-5"><LoadingBlock rows={6} /></div>
        ) : !data?.items.length ? (
          <div className="p-5">
            <EmptyState
              title={filtered ? "No invoices match these filters" : "No invoices processed yet"}
              description={filtered ? "Try widening the date range or clearing filters." : "Process an invoice to see it here."}
              action={filtered ? <Button size="sm" variant="outline" onClick={clear}>Clear filters</Button> : <Button size="sm" onClick={() => nav.go("/process")} loading={nav.isGoing("/process")}>Process invoice</Button>}
            />
          </div>
        ) : (
          <div className={cn("transition-opacity", loading && "opacity-60")}>
            <Table>
              <THead>
                <tr>
                  <TH>Invoice number</TH><TH>Vendor</TH><TH>Invoice date</TH><TH>PO number</TH><TH className="text-right">Total</TH><TH>Status</TH><TH>Processed</TH><TH className="text-right">Actions</TH>
                </tr>
              </THead>
              <TBody>
                {data.items.map((r) => (
                  <TR key={r.id}>
                    <TD className="font-medium text-slate-900">
                      <Link href={`/invoices/${r.id}`} className="hover:text-blue-700 hover:underline">{r.invoice_number ?? <span className="italic text-slate-400">missing</span>}</Link>
                      {r.is_duplicate && <Copy className="ml-1.5 inline size-3.5 text-rose-500" aria-label="duplicate" />}
                    </TD>
                    <TD className="max-w-[220px] truncate">{r.vendor_name ?? "—"}{!r.vendor_verified && r.vendor_name && <span className="ml-1 text-[11px] text-rose-600">(unverified)</span>}</TD>
                    <TD>{date(r.invoice_date)}</TD>
                    <TD>{r.matched_po_number ?? r.po_number ?? <span className="text-slate-400">—</span>}</TD>
                    <TD className="text-right tabular">{money(r.total_amount, r.currency)}</TD>
                    <TD>
                      <div className="flex items-center gap-1">
                        <DecisionBadge status={r.decision} />
                        {r.automated_decision && r.decision !== r.automated_decision && <span className="text-[10px] text-slate-400" title="Manual override">manual</span>}
                      </div>
                    </TD>
                    <TD className="whitespace-nowrap text-slate-500">{dateTime(r.processed_at)}</TD>
                    <TD className="text-right">
                      <div className="flex justify-end gap-1">
                        <Button variant="ghost" size="icon" title="Processing log" onClick={() => nav.go(`/invoices/${r.id}/processing`)} loading={nav.isGoing(`/invoices/${r.id}/processing`)}><ListChecks /></Button>
                        <Button variant="outline" size="sm" onClick={() => nav.go(`/invoices/${r.id}`)} loading={nav.isGoing(`/invoices/${r.id}`)}><FileSearch /> Open</Button>
                      </div>
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
            <div className="flex items-center justify-between border-t border-slate-100 px-4 py-2.5 text-xs text-slate-500">
              <span>{data.items.length} invoice(s)</span>
              <Refreshing show={loading} />
            </div>
          </div>
        )}
      </Card>
    </>
  );
}
