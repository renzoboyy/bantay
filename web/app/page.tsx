"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, FullCase, Run, Unreachable, Wallet, WalletAccount } from "@/lib/api";
import { useTitle } from "@/lib/hooks";
import Panel, { Attack, Tape } from "./panel";
import Phone, { Screen } from "./phone";
import "./wallet.css";

const VISIT_KEY = "bantay.visit";
const WAIT_MS = 75_000; // a sleeping free server can take a minute to wake
const pause = (ms: number) => new Promise((done) => setTimeout(done, ms));
const narrow = () => window.matchMedia("(max-width: 60rem)").matches;

/** A customer's e-wallet with Bantay working inside it. Every transfer is real on the ledger behind it. */
export default function WalletPage() {
  useTitle("Alon Wallet");
  const [wallet, setWallet] = useState<Wallet | null>(null);
  const [screen, setScreen] = useState<Screen>({ name: "home" });
  const [tape, setTape] = useState<Tape | null>(null);
  const [open, setOpen] = useState(false);
  const [attack, setAttack] = useState<Attack | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ text: string; offline: boolean } | null>(null);
  const [read, setRead] = useState(false);
  const mainAccount = useRef(0);
  const started = useRef(false);
  const tapes = useRef(new Map<number, Tape>()); // by transfer, so a row in the history can show its checks again
  const pending = useRef<{ details: string; key: string } | null>(null);
  const after = useRef<Screen | null>(null); // what the phone shows once the panel has caught up

  const call = <T,>(path: string, body?: object) => api<T>(path, { method: "POST", body: JSON.stringify(body ?? {}), signal: AbortSignal.timeout(WAIT_MS) });

  const attempt = useCallback(async (work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (e) {
      setError({ text: (e as Error).message, offline: e instanceof Unreachable });
    } finally {
      setBusy(false);
    }
  }, []);

  const start = useCallback(
    (fresh: boolean) =>
      attempt(async () => {
        const saved = fresh ? null : sessionStorage.getItem(VISIT_KEY);
        // A saved wallet is gone after the daily reset. Then a new one opens.
        const again = saved && (await api<Wallet>(`/wallet/${saved}`).catch((e) => (e instanceof Unreachable ? Promise.reject(e) : null)));
        const next = again || (await call<Wallet>("/wallet"));
        sessionStorage.setItem(VISIT_KEY, next.visit_id);
        mainAccount.current = next.account.id;
        tapes.current.clear();
        pending.current = null;
        setWallet(next);
        setScreen({ name: "home" });
        setTape(null);
        setAttack(null);
        setOpen(false);
        setRead(false);
      }),
    [attempt],
  );

  useEffect(() => {
    if (started.current) return; // development mounts twice, and each start opens a wallet
    started.current = true;
    start(false);
  }, [start]);

  const refresh = async (w: Wallet) => setWallet(await api<Wallet>(`/wallet/${w.visit_id}?account_id=${w.account.id}`));

  function play(next: Tape, then: Screen) {
    after.current = then;
    setTape(next);
    setOpen(true);
  }

  const send = (to: WalletAccount, amount: number) =>
    attempt(async () => {
      const w = wallet!;
      const details = `${w.account.id} ${to.id} ${amount}`;
      // The same send keeps its key until it is answered, so pressing Send again after a lost reply is safe.
      if (pending.current?.details !== details) pending.current = { details, key: crypto.randomUUID() };
      const body = { idempotency_key: pending.current.key, from_account_id: w.account.id, to_account_id: to.id, amount_centavos: amount };
      const post = () => call<Run>(`/wallet/${w.visit_id}/transfers`, body);
      setScreen({ name: "sending", to, amount });
      try {
        let run = await post();
        const lost = attack === "signal";
        if (lost) {
          setScreen({ name: "sending", to, amount, lost: true });
          await pause(1800);
          run = await post();
          setAttack(null);
        }
        pending.current = null;
        const next: Tape = { id: Date.now(), to, amount, run, lost };
        if (run.transfer) tapes.current.set(run.transfer.id, { ...next, seen: true });
        play(next, { name: "receipt", to, amount });
      } catch (e) {
        setScreen({ name: "amount", to, preset: amount });
        throw e;
      }
    });

  const burst = () =>
    attempt(async () => {
      const w = wallet!;
      const runs = await call<Run[]>(`/wallet/${w.visit_id}/burst/${w.account.id}`);
      play({ id: Date.now(), runs }, { name: "home" });
    });

  const decide = (action: "release" | "reject") =>
    attempt(async () => {
      if (!tape || !("run" in tape)) return;
      const decided = await call<FullCase>(`/wallet/${wallet!.visit_id}/cases/${tape.run.case!.id}`, { action });
      const next = { ...tape, seen: true, run: { ...tape.run, case: decided } };
      tapes.current.set(decided.transfer_id, next);
      setTape(next);
      await refresh(wallet!);
    });

  const caughtUp = useCallback(() => {
    if (!after.current) return;
    setScreen(after.current);
    after.current = null;
    if (wallet) refresh(wallet).catch((e: Error) => setError({ text: e.message, offline: true }));
  }, [wallet]);

  const goHome = () =>
    attempt(async () => {
      setWallet(await api<Wallet>(`/wallet/${wallet!.visit_id}?account_id=${mainAccount.current}`));
      setAttack(null);
      setScreen({ name: "home" });
    });

  const tryAttack = (kind: Attack) =>
    attempt(async () => {
      const w = wallet!;
      const next = await (kind === "signal" ? api<Wallet>(`/wallet/${w.visit_id}?account_id=${mainAccount.current}`) : call<Wallet>(`/wallet/${w.visit_id}/attacks/${kind}`));
      pending.current = null;
      after.current = null;
      setWallet(next);
      setAttack(kind);
      setTape(null);
      if (narrow()) setOpen(false);
      const to = next.contacts[1];
      setScreen(kind === "burst" ? { name: "burst", to: next.contacts[0] } : { name: "amount", to, preset: { signal: 50_000, split: 3_000_000, mule: 2_000_000 }[kind] });
    });

  const status = tape && "run" in tape ? (tape.run.case?.status ?? null) : null;

  return (
    <div className={`stage${open ? " watching" : ""}`}>
      <header>
        <p>Simulation. No real money, banks or people.</p>
        <button disabled={busy} onClick={() => start(true)}>
          Start over
        </button>
        <Link href="/cases">Analyst sign-in</Link>
      </header>
      <main>
        <Phone
          wallet={wallet}
          screen={screen}
          go={(next) => {
            setError(null);
            if (next.name === "message") setRead(true);
            setScreen(next);
          }}
          send={send}
          burst={burst}
          result={tape && "run" in tape ? tape.run : null}
          status={status}
          attack={attack}
          leaveAttack={goHome}
          side={!!wallet && wallet.account.id !== mainAccount.current}
          unread={!read}
          busy={busy}
          error={error}
          retry={() => start(false)}
          known={(id) => tapes.current.has(id)}
          show={(id) => {
            after.current = null;
            setTape(tapes.current.get(id)!);
            setOpen(true);
          }}
        />
        {!open && (tape || attack ? (
          <button className="reopen" onClick={() => setOpen(true)}>
            Show Bantay
          </button>
        ) : (
          wallet && <p className="cue">Send someone money. Bantay checks every transfer.</p>
        ))}
      </main>
      <Panel open={open} close={() => setOpen(false)} tape={tape} attack={attack} caughtUp={caughtUp} decide={decide} tryAttack={tryAttack} busy={busy} error={error?.text ?? null} />
    </div>
  );
}
