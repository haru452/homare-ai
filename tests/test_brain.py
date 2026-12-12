import json

import httpx
import pytest

from vtuber.brain import Brain, LlmError, build_system_prompt
from vtuber.config import CharacterConfig, LlmConfig

CHARACTER = CharacterConfig(name="つむぎ", persona="明るい相棒です。\n", speaker_id=14)


def make_cfg(max_history_turns=10):
    return LlmConfig(
        host="http://ollama.test",
        model="gemma3:12b",
        max_history_turns=max_history_turns,
        num_predict=200,
        keep_alive="30m",
    )


def ndjson(chunks):
    lines = [json.dumps({"message": {"role": "assistant", "content": c}, "done": False}) for c in chunks]
    lines.append(json.dumps({"message": {"role": "assistant", "content": ""}, "done": True}))
    return "\n".join(lines) + "\n"


def make_brain(chunks_per_call, requests=None, max_history_turns=10):
    calls = iter(chunks_per_call)

    def handler(request: httpx.Request):
        assert request.url.path == "/api/chat"
        if requests is not None:
            requests.append(json.loads(request.content))
        return httpx.Response(200, text=ndjson(next(calls)))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return Brain(client, make_cfg(max_history_turns), "SYSTEM")


def test_stream_yields_sentences_in_order():
    brain = make_brain([["おっ、", "いいね！次", "いこう。"]])
    assert list(brain.stream_reply("見て")) == ["おっ、いいね！", "次いこう。"]


def test_stream_flushes_remainder():
    brain = make_brain([["了解", "です"]])
    assert list(brain.stream_reply("どう？")) == ["了解です"]


def test_request_contains_system_history_and_options():
    requests = []
    brain = make_brain([["一回目。"], ["二回目。"]], requests)
    list(brain.stream_reply("やあ"))
    list(brain.stream_reply("元気？"))
    body = requests[1]
    assert body["model"] == "gemma3:12b"
    assert body["stream"] is True
    assert body["keep_alive"] == "30m"
    assert body["options"]["num_predict"] == 200
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "user"]
    assert body["messages"][0]["content"] == "SYSTEM"
    assert body["messages"][2]["content"] == "一回目。"
    assert body["messages"][3]["content"] == "元気？"


def test_history_is_trimmed():
    brain = make_brain([["a。"], ["b。"], ["c。"]], max_history_turns=2)
    for q in ["1回目の質問", "2回目の質問", "3回目の質問"]:
        list(brain.stream_reply(q))
    assert len(brain.history) == 4
    assert brain.history[0]["content"] == "2回目の質問"


def test_http_error_raises_llm_error_and_keeps_history():
    def handler(request):
        return httpx.Response(404, json={"error": "model 'gemma3:12b' not found"})

    brain = Brain(httpx.Client(transport=httpx.MockTransport(handler)), make_cfg(), "SYSTEM")
    with pytest.raises(LlmError, match="not found"):
        list(brain.stream_reply("やあ"))
    assert brain.history == []


def test_connect_error_raises_llm_error():
    def handler(request):
        raise httpx.ConnectError("refused")

    brain = Brain(httpx.Client(transport=httpx.MockTransport(handler)), make_cfg(), "SYSTEM")
    with pytest.raises(LlmError):
        list(brain.stream_reply("やあ"))


def test_system_prompt_includes_persona_and_rules():
    p = build_system_prompt(CHARACTER)
    assert CHARACTER.persona.strip() in p
    assert "1〜3文" in p
    assert "つむぎ" in p


def test_malformed_line_raises_llm_error():
    def handler(request):
        return httpx.Response(200, text="{broken\n")

    brain = Brain(httpx.Client(transport=httpx.MockTransport(handler)), make_cfg(), "SYSTEM")
    with pytest.raises(LlmError):
        list(brain.stream_reply("やあ"))


def test_context_is_sent_but_history_keeps_user_text():
    requests = []
    brain = make_brain([["了解。"]], requests)
    list(brain.stream_reply("これ何？", context="長い検索結果入りの文章"))
    assert requests[0]["messages"][-1]["content"] == "長い検索結果入りの文章"
    assert brain.history[0]["content"] == "これ何？"


def make_query_brain(answer, bodies):
    def handler(request):
        body = json.loads(request.content)
        bodies.append(body)
        if body.get("stream") is False:
            return httpx.Response(200, json={"message": {"role": "assistant", "content": answer}, "done": True})
        return httpx.Response(200, text=ndjson(["Rigidbodyが跳ねるの困るよね。"]))

    return Brain(httpx.Client(transport=httpx.MockTransport(handler)), make_cfg(), "SYSTEM")


def test_make_search_query_uses_history_and_extra():
    bodies = []
    brain = make_query_brain("「Unity Rigidbody 跳ねる」\n説明", bodies)
    list(brain.stream_reply("Rigidbodyが跳ねる"))
    q = brain.make_search_query("これについて調べて", extra="NullReferenceException: x")
    assert q == "Unity Rigidbody 跳ねる"
    body = bodies[-1]
    assert body["stream"] is False
    assert body["options"]["num_predict"] == 40
    assert "Rigidbody" in body["messages"][-1]["content"]
    assert "NullReferenceException" in body["messages"][-1]["content"]
    assert "これについて調べて" in body["messages"][-1]["content"]


