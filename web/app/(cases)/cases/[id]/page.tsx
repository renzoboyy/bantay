"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { AccountDetail, age, api, at, Case, Entry, peso, RULE_LABELS, scorePct, Summary, when } from "@/lib/api";
import { useApi, useTitle } from "@/lib/hooks";
import History from "../../../history";
import Sash from "../../../sash";
import { useAnalyst } from "../../../shell";
import { useQueue } from "../../layout";

const PAST_TENSE: Record<string, string> = {
  open: "Held and opened",
  hold: "Kept on hold",
  escalate: "Escalated",
  release: "Released",
  reject: "Rejected",
};

/** When money last entered or left an account, from the ledger entries themselves. */
const moved = (entries: Entry[] | undefined, match: (e: Entry) => boolean) => {
  const last = entries?.filter(match).at(-1);
  return last && at(last.created_at);
};

export default function CasePage() {
  const { id } = useParams<{ id: string }>();
  // A new case gets a new component, so a half-written note never follows the analyst to another case.
  return <CaseView key={id} id={id} />;
}

function CaseView({ id }: { id: string }) {
  const analyst = useAnalyst(); // the API decides who acts from the token; this only shapes the buttons
  const queue = useQueue();
  const loaded = useApi<Case>(`/cases/${id}`);
  const [updated, setUpdated] = useState<Case | null>(null);
  const found = updated ?? loaded.data;
  const sender = useApi<AccountDetail>(found ? `/accounts/${found.sender_id}` : null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const headRef = useRef<HTMLHeadingElement>(null);
  const noteRef = useRef<HTMLTextAreaElement>(null);
  useTitle(`Case ${id}`);

  // Loaded separately and after every action, so a slow or failed summary never blocks the case itself.
  const lastEvent = found?.events?.length;
  useEffect(() => {
    if (lastEvent === undefined) return;
    api<Summary>(`/cases/${id}/summary`).then(setSummary).catch(() => setSummary(null));
  }, [id, lastEvent]);

  async function act(action: string) {
    if (!note.trim()) {
      setError("Write a note first. It explains the decision in the audit log.");
      noteRef.current?.focus();
      return;
    }
    setBusy(true);
    setError("");
    try {
      setUpdated(await api<Case>(`/cases/${id}/actions`, { method: "POST", body: JSON.stringify({ action, note }) }));
      setNote("");
      setSaved(action === "hold");
      // The pressed button is about to disappear, and on a phone the window it moves is above the fold.
      if (action !== "hold") headRef.current?.focus();
      queue.reload();
      sender.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!found)
    return loaded.error ? (
      <p className="error" role="alert">
        {loaded.error} <Link href="/cases">Back to the queue</Link>
      </p>
    ) : (
      <p className="hint">Loading case {id}…</p>
    );

  const closed = found.status === "released" || found.status === "rejected";
  const escalated = found.status === "escalated";
  const escalatedByMe = escalated && found.events?.findLast((e) => e.action === "escalate")?.analyst === analyst?.name;
  // Mirrors the API's rules so the page does not offer what will be refused. The API still enforces them.
  const blocked = !escalated ? "" : analyst?.role !== "senior" ? "This case is escalated, so only a senior can release or reject it." : escalatedByMe ? "You escalated this case, so another senior has to decide it." : "";
  const next = queue.status === "open" || queue.status === "escalated" ? queue.cases?.find((c) => c.id !== found.id) : undefined;

  const left = moved(found.entries, (e) => e.account_id === found.sender_id && e.amount_centavos < 0);
  const back = moved(found.entries, (e) => e.account_id === found.sender_id && e.amount_centavos > 0);
  const out = moved(found.entries, (e) => e.kind === "suspense" && e.amount_centavos < 0);
  const arrived = moved(found.entries, (e) => e.account_id === found.receiver_id);

  return (
    <>
      <Link className="back" href="/cases">
        Back to the queue
      </Link>
      <header className="case-head">
        <h1 ref={headRef} tabIndex={-1}>
          {peso(found.amount_centavos)}
        </h1>
        <p aria-live="polite">
          Case {found.id}, {found.status}. {closed ? `Decided ${at(found.updated_at)}.` : `Held for ${age(found.created_at)}.`}
        </p>
      </header>

      <Sash
        status={found.transfer_status}
        amount={found.amount_centavos}
        sender={{ id: found.sender_id, name: found.sender, institution: found.sender_institution, note: back ? `Returned ${back}` : `Left ${left}` }}
        suspense={out ? `Left ${out}` : "Waiting for a decision"}
        receiver={{ id: found.receiver_id, name: found.receiver, institution: found.receiver_institution, note: arrived ? `Arrived ${arrived}` : "Nothing received" }}
      />

      <section className="why">
        <h2>Why it was held</h2>
        <ul className="reasons">
          {found.flags.map((f) => (
            <li key={f.rule}>
              <strong>{RULE_LABELS[f.rule] ?? f.rule}.</strong> {f.reason}
            </li>
          ))}
        </ul>
      </section>

      <div className="case-body">
        <aside className="decide">
          {closed ? (
            <>
              <h2>{found.status === "released" ? "Released" : "Rejected"}</h2>
              <p>{found.status === "released" ? `${found.receiver} has the money.` : `${found.sender} has the money back.`} This case is closed and cannot be changed.</p>
              {next && (
                <Link className="button primary" href={`/cases/${next.id}`}>
                  Open the next case
                </Link>
              )}
            </>
          ) : (
            <>
              <h2>Decide</h2>
              <label htmlFor="note">Note, saved to the audit log</label>
              <textarea id="note" ref={noteRef} rows={4} maxLength={2000} value={note} onChange={(e) => { setNote(e.target.value); setSaved(false); }} placeholder="What you checked, and why" aria-describedby={error ? "act-error" : undefined} />
              {error && (
                <p id="act-error" className="error" role="alert">
                  {error}
                </p>
              )}
              <p role="status" className="hint">
                {saved && "Note saved to the audit log."}
              </p>
              {blocked ? (
                <p className="hint">{blocked}</p>
              ) : (
                <>
                  <button className="primary" disabled={busy} onClick={() => act("release")}>
                    Release to {found.receiver}
                  </button>
                  <button className="return" disabled={busy} onClick={() => act("reject")}>
                    Reject, return to {found.sender}
                  </button>
                </>
              )}
              {!escalated && (
                <button disabled={busy} onClick={() => act("escalate")}>
                  Escalate to a senior
                </button>
              )}
              <button disabled={busy} onClick={() => act("hold")}>
                Keep on hold, add note
              </button>
            </>
          )}
        </aside>

        <div className="evidence">
          <section>
            <h2>{found.sender}, recent transfers</h2>
            {sender.error && <p className="error">{sender.error}</p>}
            {sender.data && (
              <>
                <History transfers={sender.data.transfers.slice(0, 8)} accountId={found.sender_id} label={`${found.sender}, recent transfers`} />
                <p className="more">
                  <Link href={`/accounts/${found.sender_id}`}>Whole account</Link>
                  Balance {peso(sender.data.balance_centavos)}, opened {at(sender.data.created_at)}
                </p>
              </>
            )}
          </section>

          <section>
            <h2>Fraud score</h2>
            {found.score === null ? (
              <p>This transfer was not scored.</p>
            ) : (
              <>
                <p>
                  <strong>{scorePct(found.score)}</strong>
                  {found.factors?.length ? `, mostly for: ${found.factors.map((f) => f.text).join("; ")}.` : "."}
                </p>
                <p className="hint">The score only ranks cases. It did not hold this transfer and cannot decide it. Model {found.model_version}.</p>
              </>
            )}
          </section>

          {summary && (
            <section>
              <h2>Summary</h2>
              <p>{summary.text}</p>
              {summary.source === "model" && <p className="hint">Drafted by a language model from the facts on this page. Check it against them before relying on it.</p>}
            </section>
          )}

          <section>
            <h2>Ledger entries</h2>
            <div className="table-wrap" role="region" aria-label="Ledger entries" tabIndex={0}>
              <table>
                <thead>
                  <tr>
                    <th>When</th>
                    <th>Account</th>
                    <th className="num">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {found.entries?.map((e) => (
                    <tr key={e.id}>
                      <td>{when(e.created_at)}</td>
                      <td>{e.kind === "suspense" ? "Suspense" : e.holder_name}</td>
                      <td className="num">
                        {e.amount_centavos < 0 ? "−" : "+"}
                        {peso(Math.abs(e.amount_centavos))}
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr>
                    <td colSpan={2}>Sum</td>
                    <td className="num">{peso(found.entries?.reduce((sum, e) => sum + e.amount_centavos, 0) ?? 0)}</td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </section>

          <section>
            <h2>Audit log</h2>
            <ol className="log">
              {found.events?.map((e, i) => (
                <li key={i}>
                  <p>
                    <strong>{PAST_TENSE[e.action] ?? e.action}</strong> by {e.analyst ?? "Bantay"}, <time dateTime={e.created_at}>{at(e.created_at)}</time>
                  </p>
                  <p>{e.note}</p>
                </li>
              ))}
            </ol>
          </section>
        </div>
      </div>
    </>
  );
}
