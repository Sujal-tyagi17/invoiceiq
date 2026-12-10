"use client";

import { AlertTriangle, CircleCheck, WifiOff } from "lucide-react";
import { useApi } from "@/hooks/use-api";
import type { Health } from "@/types";
import { API_URL } from "@/lib/api";

export function ModeBanner() {
  const { data, error } = useApi<Health>("/api/health");
  if (error)
    return (
      <div className="flex items-center gap-2 border-b border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-800 md:px-8">
        <WifiOff className="size-3.5" /> Backend unreachable at {API_URL}. Start it with <code className="font-mono">uvicorn app.main:app --port 8000</code>.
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
