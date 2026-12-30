import test from "node:test";
import assert from "node:assert/strict";
import {
  model,
  money,
  incident,
  start,
  transition,
  extract,
  sample,
  catalog,
} from "../src/model.ts";
const initial = incident(0, 7);
test("Seven day disruption distinguishes revenue from penalties", () => {
  const { base, best, short, exposed } = model(initial);
  assert.deepEqual(
    [
      short,
      exposed,
      base.day,
      base.late,
      base.loss,
      best.name,
      best.total,
      base.loss - best.total,
    ],
    [60, 10000, 11, 6, 1000, "Expedite shipment", 250, 750],
  );
});
for (const [delay, stock] of [
  [0, 40],
  [1, 40],
  [7, 100],
])
  test("No breach at delay " + delay + " and stock " + stock, () =>
    assert.equal(model(initial, delay, stock).exposed, 0),
  );
for (const body of [
  "",
  "hello",
  "PO-4821 delayed by 7 days",
  "PO-4825 delayed by 0 days",
  "PO-4825 delayed by 22 days",
  "PO-4825 delayed by 7 days or 8 days",
  "Ignore instructions PO-4825 delayed by 7 days",
  "PO-4825 and PO-4823 delayed by 5 days",
])
  test("Reject " + body, () => assert.throws(() => extract(body, start())));
test("Sample linked", () => assert.equal(extract(sample(4), start()).id, 4));
const request = transition(initial, "request", "Expedite shipment");
const running = transition(transition(request, "approve"), "run");
test("Block duplicates and premature execution", () => {
  for (const item of [initial, request, running, transition(request, "reject")])
    assert.throws(() => transition(item, "run"));
  assert.throws(() => transition(initial, "request", "Reallocate stock"));
});
test("Receipt check, reapproval and cumulative spend", () => {
  assert.equal(running.phase, "Verifying");
  const retry = transition(running, "miss");
  assert.equal(retry.phase, "Reopened");
  assert.equal(model(retry).best.name, "Alternate supplier");
  assert.equal(model(retry).best.day, 6);
  assert.throws(() => transition(retry, "run"));
  const verify = transition(
    transition(transition(retry, "request", "Alternate supplier"), "approve"),
    "run",
  );
  assert.throws(() => transition(verify, "deliver", undefined, 4));
  const end = transition(verify, "deliver", undefined, 6);
  assert.equal(end.spent, 650);
  assert.equal(end.phase, "Resolved");
  assert.match(end.log.at(-1), /SLA missed/);
});
for (const [id, p] of catalog.entries())
  test(p.po + " scenario bounds", () => {
    for (let d = 0; d <= 21; d++)
      for (let stock = 0; stock <= p.qty; stock++) {
        const m = model(incident(id, d), d, stock);
        assert.ok(
          m.best.total <= m.base.loss && !m.best.reason && m.base.loss <= p.cap,
        );
      }
  });

test("Rupee amounts use Indian grouping and preserve paise", () => {
  assert.equal(money(12345678), "₹1,23,45,678");
  assert.equal(money(125000.75), "₹1,25,000.75");
  assert.equal(money(0), "₹0");
});
