# M2 声で話せる Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** マイクで話すとひまりが返事をし、話している最中に話しかけると止まり、Alt+Vでミュートできるようにする。

**Architecture:** マイク音声を 512 サンプル（16kHz で 32ms）ずつ silero-vad（faster-whisper 同梱の ONNX）に通し、`Segmenter` が「話し始め」「1発話ぶんの音声」を判定する。発話は faster-whisper で文字にして、キーボード入力と同じ順番待ちの列に入れる。メインスレッドは列から取り出して既存の `run_turn(assistant.respond, …)` を回す。話し始めを検知したらターンの `cancel` を立てて再生を止める。

**Tech Stack:** 既存 ＋ faster-whisper 1.2（`large-v3-turbo`, cuda, `int8_float16`）、onnxruntime（VAD）、pynput（グローバルホットキー）、nvidia-cublas-cu12 / nvidia-cudnn-cu12（CUDA の DLL）

**Spec:** `docs/superpowers/specs/2026-12-09-m2-voice-conversation-design.md`

## 事前調査で分かったこと（2026-12-09）

- faster-whisper / ctranslate2 4.9.2 は Python 3.14 + RTX 5060 Ti で CUDA 動作する。DLL は pip の `nvidia-cublas-cu12`・`nvidia-cudnn-cu12` の `bin` を `os.add_dll_directory` で足せば読める
- 初回の文字起こしは34秒（GPU向けの初回コンパイル）、2回目以降は約0.2秒 → **起動時に空打ちが必須**。モデルの初回ダウンロードは約76秒
- VAD は `faster_whisper/assets/silero_vad_v6.onnx`。入力 `input: (N, 576)`（直前フレーム末尾64サンプル＋今回512サンプル）、`h`, `c: (1,1,128)`、出力 `speech_probs`, `hn`, `cn`
- gemma3:12b ＋ Whisper ＋ VOICEVOX(GPU) で VRAM 約12GB 使用

## Global Constraints

- 話し終わり判定: 無音 **700ms**（`voice.end_silence_ms`）、発話とみなす最短 **300ms**（`voice.min_speech_ms`）、VAD のしきい値 0.5
- 1発話の最長 30 秒（超えたらそこで区切る）
- ミュートキー既定 `alt+v`（`voice.mute_hotkey`）。切り替え時に「ミュートするね。」「聞いてるよ。」
- さえぎり: ひまりの再生中に話し始めを検知したら再生を止め、残りの文は捨て、履歴には話し終えた文までを残す
- STT 既定 `large-v3-turbo` / `int8_float16`、`config.yaml` で変更可。`voice.enabled: false` ならM1と同じキーボードだけで動く
- 話し終わりから最初の声まで5秒以内、さえぎりは1秒以内に止まる
- 1ファイル600行以内、ブランチ `feat/m2-voice`

## Review Focus

1. マイクが無い・使用中で開けない → 「マイクを開けませんでした」と出してキーボードだけで続ける。Task 6 `test_build_listener_falls_back_when_mic_fails`
2. 無音・雑音から Whisper が決まり文句を出す（「ご視聴ありがとうございました」）→ 捨てる。Task 3 `test_is_noise_text_*`
3. 打鍵音のような短い音 → 発話にしない。Task 2 `test_short_blip_is_ignored`
4. ひまりが返事を作っている途中（まだ声が出る前）に話しかける → そのターンを捨てて新しい発話に答える。Task 4 `test_cancel_before_first_audio_plays_nothing`
5. ミュート中に話した音声 → 一切処理しない（ミュート解除の瞬間に古い音声が流れ込まない）。Task 5 `test_muted_frames_are_dropped_and_segmenter_reset`

---

### Task 1: 設定・依存・CUDA の準備

**Files:** Modify `vtuber/config.py`, `config.yaml`, `pyproject.toml` / Create `vtuber/cuda_paths.py` / Test `tests/test_config.py`

**Interfaces — Produces:**
- `@dataclass(frozen=True) VoiceConfig(enabled: bool, stt_model: str, compute_type: str, end_silence_ms: int, min_speech_ms: int, mute_hotkey: str)`、`Config.voice: VoiceConfig = VoiceConfig(False, "large-v3-turbo", "int8_float16", 700, 300, "alt+v")`（セクションが無いYAMLは既定値）
- `add_nvidia_dll_dirs() -> list[str]` … `nvidia.cublas` / `nvidia.cudnn` パッケージの `bin` を `os.add_dll_directory` に足し、足したパスを返す。パッケージが無ければ `[]`

