"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import { Analyst, api, getToken, setToken, SIGNED_OUT, signOut } from "@/lib/api";

const AnalystContext = createContext<Analyst | null>(null);

/** The signed-in analyst. Pages only render once someone is signed in. */
export const useAnalyst = () => useContext(AnalystContext);

const NAV = [
  { href: "/", label: "Cases", also: "/cases" },
  { href: "/transfers", label: "Transfers" },
  { href: "/accounts", label: "Accounts" },
  { href: "/dashboard", label: "Patterns", seniorOnly: true },
  { href: "/send", label: "Send money" },
];

export default function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [analyst, setAnalyst] = useState<Analyst | null>(null);
  const [checking, setChecking] = useState(true);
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
        .catch((e) => setError(e.message))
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
      setError((err as Error).message);
    }
  }

  // The demo is public: no sign-in, and none of the analyst's menu.
  if (pathname === "/demo") return children;

  if (checking) return <main className="entry" aria-busy="true" />;

  if (!analyst)
    return (
      <main className="entry">
        <form onSubmit={signIn}>
          <h1>Bantay</h1>
          <p>Fraud monitoring for a simulated instant-transfer system.</p>
          <label htmlFor="token">Analyst token</label>
          <input
            id="token"
            type="password"
            required
            autoComplete="off"
            value={token}
            onChange={(e) => setDraft(e.target.value)}
            aria-describedby="token-hint"
          />
          <button className="primary">Sign in</button>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <p id="token-hint" className="hint">
            The demo tokens are listed in the README. They are public because everyone and every peso here is invented.
          </p>
          <p>
            No token? <Link href="/demo">Try the one-minute demo</Link>.
          </p>
        </form>
      </main>
    );

  const isCurrent = (item: (typeof NAV)[number]) =>
    pathname === item.href || (item.href !== "/" && pathname.startsWith(item.href + "/")) || (!!item.also && pathname.startsWith(item.also));

  return (
    <AnalystContext.Provider value={analyst}>
      <a className="skip" href="#content">
        Skip to content
      </a>
      <div className="app">
        <header className="rail">
          <Link href="/" className="brand">
            Bantay
          </Link>
          <nav aria-label="Main">
            {NAV.filter((item) => !item.seniorOnly || analyst.role === "senior").map((item) => (
              <Link key={item.href} href={item.href} aria-current={isCurrent(item) ? "page" : undefined}>
                {item.label}
              </Link>
            ))}
          </nav>
          <p className="notice">Synthetic data. No real money or people.</p>
          <div className="who">
            <span>{analyst.name}</span>
            <button onClick={signOut}>Sign out</button>
          </div>
        </header>
        <div id="content" className="content" tabIndex={-1}>
          {children}
        </div>
      </div>
    </AnalystContext.Provider>
  );
}
