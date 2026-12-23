"use client";

import { useEffect, useRef, useState } from "react";
import { api, API_URL, at, peso, Unreachable, Visit } from "@/lib/api";
import { useTitle } from "@/lib/hooks";
import Sash from "../sash";

const REPO = "https://github.com/renzoboyy/bantay";
const AMOUNT = "₱48,000.00"; // the text is on screen before the API has answered; app/demo.py has the real one
const WAIT_MS = 75_000; // a sleeping free server can take a minute to wake

/** A scam text, the transfer it asks for, and the analyst who gets to decide. All of it on the real ledger. */
export default function Demo() {
  useTitle("Try it");
  const [visit, setVisit] = useState<Visit | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<{ text: string; offline: boolean } | null>(null);
  // On a phone only one side fits, so the visitor changes sides. A wide screen shows both and ignores this.
  const [side, setSide] = useState<"phone" | "analyst">("phone");
  const top = useRef<HTMLHeadingElement>(null);
  const desk = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);

  const found = visit?.case ?? null;
  const step = !visit ? "text" : !found ? "wallet" : found.transfer_status;

  // Wakes a sleeping server while the visitor reads the text. The answer does not matter.
  useEffect(() => {
    fetch(`${API_URL}/health`).catch(() => {});
  }, []);

  // The button that was pressed is gone, so focus goes to what replaced it.
  useEffect(() => {
    if (moved.current) (side === "analyst" ? desk : top).current?.focus();
  }, [step, side]);

  async function go(path: string, body?: object) {
    setBusy(true);
    setProblem(null);
    try {
      const next = await api<Visit>(path, { method: "POST", body: JSON.stringify(body ?? {}), signal: AbortSignal.timeout(WAIT_MS) });
      moved.current = true;
      setVisit(next);
      setSide("phone");
    } catch (e) {
      setProblem({ text: (e as Error).message, offline: e instanceof Unreachable });
    } finally {
      setBusy(false);
    }
  }

  function again() {
    moved.current = true;
    setVisit(null);
    setProblem(null);
    setSide("phone");
  }

  const trouble = problem && (
    <div className="trouble" role="alert">
      <p>
        <strong>{problem.offline ? "The demo server is not answering." : problem.text}</strong>
        {problem.offline && " Try again, or watch what happens instead."}
      </p>
      {problem.offline && <video src="/bantay.mp4" controls playsInline preload="none" aria-label="A 28-second silent film of Bantay holding a transfer" />}
    </div>
  );

  return (
    <div className={`demo ${side}-side`}>
      <header>
        <strong>Bantay</strong>
        <p>Simulation. No real money, banks or people.</p>
      </header>

      <main>
        <section className="phone" aria-label="The customer's phone">
          {step === "text" && (
            <>
              <h1 ref={top} tabIndex={-1}>
                You just got this text.
              </h1>
              <div className="sms">
                <small>Account Security, now</small>
                <p>ALERT: Your Alon Wallet will be LOCKED today. To keep your money safe, move {AMOUNT} to our secure account now:</p>
                <p>Rolly C., Bituin Pay</p>
              </div>
              <p>It is a scam. Fall for it anyway and see what happens to the money.</p>
              <button className="primary" disabled={busy} onClick={() => go("/demo")}>
                {busy ? "Opening…" : "Open Alon Wallet"}
              </button>
            </>
          )}

          {visit && (
            <p className="balance">
              Alon Wallet balance
              <strong className="amount">{peso(visit.balance_centavos)}</strong>
            </p>
          )}

          {step === "wallet" && visit && (
            <>
              <h1 ref={top} tabIndex={-1}>
                Send money
              </h1>
              <dl>
                <dt>To</dt>
                <dd>Rolly C., Bituin Pay</dd>
                <dt>Amount</dt>
                <dd>{peso(visit.amount_centavos)}</dd>
              </dl>
              <button className="primary" disabled={busy} onClick={() => go(`/demo/${visit.id}/send`)}>
                {busy ? "Sending…" : `Send ${peso(visit.amount_centavos)}`}
              </button>
            </>
          )}

          {found && step === "held" && (
            <>
              <h1 ref={top} tabIndex={-1}>
                We are holding this transfer
              </h1>
              <p>Someone is checking it first. Your {peso(found.amount_centavos)} has not reached Rolly C.</p>
              <button className="primary switch" onClick={() => setSide("analyst")}>
                Now be the analyst
              </button>
            </>
          )}

          {found && step === "rejected" && (
            <>
              <h1 ref={top} tabIndex={-1}>
                {peso(found.amount_centavos)} returned to you
              </h1>
              <p>We stopped this transfer because it looked like a scam. Rolly C. received nothing.</p>
            </>
          )}

          {found && step === "completed" && (
            <>
              <h1 ref={top} tabIndex={-1}>
                {peso(found.amount_centavos)} sent to Rolly C.
              </h1>
              <p>It is gone. An instant transfer cannot be taken back once it is delivered.</p>
            </>
          )}

          {found && step !== "held" && (
            <>
              <button className="primary switch" onClick={() => setSide("analyst")}>
                See what the ledger recorded
              </button>
              <button onClick={again}>Try again</button>
            </>
          )}
          {trouble}
        </section>

        <section className="desk" aria-label="The analyst's screen">
          {!found ? (
            <div className="intro">
              <h2>What stops the money after you have fallen for it?</h2>
              <p>The phone is yours. This side belongs to the fraud analyst, and it stays empty until something looks wrong.</p>
            </div>
          ) : (
            <>
              <button className="switch back" onClick={() => setSide("phone")}>
                Back to the phone
              </button>
              <h2 ref={desk} tabIndex={-1}>{step === "held" ? `Case ${found.id}: you decide` : `Case ${found.id}: ${found.status}`}</h2>
              <Sash
                status={found.transfer_status}
                amount={found.amount_centavos}
                sender={{
                  name: found.sender,
                  institution: found.sender_institution,
                  note: step === "rejected" ? `Returned ${at(found.updated_at)}` : `Left ${at(found.created_at)}`,
                }}
                suspense={step === "held" ? "Waiting for you" : `Left ${at(found.updated_at)}`}
                receiver={{
                  name: found.receiver,
                  institution: found.receiver_institution,
                  note: step === "completed" ? `Received ${at(found.updated_at)}` : "Nothing received",
                }}
              />
              <h3>Why it was held</h3>
              <ul className="reasons">
                {found.flags.map((f) => (
                  <li key={f.rule}>{f.reason}</li>
                ))}
              </ul>
              {step === "held" ? (
                <>
                  <h3>What the sender says</h3>
                  <p>You call {found.sender} They say a text message told them to move the money.</p>
                  <div className="choices">
                    <button className="return" disabled={busy} onClick={() => go(`/demo/${visit!.id}/decide`, { action: "reject" })}>
                      Reject, return to {found.sender}
                    </button>
                    <button disabled={busy} onClick={() => go(`/demo/${visit!.id}/decide`, { action: "release" })}>
                      Release to {found.receiver}
                    </button>
                  </div>
                  <p className="hint">Whatever you choose goes in an audit log that cannot be edited.</p>
                </>
              ) : (
                <>
                  <h3>What the ledger recorded</h3>
                  <table>
                    <thead>
                      <tr>
                        <th>Account</th>
                        <th className="num">Amount</th>
                      </tr>
                    </thead>
                    <tbody>
                      {found.entries.map((e) => (
                        <tr key={e.id}>
                          <td>{e.kind === "suspense" ? "Suspense" : e.holder_name}</td>
                          <td className="num">
                            {e.amount_centavos > 0 ? "+" : "−"}
                            {peso(Math.abs(e.amount_centavos))}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p>Every amount out has a matching amount in, so the four add up to zero. The database refuses to save them otherwise.</p>
                  <h3>Audit log</h3>
                  <ol className="log">
                    {found.events.map((e, i) => (
                      <li key={i}>
                        <strong>{e.analyst ? "You" : "Bantay"}</strong> {e.note} <small>{at(e.created_at)}</small>
                      </li>
                    ))}
                  </ol>
                  <p>
                    <a href={REPO}>See how it works on GitHub</a>
                  </p>
                </>
              )}
              {side === "analyst" && trouble}
            </>
          )}
        </section>
      </main>
    </div>
  );
}
