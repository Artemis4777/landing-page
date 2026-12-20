import { IndexView } from "@/components/index-view";

import { getPublishedPosts } from "@/lib/posts";

export const metadata = {
  title: "Writing — Nosson Berger",
  description: "Notes, reflections, and things I am learning.",
};

export default async function BlogIndexPage() {
  const result = await getPublishedPosts();

  return <IndexView result={result} />;
}
