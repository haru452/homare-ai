# デスクトップのアバター表示 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 右下に透明・最前面・クリック素通しのVRMアバターを出し、口パク・まばたき・揺れ・簡単な表情・「どいて」で消える、を実現する。

**Architecture:** Python 本体が `avatar/`（Electron）を子プロセスで起動し、標準入力に JSON 行（`mouth`/`emotion`/`visible`）を送る。送信は `AvatarLink` の書き込みスレッドが行い、口の値は最新値だけを約30回/秒で送る（音声コールバックを止めないため）。表情は LLM が返事の先頭に付ける `[joy]` などの印を `Brain` が取り除いて通知する。

**Tech Stack:** Python 既存 ＋ Node 26 / Electron / three.js / @pixiv/three-vrm（npm、ビルド工程なし・import map）

**Spec:** `docs/superpowers/specs/2026-12-09-desktop-avatar-design.md`

## 試作で分かったこと
- Electron の `transparent: true, frame: false, alwaysOnTop: true, skipTaskbar: true, focusable: false` ＋ `setIgnoreMouseEvents(true)` で、背景透明・最前面・クリック素通しになる。Electron 全体で約295MB
- `npm install` だけでは Electron 本体が落ちてこないことがある → `node node_modules/electron/install.js` を README の手順に入れる
- レンダラから `file://` の VRM を fetch できない前提で、main プロセスが `fs` で読み、IPC でバイト列を渡す

## Global Constraints
- 表情の印: `[joy] [angry] [sorrow] [fun] [neutral]`。読み上げない・履歴に残さない。無い/不明は neutral。話し終えて3秒で neutral に戻す。VRM 側は joy→happy, angry→angry, sorrow→sad, fun→relaxed を強さ0.8
- 合図: HIDE =「どいて」「消えて」「隠れて」→「はーい、隠れるね。」、SHOW =「戻って」「出てきて」→「ただいま！」。LLM を通さず、ほかの合図より優先
- ウィンドウ 360×600、作業領域の右下。`config.yaml` の `avatar:` で変更可
- アバターが起動できなくても会話は続ける。アバターへの送信が失敗しても会話を止めない
- VRM はgitに入れない。`avatar/node_modules` も入れない
- 1ファイル600行以内、ブランチ `feat/desktop-avatar`

## Review Focus
1. LLM が印を付けない・途中に付ける・`[happy]` のような知らない印 → 読み上げに `[` や英単語が混ざらない。Task 1 `test_stray_tags_are_not_spoken`, `test_unknown_tag_is_neutral`
2. 印が2つのチャンクに分かれて届く（`[jo` + `y]今の`）→ 正しく取れる。Task 1 `test_tag_split_across_chunks`
3. Electron が途中で落ちる → 送信で例外を出さず、会話は続く。Task 4 `test_send_after_process_died_is_ignored`
4. 音声コールバックからの口の値の送信がブロックしない。Task 4 `test_mouth_updates_are_coalesced`
5. 「どいて」を含む普通の文（「どいてって言ったら」）は… 合図として扱う（短い命令の誤検知より、消えないストレスのほうが大きいと判断）。Task 2 で `test_hide_show_priority`

---

### Task 1: 表情の印の取り出し
**Files:** Create `vtuber/emotion.py` / Modify `vtuber/brain.py`, `vtuber/text.py` / Test `tests/test_emotion.py`, `tests/test_brain.py`, `tests/test_text.py`

**Interfaces — Produces:**
- `EMOTIONS = ("neutral", "joy", "angry", "sorrow", "fun")`
- `take_emotion_tag(buffer: str) -> tuple[str | None, str, bool]` … (感情 or None, 残り, 判定済みか)。先頭（空白除く）が `[` で `]` まで来ていれば判定済み、`[` で始まり `]` が無く16文字未満なら未判定、それ以外は判定済み（印なし）
- `Brain.on_emotion: Callable[[str], None]`（既定は何もしない）。`stream_reply` は最初に判定が済んだ時点で1回だけ呼ぶ（印なし→ "neutral"）。履歴の返事は印を除いたもの
- `build_system_prompt` に「返事の先頭に [joy] [angry] [sorrow] [fun] [neutral] のどれか1つを付ける」を追加
- `clean_for_speech` は文中の `[joy]` などの印も消す

