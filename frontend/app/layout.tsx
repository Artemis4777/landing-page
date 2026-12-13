import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Nosson Berger — Personal Site & Journal",
  description: "Notes, reflections, and things I'm learning along the way.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased">{children}</body>
    </html>
  );
}
