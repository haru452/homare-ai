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


def test_listener_reports_mic_failure_and_marks_dead():
    errors = []

    def frames():
        yield FRAME
        raise OSError("unplugged")

    listener = Listener(frames(), lambda f: 0.0, Segmenter(300, 700), lambda a: "x", lambda: None, lambda t: None,
                        on_error=errors.append)
    listener.run()
    assert listener.alive is False
    assert isinstance(errors[0], OSError)


def test_listener_survives_transcription_failure():
    errors = []

    def boom(audio):
        raise RuntimeError("CUDA out of memory")

    probs = iter([0.9] * 15 + [0.0] * 25 + [0.9] * 15 + [0.0] * 25)
    listener = Listener((FRAME for _ in range(80)), lambda f: next(probs), Segmenter(300, 700), boom,
                        lambda: None, lambda t: None, on_error=errors.append)
    listener.run()
    assert len(errors) == 2
    assert listener.alive is True


def test_mute_from_other_thread_does_not_reset_mid_feed():
    seg = Segmenter(300, 700)
    listener = Listener(iter([]), lambda f: 0.9, seg, lambda a: "x", lambda: None, lambda t: None)
    for _ in range(15):
        seg.feed(FRAME, 0.9)
    listener.muted = True
    assert seg.recording is not None  # リセットは聞き取りスレッド側で行う


def test_own_voice_is_ignored_while_deaf():
    # ほまれが話している間（deaf）の音は、話し始めにも文にもならない
    calls = []
    deaf_until = 20
    i = [0]

    def frames():
        for _ in range(60):
            i[0] += 1
            yield FRAME

    probs = iter([0.9] * 30 + [0.0] * 30)
    listener = Listener(frames(), lambda f: next(probs), Segmenter(300, 700), lambda a: "自分の声",
                        lambda: calls.append("start"), lambda t: calls.append(t), deaf=lambda: i[0] <= deaf_until)
    listener.run()
    assert calls == ["start"]  # 聞き流し終えてから話した分だけ（まだ話し終わっていない）


def test_never_deaf_hears_everything():
    calls = []
    probs = iter([0.9] * 15 + [0.0] * 25)
    listener = Listener((FRAME for _ in range(40)), lambda f: next(probs), Segmenter(300, 700), lambda a: "やあ",
                        lambda: calls.append("start"), lambda t: calls.append(t))
    listener.run()
    assert calls == ["start", "やあ"]


def test_fully_deaf_hears_nothing():
    calls = []
    listener = Listener((FRAME for _ in range(40)), lambda f: 0.9, Segmenter(300, 700), lambda a: "自分の声",
                        lambda: calls.append("start"), lambda t: calls.append(t), deaf=lambda: True)
    listener.run()
    assert calls == []
