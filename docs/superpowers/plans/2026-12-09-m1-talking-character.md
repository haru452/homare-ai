# M1 しゃべるキャラ Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** キーボードで話しかけると、キャラが自分の口調で返事し、VOICEVOXの声で1文ずつ読み上げるコンソールアプリを作る。

**Architecture:** `Brain` が Ollama `/api/chat` をストリーミングで呼び、文末記号で文に区切って1文ずつ返す。`run_turn` が別スレッドで「文を受け取る→VOICEVOXで音声化」を進め、メインスレッドが出来た順に再生するので、1文目の再生中に2文目以降を作れる。外部サービスとはすべて httpx で直接HTTP通信する（つなぐ経験のため、専用ライブラリは使わない）。

**Tech Stack:** Python 3.14（`.venv`）、httpx、PyYAML、numpy、sounddevice、pytest

**Spec:** `docs/superpowers/specs/2026-12-09-ai-vtuber-design.md`

## Global Constraints

- LLMモデルは `gemma3:12b`、Ollama は `http://localhost:11434`
- VOICEVOX エンジンは `http://localhost:50021`
- 完了の目安: Enter から最初の声まで **5秒以内**、10往復しても口調が崩れない
- 返事は **1〜3文**（プロンプトで指示し、`num_predict` でも上限をかける）
- キャラ・話者・モデルはすべて `config.yaml` で差し替え可能（コードに直書きしない）
- 1ファイル600行以内
- 作業ブランチ `feat/m1-talking-character`（`develop` から作成）。コミットは `feat:` / `fix:` / `docs:` / `refactor:` + 英語

## Review Focus

1. Ollama/VOICEVOX が起動していない・モデル未取得 → 起動時に何をすればよいか日本語で表示して終了（トレースバックを出さない）。Task 6 で検査
2. 最後の文に句点が無い返事 → 残りも読み上げる。Task 2 `test_split_keeps_remainder` / Task 3 `test_stream_flushes_remainder`
3. 絵文字・`*` `#` などのMarkdown記号が返事に混ざる → 読み上げ前に除去、除去後に空なら読まない。Task 2 `test_clean_for_speech_*`
4. 1文だけVOICEVOXが失敗 → その文を飛ばして続きを話す。Task 5 `test_run_turn_skips_failed_sentence`
5. 長く会話を続ける → 履歴は直近 `max_history_turns` 往復だけ残し、プロンプトが膨らんで遅くならない。Task 3 `test_history_is_trimmed`

---

### Task 1: プロジェクトの土台と設定読み込み

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `config.yaml`, `vtuber/__init__.py`, `vtuber/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) CharacterConfig(name: str, persona: str, speaker_id: int)`
  - `@dataclass(frozen=True) LlmConfig(host: str, model: str, max_history_turns: int, num_predict: int, keep_alive: str)`
  - `@dataclass(frozen=True) TtsConfig(host: str, speed_scale: float)`
  - `@dataclass(frozen=True) AudioConfig(output_device: str | None)`
  - `@dataclass(frozen=True) Config(character, llm, tts, audio)`
  - `load_config(path: pathlib.Path) -> Config`

- [ ] **Step 1: ブランチとvenv**

```bash
git checkout develop && git checkout -b feat/m1-talking-character
python -m venv .venv
.venv/Scripts/python -m pip install httpx pyyaml numpy sounddevice pytest
```

`pyproject.toml` に `[project] name="vtuber" requires-python=">=3.12"`、依存（httpx, pyyaml, numpy, sounddevice）、`[tool.pytest.ini_options] testpaths=["tests"]` を書く。`.gitignore` に `.venv/`, `__pycache__/`, `*.wav`。

- [ ] **Step 2: `config.yaml`（仮キャラ）を作る**

```yaml
character:
  name: つむぎ
  speaker_id: 8        # VOICEVOX:春日部つむぎ（ノーマル）。利用時はクレジット表記が必要
  persona: |
    あなたは「つむぎ」。ゲームをしているユーザーの隣で一緒に画面を見ている、明るくて気さくな相棒です。
    タメ口で、ノリよく、ときどきツッコミを入れます。
llm:
  host: http://localhost:11434
  model: gemma3:12b
  max_history_turns: 10
  num_predict: 200
  keep_alive: 30m      # モデルをVRAMに載せたままにして2回目以降を速くする
tts:
  host: http://localhost:50021
  speed_scale: 1.1
audio:
  output_device: null  # null = Windowsの既定の出力（ヘッドホン）
```

- [ ] **Step 3: 失敗するテストを書く** — `tests/test_config.py`

