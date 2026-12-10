// 顔の読み取り結果（MediaPipe）を、アバターの首の角度・まばたきに直す計算。ブラウザにも Node にも依存しない。

// 首を回しすぎないための上限（ラジアン）
export const LIMITS = { yaw: 0.7, pitch: 0.5, roll: 0.5 };

// 鏡のように動かす（自分が右を向くと、画面のほまれも画面の右側を向く）。
// 実機で向きが逆だったら、ここの符号だけを変える
const SIGN = { yaw: -1, pitch: 1, roll: -1 };

const clamp = (v, lim) => Math.max(-lim, Math.min(lim, v));

/** 4x4 の列優先の行列（facialTransformationMatrixes の data）から、顔の向き（ラジアン）を取り出す。 */
export function matrixToAngles(m) {
  const r = (row, col) => m[col * 4 + row];
  return {
    yaw: Math.atan2(r(0, 2), r(2, 2)),
    pitch: Math.asin(Math.max(-1, Math.min(1, -r(1, 2)))),
    roll: Math.atan2(r(1, 0), r(1, 1)),
  };
}

/** 顔の向き → アバターの首の向き（鏡写し・上限つき）。 */
export function faceToHead(a) {
  return {
    yaw: clamp(SIGN.yaw * a.yaw, LIMITS.yaw),
    pitch: clamp(SIGN.pitch * a.pitch, LIMITS.pitch),
    roll: clamp(SIGN.roll * a.roll, LIMITS.roll),
  };
}

/** まぶたの閉じ具合のスコア（0〜1）→ まばたきの強さ。半目くらいまでは開いたままにする。 */
export function blinkFrom(score) {
  const OPEN = 0.35, CLOSED = 0.75;
  return Math.max(0, Math.min(1, (score - OPEN) / (CLOSED - OPEN)));
}

/** prev を target へ近づける（rate が大きいほど速い）。フレームの間隔が変わっても同じ速さになる。 */
export function smooth(prev, target, dt, rate) {
  return prev + (target - prev) * (1 - Math.exp(-rate * dt));
}
