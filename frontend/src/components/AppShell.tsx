"use client";

import type { ReactNode } from "react";

import { AppHeader } from "@/components/AppHeader";
import { AuthProvider, useAuth } from "@/lib/auth";
import { WorkspaceProvider } from "@/lib/workspace";

// The browser-side frame around every page: who is signed in, the header,
// and the workspace. The workspace is keyed by the user's id, so signing out
// or switching accounts throws away everything the previous user had open.
export function AppShell({ children }: { children: ReactNode }) {
  return (
    <AuthProvider>
      <PerUser>{children}</PerUser>
    </AuthProvider>
  );
}

function PerUser({ children }: { children: ReactNode }) {
  const { state } = useAuth();
  const key = state.status === "signed_in" ? state.user.id : state.status;

  return (
    <WorkspaceProvider key={key}>
      <AppHeader />
      <main id="main" className="mx-auto max-w-6xl px-4 py-6 sm:py-8">
        {children}
      </main>
    </WorkspaceProvider>
  );
}
