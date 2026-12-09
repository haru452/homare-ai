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

## Unityのエラーを聞く・調べてもらう

- 「このエラー何？」のように **エラー** を含めて話しかけると、Unity の `Editor.log` から最新のエラーを読み、検索して意味と直し方を教えてくれます。エラー全文と参考URLは画面に出ます。
- 「〇〇調べて」「検索して」「ググって」で Web 検索して答えます。「これについて調べて」は直前の話題やエラーについて調べます。
- ビルド版のエラーを見たいときは、`config.yaml` の `unity.log_path` に `Player.log` の場所を書きます。

検索には [Serper](https://serper.dev) の API キーが必要です（無くてもエラー解説はできます）。

```powershell
setx SERPER_API_KEY "取得したキー"
```

設定したら、ターミナルを開き直してから起動してください。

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
