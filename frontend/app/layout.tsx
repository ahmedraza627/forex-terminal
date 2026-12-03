import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Institutional Data Terminal · Forex & Futures",
  description:
    "Pure institutional data terminal: macro yields, CFTC COT positioning, and cross-asset / futures reference data.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen font-sans">{children}</body>
    </html>
  );
}
