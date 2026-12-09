"""開いているウィンドウの上辺（アバターが乗れる「ふち」）を Windows から取る。"""

import ctypes
from ctypes import wintypes

MIN_LEDGE_WIDTH = 40  # これより短いふちには乗らない
LEDGE_MIN_TOP = 60  # 画面の上すぎるふち（最大化したウィンドウなど）には乗らない


def ledges_from_rects(
    rects: list[tuple[int, int, int, int]], min_top: int, min_width: int = MIN_LEDGE_WIDTH
) -> list[tuple[int, int, int]]:
    """手前から順に並んだウィンドウの (left, top, right, bottom) から、乗れるふち (x1, x2, y) を作る。

    手前のウィンドウに隠れている部分は除く。上辺が min_top より上（立つと頭がはみ出す）なら除く。
    """
    ledges: list[tuple[int, int, int]] = []
    for i, (left, top, right, _bottom) in enumerate(rects):
        if top < min_top:
            continue
        pieces = [(left, right)]
        for f_left, f_top, f_right, f_bottom in rects[:i]:  # 手前のウィンドウ
            if not (f_top <= top <= f_bottom):
                continue
            cut = []
            for a, b in pieces:
                if f_right <= a or b <= f_left:
                    cut.append((a, b))
                    continue
                if a < f_left:
                    cut.append((a, f_left))
                if f_right < b:
                    cut.append((f_right, b))
            pieces = cut
        ledges.extend((a, b, top) for a, b in pieces if b - a >= min_width)
    return ledges


def list_window_rects(exclude_pids: set[int]) -> list[tuple[int, int, int, int]]:
    """見えているトップレベルのウィンドウの枠を、手前から順に返す（影を除いた見た目の枠）。"""
    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # 拡大表示でも実際の画素で受け取る
    except OSError:
        pass
    rects: list[tuple[int, int, int, int]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        if user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        cloaked = ctypes.c_int(0)  # 別の仮想デスクトップなどで隠れているウィンドウ
        dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        if cloaked.value:
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in exclude_pids:
            return True
        r = wintypes.RECT()
        if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:
            user32.GetWindowRect(hwnd, ctypes.byref(r))
        if r.right - r.left > 0 and r.bottom - r.top > 0:
            rects.append((r.left, r.top, r.right, r.bottom))
        return True

    user32.EnumWindows(visit, 0)
    return rects
