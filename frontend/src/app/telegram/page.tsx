import type { Metadata } from "next";

import { RequireSignIn } from "@/components/RequireSignIn";
import { TelegramView } from "@/components/TelegramView";

export const metadata: Metadata = { title: "Telegram · ZANYRA Mini" };

export default function TelegramPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy sm:text-3xl">Telegram assistant</h1>
        <p className="mt-1 text-slate-600">
          Send a file and a question to the bot; the same agents analyse it, and the result is saved here too.
        </p>
      </div>
      <RequireSignIn>
        <TelegramView />
      </RequireSignIn>
    </div>
  );
}
