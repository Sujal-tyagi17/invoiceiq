"use client";

import { useState } from "react";
import { AlertCircle, Inbox, Loader2 } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => unknown }) {
  const [retrying, setRetrying] = useState(false);
  const retry = async () => {
    if (!onRetry) return;
    setRetrying(true);
    try {
      await onRetry();
    } finally {
      setRetrying(false);
    }
  };
  return (
    <div className="flex items-start gap-3 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
      <AlertCircle className="mt-0.5 size-4 shrink-0" />
      <div className="flex-1">{message}</div>
      {onRetry && (
        <button onClick={retry} disabled={retrying} className="inline-flex items-center gap-1 text-xs font-medium underline underline-offset-2 disabled:opacity-60">
          {retrying && <Loader2 className="size-3 animate-spin" />} {retrying ? "Retrying…" : "Retry"}
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, description, action }: { title: string; description?: string; action?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-200 px-6 py-12 text-center">
      <Inbox className="size-8 text-slate-300" />
      <div className="mt-3 text-sm font-medium text-slate-800">{title}</div>
      {description && <div className="mt-1 max-w-sm text-sm text-slate-500">{description}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function LoadingBlock({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-2.5" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className="h-9 w-full" />
      ))}
    </div>
  );
}

/** Small inline indicator shown while a list refreshes after a filter change. */
export function Refreshing({ show }: { show: boolean }) {
  if (!show) return null;
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-slate-500" role="status">
      <Loader2 className="size-3.5 animate-spin" /> Updating…
    </span>
  );
}

export function PageHeaderSkeleton() {
  return (
    <div className="mb-6 space-y-2">
      <Skeleton className="h-6 w-48" />
      <Skeleton className="h-4 w-80 max-w-full" />
    </div>
  );
}

export function TablePageSkeleton({ rows = 8 }: { rows?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading">
      <PageHeaderSkeleton />
      <Skeleton className="mb-4 h-[120px] w-full rounded-xl" />
      <div className="rounded-xl border border-slate-200 bg-white p-5">
        <LoadingBlock rows={rows} />
      </div>
    </div>
  );
}

export function DetailSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading invoice">
      <PageHeaderSkeleton />
      <div className="grid gap-4 xl:grid-cols-2">
        <div className="space-y-4">
          <Skeleton className="h-[520px] w-full rounded-xl" />
          <Skeleton className="h-[160px] w-full rounded-xl" />
        </div>
        <div className="space-y-4">
          <Skeleton className="h-[280px] w-full rounded-xl" />
          <Skeleton className="h-[220px] w-full rounded-xl" />
          <Skeleton className="h-[180px] w-full rounded-xl" />
        </div>
      </div>
    </div>
  );
}

export function ProcessingSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading processing run">
      <PageHeaderSkeleton />
      <div className="grid gap-4 lg:grid-cols-5">
        <div className="space-y-2.5 rounded-xl border border-slate-200 bg-white p-5 lg:col-span-3">
          {Array.from({ length: 11 }).map((_, i) => (
            <div key={i} className="flex gap-3">
              <Skeleton className="size-5 rounded-full" />
              <Skeleton className="h-14 flex-1" />
            </div>
          ))}
        </div>
        <Skeleton className="h-[320px] rounded-xl lg:col-span-2" />
      </div>
    </div>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">{title}</h1>
        {description && <p className="mt-1 text-sm text-slate-500">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
