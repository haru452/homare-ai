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


from vtuber.main import prepare


def test_prepare_reports_unknown_speaker():
    def vv_handler(request):
        return httpx.Response(422, json={"detail": "unknown speaker"})

    problems = prepare(ollama_with(["gemma3:12b"]), CFG, Voicevox(client(vv_handler), CFG.tts))
    assert problems == ["話者ID 14 を準備できませんでした。config.yaml の speaker_id を確認してください。"]


def test_prepare_reports_model_load_failure():
    def llm_handler(request):
        raise httpx.ReadTimeout("slow")

    problems = prepare(client(llm_handler), CFG, vv_up())
    assert problems == ["Ollamaでモデル gemma3:12b を読み込めませんでした。Ollamaを再起動して、もう一度試してください。"]


def test_prepare_ok():
    assert prepare(ollama_with(["gemma3:12b"]), CFG, vv_up()) == []


from vtuber.config import VoiceConfig
from vtuber.main import build_listener

VOICE_ON = VoiceConfig(True, "large-v3-turbo", "int8_float16", 700, 300, "alt+v")


class FakeTranscriber:
    def transcribe(self, audio):
        return "やあ"

    def warm_up(self):
        pass


def noop(*a):
    pass


def ok_frames():
    import numpy as np

    while True:
        yield np.zeros(512, np.float32)


def test_build_listener_disabled_returns_none():
    off = VoiceConfig(False, "large-v3-turbo", "int8_float16", 700, 300, "alt+v")
    assert build_listener(off, noop, noop) == (None, None)


def test_build_listener_falls_back_when_mic_fails():
    def boom():
        raise OSError("no device")
        yield

    listener, reason = build_listener(VOICE_ON, noop, noop, make_frames=boom, load=lambda c: FakeTranscriber())
    assert listener is None
    assert "マイク" in reason


def test_build_listener_falls_back_when_model_fails():
    def bad_load(cfg):
        raise RuntimeError("CUDA failed")

    listener, reason = build_listener(VOICE_ON, noop, noop, make_frames=ok_frames, load=bad_load)
    assert listener is None
    assert "音声認識" in reason


def test_build_listener_ok():
    listener, reason = build_listener(VOICE_ON, noop, noop, make_frames=ok_frames, load=lambda c: FakeTranscriber())
    assert listener is not None and reason is None


def test_build_listener_passes_soft_cut_to_segmenter():
    listener, reason = build_listener(
        VOICE_ON, noop, noop, make_frames=ok_frames, load=lambda c: FakeTranscriber(), soft_max_ms=4000
    )
    assert reason is None
    assert listener.segmenter.soft_max_frames is not None


def test_listener_remembers_how_long_it_waited():
    import numpy as np

    from vtuber.listener import Listener
    from vtuber.segmenter import Segmenter

    frames = [np.zeros(512, np.float32)] * 45
    probs = iter([0.9] * 15 + [0.0] * 30)
    got = []
    listener = Listener(frames, lambda f: next(probs), Segmenter(300, 700), lambda a: "やあ", noop, got.append)
    listener.run()
    assert got == ["やあ"]
    assert listener.last_end_silence_ms == 22 * 32


def test_mic_open_error_explains_phone_and_pc_cases():
    from dataclasses import replace

    from vtuber.main import mic_open_error

    phone = replace(VOICE_ON, mic="phone")
    assert "pip install -e ." in mic_open_error(phone, ModuleNotFoundError("No module named 'cryptography'"))
    assert "voice.phone_port" in mic_open_error(phone, OSError("address already in use"))
    assert "voice.mic を phone" in mic_open_error(VOICE_ON, RuntimeError("no device"))


def test_own_voice_guard_follows_listen_while_speaking():
    import dataclasses

    from vtuber.main import ECHO_TAIL_SEC, own_voice_guard

    class P:
        def __init__(self):
            self.asked = []

        def speaking(self, tail):
            self.asked.append(tail)
            return True

    p = P()
    assert own_voice_guard(VOICE_ON, p)() is True
    assert p.asked == [ECHO_TAIL_SEC]
    headset = dataclasses.replace(VOICE_ON, listen_while_speaking=True)
    assert own_voice_guard(headset, P())() is False


from dataclasses import replace

from vtuber.config import DEFAULT_ENGLISH
from vtuber.main import english_voice


def test_english_voice_off_does_not_load():
    def load(cfg):
        raise AssertionError("読み込まない")

    assert english_voice(CFG, load=load) is None


def test_english_voice_falls_back_to_japanese_when_missing(capsys):
    cfg = replace(CFG, english=replace(DEFAULT_ENGLISH, enabled=True))
    assert english_voice(cfg, load=lambda e: (None, "モデルがありません")) is None
    assert "日本語だけで続けます" in capsys.readouterr().out


def test_english_voice_ok():
    cfg = replace(CFG, english=replace(DEFAULT_ENGLISH, enabled=True))
    voice = object()
    assert english_voice(cfg, load=lambda e: (voice, None)) is voice
