# Unityエラーの解説とWeb検索 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 「エラー」で Unity の最新エラーを読んで検索して解説し、「調べて」で（直前の話題も踏まえて）Web検索して答えるようにする。

**Architecture:** `detect_intent` が入力を CHAT / ERROR / SEARCH に分ける。新しい `Assistant.respond` が `run_turn` の `reply` として働くジェネレータで、ERROR/SEARCH では先に「ちょっと見てみるね」を yield（すぐ再生される）してから、ログ読み取り・検索・LLM解説を行う。LLMには検索結果入りの文章（context）を渡し、履歴にはユーザーの元の発言だけを残す。

**Tech Stack:** 既存（Python, httpx, pytest）＋ Serper API（`https://google.serper.dev/search`）

**Spec:** `docs/superpowers/specs/2026-12-09-error-and-search-design.md`

## Global Constraints

- 合図: ERROR = 「エラー」または `error`（大小区別なし）を含む。SEARCH = 「調べて」「検索して」「ググって」のどれかを含む。両方あれば ERROR
- APIキーは環境変数 `SERPER_API_KEY`。`config.yaml` やgitに入れない。無ければ検索せずに答える
- ログ既定 `%LOCALAPPDATA%\Unity\Editor\Editor.log`、`config.yaml` の `unity.log_path` で変更可（`null` = 既定）
- ログは末尾 200,000 バイトだけ読む
- 検索結果は上位5件をLLMへ、上位3件のURLをコンソールへ
- 調べもの検索は `gl=jp, hl=ja`、エラー検索は言語指定なし
- エラー解説は4文以内、それ以外は今までどおり1〜3文
- エラー全文・検索結果は会話履歴に入れない
- 合図なしの雑談は今までと同じ処理（追加のLLM呼び出しなし）
- 1ファイル600行以内、作業ブランチ `feat/error-and-search`

## Review Focus

1. ログファイルが無い・読めない（Unity未起動・パス違い）→「ログが見つからない」と答えて落ちない。Task 1 `test_read_tail_missing_file_returns_none`、Task 5 `test_error_flow_without_log`
2. ログが巨大・途中で文字化けする（UTF-8でないバイト）→ 末尾だけ読み、壊れた文字は置き換え。Task 1 `test_read_tail_reads_only_end_and_replaces_bad_bytes`
3. 検索APIの失敗（キー無効、上限超え、ネット不通）→ 検索なしで答える。Task 5 `test_search_failure_falls_back_to_no_results`
4. 「これについて調べて」で直前の話題が無い → 入力文そのものから検索語を作る（空の検索語で検索しない）。Task 4 `test_make_search_query_falls_back_to_request_when_empty`
5. エラー検索の検索語に個人のファイルパスが入る（`C:\Users\<名前>\...`）→ パスを除いてから検索する。Task 1 `test_make_query_strips_paths`

---

### Task 1: Unityログから最新エラーを取り出す

**Files:** Create `vtuber/unity_log.py` / Test `tests/test_unity_log.py`

**Interfaces — Produces:**
- `@dataclass(frozen=True) UnityError(text: str, query: str)` … `text` は表示・LLM用の全文（最大6行）、`query` は検索語
- `default_log_path() -> Path` … `%LOCALAPPDATA%\Unity\Editor\Editor.log`
- `read_tail(path: Path, max_bytes: int = 200_000) -> str | None` … 無ければ `None`。UTF-8、壊れたバイトは置換
- `find_latest_error(log_text: str) -> UnityError | None`
- `make_query(error_line: str) -> str`

エラー行の判定（最後に当たったものを採用）:
- コンパイル: `error CS\d+` を含む行 → text はその1行
- 例外: `^\w+(\.\w+)*Exception:` に当たる行 → text はその行と、続く空行でない最大5行（スタックトレース）
- その他: `^(Error|Failed)\b` で始まる行 → text はその1行

`make_query`: 1行目だけ使う → 先頭の `パス(行,列): ` を削除 → `(at ...)` を削除 → `[A-Za-z]:\\...` や `/Users/...`、`Assets/...` のパス表記を削除 → 空白を詰めて末尾に ` Unity` を足す → 200文字で切る。

- [ ] **Step 1: 失敗するテスト**

