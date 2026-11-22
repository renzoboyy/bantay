import assert from "node:assert/strict";
import { test } from "node:test";
import { age, peso, scorePct, toCentavos } from "./api.ts";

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
