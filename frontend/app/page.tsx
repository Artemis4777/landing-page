import Link from "next/link";

export default function Home() {
  return (
    <div className="min-h-screen bg-[#fbfaf7] text-zinc-900">
      <header className="mx-auto flex w-full max-w-5xl items-center justify-between px-6 py-7 sm:px-10">
        <span className="font-serif text-lg font-semibold tracking-tight">Nosson Berger</span>
        <Link className="text-sm text-zinc-600 transition hover:text-zinc-950" href="/blog">
          Writing
        </Link>
      </header>

      <main className="mx-auto flex min-h-[75vh] w-full max-w-5xl flex-col justify-center px-6 pb-24 sm:px-10">
        <p className="text-xs font-medium uppercase tracking-[0.22em] text-emerald-800">
          Personal site &amp; journal
        </p>
        <h1 className="mt-6 max-w-3xl font-serif text-5xl leading-tight tracking-tight sm:text-7xl">
          A place to think out loud.
        </h1>
        <p className="mt-7 max-w-xl text-lg leading-8 text-zinc-600">
          Notes, reflections, and things I&apos;m learning along the way.
        </p>
        <div className="mt-10">
          <Link
            className="inline-flex items-center border-b border-emerald-800 pb-1 text-sm font-medium text-emerald-900 transition hover:border-emerald-600 hover:text-emerald-700"
            href="/blog"
          >
            Read the journal <span aria-hidden="true" className="ml-2">→</span>
          </Link>
        </div>
      </main>
      <footer className="mx-auto w-full max-w-5xl px-6 pb-8 text-sm text-zinc-500 sm:px-10">
        © {new Date().getFullYear()} Nosson Berger
      </footer>
    </div>
  );
}
