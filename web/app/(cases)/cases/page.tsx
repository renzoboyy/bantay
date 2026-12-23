"use client";

import Link from "next/link";
import { age, peso } from "@/lib/api";
import { useTitle } from "@/lib/hooks";
import { useQueue } from "../layout";

const HEADLINE = { open: "waiting for a decision", escalated: "waiting for a senior", released: "released to receivers", rejected: "returned to senders" };

export default function CaseQueue() {
  useTitle("Cases");
  const { status, cases } = useQueue();
  if (!cases) return null;
  const total = cases.reduce((sum, c) => sum + c.amount_centavos, 0);
  const oldest = cases.reduce<string | null>((min, c) => (min === null || c.created_at < min ? c.created_at : min), null);
  return (
    <div className="overview">
      <h1>
        <span className="amount">{peso(total)}</span> {HEADLINE[status]}
      </h1>
      {cases.length > 0 && (status === "open" || status === "escalated") ? (
        <>
          <p>
            {cases.length === 1 ? "One transfer is" : `${cases.length} transfers are`} held in suspense. The longest has waited {age(oldest!)}. Neither side can use the money until someone decides.
          </p>
          <Link className="button primary" href={`/cases/${cases[0].id}`}>
            Open case {cases[0].id}
          </Link>
        </>
      ) : (
        <p>{cases.length === 0 ? "There is nothing in this list." : `${cases.length} ${cases.length === 1 ? "case" : "cases"}. Choose one to read its audit log.`}</p>
      )}
    </div>
  );
}
