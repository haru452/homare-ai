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


_DONE = object()


def run_turn(
    user_text: str,
    reply: Callable[[str], Iterable[str]],
    synthesize: Callable[[str], bytes],
    play: Callable[[bytes], None],
    clock: Callable[[], float] = time.perf_counter,
    on_speak: Callable[[str], None] | None = None,
) -> TurnStats:
    start = clock()
    stats = TurnStats(first_audio_sec=None, total_sec=0.0)
    q: queue.Queue = queue.Queue()

    def produce() -> None:
        try:
            for sentence in reply(user_text):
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

    worker = threading.Thread(target=produce, daemon=True)
    worker.start()
    while True:
        item = q.get()
        if item is _DONE:
            break
        if isinstance(item, BaseException):
            worker.join()
            raise item
        text, wav = item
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
    worker.join()
    stats.total_sec = clock() - start
    return stats