```python
def test_load_config_reads_all_sections(tmp_path):
    # 上の config.yaml と同じ内容を tmp_path に書いて読む
    cfg = load_config(path)
    assert cfg.character.name == "つむぎ"
    assert cfg.character.speaker_id == 8
    assert cfg.llm.model == "gemma3:12b"
    assert cfg.llm.max_history_turns == 10
    assert cfg.tts.speed_scale == 1.1
    assert cfg.audio.output_device is None

def test_load_config_missing_key_raises_value_error(tmp_path):
    # character.speaker_id を消したYAML
    with pytest.raises(ValueError, match="character.speaker_id"):
        load_config(path)
```

- [ ] **Step 4: 失敗を確認** — `.venv/Scripts/python -m pytest tests/test_config.py -v` → FAIL（ImportError）

- [ ] **Step 5: `vtuber/config.py` を実装** — `yaml.safe_load`。キー欠落は `ValueError("config.yaml に character.speaker_id がありません")` のように欠けたキーのドット区切りパスを含める。ファイルは UTF-8 で開く。

- [ ] **Step 6: 通ることを確認** — 同コマンド → PASS

- [ ] **Step 7: Commit** — `feat: add project skeleton and config loader`

---

### Task 2: 文の区切りと読み上げ用の掃除

**Files:**
- Create: `vtuber/text.py`
- Test: `tests/test_text.py`

**Interfaces:**
- Produces:
  - `split_sentences(buffer: str) -> tuple[list[str], str]` … 完成した文のリストと、まだ文末記号が来ていない残り
  - `clean_for_speech(text: str) -> str` … 読み上げに不要な文字を除いた文。何も残らなければ `""`

文末記号は `。！？!?` と改行。`！？` のように連続する文末記号は同じ文に含める（次が文末記号でない文字になった時点で文が確定する。バッファ末尾が文末記号で終わる場合は、続きが来るかもしれないので残りに回す）。文の前後の空白は落とし、空の文は捨てる。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_split_returns_complete_sentences():
    assert split_sentences("おっ、いいね！次いこう。まだ") == (["おっ、いいね！", "次いこう。"], "まだ")

def test_split_keeps_consecutive_marks_together():
    assert split_sentences("マジで！？すごい") == (["マジで！？"], "すごい")

def test_split_holds_trailing_mark_until_next_char():
    assert split_sentences("いいね！") == ([], "いいね！")

def test_split_keeps_remainder():
    assert split_sentences("句点なし") == ([], "句点なし")

def test_split_on_newline_and_drops_empty():
    assert split_sentences("一行目\n\n二行目\nあ") == (["一行目", "二行目"], "あ")

def test_clean_for_speech_removes_markdown_and_emoji():
    assert clean_for_speech("**ナイス**ジャンプ😆！") == "ナイスジャンプ！"

def test_clean_for_speech_returns_empty_for_symbols_only():
    assert clean_for_speech("✨🎮✨") == ""
```

- [ ] **Step 2: 失敗を確認** — `pytest tests/test_text.py -v` → FAIL

- [ ] **Step 3: 実装** — `clean_for_speech` は `* # _ ` ~ > [ ]` を除去し、Unicode カテゴリ `So`（絵文字・記号）と異体字セレクタ（U+FE0F）・ZWJ を除去して strip。

- [ ] **Step 4: 通ることを確認** → PASS

- [ ] **Step 5: Commit** — `feat: add sentence splitter and speech text cleaner`

---

### Task 3: Brain（Ollamaとの会話）

**Files:**
- Create: `vtuber/brain.py`
- Test: `tests/test_brain.py`

**Interfaces:**
- Consumes: `LlmConfig`, `CharacterConfig`（Task 1）、`split_sentences`（Task 2）
- Produces:
  - `build_system_prompt(character: CharacterConfig) -> str`
  - `class Brain(client: httpx.Client, cfg: LlmConfig, system_prompt: str)`
    - `stream_reply(user_text: str) -> Iterator[str]` … 1文ずつ yield。最後に残りがあればそれも yield。完了後に user/assistant を履歴へ追加
    - `history: list[dict]`（`{"role", "content"}`、system は含めない）
  - `class LlmError(Exception)`

`build_system_prompt` は persona の後に固定の指示を足す:
`返事は1〜3文の短い話し言葉にする。絵文字・顔文字・記号・箇条書き・Markdownは使わない。自分の名前は{name}。`

`stream_reply` は `POST {host}/api/chat` に `{"model", "messages": [system, *history, user], "stream": true, "keep_alive", "options": {"num_predict"}}` を送り、NDJSON の各行の `message.content` を足しながら `split_sentences` で区切る。HTTPエラー・接続エラーは `LlmError` に包む。履歴は追加後、末尾 `max_history_turns * 2` 件だけ残す。途中で例外が出た場合は履歴に追加しない。

