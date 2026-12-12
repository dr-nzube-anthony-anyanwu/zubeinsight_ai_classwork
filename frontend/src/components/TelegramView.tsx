"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";

import { StatusMessage } from "@/components/StatusMessage";
import {
  createTelegramLinkCode,
  errorMessage,
  getTelegramStatus,
  listTelegramActivity,
  unlinkTelegram,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime } from "@/lib/format";
import { confirmPasswordForTelegram } from "@/lib/supabase";
import { describeEvent, eventLink, formatCountdown, linkMessage, secondsLeft } from "@/lib/telegram";
import type { Loadable } from "@/lib/workspace";
import type { TelegramEvent, TelegramLinkCode, TelegramStatus } from "@/types/memory";

// How often the page asks the backend again. Faster while a code is waiting.
const STATUS_POLL_MS = 15_000;
const WAITING_POLL_MS = 3_000;
const ACTIVITY_POLL_MS = 5_000;

// Week 11: the Telegram assistant, seen from the dashboard.
//   1. Is everything running?   2. Connect / disconnect.   3. What happened in the chat.
// Everything done in Telegram is ALSO in Projects, History and Reports,
// because it is saved in the same tables.
export function TelegramView() {
  const [status, setStatus] = useState<Loadable<TelegramStatus>>({ status: "loading" });
  const [code, setCode] = useState<TelegramLinkCode | null>(null);
  const [justLinked, setJustLinked] = useState(false);

  const loadStatus = useCallback(async (signal?: AbortSignal) => {
    try {
      const data = await getTelegramStatus(signal);
      setStatus({ status: "success", data });
      if (data.link) {
        setCode((current) => {
          if (current) setJustLinked(true);
          return null;
        });
      }
    } catch (error) {
      if (!signal?.aborted) setStatus({ status: "error", message: errorMessage(error) });
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadStatus(controller.signal);
    const timer = window.setInterval(() => loadStatus(controller.signal), code ? WAITING_POLL_MS : STATUS_POLL_MS);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [loadStatus, code]);

  if (status.status === "loading" || status.status === "idle") {
    return <StatusMessage tone="loading" title="Checking the Telegram assistant…" />;
  }
  if (status.status === "error") {
    return (
      <StatusMessage tone="error" title="Could not check the Telegram assistant">
        <p>{status.message}</p>
      </StatusMessage>
    );
  }

  const data = status.data;
  return (
    <div className="space-y-8">
      <Checklist status={data} />
      {justLinked ? (
        <StatusMessage tone="success" title="Telegram is connected. Say hello to the bot!" />
      ) : null}
      {data.link ? (
        <Connected status={data} onChanged={() => { setJustLinked(false); loadStatus(); }} />
      ) : (
        <Connect status={data} code={code} onCode={setCode} />
      )}
      <HowToUse botUsername={data.bot.username} />
      <Activity />
    </div>
  );
}

// ---- 1. Is everything running? ----------------------------------------------

function Check({ ok, title, children }: { ok: boolean; title: string; children?: ReactNode }) {
  return (
    <li className="flex gap-3 px-4 py-3">
      <span aria-hidden="true" className="text-lg">{ok ? "✅" : "⚠️"}</span>
      <span>
        <span className="block font-medium text-navy">
          {title} <span className="sr-only">{ok ? "(working)" : "(needs attention)"}</span>
        </span>
        {children ? <span className="block text-sm text-slate-600">{children}</span> : null}
      </span>
    </li>
  );
}

function Checklist({ status }: { status: TelegramStatus }) {
  return (
    <section aria-labelledby="checks-heading" className="space-y-3">
      <h2 id="checks-heading" className="text-lg font-semibold text-navy">Is everything running?</h2>
      <ul className="divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white">
        <Check ok title="Backend (FastAPI on port 8041)">Reached, so this page could load.</Check>
        <Check ok={status.gateway_running} title={`OpenClaw gateway ${status.gateway_running ? "is running" : "is not running"}`}>
          {status.gateway_running ? "Port 19789 is answering." : (
            <>Start it in a new terminal: <code>.\integrations\openclaw\openclaw.ps1 gateway run --port 19789</code></>
          )}
        </Check>
        <Check ok={Boolean(status.bot.username)} title={status.bot.username ? `Telegram bot @${status.bot.username}` : "Telegram bot"}>
          {status.bot.link ? (
            <a className="link" href={status.bot.link} target="_blank" rel="noreferrer">Open @{status.bot.username} in Telegram</a>
          ) : status.bot.error}
        </Check>
        <Check ok={status.bridge_configured} title="Bridge secret (plugin ↔ backend)">
          {status.bridge_configured ? "Set up on this computer." : (
            <>Run <code>.\integrations\openclaw\install-week11-plugin.ps1</code>, then restart the gateway.</>
          )}
        </Check>
        <Check ok={status.database.ready} title="Database (Week 11 tables)">
          {status.database.ready ? "Ready." : status.database.message}
        </Check>
      </ul>
    </section>
  );
}

// ---- 2. Connect / disconnect -------------------------------------------------

function Connect({ status, code, onCode }: {
  status: TelegramStatus;
  code: TelegramLinkCode | null;
  onCode: (code: TelegramLinkCode | null) => void;
}) {
  const { state } = useAuth();
  const [password, setPassword] = useState("");
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (!code) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [code]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (state.status !== "signed_in" || !password || working) return;
    setWorking(true);
    setError(null);
    try {
      const refreshToken = await confirmPasswordForTelegram(state.user.email, password);
      onCode(await createTelegramLinkCode(refreshToken));
      setPassword("");
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setWorking(false);
    }
  }

  const left = code ? secondsLeft(code.expires_at, now) : 0;
  const bot = code?.bot.username ?? status.bot.username;

  return (
    <section aria-labelledby="connect-heading" className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 id="connect-heading" className="text-lg font-semibold text-navy">Connect your Telegram account</h2>

      {code && left > 0 ? (
        <div className="space-y-3">
          <p>Send this exact message to {bot ? <strong>@{bot}</strong> : "the bot"} in a <strong>private</strong> chat:</p>
          <p className="flex flex-wrap items-center gap-3">
            <code className="rounded-lg bg-surface px-4 py-2 text-xl font-bold tracking-wider text-navy">{linkMessage(code.code)}</code>
            <button type="button" className="btn-secondary" onClick={() => navigator.clipboard?.writeText(linkMessage(code.code))}>
              Copy
            </button>
            {status.bot.link ? (
              <a className="link" href={status.bot.link} target="_blank" rel="noreferrer">Open the bot</a>
            ) : null}
          </p>
          <p className="text-sm text-slate-600" role="status">
            Waiting for the bot… This code works once and expires in <strong>{formatCountdown(left)}</strong>.
            This page updates by itself.
          </p>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-3">
          {code ? <StatusMessage tone="warning" title="That code expired. Make a new one." /> : null}
          <p className="text-sm text-slate-700">
            Confirm your password to make a one-time linking code. This creates a separate sign-in just for
            Telegram (like signing in on a second device), so you can end it at any time without signing out here.
          </p>
          <label className="block max-w-sm text-sm font-medium text-navy">
            Your password
            <input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2"
            />
          </label>
          <button type="submit" className="btn-primary" disabled={working || !password} aria-busy={working}>
            {working ? "Making a code…" : "Make a linking code"}
          </button>
          {error ? <p className="text-sm text-red-900" role="alert">{error}</p> : null}
          <p className="text-xs text-slate-500">
            First time with this bot? Send it any message and ask your teacher to approve the pairing request
            (<code>openclaw.ps1 pairing approve telegram CODE</code>). Pairing lets you talk to the bot; this code
            tells ZANYRA Mini which account is yours.
          </p>
        </form>
      )}
    </section>
  );
}

function Connected({ status, onChanged }: { status: TelegramStatus; onChanged: () => void }) {
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const link = status.link!;

  async function handleUnlink() {
    if (!window.confirm("Disconnect Telegram? The bot will no longer see or change your work.")) return;
    setWorking(true);
    setError(null);
    try {
      await unlinkTelegram();
      onChanged();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setWorking(false);
    }
  }

  return (
    <section aria-labelledby="connected-heading" className="space-y-3 rounded-xl border-l-4 border-teal bg-white p-5 shadow-sm">
      <h2 id="connected-heading" className="text-lg font-semibold text-navy">Telegram is connected</h2>
      <dl className="grid gap-x-4 gap-y-1 text-sm text-slate-700 sm:grid-cols-[auto_1fr]">
        <dt className="font-medium text-slate-500">Telegram account</dt>
        <dd>{link.telegram_username ? `@${link.telegram_username} · ` : ""}id {link.telegram_user_id}</dd>
        <dt className="font-medium text-slate-500">Connected</dt>
        <dd>{formatDateTime(link.linked_at)}</dd>
        <dt className="font-medium text-slate-500">Project used in the chat</dt>
        <dd>{link.selected_project ?? "none chosen yet"}</dd>
      </dl>
      <button type="button" className="btn-secondary" onClick={handleUnlink} disabled={working} aria-busy={working}>
        {working ? "Disconnecting…" : "Disconnect Telegram"}
      </button>
      {error ? <p className="text-sm text-red-900" role="alert">{error}</p> : null}
    </section>
  );
}

// ---- 3. How to use it --------------------------------------------------------

function HowToUse({ botUsername }: { botUsername: string | null }) {
  return (
    <section aria-labelledby="howto-heading" className="space-y-2">
      <h2 id="howto-heading" className="text-lg font-semibold text-navy">Using the assistant in Telegram</h2>
      <ol className="list-decimal space-y-1 pl-6 text-sm text-slate-700">
        <li>Choose a project: <em>&ldquo;use project Demo Clinic&rdquo;</em> (or <em>&ldquo;create project Demo Clinic&rdquo;</em>).</li>
        <li>Send a <strong>.csv</strong> file as a document (paperclip → File). 5 MB maximum.</li>
        <li>Ask: <em>&ldquo;Show total payments, average payment and payments by service.&rdquo;</em></li>
        <li>Ask for the PDF: <em>&ldquo;Send me the report.&rdquo;</em></li>
      </ol>
      <p className="text-sm text-slate-600">
        Everything is saved in your account: open <Link className="link" href="/history">History</Link> or{" "}
        <Link className="link" href="/reports">Reports</Link> to see the same analysis, marked <strong>Telegram</strong>.
        {botUsername ? <> The bot is <strong>@{botUsername}</strong>.</> : null}
      </p>
    </section>
  );
}

// ---- 4. Activity ---------------------------------------------------------------

const TONE_STYLES = {
  neutral: "border-slate-200",
  good: "border-teal/60",
  warn: "border-amber-400",
  bad: "border-red-400",
} as const;

function Activity() {
  const [events, setEvents] = useState<Loadable<TelegramEvent[]>>({ status: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    const load = () =>
      listTelegramActivity(50, controller.signal)
        .then((data) => setEvents({ status: "success", data }))
        .catch((error) => {
          if (!controller.signal.aborted) setEvents({ status: "error", message: errorMessage(error) });
        });
    load();
    const timer = window.setInterval(load, ACTIVITY_POLL_MS);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, []);

  return (
    <section aria-labelledby="activity-heading" className="space-y-3">
      <h2 id="activity-heading" className="text-lg font-semibold text-navy">Telegram activity</h2>
      <p className="text-sm text-slate-600">Newest first. Updates every few seconds while this page is open.</p>
      {events.status === "loading" || events.status === "idle" ? (
        <StatusMessage tone="loading" title="Loading the activity…" />
      ) : events.status === "error" ? (
        <StatusMessage tone="error" title="Could not load the activity"><p>{events.message}</p></StatusMessage>
      ) : events.data.length === 0 ? (
        <StatusMessage tone="info" title="Nothing yet. Connect Telegram and send the bot a message." />
      ) : (
        <ol className="space-y-2" aria-live="polite">
          {events.data.map((event) => {
            const about = describeEvent(event.kind);
            const target = eventLink(event);
            return (
              <li key={event.id} className={`rounded-lg border-l-4 bg-white px-4 py-2 shadow-sm ${TONE_STYLES[about.tone]}`}>
                <p className="flex flex-wrap items-baseline gap-x-2 text-sm">
                  <span aria-hidden="true">{about.icon}</span>
                  <strong className="text-navy">{about.label}</strong>
                  <span className="text-xs text-slate-500">{formatDateTime(event.created_at)}</span>
                  {target ? <Link className="link ml-auto text-xs" href={target.href}>{target.label}</Link> : null}
                </p>
                {event.text ? <p className="whitespace-pre-line break-words text-sm text-slate-700">{event.text}</p> : null}
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
