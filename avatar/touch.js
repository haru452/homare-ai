// クリックが「頭をさわった」かどうかを決める計算。ブラウザにも Node にも依存しない。

export const TAP_MAX_MOVE = 6; // これ以上動かしたら、つまんで動かしたとみなす（px）
export const TAP_MAX_MS = 400; // これより長く押したら、さわったのではなくつまんだとみなす
export const HEAD_CENTER_UP = 0.08; // 頭のボーン（首のつけ根あたり）から頭の真ん中までの高さ（m）
export const HEAD_RADIUS = 0.13; // 頭の半径（m）。髪のぶん少し大きめ

export function isTap(down, up) {
  return Math.hypot(up.x - down.x, up.y - down.y) <= TAP_MAX_MOVE && up.t - down.t <= TAP_MAX_MS;
}

// head は画面上の頭の真ん中 {x, y} と半径 r（px）
export function onHead(point, head) {
  if (!head) return false;
  return Math.hypot(point.x - head.x, point.y - head.y) <= head.r;
}

// 3D の位置（カメラで -1〜1 に投影したもの）を、ウィンドウの px に直す
export function ndcToPixels(ndc, width, height) {
  return { x: ((ndc.x + 1) / 2) * width, y: ((1 - ndc.y) / 2) * height };
}
