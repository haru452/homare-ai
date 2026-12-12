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


from types import SimpleNamespace

from vtuber.screen import _grab, cover


def test_cover_blacks_out_the_avatar():
    img = np.full((10, 20, 3), 200, np.uint8)
    cover(img, (15, 4, 10, 10))  # 右端からはみ出していても、はみ出た分は気にしない
    assert (img[4:, 15:] == 0).all()
    assert (img[:4, :] == 200).all() and (img[:, :15] == 200).all()


def test_cover_nothing_when_no_rect_or_off_screen():
    img = np.full((10, 20, 3), 200, np.uint8)
    cover(img, None)
    cover(img, (100, 100, 5, 5))
    assert (img == 200).all()


def test_grab_uses_monitor_origin():
    # 主モニターの左上が (1920, 0) のとき、アバターの場所はそこからの位置で塗る
    raw = np.full((4, 6, 3), 9, np.uint8)
    shot = SimpleNamespace(rgb=raw.tobytes(), width=6, height=4)
    sct = SimpleNamespace(monitors=[None, {"left": 1920, "top": 0}], grab=lambda mon: shot)
    out = _grab(sct, (1924, 2, 2, 2))
    assert (out[2:, 4:] == 0).all() and out[0, 0, 0] == 9
