"""合図の言葉で話し方を切り替え、LLMに渡す文章を組み立てる。"""

import re
from enum import Enum

from vtuber.search import SearchResult
from vtuber.timer import parse_duration
from vtuber.unity_log import UnityError

ERROR_WORDS = ("エラー", "error")
SEARCH_WORDS = ("調べて", "検索して", "ググって")
# 「どいて」はユーザーの指定なので、文のどこにあっても消える。
# ほかの言葉は普通の文にもよく出る（「エラーが消えてくれない」）ので、文の最後に命令として来たときだけ
HIDE_ALWAYS = ("どいて",)
_COMMAND_END = r"(よ|ね|ってば|ください|くれる|ほしい)?[\s、。！？!?ー〜～]*$"
HIDE_RE = re.compile(r"(消えて|隠れて)" + _COMMAND_END)
SHOW_RE = re.compile(r"(戻って|戻ってきて|出てきて)" + _COMMAND_END)
# 「3分後に教えて」。ただの「教えて」（「Unityのこと教えて」）は時間が読めたときだけタイマーにする
TIMER_ASK_RE = re.compile(r"(後|ご|たったら|経ったら)に?教えて")
# 「タイマー」という言葉だけでは反応しない（「Unityのタイマーが動かない」はプログラミングの話）
TIMER_SET_RE = re.compile(r"タイマー(を)?(つけて|セット|かけて|お願い|始めて)")
TIMER_CANCEL_RE = re.compile(r"タイマー(を|は)?(全部|ぜんぶ)?(止めて|とめて|消して|やめて|キャンセル)")
TIMER_REMAIN_RE = re.compile(r"タイマー.*(あと|残り)\s*(何|なん|どれ|どの)")


def timer_action(text: str) -> str | None:
    """"set" / "cancel" / "remaining"、タイマーの話でなければ None。"""
    if TIMER_CANCEL_RE.search(text):
        return "cancel"
    if TIMER_REMAIN_RE.search(text):
        return "remaining"
    if TIMER_SET_RE.search(text):
        return "set"
    if parse_duration(text) and ("タイマー" in text or TIMER_ASK_RE.search(text)):
        return "set"
    return None
# ときどき画面を見る機能のオン／オフ（「画面見て」より先に見る）
LOOK_OFF_RE = re.compile(r"画面(を)?(見る|みる)の(を)?(やめて|止めて|ストップ)|画面(を)?(見|み)ないで")
LOOK_ON_RE = re.compile(r"(また|ずっと|ときどき|時々)画面(を)?(見|み)てて")
# 「表示してる」「映ってる」「出てる」「開いてる」（今そこにある、という言い方）
_SHOWING = r"(表示し|表示され|表示させ|映し|映っ|出し|出|開い)て(い)?る"
# 画面を見てほしいときの言い方。ただの言葉の一部（「見てた」「画面遷移」「本物に見える」）では反応しない
SCREEN_PATTERNS = (
    re.compile(r"画面(を|の|に|って)?(見|み|どう|何|なに|映)"),  # 「画面見て」「画面どう？」
    re.compile(r"見て(?![たるいまもして])"),  # 「これ見て」（「見てた」「見ていい」は除く）
    re.compile(r"(今|何|なに|これ|それ|どう).*(見える|見れる|見えてる)([？?]|$)"),  # 「何が見える？」（音声だと？が付かない）
    # 画面を指して話すとき。「こんなに」「これから」「ここから」「こうして」のような普通の言葉では反応しない
    re.compile(r"(こんな|こういう|こーいう|こういった)\s*(感じ|かんじ|ふう|風)"),  # 「こんなかんじなんだよね」
    re.compile(r"これ(って|どう|おかし|変|へん|なに|何|なん)"),  # 「これどう思う」「これってどうなってるの」
    re.compile(r"ここ(が|は|の|って)?(おかし|変|へん|どう|わから|分から)"),  # 「ここがおかしい」
    re.compile(r"こう(なって|なった|なっちゃ|なる)"),  # 「こうなっちゃうんだよね」
    # 画面に出しているものを伝えるとき。「画面に表示する方法」のような作り方の質問では反応しない
    re.compile(r"画面.{0,10}" + _SHOWING),  # 「画面に今表示しているよ」「画面に出てる」
    re.compile(r"(今|いま).{0,6}(表示し|表示され|表示させ|映し|映っ|開い)て(い)?る"),  # 「今表示してるよ」
    re.compile(r"表示(し|され|させ)て(い)?る"),  # 「ボタンは表示されてるのに」
    re.compile(r"(これ|それ|画面|今|いま).{0,4}見せ(る|たい|ます|ちゃう|てあげ)|見せる(ね|よ)"),  # 「これ見せるね」
)

