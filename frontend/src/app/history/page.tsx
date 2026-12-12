import type { Metadata } from "next";

import { HistoryView } from "@/components/HistoryView";
import { RequireSignIn } from "@/components/RequireSignIn";

export const metadata: Metadata = { title: "History · ZANYRA Mini" };

export default function HistoryPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy sm:text-3xl">Analysis history</h1>
        <p className="mt-1 text-slate-600">Every saved run in your projects. Open one to see its saved results and reports.</p>
      </div>
      <RequireSignIn>
        <HistoryView />
      </RequireSignIn>
    </div>
  );
}
