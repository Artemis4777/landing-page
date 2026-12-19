import type { Metadata } from "next";
import { PostView } from "@/components/post-view";
import { notFound } from "next/navigation";

import { getPublishedPost } from "@/lib/posts";

type PostPageProps = {
  params: Promise<{ slug: string }>;
};

export async function generateMetadata({ params }: PostPageProps): Promise<Metadata> {
  const { slug } = await params;
  const result = await getPublishedPost(slug);
  if (result.kind !== "ok") return { title: "Writing — Nosson Berger" };

  return {
    title: `${result.value.title} — Nosson Berger`,
    description: result.value.excerpt ?? undefined,
  };
}

export default async function PostPage({ params }: PostPageProps) {
  const { slug } = await params;
  const result = await getPublishedPost(slug);
  if (result.kind === "not-found") notFound();

  return <PostView result={result} />;
}
