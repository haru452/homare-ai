"""キーボードで話しかけると、キャラが声で返事するコンソールアプリ。

使い方: .venv/Scripts/python -m vtuber.main [--config config.yaml]
"""

import argparse
import itertools
import os
import queue
import threading
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import numpy as np

from vtuber.assistant import SPONTANEOUS_TEXT, Assistant
from vtuber.avatar_link import start_avatar
from vtuber.brain import Brain, LlmError, build_system_prompt
from vtuber.config import Config, VoiceConfig, load_config
from vtuber.hotkey import start_mute_hotkey
from vtuber.listener import Listener, mic_frames
from vtuber.pipeline import TurnControl, run_turn
from vtuber.player import Player
from vtuber.screen import capture_screen_png, screen_fingerprint
from vtuber.search import SerperSearch, load_api_key
from vtuber.timer import Timers
from vtuber.segmenter import Segmenter
from vtuber.stt import Transcriber, load_transcriber
from vtuber.tts import TtsError, Voicevox
from vtuber.unity_log import default_log_path
from vtuber.voices import Voices
from vtuber.vad import SileroVad
from vtuber.watcher import ScreenWatcher
from vtuber.wake import voice_callbacks
from vtuber.wardrobe import read_wardrobe
from vtuber.touch import TouchReactor
from vtuber.lines import head_reactions_for, lines_for

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config.yaml"
NEUTRAL_AFTER_SEC = 3.0  # 話し終えてから表情を戻すまで


def check_services(llm_client: httpx.Client, cfg: Config, vv: Voicevox) -> list[str]:
    problems: list[str] = []
    try:
        r = llm_client.get(f"{cfg.llm.host}/api/tags", timeout=5)
        r.raise_for_status()
        names = {m.get("name") for m in r.json().get("models", [])}
        if cfg.llm.model not in names:
            problems.append(
                f"モデル {cfg.llm.model} がありません。ollama pull {cfg.llm.model} を実行してください。"
            )
    except httpx.HTTPError:
        problems.append("Ollamaが起動していません。Ollamaアプリを起動してください。")
    try:
        vv.version()
    except TtsError:
        problems.append("VOICEVOXが起動していません。VOICEVOXアプリを起動してください。")
    return problems


def warm_up(client: httpx.Client, cfg: Config) -> None:
    """モデルを先にVRAMへ載せて、1回目の返事が遅くならないようにする。"""
    client.post(
        f"{cfg.llm.host}/api/chat",
        json={"model": cfg.llm.model, "messages": [], "keep_alive": cfg.llm.keep_alive},
        timeout=300,
    )


def prepare(client: httpx.Client, cfg: Config, vv: Voicevox) -> list[str]:
    """モデルと話者を先に読み込む。失敗したら案内メッセージを返す。"""
    problems: list[str] = []
    try:
        warm_up(client, cfg)
    except httpx.HTTPError:
        problems.append(
            f"Ollamaでモデル {cfg.llm.model} を読み込めませんでした。Ollamaを再起動して、もう一度試してください。"
        )
    try:
        vv.initialize_speaker(cfg.character.speaker_id)
    except TtsError:
        problems.append(
            f"話者ID {cfg.character.speaker_id} を準備できませんでした。config.yaml の speaker_id を確認してください。"
        )
    return problems


def english_voice(cfg: Config, language: str, load=None):
    """英語モードなら Kokoro の声を用意する。日本語モードなら None。

    英語モードで用意できなければ、理由と準備の手順を出して終わる（英語では話せないため）。
    """
    if language != "en":
        return None
    if load is None:
        from vtuber.kokoro_voice import load_kokoro as load
    print("英語の声を準備中…")
    voice, reason = load(cfg.english)
    if reason:
        print(f"{reason}\n（日本語で使うときは --lang en を付けずに起動してください）")
        sys.exit(1)
    return voice


def frame_source(cfg: VoiceConfig) -> Callable[[], Iterator[np.ndarray]]:
    """voice.mic の設定に合わせて、音の取り出し口（PCのマイクかスマホ）を選ぶ。"""
    if cfg.mic == "phone":
        from vtuber.phone_mic import phone_frames

        return lambda: phone_frames(cfg.phone_port, ROOT / "certs")
    return mic_frames


ECHO_TAIL_SEC = 0.8  # 話し終わってからも少し聞き流す（部屋の響きや、スマホから届く音の遅れのぶん）