`config.yaml` に追加:
```yaml
voice:
  enabled: true
  stt_model: large-v3-turbo   # 重ければ small
  compute_type: int8_float16
  end_silence_ms: 700         # この長さ黙ったら話し終わり
  min_speech_ms: 300          # これより短い音は無視（打鍵音・咳）
  mute_hotkey: alt+v
```

- [ ] **Step 1: 失敗するテスト** — `test_load_config_reads_voice_section`（上の値がすべて読める）、`test_load_config_without_voice_section_uses_defaults`（`enabled is False`, `mute_hotkey == "alt+v"`）
- [ ] **Step 2:** FAIL を確認 / **Step 3:** 実装（`pyproject.toml` の依存に `faster-whisper`, `pynput`, `nvidia-cublas-cu12`, `nvidia-cudnn-cu12>=9,<10` を追加）/ **Step 4:** 全 PASS
- [ ] **Step 5:** Commit `feat: add voice settings and CUDA DLL setup`

---

### Task 2: 発話区間の判定（VAD と Segmenter）

**Files:** Create `vtuber/vad.py`, `vtuber/segmenter.py` / Test `tests/test_vad.py`, `tests/test_segmenter.py`

**Interfaces — Produces:**
- `FRAME_SAMPLES = 512`, `SAMPLE_RATE = 16000`（`vtuber/vad.py`）
- `class SileroVad()` / `prob(frame: np.ndarray) -> float`（float32, 長さ512）/ `reset() -> None`。直前フレームの末尾64サンプルと `h`, `c` を内部に持つ
- `@dataclass SpeechStarted()`、`@dataclass Utterance(audio: np.ndarray)`
- `class Segmenter(min_speech_ms: int, end_silence_ms: int, max_utterance_ms: int = 30_000, threshold: float = 0.5, preroll_ms: int = 300)` / `feed(frame: np.ndarray, prob: float) -> list[SpeechStarted | Utterance]` / `reset() -> None`

Segmenter の規則（フレーム32ms単位）:
- 待機中: 直近 `preroll_ms` ぶんのフレームを保持。`prob >= threshold` が `min_speech_ms` 以上**連続**したら `SpeechStarted` を出し、プリロール＋それまでのフレームで録音開始。途中で途切れたら連続カウントを0に
- 録音中: すべてのフレームを足す。`prob < threshold` が `end_silence_ms` 続いたら `Utterance` を出して待機へ。長さが `max_utterance_ms` に達したらそこで `Utterance` を出して待機へ

- [ ] **Step 1: 失敗するテスト**

```python
# frame = np.zeros(512, np.float32)、probs はテストが与える
def test_speech_then_silence_yields_started_and_utterance():
    # 0.9 を 15 フレーム（480ms）→ 0.0 を 25 フレーム（800ms）
    assert [type(e) for e in events] == [SpeechStarted, Utterance]
    assert len(utterance.audio) >= 15 * 512

def test_short_blip_is_ignored():
    # 0.9 を 5 フレーム（160ms）→ 0.0 を 30 フレーム
    assert events == []

def test_started_is_emitted_once_per_utterance():
    # 0.9 を 40 フレーム
    assert sum(isinstance(e, SpeechStarted) for e in events) == 1

def test_short_pause_does_not_end_utterance():
    # 0.9×15, 0.0×10（320ms）, 0.9×15, 0.0×25 → Utterance は1つ
def test_long_speech_is_cut_at_max():
    # max_utterance_ms=1000 で 0.9 を 60 フレーム → Utterance が1つ以上出る

def test_vad_silence_is_low_and_state_resets():
    vad = SileroVad()
    assert vad.prob(np.zeros(512, np.float32)) < 0.5
    vad.reset()
    with pytest.raises(ValueError):
        vad.prob(np.zeros(100, np.float32))
```

- [ ] **Step 2:** FAIL / **Step 3:** 実装（`onnxruntime.InferenceSession(..., providers=["CPUExecutionProvider"])`、モデルは `faster_whisper.utils.get_assets_path()` 配下）/ **Step 4:** 全 PASS
- [ ] **Step 5:** Commit `feat: add voice activity segmentation`

---

### Task 3: 文字起こし

**Files:** Create `vtuber/stt.py` / Test `tests/test_stt.py`

