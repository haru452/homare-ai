"""名前で呼んだときだけ返事するモード（音楽の歌詞やテレビの声に反応しないため）。"""

import unicodedata
from collections.abc import Callable

# 音声認識が名前を漢字やローマ字で書くことがあるので、よくある書き方もまとめて見る
ALIASES = {"ほまれ": ("誉れ", "誉", "穂まれ", "homare")}


def _hira(text: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in text)


def heard_name(text: str, wake_word: str) -> bool:
    if not wake_word:
        return True
    said = _hira(unicodedata.normalize("NFKC", text).lower())
    word = _hira(unicodedata.normalize("NFKC", wake_word).lower())
    return any(_hira(w.lower()) in said for w in (word, *ALIASES.get(word, ())))


def voice_callbacks(
    wake_word: str,
    touch: Callable[[], None],
    interrupt: Callable[[], None],
    send: Callable[[str], None],
) -> tuple[Callable[[], None], Callable[[str], None]]:
    """(話し始め, 聞き取れた文) のときにすることを返す。

    wake_word が空なら今までどおり、声がしたらすぐ ほまれ の話を止める。
    wake_word があれば、声だけでは止めず、名前が入った文のときだけ止めて返事する。
    """

    def on_speech_start() -> None:
        touch()
        if not wake_word:
            interrupt()

    def on_text(text: str) -> None:
        if not heard_name(text, wake_word):
            print(f"（名前が無いので聞き流しました: {text}）", flush=True)
            return
        touch()
        if wake_word:
            interrupt()
        send(text)

    return on_speech_start, on_text
