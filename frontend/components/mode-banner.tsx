"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CircleCheck, Loader2, WifiOff } from "lucide-react";
import { useApi } from "@/hooks/use-api";
import type { Health } from "@/types";
import { API_URL } from "@/lib/api";

export function ModeBanner() {
  const { data, error, loading, reload } = useApi<Health>("/api/health");
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (!loading) {
      setSlow(false);
      return;
    }
    const t = setTimeout(() => setSlow(true), 2500);
    return () => clearTimeout(t);
  }, [loading]);

  if (loading && !data)
    return (
      <div className="flex items-center gap-2 border-b border-blue-100 bg-blue-50 px-4 py-2 text-xs text-blue-800 md:px-8" role="status">
        <Loader2 className="size-3.5 animate-spin" />
        {slow
          ? "Waking up the server… on the free hosting tier this can take up to a minute after a period of inactivity."
          : "Connecting to the InvoiceIQ API…"}
      </div>
    );
  if (error && !data)
    return (
      <div className="flex flex-wrap items-center gap-2 border-b border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-800 md:px-8">
        <WifiOff className="size-3.5" /> Backend unreachable at {API_URL}.
        <button onClick={reload} className="font-medium underline underline-offset-2">Try again</button>
      </div>
    );
  if (!data) return null;
  if (!data.gemini_configured)
    return (
      <div className="flex items-start gap-2 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900 md:px-8">
        <AlertTriangle className="mt-px size-3.5 shrink-0" />
        <span>
          <b>Test mode:</b> GEMINI_API_KEY is not configured, so invoices are read by a deterministic rule-based parser (no AI). Results are
          labelled accordingly. Add the key to <code className="font-mono">backend/.env</code> and restart the API for live AI extraction.
        </span>
      </div>
    );
  return (
    <div className="flex items-center gap-2 border-b border-slate-200 bg-white px-4 py-1.5 text-xs text-slate-500 md:px-8">
      <CircleCheck className="size-3.5 text-emerald-600" /> Live AI extraction: {data.gemini_model} · OCR {data.ocr_available ? "available" : "not installed"}
    </div>
  );
}
