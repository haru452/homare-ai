"""ほまれが決まって言うセリフ。日本語モードと英語モード（--lang en）で使い分ける。"""

JA = {
    "error_start": "ちょっと見てみるね。",
    "no_log": "Unityのログが見つからないや。Unityを起動してるか確認してね。",
    "no_error": "今はエラー出てないみたい。",
    "no_search_key": "検索のAPIキーが設定されてないから、調べられないや。",
    "search_start": "調べてみるね。",
    "no_query": "何を調べればいいか分からなかったや。もう一回言ってみて。",
    "no_screen": "画面は見られないや。",
    "screen_start": "どれどれ。",
    "screen_failed": "画面が撮れなかったや。",
    "mic_dead": "マイクが使えなくなっちゃった。キーボードで話しかけてね。",
    "mute_unavailable": "マイクが止まってるから、ミュートは切り替えられないよ。",
    "muted": "ミュートするね。",
    "unmuted": "聞いてるよ。",
    "timer_done": "{label}たったよ！",
    "changed_outfit": "じゃーん、{name}に着替えたよ！",
    "same_outfit": "もう着てるよ。",
    "bye": "またね！",
}

EN = {
    "error_start": "Let me take a look.",
    "no_log": "I can't find the Unity log. Is Unity running?",
    "no_error": "Looks like there are no errors right now.",
    "no_search_key": "The search API key isn't set up, so I can't look things up.",
    "search_start": "Let me look that up.",
    "no_query": "I'm not sure what to search for. Could you say it again?",
    "no_screen": "I can't see the screen.",
    "screen_start": "Let's see.",
    "screen_failed": "I couldn't grab the screen.",
    "mic_dead": "The mic stopped working. You can type to me instead.",
    "mute_unavailable": "The mic is off, so I can't toggle mute.",
    "muted": "Muting now.",
    "unmuted": "I'm listening.",
    "timer_done": "Your timer is up!",
    "changed_outfit": "Ta-da! I changed. How do I look?",
    "same_outfit": "I'm already wearing it.",
    "bye": "See you!",
}

# 頭をなでられたとき (気持ち, セリフ)
HEAD_REACTIONS_JA = (
    ("joy", "わっ、なでてくれるの？えへへ。"),
    ("fun", "ふふ、くすぐったいよ。"),
    ("angry", "ちょっと、髪くずれちゃうって！"),
    ("joy", "なになに？かまってほしいの？"),
    ("fun", "もー、急にさわるとびっくりするじゃん！"),
)
HEAD_REACTIONS_EN = (
    ("joy", "Oh, are you patting me? Hehe."),
    ("fun", "Hey, that tickles!"),
    ("angry", "Hey, you're messing up my hair!"),
    ("joy", "What's up? Want some attention?"),
    ("fun", "Whoa, you surprised me!"),
)


def lines_for(language: str) -> dict[str, str]:
    return EN if language == "en" else JA


def head_reactions_for(language: str) -> tuple[tuple[str, str], ...]:
    return HEAD_REACTIONS_EN if language == "en" else HEAD_REACTIONS_JA
