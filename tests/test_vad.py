import numpy as np
import pytest

from vtuber.vad import FRAME_SAMPLES, SAMPLE_RATE, SileroVad


def test_constants():
    assert FRAME_SAMPLES == 512 and SAMPLE_RATE == 16000


def test_vad_silence_is_low_and_state_resets():
    vad = SileroVad()
    assert vad.prob(np.zeros(512, np.float32)) < 0.5
    vad.reset()
    assert vad.prob(np.zeros(512, np.float32)) < 0.5


def test_vad_rejects_wrong_frame_size():
    with pytest.raises(ValueError):
        SileroVad().prob(np.zeros(100, np.float32))
