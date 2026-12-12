"""アバターの頭をさわられたときの ほまれ の反応。すぐ返せるよう、決まったセリフから選ぶ。"""

import random
import time
from collections.abc import Callable

# (気持ち, セリフ)
HEAD_REACTIONS = (
    ("joy", "わっ、なでてくれるの？えへへ。"),
    ("fun", "ふふ、くすぐったいよ。"),
    ("angry", "ちょっと、髪くずれちゃうって！"),
    ("joy", "なになに？かまってほしいの？"),
    ("fun", "もー、急にさわるとびっくりするじゃん！"),
)
COOLDOWN_SEC = 3.0  # 連打されても、この間は1回しか反応しない


class TouchReactor:
    def __init__(self, clock: Callable[[], float] = time.monotonic, choice=random.choice):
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
        options = [r for r in HEAD_REACTIONS if r[1] != self._last_line] or list(HEAD_REACTIONS)
        emotion, line = self.choice(options)  # 同じセリフを続けて言わない
        self._last_line = line
        return emotion, line
