"use client";

import Link from "next/link";
import { Fragment, useMemo, useState } from "react";
import { ChevronRight, Pencil, Plus, Search, Trash2 } from "lucide-react";
import { useApi } from "@/hooks/use-api";
import { apiGet, apiSend } from "@/lib/api";
import type { POItem, PurchaseOrder, Vendor } from "@/types";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, Label, Select } from "@/components/ui/input";
import { Dialog } from "@/components/ui/dialog";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { DecisionBadge } from "@/components/status";
import { EmptyState, ErrorState, LoadingBlock, PageHeader, Refreshing } from "@/components/states";
import { cn, date, money } from "@/lib/utils";

type Form = { id?: number; po_number: string; vendor_id: string; po_date: string; status: string; description: string; items: POItem[] };
const blank = (): Form => ({ po_number: "", vendor_id: "", po_date: new Date().toISOString().slice(0, 10), status: "open", description: "", items: [{ description: "", quantity: 1, unit_price: 0, tax_rate: 18 }] });

function PoForm({ initial, vendors, onSaved, onCancel }: { initial: Form; vendors: Vendor[]; onSaved: () => void; onCancel: () => void }) {
  const [f, setF] = useState<Form>(initial);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const total = f.items.reduce((a, i) => a + Number(i.quantity || 0) * Number(i.unit_price || 0), 0);
  const setItem = (idx: number, patch: Partial<POItem>) => setF({ ...f, items: f.items.map((it, i) => (i === idx ? { ...it, ...patch } : it)) });

  const save = async () => {
    setError(null);
    if (!f.po_number.trim() || !f.vendor_id) return setError("PO number and vendor are required.");
    if (f.items.some((i) => !i.description.trim() || Number(i.quantity) <= 0)) return setError("Every line needs a description and a quantity above zero.");
    setSaving(true);
    try {
      const body = { po_number: f.po_number, vendor_id: Number(f.vendor_id), po_date: f.po_date, currency: "INR", status: f.status, description: f.description || null,
        items: f.items.map((i) => ({ description: i.description, quantity: Number(i.quantity), unit_price: Number(i.unit_price), tax_rate: Number(i.tax_rate) })) };
      if (f.id) await apiSend(`/api/purchase-orders/${f.id}`, "PUT", body);
      else await apiSend("/api/purchase-orders", "POST", body);
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <div><Label>PO number</Label><Input value={f.po_number} onChange={(e) => setF({ ...f, po_number: e.target.value })} placeholder="PO-1013" /></div>
        <div className="col-span-2 md:col-span-1">
          <Label>Vendor</Label>
          <Select value={f.vendor_id} onChange={(e) => setF({ ...f, vendor_id: e.target.value })}>
            <option value="">Select vendor</option>
            {vendors.map((v) => <option key={v.id} value={v.id}>{v.name}{v.status !== "approved" ? ` (${v.status})` : ""}</option>)}
          </Select>
        </div>
        <div><Label>PO date</Label><Input type="date" value={f.po_date} onChange={(e) => setF({ ...f, po_date: e.target.value })} /></div>
        <div>
          <Label>Status</Label>
          <Select value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>
            <option value="open">Open</option><option value="closed">Closed</option>
          </Select>
        </div>
        <div className="col-span-full"><Label>Description</Label><Input value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} placeholder="What this PO covers" /></div>
      </div>
      <div>
        <div className="mb-1.5 text-xs font-medium text-slate-600">Line items</div>
        <div className="space-y-2">
          {f.items.map((it, i) => (
            <div key={i} className="grid grid-cols-12 gap-2">
              <Input className="col-span-12 md:col-span-5" value={it.description} onChange={(e) => setItem(i, { description: e.target.value })} placeholder="Description" />
              <Input className="col-span-3 md:col-span-2" type="number" min={0} value={it.quantity} onChange={(e) => setItem(i, { quantity: e.target.value as any })} placeholder="Qty" />
              <Input className="col-span-4 md:col-span-2" type="number" min={0} step="0.01" value={it.unit_price} onChange={(e) => setItem(i, { unit_price: e.target.value as any })} placeholder="Unit price" />
              <Input className="col-span-3 md:col-span-2" type="number" min={0} max={100} value={it.tax_rate} onChange={(e) => setItem(i, { tax_rate: e.target.value as any })} placeholder="Tax %" />
              <Button variant="ghost" size="icon" className="col-span-2 md:col-span-1" disabled={f.items.length === 1} onClick={() => setF({ ...f, items: f.items.filter((_, j) => j !== i) })} aria-label="Remove line">
                <Trash2 />
              </Button>
            </div>
          ))}
        </div>
        <div className="mt-2 flex items-center justify-between">
          <Button variant="ghost" size="sm" onClick={() => setF({ ...f, items: [...f.items, { description: "", quantity: 1, unit_price: 0, tax_rate: 18 }] })}><Plus /> Add line</Button>
          <span className="text-sm text-slate-600">Approved amount (pre-tax): <b className="tabular text-slate-900">{money(total)}</b></span>
        </div>
      </div>
      {error && <ErrorState message={error} />}
      <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
        <Button variant="ghost" onClick={onCancel}>Cancel</Button>
        <Button onClick={save} loading={saving}>{saving ? "Saving…" : f.id ? "Save changes" : "Create PO"}</Button>
      </div>
    </div>
  );
}

