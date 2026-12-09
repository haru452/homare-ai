"""「5分のタイマーつけて」の時間を読み取り、時間になったら1回知らせる。"""

import itertools
import re
import threading
import time
import unicodedata
from collections.abc import Callable

_KANJI_DIGITS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_KANJI_NUMBER = re.compile(r"[一二三四五六七八九十]+")
_HOURS = re.compile(r"(\d+(?:\.\d+)?)\s*時間(半)?")
_MINUTES = re.compile(r"(\d+)\s*分(半)?")
_SECONDS = re.compile(r"(\d+)\s*秒")


def _kanji_to_int(s: str) -> int:
    """「三」→3、「十五」→15、「二十五」→25（音声認識が漢数字で出すことがあるので、99まで読む）。"""
    if "十" not in s:
        return _KANJI_DIGITS.get(s, 0) if len(s) == 1 else 0
    tens, _, ones = s.partition("十")
    return (_KANJI_DIGITS.get(tens, 0) if tens else 1) * 10 + (_KANJI_DIGITS.get(ones, 0) if ones else 0)


def parse_duration(text: str) -> int | None:
    """秒数を返す。時間が書かれていなければ None。"""
    text = unicodedata.normalize("NFKC", text)  # 全角数字を半角に
    text = _KANJI_NUMBER.sub(lambda m: str(_kanji_to_int(m.group())), text)
    total = 0.0
    if m := _HOURS.search(text):
        total += float(m.group(1)) * 3600 + (1800 if m.group(2) else 0)
    if m := _MINUTES.search(text):
        total += int(m.group(1)) * 60 + (30 if m.group(2) else 0)
    if m := _SECONDS.search(text):
        total += int(m.group(1))
    return int(total) if total > 0 else None


def format_duration(sec: int) -> str:
    h, rest = divmod(int(sec), 3600)
    m, s = divmod(rest, 60)
    parts = [f"{h}時間" if h else "", f"{m}分" if m else "", f"{s}秒" if s else ""]
    return "".join(parts) or "0秒"


def _start_thread_timer(sec: float, fn: Callable[[], None]):
    t = threading.Timer(sec, fn)
    t.daemon = True
    t.start()
    return t


class Timers:
    """複数のタイマーを持つ。鳴ったら on_fire(ラベル) を1回だけ呼ぶ。"""

    def __init__(
        self,
        on_fire: Callable[[str], None],
        clock: Callable[[], float] = time.monotonic,
        start: Callable = _start_thread_timer,
    ):
        self.on_fire = on_fire
        self.clock = clock
        self.start = start
        self._lock = threading.Lock()
        self._ids = itertools.count()
        self._active: dict[int, tuple[float, str, object]] = {}  # id → (鳴る時刻, ラベル, タイマー)

    def add(self, sec: int) -> str:
        label = format_duration(sec)
        timer_id = next(self._ids)
        handle = self.start(sec, lambda: self._fire(timer_id))
        with self._lock:
            self._active[timer_id] = (self.clock() + sec, label, handle)
        return label

    def cancel_all(self) -> int:
        with self._lock:
            items = list(self._active.values())
            self._active.clear()
        for _, _, handle in items:
            handle.cancel()
        return len(items)

    def next_remaining(self) -> int | None:
        with self._lock:
            if not self._active:
                return None
            soonest = min(deadline for deadline, _, _ in self._active.values())
        return max(0, round(soonest - self.clock()))

    def _fire(self, timer_id: int) -> None:
        with self._lock:
            item = self._active.pop(timer_id, None)
        if item is not None:  # 止めたあとに鳴らないように
            self.on_fire(item[1])
