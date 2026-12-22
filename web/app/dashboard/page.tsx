"use client";

import Link from "next/link";
import { Factor, peso, scorePct, when } from "@/lib/api";
import { useApi, useTitle } from "@/lib/hooks";
import { useAnalyst } from "../shell";

type Dashboard = {
  fan_in: { receiver_id: number; receiver: string; institution: string; senders: number; total_centavos: number; last_at: string }[];
  mule_chains: { first_id: number; first: string; middle_id: number; middle: string; last_id: number; last: string; in_centavos: number; out_centavos: number; in_at: string; out_at: string }[];
  held_by_institution_pair: { sender_institution: string; receiver_institution: string; transfers: number; total_centavos: number }[];
  watchlist: { transfer_id: number; amount_centavos: number; created_at: string; sender_id: number; sender: string; receiver_id: number; receiver: string; score: number; factors: Factor[] }[];
};

const Person = ({ id, name }: { id: number; name: string }) => <Link href={`/accounts/${id}`}>{name}</Link>;

function Panel({ title, about, empty, rows, head, children }: { title: string; about: string; empty: string; rows: number; head: React.ReactNode; children: React.ReactNode }) {
  return (
    <section>
      <h2>{title}</h2>
      <p className="about">{about}</p>
      {rows === 0 ? (
        <p className="hint">{empty}</p>
      ) : (
        <div className="table-wrap" role="region" aria-label={title} tabIndex={0}>
          <table>
            <thead>
              <tr>{head}</tr>
            </thead>
            <tbody>{children}</tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export default function DashboardPage() {
  const analyst = useAnalyst();
  const senior = analyst?.role === "senior";
  const { data, error } = useApi<Dashboard>(senior ? "/dashboard" : null);
  useTitle("Patterns");

  if (!senior)
    return (
      <main className="page">
        <h1>Patterns</h1>
        <p className="lead">Only a senior analyst can see this page. Sign in as a senior to open it.</p>
      </main>
    );
  return (
    <main className="page">
      <h1>Patterns</h1>
      <p className="lead">Patterns across many transfers, which the rules on a single transfer cannot see.</p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {data && (
        <>
          <Panel
            title="Many people paying one account"
            about="A scam often collects from many victims into one account. These receivers had 5 or more different senders in the last hour."
            empty="No receiver has 5 or more senders in the last hour."
            rows={data.fan_in.length}
            head={
              <>
                <th>Receiver</th>
                <th className="num">Senders</th>
                <th className="num">Total</th>
                <th>Last payment</th>
              </>
            }
          >
            {data.fan_in.map((r) => (
              <tr key={r.receiver_id}>
                <td>
                  <Person id={r.receiver_id} name={r.receiver} />
                  <small>{r.institution}</small>
                </td>
                <td className="num">{r.senders}</td>
                <td className="num">{peso(r.total_centavos)}</td>
                <td>{when(r.last_at)}</td>
              </tr>
            ))}
          </Panel>
          <Panel
            title="Money passed straight on"
            about="A mule account hides where money came from. These accounts sent on at least 80% of what they received within 10 minutes."
            empty="No account has passed money straight on."
            rows={data.mule_chains.length}
            head={
              <>
                <th>From</th>
                <th>Through</th>
                <th>To</th>
                <th className="num">In</th>
                <th className="num">Out</th>
                <th>Sent on</th>
              </>
            }
          >
            {data.mule_chains.map((c, i) => (
              <tr key={i}>
                <td>
                  <Person id={c.first_id} name={c.first} />
                </td>
                <td>
                  <Person id={c.middle_id} name={c.middle} />
                </td>
                <td>
                  <Person id={c.last_id} name={c.last} />
                </td>
                <td className="num">{peso(c.in_centavos)}</td>
                <td className="num">{peso(c.out_centavos)}</td>
                <td>{when(c.out_at)}</td>
              </tr>
            ))}
          </Panel>
          <Panel
            title="Held money by institution pair"
            about="Every transfer now in suspense, grouped by where it came from and where it was going."
            empty="Nothing is held."
            rows={data.held_by_institution_pair.length}
            head={
              <>
                <th>Sender institution</th>
                <th>Receiver institution</th>
                <th className="num">Transfers</th>
                <th className="num">Total</th>
              </>
            }
          >
            {data.held_by_institution_pair.map((p, i) => (
              <tr key={i}>
                <td>{p.sender_institution}</td>
                <td>{p.receiver_institution}</td>
                <td className="num">{p.transfers}</td>
                <td className="num">{peso(p.total_centavos)}</td>
              </tr>
            ))}
          </Panel>
          <Panel
            title="Watchlist"
            about="Completed transfers with the highest fraud scores. They are final, so this list is for review only."
            empty="No scored transfers yet."
            rows={data.watchlist.length}
            head={
              <>
                <th>Transfer</th>
                <th>From</th>
                <th>To</th>
                <th className="num">Amount</th>
                <th className="num">Score</th>
                <th>Why</th>
              </>
            }
          >
            {data.watchlist.map((w) => (
              <tr key={w.transfer_id}>
                <td>
                  {w.transfer_id}
                  <small>{when(w.created_at)}</small>
                </td>
                <td>
                  <Person id={w.sender_id} name={w.sender} />
                </td>
                <td>
                  <Person id={w.receiver_id} name={w.receiver} />
                </td>
                <td className="num">{peso(w.amount_centavos)}</td>
                <td className="num">{scorePct(w.score)}</td>
                <td>{w.factors.map((f) => f.text).join("; ")}</td>
              </tr>
            ))}
          </Panel>
        </>
      )}
      {!data && !error && <p className="hint">Looking for patterns…</p>}
    </main>
  );
}
