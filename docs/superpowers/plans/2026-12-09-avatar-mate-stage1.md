# アバター段階1（全身・ドラッグ・落下） Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Spec:** `docs/superpowers/specs/2026-12-09-avatar-mate-design.md`

JavaScript 側には自動テストの仕組みが無いので、動きの計算（落下・着地）は `avatar/motion.js` に純粋な関数として切り出し、`node --test` で確かめる。見た目と操作は実機（スクリーンショットとマウス操作の再現）で確認する。

### Task 1: 動きの計算（motion.js）
- `step(state, dt, floorY) -> state`: `{x, y, vy, mode}`。mode が "fall" のとき重力 2500px/s² で落ち、floorY に着いたら mode "stand"、vy 0
- `clampX(x, width, area) -> x`
- [ ] `avatar/motion.test.js`（落ちる・着地する・止まっているときは動かない・画面外に出ない）→ 実装 → `node --test avatar/` PASS → Commit `feat: add avatar motion math`

### Task 2: 全身表示・30コマ・ポーズ
- renderer: 全身が収まるカメラ。30コマ/秒。`pose` 命令（stand/held/fall）で体の形を変える（held: 足ぶらぶら・腕少し上げ、fall: 腕を上げる）
- [ ] スクリーンショットで全身を確認、GPU 使用率を測る → Commit `feat: show the whole avatar body`

### Task 3: ドラッグと落下
- main: `setIgnoreMouseEvents(true, {forward: true})`。renderer がマウス位置の画素の不透明度を調べ、体の上なら `hover:true` を送る → main がクリックを受け取る。mousedown で `drag-start`（つかんだ位置）、mouseup で `drag-end`
- main: ドラッグ中は16msごとにカーソル位置へウィンドウを動かす。放したら motion.step で落下、タスクバー上（workArea の下端）に着地
- [ ] 実機: Python からマウスを動かしてドラッグを再現し、スクリーンショットで「つまむ→放す→着地」を確認。体以外のクリックが後ろへ通ることも確認 → Commit `feat: drag and drop the avatar` → develop へマージ
