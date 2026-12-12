"""日本語の文は VOICEVOX、英語の文は Kokoro で読む。"""

from collections.abc import Callable

from vtuber.lang import sentence_language, text_language


class Voices:
    def __init__(self, japanese: Callable[[str], bytes], english: Callable[[str], bytes] | None = None):
        self.japanese = japanese
        self.english = english  # None なら英語の声は無く、全部日本語の声で読む
        self.turn = "ja"  # 今のターンでユーザーが話した言葉

    def start_turn(self, user_text: str) -> None:
        """ユーザーの言葉で、このターンの言葉を決める（1語だけの文をどちらの声で読むかに使う）。"""
        self.turn = text_language(user_text) if self.english else "ja"

    def language_of(self, sentence: str) -> str:
        if self.english is None:
            return "ja"
        return sentence_language(sentence, self.turn)

    def __call__(self, sentence: str) -> bytes:
        if self.language_of(sentence) == "en":
            return self.english(sentence)
        return self.japanese(sentence)

    def read_aloud(self, text: str) -> bytes:
        """配信モード用: 読む文そのものの言葉で声を選ぶ。"""
        self.start_turn(text)
        return self(text)