- [ ] **Step 1: 失敗するテストを書く** — `httpx.MockTransport` で NDJSON を返す偽 Ollama を作る

```python
def test_stream_yields_sentences_in_order():
    # chunks: "おっ、", "いいね！次", "いこう。"
    assert list(brain.stream_reply("見て")) == ["おっ、いいね！", "次いこう。"]

def test_stream_flushes_remainder():
    # chunks: "了解", "です"
    assert list(brain.stream_reply("どう？")) == ["了解です"]

def test_request_contains_system_history_and_options():
    # 2回呼んだあと、2回目のリクエストJSONを検査
    assert body["model"] == "gemma3:12b"
    assert body["stream"] is True
    assert body["keep_alive"] == "30m"
    assert body["options"]["num_predict"] == 200
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "user"]

def test_history_is_trimmed():
    # max_history_turns=2 で3往復
    assert len(brain.history) == 4
    assert brain.history[0]["content"] == "2回目の質問"

def test_http_error_raises_llm_error_and_keeps_history():
    # 偽Ollamaが 404 {"error":"model 'gemma3:12b' not found"} を返す
    with pytest.raises(LlmError, match="not found"):
        list(brain.stream_reply("やあ"))
    assert brain.history == []

def test_system_prompt_includes_persona_and_rules():
    p = build_system_prompt(character)
    assert character.persona.strip() in p
    assert "1〜3文" in p
```

- [ ] **Step 2: 失敗を確認** → FAIL
- [ ] **Step 3: 実装**（`client.stream("POST", ...)` + `iter_lines()`）
- [ ] **Step 4: 通ることを確認** → PASS
- [ ] **Step 5: Commit** — `feat: add Ollama streaming brain with history`

---

### Task 4: VOICEVOXクライアント

**Files:**
- Create: `vtuber/tts.py`
- Test: `tests/test_tts.py`

**Interfaces:**
- Consumes: `TtsConfig`
- Produces:
  - `class Voicevox(client: httpx.Client, cfg: TtsConfig)`
    - `synthesize(text: str, speaker_id: int) -> bytes` … WAV のバイト列
    - `version() -> str` … `GET /version`（起動確認用）
  - `class TtsError(Exception)`

`POST /audio_query?text=...&speaker=N` → 返った JSON の `speedScale` を `cfg.speed_scale` に書き換え → `POST /synthesis?speaker=N` に JSON body → WAV。HTTP・接続エラーは `TtsError`。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_synthesize_queries_then_synthesizes_with_speed():
    wav = vv.synthesize("こんにちは", 8)
    assert wav == b"RIFF-fake"
    assert calls[0].url.path == "/audio_query"
    assert calls[0].url.params["text"] == "こんにちは"
    assert calls[0].url.params["speaker"] == "8"
    assert json.loads(calls[1].content)["speedScale"] == 1.1

def test_synthesize_raises_tts_error_on_http_error():
    with pytest.raises(TtsError):
        vv.synthesize("あ", 9999)   # 偽エンジンが 422 を返す
```

- [ ] **Step 2: 失敗を確認** → FAIL
- [ ] **Step 3: 実装**
- [ ] **Step 4: 通ることを確認** → PASS
- [ ] **Step 5: Commit** — `feat: add VOICEVOX client`

---

### Task 5: 再生と、生成しながら話すパイプライン

**Files:**
- Create: `vtuber/player.py`, `vtuber/pipeline.py`
- Test: `tests/test_player.py`, `tests/test_pipeline.py`

**Interfaces:**
- Consumes: `Brain.stream_reply`, `Voicevox.synthesize`, `clean_for_speech`, `TtsError`
- Produces:
  - `decode_wav(data: bytes) -> tuple[numpy.ndarray, int]` … int16 の (サンプル, サンプルレート)
  - `class Player(device: str | None)` / `play(wav: bytes) -> None` … 再生し終わるまでブロック（`sounddevice.play` + `wait`）
  - `@dataclass TurnStats(first_audio_sec: float | None, total_sec: float, spoken: list[str], skipped: list[str])`
  - `run_turn(user_text: str, reply: Callable[[str], Iterable[str]], synthesize: Callable[[str], bytes], play: Callable[[bytes], None], clock: Callable[[], float] = time.perf_counter) -> TurnStats`

`run_turn` は生成用スレッドで `reply(user_text)` の各文を `clean_for_speech` → 空なら飛ばす → `synthesize` → `queue.Queue` に入れる。`TtsError` の文は `skipped` に入れて続ける。メインスレッドはキューから取り出して順に `play`。最初の `play` 直前の時刻で `first_audio_sec` を測る。生成スレッドで `LlmError` が起きたらキュー経由でメインに渡し、それまでの音声を再生し終えてから再送出する。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_decode_wav_roundtrip():
    # wave モジュールで 24000Hz mono int16 の短いWAVを作る
    samples, rate = decode_wav(data)
    assert rate == 24000 and samples.dtype == np.int16 and len(samples) == 100

def test_run_turn_plays_in_order_and_records_text():
    stats = run_turn("やあ", reply=lambda t: iter(["一。", "二。"]), synthesize=lambda s: s.encode(), play=played.append)
    assert played == ["一。".encode(), "二。".encode()]
    assert stats.spoken == ["一。", "二。"]

def test_run_turn_starts_playing_before_reply_finishes():
    # reply は1文目を yield した後、Event を待ってから2文目を出す。play の1回目で Event を set
    # → デッドロックせず完了すれば、1文目の再生が生成完了前に始まっている
    assert stats.spoken == ["一。", "二。"]

def test_run_turn_skips_failed_sentence():
    # synthesize が "二。" で TtsError
    assert stats.spoken == ["一。", "三。"]
    assert stats.skipped == ["二。"]

def test_run_turn_skips_unspeakable_sentence():
    # reply が ["🎮", "よし。"]
    assert stats.spoken == ["よし。"]

def test_run_turn_reraises_llm_error_after_playing_received_audio():
    # reply が "一。" を出したあと LlmError
    with pytest.raises(LlmError):
        run_turn(...)
    assert played == ["一。".encode()]
```

