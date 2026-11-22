"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, Case, peso, RULE_LABELS, scorePct, Summary, when } from "@/lib/api";
import { useAnalyst } from "../../shell";

const ACTIONS = [
  { action: "release", label: "Release", hint: "Deliver the money to the receiver." },
  { action: "reject", label: "Reject", hint: "Return the money to the sender." },
  { action: "escalate", label: "Escalate", hint: "Hand the decision to a senior analyst." },
  { action: "hold", label: "Keep on hold", hint: "Add a note and leave the case as it is." },
] as const;

const PAST_TENSE: Record<string, string> = {
  open: "Opened",
  hold: "Kept on hold",
  escalate: "Escalated",
  release: "Released",
  reject: "Rejected",
};

export default function CasePage() {
  const { id } = useParams<{ id: string }>();
  const analyst = useAnalyst(); // the API decides who acts from the token; this only shapes the buttons
  const [found, setFound] = useState<Case | null>(null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Case>(`/cases/${id}`).then(setFound).catch((e) => setError(e.message));
  }, [id]);

  // Loaded separately and after every action, so a slow or failed summary never blocks the case itself.
  const lastEvent = found?.events?.length;
  useEffect(() => {
    if (lastEvent === undefined) return;
    api<Summary>(`/cases/${id}/summary`).then(setSummary).catch(() => setSummary(null));
  }, [id, lastEvent]);

  async function act(action: string) {
    setBusy(true);
    setError("");
    try {
      setFound(
        await api<Case>(`/cases/${id}/actions`, {
          method: "POST",
          body: JSON.stringify({ action, note }),
        }),
      );
      setNote("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!found) return error ? <p className="error" role="alert">{error}</p> : <p className="empty">Loading…</p>;

  const closed = found.status === "released" || found.status === "rejected";
  // Mirrors the API's rule so the buttons do not offer what will be refused. The API still enforces it.
  const seniorOnly = found.status === "escalated" && analyst?.role !== "senior";

  return (
    <>
      <p>
        <Link href="/">← Case queue</Link>
      </p>
      <h1>
        Case #{found.id} <span className={`status ${found.status}`}>{found.status}</span>
      </h1>

      <section className="card">
        <dl className="facts">
          <div>
            <dt>From</dt>
            <dd>
              {found.sender}
              <small>{found.sender_institution}</small>
            </dd>
          </div>
          <div>
            <dt>To</dt>
            <dd>
              {found.receiver}
              <small>{found.receiver_institution}</small>
            </dd>
          </div>
          <div>
            <dt>Amount</dt>
            <dd className="amount">{peso(found.amount_centavos)}</dd>
          </div>
          <div>
            <dt>Money is now</dt>
            <dd>
              {found.transfer_status === "held" && "In suspense"}
              {found.transfer_status === "completed" && "With the receiver"}
              {found.transfer_status === "rejected" && "Back with the sender"}
            </dd>
          </div>
        </dl>
      </section>

      {summary && (
        <>
          <h2>Summary</h2>
          <p>{summary.text}</p>
          {summary.source === "model" && <p className="hint">Drafted by a language model from the facts on this page. Check it against them before relying on it.</p>}
        </>
      )}

      <h2>Why it was held</h2>
      <ul className="reasons">
        {found.flags.map((f) => (
          <li key={f.rule}>
            <span className="chip">{RULE_LABELS[f.rule] ?? f.rule}</span> {f.reason}
          </li>
        ))}
      </ul>

      <h2>Fraud score</h2>
      {found.score === null ? (
        <p className="hint">Not scored.</p>
      ) : (
        <>
          <p>
            <strong>{scorePct(found.score)}</strong>
            {found.factors && found.factors.length > 0 ? ", mostly because of:" : "."}
          </p>
          <ul className="reasons">
            {found.factors?.map((f) => (
              <li key={f.feature}>{f.text}</li>
            ))}
          </ul>
          <p className="hint">Shadow mode ({found.model_version}): the score ranks cases but never holds or decides one.</p>
        </>
      )}

      {!closed && (
        <>
          <h2>Decide</h2>
          <section className="card">
            <label htmlFor="note">Note (required, saved to the audit log)</label>
            <textarea id="note" rows={3} value={note} onChange={(e) => setNote(e.target.value)} placeholder="What did you check, and why this decision?" />
            <div className="actions">
              {ACTIONS.map((a) => {
                const blocked =
                  (seniorOnly && (a.action === "release" || a.action === "reject")) ||
                  (found.status === "escalated" && a.action === "escalate");
                return (
                  <button key={a.action} className={a.action} title={a.hint} disabled={busy || !note.trim() || blocked} onClick={() => act(a.action)}>
                    {a.label}
                  </button>
                );
              })}
            </div>
            {seniorOnly && <p className="hint">This case is escalated. Only a senior analyst can release or reject it.</p>}
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
          </section>
        </>
      )}

      <h2>Audit log</h2>
      <ol className="log">
        {found.events?.map((e, i) => (
          <li key={i}>
            <strong>{PAST_TENSE[e.action] ?? e.action}</strong> by {e.analyst ?? "Bantay (automatic)"}
            <time dateTime={e.created_at}>{when(e.created_at)}</time>
            <p>{e.note}</p>
          </li>
        ))}
      </ol>
    </>
  );
}
