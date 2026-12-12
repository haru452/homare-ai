import pytest

from vtuber.router import (
    Intent,
    build_error_context,
    build_search_context,
    detect_intent,
    format_results,
)
from vtuber.search import SearchResult
from vtuber.unity_log import UnityError


@pytest.mark.parametrize(
    "text,intent",
    [
        ("このエラー何？", Intent.ERROR),
        ("Error出た", Intent.ERROR),
        ("エラーについて調べて", Intent.ERROR),
        ("これについて調べて", Intent.SEARCH),
        ("Unityの物理を検索して", Intent.SEARCH),
        ("ググって", Intent.SEARCH),
        ("今のジャンプ見た？", Intent.CHAT),
    ],
)
def test_detect_intent(text, intent):
    assert detect_intent(text) == intent


def test_error_context_contains_error_results_and_rule():
    c = build_error_context("これ何？", UnityError("NRE全文", "q"), [SearchResult("T", "u", "S")])
    for part in ["これ何？", "NRE全文", "T", "S", "4文以内"]:
        assert part in c


def test_search_context_contains_query_results_and_rule():
    c = build_search_context("ライトマップ調べて", "Unity ライトマップ", [SearchResult("T", "u", "S")])
    for part in ["ライトマップ調べて", "Unity ライトマップ", "T", "S", "1〜3文", "分からない"]:
        assert part in c


def test_format_results_numbers_entries():
    assert format_results([SearchResult("A", "u", "a"), SearchResult("B", "v", "b")]) == "1. A\n   a\n2. B\n   b"


def test_format_results_empty():
    assert format_results([]) == "（検索結果なし）"


@pytest.mark.parametrize(
    "text,intent",
    [
        ("今何開いてるか見れる？", Intent.SCREEN),
        ("見て、今のジャンプ", Intent.SCREEN),
        ("この画面どう思う？", Intent.SCREEN),
        ("エラー見て", Intent.ERROR),
        ("Unity調べて、画面見て", Intent.SEARCH),
        ("今のジャンプ見た？", Intent.CHAT),
    ],
)
def test_detect_intent_screen_priority(text, intent):
    assert detect_intent(text) == intent


def test_screen_context_contains_rule():
    from vtuber.router import build_screen_context

    c = build_screen_context("これ何？")
    assert "これ何？" in c and "画像" in c and "1〜3文" in c


@pytest.mark.parametrize(
    "text",
    ["昨日アニメ見てたんだけど", "画面遷移ってどう作る？", "YouTube見れる？", "本物に見える", "見ていい？", "それ見てる"],
)
def test_ordinary_chat_is_not_screen(text):
    assert detect_intent(text) == Intent.CHAT


@pytest.mark.parametrize("text", ["何が見える？", "これ見て", "画面見て", "画面どう？", "今の見て！"])
def test_screen_requests(text):
    assert detect_intent(text) == Intent.SCREEN


def test_polite_request_is_screen():
    assert detect_intent("これ見てください") == Intent.SCREEN


@pytest.mark.parametrize(
    "text,intent",
    [
        ("ちょっとどいて", Intent.HIDE),
        ("消えて", Intent.HIDE),
        ("エラー出たから隠れて", Intent.HIDE),
        ("戻って", Intent.SHOW),
        ("出てきて", Intent.SHOW),
    ],
)
def test_hide_show_priority(text, intent):
    assert detect_intent(text) == intent


@pytest.mark.parametrize(
    "text,intent",
    [
        ("エラーが消えてくれない", Intent.ERROR),
        ("前のシーンに戻ってしまうんだよね", Intent.CHAT),
        ("戻ってきて", Intent.SHOW),
        ("ちょっと隠れて", Intent.HIDE),
        ("どいてって言ったら消えるの？", Intent.HIDE),
    ],
)
def test_hide_show_only_for_short_commands_except_doite(text, intent):
    assert detect_intent(text) == intent


@pytest.mark.parametrize(
    "text,intent",
    [
        ("5分のタイマーつけて", Intent.TIMER),
        ("3分後に教えて", Intent.TIMER),
        ("2分たったら教えて", Intent.TIMER),
        ("タイマー止めて", Intent.TIMER),
        ("タイマーあと何分？", Intent.TIMER),
        ("Unityのこと教えて", Intent.CHAT),
        ("タイマーのエラー調べて", Intent.ERROR),
    ],
)
def test_detect_timer_intent(text, intent):
    assert detect_intent(text) == intent


