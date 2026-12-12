"""起動したときの言葉に合わせて声を選ぶ。日本語モードは VOICEVOX、英語モードは Kokoro。"""

from collections.abc import Callable

from vtuber.lang import has_japanese


class Voices:
    def __init__(self, japanese: Callable[[str], bytes], english: Callable[[str], bytes] | None = None):
        self.japanese = japanese
        self.english = english  # None なら日本語モード

    def __call__(self, sentence: str) -> bytes:
        # 英語モードでも、かなや漢字の入った文（日本語の合図への返事など）は VOICEVOX で読む。
        # 英語の声に日本語を読ませると、意味の分からない音になるため
        if self.english is None or has_japanese(sentence):
            return self.japanese(sentence)
        return self.english(sentence)
