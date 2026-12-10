"""返事の先頭に付く感情の印（[joy] など）を取り出す。"""

EMOTIONS = ("neutral", "joy", "angry", "sorrow", "fun")
MAX_TAG_WAIT = 16  # この長さまで「]」が来なければ、印ではないとみなす


def take_emotion_tag(buffer: str) -> tuple[str | None, str, bool]:
    """(感情 or None, 残りの文, 判定が済んだか) を返す。

    印が2つのチャンクに分かれて届くことがあるので、判定できるまで False を返す。
    """
    head = buffer.lstrip()
    if not head:
        return None, buffer, False
    if not head.startswith("["):
        return None, buffer, True
    end = head.find("]")
    if end == -1:
        if len(head) < MAX_TAG_WAIT:
            return None, buffer, False
        return None, buffer, True
    name = head[1:end].strip().lower()
    emotion = name if name in EMOTIONS else "neutral"
    return emotion, head[end + 1 :].lstrip(), True
