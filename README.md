# AIキャラ話し相手（M1: しゃべるキャラ）

キーボードで話しかけると、キャラが自分の口調で返事して、VOICEVOX の声で読み上げます。

## 必要なもの

- [Ollama](https://ollama.com/) と、モデルの取得: `ollama pull gemma3:12b`
- [VOICEVOX](https://voicevox.hiroshiba.jp/)（アプリを起動しておくと、エンジンが `localhost:50021` で動きます）

## 準備（初回だけ）

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e . pytest
```

## 起動

```bash
.venv/Scripts/python -m vtuber.main
```

`exit` か Ctrl+C で終了します。各返事のあとに `[最初の声まで X秒 / 全体 Y秒]` が出ます。

## 声で話す

`config.yaml` の `voice.enabled: true`（既定）なら、マイクに話しかけるだけで返事します。文字の入力もそのまま使えます。

- 話し終わって0.7秒黙ると返事が始まります（`voice.end_silence_ms`）
- ひまりが話している途中で話しかけると、止まってこちらの話を聞きます
- **Alt+V** でミュート／解除（ゲームを操作中でも効きます。`voice.mute_hotkey` で変更可）
- 初回の起動は音声認識モデルのダウンロードと準備で1〜2分かかります
- GPUメモリ（VRAM）は gemma3・音声認識・VOICEVOX で約12GB使います。重いときは `voice.stt_model: small` にしてください
- マイクが使えないときは、キーボードだけで動きます

## デスクトップのアバター

起動すると、画面の右下にほまれ（VRM）が出ます。背景は透明で、上をクリックしても後ろのウィンドウに届きます。
話すと口が動き、返事の気持ちに合わせて表情が変わります。「どいて」「消えて」「隠れて」で消え、「戻って」「出てきて」で戻ります。

初回だけ準備が必要です（Node.js が必要）:

```bash
cd avatar
npm install
node node_modules/electron/install.js
```

`config.yaml` の `avatar:` で VRM ファイルの場所と大きさを変えられます。アバターは Electron 全体で約450MBのメモリを使います。
準備ができていないときや VRM が見つからないときは、アバター無しで会話だけ続けます。

## タイマー

「5分のタイマーつけて」「3分後に教えて」「1時間半タイマー」のように頼むと、時間になったら「5分たったよ！」と1回知らせます。
「タイマー止めて」で全部止まり、「タイマーあと何分？」で残り時間を答えます。時間を言わなかったときは「何分にする？」と聞き返します。

## 画面を見てもらう

「これ見て」「画面どう？」「今何開いてるか見れる？」のように頼むと、その瞬間の画面を撮って答えます。
画面の画像はこのPCの Ollama にだけ渡し、検索APIには送りません。会話の履歴にも残しません。
ただし、ほまれが画面について話した内容（読み取った文字を含む）は履歴に残るので、続けて「これについて調べて」と頼むと検索語に入ることがあります。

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

- VOICEVOX:冥鳴ひまり
- VRMモデル: かなか式ナコちゃん（鹿仲茉菜）。再配布禁止のため、このリポジトリには含めていません
