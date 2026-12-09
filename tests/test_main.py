import httpx

from vtuber.config import AudioConfig, CharacterConfig, Config, LlmConfig, TtsConfig
from vtuber.main import check_services
from vtuber.tts import Voicevox

CFG = Config(
    character=CharacterConfig(name="つむぎ", persona="p", speaker_id=14),
    llm=LlmConfig(host="http://ollama.test", model="gemma3:12b", max_history_turns=10, num_predict=200, keep_alive="30m"),
    tts=TtsConfig(host="http://vv.test", speed_scale=1.1),
    audio=AudioConfig(output_device=None),
)


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def ollama_with(models):
    return client(lambda r: httpx.Response(200, json={"models": [{"name": m} for m in models]}))


def vv_up():
    return Voicevox(client(lambda r: httpx.Response(200, json="0.25.0")), CFG.tts)


def down(request):
    raise httpx.ConnectError("refused")


def test_check_services_reports_missing_model():
    problems = check_services(ollama_with(["gpt-oss:20b"]), CFG, vv_up())
    assert problems == ["モデル gemma3:12b がありません。ollama pull gemma3:12b を実行してください。"]


def test_check_services_reports_both_down():
    problems = check_services(client(down), CFG, Voicevox(client(down), CFG.tts))
    assert problems == [
        "Ollamaが起動していません。Ollamaアプリを起動してください。",
        "VOICEVOXが起動していません。VOICEVOXアプリを起動してください。",
    ]


def test_check_services_ok():
    assert check_services(ollama_with(["gemma3:12b"]), CFG, vv_up()) == []
