"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import { Analyst, api, getToken, setToken, SIGNED_OUT, signOut } from "@/lib/api";

const AnalystContext = createContext<Analyst | null>(null);

/** The signed-in analyst. Pages only render once someone is signed in. */
export const useAnalyst = () => useContext(AnalystContext);

const NAV = [
  { href: "/", label: "Case queue" },
  { href: "/send", label: "Send money" },
];

export default function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [analyst, setAnalyst] = useState<Analyst | null>(null);
  const [checking, setChecking] = useState(true);
  const [offline, setOffline] = useState(false);
  const [token, setDraft] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const out = () => setAnalyst(null);
    window.addEventListener(SIGNED_OUT, out);
    if (!getToken()) {
      setChecking(false);
    } else {
      // A 401 here clears the stored token itself (see api()).
      api<Analyst>("/me")
        .then(setAnalyst)
        .catch(() => {})
        .finally(() => setChecking(false));
    }
    return () => window.removeEventListener(SIGNED_OUT, out);
  }, []);

  async function signIn(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setToken(token.trim());
    try {
      setAnalyst(await api<Analyst>("/me"));
      setDraft("");
    } catch (err) {
      // A refused token is already cleared by api(); anything else is the API being unreachable.
      setError((err as Error).message);
      if (err instanceof TypeError) setOffline(true);
    }
  }

  return (
    <AnalystContext.Provider value={analyst}>
      <header className="topbar">
        <Link href="/" className="brand">
          Bantay
        </Link>
        {analyst && (
          <>
            <nav>
              {[...NAV, ...(analyst.role === "senior" ? [{ href: "/dashboard", label: "Dashboard" }] : [])].map((item) => (
                <Link key={item.href} href={item.href} aria-current={pathname === item.href ? "page" : undefined}>
                  {item.label}
                </Link>
              ))}
            </nav>
            <div className="acting">
              Signed in as {analyst.name}
              <button onClick={signOut}>Sign out</button>
            </div>
          </>
        )}
      </header>
      <p className="notice">Synthetic data only. No real money, accounts or people.</p>
      <main>
        {offline ? (
          <p className="error" role="alert">
            Cannot reach the Bantay API. Start it, then reload this page.
          </p>
        ) : checking ? (
          <p className="empty">Loading…</p>
        ) : analyst ? (
          children
        ) : (
          <form className="card" onSubmit={signIn}>
            <h1>Sign in</h1>
            <label htmlFor="token">Analyst token</label>
            <input id="token" type="password" required autoComplete="off" value={token} onChange={(e) => setDraft(e.target.value)} />
            <p className="hint">The demo tokens are public on purpose, because the data is synthetic. They are listed in the README.</p>
            <div className="actions">
              <button className="release">Sign in</button>
            </div>
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
          </form>
        )}
      </main>
    </AnalystContext.Provider>
  );
}
