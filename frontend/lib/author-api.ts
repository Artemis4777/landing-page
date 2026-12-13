export type AuthorPost = {
  id: string;
  title: string;
  slug: string;
  excerpt: string | null;
  body_markdown: string;
  status: "draft" | "published";
  created_at: string;
  updated_at: string;
  published_at: string | null;
};

export type PostInput = Pick<AuthorPost, "title" | "slug" | "excerpt" | "body_markdown">;

const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

async function authorRequest<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
  });

  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const message = typeof body?.detail === "string" ? body.detail : "The request could not be completed.";
    throw new Error(message);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function listAuthorPosts(token: string) {
  return authorRequest<AuthorPost[]>("/api/author/posts", token);
}

export function saveAuthorPost(token: string, post: PostInput, id?: string) {
  return authorRequest<AuthorPost>(id ? `/api/author/posts/${id}` : "/api/author/posts", token, {
    method: id ? "PUT" : "POST",
    body: JSON.stringify(post),
  });
}

export function publishAuthorPost(token: string, id: string) {
  return authorRequest<AuthorPost>(`/api/author/posts/${id}/publish`, token, { method: "POST" });
}

export function unpublishAuthorPost(token: string, id: string) {
  return authorRequest<AuthorPost>(`/api/author/posts/${id}/unpublish`, token, { method: "POST" });
}

export function deleteAuthorPost(token: string, id: string) {
  return authorRequest<void>(`/api/author/posts/${id}`, token, { method: "DELETE" });
}
