"""LLMの出力を文ごとに区切り、読み上げに向かない文字を取り除く。"""

import re
import unicodedata

SENTENCE_END = set("。！？!?\n")
MARKDOWN_CHARS = set("*#_`~>[]")
INVISIBLE = {"️", "‍"}  # 異体字セレクタ、ZWJ（絵文字の結合用）


def split_sentences(buffer: str) -> tuple[list[str], str]:
    """完成した文のリストと、まだ文末が来ていない残りを返す。

    連続する文末記号（「！？」など）は同じ文に含める。バッファが文末記号で
    終わっている場合は続きが来るかもしれないので、残りとして返す。
    """
    sentences: list[str] = []
    start = 0
    i = 0
    while i < len(buffer):
        if _english_period(buffer, i):  # 英語の「. 」も文の区切りにする（英語の返事を早く話し始めるため）
            sentence = buffer[start : i + 1].strip()
            if sentence:
                sentences.append(sentence)
            start = i + 1
            i += 1
        elif buffer[i] in SENTENCE_END:
            j = i
            while j < len(buffer) and buffer[j] in SENTENCE_END:
                j += 1
            if j == len(buffer):
                break
            sentence = buffer[start:j].strip()
            if sentence:
                sentences.append(sentence)
            start = j
            i = j
        else:
            i += 1
    return sentences, buffer[start:]


def _english_period(buffer: str, i: int) -> bool:
    """英単語のすぐ後の「.」で、次が空白のとき（「3.5」「v1.0」「...」は区切らない）。"""
    return (
        buffer[i] == "."
        and 0 < i < len(buffer) - 1
        and buffer[i + 1].isspace()
        and buffer[i - 1].isascii()
        and buffer[i - 1].isalpha()
    )


# 感情の印（知らない英単語や全角のかっこも含む）は読まない
_EMOTION_TAG = re.compile(r"[\[［【]\s*[A-Za-zＡ-Ｚａ-ｚ_]+\s*[\]］】]")


def clean_for_speech(text: str) -> str:
    text = _EMOTION_TAG.sub("", text)  # 文の途中に付いた感情の印も読まない
    kept = [
        ch
        for ch in text
        if ch not in MARKDOWN_CHARS
        and ch not in INVISIBLE
        and unicodedata.category(ch) != "So"
    ]
    return "".join(kept).strip()


# 「〇〇」「XX」のような伏せ字。モデルがたまに中身を埋めずに言うので、読む前に「それ」に置き換える。
# 「2000年」「100fps」の 00 は数字の一部なので触らない
_PLACEHOLDER = re.compile(
    r"(?<![0-9０-９A-Za-zＡ-Ｚａ-ｚ])(〇{2,}|○{2,}|◯{2,}|●{2,}|×{2,}|ＸＸ+|XX+|００+)(?![0-9０-９A-Za-zＡ-Ｚａ-ｚ])"
)


def fill_placeholders(text: str) -> str:
    return _PLACEHOLDER.sub("それ", text)
