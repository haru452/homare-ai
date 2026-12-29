// 着替え: VRM ファイルの extras.wardrobe（服の名前と、着るときに見せる部品の一覧）を読む計算。ブラウザにも Node にも依存しない。
// 着替えのデータが無い VRM では null になり、何も変わらない。

export function readWardrobe(json) {
  const outfits = json?.extras?.wardrobe?.outfits;
  if (!Array.isArray(outfits)) return null;
  const good = outfits.filter((o) => typeof o?.name === "string" && Array.isArray(o.show));
  return good.length ? good : null;
}

/** 服の名前 → { 部品の名前: 見せるか }。どの服にも出てこない部品（顔や髪）は含めない。知らない服なら null。 */
export function partsFor(outfits, name) {
  const outfit = outfits.find((o) => o.name === name);
  if (!outfit) return null;
  const parts = {};
  for (const o of outfits) for (const part of o.show) parts[part] = outfit.show.includes(part);
  return parts;
}
