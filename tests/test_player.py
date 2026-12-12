import io
import wave

import numpy as np

from vtuber.player import decode_wav


def test_decode_wav_roundtrip():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(np.arange(100, dtype=np.int16).tobytes())
    samples, rate = decode_wav(buf.getvalue())
    assert rate == 24000
    assert samples.dtype == np.int16
    assert len(samples) == 100
    assert samples[99] == 99


import threading
from types import SimpleNamespace

from vtuber.player import Player


class FakeStream:
    """sounddevice.OutputStream の代わり。callback を2回呼び、2回目でアンダーフローを報告する。"""

    def __init__(self, samplerate, channels, dtype, callback, finished_callback, device):
        self.callback = callback
        self.finished = finished_callback
        self.aborted = False

    def __enter__(self):
        out = np.zeros((60, 1), np.float32)
        self.callback(out, 60, None, SimpleNamespace(output_underflow=False))
        try:
            self.callback(out, 60, None, SimpleNamespace(output_underflow=True))
        except Exception:
            pass
        self.finished()
        return self

    def __exit__(self, *a):
        return False

    def abort(self):
        self.aborted = True


def make_wav(n=100):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(np.zeros(n, np.int16).tobytes())
    return buf.getvalue()


def test_player_reports_underflows():
    reports = []
    player = Player(None, on_underflow=reports.append, stream_factory=FakeStream)
    player.play(make_wav())
    assert reports == [1]


def test_player_without_underflow_reports_nothing():
    class Clean(FakeStream):
        def __enter__(self):
            out = np.zeros((200, 1), np.float32)
            try:
                self.callback(out, 200, None, SimpleNamespace(output_underflow=False))
            except Exception:
                pass
            self.finished()
            return self

    reports = []
    Player(None, on_underflow=reports.append, stream_factory=Clean).play(make_wav())
    assert reports == []


def test_player_reports_levels_and_zero_at_end():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes((np.ones(100) * 3277).astype(np.int16).tobytes())  # 振幅 0.1
    levels = []
    Player(None, on_level=levels.append, stream_factory=FakeStream).play(buf.getvalue())
    assert levels[0] > 0
    assert levels[-1] == 0.0
    assert all(0.0 <= v <= 1.0 for v in levels)


def test_speaking_during_play_and_for_the_tail_after():
    now = [100.0]
    seen = []
    player = None

    class Watching(FakeStream):
        def __enter__(self):
            seen.append(player.speaking())  # 再生中
            return super().__enter__()

    player = Player(None, stream_factory=Watching)
    player.clock = lambda: now[0]
    assert not player.speaking(0.8)  # まだ一度も話していない
    player.play(make_wav())
    assert seen == [True]
    now[0] += 0.5
    assert player.speaking(0.8)  # 話し終わって0.5秒: まだ聞き流す
    now[0] += 0.5
    assert not player.speaking(0.8)  # 1秒たったら聞く


def test_speaking_ends_even_if_play_fails():
    class Broken(FakeStream):
        def __enter__(self):
            raise RuntimeError("no device")

    player = Player(None, stream_factory=Broken)
    try:
        player.play(make_wav())
    except RuntimeError:
        pass
    player.clock = lambda: 1e9
    assert not player.speaking(0.8)
