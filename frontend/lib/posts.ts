const API_URL = (
  process.env.API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8000"
).replace(/\/$/, "");

export type PublishedPostSummary = {
  id: string;
  title: string;
  slug: string;
  excerpt: string | null;
  published_at: string;
};

export type PublishedPost = PublishedPostSummary & {
  body_markdown: string;
};

export type LoadResult<T> =
  | { kind: "ok"; value: T }
  | { kind: "unavailable" }
  | { kind: "not-found" };

export type CollectionResult<T> =
  | { kind: "ok"; value: T }
  | { kind: "unavailable" };

export async function getPublishedPosts(): Promise<CollectionResult<PublishedPostSummary[]>> {
  try {
    const response = await fetch(`${API_URL}/api/posts?limit=50`, {
      cache: "no-store",
    });
    if (!response.ok) return { kind: "unavailable" };
    return { kind: "ok", value: (await response.json()) as PublishedPostSummary[] };
  } catch {
    return { kind: "unavailable" };
  }
}

export async function getPublishedPost(slug: string): Promise<LoadResult<PublishedPost>> {
  try {
    const response = await fetch(`${API_URL}/api/posts/${encodeURIComponent(slug)}`, {
      cache: "no-store",
    });
    if (response.status === 404) return { kind: "not-found" };
    if (!response.ok) return { kind: "unavailable" };
    return { kind: "ok", value: (await response.json()) as PublishedPost };
  } catch {
    return { kind: "unavailable" };
  }
}

export function formatPublishedDate(value: string): string {
  return new Intl.DateTimeFormat("en", {
    dateStyle: "long",
    timeZone: "America/New_York",
  }).format(new Date(value));
}
