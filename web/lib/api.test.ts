import assert from "node:assert/strict";
import { test } from "node:test";
import { age, effect, peso, scorePct, toCentavos, when } from "./api.ts";
import type { TransferRow } from "./api.ts";

test("toCentavos parses peso amounts into whole centavos", () => {
  assert.equal(toCentavos("5000"), 500000);
  assert.equal(toCentavos("1,250.50"), 125050);
  assert.equal(toCentavos("0.5"), 50);
  assert.equal(toCentavos("19.99"), 1999); // 19.99 * 100 is 1998.9999999999998 in floats
  assert.equal(toCentavos(" 48,000 "), 4800000);
});

test("toCentavos rejects anything that is not a peso amount", () => {
  for (const bad of ["", "abc", "-5", "1.234", "1e3", "5 000", "."]) assert.equal(toCentavos(bad), null, bad);
});

test("peso formats centavos for display", () => {
  assert.equal(peso(500000), "₱5,000.00");
  assert.equal(peso(1999), "₱19.99");
  assert.equal(peso(5), "₱0.05");
});

test("age shows how long a case has waited", () => {
  const now = Date.parse("2026-11-22T12:00:00Z");
  assert.equal(age("2026-11-19T08:00:00Z", now), "3d 4h");
  assert.equal(age("2026-11-22T09:55:00Z", now), "2h 5m");
  assert.equal(age("2026-11-22T11:45:00Z", now), "15m");
  assert.equal(age("2026-11-22T11:59:30Z", now), "<1m");
  assert.equal(age("2026-11-22T12:05:00Z", now), "<1m"); // clock skew never shows a negative age
});

test("scorePct shows a whole percentage, or a dash when unscored", () => {
  assert.equal(scorePct(0.876), "88%");
  assert.equal(scorePct(null), "—");
});

test("when shows Manila time, and the year only when it differs", () => {
  const now = Date.parse("2026-12-22T01:00:00Z"); // 09:00 in Manila
  assert.equal(when("2026-12-21T17:30:00Z", now), "Today 01:30"); // still the 21st in UTC
  assert.equal(when("2026-12-19T01:41:00Z", now), "Dec 19, 09:41");
  assert.equal(when("2025-12-19T01:41:00Z", now), "Dec 19, 2025, 09:41");
});

test("effect says what a transfer did to one account", () => {
  const t = (status: string, sender_kind = "customer") => ({ status, sender_kind, sender_id: 1, receiver_id: 2 }) as TransferRow;
  assert.deepEqual(effect(t("completed"), 1), { label: "Sent", sign: -1 });
  assert.deepEqual(effect(t("completed"), 2), { label: "Received", sign: 1 });
  assert.deepEqual(effect(t("held"), 1), { label: "Held", sign: -1 }); // it has already left the sender
  assert.deepEqual(effect(t("held"), 2), { label: "Held", sign: 0 }); // and has not reached the receiver
  assert.deepEqual(effect(t("rejected"), 1), { label: "Returned", sign: 0 });
  assert.deepEqual(effect(t("refused"), 1), { label: "Refused", sign: 0 });
  assert.deepEqual(effect(t("completed", "funding"), 2), { label: "Opening balance", sign: 1 });
});
