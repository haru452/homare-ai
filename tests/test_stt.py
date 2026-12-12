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


@dataclass
class ScoredSeg:
    text: str
    no_speech_prob: float
    avg_logprob: float


class ScoredModel:
    def __init__(self, segs):
        self.segs = segs

    def transcribe(self, audio, **kwargs):
        return iter(self.segs), None


def test_unsure_segments_from_music_are_dropped():
    segs = [ScoredSeg("ラララ", 0.9, -1.5), ScoredSeg("今の見た？", 0.1, -0.3)]
    assert Transcriber(ScoredModel(segs)).transcribe(AUDIO) == "今の見た？"


def test_only_music_gives_none():
    assert Transcriber(ScoredModel([ScoredSeg("ラララ", 0.9, -1.5)])).transcribe(AUDIO) is None


def test_quiet_but_clear_speech_is_kept():
    # 声が小さくても聞き取りに自信があれば残す
    assert Transcriber(ScoredModel([ScoredSeg("おはよう", 0.8, -0.2)])).transcribe(AUDIO) == "おはよう"


@pytest.mark.parametrize("text", ["♪夜空に輝く星のように♪", "🎵 ラララ"])
def test_lyrics_with_music_marks_are_noise(text):
    assert is_noise_text(text)


def test_japanese_mode_transcribes_japanese():
    model = FakeModel(["こんにちは"])
    Transcriber(model).transcribe(AUDIO)
    assert model.kwargs["language"] == "ja"


def test_english_mode_transcribes_english():
    model = FakeModel(["look at this"])
    assert Transcriber(model, language="en").transcribe(AUDIO) == "look at this"
    assert model.kwargs["language"] == "en"


def test_english_noise_phrase_is_dropped():
    assert is_noise_text("Thanks for watching!")
    assert not is_noise_text("Thank you!")
