# ときどき画面を見る Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Spec:** `docs/superpowers/specs/2026-12-09-screen-watch-design.md`

## Review Focus
1. 会話中・話している最中・ミュート中・隠れている間は見に行かない。`test_watcher_*`
2. PASS のとき何も言わず、履歴も汚さない。`test_spontaneous_pass_is_silent`
3. 「画面見るのやめて」が「画面見て」（SCREEN）に吸われない。`test_look_toggle_intents`

### Task 1: 設定と見張り役
- `LookConfig(enabled: bool, interval_sec: int, quiet_after_sec: int)`、既定 `(False, 60, 20)`、`config.yaml` は `enabled: true`
- `vtuber/watcher.py`: `class ScreenWatcher(interval_sec, quiet_after_sec, is_idle: Callable[[], bool], on_due: Callable[[], None], clock=time.monotonic)`、`enabled: bool`、`touch()`（やりとりがあった時刻を記録）、`tick() -> bool`（条件がそろえば on_due を呼んで True）、`start()`（1秒ごとに tick するスレッド）
- [ ] テスト → 実装 → Commit `feat: add screen watcher`

### Task 2: 自分から話しかける流れと切り替え
- `Brain.stream_reply` は変えない。`Assistant.look_spontaneously() -> Iterator[str]`: 撮影 → `stream_reply("（ほまれが自分から画面を見て話しかけた）", context, images)` の最初の文が PASS なら閉じて何も yield しない
- `Intent.LOOK_OFF` / `Intent.LOOK_ON`（SCREEN より前）、`Assistant(..., on_watch: Callable[[bool], None])`
- main: `("look", None)` を inbox に入れ、メインで `run_turn(look_spontaneously)`。テキスト入力・発話のたびに `watcher.touch()`
- [ ] テスト → 実装 → 実機確認 → Commit `feat: look at the screen now and then` → develop へマージ
