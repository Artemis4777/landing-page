// Keep even the sign-in and editor shells out of shared static caches.
export const dynamic = "force-dynamic";

export default function AuthorLayout({ children }: { children: React.ReactNode }) {
  return children;
}
