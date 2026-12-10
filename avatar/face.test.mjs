import test from "node:test";
import assert from "node:assert";
import { matrixToAngles, faceToHead, blinkFrom, smooth, LIMITS } from "./face.js";

// MediaPipe の行列は 4x4 の列優先（column-major）。r[行][列] の回転行列から作る
function colMajor(r) {
  const m = new Array(16).fill(0);
  for (let row = 0; row < 3; row++) for (let col = 0; col < 3; col++) m[col * 4 + row] = r[row][col];
  m[15] = 1;
  return m;
}
const near = (a, b) => Math.abs(a - b) < 1e-6;

test("正面を向いていれば角度はすべて0", () => {
  const a = matrixToAngles(colMajor([[1, 0, 0], [0, 1, 0], [0, 0, 1]]));
  assert.ok(near(a.yaw, 0) && near(a.pitch, 0) && near(a.roll, 0));
});

test("縦軸まわりの回転は yaw になる", () => {
  const t = 0.3, c = Math.cos(t), s = Math.sin(t);
  const a = matrixToAngles(colMajor([[c, 0, s], [0, 1, 0], [-s, 0, c]]));
  assert.ok(near(a.yaw, t) && near(a.pitch, 0) && near(a.roll, 0));
});

test("横軸まわりの回転は pitch になる", () => {
  const t = 0.2, c = Math.cos(t), s = Math.sin(t);
  const a = matrixToAngles(colMajor([[1, 0, 0], [0, c, -s], [0, s, c]]));
  assert.ok(near(a.pitch, t) && near(a.yaw, 0) && near(a.roll, 0));
});

test("前後軸まわりの回転は roll になる", () => {
  const t = -0.25, c = Math.cos(t), s = Math.sin(t);
  const a = matrixToAngles(colMajor([[c, -s, 0], [s, c, 0], [0, 0, 1]]));
  assert.ok(near(a.roll, t) && near(a.yaw, 0) && near(a.pitch, 0));
});

test("首の角度は上限で止まる（首が折れない）", () => {
  const h = faceToHead({ yaw: 3, pitch: -3, roll: 3 });
  assert.strictEqual(Math.abs(h.yaw), LIMITS.yaw);
  assert.strictEqual(Math.abs(h.pitch), LIMITS.pitch);
  assert.strictEqual(Math.abs(h.roll), LIMITS.roll);
});

test("鏡のように左右が反転する（pitch はそのまま）", () => {
  const h = faceToHead({ yaw: 0.2, pitch: 0.1, roll: 0.1 });
  assert.ok(near(h.yaw, -0.2) && near(h.pitch, 0.1) && near(h.roll, -0.1));
});

test("まばたき: 半目くらいまでは開いたまま、しっかり閉じたら1", () => {
  assert.strictEqual(blinkFrom(0.1), 0);
  assert.strictEqual(blinkFrom(0.9), 1);
  const mid = blinkFrom(0.55);
  assert.ok(mid > 0 && mid < 1);
});

test("なめらかにする: 目標に近づくが行き過ぎない", () => {
  const v = smooth(0, 1, 1 / 30, 12);
  assert.ok(v > 0 && v < 1);
  assert.strictEqual(smooth(0.5, 0.5, 1 / 30, 12), 0.5);
});