def test_make_search_query_falls_back_to_request_when_empty():
    brain = make_query_brain("", [])
    assert brain.make_search_query("Unityの物理を調べて") == "Unityの物理を"


def test_make_search_query_raises_llm_error_on_failure():
    def handler(request):
        raise httpx.ConnectError("refused")

    brain = Brain(httpx.Client(transport=httpx.MockTransport(handler)), make_cfg(), "SYSTEM")
    with pytest.raises(LlmError):
        brain.make_search_query("調べて")


def test_make_search_query_raises_llm_error_on_odd_reply():
    brain = Brain(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=[]))), make_cfg(), "SYSTEM")
    with pytest.raises(LlmError):
        brain.make_search_query("Unity調べて")


def test_remember_adds_and_trims_history():
    brain = make_brain([], max_history_turns=1)
    brain.remember("q1", "a1")
    brain.remember("q", "a")
    assert brain.history == [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}]


def test_system_prompt_forbids_guessing_facts_and_fake_searching():
    p = build_system_prompt(CHARACTER)
    assert "推測で答えない" in p
    assert "「調べて」" in p
    assert "調べ直す" in p


def test_settle_interrupted_replaces_unheard_full_reply():
    brain = make_brain([["一文目。二文目。三文目。"]])
    list(brain.stream_reply("やあ"))
    brain.settle_interrupted("やあ", "一文目。")
    assert brain.history == [{"role": "user", "content": "やあ"}, {"role": "assistant", "content": "一文目。"}]


def test_settle_interrupted_adds_when_reply_not_recorded():
    brain = make_brain([])
    brain.settle_interrupted("やあ", "一文目。")
    assert brain.history == [{"role": "user", "content": "やあ"}, {"role": "assistant", "content": "一文目。"}]


def test_images_sent_but_not_kept_in_history():
    import base64

    requests = []
    brain = make_brain([["見えたよ。"], ["うん。"]], requests)
    list(brain.stream_reply("見て", context="画面を見て答えて", images=[b"PNG"]))
    assert requests[0]["messages"][-1]["images"] == [base64.b64encode(b"PNG").decode()]
    assert "images" not in brain.history[0]
    list(brain.stream_reply("次"))
    assert all("images" not in m for m in requests[1]["messages"])


def test_tag_split_across_chunks():
    emotions = []
    brain = make_brain([["[jo", "y]今の", "すごい！次", "いこう。"]])
    brain.on_emotion = emotions.append
    assert list(brain.stream_reply("見て")) == ["今のすごい！", "次いこう。"]
    assert emotions == ["joy"]
    assert brain.history[-1]["content"] == "今のすごい！次いこう。"


def test_no_tag_reports_neutral():
    emotions = []
    brain = make_brain([["やあ。"]])
    brain.on_emotion = emotions.append
    assert list(brain.stream_reply("こんにちは")) == ["やあ。"]
    assert emotions == ["neutral"]


def test_system_prompt_asks_for_emotion_tag():
    p = build_system_prompt(CHARACTER)
    assert "[joy]" in p and "[sorrow]" in p


def test_stream_reply_without_remember():
    brain = make_brain([["見えたよ。"]])
    list(brain.stream_reply("x", remember=False))
    assert brain.history == []


def test_remember_aside_keeps_only_latest_and_hides_from_search():
    bodies = []
    brain = make_query_brain("Unity 物理", bodies)
    brain.remember("本当の質問", "本当の答え")
    brain.remember_aside("（自分から）", "Slackで田中さんから連絡が来てるね")
    brain.remember_aside("（自分から）", "Unity開いてるね")
    contents = [m["content"] for m in brain.history]
    assert contents.count("（自分から）") == 1 and "Unity開いてるね" in contents
    brain.make_search_query("これについて調べて")
    sent = bodies[-1]["messages"][-1]["content"]
    assert "田中" not in sent and "Unity開いてるね" not in sent and "本当の質問" in sent


def test_placeholders_are_filled_before_speaking_and_in_history():
    brain = make_brain([["[neutral]詳しくは", "〇〇調べてみてね！", "００もいいよ"]])
    assert list(brain.stream_reply("性能は？")) == ["詳しくはそれ調べてみてね！", "それもいいよ"]
    assert "〇〇" not in brain.history[-1]["content"] and "００" not in brain.history[-1]["content"]


def test_rules_do_not_teach_placeholders():
    p = build_system_prompt(CHARACTER)
    assert "〇〇調べて" not in p
    assert "伏せ字" in p and "具体的" in p


def test_rules_keep_who_is_who_clear():
    p = build_system_prompt(CHARACTER)
    assert "つむぎではない" in p
    assert "「きみ」と呼び" in p
    assert "自分を名前で呼ばない" in p


def test_user_name_is_used_when_set():
    import dataclasses

    p = build_system_prompt(dataclasses.replace(CHARACTER, user_name="はる"))
    assert "「はる」と呼び" in p and "「きみ」" not in p


def test_english_rules_only_in_english_mode():
    assert "英語モード" not in build_system_prompt(CHARACTER)
    p = build_system_prompt(CHARACTER, english_name="Homare")
    assert "必ず英語" in p and "Homare" in p and "look up" in p
