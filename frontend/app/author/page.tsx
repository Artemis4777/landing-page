"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { MarkdownContent } from "@/components/markdown-content";
import {
  AuthorRequestError,
  deleteAuthorPost,
  listAuthorPosts,
  publishAuthorPost,
  saveAuthorPost,
  unpublishAuthorPost,
  type AuthorPost,
  type PostInput,
} from "@/lib/author-api";

import { endAuthorSession, getAuthorToken } from "@/lib/author-auth";

const EMPTY_POST: PostInput = { title: "", slug: "", excerpt: "", body_markdown: "" };

function makeSlug(value: string) {
  return value
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 160)
    .replace(/-$/, "");
}

async function requireAuthorToken() {
  const token = await getAuthorToken();
  if (!token) throw new Error("Your session ended. Copy any unsaved changes before signing in again.");
  return token;
}

export default function AuthorPage() {
  const router = useRouter();
  const [posts, setPosts] = useState<AuthorPost[]>([]);
  const [selectedId, setSelectedId] = useState<string | undefined>();
  const [form, setForm] = useState<PostInput>(EMPTY_POST);
  const [slugEdited, setSlugEdited] = useState(false);
  const [preview, setPreview] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  const refresh = useCallback(async (sessionToken: string) => {
    const result = await listAuthorPosts(sessionToken);
    setPosts(result);
  }, []);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const token = await getAuthorToken();
        if (!active) return;
        if (!token) {
          router.replace("/author/sign-in");
          return;
        }
        const result = await listAuthorPosts(token);
        if (active) {
          setPosts(result);
          setReady(true);
        }
      } catch (cause) {
        if (!active) return;
        if (cause instanceof AuthorRequestError && [401, 403].includes(cause.status)) {
          setError("This session no longer has access. Sign in again.");
        } else {
          setError("Could not load the private editor. Reload the page to retry.");
        }
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [router]);

  function startNewPost() {
    setSelectedId(undefined);
    setForm(EMPTY_POST);
    setSlugEdited(false);
    setPreview(false);
    setError(null);
    setNotice(null);
  }

  function editPost(post: AuthorPost) {
    setSelectedId(post.id);
    setForm({ title: post.title, slug: post.slug, excerpt: post.excerpt ?? "", body_markdown: post.body_markdown });
    setSlugEdited(true);
    setPreview(false);
    setError(null);
    setNotice(null);
  }

  async function save() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const token = await requireAuthorToken();
      const saved = await saveAuthorPost(token, form, selectedId);
      setSelectedId(saved.id);
      setForm({ title: saved.title, slug: saved.slug, excerpt: saved.excerpt ?? "", body_markdown: saved.body_markdown });
      await refresh(token);
      setNotice("Draft saved.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save this draft.");
    } finally {
      setBusy(false);
    }
  }

  async function changePublication(publish: boolean) {
    if (!selectedId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const token = await requireAuthorToken();
      const saved = await saveAuthorPost(token, form, selectedId);
      const updated = publish
        ? await publishAuthorPost(token, saved.id)
        : await unpublishAuthorPost(token, saved.id);
      setForm({ title: saved.title, slug: saved.slug, excerpt: saved.excerpt ?? "", body_markdown: saved.body_markdown });
      await refresh(token);
      setNotice(publish ? "Post published." : "Post unpublished and returned to drafts.");
      setSelectedId(updated.id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not update the post.");
    } finally {
      setBusy(false);
    }
  }

  async function removePost() {
    if (!selectedId || !window.confirm("Delete this post permanently?")) return;
    setBusy(true);
    setError(null);
    try {
      const token = await requireAuthorToken();
      await deleteAuthorPost(token, selectedId);
      await refresh(token);
      startNewPost();
      setNotice("Post deleted.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not delete the post.");
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setBusy(true);
    try {
      await endAuthorSession();
      router.replace("/author/sign-in");
    } catch {
      setError("Could not sign out. Try again or close this tab.");
      setBusy(false);
    }
  }

  if (!ready) {
    return (
      <main className="mx-auto max-w-7xl px-6 py-16 sm:px-10">
        {error ? (
          <>
            <p role="alert">{error}</p>
            <button className="mt-4 underline" disabled={busy} onClick={signOut} type="button">Sign in again</button>
          </>
        ) : <p role="status">Opening the private editor…</p>}
      </main>
    );
  }

  return (
    <div className="min-h-screen bg-[#fbfaf7] text-zinc-900">
      <header className="mx-auto flex max-w-7xl items-center justify-between px-6 py-6 sm:px-10">
        <Link className="font-serif text-lg font-semibold" href="/">Nosson Berger</Link>
        <button className="text-sm text-zinc-600 hover:text-zinc-950" disabled={busy} onClick={signOut} type="button">Sign out</button>
      </header>
      <main className="mx-auto max-w-7xl px-6 pb-16 sm:px-10">
        <div className="flex flex-wrap items-end justify-between gap-4 border-b border-zinc-200 pb-6">
          <div>
            <p className="text-xs font-medium uppercase tracking-[0.22em] text-emerald-800">Private workspace</p>
            <h1 className="mt-3 font-serif text-4xl tracking-tight">Your writing</h1>
          </div>
          <button className="rounded-md bg-emerald-900 px-4 py-2.5 text-sm font-medium text-white hover:bg-emerald-800" onClick={startNewPost} type="button">
            New post
          </button>
        </div>

        <div className="mt-8 grid gap-10 lg:grid-cols-[16rem_minmax(0,1fr)]">
          <aside aria-label="Your posts">
            <h2 className="text-sm font-semibold text-zinc-700">All posts</h2>
            {posts.length === 0 ? (
              <p className="mt-4 text-sm leading-6 text-zinc-500">No posts yet. Start a new one when you&apos;re ready.</p>
            ) : (
              <ul className="mt-3 divide-y divide-zinc-200 border-y border-zinc-200">
                {posts.map((post) => (
                  <li key={post.id}>
                    <button className={`w-full py-3 text-left ${selectedId === post.id ? "text-emerald-900" : "text-zinc-700 hover:text-zinc-950"}`} onClick={() => editPost(post)} type="button">
                      <span className="block truncate text-sm font-medium">{post.title || "Untitled"}</span>
                      <span className="mt-1 block text-xs capitalize text-zinc-500">{post.status}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </aside>

          <section>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-sm font-semibold text-zinc-700">{selectedId ? "Edit post" : "New draft"}</h2>
              <div className="flex flex-wrap gap-2">
                <button className="rounded-md border border-zinc-300 px-3 py-2 text-sm hover:bg-white" onClick={() => setPreview(!preview)} type="button">
                  {preview ? "Edit Markdown" : "Preview"}
                </button>
                <button className="rounded-md bg-zinc-900 px-3 py-2 text-sm font-medium text-white hover:bg-zinc-700 disabled:opacity-50" disabled={busy || !form.title || !form.slug || !form.body_markdown} onClick={save} type="button">
                  {busy ? "Saving…" : "Save draft"}
                </button>
                {selectedId ? (
                  <button className="rounded-md bg-emerald-900 px-3 py-2 text-sm font-medium text-white hover:bg-emerald-800 disabled:opacity-50" disabled={busy} onClick={() => void changePublication(posts.find((post) => post.id === selectedId)?.status !== "published")} type="button">
                    {posts.find((post) => post.id === selectedId)?.status === "published" ? "Unpublish" : "Publish"}
                  </button>
                ) : null}
              </div>
            </div>

            {error ? <p className="mt-4 rounded-md bg-red-50 p-3 text-sm text-red-800" role="alert">{error}</p> : null}
            {notice ? <p className="mt-4 rounded-md bg-emerald-50 p-3 text-sm text-emerald-900" role="status">{notice}</p> : null}

            {preview ? (
              <article className="mt-6 min-h-[32rem] rounded-xl border border-zinc-200 bg-white px-6 py-8 sm:px-10">
                <h1 className="font-serif text-4xl tracking-tight">{form.title || "Untitled"}</h1>
                {form.excerpt ? <p className="mt-4 text-lg leading-7 text-zinc-600">{form.excerpt}</p> : null}
                <MarkdownContent content={form.body_markdown || "_Your preview will appear here._"} />
              </article>
            ) : (
              <div className="mt-6 space-y-5">
                <label className="block text-sm font-medium text-zinc-700">
                  Title
                  <input className="mt-2 w-full rounded-md border border-zinc-300 bg-white px-3 py-2.5 text-base font-normal outline-none focus:border-emerald-700 focus:ring-2 focus:ring-emerald-700/20" maxLength={200} onChange={(event) => {
                    const title = event.target.value;
                    setForm((current) => ({ ...current, title, ...(slugEdited ? {} : { slug: makeSlug(title) }) }));
                  }} value={form.title} />
                </label>
                <label className="block text-sm font-medium text-zinc-700">
                  URL slug
                  <input className="mt-2 w-full rounded-md border border-zinc-300 bg-white px-3 py-2.5 font-mono text-sm font-normal outline-none focus:border-emerald-700 focus:ring-2 focus:ring-emerald-700/20" maxLength={160} onChange={(event) => {
                    setSlugEdited(true);
                    setForm((current) => ({ ...current, slug: makeSlug(event.target.value) }));
                  }} value={form.slug} />
                </label>
                <label className="block text-sm font-medium text-zinc-700">
                  Excerpt <span className="font-normal text-zinc-500">(optional)</span>
                  <textarea className="mt-2 min-h-20 w-full rounded-md border border-zinc-300 bg-white px-3 py-2.5 font-normal outline-none focus:border-emerald-700 focus:ring-2 focus:ring-emerald-700/20" maxLength={500} onChange={(event) => setForm((current) => ({ ...current, excerpt: event.target.value }))} value={form.excerpt ?? ""} />
                </label>
                <label className="block text-sm font-medium text-zinc-700">
                  Post in Markdown
                  <textarea className="mt-2 min-h-[28rem] w-full rounded-md border border-zinc-300 bg-white px-3 py-3 font-mono text-sm leading-6 outline-none focus:border-emerald-700 focus:ring-2 focus:ring-emerald-700/20" onChange={(event) => setForm((current) => ({ ...current, body_markdown: event.target.value }))} placeholder="Start writing…" value={form.body_markdown} />
                </label>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-xs text-zinc-500">Markdown is saved as a private draft until you publish it.</p>
                  {selectedId ? <button className="text-sm text-red-700 hover:text-red-900" onClick={removePost} type="button">Delete post</button> : null}
                </div>
              </div>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}
