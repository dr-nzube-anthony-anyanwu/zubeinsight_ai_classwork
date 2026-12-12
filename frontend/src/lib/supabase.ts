"use client";

// The browser's Supabase client, used ONLY for signing in and out.
// It uses the PUBLISHABLE key, which is safe in the browser: on its own it can
// do nothing, and Row Level Security limits each signed-in user to their own
// rows. Never put a secret / service_role key in a NEXT_PUBLIC_ variable.
import { createClient, type SupabaseClient } from "@supabase/supabase-js";

// Written out in full so Next.js can copy the values into the browser bundle.
export const SUPABASE_URL = (process.env.NEXT_PUBLIC_SUPABASE_URL ?? "").replace(/\/+$/, "");
const SUPABASE_PUBLISHABLE_KEY = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? "";

export const supabaseConfigured = Boolean(SUPABASE_URL && SUPABASE_PUBLISHABLE_KEY);

let client: SupabaseClient | null = null;

export function getSupabase(): SupabaseClient | null {
  if (!supabaseConfigured || typeof window === "undefined") return null;
  client ??= createClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, {
    auth: {
      // The session is kept in this browser and refreshed before it expires.
      persistSession: true,
      autoRefreshToken: true,
      // Reads the result of the e-mail confirmation link.
      detectSessionInUrl: true,
    },
  });
  return client;
}

// The signed-in user's current access token (refreshed if needed), sent to
// the backend as "Authorization: Bearer <token>". null when signed out.
export async function getAccessToken(): Promise<string | null> {
  const supabase = getSupabase();
  if (!supabase) return null;
  const { data } = await supabase.auth.getSession();
  return data.session?.access_token ?? null;
}

// Week 11: "Connect Telegram". Asking for the password again makes a SECOND,
// separate sign-in session (like signing in on another device). Only its
// refresh token is returned; the backend keeps it as Telegram's own session.
// This temporary client stores nothing in the browser and is not signed out
// here: signing it out would end the very session Telegram needs.
export async function confirmPasswordForTelegram(email: string, password: string): Promise<string> {
  if (!supabaseConfigured) throw new Error("Supabase is not configured.");
  const temporary = createClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, {
    auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false, storageKey: "zanyra-telegram-confirm" },
  });
  const { data, error } = await temporary.auth.signInWithPassword({ email, password });
  if (error || !data.session) {
    throw new Error(error?.code === "invalid_credentials" ? "That password is not correct." : (error?.message ?? "Could not confirm the password."));
  }
  return data.session.refresh_token;
}
