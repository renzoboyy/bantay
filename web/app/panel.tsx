"use client";

import { useEffect, useRef, useState } from "react";
import { peso, Run, WalletAccount } from "@/lib/api";
import { toGauges, toStep } from "@/lib/steps";
import Glyph from "./glyph";

const REPO = "https://github.com/renzoboyy/bantay";
const STEP_MS = 480;
const TILE_MS = 90;

export type Attack = "signal" | "split" | "mule" | "burst";
/** What the panel plays back: one transfer, or 20 at once. seen skips the replay. */
export type Tape = { id: number; to: WalletAccount; amount: number; run: Run; lost: boolean; seen?: boolean } | { id: number; runs: Run[]; seen?: boolean };

const ATTACKS: Record<Attack, { name: string; line: string; now: string }> = {
  signal: { name: "Lose signal", line: "Get charged twice", now: "The reply to your next transfer will be lost, so the phone sends it again." },
  split: { name: "Split it up", line: "Dodge the limit", now: "Move the money in pieces small enough that none looks big." },
  mule: { name: "Be the mule", line: "Pass on stolen money", now: "₱20,000 just arrived from a stranger. Send it straight on." },
  burst: { name: "20 at once", line: "Spend money you don't have", now: "The account can afford 10 of these. Fire 20 in the same moment." },
};

type Props = {
  open: boolean;
  close: () => void;
  tape: Tape | null;
  attack: Attack | null;
  caughtUp: () => void;
  decide: (action: "release" | "reject") => void;
  tryAttack: (kind: Attack) => void;
  busy: boolean;
  error: string | null;
};

export default function Panel(p: Props) {
  const { tape } = p;
  const total = !tape ? 0 : "runs" in tape ? tape.runs.length : tape.run.trace.length;
  const [at, setAt] = useState({ id: 0, shown: 0 });
  const shown = !tape ? 0 : tape.seen ? total : at.id === tape.id ? at.shown : 0;
  const done = !!tape && shown >= total;
  const { caughtUp } = p;
  const scroller = useRef<HTMLDivElement>(null);

  // The ledger took milliseconds. This replays what it noted, slowly enough to read.
  useEffect(() => {
    if (!tape) return;
    if (done) {
      caughtUp();
      return;
    }
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const timer = setTimeout(() => setAt({ id: tape.id, shown: still ? total : shown + 1 }), still ? 0 : "runs" in tape ? TILE_MS : STEP_MS);
    return () => clearTimeout(timer);
  }, [tape, shown, total, done, caughtUp]);

  const status = tape && "run" in tape ? tape.run.case?.status : undefined;
  // Keeps the newest line in view, but only the panel's own scroll moves.
  useEffect(() => {
    if (shown) scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" });
  }, [shown, status]);

  const waiting = done && status === "open";

  return (
    <aside className="bantay" aria-label="Bantay" inert={!p.open}>
      <div className="bar">
        <strong>Bantay</strong>
        <a href={REPO}>Code on GitHub</a>
        <button aria-label="Close Bantay" onClick={p.close}>
          <Glyph name="close" />
        </button>
      </div>

      <div className="tape" ref={scroller}>
        {!tape && p.attack && (
          <>
            <h2>{ATTACKS[p.attack].name}</h2>
            <p>{ATTACKS[p.attack].now}</p>
          </>
        )}
        {tape && "runs" in tape && <Burst runs={tape.runs} shown={shown} done={done} />}
        {tape && "run" in tape && <One tape={tape} shown={shown} done={done} />}
      </div>

      <div className="foot">
        {p.error && <p role="alert">{p.error}</p>}
        {waiting && tape && "run" in tape ? (
          <>
            <h3>You decide</h3>
            <div className="choices">
              <button className="reject" disabled={p.busy} onClick={() => p.decide("reject")}>
                Reject, back to Nena
              </button>
              <button disabled={p.busy} onClick={() => p.decide("release")}>
                Release to {tape.to.holder_name.split(" ")[0]}
              </button>
            </div>
          </>
        ) : (
          <>
            <h3>Try to beat it</h3>
            <div className="attacks">
              {(Object.keys(ATTACKS) as Attack[]).map((kind) => (
                <button key={kind} aria-pressed={p.attack === kind} disabled={p.busy || (!!tape && !done)} onClick={() => p.tryAttack(kind)}>
                  <strong>{ATTACKS[kind].name}</strong>
                  <small>{ATTACKS[kind].line}</small>
                </button>
              ))}
            </div>
          </>
        )}
      </div>
    </aside>
  );
}

