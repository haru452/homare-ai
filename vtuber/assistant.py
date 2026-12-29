"""合図の言葉に応じて、雑談・エラー解説・調べものを切り替える。

respond() は run_turn の reply としてそのまま使える。先に「ちょっと見てみるね。」を
yield するので、ログ読み取りや検索をしているあいだにその声が流れる。
"""

import unicodedata
from collections.abc import Callable, Iterator
from pathlib import Path

from vtuber.brain import Brain
from vtuber.lines import lines_for
from vtuber.router import (
    Intent,
    build_error_context,
    build_screen_context,
    build_search_context,
    build_spontaneous_context,
    detect_intent,
    timer_action,
    wants_to_see,
)
from vtuber.screen import screen_changed
from vtuber.search import SearchError, SearchResult, SerperSearch
from vtuber.timer import MAX_SECONDS, Timers, format_duration, is_duration_answer, parse_duration
from vtuber.unity_log import UnityError, find_latest_error, read_tail, resolve_log_path, strip_paths
from vtuber.wardrobe import Outfit, outfit_request

SHOWN_URLS = 3


def _is_pass(sentence: str) -> bool:
    """モデルの「言うことなし」。「PASSWORD欄が…」のような普通の文は含めない。"""
    text = unicodedata.normalize("NFKC", sentence)
    text = "".join(ch for ch in text if unicodedata.category(ch)[0] in "LN").upper()
    return text in ("PASS", "パス")
SPONTANEOUS_TEXT = "（ユーザーは何も言っていない。あなたが自分から画面を見て話しかけた）"  # 履歴に残す「きっかけ」


