import { AlertTriangle, CheckCircle2, CircleDashed, CircleMinus, Loader2, ShieldAlert, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { Decision, StepStatus } from "@/types";

export const DECISION_META: Record<Decision, { label: string; variant: "success" | "warning" | "danger"; tone: string; icon: any }> = {
  APPROVED: { label: "Approved", variant: "success", tone: "text-emerald-700 bg-emerald-50 border-emerald-200", icon: CheckCircle2 },
  NEEDS_REVIEW: { label: "Needs review", variant: "warning", tone: "text-amber-800 bg-amber-50 border-amber-200", icon: AlertTriangle },
  REJECTED: { label: "Rejected", variant: "danger", tone: "text-rose-700 bg-rose-50 border-rose-200", icon: XCircle },
};

export function DecisionBadge({ status, className }: { status: Decision | null | undefined; className?: string }) {
  if (!status) return <Badge className={className}>Pending</Badge>;
  const m = DECISION_META[status];
  const Icon = m.icon;
  return (
    <Badge variant={m.variant} className={className}>
      <Icon /> {m.label}
    </Badge>
  );
}

export function StepIcon({ status, className }: { status: StepStatus; className?: string }) {
  const cls = cn("size-5", className);
  switch (status) {
    case "running":
      return <Loader2 className={cn(cls, "animate-spin text-blue-600")} />;
    case "completed":
      return <CheckCircle2 className={cn(cls, "text-emerald-600")} />;
    case "warning":
      return <ShieldAlert className={cn(cls, "text-amber-600")} />;
    case "failed":
      return <XCircle className={cn(cls, "text-rose-600")} />;
    case "skipped":
      return <CircleMinus className={cn(cls, "text-slate-400")} />;
    default:
      return <CircleDashed className={cn(cls, "text-slate-300")} />;
  }
}

export const STEP_LABEL: Record<StepStatus, string> = {
  pending: "Pending",
  running: "Running",
  completed: "Completed",
  warning: "Completed with findings",
  failed: "Failed",
  skipped: "Skipped",
};

export function MethodBadge({ method }: { method: string | null | undefined }) {
  if (!method) return null;
  if (method === "gemini") return <Badge variant="violet">Gemini AI</Badge>;
  return <Badge variant="warning">Rule-based · test mode</Badge>;
}
