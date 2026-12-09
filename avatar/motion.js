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

const WALK_SPEED = 70; // px/s
const WALK_CHANCE = 0.35; // 考えるたびに歩き出す確率
const MIN_WALK = 80; // これより近い目的地には歩かない

/** 目的地 targetX に向かって歩く。足場が無くなったら落ちる。 */
function walkStep(state, dt, floorY) {
  if (state.y < floorY) return { ...state, mode: "fall", vy: 0 };
  const dir = Math.sign(state.targetX - state.x);
  const x = state.x + dir * WALK_SPEED * dt;
  if (dir === 0 || Math.sign(state.targetX - x) !== dir) {
    return { x: state.targetX, y: state.y, vy: 0, mode: "stand" };
  }
  return { ...state, x };
}

/** 立っているときに「歩き出すか」を決める。歩くなら目的地の x、歩かないなら null。 */
function chooseWalk(state, width, area, rand = Math.random) {
  if (rand() > WALK_CHANCE) return null;
  const min = area.x;
  const max = area.x + area.width - width;
  let target = min + rand() * (max - min);
  if (Math.abs(target - state.x) < MIN_WALK) {
    target = state.x + (target >= state.x ? MIN_WALK : -MIN_WALK);
  }
  target = Math.min(Math.max(target, min), max);
  return Math.abs(target - state.x) >= MIN_WALK ? target : null;
}

/**
 * 足元より下（または同じ高さ）で一番高いふちを床にする。ふちが無ければタスクバー（bottom）。
 * ledges: [[x1, x2, y], ...]。戻り値は「立っているときのウィンドウ上端の y」。
 */
function floorFor(ledges, x, y, width, height, bottom) {
  const feetX = x + width / 2;
  const feetY = y + height;
  let best = bottom;
  for (const [x1, x2, ly] of ledges) {
    if (x1 <= feetX && feetX <= x2 && ly >= feetY - 2 && ly < best) best = ly;
  }
  return best - height;
}

/** 今立っているふちの上で、足元が落ちずに歩ける範囲（chooseWalk / clampX 用の area）。 */
function ledgeAreaFor(ledges, x, y, width, height, area) {
  const feetX = x + width / 2;
  const feetY = y + height;
  for (const [x1, x2, ly] of ledges) {
    if (Math.abs(ly - feetY) <= 2 && x1 <= feetX && feetX <= x2) {
      return { x: x1 - width / 2, y: area.y, width: x2 - x1 + width, height: area.height };
    }
  }
  return area;
}

function clampX(x, width, area) {
  return Math.min(Math.max(x, area.x), area.x + area.width - width);
}

module.exports = { step, clampX, walkStep, chooseWalk, floorFor, ledgeAreaFor, GRAVITY, WALK_SPEED };
