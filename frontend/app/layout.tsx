import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "SupportOps AI",
  description: "Multi-Agent Customer Operations Platform",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="de">
      <body>{children}</body>
    </html>
  );
}
