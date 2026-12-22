import Link from "next/link";
import { effect, peso, TransferRow, when } from "@/lib/api";

/** Transfers seen from one account: who with, what happened, and what it did to the balance. */
export default function History({ transfers, accountId, label }: { transfers: TransferRow[]; accountId: number; label: string }) {
  return (
    <div className="table-wrap" role="region" aria-label={label} tabIndex={0}>
      <table>
        <thead>
          <tr>
            <th>When</th>
            <th>With</th>
            <th>What happened</th>
            <th className="num">Amount</th>
          </tr>
        </thead>
        <tbody>
          {transfers.map((t) => {
            const { label, sign } = effect(t, accountId);
            const out = t.sender_id === accountId;
            return (
              <tr key={t.id}>
                <td>{when(t.created_at)}</td>
                <td>
                  {t.sender_kind === "funding" ? (
                    "Bantay"
                  ) : (
                    <>
                      <span className="quiet spare">{out ? "to " : "from "}</span>
                      <Link href={`/accounts/${out ? t.receiver_id : t.sender_id}`}>{out ? t.receiver : t.sender}</Link>
                    </>
                  )}
                </td>
                <td>
                  {label}
                  {t.case_id && (
                    <>
                      , <Link href={`/cases/${t.case_id}`}>case {t.case_id}</Link>
                    </>
                  )}
                </td>
                <td className={sign ? "num" : "num quiet"}>
                  {sign < 0 ? "−" : sign > 0 ? "+" : ""}
                  {peso(t.amount_centavos)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
