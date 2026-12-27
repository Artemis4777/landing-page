import Link from "next/link";

function PublishingSketch() {
  return (
    <svg aria-hidden="true" viewBox="0 0 260 84" fill="none" stroke="currentColor"
      strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      <g transform="rotate(-5 40 26)">
        <path fill="#fffdf5" d="M25 5h23l10 10v35H25z" />
        <path d="M48 5v11h10M32 24h18m-18 7h17m-17 7h11" />
      </g>
      <path strokeDasharray="4 6" d="M79 30q47-23 96-2" />
      <path d="m169 20 8 9-12 3" />
      <g transform="rotate(3 218 28)">
        <rect x="190" y="8" width="56" height="40" rx="3" fill="#fffdf5" />
        <path d="M190 18h56m-50-5h1m4 0h1m4 0h1m-7 13h18m-18 7h36m-36 6h29" />
      </g>
      <g fill="currentColor" stroke="none" textAnchor="middle" fontSize="13">
        <text x="41" y="74">Local draft</text>
        <text x="218" y="74">Live page</text>
      </g>
    </svg>
  );
}

export default function Home({ resume = false }: { resume?: boolean }) {
  return (
    <div className="workbench">
      <nav aria-label="Main">
        <Link href="/blog">Blog</Link>
        {resume ? <a href="/resume.pdf">Resume</a> : (
          <details>
            <summary>Resume</summary>
            <p>I haven’t added my resume yet.</p>
          </details>
        )}
      </nav>

      <main>
        <div>
          <h1>I’m Nosson Berger, a <em>software developer.</em></h1>
          <p>This is a place for things I make and questions worth thinking through.</p>
        </div>
        <section>
          <h2>What I’m making</h2>
          <h3>This text-only site</h3>
          <PublishingSketch />
          <p>I want to write in a plain text file, save it as often as I like, and publish only when I’m ready.</p>
        </section>
      </main>

      <footer>
        <a id="careers-link" href="#careers">Careers: Apply to be my employer</a>
        <div id="careers" tabIndex={-1}>
          <p>If you’re hiring, I’d like to hear what your team builds and what I’d work on.
            There’s no public contact method here yet.</p>
          <a href="#careers-link">Close</a>
        </div>
      </footer>
    </div>
  );
}
