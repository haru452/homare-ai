import numpy as np

from vtuber.screen import screen_changed


def test_same_screen_is_not_changed():
    a = np.full((18, 32), 100, np.uint8)
    assert screen_changed(a, a.copy()) is False


def test_cursor_blink_is_not_changed():
    a = np.full((18, 32), 100, np.uint8)
    b = a.copy()
    b[3, 4] = 255  # 1マスだけ（カーソルや時計）
    assert screen_changed(a, b) is False


def test_new_window_is_changed():
    a = np.full((18, 32), 100, np.uint8)
    b = a.copy()
    b[:, :10] = 250  # 画面の3割が変わった
    assert screen_changed(a, b) is True


def test_first_look_is_changed():
    assert screen_changed(None, np.zeros((18, 32), np.uint8)) is True
