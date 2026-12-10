import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";
import { checkLabel, cn } from "@/lib/utils";

type C = { key?: string; check_key?: string; status: string; severity: string; message: string };

export function CheckIcon({ c, className }: { c: C; className?: string }) {
  const cls = cn("size-4 shrink-0", className);
  if (c.status === "pass") return <CheckCircle2 className={cn(cls, "text-emerald-600")} />;
  if (c.severity === "reject") return <XCircle className={cn(cls, "text-rose-600")} />;
  if (c.severity === "info") return <Info className={cn(cls, "text-slate-400")} />;
  if (c.status === "fail") return <XCircle className={cn(cls, "text-amber-600")} />;
  return <AlertTriangle className={cn(cls, "text-amber-600")} />;
}

export function CheckList({ checks, compact }: { checks: C[]; compact?: boolean }) {
  if (!checks?.length) return null;
  return (
    <ul className={cn("divide-y divide-slate-100", compact && "text-[13px]")}>
      {checks.map((c, i) => (
        <li key={i} className="flex gap-2.5 py-2">
          <CheckIcon c={c} className="mt-0.5" />
          <div className="min-w-0">
            <div className="text-xs font-medium text-slate-500">{checkLabel(c.key ?? c.check_key ?? "")}</div>
            <div className="text-sm text-slate-800">{c.message}</div>
          </div>
        </li>
      ))}
    </ul>
  );
}
