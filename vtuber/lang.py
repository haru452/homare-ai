"""文に日本語（かな・漢字）が入っているかを見る。"""

import re

# ひらがな・カタカナ・漢字（全角の記号は含めない）
_JAPANESE = re.compile(r"[぀-ヿ㐀-䶿一-鿿ｦ-ﾟ]")


def has_japanese(text: str) -> bool:
    return bool(_JAPANESE.search(text))
