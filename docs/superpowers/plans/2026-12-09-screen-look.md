# 画面を見る機能 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 「画面」「見て」などの合図で、その瞬間のスクリーンショットを gemma3 に見せて答えさせる。

**Architecture:** `detect_intent` に `Intent.SCREEN` を足し、`Assistant` に `_look` の流れを足す。撮影は注入できる `capture: Callable[[], bytes]`（本番は mss）。`Brain.stream_reply` に `images` を足し、Ollama の user メッセージの `images` に base64 で載せる（履歴には載せない）。

**Tech Stack:** 既存 ＋ mss（スクリーンショット）

**Spec:** `docs/superpowers/specs/2026-12-09-screen-look-design.md`

## Global Constraints

- 合図 `SCREEN_WORDS = ("画面", "見て", "見える", "見れる")`、優先順 ERROR → SEARCH → SCREEN → CHAT
- 先出し「どれどれ。」、撮影失敗「画面が撮れなかったや。」
- 画像は Ollama にだけ送る。履歴・検索APIには入れない
- ブランチ `feat/screen-look`、1ファイル600行以内

## Review Focus

1. 撮影に失敗（画面ロック中・権限など）→ 失敗の一言で終わり、落ちない。Task 2 `test_look_capture_failure`
2. 画像入りのターンのあとも履歴に画像が残らない（次のターンが重くならない）。Task 1 `test_images_sent_but_not_kept_in_history`
3. 「エラー見て」→ ERROR が優先（ログを読む）。Task 2 `test_detect_intent_screen_priority`
4. 「〇〇調べて、画面見て」→ SEARCH が優先（画面の中身は検索に送らない）。同上
5. 撮影できる環境が無い（capture=None）→「画面は見られないや。」。Task 2 `test_look_without_capture`

---

### Task 1: Brain に画像を渡せるようにする

**Files:** Modify `vtuber/brain.py` / Test `tests/test_brain.py`

**Interfaces — Produces:** `stream_reply(user_text: str, context: str | None = None, images: list[bytes] | None = None) -> Iterator[str]` … images があれば送る user メッセージに `"images": [base64文字列…]` を付ける

- [ ] **Step 1: 失敗するテスト**
```python
def test_images_sent_but_not_kept_in_history():
    list(brain.stream_reply("見て", context="画面を見て答えて", images=[b"PNG"]))
    assert requests[0]["messages"][-1]["images"] == [base64.b64encode(b"PNG").decode()]
    assert "images" not in brain.history[0]
    list(brain.stream_reply("次"))
    assert all("images" not in m for m in requests[1]["messages"])
```
- [ ] **Step 2:** FAIL / **Step 3:** 実装 / **Step 4:** 全 PASS / **Step 5:** Commit `feat: let brain send images to the model`

### Task 2: 合図と「見る」流れ、撮影

**Files:** Modify `vtuber/router.py`, `vtuber/assistant.py` / Create `vtuber/screen.py` / Test `tests/test_router.py`, `tests/test_assistant.py`

**Interfaces — Produces:**
- `Intent.SCREEN`、`build_screen_context(user_text: str) -> str`（発言＋「添付の画像はユーザーの今の画面。画面の様子をふまえて1〜3文で答えて。画面に無いことは言わない。」）
- `Assistant(brain, searcher, log_path, show, capture: Callable[[], bytes] | None = None)`
- `capture_screen_png() -> bytes`（`vtuber/screen.py`、mss で主モニター全体を PNG に）

- [ ] **Step 1: 失敗するテスト**
```python
@pytest.mark.parametrize("text,intent", [("今何開いてるか見れる？", Intent.SCREEN), ("見て、今のジャンプ", Intent.SCREEN),
    ("エラー見て", Intent.ERROR), ("Unity調べて、画面見て", Intent.SEARCH), ("今のジャンプ見た？", Intent.CHAT)])
def test_detect_intent_screen_priority(text, intent): ...

def test_look_sends_screenshot(tmp_path):   # capture=lambda: b"PNG"
    assert out == ["どれどれ。", "やっほー。"]
    assert llm_requests[-1]["messages"][-1]["images"] == [base64 of b"PNG"]
    assert search_bodies == []

def test_look_capture_failure(tmp_path):    # capture が OSError
    assert out == ["どれどれ。", "画面が撮れなかったや。"]

def test_look_without_capture(tmp_path):    # capture=None
    assert out == ["画面は見られないや。"]
```
- [ ] **Step 2:** FAIL / **Step 3:** 実装（`pip install mss`、`pyproject.toml` に追加）/ **Step 4:** 全 PASS
- [ ] **Step 5:** `main` で `Assistant(..., capture=capture_screen_png)`、README に「画面を見てもらう」を追記
- [ ] **Step 6: 実機確認** — 声を出さずに `Assistant` を本物の gemma3 で動かし、「今何開いてるか見て」で今のアプリを言い当てるか、先出しと本文の開始時間を計る
- [ ] **Step 7:** Commit `feat: look at the screen on request`、`develop` へマージ
