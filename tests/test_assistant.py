import json

import pytest

import httpx

from vtuber.assistant import Assistant
from vtuber.brain import Brain
from vtuber.config import LlmConfig
from vtuber.search import SerperSearch

COMPILE = "Assets/Scripts/Player.cs(12,5): error CS0103: The name 'speed' does not exist in the current context"
CFG = LlmConfig(host="http://ollama.test", model="gemma3:12b", max_history_turns=10, num_predict=200, keep_alive="30m")


class Env:
    def __init__(self, tmp_path, log_text=COMPILE + "\n", search_status=200, with_search=True, query_answer="検索語"):
        self.llm_requests = []
        self.search_bodies = []
        self.shown = []
        self.log = tmp_path / "Editor.log"
        if log_text is not None:
            self.log.write_text(log_text, encoding="utf-8")

        def llm(request):
            body = json.loads(request.content)
            self.llm_requests.append(body)
            if body.get("stream") is False:
                return httpx.Response(200, json={"message": {"content": query_answer}, "done": True})
            line = json.dumps({"message": {"content": "やっほー。"}, "done": True})
            return httpx.Response(200, text=line + "\n")

        def serper(request):
            self.search_bodies.append(json.loads(request.content))
            if search_status != 200:
                return httpx.Response(search_status)
            return httpx.Response(200, json={"organic": [{"title": "T", "link": "https://a", "snippet": "S"}]})

        brain = Brain(httpx.Client(transport=httpx.MockTransport(llm)), CFG, "SYSTEM")
        searcher = SerperSearch(httpx.Client(transport=httpx.MockTransport(serper)), "k") if with_search else None
        self.assistant = Assistant(brain, searcher, self.log, self.shown.append)


def test_chat_makes_no_search(tmp_path):
    env = Env(tmp_path)
    assert list(env.assistant.respond("やあ")) == ["やっほー。"]
    assert env.search_bodies == []
    assert len(env.llm_requests) == 1


def test_error_flow_explains_latest_error(tmp_path):
    env = Env(tmp_path)
    out = list(env.assistant.respond("このエラー何？"))
    assert out == ["ちょっと見てみるね。", "やっほー。"]
    assert "error CS0103" in env.llm_requests[-1]["messages"][-1]["content"]
    assert env.shown[0] == COMPILE
    assert any("https://a" in s for s in env.shown)
    assert env.search_bodies[-1]["q"].startswith("error CS0103")
    assert "gl" not in env.search_bodies[-1]


def test_error_flow_without_log(tmp_path):
    env = Env(tmp_path, log_text=None)
    assert list(env.assistant.respond("エラー見て")) == [
        "ちょっと見てみるね。",
        "Unityのログが見つからないや。Unityを起動してるか確認してね。",
    ]


def test_error_flow_no_error_in_log(tmp_path):
    env = Env(tmp_path, log_text="Refresh completed\n")
    assert list(env.assistant.respond("エラー出てる？"))[-1] == "今はエラー出てないみたい。"
    assert env.llm_requests == []


def test_search_failure_falls_back_to_no_results(tmp_path):
    env = Env(tmp_path, search_status=500)
    list(env.assistant.respond("このエラー何？"))
    assert "（検索結果なし）" in env.llm_requests[-1]["messages"][-1]["content"]


def test_error_flow_without_key_still_explains(tmp_path):
    env = Env(tmp_path, with_search=False)
    out = list(env.assistant.respond("このエラー何？"))
    assert out[-1] == "やっほー。"
    assert any("検索APIキーが無い" in s for s in env.shown)


def test_search_uses_last_error_for_this(tmp_path):
    env = Env(tmp_path)
    list(env.assistant.respond("このエラー何？"))
    out = list(env.assistant.respond("これについて調べて"))
    assert out == ["調べてみるね。", "やっほー。"]
    query_request = [b for b in env.llm_requests if b.get("stream") is False][-1]
    assert "error CS0103" in query_request["messages"][-1]["content"]
    assert env.search_bodies[-1] == {"q": "検索語", "num": 5, "gl": "jp", "hl": "ja"}
    assert "検索: 検索語" in env.shown


def test_search_without_key_says_so(tmp_path):
    env = Env(tmp_path, with_search=False)
    assert list(env.assistant.respond("Unity調べて")) == ["検索のAPIキーが設定されてないから、調べられないや。"]


PATH_ERROR = "Failed to load 'C:\\Users\\taro\\proj\\x.png'"


def test_search_does_not_send_personal_paths(tmp_path):
    env = Env(tmp_path, log_text=PATH_ERROR + "\n", query_answer="C:\\Users\\taro\\proj\\x.png 読めない")
    list(env.assistant.respond("このエラー何？"))
    list(env.assistant.respond("これについて調べて"))
    query_request = [b for b in env.llm_requests if b.get("stream") is False][-1]
    assert "taro" not in query_request["messages"][-1]["content"]
    assert all("taro" not in b["q"] for b in env.search_bodies)


