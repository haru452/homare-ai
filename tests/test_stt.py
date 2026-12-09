from dataclasses import dataclass

import numpy as np
import pytest

from vtuber.stt import Transcriber, is_noise_text


@dataclass
class Seg:
    text: str


class FakeModel:
    def __init__(self, texts):
        self.texts = texts
        self.kwargs = None
        self.calls = 0

    def transcribe(self, audio, **kwargs):
        self.calls += 1
        self.kwargs = kwargs
        return iter([Seg(t) for t in self.texts]), None


AUDIO = np.zeros(16000, np.float32)


def test_transcribe_joins_segments_and_passes_options():
    model = FakeModel([" 今の", "見た？ "])
    assert Transcriber(model).transcribe(AUDIO) == "今の見た？"
    assert model.kwargs == {"language": "ja", "beam_size": 1, "vad_filter": False}


@pytest.mark.parametrize("text", ["", "。", "...", "ご視聴ありがとうございました", "チャンネル登録よろしくね"])
def test_is_noise_text_true(text):
    assert is_noise_text(text)


def test_is_noise_text_false():
    assert not is_noise_text("ボスの倒し方調べて")


def test_transcribe_returns_none_for_noise():
    assert Transcriber(FakeModel(["ご視聴ありがとうございました"])).transcribe(AUDIO) is None


def test_warm_up_runs_one_transcription():
    model = FakeModel([""])
    Transcriber(model).warm_up()
    assert model.calls == 1