export default function PurchaseOrdersPage() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [vendorId, setVendorId] = useState("");
  const [expanded, setExpanded] = useState<number | null>(null);
  const [detail, setDetail] = useState<Record<number, PurchaseOrder>>({});
  const [form, setForm] = useState<Form | null>(null);
  const vendors = useApi<{ items: Vendor[] }>("/api/vendors");
  const query = useMemo(() => {
    const p = new URLSearchParams();
    if (q) p.set("q", q);
    if (status) p.set("status", status);
    if (vendorId) p.set("vendor_id", vendorId);
    return p.toString();
  }, [q, status, vendorId]);
  const { data, error, loading, reload } = useApi<{ items: PurchaseOrder[] }>(`/api/purchase-orders${query ? `?${query}` : ""}`);

  const toggle = async (po: PurchaseOrder) => {
    if (expanded === po.id) return setExpanded(null);
    setExpanded(po.id);
    if (!detail[po.id]) {
      const d = await apiGet<PurchaseOrder>(`/api/purchase-orders/${po.id}`);
      setDetail((x) => ({ ...x, [po.id]: d }));
    }
  };

  const edit = (po: PurchaseOrder) =>
    setForm({ id: po.id, po_number: po.po_number, vendor_id: String(po.vendor.id), po_date: po.po_date, status: po.status, description: po.description ?? "",
      items: po.items.map((i) => ({ description: i.description, quantity: i.quantity, unit_price: i.unit_price, tax_rate: i.tax_rate })) });

  return (
    <>
      <PageHeader
        title="Purchase orders"
        description="The PO register invoices are matched against. Remaining balance accounts for invoices already approved."
        actions={<Button size="sm" onClick={() => setForm(blank())}><Plus /> New PO</Button>}
      />
      <Card className="mb-4 p-4">
        <div className="grid grid-cols-1 gap-2 md:grid-cols-4">
          <div className="relative md:col-span-2">
            <Search className="absolute left-2.5 top-2.5 size-4 text-slate-400" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search PO number, vendor or description" className="pl-8" />
          </div>
          <Select value={vendorId} onChange={(e) => setVendorId(e.target.value)}>
            <option value="">All vendors</option>
            {vendors.data?.items.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
          </Select>
          <Select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option><option value="open">Open</option><option value="closed">Closed</option>
          </Select>
        </div>
        {data && <div className="mt-2 flex justify-end"><Refreshing show={loading} /></div>}
      </Card>

      {error && <ErrorState message={error} onRetry={reload} />}
      <Card>
        {loading && !data ? (
          <div className="p-5"><LoadingBlock rows={6} /></div>
        ) : !data?.items.length ? (
          <div className="p-5"><EmptyState title="No purchase orders found" description="Adjust the filters or create a PO." /></div>
        ) : (
          <Table className={cn("transition-opacity", loading && "opacity-60")}>
            <THead>
              <tr>
                <TH className="w-8" /><TH>PO number</TH><TH>Vendor</TH><TH>PO date</TH><TH className="text-right">Approved</TH><TH className="w-[220px]">Remaining</TH><TH>Currency</TH><TH>Status</TH><TH />
              </tr>
            </THead>
            <TBody>
              {data.items.map((po) => {
                const used = po.approved_amount ? Math.min(100, (po.billed_amount / po.approved_amount) * 100) : 0;
                const d = detail[po.id];
                return (
                  <Fragment key={po.id}>
                    <TR className="cursor-pointer" onClick={() => toggle(po)}>
                      <TD><ChevronRight className={cn("size-4 text-slate-400 transition-transform", expanded === po.id && "rotate-90")} /></TD>
                      <TD className="font-medium text-slate-900">{po.po_number}<div className="text-xs font-normal text-slate-500">{po.description}</div></TD>
                      <TD className="max-w-[220px] truncate">{po.vendor.name}</TD>
                      <TD>{date(po.po_date)}</TD>
                      <TD className="text-right tabular">{money(po.approved_amount, po.currency)}</TD>
                      <TD>
                        <div className="flex items-center justify-between text-xs tabular"><span className="font-medium text-slate-800">{money(po.remaining_amount, po.currency)}</span><span className="text-slate-400">{Math.round(used)}% billed</span></div>
                        <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-blue-600" style={{ width: `${used}%` }} /></div>
                      </TD>
                      <TD>{po.currency}</TD>
                      <TD><Badge variant={po.status === "open" ? "success" : "default"}>{po.status}</Badge></TD>
                      <TD className="text-right">
                        <Button variant="ghost" size="icon" onClick={(e) => { e.stopPropagation(); edit(po); }} aria-label="Edit PO"><Pencil /></Button>
                      </TD>
                    </TR>
                    {expanded === po.id && (
                      <tr>
                        <td colSpan={9} className="bg-slate-50/60 px-6 py-4">
                          <div className="grid gap-4 lg:grid-cols-2">
                            <div>
                              <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">Line items</div>
                              <table className="w-full rounded-md border border-slate-200 bg-white text-xs">
                                <thead className="text-slate-500"><tr><th className="px-3 py-1.5 text-left font-medium">Description</th><th className="px-3 py-1.5 text-right font-medium">Qty</th><th className="px-3 py-1.5 text-right font-medium">Unit price</th><th className="px-3 py-1.5 text-right font-medium">Tax</th><th className="px-3 py-1.5 text-right font-medium">Line total</th></tr></thead>
                                <tbody className="divide-y divide-slate-100">
                                  {po.items.map((i) => (
                                    <tr key={i.id}><td className="px-3 py-1.5">{i.description}</td><td className="px-3 py-1.5 text-right tabular">{i.quantity}</td><td className="px-3 py-1.5 text-right tabular">{money(i.unit_price)}</td><td className="px-3 py-1.5 text-right tabular">{i.tax_rate}%</td><td className="px-3 py-1.5 text-right tabular font-medium">{money(i.line_total)}</td></tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                            <div>
                              <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">Invoices against this PO</div>
                              {!d ? <LoadingBlock rows={2} /> : !d.invoices?.length ? <p className="text-sm text-slate-500">No invoices matched yet.</p> : (
                                <ul className="divide-y divide-slate-100 rounded-md border border-slate-200 bg-white">
                                  {d.invoices.map((inv) => (
                                    <li key={inv.id} className="flex items-center justify-between px-3 py-2 text-sm">
                                      <Link href={`/invoices/${inv.id}`} className="font-medium text-slate-800 hover:text-blue-700 hover:underline">{inv.invoice_number ?? `#${inv.id}`}</Link>
                                      <span className="tabular text-slate-600">{money(inv.total_amount)}</span>
                                      <DecisionBadge status={inv.decision} />
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </TBody>
          </Table>
        )}
      </Card>

      <Dialog open={!!form} onClose={() => setForm(null)} title={form?.id ? `Edit ${form.po_number}` : "New purchase order"} description="Approved amount is computed from the lines." wide>
        {form && !vendors.data && !vendors.error && <LoadingBlock rows={5} />}
        {form && vendors.error && <ErrorState message={vendors.error} onRetry={vendors.reload} />}
        {form && vendors.data && (
          <PoForm initial={form} vendors={vendors.data.items} onCancel={() => setForm(null)} onSaved={() => { setForm(null); setDetail({}); reload(); }} />
        )}
      </Dialog>
    </>
  );
}
