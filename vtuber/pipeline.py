"""返事を作りながら話す: 1文目を再生しているあいだに次の文の音声を作る。"""

import queue
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from vtuber.text import clean_for_speech
from vtuber.tts import TtsError


@dataclass
class TurnStats:
    first_audio_sec: float | None
    total_sec: float
    spoken: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    cancelled: bool = False


_DONE = object()


def run_turn(
    user_text: str,
    reply: Callable[[str], Iterable[str]],
    synthesize: Callable[[str], bytes],
    play: Callable[[bytes], None],
    clock: Callable[[], float] = time.perf_counter,
    on_speak: Callable[[str], None] | None = None,
    cancel: threading.Event | None = None,
) -> TurnStats:
    """cancel が立ったら（ユーザーが話し始めたら）、残りの文を捨ててすぐ戻る。"""
    start = clock()
    stats = TurnStats(first_audio_sec=None, total_sec=0.0)
    q: queue.Queue = queue.Queue()
    cancel = cancel or threading.Event()

    def produce() -> None:
        gen = iter(reply(user_text))
        try:
            for sentence in gen:
                if cancel.is_set():
                    break
                text = clean_for_speech(sentence)
                if not text:
                    continue
                try:
                    q.put((text, synthesize(text)))
                except TtsError:
                    stats.skipped.append(text)
            q.put(_DONE)
        except BaseException as e:  # 生成側の例外はメインスレッドで投げ直す
            q.put(e)
        finally:
            close = getattr(gen, "close", None)
            if close is not None:
                close()  # 途中で止めたとき、LLMの受信も打ち切る

    worker = threading.Thread(target=produce, daemon=True)
    worker.start()
    while True:
        if cancel.is_set():
            stats.cancelled = True
            break
        try:
            item = q.get(timeout=0.05)  # 返事を待つあいだも、さえぎりにすぐ気づけるように
        except queue.Empty:
            continue
        if item is _DONE:
            break
        if isinstance(item, BaseException):
            worker.join()
            raise item
        text, wav = item
        if cancel.is_set():
            stats.cancelled = True
            break
        if stats.first_audio_sec is None:
            stats.first_audio_sec = clock() - start
        stats.spoken.append(text)
        if on_speak is not None:
            on_speak(text)
        try:
            play(wav)
        except Exception:  # 再生できなかった文は飛ばして続ける（ヘッドホンが抜けた等）
            stats.spoken.pop()
            stats.skipped.append(text)
    if not stats.cancelled:
        worker.join()  # 止めたときは待たない（生成側は次の文の前に自分で終わる）
    stats.total_sec = clock() - start
    return stats