function One({ tape, shown, done }: { tape: Extract<Tape, { run: Run }>; shown: number; done: boolean }) {
  const { run, amount, to } = tape;
  const held = run.case;
  const verdict = !done
    ? "Checking"
    : run.refused
      ? "Refused"
      : tape.lost
        ? "Charged once"
        : held
          ? { open: "Held", escalated: "Held", released: "Released", rejected: "Returned" }[held.status]
          : "Delivered";
  return (
    <>
      <h2 role="status">
        {verdict} <span className="amount">{peso(amount)}</span>
      </h2>
      <p>
        To {to.holder_name}, {to.institution}. The ledger took {run.ms} ms; this is a slow replay.
      </p>
      {tape.lost && <p>The first try reached the ledger, but its reply was thrown away. This is the second try.</p>}
      <ol className="steps">
        {run.trace.slice(0, shown).map((t) => {
          const parked = t.step === "post" && !!held;
          const step = toStep(t, amount);
          return (
            <li key={t.step} className={parked ? "flag" : step.tone}>
              <details>
                <summary>
                  <Glyph name={parked ? "flag" : step.tone} />
                  <span>{parked ? "Money parked in suspense, where neither side can use it" : step.text}</span>
                  <Glyph name="open" />
                </summary>
                <code>{step.code}</code>
                <small>Tested by {step.test}</small>
              </details>
              {t.step === "rules" && (
                <ul className="gauges">
                  {toGauges(t, amount).map((g) => (
                    <li key={g.rule} className={g.fired ? "fired" : undefined}>
                      <span>{g.label}</span>
                      <span>
                        {g.value}
                        {g.fired && <span className="sr"> (fired)</span>}
                      </span>
                      <i style={{ "--part": g.part } as React.CSSProperties} />
                    </li>
                  ))}
                </ul>
              )}
            </li>
          );
        })}
        {done && held && held.status !== "open" && (
          <li className="ok">
            <div>
              <Glyph name="ok" />
              <span>{held.events.at(-1)!.note.replace("A visitor to the wallet", "You")} Logged for good.</span>
            </div>
            <table>
              <caption className="sr">Ledger entries for this transfer</caption>
              <tbody>
                {held.entries.map((e) => (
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
          </li>
        )}
      </ol>
    </>
  );
}

function Burst({ runs, shown, done }: { runs: Run[]; shown: number; done: boolean }) {
  // In the order the ledger took them: each saw the balance the one before it left.
  const order = [...runs].sort((a, b) => balance(b) - balance(a));
  const accepted = runs.reduce((sum, r) => sum + (r.transfer?.amount_centavos ?? 0), 0);
  const count = (kind: string) => runs.filter((r) => outcome(r) === kind).length;
  return (
    <>
      <h2 role="status">{done ? `${count("sent") + count("held")} accepted, ${count("refused")} refused` : "20 transfers at once"}</h2>
      <p>{done ? `The account ended on ${peso(balance(order[0]) - accepted)}. It never went below zero.` : "They all arrive together. The ledger takes them one at a time."}</p>
      <ol className="tiles">
        {order.map((r, i) => (
          <li key={i} className={i < shown ? outcome(r) : undefined}>
            {i < shown && outcome(r)}
          </li>
        ))}
      </ol>
      {done && (
        <>
          <p>{count("held")} of the accepted ones are on hold for coming too fast. They wait in the analyst&apos;s queue.</p>
          <code>{toStep({ step: "lock" }, 0).code}</code>
          <p>That lock is what makes them take turns.</p>
        </>
      )}
    </>
  );
}

const balance = (r: Run) => {
  const step = r.trace.find((t) => t.step === "balance");
  return step?.step === "balance" ? step.balance : 0;
};
const outcome = (r: Run) => (r.refused ? "refused" : r.case ? "held" : "sent");
