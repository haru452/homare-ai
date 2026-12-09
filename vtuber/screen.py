"""主モニターの画面を PNG で撮る。"""


def capture_screen_png() -> bytes:
    import mss
    import mss.tools

    with mss.mss() as sct:
        shot = sct.grab(sct.monitors[1])  # monitors[0] は全モニターをつなげたもの
        return mss.tools.to_png(shot.rgb, shot.size)
