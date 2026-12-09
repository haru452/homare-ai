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
