import type { Metadata } from "next";
import type { ReactNode } from "react";

import { AppShell } from "@/components/AppShell";

import "./globals.css";

export const metadata: Metadata = {
  title: "ZANYRA Mini",
  description: "Sign in, keep projects, run saved analyses and download stored reports.",
};

// The shared frame around every page. This file is a Server Component; only
// the parts that need the browser (sign-in, state, clicks) are Client Components.
export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      {/* Browser extensions (e.g. Grammarly, ColorZilla) add attributes to <body> before
          React loads. suppressHydrationWarning ignores attribute differences on this one
          element only; mismatches inside the page are still reported. */}
      <body className="min-h-screen bg-surface text-slate-900 antialiased" suppressHydrationWarning>
        <a href="#main" className="skip-link">
          Skip to main content
        </a>
        <AppShell>{children}</AppShell>
        <footer className="mx-auto max-w-6xl px-4 pb-8 text-xs text-slate-500">
          ZANYRA Mini, the teaching version of ZubeInsight AI · ZubeVision Tech Academy · Local use only
        </footer>
      </body>
    </html>
  );
}
