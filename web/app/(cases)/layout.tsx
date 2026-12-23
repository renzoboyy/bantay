"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useState } from "react";
import { age, Case, CaseStatus, peso, RULE_LABELS, scorePct, when } from "@/lib/api";
import { useApi } from "@/lib/hooks";

const STATUSES: { status: CaseStatus; label: string }[] = [
  { status: "open", label: "Open" },
  { status: "escalated", label: "Escalated" },
  { status: "released", label: "Released" },
  { status: "rejected", label: "Rejected" },
];

type Queue = { status: CaseStatus; cases?: Case[]; reload: () => void };
const QueueContext = createContext<Queue>({ status: "open", reload: () => {} });

/** The list beside the case, so the case page can refresh it and offer the next one. */
export const useQueue = () => useContext(QueueContext);

export default function CasesLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [status, setStatus] = useState<CaseStatus>("open");
  const [byScore, setByScore] = useState(false);
  const { data, error, reload } = useApi<Case[]>(`/cases?status=${status}`);
  const waiting = status === "open" || status === "escalated";
  // Oldest first by default (from the API). The score can reorder the queue but never decides a case.
  const cases = byScore && data ? [...data].sort((a, b) => (b.score ?? -1) - (a.score ?? -1)) : data;

  return (
    <QueueContext.Provider value={{ status, cases, reload }}>
      <div className={pathname === "/cases" ? "cases at-queue" : "cases"}>
        <section className="queue" aria-label="Case queue">
          <div className="switch" role="group" aria-label="Show cases that are">
            {STATUSES.map((s) => (
              <button key={s.status} aria-pressed={status === s.status} onClick={() => setStatus(s.status)}>
                {s.label}
              </button>
            ))}
          </div>
          <label className="order">
            Order
            <select value={byScore ? "score" : "time"} onChange={(e) => setByScore(e.target.value === "score")}>
              <option value="time">{waiting ? "Longest wait first" : "Latest decision first"}</option>
              <option value="score">Highest fraud score first</option>
            </select>
          </label>
          {error && (
            <p className="error" role="alert">
              {error} <button onClick={reload}>Try again</button>
            </p>
          )}
          {!cases && !error && <p className="hint">Loading cases…</p>}
          {cases?.length === 0 && <p className="hint">{status === "open" ? "No open cases. Nothing is waiting for a first look." : `No ${status} cases.`}</p>}
          <ul>
            {cases?.map((c) => (
              <li key={c.id}>
                <Link href={`/cases/${c.id}`} aria-current={pathname === `/cases/${c.id}` ? "page" : undefined}>
                  <strong>
                    {c.sender} to {c.receiver}
                  </strong>
                  <strong className="num">{peso(c.amount_centavos)}</strong>
                  <span>{c.flags.map((f) => RULE_LABELS[f.rule] ?? f.rule).join(", ")}</span>
                  <span className="num">{byScore ? `score ${scorePct(c.score)}` : waiting ? age(c.created_at) : when(c.updated_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
        <main className="case">{children}</main>
      </div>
    </QueueContext.Provider>
  );
}
