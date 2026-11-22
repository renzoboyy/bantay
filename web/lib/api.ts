export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Flag = { rule: string; reason: string };
export type Account = { id: number; holder_name: string; balance_centavos: number; institution: string };
export type Analyst = { id: number; name: string; role: "analyst" | "senior" };
export type Transfer = { id: number; amount_centavos: number; status: "completed" | "held" | "rejected"; flags: Flag[] };
export type Summary = { text: string; source: "template" | "model" };
export type CaseStatus = "open" | "escalated" | "released" | "rejected";
export type CaseEvent = { action: string; note: string; created_at: string; analyst: string | null; analyst_role: string | null };
export type Case = {
  id: number;
  status: CaseStatus;
  created_at: string;
  updated_at: string;
  transfer_id: number;
  amount_centavos: number;
  transfer_status: string;
  sender: string;
  sender_institution: string;
  receiver: string;
  receiver_institution: string;
  flags: Flag[];
  events?: CaseEvent[];
};

/** Call the Bantay API. Throws an Error carrying the API's own message when the request is refused. */
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(API_URL + path, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${res.status}).`);
  }
  return res.json();
}

/** Centavos to a display string. Display only: money maths stays in whole centavos. */
export function peso(centavos: number): string {
  const sign = centavos < 0 ? "-" : "";
  const abs = Math.abs(centavos);
  return `${sign}₱${Math.floor(abs / 100).toLocaleString("en-PH")}.${String(abs % 100).padStart(2, "0")}`;
}

/** "1,500.50" or "1500" to whole centavos, or null if it is not a valid peso amount. No floats involved. */
export function toCentavos(text: string): number | null {
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(text.replaceAll(",", "").trim());
  if (!match) return null;
  return Number(match[1]) * 100 + Number((match[2] ?? "").padEnd(2, "0"));
}

export function when(iso: string): string {
  return new Date(iso).toLocaleString("en-PH", { dateStyle: "medium", timeStyle: "short" });
}

/** How long a case has waited, e.g. "3d 4h", "2h 5m" or "<1m". */
export function age(iso: string, now: number = Date.now()): string {
  const mins = Math.max(0, Math.floor((now - new Date(iso).getTime()) / 60000));
  const d = Math.floor(mins / 1440);
  const h = Math.floor((mins % 1440) / 60);
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${mins % 60}m`;
  return mins > 0 ? `${mins}m` : "<1m";
}

export const RULE_LABELS: Record<string, string> = {
  velocity: "Velocity",
  near_limit: "Near limit",
  new_account: "New account",
  rapid_in_out: "Rapid in-and-out",
};
