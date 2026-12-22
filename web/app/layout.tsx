import type { Metadata } from "next";
import { Suspense } from "react";
import { Hanken_Grotesk } from "next/font/google";
import "./globals.css";
import Shell from "./shell";

// latin-ext carries the peso sign.
const hanken = Hanken_Grotesk({ variable: "--font-hanken", subsets: ["latin", "latin-ext"] });

export const metadata: Metadata = {
  title: "Bantay",
  description: "A simulated instant-transfer ledger with fraud monitoring. Synthetic data only.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={hanken.variable}>
      <body>
        {/* The shell and several pages read the URL, which only exists at request time, so they render inside Suspense. */}
        <Suspense>
          <Shell>{children}</Shell>
        </Suspense>
      </body>
    </html>
  );
}
