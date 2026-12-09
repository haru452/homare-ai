"""「5分のタイマーつけて」の時間を読み取り、時間になったら1回知らせる。"""

import itertools
import re
import threading
import time
import unicodedata
from collections.abc import Callable

_KANJI_DIGITS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_KANJI_NUMBER = re.compile(r"[一二三四五六七八九十百]+")
_NUM = r"(\d+(?:\.\d+)?)"
_HOURS = re.compile(_NUM + r"\s*時間(半)?")
_MINUTES = re.compile(_NUM + r"\s*分(半)?")
_SECONDS = re.compile(_NUM + r"\s*秒")
MAX_SECONDS = 24 * 3600  # これより長いタイマーは受け付けない（OS のタイマーの上限より十分短く）
# 「何分にする？」への答えとして受け取る形（「5分」「じゃあ3分で」）。雑談の中の数字は拾わない
_ANSWER = re.compile(
    r"^(じゃあ|えっと|うーん|なら)?[、,\s]*(" + _NUM + r"\s*(時間半?|分半?|秒)\s*)+"
    r"(で|に|にして|でお願い|お願い|ね|よ)?[。！!\s]*$"
)


def _kanji_to_int(s: str) -> int:
    """「三」→3、「二十五」→25、「百二十」→120（音声認識が漢数字で出すことがあるので、999まで読む）。"""
    total = 0
    for unit, scale in (("百", 100), ("十", 10)):
        if unit in s:
            head, _, s = s.partition(unit)
            total += (_KANJI_DIGITS.get(head, 0) if head else 1) * scale
    return total + (_KANJI_DIGITS.get(s, 0) if s else 0)


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)  # 全角数字を半角に
    return _KANJI_NUMBER.sub(lambda m: str(_kanji_to_int(m.group())), text)


def is_duration_answer(text: str) -> bool:
    return bool(_ANSWER.match(_normalize(text).strip()))


def parse_duration(text: str) -> int | None:
    """秒数を返す。時間が書かれていなければ None。"""
    text = _normalize(text)
    total = 0.0
    if m := _HOURS.search(text):
        total += float(m.group(1)) * 3600 + (1800 if m.group(2) else 0)
    if m := _MINUTES.search(text):
        total += float(m.group(1)) * 60 + (30 if m.group(2) else 0)
    if m := _SECONDS.search(text):
        total += float(m.group(1))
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
