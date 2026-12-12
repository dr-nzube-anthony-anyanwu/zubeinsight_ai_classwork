"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { StatusMessage } from "@/components/StatusMessage";
import { useAuth } from "@/lib/auth";

// Shows the page only to a signed-in user. This is for a clear screen, NOT
// for protection: the backend and the database refuse other users' records
// even if someone skips this check.
export function RequireSignIn({ children }: { children: ReactNode }) {
  const { state } = useAuth();
  const pathname = usePathname();

  if (state.status === "not_configured") return <SupabaseSetupMessage />;
  if (state.status === "loading") return <StatusMessage tone="loading" title="Checking your sign-in…" />;
  if (state.status === "signed_out") {
    return (
      <StatusMessage tone="info" title="Sign in to see your projects.">
        <p>Your projects, analyses and reports are private to your account.</p>
        <p>
          <Link className="btn-primary mt-2 inline-block" href={`/login?next=${encodeURIComponent(pathname)}`}>
            Sign in
          </Link>
        </p>
      </StatusMessage>
    );
  }
  return <>{children}</>;
}

export function SupabaseSetupMessage() {
  return (
    <StatusMessage tone="warning" title="Supabase is not set up for this dashboard yet.">
      <p>
        Add <code>NEXT_PUBLIC_SUPABASE_URL</code> and <code>NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY</code> to{" "}
        <code>frontend\.env.local</code>, then stop and restart <code>npm run dev</code>.
      </p>
      <p>Both values are on the Supabase dashboard: Project Settings → API Keys (use the publishable key, never the secret key).</p>
    </StatusMessage>
  );
}
