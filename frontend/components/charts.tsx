"use client";

import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import type { Analytics } from "@/types";
import { checkLabel, compactMoney, money } from "@/lib/utils";

export const COLORS = { APPROVED: "#059669", NEEDS_REVIEW: "#d97706", REJECTED: "#e11d48", accent: "#2563eb", grid: "#eef2f6", axis: "#94a3b8" };
const LABELS: Record<string, string> = { APPROVED: "Approved", NEEDS_REVIEW: "Needs review", REJECTED: "Rejected" };

const axis = { stroke: COLORS.axis, fontSize: 11, tickLine: false, axisLine: false } as const;
const tooltipStyle = { borderRadius: 8, border: "1px solid #e2e8f0", fontSize: 12, boxShadow: "0 4px 12px rgba(15,23,42,.06)" };

export function TrendChart({ data }: { data: Analytics["trend"] }) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }} barCategoryGap="30%">
        <CartesianGrid stroke={COLORS.grid} vertical={false} />
        <XAxis dataKey="label" {...axis} interval="preserveStartEnd" />
        <YAxis {...axis} allowDecimals={false} />
        <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "#f8fafc" }} formatter={(v: any, n: any) => [v, LABELS[n] ?? n]} />
        <Legend formatter={(v) => <span className="text-xs text-slate-600">{LABELS[v] ?? v}</span>} iconType="circle" iconSize={8} />
        {(["APPROVED", "NEEDS_REVIEW", "REJECTED"] as const).map((k, i) => (
          <Bar key={k} dataKey={k} stackId="s" fill={COLORS[k]} radius={i === 2 ? [3, 3, 0, 0] : 0} maxBarSize={28} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

export function DistributionChart({ data }: { data: Analytics["distribution"] }) {
  const total = data.reduce((a, b) => a + b.count, 0);
  return (
    <div className="flex items-center gap-4">
      <div className="relative h-[180px] w-[180px] shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={total ? data : [{ status: "none", count: 1 }]} dataKey="count" nameKey="status" innerRadius={58} outerRadius={82} paddingAngle={total ? 2 : 0} stroke="none">
              {(total ? data : [{ status: "none" }]).map((d: any) => (
                <Cell key={d.status} fill={(COLORS as any)[d.status] ?? "#e2e8f0"} />
              ))}
            </Pie>
            {total > 0 && <Tooltip contentStyle={tooltipStyle} formatter={(v: any, n: any) => [v, LABELS[n] ?? n]} />}
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
          <div>
            <div className="text-2xl font-semibold tabular text-slate-900">{total}</div>
            <div className="text-[11px] text-slate-500">invoices</div>
          </div>
        </div>
      </div>
      <div className="flex-1 space-y-2.5">
        {data.map((d) => (
          <div key={d.status} className="flex items-center justify-between text-sm">
            <span className="flex items-center gap-2 text-slate-600">
              <span className="size-2 rounded-full" style={{ background: (COLORS as any)[d.status] }} />
              {LABELS[d.status]}
            </span>
            <span className="tabular font-medium text-slate-900">
              {d.count} <span className="text-xs font-normal text-slate-400">{total ? Math.round((d.count / total) * 100) : 0}%</span>
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function AmountChart({ data }: { data: Analytics["amounts_over_time"] }) {
  const rows = data.map((d) => ({ ...d, label: new Date(d.date + "T00:00:00").toLocaleDateString("en-IN", { day: "2-digit", month: "short" }) }));
  return (
    <ResponsiveContainer width="100%" height={240}>
      <AreaChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="amt" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={COLORS.accent} stopOpacity={0.18} />
            <stop offset="100%" stopColor={COLORS.accent} stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke={COLORS.grid} vertical={false} />
        <XAxis dataKey="label" {...axis} />
        <YAxis {...axis} tickFormatter={(v) => compactMoney(v)} width={60} />
        <Tooltip contentStyle={tooltipStyle} formatter={(v: any) => [money(v), "Invoiced"]} />
        <Area type="monotone" dataKey="amount" stroke={COLORS.accent} strokeWidth={2} fill="url(#amt)" dot={{ r: 3, fill: COLORS.accent }} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function ExceptionChart({ data }: { data: Analytics["exception_drivers"] }) {
  const rows = data.map((d) => ({ ...d, label: checkLabel(d.check) }));
  return (
    <ResponsiveContainer width="100%" height={Math.max(160, rows.length * 34)}>
      <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 16, left: 8, bottom: 0 }}>
        <CartesianGrid stroke={COLORS.grid} horizontal={false} />
        <XAxis type="number" {...axis} allowDecimals={false} />
        <YAxis type="category" dataKey="label" {...axis} width={150} />
        <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "#f8fafc" }} formatter={(v: any) => [v, "Invoices affected"]} />
        <Bar dataKey="count" fill="#64748b" radius={[0, 3, 3, 0]} maxBarSize={18} />
      </BarChart>
    </ResponsiveContainer>
  );
}
