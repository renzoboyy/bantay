import type { Trace } from "./api.ts";
import { peso } from "./api.ts";

/** One line a visitor reads, and the real code and test behind it. lib/steps.test.ts checks both against the source. */
export type Step = { text: string; tone: "ok" | "flag" | "stop"; code: string; test: string };

/** The limits in app/fraud.py. The same test checks them. */
export const LIMITS = { VELOCITY_MAX: 5, NEAR_LIMIT_CENTAVOS: 4_500_000, ROLLING_SUM_CENTAVOS: 10_000_000, NEW_ACCOUNT_CENTAVOS: 1_000_000, IN_OUT_MIN_CENTAVOS: 500_000 };

const CODE: Record<Trace["step"], { code: string; test: string }> = {
  limit: { code: "if not 0 < amount <= LIMIT_CENTAVOS:", test: "test_amount_outside_limit_is_rejected" },
  lock: { code: "SELECT id, balance_centavos FROM accounts WHERE id = ANY(%s) ORDER BY id FOR UPDATE", test: "test_concurrent_transfers_cannot_overdraw" },
  key: { code: "ON CONFLICT (idempotency_key) DO NOTHING RETURNING id", test: "test_same_key_pays_once_and_returns_original" },
  balance: { code: "if balances[from_id] < amount:", test: "test_insufficient_funds_is_saved_as_refused_and_moves_no_money" },
  rules: { code: "flags = fraud.check(facts, amount)", test: "test_several_rules_can_fire_together" },
  post: { code: "_post(cur, transfer_id, from_id, to_id, amount)", test: "test_database_refuses_entries_that_do_not_sum_to_zero" },
};

export function toStep(t: Trace, amount: number): Step {
  const say = (text: string, tone: Step["tone"] = "ok"): Step => ({ text, tone, ...CODE[t.step] });
  switch (t.step) {
    case "limit":
      return amount <= t.limit ? say(`Within the ${peso(t.limit)} limit`) : say(`Over the ${peso(t.limit)} limit, so it stops here`, "stop");
    case "lock":
      return say("Both accounts locked, so nothing else can spend this money");
    case "key":
      return t.seen_before ? say("Already seen, so it is not charged again", "flag") : say("Not a duplicate");
    case "balance":
      return t.balance >= amount ? say(`Balance of ${peso(t.balance)} covers it`) : say(`Balance of ${peso(t.balance)} is not enough, so it stops here`, "stop");
    case "rules":
      return t.fired.length ? say(t.fired.length === 1 ? "One fraud rule fired" : `${t.fired.length} fraud rules fired`, "flag") : say("Five fraud rules checked, none fired");
    case "post":
      return say("Money moved: one entry out, one in, adding up to zero");
  }
}

/** Each fraud rule as a gauge: how close this transfer came, from 0 to 1. */
export function toGauges(t: Extract<Trace, { step: "rules" }>, amount: number) {
  const gauge = (rule: string, label: string, value: string, part: number) => ({ rule, label, value, part: Math.min(1, part), fired: t.fired.includes(rule) });
  const short = (centavos: number) => peso(centavos).replace(".00", "");
  // The rule asks for 80% of what came in, and only once enough has come in.
  const passing = t.received >= LIMITS.IN_OUT_MIN_CENTAVOS ? amount / (t.received * 0.8) : 0;
  return [
    gauge("near_limit", "Near the limit", `${short(amount)} of ${short(LIMITS.NEAR_LIMIT_CENTAVOS)}`, amount / LIMITS.NEAR_LIMIT_CENTAVOS),
    gauge("velocity", "Too many, too fast", `${t.sent} earlier, limit ${LIMITS.VELOCITY_MAX}`, t.sent / LIMITS.VELOCITY_MAX),
    gauge("rolling_sum", "Total in 10 minutes", `${short(t.sent_total + amount)} of ${short(LIMITS.ROLLING_SUM_CENTAVOS)}`, (t.sent_total + amount) / LIMITS.ROLLING_SUM_CENTAVOS),
    gauge("rapid_in_out", "Passing money on", t.received ? `${short(t.received)} in, ${short(amount)} out` : "Nothing just came in", passing),
    gauge("new_account", "Brand-new account", t.is_new ? "Under a day old" : "Over a day old", t.is_new ? amount / LIMITS.NEW_ACCOUNT_CENTAVOS : 0),
  ];
}
