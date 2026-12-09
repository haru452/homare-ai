"""ひまなときに、一定間隔で「画面を見に行く」合図を出す。"""

import threading
import time
from collections.abc import Callable


class ScreenWatcher:
    def __init__(
        self,
        interval_sec: float,
        quiet_after_sec: float,
        is_idle: Callable[[], bool],
        on_due: Callable[[], None],
        clock: Callable[[], float] = time.monotonic,
    ):
        self.interval = interval_sec
        self.quiet_after = quiet_after_sec
        self.is_idle = is_idle
        self.on_due = on_due
        self.clock = clock
        self.enabled = True
        self._last_look = clock()
        self._last_touch = float("-inf")

    def touch(self) -> None:
        """ユーザーとのやりとりがあった。しばらくは話しかけない。"""
        self._last_touch = self.clock()

    def quiet_elapsed(self) -> bool:
        return self.clock() - self._last_touch >= self.quiet_after

    def tick(self) -> bool:
        now = self.clock()
        if not self.enabled or now - self._last_look < self.interval:
            return False
        if now - self._last_touch < self.quiet_after or not self.is_idle():
            return False
        self._last_look = now
        self.on_due()
        return True

    def start(self) -> None:
        def loop() -> None:
            while True:
                time.sleep(1)
                try:
                    self.tick()
                except Exception:  # 見張りが止まっても会話には影響させない
                    pass

        threading.Thread(target=loop, daemon=True).start()
