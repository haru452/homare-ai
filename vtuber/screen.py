"""主モニターの画面を撮る。前回と変わったかどうかも見分ける。"""

import numpy as np

FINGERPRINT_SIZE = (18, 32)  # 縦×横のマス目。画面をこの大きさまで粗くして比べる
CELL_DIFF = 16  # 1マスの明るさがこれ以上変わったら「変わったマス」
CHANGED_RATIO = 0.03  # 変わったマスがこの割合を超えたら「画面が変わった」


def capture_screen_png() -> bytes:
    import mss
    import mss.tools

    with mss.MSS() as sct:
        shot = sct.grab(sct.monitors[1])  # monitors[0] は全モニターをつなげたもの
        return mss.tools.to_png(shot.rgb, shot.size)


def screen_fingerprint() -> np.ndarray:
    """画面を粗いモノクロのマス目にしたもの（カーソルの点滅や時計の変化は無視できる粗さ）。"""
    import mss

    with mss.MSS() as sct:
        shot = sct.grab(sct.monitors[1])
    gray = np.asarray(shot, dtype=np.uint8)[:, :, :3].mean(axis=2)  # BGRA → 明るさ
    rows, cols = FINGERPRINT_SIZE
    h, w = gray.shape[0] // rows * rows, gray.shape[1] // cols * cols
    cells = gray[:h, :w].reshape(rows, h // rows, cols, w // cols).mean(axis=(1, 3))
    return cells.astype(np.uint8)


def screen_changed(previous: np.ndarray | None, current: np.ndarray) -> bool:
    if previous is None or previous.shape != current.shape:
        return True
    diff = np.abs(previous.astype(np.int16) - current.astype(np.int16))
    return float((diff >= CELL_DIFF).mean()) > CHANGED_RATIO