- [ ] **Step 2: 失敗を確認** → FAIL
- [ ] **Step 3: 実装**
- [ ] **Step 4: 通ることを確認** → PASS
- [ ] **Step 5: Commit** — `feat: add audio player and streaming speech pipeline`

---

### Task 6: コンソールアプリと実機での確認

**Files:**
- Create: `vtuber/main.py`, `README.md`
- Test: `tests/test_main.py`

**Interfaces:**
- Consumes: すべて
- Produces:
  - `check_services(llm_client: httpx.Client, cfg: Config, vv: Voicevox) -> list[str]` … 問題ごとの日本語メッセージ。空なら OK
  - `main() -> None`（`python -m vtuber.main [--config path]`）

`check_services` が見るもの:
- Ollama に繋がらない → `Ollamaが起動していません。Ollamaアプリを起動してください。`
- `GET /api/tags` に `cfg.llm.model` が無い → `モデル gemma3:12b がありません。ollama pull gemma3:12b を実行してください。`
- VOICEVOX `version()` 失敗 → `VOICEVOXが起動していません。VOICEVOXアプリを起動してください。`

`main` の流れ: 設定読み込み → `check_services`（問題があれば全部表示して終了コード1）→ 起動時に1回空打ちしてモデルをVRAMに載せる（`{name}: 準備中...`）→ `> ` で入力待ち。空行は無視、`exit` か Ctrl+C で `またね！` と言って終了。各ターンで話した文を `{name}: ...` と表示し、`[最初の声まで 2.3秒 / 全体 6.1秒]` を表示。`LlmError` はメッセージを表示してループ継続。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_check_services_reports_missing_model():
    # 偽Ollamaの /api/tags が {"models":[{"name":"gpt-oss:20b"}]}
    assert problems == ["モデル gemma3:12b がありません。ollama pull gemma3:12b を実行してください。"]

def test_check_services_reports_both_down():
    # 両方の transport が httpx.ConnectError を投げる
    assert len(problems) == 2

def test_check_services_ok():
    assert problems == []
```

- [ ] **Step 2: 失敗を確認** → FAIL
- [ ] **Step 3: 実装**
- [ ] **Step 4: 全テストが通ることを確認** — `.venv/Scripts/python -m pytest -v` → 全 PASS
- [ ] **Step 5: README** — 必要なもの（Ollama + `ollama pull gemma3:12b`、VOICEVOX起動）、起動コマンド、`config.yaml` の変え方、VOICEVOX のクレジット表記（`VOICEVOX:春日部つむぎ`）
- [ ] **Step 6: 実機確認（M1完了の目安）** — Ollama と VOICEVOX を起動して `.venv/Scripts/python -m vtuber.main`
  - 10往復話し、各ターンの `最初の声まで` が **5秒以内**（2回目以降）であることを記録
  - 10往復目でも口調（タメ口・相棒っぽさ）が崩れていない
  - VOICEVOX を止めた状態で起動 → 案内メッセージが出て終了する
  - 結果（各ターンの秒数、気になった返事）を README の末尾ではなく PR/報告に書く
- [ ] **Step 7: Commit** — `feat: add console companion app`。その後 `develop` にマージ
