import pytest

from vtuber.lang import sentence_language, text_language


@pytest.mark.parametrize(
    "text,lang",
    [
        ("Hey, what are you doing?", "en"),
        ("look at this", "en"),
        ("これ見て", "ja"),
        ("Unityのエラー", "ja"),  # かなや漢字があれば日本語
        ("RTX 5080 調べて", "ja"),
        ("5080", "ja"),  # 文字が無ければ日本語のまま
        ("", "ja"),
    ],
)
def test_text_language(text, lang):
    assert text_language(text) == lang


def test_sentence_with_kana_is_japanese_even_in_english_turn():
    assert sentence_language("ほまれだよ。", "en") == "ja"


def test_english_sentence_is_english_even_in_japanese_turn():
    assert sentence_language("That looks really fun!", "ja") == "en"


@pytest.mark.parametrize("turn", ["ja", "en"])
def test_one_word_follows_the_turn(turn):
    # 日本語の返事の途中の「OK!」で声が変わらないように
    assert sentence_language("OK!", turn) == turn


def test_digits_only_follow_the_turn():
    assert sentence_language("5080!", "en") == "en"
