export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Flag = { rule: string; reason: string };
export type Account = { id: number; holder_name: string; balance_centavos: number; institution: string };
export type Analyst = { id: number; name: string; role: "analyst" | "senior" };
export type TransferStatus = "completed" | "held" | "rejected" | "refused";
export type Transfer = { id: number; amount_centavos: number; status: TransferStatus; created_at: string; flags: Flag[] };
/** A transfer as the search and an account's history list it. */
export type TransferRow = {
  id: number;
  amount_centavos: number;
  status: TransferStatus;
  created_at: string;
  sender_id: number;
  sender: string;
  sender_institution: string;
  sender_kind: "customer" | "funding";
  receiver_id: number;
  receiver: string;
  receiver_institution: string;
  case_id: number | null;
  score: number | null;
};
export type TransferPage = { transfers: TransferRow[]; has_more: boolean };
export type AccountDetail = TransferPage & {
  id: number;
  holder_name: string;
  balance_centavos: number;
  created_at: string;
  institution: string;
  institution_kind: string;
  cases: Case[];
};
export type Entry = { id: number; amount_centavos: number; created_at: string; account_id: number; holder_name: string; kind: "customer" | "suspense" | "funding" };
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
  transfer_status: TransferStatus;
  sender_id: number;
  sender: string;
  sender_institution: string;
  receiver_id: number;
  receiver: string;
  receiver_institution: string;
  flags: Flag[];
  // Shadow-mode fraud score: shown and ranked, never used to hold. null if scoring failed or predates the model.
  score: number | null;
  factors: Factor[] | null;
  model_version: string | null;
  events?: CaseEvent[];
  entries?: Entry[];
};
export type Factor = { feature: string; text: string; push: number };

export const scorePct = (score: number | null) => (score === null ? "—" : `${Math.round(score * 100)}%`);

const TOKEN_KEY = "bantay.token";
export const SIGNED_OUT = "bantay:signed-out";

// sessionStorage, not localStorage: the token is forgotten when the tab closes.
export const getToken = () => window.sessionStorage.getItem(TOKEN_KEY);
export const setToken = (token: string) => window.sessionStorage.setItem(TOKEN_KEY, token);
export function signOut() {
  window.sessionStorage.removeItem(TOKEN_KEY);
  window.dispatchEvent(new Event(SIGNED_OUT));
}

/** No answer arrived, so the request may or may not have been carried out. */
export class Unreachable extends Error {}

/** Call the Bantay API with the analyst's token. Throws an Error carrying the API's own message when the request is refused. */
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getToken();
  const res = await fetch(API_URL + path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(token && { Authorization: `Bearer ${token}` }), ...init?.headers },
  }).catch(() => {
    throw new Unreachable("Cannot reach the Bantay API. Check that it is running, then try again.");
  });
  if (res.status === 401) signOut(); // the token is unknown or gone: back to the sign-in form
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${res.status}).`);
  }
  return res.json();
}

/** What the ledger noted while it handled one transfer, in order. It stops where the ledger stopped. */
export type Trace =
  | { step: "limit"; amount: number; limit: number }
  | { step: "lock" }
  | { step: "key"; seen_before: boolean }
  | { step: "balance"; balance: number; amount: number }
  | { step: "rules"; sent: number; refused: number; sent_total: number; received: number; is_new: boolean; fired: string[] }
  | { step: "post" };
export type FullCase = Case & { events: CaseEvent[]; entries: Entry[] };
export type Run = { trace: Trace[]; ms: number; refused: string | null; transfer: Transfer | null; case: FullCase | null };
export type WalletAccount = Account & { role: "me" | "attack" | "contact" | "scammer" };
/** One visitor's wallet. The visit id is the only key to it. */
export type Wallet = { visit_id: string; account: WalletAccount; contacts: WalletAccount[]; transfers: TransferRow[] };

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

const MANILA = { timeZone: "Asia/Manila" } as const; // the search filters by Manila days, so times are shown in the same zone
const day = (d: Date) => d.toLocaleDateString("en-CA", MANILA);

/** "Today 14:02", "Dec 19, 14:02", or with the year when it is not this one. */
export function when(iso: string, now: number = Date.now()): string {
  const d = new Date(iso);
  const today = day(new Date(now));
  const time = d.toLocaleTimeString("en-GB", { ...MANILA, hour: "2-digit", minute: "2-digit" });
  if (day(d) === today) return `Today ${time}`;
  const year = day(d).slice(0, 4) === today.slice(0, 4) ? undefined : "numeric";
  return `${d.toLocaleDateString("en-US", { ...MANILA, month: "short", day: "numeric", year })}, ${time}`;
}

/** The same, inside a sentence: "Left today 14:02". */
export const at = (iso: string) => when(iso).replace("Today", "today");

/** What a transfer did to one account. sign is 0 when the money is not, or no longer, moved for that account. */
export function effect(t: TransferRow, accountId: number): { label: string; sign: -1 | 0 | 1 } {
  if (t.status === "refused") return { label: "Refused", sign: 0 };
  if (t.status === "rejected") return { label: "Returned", sign: 0 };
  if (t.sender_id === accountId) return { label: t.status === "held" ? "Held" : "Sent", sign: -1 };
  if (t.status === "held") return { label: "Held", sign: 0 };
  return { label: t.sender_kind === "funding" ? "Opening balance" : "Received", sign: 1 };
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
  rolling_sum: "Rolling sum",
  new_account: "New account",
  rapid_in_out: "Rapid in-and-out",
};
