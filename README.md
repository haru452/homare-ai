# AIキャラ話し相手（M1: しゃべるキャラ）

キーボードで話しかけると、キャラが自分の口調で返事して、VOICEVOX の声で読み上げます。

## 必要なもの

- [Ollama](https://ollama.com/) と、モデルの取得: `ollama pull gemma3:12b`
- [VOICEVOX](https://voicevox.hiroshiba.jp/)（アプリを起動しておくと、エンジンが `localhost:50021` で動きます）

## 準備（初回だけ）

```bash
python -m venv .venv
.venv/Scripts/python -m pip install httpx pyyaml numpy sounddevice pytest
```

## 起動

```bash
.venv/Scripts/python -m vtuber.main
```

`exit` か Ctrl+C で終了します。各返事のあとに `[最初の声まで X秒 / 全体 Y秒]` が出ます。

## キャラを変える

`config.yaml` を書き換えます。

- `character.name` / `character.persona` … 名前と性格・口調
- `character.speaker_id` … VOICEVOX の話者ID（`http://localhost:50021/speakers` で一覧が見られます）
- `tts.speed_scale` … 話す速さ

## テスト

```bash
.venv/Scripts/python -m pytest
```

## クレジット

VOICEVOX:冥鳴ひまり
