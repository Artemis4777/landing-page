import Link from "next/link";
import { MarkdownContent } from "@/components/markdown-content";
import { formatPublishedDate, type LoadResult, type PublishedPost } from "@/lib/posts";

type Result = Exclude<LoadResult<PublishedPost>, { kind: "not-found" }>;

export function PostView({ result }: { result: Result }) {
  return (
    <div className="min-h-screen bg-[#fbfaf7] text-zinc-900">
      <header className="mx-auto flex w-full max-w-3xl items-center justify-between px-6 py-7 sm:px-10">
        <Link className="font-serif text-lg font-semibold tracking-tight" href="/">
          Nosson Berger
        </Link>
        <Link className="text-sm text-zinc-600 transition hover:text-zinc-950" href="/blog">
          All writing
        </Link>
      </header>

      <main className="mx-auto w-full max-w-3xl px-6 pb-24 pt-12 sm:px-10 sm:pt-20">
        {result.kind === "unavailable" ? (
          <p className="py-8 text-zinc-600" role="status">
            This entry is temporarily unavailable. Please come back soon.
          </p>
        ) : (
          <article>
            <header className="border-b border-zinc-200 pb-8">
              <p className="text-xs font-medium uppercase tracking-[0.22em] text-emerald-800">
                Journal entry
              </p>
              <h1 className="mt-5 font-serif text-4xl leading-tight tracking-tight sm:text-5xl">
                {result.value.title}
              </h1>
              {result.value.excerpt ? (
                <p className="mt-5 text-lg leading-8 text-zinc-600">{result.value.excerpt}</p>
              ) : null}
              <time className="mt-6 block text-sm text-zinc-500" dateTime={result.value.published_at}>
                {formatPublishedDate(result.value.published_at)}
              </time>
            </header>
            <MarkdownContent content={result.value.body_markdown} />
          </article>
        )}
      </main>
    </div>
  );
}
