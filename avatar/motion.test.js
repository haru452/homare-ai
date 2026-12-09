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

const { walkStep, chooseWalk, WALK_SPEED } = require("./motion.js");

test("歩くと目的地へ近づき、着いたら立つ", () => {
  const s = walkStep({ x: 100, y: 500, vy: 0, mode: "walk", targetX: 400 }, 1, 500);
  assert.strictEqual(s.x, 100 + WALK_SPEED);
  assert.strictEqual(s.mode, "walk");
  const done = walkStep({ x: 395, y: 500, vy: 0, mode: "walk", targetX: 400 }, 1, 500);
  assert.strictEqual(done.x, 400);
  assert.strictEqual(done.mode, "stand");
});

test("左にも歩ける", () => {
  const s = walkStep({ x: 400, y: 500, vy: 0, mode: "walk", targetX: 100 }, 1, 500);
  assert.strictEqual(s.x, 400 - WALK_SPEED);
});

test("歩いている途中で足場が無くなったら落ちる", () => {
  const s = walkStep({ x: 100, y: 300, vy: 0, mode: "walk", targetX: 400 }, 0.1, 500);
  assert.strictEqual(s.mode, "fall");
});

test("歩き出すかどうかは乱数で決め、目的地は画面内", () => {
  const area = { x: 0, y: 0, width: 1360, height: 728 };
  assert.strictEqual(chooseWalk({ x: 500 }, 270, area, () => 0.9), null); // 歩かない
  const t = chooseWalk({ x: 500 }, 270, area, (() => { const r = [0.1, 0.0]; return () => r.shift(); })());
  assert.ok(t >= 0 && t <= 1360 - 270);
  assert.ok(Math.abs(t - 500) >= 80); // ちょっとだけ動く、はしない
});

const { floorFor, ledgeAreaFor } = require("./motion.js");

test("足元より下で一番高いふちに立つ。無ければタスクバー", () => {
  const ledges = [[100, 600, 300], [0, 1360, 500]];
  // ウィンドウ幅270、高さ450。足元の x はウィンドウ中央
  assert.strictEqual(floorFor(ledges, 200, -200, 270, 450, 728), 300 - 450); // 足元(x=335, y=250)は1つ目のふちより上
  assert.strictEqual(floorFor(ledges, 700, -200, 270, 450, 728), 500 - 450); // 1つ目からははみ出る
  assert.strictEqual(floorFor([], 700, 0, 270, 450, 728), 728 - 450);
});

test("足元より上にあるふちには乗らない（瞬間移動しない）", () => {
  const ledges = [[100, 600, 300]];
  assert.strictEqual(floorFor(ledges, 200, 400 - 450 + 200, 270, 450, 728), 728 - 450);
});

test("ふちの上で歩ける範囲は、足元がふちから落ちない範囲", () => {
  const area = { x: 0, y: 0, width: 1360, height: 728 };
  const a = ledgeAreaFor([[100, 600, 300]], 200, 300 - 450, 270, 450, area);
  assert.deepStrictEqual(a, { x: 100 - 135, y: 0, width: 500 + 270, height: 728 });
  assert.deepStrictEqual(ledgeAreaFor([], 200, 278, 270, 450, area), area);
});
