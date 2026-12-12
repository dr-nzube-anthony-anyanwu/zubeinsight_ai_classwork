import type { Metadata } from "next";

import { AnalysisView } from "@/components/AnalysisView";
import { RequireSignIn } from "@/components/RequireSignIn";

export const metadata: Metadata = { title: "Saved analysis · ZANYRA Mini" };

// A stable address for one saved analysis: /analyses/<analysis-id>.
// Refreshing or sharing it opens the SAVED results (for their owner only).
export default function AnalysisPage() {
  return (
    <RequireSignIn>
      <AnalysisView />
    </RequireSignIn>
  );
}
