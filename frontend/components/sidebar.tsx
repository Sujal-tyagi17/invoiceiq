"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { FileStack, LayoutDashboard, Menu, ScrollText, UploadCloud, X } from "lucide-react";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/process", label: "Process invoice", icon: UploadCloud },
  { href: "/invoices", label: "Invoices", icon: ScrollText },
  { href: "/purchase-orders", label: "Purchase orders", icon: FileStack },
];

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const path = usePathname();
  return (
    <nav className="flex flex-col gap-0.5">
      {NAV.map(({ href, label, icon: Icon }) => {
        const active = href === "/" ? path === "/" : path.startsWith(href);
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            className={cn(
              "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm font-medium transition-colors",
              active ? "bg-blue-50 text-blue-700" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
            )}
          >
            <Icon className="size-4" />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}

function Brand() {
  return (
    <Link href="/" className="flex items-center gap-2 px-2.5">
      <div className="grid size-7 place-items-center rounded-md bg-slate-900 text-[11px] font-bold tracking-tight text-white">IQ</div>
      <div className="leading-tight">
        <div className="text-sm font-semibold text-slate-900">InvoiceIQ</div>
        <div className="text-[11px] text-slate-500">Accounts payable</div>
      </div>
    </Link>
  );
}

export function Sidebar() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-slate-200 bg-white px-3 py-5 md:flex">
        <Brand />
        <div className="mt-6">
          <NavLinks />
        </div>
        <div className="mt-auto rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-500">
          Signed in as <span className="font-medium text-slate-700">AP Reviewer</span>
          <div className="truncate">ap.reviewer@demo.invoiceiq</div>
        </div>
      </aside>
      <div className="fixed inset-x-0 top-0 z-40 flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 md:hidden">
        <Brand />
        <button onClick={() => setOpen(!open)} className="rounded-md p-2 text-slate-600 hover:bg-slate-100" aria-label="Menu">
          {open ? <X className="size-5" /> : <Menu className="size-5" />}
        </button>
      </div>
      {open && (
        <div className="fixed inset-x-0 top-14 z-40 border-b border-slate-200 bg-white p-3 shadow-sm md:hidden">
          <NavLinks onNavigate={() => setOpen(false)} />
        </div>
      )}
    </>
  );
}
