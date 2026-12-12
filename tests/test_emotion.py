from vtuber.emotion import EMOTIONS, take_emotion_tag


def test_emotions():
    assert EMOTIONS == ("neutral", "joy", "angry", "sorrow", "fun", "surprised")


def test_take_tag_complete():
    assert take_emotion_tag("[joy]やった") == ("joy", "やった", True)


def test_take_tag_with_spaces():
    assert take_emotion_tag(" [sorrow] 残念") == ("sorrow", "残念", True)


def test_take_tag_partial():
    assert take_emotion_tag("[jo") == (None, "[jo", False)


def test_take_tag_empty_waits():
    assert take_emotion_tag("") == (None, "", False)


def test_take_tag_none():
    assert take_emotion_tag("やあ") == (None, "やあ", True)


def test_unknown_tag_is_neutral():
    assert take_emotion_tag("[happy]やあ") == ("neutral", "やあ", True)


def test_unclosed_long_bracket_gives_up():
    text = "[" + "あ" * 20
    assert take_emotion_tag(text) == (None, text, True)


import pytest as _pytest

from vtuber.emotion import sentence_emotion


@_pytest.mark.parametrize(
    "sentence,want",
    [
        ("[joy]すごいじゃん！", ("joy", "すごいじゃん！")),
        (" [surprised] えっ？", ("surprised", "えっ？")),
        ("[SORROW]残念。", ("sorrow", "残念。")),
        ("ふつうの文。", (None, "ふつうの文。")),
        ("[Unity]の話", (None, "[Unity]の話")),
    ],
)
def test_sentence_emotion(sentence, want):
    assert sentence_emotion(sentence) == want
