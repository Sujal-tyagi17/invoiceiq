"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { ArrowLeft, FileSearch, Loader2, RotateCw, UploadCloud } from "lucide-react";
import { usePolling } from "@/hooks/use-api";
import { apiGet, apiSend } from "@/lib/api";
import type { DecisionRecord, InvoiceRow, Run } from "@/types";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { StageList } from "@/components/stage-list";
import { DecisionHero } from "@/components/decision-report";
import { ErrorState, LoadingBlock, ProcessingSkeleton } from "@/components/states";
import { useNav } from "@/hooks/use-nav";

type Proc = { invoice: InvoiceRow; run: Run };

export default function ProcessingPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const nav = useNav();
  const done = (d: Proc) => d.run.status === "completed" || d.run.status === "failed";
  const { data, error } = usePolling<Proc>(`/api/invoices/${id}/processing`, done, 400);
  const [decision, setDecision] = useState<DecisionRecord | null>(null);
  const [now, setNow] = useState(Date.now());
  const [retrying, setRetrying] = useState(false);
  const [retryError, setRetryError] = useState<string | null>(null);
  const retry = async () => {
    setRetrying(true);
    setRetryError(null);
    try {
      await apiSend(`/api/invoices/${id}/process`, "POST");
      window.location.reload();
    } catch (e) {
      setRetryError((e as Error).message);
      setRetrying(false);
    }
  };
  const finished = data ? done(data) : false;

  useEffect(() => {
    if (finished) {
      apiGet<{ current: DecisionRecord }>(`/api/invoices/${id}/decision`).then((d) => setDecision(d.current)).catch(() => undefined);
      return;
    }
    const t = setInterval(() => setNow(Date.now()), 200);
    return () => clearInterval(t);
  }, [finished, id]);

  if (error && !data) return <ErrorState message={error} />;
  if (!data) return <ProcessingSkeleton />;

  const { run, invoice } = data;
  const completed = run.steps.filter((s) => !["pending", "running"].includes(s.status)).length;
  const progress = Math.round((completed / run.steps.length) * 100);
  const started = new Date(run.started_at).getTime();
  const end = run.finished_at ? new Date(run.finished_at).getTime() : now;
  const elapsed = Math.max(0, (end - started) / 1000);
  const current = run.steps.find((s) => s.status === "running");

  return (
    <>
      <Link href="/process" className="mb-3 inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800">
        <ArrowLeft className="size-3.5" /> Process invoice
      </Link>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Live processing</h1>
          <p className="mt-1 text-sm text-slate-500">
            {invoice.original_filename} · invoice #{invoice.id} · run #{run.id}
            {run.run_type === "revalidation" && " · re-validation with reviewer corrections"}
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => nav.go("/process")} loading={nav.isGoing("/process")}><UploadCloud /> Process another</Button>
          <Button size="sm" disabled={!finished} onClick={() => nav.go(`/invoices/${id}`)} loading={nav.isGoing(`/invoices/${id}`)}><FileSearch /> Open full report</Button>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-5">
        <div className="min-w-0 lg:col-span-3">
          <Card>
            <CardHeader>
              <div>
                <CardTitle>Pipeline</CardTitle>
                <CardDescription>Statuses are read from the server as each stage executes.</CardDescription>
              </div>
              <Badge variant={run.status === "failed" ? "danger" : run.status === "completed" ? "success" : "info"}>
                {run.status === "running" || run.status === "queued" ? <Loader2 className="animate-spin" /> : null}
                {run.status}
              </Badge>
            </CardHeader>
            <CardContent>
              <div className="mb-4">
                <div className="mb-1.5 flex justify-between text-xs text-slate-500">
                  <span>{finished ? (run.status === "failed" ? "Stopped after a failed stage" : "All stages finished") : current ? `Running: ${current.name}` : run.status === "queued" ? "Queued" : "Processing…"}</span>
                  <span className="tabular">{completed}/{run.steps.length} stages · {elapsed.toFixed(1)} s</span>
                </div>
                <div className="h-1.5 overflow-hidden rounded-full bg-slate-100">
                  <div className={`h-full rounded-full transition-all duration-300 ${run.status === "failed" ? "bg-rose-500" : "bg-blue-600"}`} style={{ width: `${progress}%` }} />
                </div>
              </div>
              <StageList steps={run.steps} />
            </CardContent>
          </Card>
        </div>

        <div className="min-w-0 space-y-4 lg:col-span-2">
          <Card>
            <CardHeader><CardTitle>Decision</CardTitle></CardHeader>
            <CardContent>
              {!finished ? (
                <div className="flex items-center gap-2 py-6 text-sm text-slate-500">
                  <Loader2 className="size-4 animate-spin" /> Waiting for all checks to finish…
                </div>
              ) : decision ? (
                <div className="space-y-3">
                  <DecisionHero decision={decision} />
                  <Button className="w-full" onClick={() => nav.go(`/invoices/${id}`)} loading={nav.isGoing(`/invoices/${id}`)}><FileSearch /> View PO match, evidence and review options</Button>
                </div>
              ) : (
                <LoadingBlock rows={3} />
              )}
              {run.status === "failed" && (
                <div className="mt-3 space-y-2">
                  {run.error && <ErrorState message={`Run failed: ${run.error}`} />}
                  {run.run_type === "initial" && (
                    <Button variant="outline" className="w-full" onClick={retry} loading={retrying}>
                      <RotateCw /> {retrying ? "Starting…" : "Retry processing"}
                    </Button>
                  )}
                  {retryError && <ErrorState message={retryError} />}
                </div>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>How decisions are made</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-[13px] leading-relaxed text-slate-600">
              <p>The extractor only <b>reads</b> the document. Every check and the decision itself are deterministic rules computed with exact decimal arithmetic.</p>
              <p><b className="text-rose-700">Rejected</b> — confirmed duplicate, or vendor not approved.</p>
              <p><b className="text-amber-700">Needs review</b> — missing or uncertain data, PO ambiguity, discrepancies beyond tolerance.</p>
              <p><b className="text-emerald-700">Approved</b> — every check passed.</p>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
