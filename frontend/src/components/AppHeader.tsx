"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";

import { useAuth } from "@/lib/auth";
import { useWorkspace } from "@/lib/workspace";

// Shared navigation. The Dashboard link carries the current dataset id, so
// the page always knows which dataset it belongs to.
export function AppHeader() {
  const pathname = usePathname();
  const router = useRouter();
  const { state, signOut } = useAuth();
  const { datasetId, dataset } = useWorkspace();
  const [signingOut, setSigningOut] = useState(false);
  const signedIn = state.status === "signed_in";
  const query = datasetId ? `?dataset=${encodeURIComponent(datasetId)}` : "";

  const links = signedIn
    ? [
        { href: "/projects", label: "Projects" },
        { href: "/upload", label: "Upload" },
        { href: `/dashboard${query}`, label: "Dashboard" },
        { href: "/history", label: "History" },
        { href: "/reports", label: "Reports" },
        { href: "/telegram", label: "Telegram" },
        { href: "/automation", label: "Automation" },
      ]
    : [{ href: "/login", label: "Sign in" }];

  async function handleSignOut() {
    setSigningOut(true);
    try {
      await signOut();
      router.push("/login");
    } finally {
      setSigningOut(false);
    }
  }

  return (
    <header className="bg-navy text-white">
      <div className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-3 md:flex-row md:items-center md:justify-between">
        <Link href={signedIn ? "/projects" : "/login"} className="flex items-center gap-3 rounded-md">
          {/* Placeholder mark until the ZubeVision logo file is added (see teaching guide). */}
          <span
            aria-hidden="true"
            className="grid h-9 w-9 place-items-center rounded-lg bg-teal text-lg font-black text-white"
          >
            Z
          </span>
          <span className="leading-tight">
            <span className="block text-lg font-bold">ZANYRA Mini</span>
            <span className="block text-xs text-white/75">ZubeVision Tech Academy</span>
          </span>
        </Link>

        <nav aria-label="Main">
          <ul className="flex flex-wrap gap-1">
            {links.map((link) => {
              const base = link.href.split("?")[0];
              const active = pathname === base || (base !== "/" && pathname.startsWith(`${base}/`));
              return (
                <li key={link.label}>
                  <Link
                    href={link.href}
                    aria-current={active ? "page" : undefined}
                    className={`block rounded-md px-3 py-2 text-sm font-semibold ${
                      active ? "bg-white text-navy" : "text-white hover:bg-white/10"
                    }`}
                  >
                    {link.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>

        {signedIn ? (
          <div className="flex items-center gap-3 text-sm">
            <span className="min-w-0 leading-tight">
              <span className="block text-xs text-white/70">Signed in as</span>
              <span className="block max-w-[16rem] truncate font-semibold" title={state.user.email}>
                {state.user.displayName || state.user.email}
              </span>
            </span>
            <button
              type="button"
              onClick={handleSignOut}
              disabled={signingOut}
              className="rounded-md border border-white/40 px-3 py-1.5 font-semibold hover:bg-white/10 disabled:opacity-60"
            >
              {signingOut ? "Signing out…" : "Sign out"}
            </button>
          </div>
        ) : null}
      </div>
      {signedIn && dataset.status === "success" ? (
        <p className="bg-teal-dark px-4 py-1 text-center text-xs text-white">
          Current dataset: <strong className="break-all">{dataset.data.filename}</strong>
          {dataset.data.project_name ? <> in project <strong>{dataset.data.project_name}</strong></> : null}
        </p>
      ) : null}
    </header>
  );
}
