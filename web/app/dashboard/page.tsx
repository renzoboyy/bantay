"use client";

import { useEffect, useState } from "react";
import { api, Factor, peso, scorePct, when } from "@/lib/api";
import { useAnalyst } from "../shell";

type Dashboard = {
  fan_in: { receiver_id: number; receiver: string; institution: string; senders: number; total_centavos: number; last_at: string }[];
  mule_chains: { first: string; middle: string; last: string; in_centavos: number; out_centavos: number; in_at: string; out_at: string }[];
  held_by_institution_pair: { sender_institution: string; receiver_institution: string; transfers: number; total_centavos: number }[];
  watchlist: { transfer_id: number; amount_centavos: number; created_at: string; sender: string; receiver: string; score: number; factors: Factor[] }[];
};

function Panel({ title, about, empty, rows, head, children }: { title: string; about: string; empty: string; rows: number; head: React.ReactNode; children: React.ReactNode }) {
  return (
    <section>
      <h2>{title}</h2>
      <p className="lede">{about}</p>
      {rows === 0 ? (
        <p className="empty">{empty}</p>
      ) : (
        <div className="table-wrap">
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
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  const senior = analyst?.role === "senior";

  useEffect(() => {
    if (senior) api<Dashboard>("/dashboard").then(setData).catch((e) => setError(e.message));
  }, [senior]);

  if (!senior)
    return (
      <p className="error" role="alert">
        Only a senior analyst can see the dashboard.
      </p>
    );
  return (
    <>
      <h1>Supervisor dashboard</h1>
      <p className="lede">Patterns across many transfers, which the rules on a single transfer cannot see.</p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {data && (
        <>
          <Panel
            title="Many people paying one account"
            about="Fan-in: a scam collects money from many victims into one account. Shows receivers with 5 or more different senders in the last hour."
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
                  {r.receiver}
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
            about="Mule chains: a middle account receives money and sends at least 80% of it on within 10 minutes, to hide where it came from."
            empty="No chains in the data."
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
                <td>{c.first}</td>
                <td>{c.middle}</td>
                <td>{c.last}</td>
                <td className="num">{peso(c.in_centavos)}</td>
                <td className="num">{peso(c.out_centavos)}</td>
                <td>{when(c.out_at)}</td>
              </tr>
            ))}
          </Panel>
          <Panel
            title="Held money by institution pair"
            about="Where suspected scams are being caught: transfers now held, grouped by the sender's and the receiver's institution."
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
            about="Completed transfers the fraud score rates highest. They are final, so this list is for review only and has no actions."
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
                  #{w.transfer_id}
                  <small>{when(w.created_at)}</small>
                </td>
                <td>{w.sender}</td>
                <td>{w.receiver}</td>
                <td className="num">{peso(w.amount_centavos)}</td>
                <td className="num">{scorePct(w.score)}</td>
                <td>{w.factors.map((f) => f.text).join("; ")}</td>
              </tr>
            ))}
          </Panel>
        </>
      )}
    </>
  );
}
