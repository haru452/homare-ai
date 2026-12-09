import json

import httpx
import pytest

from vtuber.config import TtsConfig
from vtuber.tts import TtsError, Voicevox

CFG = TtsConfig(host="http://vv.test", speed_scale=1.1)


def make_vv(handler):
    return Voicevox(httpx.Client(transport=httpx.MockTransport(handler)), CFG)


def test_synthesize_queries_then_synthesizes_with_speed():
    calls = []

    def handler(request):
        calls.append(request)
        if request.url.path == "/audio_query":
            return httpx.Response(200, json={"speedScale": 1.0, "accent_phrases": []})
        return httpx.Response(200, content=b"RIFF-fake")

    wav = make_vv(handler).synthesize("こんにちは", 14)
    assert wav == b"RIFF-fake"
    assert calls[0].method == "POST"
    assert calls[0].url.path == "/audio_query"
    assert calls[0].url.params["text"] == "こんにちは"
    assert calls[0].url.params["speaker"] == "14"
    assert calls[1].url.path == "/synthesis"
    assert calls[1].url.params["speaker"] == "14"
    assert json.loads(calls[1].content)["speedScale"] == 1.1


def test_synthesize_raises_tts_error_on_http_error():
    vv = make_vv(lambda r: httpx.Response(422, json={"detail": "bad speaker"}))
    with pytest.raises(TtsError):
        vv.synthesize("あ", 9999)


def test_synthesize_raises_tts_error_when_engine_down():
    def handler(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(TtsError):
        make_vv(handler).synthesize("あ", 14)


def test_version_returns_engine_version():
    vv = make_vv(lambda r: httpx.Response(200, json="0.25.0"))
    assert vv.version() == "0.25.0"


def test_initialize_speaker_posts_speaker_id():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(204)

    make_vv(handler).initialize_speaker(14)
    assert calls[0].method == "POST"
    assert calls[0].url.path == "/initialize_speaker"
    assert calls[0].url.params["speaker"] == "14"
    assert calls[0].url.params["skip_reinit"] == "true"


def test_synthesize_raises_tts_error_on_non_json_query():
    vv = make_vv(lambda r: httpx.Response(200, text="not json"))
    with pytest.raises(TtsError):
        vv.synthesize("あ", 14)