- [ ] **Step 1: 失敗するテスト**
```python
def test_take_tag_complete(): assert take_emotion_tag("[joy]やった") == ("joy", "やった", True)
def test_take_tag_partial(): assert take_emotion_tag("[jo") == (None, "[jo", False)
def test_take_tag_none(): assert take_emotion_tag("やあ") == (None, "やあ", True)
def test_unknown_tag_is_neutral(): assert take_emotion_tag("[happy]やあ") == ("neutral", "やあ", True)
def test_tag_split_across_chunks():  # Brain: chunks ["[jo", "y]今の", "すごい！次"] → yields ["今のすごい！"...], on_emotion == ["joy"], history に "[" なし
def test_no_tag_reports_neutral():   # chunks ["やあ。"] → on_emotion == ["neutral"]
def test_stray_tags_are_not_spoken(): assert clean_for_speech("いいね[fun]！") == "いいね！"
def test_system_prompt_asks_for_emotion_tag(): assert "[joy]" in build_system_prompt(CHARACTER)
```
- [ ] **Step 2:** FAIL / **Step 3:** 実装 / **Step 4:** 全 PASS / **Step 5:** Commit `feat: read emotion tags from replies`

### Task 2: 「どいて」「戻って」
**Files:** Modify `vtuber/router.py`, `vtuber/assistant.py` / Test `tests/test_router.py`, `tests/test_assistant.py`

**Interfaces — Produces:** `Intent.HIDE`, `Intent.SHOW`（最優先）。`Assistant(..., on_visibility: Callable[[bool], None] = lambda v: None)`。HIDE → `on_visibility(False)` して `yield "はーい、隠れるね。"`、SHOW → `on_visibility(True)` して `yield "ただいま！"`。LLM は呼ばない

- [ ] **Step 1: 失敗するテスト** — `test_hide_show_priority`（「ちょっとどいて」HIDE、「消えて」HIDE、「エラー出たから隠れて」HIDE、「戻って」SHOW、「出てきて」SHOW）、`test_hide_calls_visibility_without_llm`（`llm_requests == []`、`visibility == [False]`）
- [ ] **Step 2:** FAIL / **Step 3:** 実装 / **Step 4:** 全 PASS / **Step 5:** Commit `feat: hide and show the avatar by voice`

### Task 3: 再生中の音量を知らせる
**Files:** Modify `vtuber/player.py` / Test `tests/test_player.py`

**Interfaces — Produces:** `Player(..., on_level: Callable[[float], None] = lambda v: None)` … コールバックごとにそのブロックの RMS×4 を 0〜1 に丸めて通知、再生終了（停止含む）後に `on_level(0.0)`

- [ ] **Step 1: 失敗するテスト** — `test_player_reports_levels_and_zero_at_end`（FakeStream に振幅0.1のWAV → 最初の値 > 0、最後が 0.0、すべて 0〜1）
- [ ] **Step 2:** FAIL / **Step 3:** 実装 / **Step 4:** 全 PASS / **Step 5:** Commit `feat: report playback level for lip sync`

### Task 4: AvatarLink と設定
**Files:** Create `vtuber/avatar_link.py` / Modify `vtuber/config.py`, `config.yaml` / Test `tests/test_avatar_link.py`, `tests/test_config.py`

**Interfaces — Produces:**
- `AvatarConfig(enabled: bool, vrm_path: str | None, width: int, height: int)`、既定 `(False, None, 360, 600)`、`Config.avatar`
- `class AvatarLink(proc)` … `proc` は `stdin` と `poll()` を持つもの
  - `set_mouth(v: float)`（最新値だけ保持）、`set_emotion(e: str)`、`set_visible(v: bool)`、`close()`
  - 書き込みスレッドが約33msごとに、溜まった命令（順番どおり）と、変化した口の値を1行ずつ JSON で書く。書き込み失敗・プロセス終了後は黙って捨てる
