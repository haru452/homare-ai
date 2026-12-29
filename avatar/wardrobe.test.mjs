import test from "node:test";
import assert from "node:assert/strict";
import { readWardrobe, partsFor } from "./wardrobe.js";

const json = {
  extras: { wardrobe: { outfits: [{ name: "いつもの服", show: ["Bow", "Usual"] }, { name: "地雷系", show: ["Jirai"] }] } },
};

test("着替えのデータが無い VRM は null", () => {
  assert.equal(readWardrobe({}), null);
  assert.equal(readWardrobe({ extras: { wardrobe: { outfits: [] } } }), null);
});

test("選んだ服の部品だけを見せる", () => {
  const outfits = readWardrobe(json);
  assert.deepEqual(partsFor(outfits, "いつもの服"), { Bow: true, Usual: true, Jirai: false });
  assert.deepEqual(partsFor(outfits, "地雷系"), { Bow: false, Usual: false, Jirai: true });
});

test("知らない服なら null（今の服のまま）", () => {
  assert.equal(partsFor(readWardrobe(json), "水着"), null);
});
