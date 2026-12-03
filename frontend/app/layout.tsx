import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Pure Forex Institutional Terminal",
  description:
    "Five-box FX terminal: 2Y rate gap, CFTC positioning, futures money flow, option magnets and implied-vol daily range.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen font-sans">{children}</body>
    </html>
  );
}
