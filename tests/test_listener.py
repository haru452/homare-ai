import numpy as np

from vtuber.listener import Listener
from vtuber.segmenter import Segmenter

FRAME = np.zeros(512, np.float32)


def make(probs, transcribe=lambda a: "やあ", mute_at=None):
    calls = []
    prob_iter = iter(probs)
    vad_calls = []

    def vad(frame):
        vad_calls.append(1)
        return next(prob_iter)

    listener = None

    def frames():
        for i in range(len(probs)):
            if mute_at is not None and i == mute_at:
                listener.muted = True
            yield FRAME

    listener = Listener(
        frames=frames(),
        vad_prob=vad,
        segmenter=Segmenter(min_speech_ms=300, end_silence_ms=700),
        transcribe=transcribe,
        on_speech_start=lambda: calls.append("start"),
        on_text=lambda t: calls.append(f"text:{t}"),
    )
    return listener, calls, vad_calls


def test_listener_reports_start_and_text():
    listener, calls, _ = make([0.9] * 15 + [0.0] * 25)
    listener.run()
    assert calls == ["start", "text:やあ"]


def test_listener_skips_none_transcription():
    listener, calls, _ = make([0.9] * 15 + [0.0] * 25, transcribe=lambda a: None)
    listener.run()
    assert calls == ["start"]


def test_muted_frames_are_dropped_and_segmenter_reset():
    listener, calls, vad_calls = make([0.9] * 15 + [0.0] * 25, mute_at=12)
    listener.run()
    assert calls == ["start"]
    assert len(vad_calls) == 12
    assert listener.segmenter.recording is None


def test_unmute_starts_fresh():
    listener, calls, _ = make([0.9] * 15 + [0.0] * 25, mute_at=12)
    listener.run()
    listener.muted = False
    assert listener.segmenter.recording is None
