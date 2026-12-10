const test = require("node:test");
const assert = require("node:assert");
const { step, clampX, GRAVITY } = require("./motion.js");

const area = { x: 0, y: 0, width: 1360, height: 728 };

test("落ちている間は重力で加速する", () => {
  const s = step({ x: 100, y: 0, vy: 0, mode: "fall" }, 0.1, 500);
  assert.strictEqual(s.mode, "fall");
  assert.ok(Math.abs(s.vy - GRAVITY * 0.1) < 1e-6);
  assert.ok(s.y > 0);
});

test("床に着いたら立つ", () => {
  const s = step({ x: 100, y: 490, vy: 800, mode: "fall" }, 0.1, 500);
  assert.deepStrictEqual(s, { x: 100, y: 500, vy: 0, mode: "stand" });
});

test("立っているときは動かない", () => {
  const before = { x: 100, y: 500, vy: 0, mode: "stand" };
  assert.deepStrictEqual(step(before, 0.1, 500), before);
});

test("床が上に動いたら（下にあったものが消えたら）落ち始める", () => {
  const s = step({ x: 100, y: 300, vy: 0, mode: "stand" }, 0.1, 500);
  assert.strictEqual(s.mode, "fall");
});

test("画面の外に出ない", () => {
  assert.strictEqual(clampX(-50, 270, area), 0);
  assert.strictEqual(clampX(1300, 270, area), 1360 - 270);
  assert.strictEqual(clampX(500, 270, area), 500);
});

