"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { peso, scorePct, toCentavos, TransferPage, when } from "@/lib/api";
import { useApi, useTitle } from "@/lib/hooks";

const STATUS = { completed: "Completed", held: "Held", rejected: "Returned", refused: "Refused" };

export default function TransfersPage() {
  // The search lives in the address, so Back, reload and a shared link all keep it.
  const search = useSearchParams().toString();
  return <Transfers key={search} search={search} />;
}

function Transfers({ search }: { search: string }) {
  useTitle("Transfers");
  const router = useRouter();
  const params = new URLSearchParams(search);
  const page = Number(params.get("page") ?? 1);
  const { data, error } = useApi<TransferPage>(`/transfers?${search}`);
  const [problem, setProblem] = useState("");
  const pesos = (name: string) => (params.has(name) ? peso(Number(params.get(name))).slice(1) : "");

  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const next = new URLSearchParams();
    for (const name of ["name", "status", "since", "until"]) {
      const value = String(form.get(name)).trim();
      if (value) next.set(name, value);
    }
    for (const name of ["min_centavos", "max_centavos"]) {
      const text = String(form.get(name)).trim();
      if (!text) continue;
      const centavos = toCentavos(text);
      if (centavos === null) return setProblem(`"${text}" is not an amount. Enter pesos, for example 5000 or 1,250.50.`);
      next.set(name, String(centavos));
    }
    setProblem("");
    router.push(`/transfers?${next}`);
  }

  const turn = (to: number) => {
    const next = new URLSearchParams(search);
    next.set("page", String(to));
    return `/transfers?${next}`;
  };

  return (
    <main className="page">
      <h1>Transfers</h1>
      <form className="filters" onSubmit={submit}>
        <label className="wide">
          Person
          <input name="name" type="search" defaultValue={params.get("name") ?? ""} placeholder="Sender or receiver" />
        </label>
        <label>
          Status
          <select name="status" defaultValue={params.get("status") ?? ""}>
            <option value="">Any</option>
            {Object.entries(STATUS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          At least ₱
          <input name="min_centavos" inputMode="decimal" defaultValue={pesos("min_centavos")} />
        </label>
        <label>
          At most ₱
          <input name="max_centavos" inputMode="decimal" defaultValue={pesos("max_centavos")} />
        </label>
        <label>
          First day
          <input name="since" type="date" defaultValue={params.get("since") ?? ""} />
        </label>
        <label>
          Last day
          <input name="until" type="date" defaultValue={params.get("until") ?? ""} />
        </label>
        <button className="primary">Search</button>
        {search && <Link href="/transfers">Clear</Link>}
      </form>
      {(problem || error) && (
        <p className="error" role="alert">
          {problem || error}
        </p>
      )}
      {!data && !error && <p className="hint">Searching…</p>}
      {data?.transfers.length === 0 && <p className="hint">No transfers match. Widen the dates or amounts, or clear the search.</p>}
      {data && data.transfers.length > 0 && (
        <div className="table-wrap" role="region" aria-label="Transfers" tabIndex={0}>
          <table>
            <thead>
              <tr>
                <th>When</th>
                <th>From</th>
                <th>To</th>
                <th>Status</th>
                <th className="num spare">Score</th>
                <th className="num">Amount</th>
              </tr>
            </thead>
            <tbody>
              {data.transfers.map((t) => (
                <tr key={t.id}>
                  <td>{when(t.created_at)}</td>
                  <td>
                    <Link href={`/accounts/${t.sender_id}`}>{t.sender}</Link>
                    <small className="spare">{t.sender_institution}</small>
                  </td>
                  <td>
                    <Link href={`/accounts/${t.receiver_id}`}>{t.receiver}</Link>
                    <small className="spare">{t.receiver_institution}</small>
                  </td>
                  <td>
                    <span className={`status ${t.status}`}>{STATUS[t.status]}</span>
                    {t.case_id && (
                      <small>
                        <Link href={`/cases/${t.case_id}`}>Case {t.case_id}</Link>
                      </small>
                    )}
                  </td>
                  <td className="num spare">{scorePct(t.score)}</td>
                  <td className="num">{peso(t.amount_centavos)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && (page > 1 || data.has_more) && (
        <nav className="pages" aria-label="Pages of transfers">
          {page > 1 && <Link href={turn(page - 1)}>Newer</Link>}
          <span>Page {page}</span>
          {data.has_more && <Link href={turn(page + 1)}>Older</Link>}
        </nav>
      )}
    </main>
  );
}
