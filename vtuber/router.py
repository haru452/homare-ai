"""合図の言葉で話し方を切り替え、LLMに渡す文章を組み立てる。"""

from enum import Enum

from vtuber.search import SearchResult
from vtuber.unity_log import UnityError

ERROR_WORDS = ("エラー", "error")
SEARCH_WORDS = ("調べて", "検索して", "ググって")
SCREEN_WORDS = ("画面", "見て", "見える", "見れる")


class Intent(Enum):
    CHAT = "chat"
    ERROR = "error"
    SEARCH = "search"
    SCREEN = "screen"


def detect_intent(text: str) -> Intent:
    lowered = text.lower()
    if any(w in lowered for w in ERROR_WORDS):
        return Intent.ERROR
    if any(w in text for w in SEARCH_WORDS):
        return Intent.SEARCH  # 画面より先: 画面の中身を検索APIに送らないため
    if any(w in text for w in SCREEN_WORDS):
        return Intent.SCREEN
    return Intent.CHAT


def format_results(results: list[SearchResult]) -> str:
    if not results:
        return "（検索結果なし）"
    return "\n".join(f"{i}. {r.title}\n   {r.snippet}" for i, r in enumerate(results, 1))


def build_error_context(user_text: str, error: UnityError, results: list[SearchResult]) -> str:
    return (
        f"{user_text}\n\n"
        f"【Unityのエラー】\n{error.text}\n\n"
        f"【検索結果】\n{format_results(results)}\n\n"
        "このエラーの意味と直し方を、4文以内の話し言葉で説明して。"
        "ファイル名や行番号は必要なときだけ言う。"
    )


def build_search_context(user_text: str, query: str, results: list[SearchResult]) -> str:
    return (
        f"{user_text}\n\n"
        f"【検索語】\n{query}\n\n"
        f"【検索結果】\n{format_results(results)}\n\n"
        "検索結果をもとに1〜3文で答えて。結果に無いことは分からないと言う。"
    )


def build_screen_context(user_text: str) -> str:
    return (
        f"{user_text}\n\n"
        "添付の画像はユーザーの今の画面。画面の様子をふまえて1〜3文で答えて。画面に無いことは言わない。"
    )
