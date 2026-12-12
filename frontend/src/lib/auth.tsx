"use client";

// Who is signed in, shared by every page. Supabase Auth does the real work
// (passwords, sessions, e-mail confirmation); this file only listens to it.
// Being "signed in" here only changes what the page SHOWS. The backend and
// the database check the token again on every request.
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import type { Session } from "@supabase/supabase-js";

import { getSupabase, supabaseConfigured } from "@/lib/supabase";

export type SignedInUser = { id: string; email: string; displayName: string };

export type AuthState =
  | { status: "not_configured" }
  | { status: "loading" }
  | { status: "signed_out" }
  | { status: "signed_in"; user: SignedInUser };

export type SignUpResult =
  // Supabase sent a confirmation e-mail: the person is NOT signed in yet.
  | { kind: "confirm_email"; email: string }
  | { kind: "signed_in" };

type Auth = {
  state: AuthState;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (displayName: string, email: string, password: string) => Promise<SignUpResult>;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<Auth | null>(null);

function fromSession(session: Session | null): AuthState {
  if (!session) return { status: "signed_out" };
  const user = session.user;
  const displayName = typeof user.user_metadata?.display_name === "string" ? user.user_metadata.display_name : "";
  return { status: "signed_in", user: { id: user.id, email: user.email ?? "", displayName } };
}

// Supabase's error codes, turned into sentences a beginner can act on.
function authMessage(error: { code?: string; message: string }): string {
  switch (error.code) {
    case "invalid_credentials":
      return "The e-mail or password is not correct.";
    case "email_not_confirmed":
      return "This e-mail address is not confirmed yet. Open the confirmation e-mail Supabase sent, then sign in.";
    case "weak_password":
      return "Choose a stronger password (at least 8 characters).";
    case "over_email_send_rate_limit":
    case "over_request_rate_limit":
      return "Too many attempts. Wait a few minutes, then try again.";
    case "signup_disabled":
      return "New accounts are switched off for this Supabase project.";
    default:
      return error.message || "Sign-in failed. Try again.";
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>(
    supabaseConfigured ? { status: "loading" } : { status: "not_configured" },
  );

  useEffect(() => {
    const supabase = getSupabase();
    if (!supabase) return;
    let active = true;
    supabase.auth.getSession().then(({ data }) => {
      if (active) setState(fromSession(data.session));
    });
    // Fires on sign-in, sign-out, token refresh, and in OTHER tabs too.
    const { data } = supabase.auth.onAuthStateChange((_event, session) => {
      if (active) setState(fromSession(session));
    });
    return () => {
      active = false;
      data.subscription.unsubscribe();
    };
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    const supabase = getSupabase();
    if (!supabase) throw new Error("Supabase is not configured.");
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) throw new Error(authMessage(error));
  }, []);

  const signUp = useCallback(async (displayName: string, email: string, password: string): Promise<SignUpResult> => {
    const supabase = getSupabase();
    if (!supabase) throw new Error("Supabase is not configured.");
    const { data, error } = await supabase.auth.signUp({
      email,
      password,
      options: {
        // Copied into the profiles table by the database (see the migration).
        data: { display_name: displayName },
        emailRedirectTo: `${window.location.origin}/login`,
      },
    });
    if (error) throw new Error(authMessage(error));
    // No session = e-mail confirmation is switched on. Say so honestly.
    return data.session ? { kind: "signed_in" } : { kind: "confirm_email", email };
  }, []);

  const signOut = useCallback(async () => {
    const supabase = getSupabase();
    if (!supabase) return;
    // "local": ends this browser's session even if the network is down.
    await supabase.auth.signOut({ scope: "local" });
    setState({ status: "signed_out" });
  }, []);

  const value = useMemo(() => ({ state, signIn, signUp, signOut }), [state, signIn, signUp, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth must be used inside <AuthProvider>.");
  return auth;
}
