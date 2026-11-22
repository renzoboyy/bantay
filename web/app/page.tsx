"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { age, api, Case, CaseStatus, peso, RULE_LABELS, scorePct, when } from "@/lib/api";

const TABS: { status: CaseStatus; label: string }[] = [
  { status: "open", label: "Open" },
  { status: "escalated", label: "Escalated" },
  { status: "released", label: "Released" },
  { status: "rejected", label: "Rejected" },
];

export default function CaseQueue() {
  const [status, setStatus] = useState<CaseStatus>("open");
  const [cases, setCases] = useState<Case[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setCases(null);
    setError("");
    api<Case[]>(`/cases?status=${status}`).then(setCases).catch((e) => setError(e.message));
  }, [status]);

  const [byScore, setByScore] = useState(false);
  const unresolved = status === "open" || status === "escalated";
  // Oldest first by default (from the API). The score can reorder the queue but never decides a case.
  const shown = byScore && cases ? [...cases].sort((a, b) => (b.score ?? -1) - (a.score ?? -1)) : cases;

  return (
    <>
      <h1>Case queue</h1>
      <p className="lede">Transfers held by the fraud rules. The money waits in suspense until an analyst decides.</p>

      <div className="tabs" role="tablist" aria-label="Case status">
        {TABS.map((tab) => (
          <button key={tab.status} role="tab" aria-selected={status === tab.status} onClick={() => setStatus(tab.status)}>
            {tab.label}
          </button>
        ))}
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {cases?.length === 0 && <p className="empty">No {status} cases.</p>}
      {shown && shown.length > 0 && (
        <label className="hint toggle">
          <input type="checkbox" checked={byScore} onChange={(e) => setByScore(e.target.checked)} /> Highest fraud score first
        </label>
      )}
      {shown && shown.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Case</th>
                <th>From</th>
                <th>To</th>
                <th className="num">Amount</th>
                <th>Why it was held</th>
                <th className="num">Score</th>
                <th>Opened</th>
                {unresolved && <th>Held</th>}
              </tr>
            </thead>
            <tbody>
              {shown.map((c) => (
                <tr key={c.id}>
                  <td>
                    <Link href={`/cases/${c.id}`}>#{c.id}</Link>
                  </td>
                  <td>
                    {c.sender}
                    <small>{c.sender_institution}</small>
                  </td>
                  <td>
                    {c.receiver}
                    <small>{c.receiver_institution}</small>
                  </td>
                  <td className="num">{peso(c.amount_centavos)}</td>
                  <td>
                    {c.flags.map((f) => (
                      <span key={f.rule} className="chip" title={f.reason}>
                        {RULE_LABELS[f.rule] ?? f.rule}
                      </span>
                    ))}
                  </td>
                  <td className="num">{scorePct(c.score)}</td>
                  <td>{when(c.created_at)}</td>
                  {unresolved && <td>{age(c.created_at)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
