"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Account, api, peso, toCentavos, Transfer } from "@/lib/api";

type Sent = { transfer: Transfer; body: string; retried: boolean };

export default function SendMoney() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [amount, setAmount] = useState("");
  const [sent, setSent] = useState<Sent | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadAccounts = useCallback(() => api<Account[]>("/accounts").then(setAccounts), []);
  useEffect(() => {
    loadAccounts().catch((e) => setError(e.message));
  }, [loadAccounts]);

  async function post(body: string, retried: boolean) {
    setBusy(true);
    setError("");
    try {
      const transfer = await api<Transfer>("/transfers", { method: "POST", body });
      setSent({ transfer, body, retried });
      await loadAccounts();
    } catch (e) {
      setSent(null);
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const centavos = toCentavos(amount);
    if (centavos === null) {
      setError("Enter an amount in pesos, for example 5000 or 1,250.50.");
      return;
    }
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

  const option = (a: Account) => (
    <option key={a.id} value={a.id}>
      {a.holder_name} · {a.institution} · {peso(a.balance_centavos)}
    </option>
  );

  return (
    <>
      <h1>Send money</h1>
      <p className="lede">Stands in for a customer's banking app. Limit: ₱50,000 per transfer.</p>

      <form className="card" onSubmit={submit}>
        <label htmlFor="from">From</label>
        <select id="from" required value={from} onChange={(e) => setFrom(e.target.value)}>
          <option value="">Choose the sender</option>
          {accounts.map(option)}
        </select>
        <label htmlFor="to">To</label>
        <select id="to" required value={to} onChange={(e) => setTo(e.target.value)}>
          <option value="">Choose the receiver</option>
          {accounts.filter((a) => String(a.id) !== from).map(option)}
        </select>
        <label htmlFor="amount">Amount (₱)</label>
        <input id="amount" required inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="5000" />
        <div className="actions">
          <button className="release" disabled={busy}>
            Send
          </button>
        </div>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </form>

      {sent && (
        <section className="card" aria-live="polite">
          <h2>
            Transfer #{sent.transfer.id} <span className={`status ${sent.transfer.status}`}>{sent.transfer.status}</span>
          </h2>
          {sent.transfer.status === "completed" ? (
            <p>{peso(sent.transfer.amount_centavos)} was delivered.</p>
          ) : (
            <>
              <p>
                {peso(sent.transfer.amount_centavos)} left the sender but is held for review. <Link href="/">See the case queue.</Link>
              </p>
              <ul className="reasons">
                {sent.transfer.flags.map((f) => (
                  <li key={f.rule}>{f.reason}</li>
                ))}
              </ul>
            </>
          )}
          {sent.retried && <p className="hint">Same transfer number, and the balances did not move again: the retry was recognised by its idempotency key.</p>}
          <div className="actions">
            <button disabled={busy} onClick={() => post(sent.body, true)} title="Sends the exact same request again, like an app retrying after a dropped connection.">
              Retry the same request
            </button>
          </div>
        </section>
      )}
    </>
  );
}