- `start_avatar(cfg: AvatarConfig, avatar_dir: Path, popen=subprocess.Popen) -> tuple[AvatarLink | None, str | None]` … 無効→`(None, None)`、VRM が無い→`(None, "VRMファイルが見つかりません: …")`、`avatar_dir/node_modules/electron/dist/electron.exe` が無い→`(None, "…avatar フォルダで npm install …")`。起動引数 `[exe, avatar_dir, "--vrm", path, "--width", w, "--height", h]`

`config.yaml`:
```yaml
avatar:
  enabled: true
  vrm_path: C:/Users/haru0/Downloads/homare-nako.vrm   # 再配布禁止のモデルなので git に入れない
  width: 360
  height: 600
```

- [ ] **Step 1: 失敗するテスト** — `test_commands_are_written_as_json_lines`、`test_mouth_updates_are_coalesced`（1000回 set_mouth → 書かれた mouth 行は数行、最後の値が最新）、`test_send_after_process_died_is_ignored`（stdin.write が OSError → 例外なし）、`test_start_avatar_missing_vrm` / `_missing_electron` / `_ok`（偽 popen の引数を検査）、config の読み込み2件
- [ ] **Step 2:** FAIL / **Step 3:** 実装 / **Step 4:** 全 PASS / **Step 5:** Commit `feat: add avatar process link`

### Task 5: Electron アプリ（avatar/）
**Files:** Create `avatar/package.json`, `avatar/main.js`, `avatar/preload.js`, `avatar/index.html`, `avatar/renderer.js` / Modify `.gitignore`（`avatar/node_modules/`）

- main.js: 試作と同じウィンドウ（作業領域右下、引数の幅・高さ）。`ipcMain.handle("read-vrm")` で `fs.readFile`。stdin を行ごとに JSON.parse して `webContents.send("cmd", obj)`、`visible` は `win.showInactive()/hide()` も行う。stdin が閉じたら `app.quit()`
- preload.js: `contextBridge.exposeInMainWorld("homare", { readVrm, onCmd })`
- renderer.js: GLTFLoader + VRMLoaderPlugin で `parse`。`VRMUtils.rotateVRM0`。腕を下ろす（上腕を約70°）。カメラは head ボーンの少し下を中心に胸から上。まばたき（2〜6秒ごと、0.15秒）、呼吸（spine を小さく sin）、口（受け取った値を `aa` に、立ち上がり速く・閉じは少しゆっくり）、表情（指定を 0.8 へ 0.2 秒でなめらかに、他は 0 へ）、`vrm.update(dt)`

- [ ] **Step 1:** `cd avatar && npm install electron three @pixiv/three-vrm && node node_modules/electron/install.js`
- [ ] **Step 2:** 単体起動して（stdin から `{"mouth":0.8}` `{"emotion":"joy"}` を送る）スクリーンショットで確認: 右下に表示、背景透明、腕が下りている、顔が枠に収まる、口が開く、表情が変わる。Electron の合計メモリを記録
- [ ] **Step 3:** Commit `feat: add Electron VRM avatar window`

### Task 6: 本体への組み込みと実機確認
**Files:** Modify `vtuber/main.py`, `README.md`

- 起動時に `start_avatar(cfg.avatar, ROOT/"avatar")`、失敗理由は表示して続行
- `Player(on_level=avatar.set_mouth)`、`brain.on_emotion = avatar.set_emotion`、ターン終了の3秒後に `set_emotion("neutral")`（`threading.Timer`、次のターンが始まったら取り消し）
- `Assistant(on_visibility=avatar.set_visible)`。アバターが無ければすべて何もしない関数
- 終了時に `avatar.close()`
- README: `avatar` の準備（npm install と install.js）、`config.yaml` の `avatar:`、クレジット「VRMモデル: かなか式ナコちゃん（鹿仲茉菜）」
- [ ] **Step 1:** 実装、全 PASS
- [ ] **Step 2: 実機確認**（文字入力で）: 起動で右下に出る／話すと口が動く（再生中にスクショ）／嬉しい話で表情が変わり3秒後に戻る／「どいて」で消え「戻って」で戻る／上をクリックすると後ろに届く／メモリ記録
- [ ] **Step 3:** Commit `feat: show the avatar on the desktop`、`develop` へマージ