**Interfaces — Produces:**
- `is_noise_text(text: str) -> bool` … 空・記号だけ・「ご視聴ありがとうございました」「チャンネル登録」を含む → True
- `class Transcriber(model)` … `model` は `transcribe(audio, language=, beam_size=, vad_filter=)` を持つもの（本番は `WhisperModel`）
  - `transcribe(audio: np.ndarray) -> str | None` … `language="ja", beam_size=1, vad_filter=False`、セグメントを連結して strip、`is_noise_text` なら `None`
  - `warm_up() -> None` … 1秒の無音を1回文字起こし（初回コンパイルを起動時に済ませる）
- `load_transcriber(cfg: VoiceConfig) -> Transcriber` … `add_nvidia_dll_dirs()` 後に `WhisperModel(cfg.stt_model, device="cuda", compute_type=cfg.compute_type)`

- [ ] **Step 1: 失敗するテスト**

```python
def test_transcribe_joins_segments_and_passes_options():
    # 偽 model が [Seg(" 今の"), Seg("見た？ ")] を返す
    assert t.transcribe(audio) == "今の見た？"
    assert model.kwargs == {"language": "ja", "beam_size": 1, "vad_filter": False}

@pytest.mark.parametrize("text", ["", "。", "ご視聴ありがとうございました", "チャンネル登録よろしくね"])
def test_is_noise_text_true(text): assert is_noise_text(text)

def test_is_noise_text_false(): assert not is_noise_text("ボスの倒し方調べて")

def test_transcribe_returns_none_for_noise():
    # 偽 model が "ご視聴ありがとうございました" → None
```

- [ ] **Step 2:** FAIL / **Step 3:** 実装 / **Step 4:** 全 PASS
- [ ] **Step 5:** Commit `feat: add Whisper transcriber with noise filter`

---

### Task 4: 止められる再生とターン

**Files:** Modify `vtuber/player.py`, `vtuber/pipeline.py`, `vtuber/brain.py` / Test `tests/test_pipeline.py`, `tests/test_brain.py`

**Interfaces — Produces:**
- `Player.stop() -> None` … 別スレッドから呼ぶと再生中の `play` がすぐ戻る（`sounddevice.stop()`）
- `run_turn(..., cancel: threading.Event | None = None)` … 生成側は文ごとに `cancel` を見て、立っていたら返事の生成を `close()` して終わる。メイン側は各 `play` の前に `cancel` を見て、立っていたら残りを捨てる。`TurnStats.cancelled: bool`（既定 False）
- `Brain.remember(user_text: str, reply_text: str) -> None` … 履歴に追加して切り詰め（`stream_reply` の完了時もこれを使う）

- [ ] **Step 1: 失敗するテスト**

```python
def test_cancel_stops_remaining_sentences():
    # play の1回目の中で cancel.set()
    assert played == ["一。".encode()] and stats.cancelled and stats.spoken == ["一。"]

def test_cancel_before_first_audio_plays_nothing():
    # cancel を最初から立てておく
    assert played == [] and stats.cancelled

def test_cancel_closes_reply_generator():
    # reply ジェネレータの finally でフラグを立てる → cancel 後にフラグが True

def test_remember_adds_and_trims_history():
    brain.remember("q", "a")
    assert brain.history[-2:] == [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}]
```

- [ ] **Step 2:** FAIL / **Step 3:** 実装 / **Step 4:** 全 PASS
- [ ] **Step 5:** Commit `feat: make turns cancellable for barge-in`

---

### Task 5: マイクの聞き取りとミュート

**Files:** Create `vtuber/listener.py`, `vtuber/hotkey.py` / Test `tests/test_listener.py`, `tests/test_hotkey.py`

**Interfaces:**
- Consumes: `SileroVad.prob`, `Segmenter`, `Transcriber.transcribe`
- Produces:
  - `class Listener(frames: Iterable[np.ndarray], vad_prob: Callable[[np.ndarray], float], segmenter: Segmenter, transcribe: Callable[[np.ndarray], str | None], on_speech_start: Callable[[], None], on_text: Callable[[str], None])`
    - `run() -> None` … `frames` を最後まで回す（本番はマイクが続く限り）
    - `muted: bool`（属性）… True の間はフレームを捨て、False→True になった時点で `segmenter.reset()`
  - `mic_frames(device: str | None) -> Iterator[np.ndarray]` … `sounddevice.InputStream(samplerate=16000, channels=1, dtype="float32", blocksize=512)` から1フレームずつ（テスト対象外、実機確認）
  - `to_pynput_hotkey(spec: str) -> str` … `"alt+v"` → `"<alt>+v"`、`"ctrl+alt+m"` → `"<ctrl>+<alt>+m"`
  - `start_mute_hotkey(spec: str, on_toggle: Callable[[], None]) -> object` … `pynput.keyboard.GlobalHotKeys` を開始して返す（実機確認）

