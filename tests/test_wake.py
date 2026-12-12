import pytest

from vtuber.wake import heard_name, voice_callbacks


@pytest.mark.parametrize("text", ["ほまれ、これ見て", "ホマレ聞いて", "誉れ、今何時？", "Homare hello", "ねえほまれ"])
def test_heard_name_variants(text):
    assert heard_name(text, "ほまれ")


@pytest.mark.parametrize("text", ["夜空に輝く星のように", "今日はいい天気"])
def test_lyrics_without_name_are_ignored(text):
    assert not heard_name(text, "ほまれ")


def test_empty_wake_word_hears_everything():
    assert heard_name("夜空に輝く星のように", "")


def make(wake):
    log = []
    start, text = voice_callbacks(wake, lambda: log.append("touch"), lambda: log.append("stop"), log.append)
    return log, start, text


def test_without_wake_word_voice_interrupts_and_text_is_sent():
    log, start, text = make("")
    start()
    text("今の見た？")
    assert log == ["touch", "stop", "touch", "今の見た？"]


def test_with_wake_word_music_neither_interrupts_nor_reaches_homare():
    log, start, text = make("ほまれ")
    start()
    text("夜空に輝く星のように")
    assert log == ["touch"]


def test_with_wake_word_calling_the_name_interrupts_and_sends():
    log, start, text = make("ほまれ")
    text("ほまれ、これ見て")
    assert log == ["touch", "stop", "ほまれ、これ見て"]
