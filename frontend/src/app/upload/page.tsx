import type { Metadata } from "next";
import { Suspense } from "react";

import { RequireSignIn } from "@/components/RequireSignIn";
import { StatusMessage } from "@/components/StatusMessage";
import { UploadPanel } from "@/components/UploadPanel";

export const metadata: Metadata = { title: "Upload · ZANYRA Mini" };

export default function UploadPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy sm:text-3xl">Upload a dataset</h1>
        <p className="mt-1 text-slate-600">Step 1 of 3: upload into a project, then analyse on the Dashboard, then make a report.</p>
      </div>
      <RequireSignIn>
        {/* UploadPanel reads ?project= from the address, so it waits for the browser. */}
        <Suspense fallback={<StatusMessage tone="loading" title="Loading…" />}>
          <UploadPanel />
        </Suspense>
      </RequireSignIn>
    </div>
  );
}
