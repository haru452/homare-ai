import numpy as np

from vtuber.segmenter import Segmenter, SpeechStarted, Utterance

FRAME = np.zeros(512, np.float32)


def run(probs, **kw):
    seg = Segmenter(min_speech_ms=kw.pop("min_speech_ms", 300), end_silence_ms=kw.pop("end_silence_ms", 700), **kw)
    events = []
    for p in probs:
        events += seg.feed(FRAME, p)
    return events


def test_speech_then_silence_yields_started_and_utterance():
    events = run([0.9] * 15 + [0.0] * 25)
    assert [type(e) for e in events] == [SpeechStarted, Utterance]
    assert len(events[1].audio) >= 15 * 512


def test_short_blip_is_ignored():
    assert run([0.9] * 5 + [0.0] * 30) == []


def test_started_is_emitted_once_per_utterance():
    events = run([0.9] * 40)
    assert sum(isinstance(e, SpeechStarted) for e in events) == 1


def test_short_pause_does_not_end_utterance():
    events = run([0.9] * 15 + [0.0] * 10 + [0.9] * 15 + [0.0] * 25)
    assert sum(isinstance(e, Utterance) for e in events) == 1


def test_long_speech_is_cut_at_max():
    events = run([0.9] * 60, max_utterance_ms=1000)
    assert sum(isinstance(e, Utterance) for e in events) >= 1


def test_interrupted_blips_do_not_accumulate():
    # 160ms の音が途切れ途切れに続いても、連続していないので発話にならない
    assert run(([0.9] * 5 + [0.0] * 2) * 6 + [0.0] * 30) == []


def test_reset_discards_recording():
    seg = Segmenter(min_speech_ms=300, end_silence_ms=700)
    for _ in range(15):
        seg.feed(FRAME, 0.9)
    seg.reset()
    events = []
    for _ in range(30):
        events += seg.feed(FRAME, 0.0)
    assert events == []
