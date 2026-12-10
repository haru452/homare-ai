# 配信モード Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `python -m vtuber.main --stream` で、話した言葉をひまりの声で読み上げ、アバターが口パクする。

**Architecture:** 新しい `vtuber/stream.py` に、VOICEVOX だけの準備（`prepare_stream`）、順番に読み上げるループ（`stream_loop`）、ミュート切り替え（`make_toggle_mute`）、全体をつなぐ `run_stream` を置く。`main.py` は `--stream` を見て `run_stream` に任せるだけ。聞き取りは既存の `build_listener`、再生と口パクは既存の `Player` と `start_avatar` を使う。

**Tech Stack:** Python 3, httpx, pytest（既存のまま。新しい依存なし）

**Spec:** `docs/superpowers/specs/2026-12-10-stream-mode-design.md`

## Global Constraints
- 配信モードでは Ollama に一度もつながらない
- 録画に入るので、配信モードでは決まり文句（「ミュートするね」「またね」）を声に出さない
- 1ファイル600行以内

## Review Focus
- 読み上げ中に次の文が来る → 前の文を切らず、順番に読む（`test_stream_loop_plays_in_order`）
- 読み上げられない文（絵文字だけ・空）→ 飛ばして続ける（`test_stream_loop_skips_empty_after_cleaning`）
- VOICEVOX の合成や再生が1回失敗 → エラーを出して次の文へ（`test_stream_loop_survives_tts_error`）
- マイクが止まっている時のミュート → 声は出さずに知らせるだけ（`test_toggle_mute_when_listener_dead`）
- VOICEVOX が起動していない → 案内を出して終わる（`test_prepare_stream_reports_voicevox_down`）

---

### Task 1: 配信モードの中身（`vtuber/stream.py`）

**Files:**
- Create: `vtuber/stream.py`
- Test: `tests/test_stream.py`

**Interfaces:**
- Produces:
  - `prepare_stream(vv: Voicevox, speaker_id: int) -> list[str]` — `vv.version()` と `vv.initialize_speaker()`。失敗時のメッセージは main.py と同じ文言（「VOICEVOXが起動していません。VOICEVOXアプリを起動してください。」／「話者ID {id} を準備できませんでした。config.yaml の speaker_id を確認してください。」）
  - `stream_loop(inbox: queue.Queue, synthesize: Callable[[str], bytes], play: Callable[[bytes], None], log: Callable[[str], None]) -> None` — `("text", str)` を `clean_for_speech` してから合成・再生。`("exit", None)` で戻る。例外は `log(f"[エラー] {e}")` して続ける
  - `make_toggle_mute(listener, log) -> Callable[[], None]` — `listener.alive` が False なら `log("[マイクが止まっているので、ミュートは切り替えられません]")`。それ以外は反転して `log("[ミュート中]")` / `log("[ミュート解除]")`

- [ ] **Step 1: テストを書く**（`tests/test_stream.py`）
  - `test_stream_loop_plays_in_order`: inbox に text "一" "二" と exit を入れ、synthesize を `lambda t: t.encode()` にすると play が `[b"一", b"二"]` の順
  - `test_stream_loop_skips_empty_after_cleaning`: text "😀" は synthesize されない
  - `test_stream_loop_survives_tts_error`: 1文目で synthesize が `TtsError` を投げても2文目は再生され、log に "[エラー]" で始まる行
  - `test_toggle_mute_flips_and_logs`: 偽の listener（alive=True, muted=False）で2回呼ぶ → log が `["[ミュート中]", "[ミュート解除]"]`
  - `test_toggle_mute_when_listener_dead`: alive=False → muted は変わらず、止まっている旨の log
  - `test_prepare_stream_reports_voicevox_down`: VOICEVOX が ConnectError → VOICEVOX の案内1件
  - `test_prepare_stream_never_calls_ollama`: MockTransport で全リクエストの host を記録し、`ollama` を含まない（VOICEVOX は正常応答）。戻り値 `[]`
- [ ] **Step 2: 失敗を確認** `.venv/Scripts/python -m pytest tests/test_stream.py -q` → ImportError
- [ ] **Step 3: 上の3関数を実装**
- [ ] **Step 4: 通ることを確認** 同じコマンドで全部 PASS
- [ ] **Step 5: Commit** `feat: add stream mode speech loop`

### Task 2: 起動をつなぐ（`run_stream` と `--stream`）

**Files:**
- Modify: `vtuber/stream.py`（`run_stream(cfg: Config, avatar_dir: Path) -> None` を追加）
- Modify: `vtuber/main.py`（`--stream` 引数。設定を読んだ直後、`check_services` より前に `run_stream(cfg, ROOT / "avatar")` して return）
- Modify: `README.md`（「配信モード」の節）

**Interfaces:**
- Consumes: Task 1 の3関数、`build_listener`（main.py）、`start_avatar`、`Player`、`Voicevox`、`start_mute_hotkey`

`run_stream` の流れ: Voicevox 準備（問題あれば表示して `sys.exit(1)`）→ アバター起動（失敗理由は表示して続ける）→ Player（on_level をアバターの口へ）→ `build_listener(cfg.voice, on_speech_start=lambda: None, on_text=...)`、on_text は `あなた: 〜` を表示して inbox へ → ミュートキー登録 → キーボード読み取りスレッド（`exit` / EOF で exit）→ `配信モード: 準備できたよ（話すとひまりの声で読み上げます。{hotkey} でミュート、終わるときは exit）` を表示 → `stream_loop` → KeyboardInterrupt も終了扱い → `avatar.close()`。

- [ ] **Step 1: 全テストが通ることを確認** `.venv/Scripts/python -m pytest -q`（run_stream は実機依存なので単体テストは書かない。Task 1 で中身は押さえ済み）
- [ ] **Step 2: 実機で確認** `--stream` で起動 → `こんにちは` と打つ／話すと声が出てアバターの口が動く → `exit` で「またね」無しに終わる
- [ ] **Step 3: Commit** `feat: add --stream mode for voice-over streaming`
