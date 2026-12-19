import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Contradiction Hunter (FOR07) — Detective Workbench",
  description: "Self-hosted, zero-API-cost cross-statement forensic fact checker for investigators.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
