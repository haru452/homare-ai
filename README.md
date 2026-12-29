# Homare — an AI companion on your desktop

English | [日本語](README.ja.md)

Homare (ほまれ) is an AI character who keeps you company while you play games or build them in Unity.
Talk to her through your microphone and she answers in her own voice and manner. Her avatar stands in the bottom-right corner of your screen.

https://github.com/user-attachments/assets/f3b50eb7-95eb-4b7e-a6d1-186505d6c604

Ask "今何が見えてる？" ("What can you see right now?") and Homare looks at your screen and answers (voice: VOICEVOX:冥鳴ひまり (Meimei Himari) / model: かなか式ナコちゃん (鹿仲茉菜), modified). The video is in Japanese because her Japanese voice is the anime-style one she was made with. She can also talk in English (see below).

Everything runs on your own PC. The only thing sent to the internet is the search query, and only when web search is used.

- Thinking up replies: [Ollama](https://ollama.com/) (`gemma3:12b`)
- Voice: [VOICEVOX](https://voicevox.hiroshiba.jp/) (冥鳴ひまり / Meimei Himari). English voice: [Kokoro](https://github.com/thewh1teagle/kokoro-onnx)
- Speech recognition: faster-whisper
- Avatar: Electron + VRM

**Homare also works in English.** Start her with `.venv/Scripts/python -m vtuber.main --lang en` (or double-click `start_en.bat`) and she listens, replies and speaks in English. In English you can chat, ask her to look at your screen ("look at this", "what do you see"), look things up ("look it up", "search for ...") and ask about Unity errors. See "Speaking English" for the one-time setup.

Japanese is her main language, so most example phrases below are given in Japanese with their meaning in English.

## What she can do

- Talk with you by voice or keyboard, in Japanese or, in English mode, in English
- Look at your screen, start conversations about it and answer questions
- Timers
- Explain Unity errors and how to fix them, and look things up on the web
- Streaming mode: read out your own words in Homare's voice
- VRChat mode: turn your words into Homare's voice and send it to VRChat (a voice changer)

## Requirements

- Windows
- Python 3.12 or later
- [Ollama](https://ollama.com/), with the model pulled: `ollama pull gemma3:12b`
- [VOICEVOX](https://voicevox.hiroshiba.jp/) (while the app is running, its engine listens on `localhost:50021`)
- For the avatar: Node.js and a VRM file (bring your own)
- A GPU (about 12GB of VRAM). If you have less, see "Talking by voice" below

## Setup (first time only)

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e . pytest
```

For the avatar, also run:

```bash
cd avatar
npm install
node node_modules/electron/install.js
```

Then put your VRM file at `avatar/vrm/model.vrm`. To keep it somewhere else, set `avatar.vrm_path` in `config.yaml` to that location.

## Starting

```bash
.venv/Scripts/python -m vtuber.main
```

This starts her in Japanese. To start her in English, add `--lang en` (see "Speaking English"). You can also double-click `start_ja.bat` (Japanese) or `start_en.bat` (English) in the project folder.

Type `exit` or press Ctrl+C to quit. After each reply you'll see `[最初の声まで X秒 / 全体 Y秒]` (time to first voice / total time).

## Talking by voice

With `voice.enabled: true` in `config.yaml` (the default), just speak into your microphone and she replies. You can also type.

- She starts replying once you've been quiet for 0.7 seconds (`voice.end_silence_ms`)
- If you talk while she's speaking, she stops and listens to you
- **Alt+V** mutes and unmutes, even while you're playing a game (change the key with `voice.mute_hotkey`)
- The first launch takes a minute or two to download and prepare the speech recognition model
- gemma3, speech recognition and VOICEVOX together use about 12GB of GPU memory (VRAM). If it's too heavy, set `voice.stt_model: small`
- If no microphone is available, she runs with the keyboard only

## Using your phone as a microphone

If your PC has no microphone, you can use the browser on a phone (on the same Wi-Fi) as one. No app to install and no virtual microphone driver needed.

1. After adding this feature, run `.venv/Scripts/python -m pip install -e .` once to install the part that creates the certificate
2. Set `voice.mic` in `config.yaml` to `phone`
3. Start as usual, and a URL like `https://192.168.x.x:8443/?k=...` appears in the terminal
4. Open that URL in Chrome on your phone. The first time, Chrome says "Your connection is not private". Tap "Advanced" and then "Proceed to the site (unsafe)". The warning is expected, because the certificate was made on your own PC
5. Tap "話す" (Talk) and allow the microphone, and what you say reaches Homare

- If Windows Firewall asks on first launch, allow "Private networks" only
- Keep the page open with the screen on. If the screen turns off or you switch to another app, the sound stops (it comes back as soon as you reconnect)
- The `k=...` in the URL is a passphrase that keeps other people on the same Wi-Fi from connecting. It's saved in `certs/` with the certificate, so the URL stays the same every time
- The phone's audio stays on your PC and is never sent anywhere else. Change the port with `voice.phone_port`
- It also works in streaming mode (`--stream`) and VRChat mode (`--vrc`)

To go back to your PC's microphone, set `voice.mic` in `config.yaml` to `pc` and restart (`pc` is the default). With `pc`, Windows' default microphone is used. Nothing else needs to change.

## Speaking English

Homare has a Japanese mode and an English mode, and you pick one when you start her. In English mode she listens in English, replies in English and reads her replies out in an English voice. Japanese mode works as before.

| Mode | Command | Or double-click |
|---|---|---|
| Japanese (default) | `.venv/Scripts/python -m vtuber.main` (same as `--lang ja`) | `start_ja.bat` |
| English | `.venv/Scripts/python -m vtuber.main --lang en` | `start_en.bat` |

To start in English every time without `--lang`, set `language: en` at the top of `config.yaml`. `--lang` wins over that setting. `--lang en` also works with `--stream` and `--vrc`.

Before you use English mode for the first time, run this once (it downloads the English voice model, about 120MB, into `models/kokoro/`):

```bash
.venv/Scripts/python -m pip install -e .
.venv/Scripts/python -m vtuber.kokoro_voice
```

- The English voice is Kokoro (speaker `af_heart`). It runs on your PC's CPU, so it uses no extra GPU memory (VRAM). It adds about 300MB of RAM
- Keep VOICEVOX running in English mode too. A few fixed lines, such as the reply when you hide the avatar, are still Japanese and use the Japanese voice
- Change the voice with `english.voice` (`af_bella`, `af_nicole`, `af_sky` and others), the speed with `english.speed`, and the name she uses in English with `english.name`
- In English mode you can chat, ask her to look at the screen ("look at this", "what do you see"), look things up ("look it up", "search for ...") and ask about Unity errors (include "error"). Timer alerts and her reaction to head pats are in English too
- Setting timers, hiding the avatar and stopping screen-watching only have Japanese phrases, so they don't work by voice in English mode. Typing the Japanese phrase still works
- If the English voice isn't set up, English mode stops at startup and says why

## Listening to music while you use her

- Lyrics marked with ♪, and sounds that Whisper judges probably aren't a human voice, are ignored automatically.
- If you play songs with vocals through speakers, set `voice.wake_word` in `config.yaml` to `"ほまれ"`. She then only replies to sentences that include her name ("ほまれ、これ見て", "Homare, look at this"), and the singing can no longer cut her off. Set it back to `""` to undo this.
- Listening on headphones is the surest fix, since the music never reaches the microphone.
- Homare ignores the microphone while she's speaking and for 0.8 seconds after, so she doesn't answer her own voice from the speakers. If you use headphones and want to interrupt her by talking, set `voice.listen_while_speaking` to `true`.

## The desktop avatar

When you start the app, Homare appears in the bottom-right corner of your screen. The background is transparent, and clicks on her pass through to the window behind.

- Drag her body to pick her up, and she dangles her legs. Let go and she drops and lands on top of the taskbar
- Click her head (release without dragging) and she reacts as if being patted. Clicking repeatedly triggers it at most once every 3 seconds
- Her mouth moves when she talks, and her expression follows the mood of her reply (joy, anger, sadness, fun and surprise). If her mood changes partway through a reply, her face changes from that sentence on. Expressions missing from the VRM are logged to avatar/avatar.log
- Say "どいて" (move), "消えて" (disappear) or "隠れて" (hide) and she disappears. Say "戻って" (come back) or "出てきて" (come out) and she returns
- If the VRM contains a list of outfits, ask "袴に着替えて" ("change into the hakama") and she changes clothes. "着替えて" ("change your outfit") alone picks the next one
- Put Mixamo animations in `avatar/animations/` and she uses them. Without them she uses hand-made motions. Mixamo files can't be redistributed, so they aren't in git
  - `idle.fbx`: standing
  - `held.fbx`: being picked up
  - `fall.fbx`: falling
  - Export settings: FBX Binary, Without Skin, 30fps

Change the VRM file's location and the avatar's size under `avatar:` in `config.yaml`. The avatar uses about 450MB of memory for Electron as a whole.
If the avatar isn't set up or the VRM file can't be found, the conversation carries on without it.

## Looking at your screen on her own

When you aren't talking, Homare looks at your screen once a minute and speaks up if something catches her interest. If she has nothing to say, she stays quiet.

- Say "画面見るのやめて" (stop looking at the screen) to stop this, and "また画面見てて" (keep watching the screen again) to resume
- Change the interval with `look.interval_sec` in `config.yaml`. To turn it off, set `look.enabled: false`
- She doesn't look while you're talking, while she's speaking to you, while muted, or while she's hidden after "どいて"
- Screen images go only to Ollama on your PC and are never saved

## Asking her to look at your screen

Ask with something like "これ見て" (look at this), "画面どう？" (how does the screen look?) or "今何開いてるか見れる？" (can you see what I have open?), and she takes a screenshot and answers. She also looks when you tell her something is on the screen, like "画面に今表示してるよ" (it's on my screen now) or "これ見せるね" (let me show you this). And if a normal chat reply would start with "見せて！" (show me!), she looks at the screen right away and answers instead.

- Screen images go only to Ollama on your PC. They aren't sent to the search API and aren't kept in the conversation history
- What Homare says about the screen (including any text she read from it) does stay in the history. So if you then say "これについて調べて" (look this up), that content may end up in the search query

## Timers

Ask with something like "5分のタイマーつけて" (set a 5-minute timer), "3分後に教えて" (tell me in 3 minutes) or "1時間半タイマー" (an hour-and-a-half timer), and when the time is up she tells you once, like "5分たったよ！" (5 minutes are up!).

- "タイマー止めて" (stop the timer) stops all timers
- "タイマーあと何分？" (how many minutes left on the timer?) gets you the time remaining
- If you don't say how long, she asks "何分にする？" (how many minutes?)

## Asking about Unity errors and looking things up

- Include the word **エラー** (error), as in "このエラー何？" (what's this error?), and she reads the latest error from Unity's `Editor.log`, searches for it and explains what it means and how to fix it. The full error and reference URLs are printed in the terminal
- Say "〇〇調べて" (look up ...), "検索して" (search) or "ググって" (google it) and she searches the web and answers. "これについて調べて" (look this up) searches the topic or error you were just talking about
- To check errors from a built game, set `unity.log_path` in `config.yaml` to the location of `Player.log`

Search needs a [Serper](https://serper.dev) API key. Without one, she can still explain errors.

```powershell
setx SERPER_API_KEY "取得したキー"
```

Replace `取得したキー` with your key. After setting it, reopen the terminal before starting.

## Streaming mode

```bash
.venv/Scripts/python -m vtuber.main --stream
```

Turns what you say into text and plays it in Homare's voice through your headphones, while she moves her mouth in the corner.
AI replies, looking at the screen and timers are off. Ollama isn't used either, so VOICEVOX is all you need running.

- Sentences are read out in order. If you speak during a read-out, the previous sentence isn't cut off
- If you keep talking for 4 seconds or more, she splits at a breath (a 0.25-second pause) and starts reading early, so you don't have to wait until you finish a long stretch
- Each sentence prints `[待ち / 文字起こし / 順番待ち / 声づくり → 話し終わりから]` (wait / transcription / queue / voice synthesis → since you finished speaking) in seconds, to help find what's slow
- Typed sentences are read out too
- **Alt+V** mutes and unmutes. To keep it out of recordings, she doesn't announce it by voice and only prints it in the terminal
- Type `exit` or press Ctrl+C to quit (she doesn't say goodbye)
- When recording, capture only the PC's audio and not the microphone

## VRChat mode (voice changer only)

```bash
.venv/Scripts/python -m vtuber.main --vrc
```

Like streaming mode, this reads out what you say in Homare's voice. There are two differences:

- No avatar is shown
- The voice goes to a virtual cable (VB-CABLE). Set VRChat's microphone to that cable and others hear only Homare's voice. With `vrc.monitor: true`, the same voice also plays in your own headphones

Before using it for the first time, do this setup once:

1. Download VB-CABLE from https://vb-audio.com/Cable/. Run `VBCABLE_Setup_x64.exe` as administrator to install it, then restart your PC
2. Leave Windows' default microphone as your own microphone (Homare listens through it)
3. In VRChat, set "Settings → Audio → Microphone" to "CABLE Output"

To use a different virtual cable, set `vrc.output_device` in `config.yaml` to part of that output device's name. Mute (Alt+V) and `exit` work the same as in streaming mode.

## Changing the character

Edit `config.yaml`:

- `character.name` / `character.persona`: her name, personality and way of speaking
- `character.speaker_id`: the VOICEVOX speaker ID (see the list at `http://localhost:50021/speakers`). If you change the speaker, update the credits below to match
- `tts.speed_scale`: how fast she talks

## Tests

```bash
.venv/Scripts/python -m pytest
```

## Credits

- Voice: VOICEVOX:冥鳴ひまり
- English voice: Kokoro ([hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), Apache-2.0)
- VRM model used by the author: かなか式ナコちゃん (鹿仲茉菜), used with modifications. Unauthorized redistribution is prohibited, so it isn't included in this repository
