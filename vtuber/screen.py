"""主モニターの画面を撮る。前回と変わったかどうかも見分ける。"""

import numpy as np

FINGERPRINT_SIZE = (18, 32)  # 縦×横のマス目。画面をこの大きさまで粗くして比べる
CELL_DIFF = 16  # 1マスの明るさがこれ以上変わったら「変わったマス」
CHANGED_RATIO = 0.03  # 変わったマスがこの割合を超えたら「画面が変わった」


Rect = tuple[int, int, int, int]  # (左, 上, 幅, 高さ)。画面の実ピクセル


def cover(image: np.ndarray, rect: Rect | None, origin: tuple[int, int] = (0, 0)) -> np.ndarray:
    """rect の部分を黒く塗る（ほまれ自身のアバター）。origin は撮ったモニターの左上。"""
    if rect is None:
        return image
    x, y, w, h = rect
    x -= origin[0]
    y -= origin[1]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(image.shape[1], x + w), min(image.shape[0], y + h)
    if x0 < x1 and y0 < y1:
        image[y0:y1, x0:x1] = 0
    return image


def _grab(sct, hide: Rect | None) -> np.ndarray:
    mon = sct.monitors[1]  # monitors[0] は全モニターをつなげたもの
    shot = sct.grab(mon)
    rgb = np.frombuffer(shot.rgb, dtype=np.uint8).reshape(shot.height, shot.width, 3).copy()
    return cover(rgb, hide, (mon["left"], mon["top"]))


def capture_screen_png(hide: Rect | None = None) -> bytes:
    """主モニターを撮る。hide があれば、その部分（自分のアバター）を黒く塗ってから渡す。"""
    import mss
    import mss.tools

    with mss.MSS() as sct:
        rgb = _grab(sct, hide)
    return mss.tools.to_png(rgb.tobytes(), (rgb.shape[1], rgb.shape[0]))


def screen_fingerprint(hide: Rect | None = None) -> np.ndarray:
    """画面を粗いモノクロのマス目にしたもの（カーソルの点滅や時計の変化は無視できる粗さ）。

    自分のアバターは動き続けるので、塗りつぶしてから比べる（自分の動きを「画面が変わった」と思わない）。
    """
    import mss

    with mss.MSS() as sct:
        rgb = _grab(sct, hide)
    gray = rgb.mean(axis=2)
    rows, cols = FINGERPRINT_SIZE
    h, w = gray.shape[0] // rows * rows, gray.shape[1] // cols * cols
    cells = gray[:h, :w].reshape(rows, h // rows, cols, w // cols).mean(axis=(1, 3))
    return cells.astype(np.uint8)


def screen_changed(previous: np.ndarray | None, current: np.ndarray) -> bool:
    if previous is None or previous.shape != current.shape:
        return True
    diff = np.abs(previous.astype(np.int16) - current.astype(np.int16))
    return float((diff >= CELL_DIFF).mean()) > CHANGED_RATIO