@pytest.mark.parametrize(
    "text,action",
    [
        ("タイマーってどう実装する？", None),
        ("Unityのタイマーが動かない", None),
        ("タイマーの使い方教えて", None),
        ("タイマーの処理をやめて別の方法にしたい", None),
        ("タイマーつけて", "set"),
        ("5分のタイマーつけて", "set"),
        ("あとで5分のタイマーつけて", "set"),
        ("3分後に教えて", "set"),
        ("タイマー止めて", "cancel"),
        ("タイマーを全部消して", "cancel"),
        ("タイマーあと何分？", "remaining"),
        ("タイマー残りどれくらい？", "remaining"),
    ],
)
def test_timer_action(text, action):
    from vtuber.router import timer_action

    assert timer_action(text) == action
    assert (detect_intent(text) == Intent.TIMER) == (action is not None)


@pytest.mark.parametrize(
    "text,intent",
    [
        ("画面見るのやめて", Intent.LOOK_OFF),
        ("もう画面見ないで", Intent.LOOK_OFF),
        ("また画面見てて", Intent.LOOK_ON),
        ("画面見て", Intent.SCREEN),
    ],
)
def test_look_toggle_intents(text, intent):
    assert detect_intent(text) == intent


# 「こんな感じ」「これどう？」のように、画面を指して話すときも見る
@pytest.mark.parametrize(
    "text",
    [
        "こんなかんじなんだよね",
        "こんな感じ",
        "今こういう感じなんだけど",
        "こんなふうになってる",
        "これどう思う",
        "これってどうなってるの",
        "これおかしくない？",
        "ここがおかしいんだよね",
        "ここどうしたらいい",
        "こうなっちゃうんだよね",
        "見てほしいんだけど",
        "何が見える",
        "今の見えてる",
    ],
)
def test_pointing_at_the_screen_is_screen(text):
    assert detect_intent(text) == Intent.SCREEN


@pytest.mark.parametrize(
    "text",
    [
        "これから寝るね",
        "こんなに寒いの久しぶり",
        "ここから駅まで遠いんだよね",
        "こうして話せてうれしい",
        "こんにちは",
        "本物に見える",
        "昨日アニメ見てたんだけど",
    ],
)
def test_ordinary_words_with_kore_or_konna_are_chat(text):
    assert detect_intent(text) == Intent.CHAT


def test_screen_prompts_say_the_avatar_is_itself():
    from vtuber.router import build_screen_context, build_spontaneous_context

    assert "あなた自身" in build_screen_context("これ見て")
    assert "あなた自身" in build_spontaneous_context(None)


# 画面に出しているものを伝えるときも見る
@pytest.mark.parametrize(
    "text",
    [
        "画面に今表示しているよ",
        "あとほまれに画面に今表示しているよ",
        "画面に出てるやつ",
        "画面に映ってるでしょ",
        "今表示してるよ",
        "いま開いてるんだけど",
        "ボタンは表示されてるのに押せない",
        "これ見せるね",
        "今から見せるよ",
    ],
)
def test_showing_on_the_screen_is_screen(text):
    assert detect_intent(text) == Intent.SCREEN


@pytest.mark.parametrize(
    "text",
    [
        "画面遷移ってどう作る？",
        "画面に表示する方法教えて",
        "UIを表示したい",
        "今外に出てるんだよね",
        "親に見せたい",
    ],
)
def test_talking_about_showing_is_still_chat(text):
    assert detect_intent(text) == Intent.CHAT


@pytest.mark.parametrize(
    "sentence",
    [
        "見せて見せて！",
        "画面見えないよ。",
        "今何が表示されてるの？",
        "どんな画面が映ってるの？",
        "私には見えないなぁ。",
        "Show me!",
        "I can't see your screen.",
    ],
)
def test_reply_that_wants_to_see(sentence):
    from vtuber.router import wants_to_see

    assert wants_to_see(sentence)


@pytest.mark.parametrize("sentence", ["いいね、楽しそう！", "それは大変だったね。", "Sounds fun!"])
def test_ordinary_reply_does_not_want_to_see(sentence):
    from vtuber.router import wants_to_see

    assert not wants_to_see(sentence)


@pytest.mark.parametrize(
    "text", ["Look at this!", "what do you see", "Can you see my screen?", "check this out", "What's on my screen"]
)
def test_english_screen_phrases(text):
    assert detect_intent(text) == Intent.SCREEN


@pytest.mark.parametrize("text", ["Can you look it up?", "search for unity rigidbody", "google it"])
def test_english_search_phrases(text):
    assert detect_intent(text) == Intent.SEARCH


@pytest.mark.parametrize("text", ["I see", "look, it's fine", "I like Google Chrome"])
def test_plain_english_is_chat(text):
    assert detect_intent(text) == Intent.CHAT
