"""文が日本語か英語かを見分けて、どちらの声で読むかを決める。"""

import re

# ひらがな・カタカナ・漢字（全角の記号は含めない）
_JAPANESE = re.compile(r"[぀-ヿ㐀-䶿一-鿿ｦ-ﾟ]")
_LATIN_WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")


def has_japanese(text: str) -> bool:
    return bool(_JAPANESE.search(text))


def text_language(text: str) -> str:
    """ユーザーの言葉が英語なら "en"、それ以外は "ja"。かなや漢字が1つでもあれば日本語とみる。"""
    if has_japanese(text) or not _LATIN_WORD.search(text):
        return "ja"
    return "en"


def sentence_language(sentence: str, turn: str) -> str:
    """返事の1文をどちらの声で読むか。

    かなや漢字があれば日本語の声。英単語が2つ以上なら英語の声。
    「OK!」のような1語だけの文は、そのターンの言葉に合わせる（日本語の返事の途中で声が変わらないように）。
    """
    if has_japanese(sentence):
        return "ja"
    if len(_LATIN_WORD.findall(sentence)) >= 2:
        return "en"
    return turn
