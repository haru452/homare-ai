from vtuber.hotkey import to_pynput_hotkey


def test_to_pynput_hotkey():
    assert to_pynput_hotkey("alt+v") == "<alt>+v"
    assert to_pynput_hotkey("Ctrl+Alt+M") == "<ctrl>+<alt>+m"
    assert to_pynput_hotkey("shift+f9") == "<shift>+<f9>"
