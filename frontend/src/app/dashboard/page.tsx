import type { Metadata } from "next";
import { Suspense } from "react";

import { DashboardView } from "@/components/DashboardView";
import { RequireSignIn } from "@/components/RequireSignIn";
import { StatusMessage } from "@/components/StatusMessage";

export const metadata: Metadata = { title: "Dashboard · ZANYRA Mini" };

export default function DashboardPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy sm:text-3xl">Dashboard</h1>
        <p className="mt-1 text-slate-600">Step 2 of 3: choose the columns and run. The results are saved to your project.</p>
      </div>
      <RequireSignIn>
        {/* DashboardView reads ?dataset= from the address, so it waits for the browser. */}
        <Suspense fallback={<StatusMessage tone="loading" title="Loading…" />}>
          <DashboardView />
        </Suspense>
      </RequireSignIn>
    </div>
  );
}
