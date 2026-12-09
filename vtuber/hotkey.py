"""ゲームなど別のウィンドウを操作中でも効くホットキー（ミュート切り替え用）。"""

from collections.abc import Callable


def to_pynput_hotkey(spec: str) -> str:
    """'alt+v' → '<alt>+v'。1文字のキー以外（修飾キー・F9など）は <> で囲む。"""
    parts = [p.strip().lower() for p in spec.split("+") if p.strip()]
    return "+".join(p if len(p) == 1 else f"<{p}>" for p in parts)


def start_mute_hotkey(spec: str, on_toggle: Callable[[], None]) -> object:
    from pynput import keyboard

    hotkeys = keyboard.GlobalHotKeys({to_pynput_hotkey(spec): on_toggle})
    hotkeys.start()
    return hotkeys
