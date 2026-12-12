import test from "node:test";
import assert from "node:assert";
import { isTap, onHead, ndcToPixels } from "./touch.js";

test("ほとんど動かさずすぐ離したら、さわった", () => {
  assert.ok(isTap({ x: 100, y: 50, t: 0 }, { x: 103, y: 52, t: 150 }));
});

test("動かしたら、つまんで動かした", () => {
  assert.ok(!isTap({ x: 100, y: 50, t: 0 }, { x: 140, y: 50, t: 150 }));
});

test("長く押したら、つまんだ", () => {
  assert.ok(!isTap({ x: 100, y: 50, t: 0 }, { x: 100, y: 50, t: 900 }));
});

test("頭の円の中だけ頭", () => {
  const head = { x: 135, y: 60, r: 30 };
  assert.ok(onHead({ x: 140, y: 70 }, head));
  assert.ok(!onHead({ x: 135, y: 200 }, head)); // 体
  assert.ok(!onHead({ x: 140, y: 70 }, null)); // 頭のボーンが無いVRM
});

test("投影した位置をpxに直す（真ん中と左上）", () => {
  assert.deepStrictEqual(ndcToPixels({ x: 0, y: 0 }, 270, 450), { x: 135, y: 225 });
  assert.deepStrictEqual(ndcToPixels({ x: -1, y: 1 }, 270, 450), { x: 0, y: 0 });
});
