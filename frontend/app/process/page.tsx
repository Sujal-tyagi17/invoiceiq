"use client";

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Download, FileText, Play, UploadCloud, X } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { ErrorState, LoadingBlock, PageHeader } from "@/components/states";
import { useApi } from "@/hooks/use-api";
import { apiSend, sampleUrl, uploadInvoice } from "@/lib/api";
import { bytes, cn } from "@/lib/utils";
import type { Sample } from "@/types";

const MAX_MB = 10;

export default function ProcessPage() {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [drag, setDrag] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [phase, setPhase] = useState<"idle" | "uploading" | "starting">("idle");
  const [samplePending, setSamplePending] = useState<string | null>(null);
  const samples = useApi<{ items: Sample[] }>("/api/samples");

  const pick = (f: File | undefined | null) => {
    setError(null);
    if (!f) return;
    if (!f.name.toLowerCase().endsWith(".pdf") && f.type !== "application/pdf") {
      setError(`"${f.name}" is not a PDF. Only PDF invoices are accepted.`);
      return;
    }
    if (f.size > MAX_MB * 1024 * 1024) {
      setError(`"${f.name}" is ${bytes(f.size)}; the limit is ${MAX_MB} MB.`);
      return;
    }
    if (f.size === 0) {
      setError("The selected file is empty.");
      return;
    }
    setFile(f);
  };

  const submit = async () => {
    if (!file) return;
    setError(null);
    try {
      setPhase("uploading");
      const inv = await uploadInvoice(file);
      setPhase("starting");
      await apiSend(`/api/invoices/${inv.id}/process`, "POST");
      router.push(`/invoices/${inv.id}/processing`);
    } catch (e) {
      setError((e as Error).message);
      setPhase("idle");
    }
  };

  const runSample = async (name: string) => {
    setError(null);
    setSamplePending(name);
    try {
      const res = await apiSend<{ invoice_id: number }>(`/api/samples/${encodeURIComponent(name)}/process`, "POST");
      router.push(`/invoices/${res.invoice_id}/processing`);
    } catch (e) {
      setError((e as Error).message);
      setSamplePending(null);
    }
  };

  const busy = phase !== "idle";

  return (
    <>
      <PageHeader title="Process invoice" description="Upload a vendor invoice PDF. Each stage runs on the server and is shown live." />
      <div className="grid gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader>
            <div>
              <CardTitle>Upload invoice</CardTitle>
              <CardDescription>PDF only, up to {MAX_MB} MB. Text-based and scanned invoices are supported.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <div
              onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files?.[0]); }}
              onClick={() => !busy && input.current?.click()}
              className={cn(
                "flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-12 text-center transition-colors",
                drag ? "border-blue-400 bg-blue-50/60" : "border-slate-200 hover:border-slate-300 hover:bg-slate-50/60",
                busy && "pointer-events-none opacity-60",
              )}
            >
              <div className="grid size-11 place-items-center rounded-full bg-blue-50 text-blue-600">
                <UploadCloud className="size-5" />
              </div>
              <div className="mt-3 text-sm font-medium text-slate-900">Drag and drop an invoice PDF here</div>
              <div className="mt-1 text-sm text-slate-500">
                or <span className="font-medium text-blue-600">browse files</span>
              </div>
              <input ref={input} type="file" accept="application/pdf,.pdf" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
            </div>

            {file && (
              <div className="mt-4 flex items-center gap-3 rounded-lg border border-slate-200 bg-slate-50/60 px-3 py-2.5">
                <FileText className="size-5 text-slate-500" />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-medium text-slate-900">{file.name}</div>
                  <div className="text-xs text-slate-500">{bytes(file.size)} · PDF</div>
                </div>
                {!busy && (
                  <button onClick={() => setFile(null)} className="rounded p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-700" aria-label="Remove file">
                    <X className="size-4" />
                  </button>
                )}
              </div>
            )}

            {error && <div className="mt-4"><ErrorState message={error} /></div>}

            <div className="mt-4 flex items-center justify-between gap-3">
              <p className="text-xs text-slate-500">
                {phase === "uploading" ? "Uploading and fingerprinting the file…" : phase === "starting" ? "Starting the processing pipeline…" : "The original file is kept for audit and preview."}
              </p>
              <Button onClick={submit} disabled={!file} loading={busy}>
                <Play /> {phase === "uploading" ? "Uploading…" : phase === "starting" ? "Starting…" : "Upload & process"}
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <div>
              <CardTitle>Sample invoices</CardTitle>
              <CardDescription>Synthetic test invoices for the happy path and edge cases. Run one directly, or download it and upload it above.</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="max-h-[560px] overflow-y-auto p-0">
            {samples.error && <div className="p-4"><ErrorState message={samples.error} /></div>}
            {!samples.data && !samples.error && <div className="p-4"><LoadingBlock rows={6} /></div>}
            <ul className="divide-y divide-slate-100">
              {samples.data?.items.map((s) => (
                <li key={s.filename} className="flex items-center gap-3 px-5 py-2.5">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-slate-900">{s.title}</span>
                      {s.expected && <span className="text-[11px] text-slate-400">expected: {s.expected.replace("_", " ").toLowerCase()}</span>}
                    </div>
                    <div className="truncate text-xs text-slate-500">{s.description}</div>
                  </div>
                  <a href={sampleUrl(s.filename)} className="rounded p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700" title="Download PDF">
                    <Download className="size-4" />
                  </a>
                  <Button size="sm" variant="outline" disabled={!!samplePending && samplePending !== s.filename} loading={samplePending === s.filename} onClick={() => runSample(s.filename)}>
                    <Play /> Run
                  </Button>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
