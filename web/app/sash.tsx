import Link from "next/link";
import { peso, TransferStatus } from "@/lib/api";

type Side = { id?: number; name: string; institution?: string; note: string };

/** Which opening the money is in, and which one the shell pane covers: the way that is closed to it. */
const PLACE: Record<TransferStatus | "ready", { money: number; shell: number }> = {
  ready: { money: 0, shell: 1 },
  held: { money: 1, shell: 1 },
  completed: { money: 2, shell: 0 },
  rejected: { money: 0, shell: 2 },
  refused: { money: 0, shell: 2 },
};

/** The window: sender, suspense, receiver. When the status changes, the pane slides and the money moves. */
export default function Sash({ status, amount, sender, suspense, receiver }: { status: TransferStatus | "ready"; amount: number | null; sender: Side; suspense: string; receiver: Side }) {
  const { money, shell } = PLACE[status];
  const openings = [sender, { name: "Suspense", note: suspense } as Side, receiver];
  return (
    <div className="sash" style={{ "--money": money, "--shell": shell } as React.CSSProperties}>
      <div className="shell" aria-hidden="true" />
      <ol>
        {openings.map((o, i) => (
          <li key={i}>
            <h2>{o.id ? <Link href={`/accounts/${o.id}`}>{o.name}</Link> : o.name}</h2>
            {o.institution && <small>{o.institution}</small>}
            <p>{o.note}</p>
          </li>
        ))}
      </ol>
      {amount !== null && (
        <div className="money">
          <strong>
            <span className="sr">{["With the sender: ", "In suspense: ", "With the receiver: "][money]}</span>
            {peso(amount)}
          </strong>
        </div>
      )}
    </div>
  );
}