- [ ] **Step 1: 失敗するテスト**

```python
def test_listener_reports_start_and_text():
    # 偽 vad: 0.9×15 → 0.0×25、偽 transcribe は "やあ"
    assert calls == ["start", "text:やあ"]

def test_listener_skips_none_transcription():
    # transcribe が None → on_text は呼ばれない

def test_muted_frames_are_dropped_and_segmenter_reset():
    # 話している途中で muted=True にして、残りのフレームを流す → on_text は呼ばれず、vad_prob も呼ばれない

def test_to_pynput_hotkey():
    assert to_pynput_hotkey("alt+v") == "<alt>+v"
    assert to_pynput_hotkey("Ctrl+Alt+M") == "<ctrl>+<alt>+m"
```

（`muted` の判定は `run()` のループ内で毎フレーム行う。テストは frames ジェネレータの途中で `listener.muted = True` にする）

- [ ] **Step 2:** FAIL / **Step 3:** 実装 / **Step 4:** 全 PASS
- [ ] **Step 5:** Commit `feat: add microphone listener and mute hotkey`

---

### Task 6: アプリへの組み込みと実機確認

**Files:** Modify `vtuber/main.py`, `README.md` / Test `tests/test_main.py`

**Interfaces — Produces:**
- `build_listener(cfg: VoiceConfig, on_speech_start, on_text, make_frames=mic_frames, load=load_transcriber) -> tuple[Listener | None, str | None]` … 失敗したら `(None, 理由の日本語)`。`voice.enabled` が False なら `(None, None)`

`main` の流れ（`voice.enabled` のとき）:
1. 既存の準備のあと `音声認識を準備中…（初回は1〜2分）` → `build_listener` → `transcriber.warm_up()`。失敗時は理由を出して `（キーボードだけで続けます）`
2. `inbox: queue.Queue` を作る。キーボードは別スレッドで `input()` → `("text", s)`、`exit` は `("exit", None)`。Listener は別スレッドで `run()`、`on_text` → `print("あなた: …")` ＋ `("text", s)`
3. `on_speech_start`: ターン中なら `cancel.set()` と `player.stop()`
4. ミュートキー: `listener.muted` を反転し、`("say", "ミュートするね。" / "聞いてるよ。")`
5. メインループ: `("text", s)` → 新しい `cancel` を作って `run_turn(..., cancel=cancel)`。`stats.cancelled` なら `brain.remember(s, "".join(stats.spoken))` して `[さえぎられました]` と表示。`("say", s)` → その文を合成して再生
6. `[最初の声まで …]` の表示は今までどおり

- [ ] **Step 1: 失敗するテスト**

```python
def test_build_listener_disabled_returns_none():
    assert build_listener(VoiceConfig(False, ...), ...) == (None, None)

def test_build_listener_falls_back_when_mic_fails():
    # make_frames が sounddevice.PortAudioError 相当の OSError を投げる
    listener, reason = build_listener(cfg, ..., make_frames=boom, load=lambda c: fake_transcriber)
    assert listener is None and "マイク" in reason

def test_build_listener_falls_back_when_model_fails():
    # load が RuntimeError("CUDA") → reason に "音声認識" を含む
```

- [ ] **Step 2:** FAIL / **Step 3:** 実装（`make_frames` はここで呼んでマイクを開けるか確かめる。ジェネレータの最初の `next` で開く）/ **Step 4:** 全 PASS
- [ ] **Step 5:** README に「声で話す」「Alt+V でミュート」「初回は準備に1〜2分」「VRAM 約12GB」を追記
- [ ] **Step 6: 実機確認**
  - 話し終わりから最初の声まで5秒以内（5回計測）
  - ひまりの返事中に話しかけ → 1秒以内に止まり、新しい話に答える
  - 10秒タイピングしても反応しない
  - ゲーム（または別ウィンドウ）を操作中に Alt+V → ミュート／解除の声が出て、ミュート中は反応しない
  - Unity（ビルド版かエディタ）で遊びながら10分雑談。`nvidia-smi` で VRAM、タスクマネージャでメモリを記録
- [ ] **Step 7:** Commit `feat: talk to the character by voice`、`develop` へマージ
