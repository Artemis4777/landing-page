"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { AuthorRequestError, listAuthorPosts } from "@/lib/author-api";
import {
  authorAuthMode, endAuthorSession, getAuthorToken, getCognitoAuth, nextAuthorSignInStep, signInLocally,
  type AuthorSignInStep,
} from "@/lib/author-auth";

const inputClass = "mt-2 block w-full rounded-md border border-zinc-300 px-3 py-2 text-base";
const buttonClass = "mt-7 w-full rounded-md bg-emerald-900 px-4 py-3 text-sm font-medium text-white hover:bg-emerald-800 disabled:cursor-wait disabled:opacity-60";

export default function AuthorSignInPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [step, setStep] = useState<AuthorSignInStep>("credentials");
  const needsCode = step === "totp" || step === "sms" || step === "email";

  async function continueLocally() {
    setBusy(true);
    setError(null);
    try {
      await signInLocally();
      router.replace("/author");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not start a local author session.");
    } finally {
      setBusy(false);
    }
  }

  async function resetSignIn() {
    setBusy(true);
    setError(null);
    try {
      await endAuthorSession();
      setStep("credentials");
    } catch {
      setError("Could not reset sign-in. Reload the page and try again.");
    } finally {
      setBusy(false);
    }
  }

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    setBusy(true);
    setError(null);
    try {
      const auth = getCognitoAuth();
      if (step === "credentials") await endAuthorSession();
      const result = step === "credentials"
        ? await auth.signIn({
            username: String(fields.get("email") ?? "").trim(),
            password: String(fields.get("password") ?? ""),
          })
        : await auth.confirmSignIn({ challengeResponse: String(fields.get("response") ?? "") });
      form.reset();
      const next = nextAuthorSignInStep(result);
      if (next) {
        setStep(next);
        return;
      }
      setStep("credentials");
      const accessToken = await getAuthorToken();
      if (!accessToken) throw new Error("Cognito did not start a session. Try signing in again.");
      try {
        await listAuthorPosts(accessToken);
      } catch (cause) {
        if (cause instanceof AuthorRequestError && [401, 403].includes(cause.status)) {
          await endAuthorSession();
          throw new Error("This account does not have access to the private editor.");
        }
        throw new Error("Could not reach the blog API. Try again in a moment.");
      }
      router.replace("/author");
    } catch (cause) {
      const name = cause instanceof Error ? cause.name : "";
      if (name === "NotAuthorizedException" || name === "UserNotFoundException") {
        setError("The email or password was not accepted.");
        setStep("credentials");
      } else if (name === "TooManyRequestsException" || name === "LimitExceededException") {
        setError("Too many attempts. Wait a moment and try again.");
      } else if (name === "CodeMismatchException") {
        setError("That code was not accepted. Try again.");
      } else if (name === "ExpiredCodeException" || name === "SignInRestartRequiredException") {
        setStep("credentials");
        setError("This sign-in attempt expired. Start again.");
      } else if (name === "InvalidPasswordException") {
        setError("Use at least 12 characters, with uppercase and lowercase letters, a number, and a symbol.");
      } else {
        setError(cause instanceof Error && cause.name === "Error" ? cause.message : "Could not sign in. Try again.");
      }
    } finally {
      // Clear credential inputs on all paths, including unsuccessful attempts.
      form.reset();
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#fbfaf7] px-6 py-16 text-zinc-900">
      <section className="w-full max-w-md rounded-xl border border-zinc-200 bg-white p-8 shadow-sm">
        <Link className="text-sm text-zinc-500 hover:text-zinc-900" href="/">← Back to site</Link>
        <p className="mt-8 text-xs font-medium uppercase tracking-[0.22em] text-emerald-800">Private workspace</p>
        <h1 className="mt-3 font-serif text-3xl tracking-tight">Author sign in</h1>
        {authorAuthMode === "local" ? (
          <>
            <p className="mt-4 leading-7 text-zinc-600">Start a local development session to write and preview posts on this machine.</p>
            <button className={buttonClass} disabled={busy} onClick={continueLocally} type="button">
              {busy ? "Starting session…" : "Continue locally"}
            </button>
          </>
        ) : authorAuthMode === "cognito" ? (
          <form className="mt-5" key={step} onSubmit={signIn}>
            <fieldset className="space-y-4" disabled={busy}>
              {step === "credentials" ? (
                <>
                  <label className="block text-sm font-medium">
                    Email
                    <input autoComplete="username" className={inputClass} name="email" required type="email" />
                  </label>
                  <label className="block text-sm font-medium">
                    Password
                    <input autoComplete="current-password" className={inputClass} name="password" required type="password" />
                  </label>
                </>
              ) : step === "new-password" ? (
                <label className="block text-sm font-medium">
                  Create a new password
                  <span className="mt-1 block font-normal text-zinc-600">Use at least 12 characters, including uppercase and lowercase letters, a number, and a symbol.</span>
                  <input autoComplete="new-password" className={inputClass} minLength={12} name="response" required type="password" />
                </label>
              ) : needsCode ? (
                <label className="block text-sm font-medium">
                  {step === "totp" ? "Authenticator code" : step === "sms" ? "Code from text message" : "Code from email"}
                  <input autoComplete="one-time-code" className={inputClass} inputMode="numeric" name="response" pattern="[0-9]{6}" required type="text" />
                </label>
              ) : null}
            </fieldset>
            <button className={buttonClass} disabled={busy} type="submit">
              {busy ? "Signing in…" : step === "credentials" ? "Sign in" : "Continue"}
            </button>
            {step !== "credentials" ? (
              <button className="mt-4 text-sm text-zinc-600 underline" disabled={busy} onClick={resetSignIn} type="button">Start over</button>
            ) : null}
          </form>
        ) : (
          <p className="mt-4 leading-7 text-zinc-600">Author sign-in is not configured for this site.</p>
        )}
        {error ? <p className="mt-4 text-sm text-red-700" role="alert">{error}</p> : null}
      </section>
    </main>
  );
}
