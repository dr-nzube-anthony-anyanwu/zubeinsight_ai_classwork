"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useId, useState, type FormEvent } from "react";

import { StatusMessage } from "@/components/StatusMessage";
import { SupabaseSetupMessage } from "@/components/RequireSignIn";
import { useAuth } from "@/lib/auth";

type Mode = "sign_in" | "sign_up";
type FormState =
  | { status: "idle" }
  | { status: "working" }
  | { status: "error"; message: string }
  | { status: "confirm_email"; email: string };

// Only a path inside this app ("/history"), never another site.
function safeNext(value: string | null): string {
  return value && value.startsWith("/") && !value.startsWith("//") ? value : "/projects";
}

export function LoginView() {
  const { state, signIn, signUp } = useAuth();
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));
  const id = useId();
  const [mode, setMode] = useState<Mode>("sign_in");
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [form, setForm] = useState<FormState>({ status: "idle" });
  const working = form.status === "working";

  // Signed in (here, by the e-mail link, or in another tab): go on.
  useEffect(() => {
    if (state.status === "signed_in") router.replace(next);
  }, [state.status, next, router]);

  if (state.status === "not_configured") return <SupabaseSetupMessage />;
  if (state.status === "signed_in") return <StatusMessage tone="loading" title="Signed in. Opening your projects…" />;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (working) return;
    if (!email.trim() || !password) {
      setForm({ status: "error", message: "Enter your e-mail address and password." });
      return;
    }
    if (mode === "sign_up" && password.length < 8) {
      setForm({ status: "error", message: "Use a password of at least 8 characters." });
      return;
    }
    setForm({ status: "working" });
    try {
      if (mode === "sign_in") {
        await signIn(email.trim(), password);
        // The redirect happens in the effect above, once Supabase confirms.
      } else {
        const result = await signUp(displayName.trim(), email.trim(), password);
        setPassword("");
        if (result.kind === "confirm_email") setForm({ status: "confirm_email", email: result.email });
      }
    } catch (error) {
      setForm({ status: "error", message: error instanceof Error ? error.message : "Sign-in failed." });
    }
  }

  if (form.status === "confirm_email") {
    return (
      <div className="mx-auto max-w-md space-y-4">
        <StatusMessage tone="info" title="Check your e-mail to finish creating the account.">
          <p>
            If <strong className="break-all">{form.email}</strong> is a new account, Supabase has sent it a confirmation
            link. You are <strong>not signed in yet</strong>.
          </p>
          <p>Open the link (on this computer), then sign in here. No e-mail after a few minutes? Check the spam folder.</p>
        </StatusMessage>
        <button type="button" className="btn-secondary" onClick={() => { setMode("sign_in"); setForm({ status: "idle" }); }}>
          Back to sign in
        </button>
      </div>
    );
  }

  const inputClass = "mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800";

  return (
    <div className="mx-auto max-w-md space-y-4">
      <div role="tablist" aria-label="Sign in or create an account" className="grid grid-cols-2 gap-1 rounded-lg bg-white p-1 shadow-sm">
        {(["sign_in", "sign_up"] as const).map((option) => (
          <button
            key={option}
            type="button"
            role="tab"
            aria-selected={mode === option}
            onClick={() => { setMode(option); setForm({ status: "idle" }); }}
            className={`rounded-md px-3 py-2 text-sm font-semibold ${mode === option ? "bg-navy text-white" : "text-navy hover:bg-surface"}`}
          >
            {option === "sign_in" ? "Sign in" : "Create account"}
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit} noValidate className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        {mode === "sign_up" ? (
          <div>
            <label htmlFor={`${id}-name`} className="text-sm font-semibold text-navy">Your name (shown in the app)</label>
            <input id={`${id}-name`} className={inputClass} value={displayName} maxLength={80} autoComplete="name"
              onChange={(event) => setDisplayName(event.target.value)} />
          </div>
        ) : null}
        <div>
          <label htmlFor={`${id}-email`} className="text-sm font-semibold text-navy">E-mail address</label>
          <input id={`${id}-email`} type="email" className={inputClass} value={email} autoComplete="email" required
            onChange={(event) => setEmail(event.target.value)} />
        </div>
        <div>
          <label htmlFor={`${id}-password`} className="text-sm font-semibold text-navy">Password</label>
          <input id={`${id}-password`} type="password" className={inputClass} value={password} required
            autoComplete={mode === "sign_in" ? "current-password" : "new-password"}
            aria-describedby={mode === "sign_up" ? `${id}-password-help` : undefined}
            onChange={(event) => setPassword(event.target.value)} />
          {mode === "sign_up" ? (
            <p id={`${id}-password-help`} className="mt-1 text-xs text-slate-500">
              At least 8 characters. Supabase stores it securely; this app never sees or saves it.
            </p>
          ) : null}
        </div>
        <button type="submit" className="btn-primary w-full" disabled={working} aria-busy={working}>
          {working ? "Please wait…" : mode === "sign_in" ? "Sign in" : "Create account"}
        </button>
      </form>

      {form.status === "error" ? (
        <StatusMessage tone="error" title={mode === "sign_in" ? "Could not sign in" : "Could not create the account"}>
          <p>{form.message}</p>
        </StatusMessage>
      ) : null}

      <p className="text-xs text-slate-500">
        Use fictional classroom data only. <Link className="link" href="/projects">Projects</Link> open after you sign in.
      </p>
    </div>
  );
}
