import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import type { Trace } from "./api.ts";
import { LIMITS, toGauges, toStep } from "./steps.ts";

const repo = new URL("../../", import.meta.url);
const read = (path: string) => readFileSync(new URL(path, repo), "utf8");

const RULES = { step: "rules", sent: 0, refused: 0, sent_total: 0, received: 0, is_new: false, fired: [] as string[] } as const;
const ALL: Trace[] = [{ step: "limit", amount: 100, limit: 5_000_000 }, { step: "lock" }, { step: "key", seen_before: false }, { step: "balance", balance: 100, amount: 100 }, { ...RULES }, { step: "post" }];

test("the code and tests shown to visitors are the real ones", () => {
  const ledger = read("app/ledger.py");
  const tests = readdirSync(new URL("tests/", repo)).filter((f) => f.endsWith(".py")).map((f) => read(`tests/${f}`)).join("\n");
  for (const t of ALL) {
    const step = toStep(t, 100);
    assert.ok(ledger.includes(step.code), step.code);
    assert.ok(tests.includes(`def ${step.test}(`), step.test);
  }
});

test("the gauges use the limits the server uses", () => {
  const fraud = read("app/fraud.py");
  for (const [name, value] of Object.entries(LIMITS)) assert.equal(Number(new RegExp(`^${name} = ([\\d_]+)`, "m").exec(fraud)?.[1].replaceAll("_", "")), value, name);
});

test("a step says whether the ledger went on, stopped or flagged", () => {
  assert.equal(toStep({ step: "limit", amount: 5_000_001, limit: 5_000_000 }, 5_000_001).tone, "stop");
  assert.equal(toStep({ step: "balance", balance: 99, amount: 100 }, 100).tone, "stop");
  assert.equal(toStep({ step: "key", seen_before: true }, 100).tone, "flag");
  assert.equal(toStep({ ...RULES, fired: ["velocity"] }, 100).tone, "flag");
});

test("a gauge is full when its rule fires, and never overflows", () => {
  const t = { ...RULES, sent: 5, sent_total: 9_000_000, received: 5_000_000, is_new: true };
  for (const g of toGauges(t, 4_800_000)) assert.equal(g.part, 1, g.rule);
  assert.ok(toGauges({ ...RULES }, 50_000).every((g) => g.part < 1 && !g.fired));
});
