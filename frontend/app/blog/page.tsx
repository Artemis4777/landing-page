import Link from "next/link";

import { formatPublishedDate, getPublishedPosts } from "@/lib/posts";

export const metadata = {
  title: "Writing — Nosson Berger",
  description: "Notes, reflections, and things I am learning.",
};

export default async function BlogIndexPage() {
  const result = await getPublishedPosts();

  return (
    <div className="min-h-screen bg-[#fbfaf7] text-zinc-900">
      <header className="mx-auto flex w-full max-w-4xl items-center justify-between px-6 py-7 sm:px-10">
        <Link className="font-serif text-lg font-semibold tracking-tight" href="/">
          Nosson Berger
        </Link>
        <Link className="text-sm text-zinc-600 transition hover:text-zinc-950" href="/">
          Home
        </Link>
      </header>

      <main className="mx-auto w-full max-w-4xl px-6 pb-24 pt-12 sm:px-10 sm:pt-20">
        <div className="max-w-2xl">
          <p className="text-xs font-medium uppercase tracking-[0.22em] text-emerald-800">
            The journal
          </p>
          <h1 className="mt-5 font-serif text-5xl tracking-tight sm:text-6xl">Writing</h1>
          <p className="mt-5 text-lg leading-8 text-zinc-600">
            Notes on what I&apos;m learning, thinking through, and trying to make sense of.
          </p>
        </div>

        <section aria-label="Published posts" className="mt-14 border-t border-zinc-200">
          {result.kind === "unavailable" ? (
            <p className="py-8 text-zinc-600" role="status">
              The journal is temporarily unavailable. Please come back soon.
            </p>
          ) : result.value.length === 0 ? (
            <p className="py-8 text-zinc-600">There are no published entries yet.</p>
          ) : (
            <ul>
              {result.value.map((post) => (
                <li className="border-b border-zinc-200 py-7" key={post.id}>
                  <Link className="group block" href={`/blog/${post.slug}`}>
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-baseline sm:justify-between">
                      <h2 className="font-serif text-2xl tracking-tight group-hover:text-emerald-900">
                        {post.title}
                      </h2>
                      <time className="shrink-0 text-sm text-zinc-500" dateTime={post.published_at}>
                        {formatPublishedDate(post.published_at)}
                      </time>
                    </div>
                    {post.excerpt ? (
                      <p className="mt-3 max-w-2xl leading-7 text-zinc-600">{post.excerpt}</p>
                    ) : null}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </div>
  );
}