def test_empty_query_skips_search(tmp_path):
    env = Env(tmp_path, query_answer="")
    out = list(env.assistant.respond("ググって"))
    assert out == ["調べてみるね。", "何を調べればいいか分からなかったや。もう一回言ってみて。"]
    assert env.search_bodies == []


def test_error_flow_follows_project_log_redirect(tmp_path):
    real = tmp_path / "proj" / "Logs" / "Editor.log"
    real.parent.mkdir(parents=True)
    real.write_text(COMPILE + "\n", encoding="utf-8")
    env = Env(tmp_path, log_text="Logs moved to project-relative Editor.log file, and subsequent logs will only be written to this file. See:\n" + real.as_posix() + "\n")
    list(env.assistant.respond("このエラー何？"))
    assert env.shown[0] == COMPILE


import base64


def make_look_env(tmp_path, capture):
    env = Env(tmp_path)
    env.assistant.capture = capture
    return env


def test_look_sends_screenshot(tmp_path):
    env = make_look_env(tmp_path, lambda: b"PNG")
    out = list(env.assistant.respond("今何開いてるか見て"))
    assert out == ["どれどれ。", "やっほー。"]
    assert env.llm_requests[-1]["messages"][-1]["images"] == [base64.b64encode(b"PNG").decode()]
    assert env.search_bodies == []


def test_look_capture_failure(tmp_path):
    def boom():
        raise OSError("locked")

    env = make_look_env(tmp_path, boom)
    assert list(env.assistant.respond("画面見て")) == ["どれどれ。", "画面が撮れなかったや。"]


def test_look_without_capture(tmp_path):
    env = make_look_env(tmp_path, None)
    assert list(env.assistant.respond("画面見て")) == ["画面は見られないや。"]


def test_hide_calls_visibility_without_llm(tmp_path):
    env = Env(tmp_path)
    visibility = []
    env.assistant.on_visibility = visibility.append
    assert list(env.assistant.respond("ちょっとどいて")) == ["はーい、隠れるね。"]
    assert list(env.assistant.respond("戻って")) == ["ただいま！"]
    assert visibility == [False, True]
    assert env.llm_requests == []


from vtuber.timer import Timers


def make_timer_env(tmp_path):
    env = Env(tmp_path)
    created = []

    class T:
        def __init__(self, sec, fn):
            self.sec, self.fn = sec, fn
            created.append(self)

        def cancel(self):
            pass

    fired = []
    env.assistant.timers = Timers(on_fire=fired.append, clock=lambda: 0.0, start=T)
    return env, created, fired


def test_timer_set(tmp_path):
    env, created, _ = make_timer_env(tmp_path)
    assert list(env.assistant.respond("5分のタイマーつけて")) == ["5分のタイマーをセットしたよ。"]
    assert created[0].sec == 300
    assert env.llm_requests == []


def test_timer_without_duration_asks(tmp_path):
    env, created, _ = make_timer_env(tmp_path)
    assert list(env.assistant.respond("タイマーつけて")) == ["何分にする？"]
    assert created == []
    assert list(env.assistant.respond("3分で")) == ["3分のタイマーをセットしたよ。"]
    assert created[0].sec == 180


def test_timer_cancel_and_remaining(tmp_path):
    env, _, _ = make_timer_env(tmp_path)
    assert list(env.assistant.respond("タイマーあと何分？")) == ["動いてるタイマーはないよ。"]
    list(env.assistant.respond("90秒タイマー"))
    assert list(env.assistant.respond("タイマー残りどれくらい？")) == ["あと1分30秒だよ。"]
    assert list(env.assistant.respond("タイマー止めて")) == ["タイマーを止めたよ。"]
    assert list(env.assistant.respond("タイマー止めて")) == ["動いてるタイマーはないよ。"]


def test_timer_unavailable(tmp_path):
    env = Env(tmp_path)
    assert list(env.assistant.respond("5分のタイマーつけて")) == ["タイマーは使えないや。"]


def test_timer_too_long_is_refused(tmp_path):
    env, created, _ = make_timer_env(tmp_path)
    assert list(env.assistant.respond("99999時間タイマー")) == ["タイマーは24時間までにしてね。"]
    assert created == []


def test_followup_ignores_unrelated_chat(tmp_path):
    env, created, _ = make_timer_env(tmp_path)
    list(env.assistant.respond("タイマーつけて"))
    assert list(env.assistant.respond("ビルドに5分くらいかかるんだけど")) == ["やっほー。"]
    assert created == []


SPONTANEOUS = "（ユーザーは何も言っていない。あなたが自分から画面を見て話しかけた）"


def make_spontaneous_env(tmp_path, answer):
    env = Env(tmp_path)
    env.assistant.capture = lambda: b"PNG"

    def llm(request):
        body = json.loads(request.content)
        env.llm_requests.append(body)
        return httpx.Response(200, text=json.dumps({"message": {"content": answer}, "done": True}) + "\n")

    env.assistant.brain.client = httpx.Client(transport=httpx.MockTransport(llm))
    return env


