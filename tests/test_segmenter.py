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


# 長くしゃべり続けたら、息つぎくらいの短い間で区切る（配信モードで早く読み上げ始めるため）
def test_long_speech_is_cut_at_a_short_pause():
    # 1.6秒しゃべって 0.26秒（8フレーム）の間 → soft_max 1秒を超えているので区切る
    events = run([0.9] * 50 + [0.0] * 8, soft_max_ms=1000, soft_silence_ms=250)
    assert [type(e) for e in events] == [SpeechStarted, Utterance]
    assert events[1].end_silence_ms == 8 * 32  # 区切るまでに黙っていた長さ


def test_short_pause_before_soft_max_does_not_cut():
    # 0.5秒しゃべって 0.26秒の間 → まだ短いので区切らない
    events = run([0.9] * 16 + [0.0] * 8, soft_max_ms=1000, soft_silence_ms=250)
    assert [type(e) for e in events] == [SpeechStarted]


def test_short_pause_never_cuts_without_soft_max():
    events = run([0.9] * 50 + [0.0] * 8)
    assert [type(e) for e in events] == [SpeechStarted]


def test_speech_continues_after_soft_cut():
    events = run([0.9] * 50 + [0.0] * 8 + [0.9] * 20 + [0.0] * 25, soft_max_ms=1000, soft_silence_ms=250)
    assert [type(e) for e in events] == [SpeechStarted, Utterance, SpeechStarted, Utterance]
