import queue

import httpx

from vtuber.config import TtsConfig
from vtuber.stream import Heard, TimedTranscriber, make_toggle_mute, prepare_stream, stream_loop
from vtuber.tts import TtsError, Voicevox

TTS = TtsConfig(host="http://vv.test", speed_scale=1.1)


def run_loop(items, synthesize=lambda t: t.encode()):
    inbox: queue.Queue = queue.Queue()
    for item in items:
        inbox.put(item)
    inbox.put(("exit", None))
    played, logs = [], []
    stream_loop(inbox, synthesize, played.append, logs.append)
    return played, logs


def test_stream_loop_plays_in_order():
    played, _ = run_loop([("text", "一"), ("text", "二")])
    assert played == ["一".encode(), "二".encode()]


def test_stream_loop_skips_empty_after_cleaning():
    calls = []

    def synth(t):
        calls.append(t)
        return t.encode()

    played, _ = run_loop([("text", "😀"), ("text", "やあ")], synth)
    assert calls == ["やあ"]
    assert played == ["やあ".encode()]


def test_stream_loop_survives_tts_error():
    def synth(t):
        if t == "一":
            raise TtsError("down")
        return t.encode()

    played, logs = run_loop([("text", "一"), ("text", "二")], synth)
    assert played == ["二".encode()]
    assert any(line.startswith("[エラー]") for line in logs)


class FakeListener:
    def __init__(self, alive=True):
        self.alive = alive
        self.muted = False


def test_toggle_mute_flips_and_logs():
    listener, logs = FakeListener(), []
    toggle = make_toggle_mute(listener, logs.append)
    toggle()
    assert listener.muted is True
    toggle()
    assert listener.muted is False
    assert logs == ["[ミュート中]", "[ミュート解除]"]


def test_toggle_mute_when_listener_dead():
    listener, logs = FakeListener(alive=False), []
    make_toggle_mute(listener, logs.append)()
    assert listener.muted is False
    assert logs == ["[マイクが止まっているので、ミュートは切り替えられません]"]


def test_prepare_stream_reports_voicevox_down():
    def down(request):
        raise httpx.ConnectError("refused")

    vv = Voicevox(httpx.Client(transport=httpx.MockTransport(down)), TTS)
    assert prepare_stream(vv, 14) == ["VOICEVOXが起動していません。VOICEVOXアプリを起動してください。"]


def test_prepare_stream_never_calls_ollama():
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        return httpx.Response(200, json="0.25.0")

    vv = Voicevox(httpx.Client(transport=httpx.MockTransport(handler)), TTS)
    assert prepare_stream(vv, 14) == []
    assert hosts and all(h == "vv.test" for h in hosts)


class FakeClock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def test_stream_loop_logs_each_stage_for_spoken_line():
    clock = FakeClock(10.2)  # 文字になってから 0.2秒 前の文の読み上げを待った

    def synth(t):
        clock.now += 0.6  # 声づくりに 0.6秒
        return t.encode()

    inbox: queue.Queue = queue.Queue()
    inbox.put(("text", "やあ", Heard(arrived_at=10.0, transcribe_sec=0.5)))
    inbox.put(("exit", None))
    logs = []
    stream_loop(inbox, synth, lambda wav: None, logs.append, end_silence_sec=0.7, clock=clock)
    assert logs == ["[待ち 0.7秒 / 文字起こし 0.5秒 / 順番待ち 0.2秒 / 声づくり 0.6秒 → 話し終わりから 2.0秒]"]


def test_stream_loop_logs_only_synthesis_for_typed_line():
    clock = FakeClock(0.0)

    def synth(t):
        clock.now += 0.4
        return t.encode()

    inbox: queue.Queue = queue.Queue()
    inbox.put(("text", "やあ"))
    inbox.put(("exit", None))
    logs = []
    stream_loop(inbox, synth, lambda wav: None, logs.append, clock=clock)
    assert logs == ["[声づくり 0.4秒]"]


def test_timed_transcriber_records_duration():
    clock = FakeClock(0.0)

    class Inner:
        def transcribe(self, audio):
            clock.now += 0.8
            return "こんにちは"

        def warm_up(self):
            pass

    t = TimedTranscriber(Inner(), clock=clock)
    assert t.transcribe(None) == "こんにちは"
    assert abs(t.last_sec - 0.8) < 1e-9