```python
COMPILE = "Assets/Scripts/Player.cs(12,5): error CS0103: The name 'speed' does not exist in the current context"
NRE = ["NullReferenceException: Object reference not set to an instance of an object",
       "Player.Update () (at Assets/Scripts/Player.cs:20)", ""]

def test_finds_compile_error():
    e = find_latest_error("ok\n" + COMPILE + "\nmore\n")
    assert e.text == COMPILE
    assert e.query == "error CS0103: The name 'speed' does not exist in the current context Unity"

def test_finds_exception_with_stack_trace():
    e = find_latest_error("\n".join(["start", *NRE, "after"]))
    assert e.text == NRE[0] + "\n" + NRE[1]
    assert e.query == "NullReferenceException: Object reference not set to an instance of an object Unity"

def test_latest_error_wins():
    assert find_latest_error(COMPILE + "\n" + "\n".join(NRE)).text.startswith("NullReference")

def test_no_error_returns_none():
    assert find_latest_error("Refresh completed\nLoaded scene\n") is None

def test_make_query_strips_paths():
    q = make_query(r"Failed to load C:\Users\taro\proj\Assets\a.png because file is locked")
    assert "taro" not in q and "Failed to load" in q and q.endswith(" Unity")

def test_read_tail_missing_file_returns_none(tmp_path):
    assert read_tail(tmp_path / "none.log") is None

def test_read_tail_reads_only_end_and_replaces_bad_bytes(tmp_path):
    p = tmp_path / "Editor.log"
    p.write_bytes(b"A" * 1000 + b"\xff\xfe" + "末尾".encode())
    text = read_tail(p, max_bytes=10)
    assert text.endswith("末尾") and len(text) <= 10 and "A" * 20 not in text
```

- [ ] **Step 2:** `pytest tests/test_unity_log.py -q` → FAIL（ImportError）
- [ ] **Step 3:** 実装
- [ ] **Step 4:** `pytest -q` → 全 PASS
- [ ] **Step 5:** Commit `feat: extract latest Unity error from editor log`

---

### Task 2: Serper検索クライアント

**Files:** Create `vtuber/search.py` / Test `tests/test_search.py`

**Interfaces — Produces:**
- `@dataclass(frozen=True) SearchResult(title: str, url: str, snippet: str)`
- `class SearchError(Exception)`
- `class SerperSearch(client: httpx.Client, api_key: str)` / `search(query: str, japanese: bool) -> list[SearchResult]` … 最大5件
- `load_api_key(environ: Mapping[str, str]) -> str | None` … `SERPER_API_KEY`、空文字は `None`

`POST https://google.serper.dev/search`、ヘッダ `X-API-KEY`、JSON `{"q": query, "num": 5}` ＋ japanese なら `"gl": "jp", "hl": "ja"`。応答 `organic[]` の `title`/`link`/`snippet`（snippet 無しは `""`）。HTTP・接続・JSONエラーは `SearchError`。

- [ ] **Step 1: 失敗するテスト**

```python
def test_search_sends_key_and_japanese_params():
    results = s.search("Unity 物理", japanese=True)
    assert req.headers["X-API-KEY"] == "k"
    assert json.loads(req.content) == {"q": "Unity 物理", "num": 5, "gl": "jp", "hl": "ja"}
    assert results[0] == SearchResult("T", "https://a", "S")

def test_search_without_language_for_errors():
    s.search("error CS0103", japanese=False)
    assert "gl" not in body and "hl" not in body

def test_search_limits_to_five_and_tolerates_missing_snippet():
    # organic が7件、うち1件 snippet なし
    assert len(results) == 5 and results[1].snippet == ""

def test_search_raises_search_error_on_403():
    with pytest.raises(SearchError): s.search("x", japanese=True)

def test_load_api_key():
    assert load_api_key({"SERPER_API_KEY": "abc"}) == "abc"
    assert load_api_key({"SERPER_API_KEY": ""}) is None
    assert load_api_key({}) is None
```

- [ ] **Step 2:** FAIL を確認 / **Step 3:** 実装 / **Step 4:** 全 PASS
- [ ] **Step 5:** Commit `feat: add Serper web search client`

---

### Task 3: 合図の判定とLLMに渡す文章

**Files:** Create `vtuber/router.py` / Test `tests/test_router.py`

**Interfaces:**
- Consumes: `UnityError`（Task 1）、`SearchResult`（Task 2）
- Produces:
  - `class Intent(Enum): CHAT, ERROR, SEARCH`
  - `detect_intent(text: str) -> Intent`
  - `format_results(results: list[SearchResult]) -> str` … `1. タイトル\n   スニペット` 形式。空なら `（検索結果なし）`
  - `build_error_context(user_text: str, error: UnityError, results: list[SearchResult]) -> str`
  - `build_search_context(user_text: str, query: str, results: list[SearchResult]) -> str`

