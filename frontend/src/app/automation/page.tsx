import type { Metadata } from "next";

import { AutomationView } from "@/components/AutomationView";
import { RequireSignIn } from "@/components/RequireSignIn";

export const metadata: Metadata = { title: "Automation · ZANYRA Mini" };

export default function AutomationPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy sm:text-3xl">Automation</h1>
        <p className="mt-1 text-slate-600">
          Every morning: fetch the CSV from Google Drive, analyse it, make the PDF and send it to your Telegram.
          The same agents, saved in the same history.
        </p>
      </div>
      <RequireSignIn>
        <AutomationView />
      </RequireSignIn>
    </div>
  );
}
