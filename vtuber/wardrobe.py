"""アバターの着替え。VRM ファイルに入っている服の一覧を読み、「袴に着替えて」のような頼みを見分ける。

服の一覧は VRM の JSON の extras.wardrobe に入っている。無い VRM では空になり、着替えの言葉にも反応しない。
"""

import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path

_JSON_CHUNK = 0x4E4F534A


@dataclass(frozen=True)
class Outfit:
    name: str
    words: tuple[str, ...]  # 呼び方（小文字）


def read_wardrobe(vrm_path: str | None) -> list[Outfit]:
    """VRM に入っている服。読めない・入っていないときは空。"""
    if not vrm_path:
        return []
    try:
        with Path(vrm_path).open("rb") as f:
            magic, _version, _length, size, kind = struct.unpack("<4sIIII", f.read(20))
            if magic != b"glTF" or kind != _JSON_CHUNK:
                return []
            outfits = json.loads(f.read(size))["extras"]["wardrobe"]["outfits"]
        return [Outfit(o["name"], tuple(w.lower() for w in (o["name"], *o.get("words", ())))) for o in outfits]
    except (OSError, struct.error, ValueError, KeyError, TypeError, AttributeError):
        return []


# 頼みとして文の最後に来たときだけ反応する（「さっき着替えてきた」「袴を着てる人」では反応しない）
_END = r"(よ|ね|みて|みせて|ください|くれる|ほしい)?(な|の)?[\s、。！？!?ー〜～]*$"
_CLOTHES = r"(系|風)?(の)?(服|ふく|格好|かっこう|姿|衣装)?(に|を|へ)?\s*"
_CHANGE = r"(お)?(着替え|着がえ|きがえ)(て|しよう|しよ|よう)"
ANY_RE = re.compile(r"(^|[\s、。に])" + _CHANGE + _END)
EN_ANY_RE = re.compile(r"\b(get changed|change (your )?(clothes|outfit))\b")
EN_CHANGE = r"\b(change (in)?to|put on|wear|switch to|get into)\b.*\b"


def outfit_request(text: str, outfits: list[Outfit], current: str | None) -> Outfit | None:
    """着替えを頼まれたら、着る服。服の名前が無い「着替えて」なら、今の次の服。頼みでなければ None。"""
    if not outfits:
        return None
    lowered = text.lower()
    named = [(w, o) for o in outfits for w in o.words]
    for word, outfit in sorted(named, key=lambda p: -len(p[0])):  # 長い呼び方を先に見る
        w = re.escape(word)
        if re.search(w + _CLOTHES + rf"({_CHANGE}|着て|きて|して|なって|戻って|もどって|戻して|もどして)" + _END, lowered):
            return outfit
        if word.isascii() and re.search(EN_CHANGE + w + r"\b", lowered):
            return outfit
    if ANY_RE.search(lowered) or EN_ANY_RE.search(lowered):
        names = [o.name for o in outfits]
        at = names.index(current) if current in names else 0
        return outfits[(at + 1) % len(outfits)]
    return None
