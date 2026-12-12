import type { Metadata } from "next";

import { ReportsView } from "@/components/ReportsView";
import { RequireSignIn } from "@/components/RequireSignIn";

export const metadata: Metadata = { title: "Reports · ZANYRA Mini" };

export default function ReportsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy sm:text-3xl">Reports</h1>
        <p className="mt-1 text-slate-600">Every report saved in your account. The PDFs are stored privately.</p>
      </div>
      <RequireSignIn>
        <ReportsView />
      </RequireSignIn>
    </div>
  );
}
