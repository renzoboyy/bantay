"use client";

import Link from "next/link";
import { useState } from "react";
import { Account, api, peso, toCentavos, Transfer, Unreachable } from "@/lib/api";
import { useApi, useTitle } from "@/lib/hooks";
import Sash from "../sash";

type Sent = { transfer: Transfer; body: string; retried: boolean };

export default function SendMoney() {
  useTitle("Send money");
  const { data: accounts = [], error: loadError, reload } = useApi<Account[]>("/accounts");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [amount, setAmount] = useState("");
  const [sent, setSent] = useState<Sent | null>(null);
  const [unanswered, setUnanswered] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function post(body: string, retried: boolean) {
    setBusy(true);
    setError("");
    try {
      const transfer = await api<Transfer>("/transfers", { method: "POST", body });
      setSent({ transfer, body, retried });
      setUnanswered(null);
      reload();
    } catch (e) {
      setSent(null);
      setUnanswered(e instanceof Unreachable ? body : null);
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const centavos = toCentavos(amount);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (centavos === null) {
      setError("Enter an amount in pesos, for example 5000 or 1,250.50.");
      return;
    }
    // The last send may have gone through before the connection dropped, so repeat it with its own key.
    if (unanswered) return post(unanswered, false);
    // A new key for every manual send. A retry of the same send reuses its key (see the button below).
    post(
      JSON.stringify({
        idempotency_key: crypto.randomUUID(),
        from_account_id: Number(from),
        to_account_id: Number(to),
        amount_centavos: centavos,
      }),
      false,
    );
  }

  /** Editing the form starts a new transfer, so the last result no longer describes what is on screen. */
  const edit = (set: (value: string) => void) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    set(e.target.value);
    setSent(null);
    setUnanswered(null);
    setError("");
  };

  const option = (a: Account) => (
    <option key={a.id} value={a.id}>
      {a.holder_name}, {a.institution}, {peso(a.balance_centavos)}
    </option>
  );
  const sender = accounts.find((a) => String(a.id) === from);
  const receiver = accounts.find((a) => String(a.id) === to);
  const status = sent?.transfer.status ?? "ready";
  const balance = (a?: Account) => (a ? `Balance ${peso(a.balance_centavos)}` : "");

  return (
    <main className="page">
      <h1>Send money</h1>
      <p className="lead">Stands in for a customer&rsquo;s banking app. The limit is ₱50,000 for each transfer.</p>

      <form className="filters send" onSubmit={submit}>
        <label className="wide">
          From
          <select required value={from} onChange={edit(setFrom)}>
            <option value="">Choose the sender</option>
            {accounts.map(option)}
          </select>
        </label>
        <label className="wide">
          To
          <select required value={to} onChange={edit(setTo)}>
            <option value="">Choose the receiver</option>
            {accounts.filter((a) => String(a.id) !== from).map(option)}
          </select>
        </label>
        <label>
          Amount ₱
          <input required inputMode="decimal" value={amount} onChange={edit(setAmount)} placeholder="5000" />
        </label>
        <button className="primary" disabled={busy}>
          Send
        </button>
      </form>
      {(error || loadError) && (
        <p className="error" role="alert">
          {error || loadError}
        </p>
      )}

      <Sash
        status={status}
        amount={sent ? sent.transfer.amount_centavos : centavos}
        sender={{ id: sender?.id, name: sender?.holder_name ?? "Sender", institution: sender?.institution, note: balance(sender) }}
        suspense={status === "held" ? "Waiting for a decision" : "Only suspicious transfers stop here"}
        receiver={{ id: receiver?.id, name: receiver?.holder_name ?? "Receiver", institution: receiver?.institution, note: balance(receiver) }}
      />

      <div aria-live="polite">
        {sent && (
          <section className="result">
            <h2>
              Transfer {sent.transfer.id}, {sent.transfer.status}
            </h2>
            {sent.transfer.status === "completed" ? (
              <p>{peso(sent.transfer.amount_centavos)} was delivered.</p>
            ) : sent.transfer.status === "rejected" ? (
              <p>An analyst rejected it, and {peso(sent.transfer.amount_centavos)} went back to the sender.</p>
            ) : (
              <>
                <p>
                  {peso(sent.transfer.amount_centavos)} left the sender and is held for review. It is in the <Link href="/cases">case queue</Link>.
                </p>
                <ul className="reasons">
                  {sent.transfer.flags.map((f) => (
                    <li key={f.rule}>{f.reason}</li>
                  ))}
                </ul>
              </>
            )}
            {sent.retried && <p>Same transfer number, and the balances did not move again. The retry was recognised by its idempotency key.</p>}
            <button disabled={busy} onClick={() => post(sent.body, true)}>
              Retry the same request
            </button>
            <p className="hint">Sends the identical request again, as an app does after losing its connection.</p>
          </section>
        )}
      </div>
    </main>
  );
}