`build_error_context` の内容: ユーザーの発言 → `【Unityのエラー】` + 全文 → `【検索結果】` + `format_results` → 指示「このエラーの意味と直し方を、4文以内の話し言葉で説明して。ファイル名や行番号は必要なときだけ言う。」
`build_search_context`: 発言 → `【検索語】` → `【検索結果】` → 指示「検索結果をもとに1〜3文で答えて。結果に無いことは分からないと言う。」

- [ ] **Step 1: 失敗するテスト**

```python
@pytest.mark.parametrize("text,intent", [
    ("このエラー何？", Intent.ERROR), ("Error出た", Intent.ERROR),
    ("エラーについて調べて", Intent.ERROR), ("これについて調べて", Intent.SEARCH),
    ("Unityの物理を検索して", Intent.SEARCH), ("ググって", Intent.SEARCH),
    ("今のジャンプ見た？", Intent.CHAT)])
def test_detect_intent(text, intent):
    assert detect_intent(text) == intent

def test_error_context_contains_error_results_and_rule():
    c = build_error_context("これ何？", UnityError("NRE全文", "q"), [SearchResult("T", "u", "S")])
    assert "NRE全文" in c and "T" in c and "S" in c and "4文以内" in c and "これ何？" in c

def test_format_results_empty():
    assert format_results([]) == "（検索結果なし）"
```

- [ ] **Step 2:** FAIL / **Step 3:** 実装 / **Step 4:** 全 PASS
- [ ] **Step 5:** Commit `feat: add intent detection and context builders`

---

### Task 4: Brain の拡張（context と検索語づくり）

**Files:** Modify `vtuber/brain.py` / Test `tests/test_brain.py`

**Interfaces:**
- Produces:
  - `stream_reply(user_text: str, context: str | None = None) -> Iterator[str]` … LLMへ送る user メッセージは `context or user_text`、履歴に残すのは `user_text`
  - `make_search_query(request: str, extra: str | None = None) -> str` … 非ストリーミングの `/api/chat`（`stream: false`、`options.num_predict: 40`）。system は「ユーザーの依頼から、Web検索に使う検索語を1行だけ出力する。説明や記号は付けない。」、user には直近6件の履歴を `ユーザー: …` / `キャラ: …` で並べたもの＋ `extra`（直前のエラー）＋依頼文。応答の1行目から前後の空白と `「」"'` を除く。空なら `request` から合図の言葉を除いたものを返す。エラーは `LlmError`

- [ ] **Step 1: 失敗するテスト**

```python
def test_context_is_sent_but_history_keeps_user_text():
    list(brain.stream_reply("これ何？", context="長い検索結果入りの文章"))
    assert requests[0]["messages"][-1]["content"] == "長い検索結果入りの文章"
    assert brain.history[0]["content"] == "これ何？"

def test_make_search_query_uses_history_and_extra():
    # 履歴に「Rigidbodyが跳ねる話」、extra="NullReferenceException: ..."、応答 "「Unity Rigidbody 跳ねる」\n"
    assert brain.make_search_query("これについて調べて", extra="NullReferenceException: x") == "Unity Rigidbody 跳ねる"
    assert body["stream"] is False
    assert "Rigidbody" in body["messages"][-1]["content"] and "NullReferenceException" in body["messages"][-1]["content"]

def test_make_search_query_falls_back_to_request_when_empty():
    # 応答 content が ""
    assert brain.make_search_query("Unityの物理を調べて") == "Unityの物理を"
```

- [ ] **Step 2:** FAIL / **Step 3:** 実装 / **Step 4:** 全 PASS
- [ ] **Step 5:** Commit `feat: let brain take search context and build search queries`

---

### Task 5: Assistant（合図ごとの流れ）

**Files:** Create `vtuber/assistant.py` / Test `tests/test_assistant.py`

**Interfaces:**
- Consumes: Task 1〜4 のすべて
- Produces:
  - `class Assistant(brain: Brain, searcher: SerperSearch | None, log_path: Path, show: Callable[[str], None])`
    - `respond(user_text: str) -> Iterator[str]` … `run_turn` の `reply` にそのまま渡せる
    - `last_error: UnityError | None`

流れ:
- CHAT: `yield from brain.stream_reply(user_text)`
- ERROR: `yield "ちょっと見てみるね。"` → `read_tail` が `None` なら `yield "Unityのログが見つからないや。Unityを起動してるか確認してね。"` で終了 → エラー無しなら `yield "今はエラー出てないみたい。"` で終了 → `last_error` 更新、`show(error.text)` → 検索（searcher 無し / `SearchError` は結果 `[]`、無しのときは `show("（検索APIキーが無いので、エラー文だけで考えます）")`）→ URL上位3件を `show` → `yield from brain.stream_reply(user_text, build_error_context(...))`
- SEARCH: searcher 無しなら `yield "検索のAPIキーが設定されてないから、調べられないや。"` で終了 → `yield "調べてみるね。"` → `query = brain.make_search_query(user_text, last_error.text if last_error else None)` → `show(f"検索: {query}")` → 検索（`SearchError` は `[]`）→ URL 表示 → `yield from brain.stream_reply(user_text, build_search_context(...))`

