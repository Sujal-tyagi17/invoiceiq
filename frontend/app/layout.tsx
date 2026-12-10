import type { Metadata } from "next";
import "@fontsource-variable/inter";
import "./globals.css";
import { Sidebar } from "@/components/sidebar";
import { ModeBanner } from "@/components/mode-banner";

export const metadata: Metadata = {
  title: "InvoiceIQ — Invoice Processing & Decision Automation",
  description: "AI-assisted invoice extraction with deterministic validation and explainable decisions.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="font-sans">
        <div className="flex min-h-screen">
          <Sidebar />
          <div className="flex min-w-0 flex-1 flex-col pt-14 md:pt-0">
            <ModeBanner />
            <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 md:px-8">{children}</main>
          </div>
        </div>
      </body>
    </html>
  );
}
