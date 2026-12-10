"""配信モード: 自分が話した言葉を文字にして、キャラの声で読み上げる（AIの返事はしない）。

録画に入るので、ミュートや終了の決まり文句は声に出さず、ターミナルに出すだけにする。
Ollama は使わないので、VOICEVOX と音声認識だけで動く。
"""

import queue
import sys
import threading
from collections.abc import Callable
from pathlib import Path

import httpx

from vtuber.avatar_link import start_avatar
from vtuber.config import Config
from vtuber.hotkey import start_mute_hotkey
from vtuber.player import Player
from vtuber.text import clean_for_speech
from vtuber.tts import TtsError, Voicevox


def prepare_stream(vv: Voicevox, speaker_id: int) -> list[str]:
    """VOICEVOX が動いているか確かめ、話者を先に読み込む。失敗したら案内メッセージを返す。"""
    try:
        vv.version()
    except TtsError:
        return ["VOICEVOXが起動していません。VOICEVOXアプリを起動してください。"]
    try:
        vv.initialize_speaker(speaker_id)
    except TtsError:
        return [f"話者ID {speaker_id} を準備できませんでした。config.yaml の speaker_id を確認してください。"]
    return []


def stream_loop(
    inbox: queue.Queue,
    synthesize: Callable[[str], bytes],
    play: Callable[[bytes], None],
    log: Callable[[str], None],
) -> None:
    """届いた文を1つずつ順番に読み上げる。読み上げ中に届いた文は、終わってから読む。"""
    while True:
        kind, text = inbox.get()
        if kind == "exit":
            return
        text = clean_for_speech(text)
        if not text:
            continue
        try:
            play(synthesize(text))
        except Exception as e:  # 1文の失敗では止まらない（VOICEVOXの一時的なエラー、ヘッドホンが抜けた等）
            log(f"[エラー] {e}")


def make_toggle_mute(listener, log: Callable[[str], None]) -> Callable[[], None]:
    def toggle() -> None:
        if not listener.alive:
            log("[マイクが止まっているので、ミュートは切り替えられません]")
            return
        listener.muted = not listener.muted
        log("[ミュート中]" if listener.muted else "[ミュート解除]")

    return toggle


def run_stream(cfg: Config, avatar_dir: Path) -> None:
    from vtuber.main import build_listener  # main が stream を読み込むので、循環を避けてここで読む

    def log(line: str) -> None:
        print(line, flush=True)

    vv = Voicevox(httpx.Client(), cfg.tts)
    problems = prepare_stream(vv, cfg.character.speaker_id)
    if problems:
        for p in problems:
            print(p)
        sys.exit(1)

    print("配信モード: 準備中...")
    avatar, avatar_reason = start_avatar(
        cfg.avatar,
        avatar_dir,
        on_dead=lambda: log("[アバターが止まりました。理由は avatar/avatar.log にあります]"),
        face=True,
    )
    if avatar_reason:
        print(f"{avatar_reason}（アバター無しで続けます）")
    player = Player(
        cfg.audio.output_device,
        on_underflow=lambda n: log(f"[音の送り出しが {n} 回遅れました（PC側の途切れ）]"),
        on_level=avatar.set_mouth if avatar is not None else (lambda v: None),
    )
    inbox: queue.Queue = queue.Queue()

    def on_text(text: str) -> None:
        log(f"あなた: {text}")
        inbox.put(("text", text))

    def on_listener_error(e: Exception) -> None:
        log(f"[音声入力のエラー] {type(e).__name__}: {e}")

    if cfg.voice.enabled:
        print("音声認識を準備中…（初回は1〜2分かかります）")
    listener, reason = build_listener(cfg.voice, lambda: None, on_text, on_error=on_listener_error)
    if reason:
        print(f"{reason}（キーボードだけで続けます）")
    if listener is not None:
        threading.Thread(target=listener.run, daemon=True).start()
        try:
            start_mute_hotkey(cfg.voice.mute_hotkey, make_toggle_mute(listener, log))
        except Exception as e:
            print(f"ミュートキーを登録できませんでした: {e}")

    def read_keyboard() -> None:
        try:
            while True:
                text = input().strip()
                if text == "exit":
                    break
                if text:
                    inbox.put(("text", text))
        except (EOFError, KeyboardInterrupt):
            pass
        inbox.put(("exit", None))

    threading.Thread(target=read_keyboard, daemon=True).start()

    howto = "話すか文字を入力すると" if listener else "文字を入力すると"
    mute = f"{cfg.voice.mute_hotkey} でミュート、" if listener else ""
    print(f"配信モード: 準備できたよ（{howto}{cfg.character.name}の声で読み上げます。{mute}終わるときは exit）")
    try:
        stream_loop(inbox, lambda t: vv.synthesize(t, cfg.character.speaker_id), player.play, log)
    except KeyboardInterrupt:
        print()
    print("配信モードを終わります。")
    if avatar is not None:
        avatar.close()
