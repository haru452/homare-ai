from vtuber.watcher import ScreenWatcher


def make(idle=True):
    now = [0.0]
    due = []
    state = {"idle": idle}
    w = ScreenWatcher(60, 20, is_idle=lambda: state["idle"], on_due=lambda: due.append(now[0]), clock=lambda: now[0])
    return w, now, due, state


def test_watcher_fires_after_interval():
    w, now, due, _ = make()
    now[0] = 59
    assert w.tick() is False
    now[0] = 60
    assert w.tick() is True
    assert due == [60]
    now[0] = 90
    assert w.tick() is False  # 次は120秒
    now[0] = 120
    assert w.tick() is True


def test_watcher_waits_when_not_idle():
    w, now, due, state = make(idle=False)
    now[0] = 61
    assert w.tick() is False
    state["idle"] = True
    assert w.tick() is True


def test_watcher_stays_quiet_after_interaction():
    w, now, due, _ = make()
    now[0] = 55
    w.touch()
    now[0] = 61
    assert w.tick() is False  # やりとりから20秒たっていない
    now[0] = 76
    assert w.tick() is True


def test_watcher_disabled():
    w, now, due, _ = make()
    w.enabled = False
    now[0] = 600
    assert w.tick() is False and due == []


def test_quiet_elapsed():
    w, now, _, _ = make()
    now[0] = 100
    w.touch()
    now[0] = 110
    assert w.quiet_elapsed() is False
    now[0] = 121
    assert w.quiet_elapsed() is True
