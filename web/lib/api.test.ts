import assert from "node:assert/strict";
import { test } from "node:test";
import { peso, toCentavos } from "./api.ts";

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
