"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { AccountDetail, at, peso, RULE_LABELS, TransferPage } from "@/lib/api";
import { useApi, useTitle } from "@/lib/hooks";
import History from "../../history";

export default function AccountPage() {
  const { id } = useParams<{ id: string }>();
  return <AccountView key={id} id={id} />;
}

function AccountView({ id }: { id: string }) {
  const { data: account, error } = useApi<AccountDetail>(`/accounts/${id}`);
  const [page, setPage] = useState(1);
  const older = useApi<TransferPage>(page > 1 ? `/transfers?account_id=${id}&page=${page}` : null);
  useTitle(account?.holder_name ?? "Account");

  if (!account)
    return (
      <main className="page">
        {error ? (
          <p className="error" role="alert">
            {error} <Link href="/accounts">All accounts</Link>
          </p>
        ) : (
          <p className="hint">Loading account…</p>
        )}
      </main>
    );

  const shown = page > 1 ? older.data : account;
  return (
    <main className="page narrow">
      <h1>{account.holder_name}</h1>
      <p className="lead">
        <strong className="amount">{peso(account.balance_centavos)}</strong> at {account.institution}. Opened {at(account.created_at)}.
      </p>

      <section>
        <h2>Cases</h2>
        {account.cases.length === 0 ? (
          <p>No transfer to or from this account has been held.</p>
        ) : (
          <ul className="reasons">
            {account.cases.map((c) => (
              <li key={c.id}>
                <Link href={`/cases/${c.id}`}>Case {c.id}</Link>, {c.status}. {c.sender} to {c.receiver}, {peso(c.amount_centavos)}. {c.flags.map((f) => RULE_LABELS[f.rule] ?? f.rule).join(", ")}.
              </li>
            ))}
          </ul>
        )}
      </section>

      <section>
        <h2>Transfers</h2>
        {older.error && (
          <p className="error" role="alert">
            {older.error}
          </p>
        )}
        {shown ? <History transfers={shown.transfers} accountId={account.id} label={`${account.holder_name}, transfers`} /> : <p className="hint">Loading…</p>}
        {(page > 1 || shown?.has_more) && (
          <nav className="pages" aria-label="Pages of transfers">
            {page > 1 && <button onClick={() => setPage(page - 1)}>Newer</button>}
            <span>Page {page}</span>
            {shown?.has_more && <button onClick={() => setPage(page + 1)}>Older</button>}
          </nav>
        )}
      </section>
    </main>
  );
}
