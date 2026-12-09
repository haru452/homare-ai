import pytest

from vtuber.timer import Timers, format_duration, parse_duration


@pytest.mark.parametrize(
    "text,sec",
    [
        ("5分のタイマーつけて", 300),
        ("30秒タイマー", 30),
        ("1時間半のタイマー", 5400),
        ("2分30秒たったら教えて", 150),
        ("１０分後に教えて", 600),
        ("三分のタイマー", 180),
        ("二十五分タイマー", 1500),
        ("1分半後に教えて", 90),
        ("1.5時間タイマー", 5400),
        ("百二十秒タイマー", 120),
        ("2.5分タイマー", 150),
        ("三百分タイマー", 18000),
    ],
)
def test_parse_duration(text, sec):
    assert parse_duration(text) == sec


@pytest.mark.parametrize("text", ["タイマーつけて", "0分タイマー", "時間ある？"])
def test_parse_duration_none(text):
    assert parse_duration(text) is None


@pytest.mark.parametrize("sec,text", [(300, "5分"), (30, "30秒"), (5400, "1時間30分"), (150, "2分30秒"), (3600, "1時間")])
def test_format_duration(sec, text):
    assert format_duration(sec) == text


class FakeTimer:
    """threading.Timer の代わり。fire() で時間が来たことにする。"""

    created = []

    def __init__(self, sec, fn):
        self.sec, self.fn, self.cancelled = sec, fn, False
        FakeTimer.created.append(self)

    def cancel(self):
        self.cancelled = True

    def fire(self):
        if not self.cancelled:
            self.fn()


def make(now=[0.0]):
    FakeTimer.created = []
    fired = []
    timers = Timers(on_fire=fired.append, clock=lambda: now[0], start=FakeTimer)
    return timers, fired, now


def test_add_and_fire_once():
    timers, fired, _ = make([0.0])
    assert timers.add(300) == "5分"
    FakeTimer.created[0].fire()
    assert fired == ["5分"]
    assert timers.next_remaining() is None  # 鳴ったら消える


def test_cancel_all_stops_firing():
    timers, fired, _ = make([0.0])
    timers.add(60)
    timers.add(120)
    assert timers.cancel_all() == 2
    for t in FakeTimer.created:
        t.fire()
    assert fired == []
    assert timers.cancel_all() == 0


def test_next_remaining_is_soonest():
    now = [0.0]
    timers, _, _ = make(now)
    timers.add(300)
    timers.add(60)
    now[0] = 20.0
    assert timers.next_remaining() == 40


@pytest.mark.parametrize("text,ok", [("5分", True), ("じゃあ3分で", True), ("10秒にして", True),
                                     ("もう十分だよ", False), ("ビルドに5分くらいかかるんだけど", False)])
def test_is_duration_answer(text, ok):
    from vtuber.timer import is_duration_answer

    assert is_duration_answer(text) is ok