def own_voice_guard(cfg: VoiceConfig, player) -> Callable[[], bool]:
    """ほまれが話している間と直後は聞き流す。スピーカーの声をマイクが拾って、自分に返事しないように。"""
    if cfg.listen_while_speaking:
        return lambda: False
    return lambda: player.speaking(ECHO_TAIL_SEC)


def mic_open_error(cfg: VoiceConfig, e: Exception) -> str:
    """マイクを開けなかった理由を、次にやることと一緒に返す。"""
    if cfg.mic == "phone":
        if isinstance(e, ModuleNotFoundError):
            hint = "証明書を作る部品がありません。.venv/Scripts/python -m pip install -e . を実行してください"
        elif isinstance(e, OSError) and (getattr(e, "winerror", None) in (10048, 10013) or "in use" in str(e)):
            hint = f"ポート {cfg.phone_port} が使われています。config.yaml の voice.phone_port を別の番号にしてください"
        else:
            hint = str(e)
        return f"スマホのマイクの受け口を準備できませんでした: {hint}"
    return (
        f"PCのマイクを開けませんでした: {e}\n"
        "  Windows の既定のマイクが無いようです。スマホをマイクにするなら、config.yaml の voice.mic を phone にしてください"
    )


def build_listener(
    cfg: VoiceConfig,
    on_speech_start: Callable[[], None],
    on_text: Callable[[str], None],
    make_frames: Callable[[], Iterator[np.ndarray]] | None = None,
    on_error: Callable[[Exception], None] = lambda e: None,
    load: Callable[[VoiceConfig], Transcriber] = load_transcriber,
    soft_max_ms: int | None = None,
    deaf: Callable[[], bool] = lambda: False,
) -> tuple[Listener | None, str | None]:
    """マイク・VAD・音声認識をそろえる。失敗したら (None, 理由) を返し、キーボードだけで続けられるようにする。

    soft_max_ms: これより長くしゃべり続けたら、息つぎの短い間でも区切る（配信モード用）。
    """
    if not cfg.enabled:
        return None, None
    if make_frames is None:
        make_frames = frame_source(cfg)
    try:
        frames = make_frames()
        first = next(frames)  # ここでマイクが開く（スマホなら受け口のサーバーが立つ）
    except Exception as e:
        return None, mic_open_error(cfg, e)
    try:
        transcriber = load(cfg)
        transcriber.warm_up()
    except Exception as e:
        return None, f"音声認識を準備できませんでした: {e}"
    listener = Listener(
        frames=itertools.chain([first], frames),
        vad_prob=SileroVad().prob,
        segmenter=Segmenter(
            min_speech_ms=cfg.min_speech_ms, end_silence_ms=cfg.end_silence_ms, soft_max_ms=soft_max_ms
        ),
        transcribe=transcriber.transcribe,
        on_speech_start=on_speech_start,
        on_text=on_text,
        on_error=on_error,
        deaf=deaf,
    )
    return listener, None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--stream", action="store_true", help="配信モード: 話した言葉をキャラの声で読み上げる")
    parser.add_argument("--vrc", action="store_true", help="VRChatモード: アバター無しで、声を仮想ケーブルに流す")
    parser.add_argument(
        "--lang", choices=("ja", "en"), help="話す言葉: ja = 日本語、en = 英語（省くと config.yaml の language）"
    )
    args = parser.parse_args()

    try:
        cfg = load_config(args.config)
    except ValueError as e:
        print(e)
        sys.exit(1)
    language = args.lang or cfg.language
    if args.stream or args.vrc:
        from vtuber.stream import run_stream

        run_stream(cfg, ROOT / "avatar", vrc=args.vrc, language=language)
        return
    name = cfg.character.name
    client = httpx.Client()
    vv = Voicevox(client, cfg.tts)

    problems = check_services(client, cfg, vv)
    if problems:
        for p in problems:
            print(p)
        sys.exit(1)

    print(f"{name}: 準備中...")
    problems = prepare(client, cfg, vv)
    if problems:
        for p in problems:
            print(p)
        sys.exit(1)
    english = english_voice(cfg, language)
    lines = lines_for(language)
    inbox: queue.Queue = queue.Queue()  # 声・キーボード・タイマー・アバターから来ること（先に作る）
    touch = TouchReactor(reactions=head_reactions_for(language))
    avatar, avatar_reason = start_avatar(
        cfg.avatar,
        ROOT / "avatar",
        on_dead=lambda: print("[アバターが止まりました。理由は avatar/avatar.log にあります]", flush=True),
        on_touch=lambda part: inbox.put(("touch", part)),
    )
    if avatar_reason:
        print(f"{avatar_reason}（アバター無しで続けます）")
    english_name = cfg.english.name if english is not None else None
    brain = Brain(client, cfg.llm, build_system_prompt(cfg.character, english_name))
    if avatar is not None:
        brain.on_emotion = avatar.set_emotion
    player = Player(
        cfg.audio.output_device,
        on_underflow=lambda n: print(f"[音の送り出しが {n} 回遅れました（PC側の途切れ）]", flush=True),
        on_level=avatar.set_mouth if avatar is not None else (lambda v: None),
    )
    api_key = load_api_key(os.environ)
    searcher = SerperSearch(client, api_key) if api_key else None
    if searcher is None:
        print("（検索APIキー未設定: 調べものはできません）")
    log_path = Path(cfg.unity.log_path) if cfg.unity.log_path else default_log_path()
    avatar_visible = [True]

    def set_visible(visible: bool) -> None:
        avatar_visible[0] = visible
        if avatar is not None:
            avatar.set_visible(visible)

    def set_watch(on: bool) -> None:
        watcher.enabled = on

    def own_avatar():
        """画面を撮るとき塗りつぶす、ほまれ自身のアバターの場所（隠れているときや無いときは None）。"""
        if avatar is None or not avatar_visible[0]:
            return None
        return avatar.window_rect()

    assistant = Assistant(
        brain,
        searcher,
        log_path,
        lambda line: print(f"  {line}", flush=True),
        capture=lambda: capture_screen_png(own_avatar()),
        on_visibility=set_visible,
        timers=Timers(on_fire=lambda label: inbox.put(("timer", label))),
        on_watch=set_watch,
        fingerprint=lambda: screen_fingerprint(own_avatar()),
        language=language,
        outfits=read_wardrobe(cfg.avatar.vrm_path) if avatar is not None else None,
        on_outfit=avatar.set_outfit if avatar is not None else (lambda name: None),
    )
    neutral_timer: threading.Timer | None = None

    def schedule_neutral() -> None:
        """話し終えて少したったら、表情を元に戻す（前の予約は取り消す）。"""
        nonlocal neutral_timer
        if avatar is None:
            return
        if neutral_timer is not None:
            neutral_timer.cancel()
        neutral_timer = threading.Timer(NEUTRAL_AFTER_SEC, avatar.set_emotion, args=("neutral",))
        neutral_timer.daemon = True
        neutral_timer.start()

    def speak_japanese(text: str) -> bytes:
        return vv.synthesize(text, cfg.character.speaker_id)

    voices = Voices(speak_japanese, english.synthesize if english is not None else None)

    turns = TurnControl()

    def is_idle() -> bool:
        """ほまれが自分から画面を見に行ってよいか（会話中・話しかけ途中・ミュート中・隠れている間はだめ）。"""
        if not inbox.empty() or turns.active or not avatar_visible[0]:
            return False
        return listener is None or (listener.alive and not listener.muted and listener.segmenter.recording is None)

    watcher = ScreenWatcher(
        cfg.look.interval_sec, cfg.look.quiet_after_sec, is_idle=is_idle, on_due=lambda: inbox.put(("look", None))
    )
    watcher.enabled = cfg.look.enabled

    def is_idle_for_look() -> bool:
        # 列に入れたあとで話しかけられていないか、取り出した時点でもう一度確かめる
        if not (watcher.enabled and inbox.empty() and watcher.quiet_elapsed() and avatar_visible[0]):
            return False
        return listener is None or (listener.alive and not listener.muted and listener.segmenter.recording is None)

    def interrupt() -> None:
        if turns.interrupt():  # 話している（話そうとしている）ターンがあれば止める
            player.stop()

    def send_heard(text: str) -> None:
        print(f"\nあなた: {text}", flush=True)
        inbox.put(("text", text))

    on_speech_start, on_text = voice_callbacks(cfg.voice.wake_word, watcher.touch, interrupt, send_heard)

    def on_listener_error(e: Exception) -> None:
        print(f"[音声入力のエラー] {type(e).__name__}: {e}", flush=True)
        if listener is not None and not listener.alive:
            inbox.put(("say", lines["mic_dead"]))

    if cfg.voice.enabled:
        print("音声認識を準備中…（初回は1〜2分かかります）")
    listener, reason = build_listener(
        cfg.voice,
        on_speech_start,
        on_text,
        on_error=on_listener_error,
        load=lambda c: load_transcriber(c, language=language),
        deaf=own_voice_guard(cfg.voice, player),
    )
    if reason:
        print(f"{reason}（キーボードだけで続けます）")
    if listener is not None:
        threading.Thread(target=listener.run, daemon=True).start()

        def toggle_mute() -> None:
            if not listener.alive:
                inbox.put(("say", lines["mute_unavailable"]))
                return
            listener.muted = not listener.muted
            inbox.put(("say", lines["muted"] if listener.muted else lines["unmuted"]))

        try:
            start_mute_hotkey(cfg.voice.mute_hotkey, toggle_mute)
        except Exception as e:
            print(f"ミュートキーを登録できませんでした: {e}")

    def read_keyboard() -> None:
        try:
            while True:
                text = input().strip()
                if text == "exit":
                    break
                if text:
                    watcher.touch()
                    inbox.put(("text", text))
        except (EOFError, KeyboardInterrupt):
            pass
        inbox.put(("exit", None))

    threading.Thread(target=read_keyboard, daemon=True).start()
    watcher.start()

    howto = "話しかけるか文字を入力してね。" if listener else "文字を入力してね。"
    mute = f"{cfg.voice.mute_hotkey} でミュート、" if listener else ""
    print(f"{name}: 準備できたよ！（{howto}{mute}終わるときは exit）")
    try:
        while True:
            kind, text = inbox.get()
            if kind == "exit":
                break
            if kind == "timer":  # タイマーが鳴った。会話の切れ目で1回だけ知らせる
                if avatar is not None:
                    avatar.set_emotion("joy")
                kind, text = "say", lines["timer_done"].format(label=text)
            if kind == "touch":  # アバターの頭をさわられた
                reaction = touch.react(text)
                if reaction is None:
                    continue
                emotion, text = reaction
                if avatar is not None:
                    avatar.set_emotion(emotion)
                kind = "say"
            if kind == "say":
                print(f"{name}: {text}")
                try:
                    player.play(voices(text))
                except Exception as e:
                    print(f"[エラー] {e}")
                schedule_neutral()
                continue
            if neutral_timer is not None:
                neutral_timer.cancel()
            reply = assistant.respond
            if kind == "look":  # ひまなときに自分から画面を見る
                if not is_idle_for_look():
                    continue
                text, reply = SPONTANEOUS_TEXT, (lambda _t: assistant.look_spontaneously())
            cancel = turns.begin()
            try:
                stats = run_turn(
                    text,
                    reply,
                    voices,
                    player.play,
                    on_speak=lambda line: print(f"{name}: {line}", flush=True),
                    cancel=cancel,
                    on_emotion=avatar.set_emotion if avatar is not None else None,
                )
            except LlmError as e:
                print(f"[エラー] {e}")
                continue
            except Exception as e:  # 想定外の失敗でも会話は続ける
                print(f"[予期しないエラー] {type(e).__name__}: {e}")
                continue
            finally:
                turns.end()
                watcher.touch()  # 返事のあとしばらくは自分から話しかけない
                schedule_neutral()
            if stats.cancelled and kind == "look":
                if stats.spoken:  # 途中まで話した分だけ覚える
                    brain.remember_aside(SPONTANEOUS_TEXT, "".join(stats.spoken))
                print("[さえぎられました]")
                continue
            if stats.cancelled:
                brain.settle_interrupted(text, "".join(stats.spoken))
                print("[さえぎられました]")
                continue
            if not stats.spoken and kind == "look":
                continue  # 言うことが無かった
            if stats.skipped:
                print(f"[読み上げ失敗: {len(stats.skipped)}文]")
            first = "-" if stats.first_audio_sec is None else f"{stats.first_audio_sec:.1f}秒"
            print(f"[最初の声まで {first} / 全体 {stats.total_sec:.1f}秒]")
    except KeyboardInterrupt:
        print()
    print(f"{name}: {lines['bye']}")
    try:
        player.play(voices(lines["bye"]))
    except Exception:  # 最後のあいさつが鳴らなくても終了はする
        pass
    if neutral_timer is not None:
        neutral_timer.cancel()
    if avatar is not None:
        avatar.close()


if __name__ == "__main__":
    main()
