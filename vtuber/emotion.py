"""返事の先頭に付く感情の印（[joy] など）を取り出す。"""

EMOTIONS = ("neutral", "joy", "angry", "sorrow", "fun", "surprised")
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


def sentence_emotion(sentence: str) -> tuple[str | None, str]:
    """文の先頭に気持ちの印があれば (感情, 印を除いた文)。返事の途中で気持ちが変わったときに使う。"""
    head = sentence.lstrip()
    if not head.startswith("["):
        return None, sentence
    end = head.find("]")
    if end == -1 or end > MAX_TAG_WAIT:
        return None, sentence
    name = head[1:end].strip().lower()
    if name not in EMOTIONS:
        return None, sentence
    return name, head[end + 1 :].lstrip()
