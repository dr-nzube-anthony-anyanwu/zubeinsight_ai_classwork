import type { Metadata } from "next";
import { Suspense } from "react";

import { LoginView } from "@/components/LoginView";
import { StatusMessage } from "@/components/StatusMessage";

export const metadata: Metadata = { title: "Sign in · ZANYRA Mini" };

export default function LoginPage() {
  return (
    <div className="space-y-6">
      <div className="mx-auto max-w-md">
        <h1 className="text-2xl font-bold text-navy sm:text-3xl">Sign in</h1>
        <p className="mt-1 text-slate-600">Your projects, analyses and reports are saved to your account.</p>
      </div>
      {/* LoginView reads ?next= from the address, so it waits for the browser. */}
      <Suspense fallback={<StatusMessage tone="loading" title="Loading…" />}>
        <LoginView />
      </Suspense>
    </div>
  );
}