def test_spontaneous_speaks_and_remembers(tmp_path):
    env = make_spontaneous_env(tmp_path, "[fun]お、Unity開いてるね。")
    assert list(env.assistant.look_spontaneously()) == ["お、Unity開いてるね。"]
    assert env.llm_requests[-1]["messages"][-1]["images"]
    assert env.assistant.brain.history[0]["content"] == SPONTANEOUS


def test_spontaneous_pass_is_silent(tmp_path):
    env = make_spontaneous_env(tmp_path, "[neutral]PASS")
    assert list(env.assistant.look_spontaneously()) == []
    assert env.assistant.brain.history == []


def test_spontaneous_mentions_last_comment(tmp_path):
    env = make_spontaneous_env(tmp_path, "お、Unity開いてるね。")
    list(env.assistant.look_spontaneously())
    list(env.assistant.look_spontaneously())
    assert "お、Unity開いてるね。" in env.llm_requests[-1]["messages"][-1]["content"]


def test_look_toggle_calls_on_watch(tmp_path):
    env = Env(tmp_path)
    watch = []
    env.assistant.on_watch = watch.append
    assert list(env.assistant.respond("画面見るのやめて")) == ["わかった、画面はもう見ないね。"]
    assert list(env.assistant.respond("また画面見てて")) == ["はーい、ときどき見てるね。"]
    assert watch == [False, True]


def test_spontaneous_skips_unchanged_screen(tmp_path):
    import numpy as np

    env = make_spontaneous_env(tmp_path, "お、Unity開いてるね。")
    env.assistant.fingerprint = lambda: np.zeros((18, 32), np.uint8)
    list(env.assistant.look_spontaneously())
    calls = len(env.llm_requests)
    assert list(env.assistant.look_spontaneously()) == []
    assert len(env.llm_requests) == calls  # 同じ画面ならモデルに見せない


@pytest.mark.parametrize("answer", ["パス", "pass。", "ＰＡＳＳ", "[neutral]", ""])
def test_spontaneous_pass_variants_and_empty_are_silent(tmp_path, answer):
    env = make_spontaneous_env(tmp_path, answer)
    assert list(env.assistant.look_spontaneously()) == []
    assert env.assistant.brain.history == []


def test_password_is_not_pass(tmp_path):
    env = make_spontaneous_env(tmp_path, "PASSWORD欄が空だよ。")
    assert list(env.assistant.look_spontaneously()) == ["PASSWORD欄が空だよ。"]


def test_fingerprint_is_kept_only_after_success(tmp_path):
    import numpy as np

    env = make_spontaneous_env(tmp_path, "お、Unity開いてるね。")
    env.assistant.fingerprint = lambda: np.zeros((18, 32), np.uint8)
    good_capture = env.assistant.capture

    def boom():
        raise OSError("locked")

    env.assistant.capture = boom
    assert list(env.assistant.look_spontaneously()) == []
    env.assistant.capture = good_capture
    assert list(env.assistant.look_spontaneously()) == ["お、Unity開いてるね。"]  # 失敗した画面はまだ見ていない扱い


class SeeEnv(Env):
    """雑談の返事を決められる Env。2回目からは「やっほー。」。"""

    def __init__(self, tmp_path, first_reply):
        super().__init__(tmp_path)
        replies = [first_reply]

        def llm(request):
            body = json.loads(request.content)
            self.llm_requests.append(body)
            text = replies.pop(0) if replies else "やっほー。"
            return httpx.Response(200, text=json.dumps({"message": {"content": text}, "done": True}) + "\n")

        self.assistant.brain.client = httpx.Client(transport=httpx.MockTransport(llm))
        self.assistant.capture = lambda: b"PNG"


def test_chat_reply_asking_to_see_looks_at_screen(tmp_path):
    env = SeeEnv(tmp_path, "えっ、見せて！何が表示されてるの？")
    out = list(env.assistant.respond("ねえ、すごいのできた"))
    assert out == ["どれどれ。", "やっほー。"]  # 「見せて」は言わずに画面を見て答える
    assert env.llm_requests[-1]["messages"][-1]["images"] == [base64.b64encode(b"PNG").decode()]
    history = env.assistant.brain.history
    assert [m["content"] for m in history] == ["ねえ、すごいのできた", "やっほー。"]


def test_chat_reply_without_asking_stays_chat(tmp_path):
    env = SeeEnv(tmp_path, "すごいね！おめでとう。")
    assert list(env.assistant.respond("ねえ、すごいのできた")) == ["すごいね！", "おめでとう。"]
    assert len(env.llm_requests) == 1


def test_chat_reply_asking_to_see_without_capture_is_said(tmp_path):
    env = SeeEnv(tmp_path, "見せて！")
    env.assistant.capture = None
    assert list(env.assistant.respond("すごいのできた")) == ["見せて！"]
