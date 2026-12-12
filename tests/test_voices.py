from vtuber.voices import Voices


def test_japanese_mode_uses_voicevox_for_everything():
    v = Voices(lambda t: b"ja", None)
    assert v("I'm doing great!") == b"ja"
    assert v("元気だよ！") == b"ja"


def test_english_mode_uses_english_voice():
    v = Voices(lambda t: b"ja", lambda t: b"en")
    assert v("I'm doing great!") == b"en"
    assert v("OK!") == b"en"


def test_english_mode_reads_japanese_sentences_with_voicevox():
    # 日本語の合図への決まった返事など。英語の声では読めないので
    v = Voices(lambda t: b"ja", lambda t: b"en")
    assert v("タイマーを止めたよ。") == b"ja"
