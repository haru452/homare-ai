from vtuber.touch import COOLDOWN_SEC, HEAD_REACTIONS, TouchReactor


def make(now):
    return TouchReactor(clock=lambda: now[0], choice=lambda options: options[0])


def test_head_touch_gets_a_line_and_feeling():
    emotion, line = make([0.0]).react("head")
    assert (emotion, line) == HEAD_REACTIONS[0]


def test_other_parts_are_ignored():
    assert make([0.0]).react("foot") is None


def test_rapid_taps_get_one_reaction():
    now = [0.0]
    t = make(now)
    assert t.react("head") is not None
    now[0] += COOLDOWN_SEC / 2
    assert t.react("head") is None
    now[0] += COOLDOWN_SEC
    assert t.react("head") is not None


def test_same_line_is_not_said_twice_in_a_row():
    now = [0.0]
    t = make(now)
    first = t.react("head")
    now[0] += COOLDOWN_SEC + 1
    assert t.react("head") != first
