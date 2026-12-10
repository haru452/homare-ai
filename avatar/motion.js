// アバターのウィンドウの動き（落下・着地・画面内に収める）の計算。Electron に依存しない純粋な関数。
const GRAVITY = 2500; // px/s²

/**
 * state: { x, y, vy, mode }。y はウィンドウの上端、floorY は「立っているときの y」（足元が床に着く位置）。
 * 立っている場所より床が下にある（乗っていたものが消えた）なら落ち始める。
 */
function step(state, dt, floorY) {
  if (state.mode === "stand") {
    if (state.y < floorY) return { ...state, mode: "fall", vy: 0 };
    return state;
  }
  if (state.mode !== "fall") return state;
  const vy = state.vy + GRAVITY * dt;
  const y = state.y + vy * dt;
  if (y >= floorY) return { x: state.x, y: floorY, vy: 0, mode: "stand" };
  return { ...state, y, vy };
}

function clampX(x, width, area) {
  return Math.min(Math.max(x, area.x), area.x + area.width - width);
}

module.exports = { step, clampX, GRAVITY };
