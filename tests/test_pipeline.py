import threading

import pytest

from vtuber.brain import LlmError
from vtuber.pipeline import run_turn
from vtuber.tts import TtsError


def encode(s):
    return s.encode()


def test_run_turn_plays_in_order_and_records_text():
    played = []
    stats = run_turn("やあ", reply=lambda t: iter(["一。", "二。"]), synthesize=encode, play=played.append)
    assert played == ["一。".encode(), "二。".encode()]
    assert stats.spoken == ["一。", "二。"]
    assert stats.first_audio_sec is not None
    assert stats.total_sec >= stats.first_audio_sec


def test_run_turn_starts_playing_before_reply_finishes():
    first_played = threading.Event()

    def reply(text):
        yield "一。"
        assert first_played.wait(timeout=2), "1文目の再生が生成完了前に始まっていない"
        yield "二。"

    def play(wav):
        first_played.set()

    stats = run_turn("やあ", reply=reply, synthesize=encode, play=play)
    assert stats.spoken == ["一。", "二。"]


def test_run_turn_skips_failed_sentence():
    def synthesize(s):
        if s == "二。":
            raise TtsError("boom")
        return s.encode()

    played = []
    stats = run_turn("やあ", reply=lambda t: iter(["一。", "二。", "三。"]), synthesize=synthesize, play=played.append)
    assert stats.spoken == ["一。", "三。"]
    assert stats.skipped == ["二。"]


def test_run_turn_skips_unspeakable_sentence():
    played = []
    stats = run_turn("やあ", reply=lambda t: iter(["🎮", "よし。"]), synthesize=encode, play=played.append)
    assert stats.spoken == ["よし。"]
    assert played == ["よし。".encode()]


def test_run_turn_speaks_cleaned_text():
    played = []
    run_turn("やあ", reply=lambda t: iter(["**ナイス**！"]), synthesize=encode, play=played.append)
    assert played == ["ナイス！".encode()]


def test_run_turn_reraises_llm_error_after_playing_received_audio():
    def reply(text):
        yield "一。"
        raise LlmError("down")

    played = []
    with pytest.raises(LlmError):
        run_turn("やあ", reply=reply, synthesize=encode, play=played.append)
    assert played == ["一。".encode()]


def test_run_turn_with_empty_reply():
    stats = run_turn("やあ", reply=lambda t: iter([]), synthesize=encode, play=lambda w: None)
    assert stats.spoken == []
    assert stats.first_audio_sec is None


def test_run_turn_calls_on_speak_before_each_play():
    events = []
    run_turn(
        "やあ",
        reply=lambda t: iter(["一。", "二。"]),
        synthesize=encode,
        play=lambda w: events.append(("play", w.decode())),
        on_speak=lambda s: events.append(("speak", s)),
    )
    assert events == [("speak", "一。"), ("play", "一。"), ("speak", "二。"), ("play", "二。")]


def test_run_turn_skips_sentence_when_playback_fails():
    played = []

    def play(wav):
        if wav == "一。".encode():
            raise OSError("headphones unplugged")
        played.append(wav)

    stats = run_turn("やあ", reply=lambda t: iter(["一。", "二。"]), synthesize=encode, play=play)
    assert played == ["二。".encode()]
    assert stats.skipped == ["一。"]


def test_cancel_stops_remaining_sentences():
    cancel = threading.Event()
    played = []

    def play(wav):
        played.append(wav)
        cancel.set()

    stats = run_turn("やあ", reply=lambda t: iter(["一。", "二。", "三。"]), synthesize=encode, play=play, cancel=cancel)
    assert played == ["一。".encode()]
    assert stats.cancelled
    assert stats.spoken == ["一。"]


def test_cancel_before_first_audio_plays_nothing():
    cancel = threading.Event()
    cancel.set()
    played = []
    stats = run_turn("やあ", reply=lambda t: iter(["一。"]), synthesize=encode, play=played.append, cancel=cancel)
    assert played == []
    assert stats.cancelled


def test_cancel_closes_reply_generator():
    cancel = threading.Event()
    closed = threading.Event()

    def reply(text):
        try:
            yield "一。"
            yield "二。"
            yield "三。"
        finally:
            closed.set()

    run_turn("やあ", reply=reply, synthesize=encode, play=lambda w: cancel.set(), cancel=cancel)
    assert closed.wait(timeout=2)


def test_not_cancelled_by_default():
    stats = run_turn("やあ", reply=lambda t: iter(["一。"]), synthesize=encode, play=lambda w: None)
    assert stats.cancelled is False


from vtuber.pipeline import TurnControl


def test_turn_control_interrupts_only_current_turn():
    tc = TurnControl()
    assert tc.interrupt() is False  # ターン外では何もしない
    first = tc.begin()
    assert tc.interrupt() is True and first.is_set()
    tc.end()
    second = tc.begin()
    assert second is not first and not second.is_set()
    assert first.is_set()  # 古いターンは止まったまま（clear で生き返らない）


def test_emotion_changes_when_each_sentence_starts():
    events = []
    run_turn(
        "どう？",
        lambda t: ["えっ、もう？", "[joy]すごいじゃん！", "[sorrow]でも眠いね。"],
        synthesize=lambda text: text.encode(),
        play=lambda wav: events.append(("play", wav.decode())),
        on_emotion=lambda e: events.append(("face", e)),
    )
    assert events == [
        ("play", "えっ、もう？"),
        ("face", "joy"),
        ("play", "すごいじゃん！"),
        ("face", "sorrow"),
        ("play", "でも眠いね。"),
    ]
