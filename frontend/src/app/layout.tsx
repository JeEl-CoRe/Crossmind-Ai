import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Crossmind AI — Forensic Command Hub",
  description: "Self-hosted, zero-API-cost cross-statement forensic fact checker for investigators.",
  icons: {
    icon: "/images/crossmind-logo.jpg",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link
          href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@600;700&display=swap"
          rel="stylesheet"
        />
        <link
          href="https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;600&display=swap"
          rel="stylesheet"
        />
        <link
          href="https://fonts.googleapis.com/css2?family=Roboto+Mono:wght@500&display=swap"
          rel="stylesheet"
        />
        <link
          href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:wght,FILL@100..700,0..1&display=block"
          rel="stylesheet"
        />
      </head>
      <body className="bg-surface text-on-surface font-body antialiased selection:bg-tertiary-container selection:text-on-tertiary-container">
        {children}
      </body>
    </html>
  );
}
