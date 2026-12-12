"""アバターの頭をさわられたときの ほまれ の反応。すぐ返せるよう、決まったセリフから選ぶ。"""

import random
import time
from collections.abc import Callable

from vtuber.lines import HEAD_REACTIONS_JA as HEAD_REACTIONS

COOLDOWN_SEC = 3.0  # 連打されても、この間は1回しか反応しない


class TouchReactor:
    def __init__(self, clock: Callable[[], float] = time.monotonic, choice=random.choice, reactions=HEAD_REACTIONS):
        self.reactions = reactions  # 英語モードなら英語のセリフ
        self.clock = clock
        self.choice = choice
        self._last = float("-inf")
        self._last_line: str | None = None

    def react(self, part: str) -> tuple[str, str] | None:
        """反応する (気持ち, セリフ)。頭以外や、さっき反応したばかりなら None。"""
        if part != "head":
            return None
        now = self.clock()
        if now - self._last < COOLDOWN_SEC:
            return None
        self._last = now
        options = [r for r in self.reactions if r[1] != self._last_line] or list(self.reactions)
        emotion, line = self.choice(options)  # 同じセリフを続けて言わない
        self._last_line = line
        return emotion, line
