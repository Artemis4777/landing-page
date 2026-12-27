import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import postcss from "postcss";
import tailwind from "@tailwindcss/postcss";
import Home from "@/components/home";
import { metadata } from "@/app/blog/page";
import { IndexView } from "@/components/index-view";
import { PostView } from "@/components/post-view";
import type { PublishedPost } from "@/lib/posts";

async function render() {
  const root = process.argv[2];
  const posts: PublishedPost[] = JSON.parse(readFileSync(0, "utf8"));
  const from = "app/globals.css";
  const { css } = await postcss([tailwind()]).process(readFileSync(from), { from });
  writeFileSync(join(root, "site.css"), css);

  function page(path: string, body: React.ReactNode, title: string, description?: string | null) {
    const html = renderToStaticMarkup(
      <html lang="en">
        {/* Standalone HTML has no Next.js document or asset pipeline. */}
        {/* eslint-disable-next-line @next/next/no-head-element */}
        <head>
          <meta charSet="utf-8" />
          <meta name="viewport" content="width=device-width, initial-scale=1" />
          <title>{title}</title>
          {description && <meta name="description" content={description} />}
          {/* eslint-disable-next-line @next/next/no-css-tags */}
          <link rel="stylesheet" href="/site.css" />
        </head>
        <body className="antialiased">{body}</body>
      </html>,
    );
    mkdirSync(join(root, path), { recursive: true });
    writeFileSync(join(root, path, "index.html"), "<!doctype html>" + html, { flag: "wx" });
  }

  page("", <Home resume={existsSync(join(root, "resume.pdf"))} />, "Nosson Berger — Personal Site & Journal");
  page("blog", <IndexView result={{ kind: "ok", value: posts }} />, metadata.title, metadata.description);
  for (const post of posts) {
    if (!/^[a-z0-9]+(-[a-z0-9]+)*$/.test(post.slug)) throw Error("Invalid slug");
    page("blog/" + post.slug, <PostView result={{ kind: "ok", value: post }} />,
      post.title + " — Nosson Berger", post.excerpt);
  }
}

void render();
