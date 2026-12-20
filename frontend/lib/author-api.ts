import { AUTHOR_API_URL } from "./author-auth";

export type AuthorPost = {
  id: string;
  title: string;
  slug: string;
  excerpt: string | null;
  body_markdown: string;
  status: "draft" | "published";
  version: string;
  has_private_changes: boolean;
  slug_locked: boolean;
  created_at: string;
  updated_at: string;
  published_at: string | null;
};

export type PostInput = Pick<AuthorPost, "title" | "slug" | "excerpt" | "body_markdown">;

export class AuthorRequestError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function authorRequest<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${AUTHOR_API_URL}${path}`, {
    ...init,
    cache: "no-store",
    redirect: "error",
    headers: {
      Authorization: `Bearer ${token}`,
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
  });

  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const message = typeof body?.detail === "string" ? body.detail : "The request could not be completed.";
    throw new AuthorRequestError(message, response.status);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function listAuthorPosts(token: string) {
  return authorRequest<AuthorPost[]>("/api/author/posts", token);
}

function postPath(post: AuthorPost, action = "") {
  return `/api/author/posts/${post.id}${action}?version=${encodeURIComponent(post.version)}`;
}

export function saveAuthorPost(token: string, data: PostInput, post?: AuthorPost) {
  return authorRequest<AuthorPost>(post ? postPath(post) : "/api/author/posts", token, {
    method: post ? "PUT" : "POST",
    body: JSON.stringify(data),
  });
}

export function changePostPublication(token: string, post: AuthorPost, data: PostInput, publish: boolean) {
  return authorRequest<AuthorPost>(postPath(post, publish ? "/publish" : "/unpublish"), token, {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export function deleteAuthorPost(token: string, post: AuthorPost) {
  return authorRequest<void>(postPath(post), token, { method: "DELETE" });
}

export async function deliveryStatus(token: string) {
  const result = await authorRequest<{state: string; release_id?: string}>("/api/author/posts/release", token);
  if (result.state === "local" || result.state === "idle") return "";
  const id = result.release_id;
  if (!id) throw new Error();
  if (result.state === "confirmed") return "Reader checks passed for " + id;
  if (result.state === "pending") return "Reader update pending for " + id;
  return "Reader update unconfirmed. Check the runner for " + id;
}