# 英語で話しかけたとき（小文字にしてから見る）。「look」「see」だけでは反応しない
ENGLISH_SCREEN_PATTERNS = (
    re.compile(r"\blook at (this|that|it|my screen|the screen)\b"),
    re.compile(r"\bwhat (do|can) you see\b"),
    re.compile(r"\bcan you see (this|that|it|my screen|the screen)\b"),
    re.compile(r"\bcheck (this|that|it) out\b"),
    re.compile(r"\bwhat('s| is) on (my|the) screen\b"),
)
ENGLISH_SEARCH_RE = re.compile(r"\b(look (it|this|that) up|look up|search (for|it|this|that)|google (it|this|that))\b")


# 雑談の返事の最初の文が「見せて」「何が表示されてるの？」のようなら、画面を見てから答え直す
WANTS_TO_SEE_PATTERNS = (
    re.compile(r"見せて|見して"),
    re.compile(r"画面.{0,8}(見えない|見れない|見られない|分からない|わからない)"),
    re.compile(r"(何|なに|どんな).{0,8}(表示|映って|映して|開いて|出て)"),
    re.compile(r"(私|わたし|ほまれ)(に|から)は?.{0,4}(見えない|見れない|見られない)"),
    re.compile(r"\bshow me\b|\bcan'?t see\b|\bcannot see\b", re.IGNORECASE),
)


def wants_to_see(reply_sentence: str) -> bool:
    """ほまれの返事が、画面を見たがっている（見ないと答えられない）ときに True。"""
    return any(p.search(reply_sentence) for p in WANTS_TO_SEE_PATTERNS)


class Intent(Enum):
    CHAT = "chat"
    ERROR = "error"
    SEARCH = "search"
    SCREEN = "screen"
    HIDE = "hide"
    SHOW = "show"
    TIMER = "timer"
    LOOK_OFF = "look_off"
    LOOK_ON = "look_on"


def detect_intent(text: str) -> Intent:
    # アバターを消す・戻すは短い命令なので、ほかの合図より先に見る
    if any(w in text for w in HIDE_ALWAYS):
        return Intent.HIDE
    if HIDE_RE.search(text):
        return Intent.HIDE
    if SHOW_RE.search(text):
        return Intent.SHOW
    if timer_action(text):
        return Intent.TIMER
    if LOOK_OFF_RE.search(text):
        return Intent.LOOK_OFF
    if LOOK_ON_RE.search(text):
        return Intent.LOOK_ON
    lowered = text.lower()
    if any(w in lowered for w in ERROR_WORDS):
        return Intent.ERROR
    if any(w in text for w in SEARCH_WORDS) or ENGLISH_SEARCH_RE.search(lowered):
        return Intent.SEARCH  # 画面より先: 画面の中身を検索APIに送らないため
    if any(p.search(text) for p in SCREEN_PATTERNS) or any(p.search(lowered) for p in ENGLISH_SCREEN_PATTERNS):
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


# 画像の黒い四角は、ほまれ自身のアバターを塗りつぶした場所。塗り残しがあっても自分の姿だと分かるように
OWN_AVATAR_NOTE = (
    "画面の中の黒く塗った四角と、その周りに見えるキャラクターはあなた自身の姿なので、触れたり質問したりしない。"
)


def build_screen_context(user_text: str) -> str:
    return (
        f"{user_text}\n\n"
        "添付の画像はユーザーの今の画面。画面の様子をふまえて1〜3文で答えて。画面に無いことは言わない。"
        f"{OWN_AVATAR_NOTE}"
    )


def build_spontaneous_context(last_comment: str | None) -> str:
    text = (
        "添付の画像はユーザーの今の画面。あなたは隣で一緒に見ている。"
        f"{OWN_AVATAR_NOTE}"
        "面白いこと・困っていそうなこと・応援したいことがあれば、1〜2文で自分から話しかけて。"
        "特に言うことが無ければ、PASS とだけ返す。"
    )
    if last_comment:
        text += f"前回あなたは「{last_comment}」と言ったので、同じことは言わない。"
    return text
