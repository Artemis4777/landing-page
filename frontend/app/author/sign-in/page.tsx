"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");
const LOCAL_AUTHOR_MODE = process.env.NEXT_PUBLIC_LOCAL_AUTHOR_MODE === "true";

export default function AuthorSignInPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function signInLocally() {
    setBusy(true);
    setError(null);
    try {
      const response = await fetch(`${API_URL}/api/auth/local-session`, { method: "POST" });
      if (!response.ok) throw new Error("Local author mode is unavailable. Check the backend setup.");
      const session = (await response.json()) as { access_token: string };
      window.sessionStorage.setItem("author-token", session.access_token);
      router.replace("/author");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not start a local author session.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#fbfaf7] px-6 py-16 text-zinc-900">
      <section className="w-full max-w-md rounded-xl border border-zinc-200 bg-white p-8 shadow-sm">
        <Link className="text-sm text-zinc-500 hover:text-zinc-900" href="/">
          ← Back to site
        </Link>
        <p className="mt-8 text-xs font-medium uppercase tracking-[0.22em] text-emerald-800">
          Private workspace
        </p>
        <h1 className="mt-3 font-serif text-3xl tracking-tight">Author sign in</h1>
        {LOCAL_AUTHOR_MODE ? (
          <>
            <p className="mt-4 leading-7 text-zinc-600">
              Start a local development session to write and preview posts on this machine.
            </p>
            <button
              className="mt-7 w-full rounded-md bg-emerald-900 px-4 py-3 text-sm font-medium text-white hover:bg-emerald-800 disabled:cursor-wait disabled:opacity-60"
              disabled={busy}
              onClick={signInLocally}
              type="button"
            >
              {busy ? "Starting session…" : "Continue locally"}
            </button>
          </>
        ) : (
          <p className="mt-4 leading-7 text-zinc-600">
            Author sign in is not configured for this frontend. Local sign in is available only in a development build.
          </p>
        )}
        {error ? <p className="mt-4 text-sm text-red-700" role="alert">{error}</p> : null}
      </section>
    </main>
  );
}
