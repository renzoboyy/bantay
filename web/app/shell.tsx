"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import { Analyst, api } from "@/lib/api";

const AnalystContext = createContext<Analyst | null>(null);

/** The analyst the page is acting as, or null until one is picked. */
export const useAnalyst = () => useContext(AnalystContext);

const NAV = [
  { href: "/", label: "Case queue" },
  { href: "/send", label: "Send money" },
];

export default function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [analysts, setAnalysts] = useState<Analyst[]>([]);
  const [analystId, setAnalystId] = useState<number | null>(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    api<Analyst[]>("/analysts")
      .then((list) => {
        setAnalysts(list);
        // Remember the choice per browser; fall back to the first analyst.
        const saved = Number(window.localStorage.getItem("bantay.analyst"));
        setAnalystId(list.some((a) => a.id === saved) ? saved : (list[0]?.id ?? null));
      })
      .catch(() => setOffline(true));
  }, []);

  function pick(id: number) {
    setAnalystId(id);
    window.localStorage.setItem("bantay.analyst", String(id));
  }

  return (
    <AnalystContext.Provider value={analysts.find((a) => a.id === analystId) ?? null}>
      <header className="topbar">
        <Link href="/" className="brand">
          Bantay
        </Link>
        <nav>
          {NAV.map((item) => (
            <Link key={item.href} href={item.href} aria-current={pathname === item.href ? "page" : undefined}>
              {item.label}
            </Link>
          ))}
        </nav>
        <label className="acting">
          Acting as
          <select value={analystId ?? ""} onChange={(e) => pick(Number(e.target.value))} disabled={analysts.length === 0}>
            {analysts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
      </header>
      <p className="notice">Synthetic data only. No real money, accounts or people.</p>
      <main>
        {offline ? (
          <p className="error" role="alert">
            Cannot reach the Bantay API. Start it, then reload this page.
          </p>
        ) : (
          children
        )}
      </main>
    </AnalystContext.Provider>
  );
}
