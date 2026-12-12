from vtuber.text import clean_for_speech, split_sentences


def test_split_returns_complete_sentences():
    assert split_sentences("おっ、いいね！次いこう。まだ") == (["おっ、いいね！", "次いこう。"], "まだ")


def test_split_keeps_consecutive_marks_together():
    assert split_sentences("マジで！？すごい") == (["マジで！？"], "すごい")


def test_split_holds_trailing_mark_until_next_char():
    assert split_sentences("いいね！") == ([], "いいね！")


def test_split_keeps_remainder():
    assert split_sentences("句点なし") == ([], "句点なし")


def test_split_on_newline_and_drops_empty():
    assert split_sentences("一行目\n\n二行目\nあ") == (["一行目", "二行目"], "あ")


def test_clean_for_speech_removes_markdown_and_emoji():
    assert clean_for_speech("**ナイス**ジャンプ😆！") == "ナイスジャンプ！"


def test_clean_for_speech_returns_empty_for_symbols_only():
    assert clean_for_speech("✨🎮✨") == ""


def test_clean_for_speech_keeps_japanese_punctuation():
    assert clean_for_speech("「よし」、いけ…！") == "「よし」、いけ…！"


def test_stray_tags_are_not_spoken():
    assert clean_for_speech("いいね[fun]！") == "いいね！"


def test_unknown_and_fullwidth_tags_are_not_spoken():
    assert clean_for_speech("わっ[surprised]すごい") == "わっすごい"
    assert clean_for_speech("［joy］いいね【fun】") == "いいね"


import pytest as _pytest

from vtuber.text import fill_placeholders


@_pytest.mark.parametrize(
    "text,want",
    [
        ("もっと〇〇調べてみてね", "もっとそれ調べてみてね"),
        ("○○が速い", "それが速い"),
        ("００ってすごい", "それってすごい"),
        ("XXの新作", "それの新作"),
        ("2000年のゲーム", "2000年のゲーム"),
        ("１００fps出る", "１００fps出る"),
        ("XXLサイズ", "XXLサイズ"),
        ("〇はひとつだけ", "〇はひとつだけ"),
    ],
)
def test_fill_placeholders(text, want):
    assert fill_placeholders(text) == want


def test_english_period_splits_sentences():
    assert split_sentences("Nice play. That was close! Next") == (["Nice play.", "That was close!"], " Next")


def test_decimal_and_ellipsis_do_not_split():
    assert split_sentences("Version 3.5 is out. ok") == (["Version 3.5 is out."], " ok")
    assert split_sentences("Wait... what") == ([], "Wait... what")


def test_period_at_end_waits_for_more():
    assert split_sentences("Nice.") == ([], "Nice.")
