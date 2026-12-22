"use client";

import Link from "next/link";
import { useState } from "react";
import { Account, peso } from "@/lib/api";
import { useApi, useTitle } from "@/lib/hooks";

export default function AccountsPage() {
  useTitle("Accounts");
  const { data, error } = useApi<Account[]>("/accounts");
  const [text, setText] = useState("");
  const wanted = text.trim().toLowerCase();
  const shown = data?.filter((a) => `${a.holder_name} ${a.institution}`.toLowerCase().includes(wanted));

  return (
    <main className="page narrow">
      <h1>Accounts</h1>
      <div className="filters">
        <label className="wide">
          Find an account
          <input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="Name or institution" />
        </label>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!data && !error && <p className="hint">Loading accounts…</p>}
      {shown?.length === 0 && <p className="hint">No account matches &ldquo;{text}&rdquo;.</p>}
      {shown && shown.length > 0 && (
        <div className="table-wrap" role="region" aria-label="Accounts" tabIndex={0}>
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Institution</th>
                <th className="num">Balance</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((a) => (
                <tr key={a.id}>
                  <td>
                    <Link href={`/accounts/${a.id}`}>{a.holder_name}</Link>
                  </td>
                  <td>{a.institution}</td>
                  <td className="num">{peso(a.balance_centavos)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