- [ ] **Step 1: 失敗するテスト**（Brain・SerperSearch は MockTransport で本物を使う）

```python
def test_chat_makes_no_search():
    assert list(a.respond("やあ")) == ["やっほー。"] and search_calls == []

def test_error_flow_explains_latest_error():
    # log に COMPILE 行
    out = list(a.respond("このエラー何？"))
    assert out[0] == "ちょっと見てみるね。"
    assert "error CS0103" in llm_requests[-1]["messages"][-1]["content"]
    assert shown[0] == COMPILE and any("https://a" in s for s in shown)
    assert search_bodies[-1]["q"].startswith("error CS0103")

def test_error_flow_without_log():
    assert list(a.respond("エラー見て")) == ["ちょっと見てみるね。", "Unityのログが見つからないや。Unityを起動してるか確認してね。"]

def test_error_flow_no_error_in_log():
    assert list(a.respond("エラー出てる？"))[-1] == "今はエラー出てないみたい。"

def test_search_failure_falls_back_to_no_results():
    # Serper が 500
    list(a.respond("このエラー何？"))
    assert "（検索結果なし）" in llm_requests[-1]["messages"][-1]["content"]

def test_search_uses_last_error_for_this():
    list(a.respond("このエラー何？")); list(a.respond("これについて調べて"))
    assert "error CS0103" in query_request["messages"][-1]["content"]

def test_search_without_key_says_so():
    a = Assistant(brain, None, log, shown.append)
    assert list(a.respond("Unity調べて")) == ["検索のAPIキーが設定されてないから、調べられないや。"]
```

- [ ] **Step 2:** FAIL / **Step 3:** 実装 / **Step 4:** 全 PASS
- [ ] **Step 5:** Commit `feat: add assistant flows for Unity errors and web search`

---

### Task 6: 設定・起動への組み込みと実機確認

**Files:** Modify `vtuber/config.py`, `config.yaml`, `vtuber/main.py`, `README.md` / Test `tests/test_config.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) UnityConfig(log_path: str | None)`、`Config.unity: UnityConfig = UnityConfig(None)`（既存のテストの `Config(...)` が壊れないよう既定値つき）。`unity` セクションが無いYAMLも読める

`config.yaml` に追加:
```yaml
unity:
  log_path: null   # null = %LOCALAPPDATA%\Unity\Editor\Editor.log。ビルド版なら Player.log のパス
```

`main`: `Assistant` を作り、`run_turn` の `reply` を `assistant.respond` に、`show` は `print(f"  {line}")`。起動時に `SERPER_API_KEY` が無ければ「（検索APIキー未設定: 調べものはできません）」と1行出す（終了はしない）。

- [ ] **Step 1: 失敗するテスト**

```python
def test_load_config_reads_unity_log_path(tmp_path):  # unity.log_path: "D:/x/Player.log"
    assert cfg.unity.log_path == "D:/x/Player.log"

def test_load_config_without_unity_section(tmp_path):
    assert cfg.unity.log_path is None
```

- [ ] **Step 2:** FAIL / **Step 3:** 実装 / **Step 4:** `pytest -q` 全 PASS
- [ ] **Step 5:** README に「エラーを聞く・調べてもらう」の使い方と `SERPER_API_KEY` の設定方法（`setx SERPER_API_KEY "..."`、再起動が必要）を追記
- [ ] **Step 6: 実機確認**（Unityエディタ、Ollama、VOICEVOX起動）
  - 雑談1回: 最初の声まで5秒以内（M1と同じ）
  - Unityでコンパイルエラー（未定義変数）を出して「このエラー何？」→ 先出しの声が1秒以内、解説が10秒以内に始まり、意味と直し方が合っている
  - Play中に NullReferenceException を出して同じ確認
  - 「これについて調べて」→ 直前のエラーに関する検索語になっている
  - 「Unityのライトマップって何か調べて」→ 検索結果に基づく返事とURL
  - 本物の `Editor.log` で抽出がうまくいかない形式があれば、その行を Task 1 のテストに足してから直す
- [ ] **Step 7:** Commit `feat: wire Unity error and search flows into the app`、`develop` へマージ
