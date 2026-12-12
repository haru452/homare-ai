from vtuber.voices import Voices


def make():
    return Voices(lambda t: b"ja:" + t.encode(), lambda t: b"en:" + t.encode())


def test_english_sentence_goes_to_english_voice():
    v = make()
    v.start_turn("how are you?")
    assert v("I'm doing great!") == b"en:I'm doing great!"


def test_japanese_sentence_goes_to_voicevox():
    v = make()
    v.start_turn("元気？")
    assert v("元気だよ！") == "ja:元気だよ！".encode()


def test_one_word_follows_the_users_language():
    v = make()
    v.start_turn("元気？")
    assert v("OK!") == b"ja:OK!"
    v.start_turn("are you ok?")
    assert v("Yes!") == b"en:Yes!"


def test_without_english_voice_everything_is_japanese():
    v = Voices(lambda t: b"ja", None)
    v.start_turn("how are you?")
    assert v.turn == "ja"
    assert v("I'm doing great!") == b"ja"


def test_read_aloud_picks_by_the_text_itself():
    v = make()
    assert v.read_aloud("good morning everyone") == b"en:good morning everyone"
    assert v.read_aloud("おはよう") == "ja:おはよう".encode()
