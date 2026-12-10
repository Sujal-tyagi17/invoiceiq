"use client";

import Link from "next/link";
import { useState } from "react";
import { AlertTriangle, CheckCircle2, Copy, FileText, IndianRupee, RotateCcw, UploadCloud, XCircle } from "lucide-react";
import { useApi } from "@/hooks/use-api";
import type { Analytics, Summary } from "@/types";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { AmountChart, DistributionChart, ExceptionChart, TrendChart } from "@/components/charts";
import { DecisionBadge } from "@/components/status";
import { EmptyState, ErrorState, LoadingBlock, PageHeader, Refreshing } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";
import { compactMoney, date, dateTime, money } from "@/lib/utils";
import { apiSend } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useNav } from "@/hooks/use-nav";

function Kpi({ label, value, sub, icon: Icon, tone }: { label: string; value: React.ReactNode; sub?: string; icon: any; tone: string }) {
  return (
    <Card>
      <CardContent className="py-4">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium text-slate-500">{label}</span>
          <span className={`grid size-7 place-items-center rounded-md ${tone}`}>
            <Icon className="size-3.5" />
          </span>
        </div>
        <div className="mt-2 text-2xl font-semibold tracking-tight tabular text-slate-900">{value}</div>
        {sub && <div className="mt-0.5 text-xs text-slate-500">{sub}</div>}
      </CardContent>
    </Card>
  );
}

export default function OverviewPage() {
  const router = useRouter();
  const nav = useNav();
  const summary = useApi<Summary>("/api/dashboard/summary");
  const analytics = useApi<Analytics>("/api/dashboard/analytics");
  const [resetting, setResetting] = useState(false);
  const s = summary.data;
  const a = analytics.data;

  const reset = async () => {
    if (!confirm("Delete all processed invoices so the demo can be run again? Vendors and purchase orders are kept.")) return;
    setResetting(true);
    try {
      await apiSend("/api/admin/reset-invoices", "POST");
      await Promise.all([summary.reload(), analytics.reload()]);
    } finally {
      setResetting(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Overview"
        description="Accounts payable throughput and exceptions, computed live from processed invoices."
        actions={
          <>
            <Button variant="outline" size="sm" onClick={reset} loading={resetting}>
              <RotateCcw /> {resetting ? "Resetting…" : "Reset demo data"}
            </Button>
            <Button size="sm" onClick={() => nav.go("/process")} loading={nav.isGoing("/process")}>
              <UploadCloud /> Process invoice
            </Button>
          </>
        }
      />
      {summary.error && <ErrorState message={summary.error} onRetry={summary.reload} />}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {!s
          ? Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-[104px] rounded-xl" />)
          : (
            <>
              <Kpi label="Invoices processed" value={s.total_processed} sub={s.avg_processing_seconds ? `avg ${s.avg_processing_seconds}s per run` : undefined} icon={FileText} tone="bg-slate-100 text-slate-600" />
              <Kpi label="Approved" value={s.approved} sub={`${s.auto_approval_rate}% of processed`} icon={CheckCircle2} tone="bg-emerald-50 text-emerald-600" />
              <Kpi label="Needs review" value={s.needs_review} sub={s.human_overrides ? `${s.human_overrides} resolved by manual decision` : "awaiting a reviewer"} icon={AlertTriangle} tone="bg-amber-50 text-amber-600" />
              <Kpi label="Rejected" value={s.rejected} sub="duplicates, unapproved vendors" icon={XCircle} tone="bg-rose-50 text-rose-600" />
              <Kpi label="Value processed" value={compactMoney(s.total_value)} sub={`${compactMoney(s.approved_value)} approved`} icon={IndianRupee} tone="bg-blue-50 text-blue-600" />
              <Kpi label="Duplicates caught" value={s.duplicates} sub="blocked from payment" icon={Copy} tone="bg-violet-50 text-violet-600" />
            </>
          )}
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <div>
              <CardTitle>Processing trend</CardTitle>
              <CardDescription>Invoices processed per day by outcome (last 14 days)</CardDescription>
            </div>
          </CardHeader>
          <CardContent>{a ? <TrendChart data={a.trend} /> : <Skeleton className="h-[240px]" />}</CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Outcome distribution</CardTitle>
              <CardDescription>Current decision per invoice</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="flex min-h-[240px] items-center">{a ? <DistributionChart data={a.distribution} /> : <Skeleton className="h-[180px] w-full" />}</CardContent>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Invoice amounts over time</CardTitle>
              <CardDescription>Total invoiced value by invoice date</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {!a ? <Skeleton className="h-[240px]" /> : a.amounts_over_time.length ? <AmountChart data={a.amounts_over_time} /> : <EmptyState title="No invoice amounts yet" />}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Processing outcomes</CardTitle>
              <CardDescription>Checks that sent invoices to review or rejection</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {!a ? <Skeleton className="h-[240px]" /> : a.exception_drivers.length ? <ExceptionChart data={a.exception_drivers} /> : <EmptyState title="No exceptions yet" description="Every processed invoice passed all checks." />}
          </CardContent>
        </Card>
      </div>

      <Card className="mt-4">
        <CardHeader>
          <div>
            <CardTitle className="flex items-center gap-2">Recent activity <Refreshing show={summary.loading && !!s} /></CardTitle>
            <CardDescription>Latest processed invoices</CardDescription>
          </div>
          <Link href="/invoices" className="text-xs font-medium text-blue-600 hover:underline">
            View all
          </Link>
        </CardHeader>
        {!s ? (
          <CardContent><LoadingBlock /></CardContent>
        ) : s.recent.length === 0 ? (
          <CardContent>
            <EmptyState title="No invoices processed yet" description="Upload an invoice PDF or run one of the sample invoices to see it here."
              action={<Button size="sm" onClick={() => nav.go("/process")} loading={nav.isGoing("/process")}><UploadCloud /> Process an invoice</Button>} />
          </CardContent>
        ) : (
          <Table>
            <THead>
              <tr>
                <TH>Invoice</TH><TH>Vendor</TH><TH>Invoice date</TH><TH className="text-right">Amount</TH><TH>Status</TH><TH>Processed</TH>
              </tr>
            </THead>
            <TBody>
              {s.recent.map((r) => (
                <TR key={r.id} className="cursor-pointer" onClick={() => router.push(`/invoices/${r.id}`)}>
                  <TD className="font-medium text-slate-900">{r.invoice_number ?? <span className="text-slate-400 italic">missing</span>}</TD>
                  <TD className="max-w-[240px] truncate">{r.vendor_name ?? "—"}</TD>
                  <TD>{date(r.invoice_date)}</TD>
                  <TD className="text-right tabular">{money(r.total_amount, r.currency)}</TD>
                  <TD><DecisionBadge status={r.decision} /></TD>
                  <TD className="text-slate-500">{dateTime(r.processed_at)}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}
      </Card>
    </>
  );
}