class Assistant:
    def __init__(
        self,
        brain: Brain,
        searcher: SerperSearch | None,
        log_path: Path,
        show: Callable[[str], None],
        capture: Callable[[], bytes] | None = None,
        on_visibility: Callable[[bool], None] = lambda visible: None,
        timers: Timers | None = None,
        on_watch: Callable[[bool], None] = lambda on: None,
        fingerprint: Callable[[], object] | None = None,
        language: str = "ja",
        outfits: list[Outfit] | None = None,
        on_outfit: Callable[[str], None] = lambda name: None,
    ):
        self.language = language  # "en" なら決まったセリフも英語、検索も英語で
        self.lines = lines_for(language)
        self.brain = brain
        self.searcher = searcher
        self.log_path = log_path
        self.show = show
        self.capture = capture
        self.on_visibility = on_visibility
        self.timers = timers
        self.on_watch = on_watch
        self.last_spontaneous: str | None = None
        self.fingerprint = fingerprint  # 画面の「指紋」。前回見たときと同じなら見に行かない
        self._last_fingerprint = None
        self.outfits = outfits or []  # アバターが持っている服。空なら着替えの言葉に反応しない
        self.on_outfit = on_outfit
        self.outfit = self.outfits[0].name if self.outfits else None  # 今の服
        self.awaiting_timer = False  # 「何分にする？」と聞き返したあと
        self.last_error: UnityError | None = None

    def respond(self, user_text: str) -> Iterator[str]:
        if self.awaiting_timer:
            self.awaiting_timer = False
            if is_duration_answer(user_text):  # 「5分」のような答えだけ。雑談はそのまま雑談として返す
                yield self._set_timer(parse_duration(user_text))
                return
        outfit = outfit_request(user_text, self.outfits, self.outfit)
        if outfit is not None:  # 「いつもの服に戻って」があるので、アバターを戻す「戻って」より先に見る
            yield self._change(outfit)
            return
        intent = detect_intent(user_text)
        if intent is Intent.TIMER:
            yield self._timer(user_text)
        elif intent is Intent.LOOK_OFF:
            self.on_watch(False)
            yield "わかった、画面はもう見ないね。"
        elif intent is Intent.LOOK_ON:
            self.on_watch(True)
            yield "はーい、ときどき見てるね。"
        elif intent is Intent.HIDE:
            self.on_visibility(False)
            yield "はーい、隠れるね。"
        elif intent is Intent.SHOW:
            self.on_visibility(True)
            yield "ただいま！"
        elif intent is Intent.ERROR:
            yield from self._explain_error(user_text)
        elif intent is Intent.SEARCH:
            yield from self._search(user_text)
        elif intent is Intent.SCREEN:
            yield from self._look(user_text)
        else:
            yield from self._chat(user_text)

    def _chat(self, user_text: str) -> Iterator[str]:
        """ふつうの雑談。最初の文で「見せて」と画面を見たがったら、言わずに画面を見て答え直す。"""
        reply = self.brain.stream_reply(user_text)
        if self.capture is None:
            yield from reply
            return
        first = True
        for sentence in reply:
            if first and wants_to_see(sentence):
                reply.close()  # 「見せて」は言わない。履歴にも残らない
                yield from self._look(user_text)
                return
            first = False
            yield sentence

    def _explain_error(self, user_text: str) -> Iterator[str]:
        yield self.lines["error_start"]
        # 開いているプロジェクトが変わることがあるので、毎回移動先を確認する
        log_text = read_tail(resolve_log_path(self.log_path))
        if log_text is None:
            yield self.lines["no_log"]
            return
        error = find_latest_error(log_text)
        if error is None:
            yield self.lines["no_error"]
            return
        self.last_error = error
        self.show(error.text)
        if self.searcher is None:
            self.show("（検索APIキーが無いので、エラー文だけで考えます）")
        results = self._run_search(error.query, japanese=False)
        yield from self.brain.stream_reply(user_text, build_error_context(user_text, error, results))

    def _search(self, user_text: str) -> Iterator[str]:
        if self.searcher is None:
            yield self.lines["no_search_key"]
            return
        yield self.lines["search_start"]
        # パス入りの全文ではなく、パスを除いた検索語だけをヒントに渡す
        extra = self.last_error.query if self.last_error else None
        query = strip_paths(self.brain.make_search_query(user_text, extra))
        if not query:
            yield self.lines["no_query"]
            return
        self.show(f"検索: {query}")
        results = self._run_search(query, japanese=self.language == "ja")
        yield from self.brain.stream_reply(user_text, build_search_context(user_text, query, results))

    def _change(self, outfit: Outfit) -> str:
        if outfit.name == self.outfit:
            return self.lines["same_outfit"]
        self.on_outfit(outfit.name)
        self.outfit = outfit.name
        return self.lines["changed_outfit"].format(name=outfit.name)

    def _timer(self, user_text: str) -> str:
        if self.timers is None:
            return "タイマーは使えないや。"
        action = timer_action(user_text)
        if action == "cancel":
            return "タイマーを止めたよ。" if self.timers.cancel_all() else "動いてるタイマーはないよ。"
        if action == "remaining":
            remaining = self.timers.next_remaining()
            return "動いてるタイマーはないよ。" if remaining is None else f"あと{format_duration(remaining)}だよ。"
        sec = parse_duration(user_text)
        if sec is None:
            self.awaiting_timer = True
            return "何分にする？"
        return self._set_timer(sec)

    def _set_timer(self, sec: int | None) -> str:
        if self.timers is None or not sec:
            return "タイマーは使えないや。"
        if sec > MAX_SECONDS:
            return "タイマーは24時間までにしてね。"
        return f"{self.timers.add(sec)}のタイマーをセットしたよ。"

    def look_spontaneously(self) -> Iterator[str]:
        """自分から画面を見て、言うことがあれば話す。無ければ何も言わない。

        話した内容は brain.remember_aside で最新の1つだけ覚える（本当の会話を押し出さない）。
        画面の「指紋」は最後まで見終えたときだけ更新する（失敗やさえぎりのときは、次にまた見る）。
        """
        if self.capture is None:
            return
        try:
            current = self.fingerprint() if self.fingerprint is not None else None
            if current is not None and not screen_changed(self._last_fingerprint, current):
                return  # 画面がほとんど変わっていない。モデルに見せずに黙る
            png = self.capture()
        except Exception:
            return
        context = build_spontaneous_context(self.last_spontaneous)
        reply = self.brain.stream_reply(SPONTANEOUS_TEXT, context, images=[png], remember=False)
        said = ""
        for sentence in reply:
            if _is_pass(sentence):
                if not said:
                    reply.close()  # 言うことなし。続きは読まない
                    break
                continue
            said += sentence
            yield sentence
        self._last_fingerprint = current
        if said:
            self.last_spontaneous = said
            self.brain.remember_aside(SPONTANEOUS_TEXT, said)

    def _look(self, user_text: str) -> Iterator[str]:
        if self.capture is None:
            yield self.lines["no_screen"]
            return
        yield self.lines["screen_start"]
        try:
            png = self.capture()
        except Exception as e:  # 画面ロック中など
            self.show(f"（画面を撮れませんでした: {e}）")
            yield self.lines["screen_failed"]
            return
        yield from self.brain.stream_reply(user_text, build_screen_context(user_text), images=[png])

    def _run_search(self, query: str, japanese: bool) -> list[SearchResult]:
        if self.searcher is None:
            return []
        try:
            results = self.searcher.search(query, japanese)
        except SearchError as e:
            self.show(f"（{e}）")
            return []
        for r in results[:SHOWN_URLS]:
            self.show(f"{r.title} {r.url}")
        return results
