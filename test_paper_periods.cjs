const assert = require("node:assert/strict");
const {bounds, calculate} = require("./dist/paper-returns.js");

const history = [
  {date: "2026-12-09", equity: 112, daily_pnl: 12},
  {date: "2026-12-10", equity: 101, daily_pnl: -11},
  {date: "2026-12-11", equity: 107, daily_pnl: 6}
];
const single = calculate(history, "2026-12-10", "2026-12-10");
assert.equal(single.pnl, -11);
assert.ok(Math.abs(single.percent - (-11 / 112 * 100)) < 1e-10);
const full = calculate(history, "2026-11-01", "2026-12-11");
assert.equal(full.first, "2026-12-09");
assert.equal(full.base, 100);
assert.equal(full.pnl, 7);
assert.ok(Math.abs(full.percent - 7) < 1e-10);
assert.equal(calculate(history, "2026-12-12", "2026-12-13"), null);
assert.equal(calculate([{...history[0], daily_pnl: null}], "", "2026-12-11"), null);
assert.equal(calculate([{...history[0], equity: null}, history[1]], "", "2026-12-11"), null);
assert.deepEqual(bounds("7", "2026-01-04"), ["2025-12-29", "2026-01-04"]);
assert.deepEqual(bounds("month", "2026-12-11"), ["2026-12-01", "2026-12-11"]);
assert.deepEqual(bounds("year", "2026-12-11"), ["2026-01-01", "2026-12-11"]);
