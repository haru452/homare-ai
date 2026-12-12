"""配信モード: 自分が話した言葉を文字にして、キャラの声で読み上げる（AIの返事はしない）。

録画に入るので、ミュートや終了の決まり文句は声に出さず、ターミナルに出すだけにする。
Ollama は使わないので、VOICEVOX と音声認識だけで動く。
"""

import queue
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from vtuber.avatar_link import start_avatar
from vtuber.config import Config
from vtuber.hotkey import start_mute_hotkey
from vtuber.player import Player
from vtuber.stt import load_transcriber
from vtuber.text import clean_for_speech
from vtuber.tts import TtsError, Voicevox
from vtuber.vrc import VB_CABLE_HELP, play_on_all, query_output_device

# 長くしゃべっても早く読み上げ始めるよう、この長さを超えたら息つぎ（0.25秒の間）で区切る
SOFT_MAX_MS = 4000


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


@dataclass(frozen=True)
class Heard:
    """声から文字になった文の時刻（反応の遅さを段階ごとに測るため）。"""

    arrived_at: float  # 文字になった時刻（clock の値）
    transcribe_sec: float  # 文字にするのにかかった秒数
    wait_sec: float  # 話し終わりと判断するまで黙って待った秒数


class TimedTranscriber:
    """文字起こしにかかった時間を last_sec に残す。"""

    def __init__(self, inner, clock: Callable[[], float] = time.perf_counter):
        self.inner = inner
        self.clock = clock
        self.last_sec = 0.0

    def transcribe(self, audio):
        start = self.clock()
        try:
            return self.inner.transcribe(audio)
        finally:
            self.last_sec = self.clock() - start

    def warm_up(self) -> None:
        self.inner.warm_up()


def timing_line(heard: Heard | None, started: float, synth_sec: float) -> str:
    if heard is None:  # キーボードで打った文
        return f"[声づくり {synth_sec:.1f}秒]"
    queued = started - heard.arrived_at
    total = heard.wait_sec + heard.transcribe_sec + queued + synth_sec
    return (
        f"[待ち {heard.wait_sec:.1f}秒 / 文字起こし {heard.transcribe_sec:.1f}秒 / "
        f"順番待ち {queued:.1f}秒 / 声づくり {synth_sec:.1f}秒 → 話し終わりから {total:.1f}秒]"
    )


def stream_loop(
    inbox: queue.Queue,
    synthesize: Callable[[str], bytes],
    play: Callable[[bytes], None],
    log: Callable[[str], None],
    clock: Callable[[], float] = time.perf_counter,
) -> None:
    """届いた文を1つずつ順番に読み上げる。読み上げ中に届いた文は、終わってから読む。

    inbox の要素: ("text", 文) / ("text", 文, Heard) / ("exit", None)。声が出る直前に、かかった時間を log に出す。
    """
    while True:
        kind, text, *rest = inbox.get()
        if kind == "exit":
            return
        heard = rest[0] if rest else None
        text = clean_for_speech(text)
        if not text:
            continue
        try:
            started = clock()
            wav = synthesize(text)
            log(timing_line(heard, started, clock() - started))
            play(wav)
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


def run_stream(cfg: Config, avatar_dir: Path, vrc: bool = False, language: str = "ja") -> None:
    """vrc=True なら、アバターを出さず、声を仮想ケーブル（VRChat のマイク）に流す。"""
    from vtuber.main import build_listener, english_voice  # main が stream を読み込むので、循環を避けてここで読む
    from vtuber.voices import Voices

    def log(line: str) -> None:
        print(line, flush=True)

    vv = Voicevox(httpx.Client(), cfg.tts)
    problems = prepare_stream(vv, cfg.character.speaker_id)
    if problems:
        for p in problems:
            print(p)
        sys.exit(1)

    english = english_voice(cfg, language)
    voices = Voices(
        lambda t: vv.synthesize(t, cfg.character.speaker_id), english.synthesize if english is not None else None
    )
    mode = "VRChatモード" if vrc else "配信モード"
    on_underflow = lambda n: log(f"[音の送り出しが {n} 回遅れました（PC側の途切れ）]")  # noqa: E731
    print(f"{mode}: 準備中...")
    if vrc:
        cable = query_output_device(cfg.vrc.output_device)
        if cable is None:
            print(VB_CABLE_HELP.format(name=cfg.vrc.output_device))
            sys.exit(1)
        avatar = None
        outputs = [Player(cable, on_underflow=on_underflow)]
        if cfg.vrc.monitor:
            outputs.append(Player(cfg.audio.output_device, on_underflow=on_underflow))
        play = play_on_all([p.play for p in outputs])
    else:
        avatar, avatar_reason = start_avatar(
            cfg.avatar,
            avatar_dir,
            on_dead=lambda: log("[アバターが止まりました。理由は avatar/avatar.log にあります]"),
            face=True,
        )
        if avatar_reason:
            print(f"{avatar_reason}（アバター無しで続けます）")
        play = Player(
            cfg.audio.output_device,
            on_underflow=on_underflow,
            on_level=avatar.set_mouth if avatar is not None else (lambda v: None),
        ).play
    inbox: queue.Queue = queue.Queue()
    timed: list[TimedTranscriber] = []  # 音声認識を読み込んだら入る

    def load_timed(voice_cfg):
        t = TimedTranscriber(load_transcriber(voice_cfg, language=language))
        timed.append(t)
        return t

    def on_text(text: str) -> None:
        log(f"あなた: {text}")
        waited = listener.last_end_silence_ms / 1000 if listener is not None else 0.0
        inbox.put(("text", text, Heard(time.perf_counter(), timed[0].last_sec, waited)))

    def on_listener_error(e: Exception) -> None:
        log(f"[音声入力のエラー] {type(e).__name__}: {e}")

    if cfg.voice.enabled:
        print("音声認識を準備中…（初回は1〜2分かかります）")
    listener, reason = build_listener(
        cfg.voice, lambda: None, on_text, on_error=on_listener_error, load=load_timed, soft_max_ms=SOFT_MAX_MS
    )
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
    print(f"{mode}: 準備できたよ（{howto}{cfg.character.name}の声で読み上げます。{mute}終わるときは exit）")
    try:
        stream_loop(
            inbox,
            voices,  # 英語モードなら英語の声で読む
            play,
            log,
        )
    except KeyboardInterrupt:
        print()
    print(f"{mode}を終わります。")
    if avatar is not None:
        avatar.close()
