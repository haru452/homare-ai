import io
import sys
import wave

import numpy as np
import pytest

from vtuber import kokoro_voice
from vtuber.config import DEFAULT_ENGLISH, EnglishConfig
from vtuber.kokoro_voice import MODEL_FILE, VOICES_FILE, KokoroVoice, download, load_kokoro, to_wav
from vtuber.tts import TtsError


def test_to_wav_is_16bit_mono_at_the_given_rate():
    data = to_wav(np.array([0.0, 0.5, -1.5], np.float32), 24000)
    with wave.open(io.BytesIO(data)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (1, 2, 24000, 3)
        frames = np.frombuffer(w.readframes(3), "<i2")
    assert frames[0] == 0 and frames[2] == -32767  # はみ出した音は切りそろえる


class FakeEngine:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def create(self, text, voice, speed, lang):
        self.calls.append((text, voice, speed, lang))
        if self.fail:
            raise RuntimeError("boom")
        return np.zeros(240, np.float32), 24000


def test_synthesize_uses_configured_voice_and_english():
    engine = FakeEngine()
    cfg = EnglishConfig(enabled=True, name="Homare", voice="af_bella", speed=1.2, model_dir="x")
    wav = KokoroVoice(engine, cfg).synthesize("Hello there.")
    assert engine.calls == [("Hello there.", "af_bella", 1.2, "en-us")]
    assert wav.startswith(b"RIFF")


def test_synthesize_failure_becomes_tts_error():
    with pytest.raises(TtsError):
        KokoroVoice(FakeEngine(fail=True), DEFAULT_ENGLISH).synthesize("Hi.")


def test_load_without_package_explains_setup(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "kokoro_onnx", None)  # import が失敗する
    voice, reason = load_kokoro(EnglishConfig(True, "Homare", "af_heart", 1.0, str(tmp_path)))
    assert voice is None and "pip install" in reason


def test_load_without_model_files_explains_setup(monkeypatch, tmp_path):
    fake = type(sys)("kokoro_onnx")
    fake.Kokoro = lambda m, v: FakeEngine()
    monkeypatch.setitem(sys.modules, "kokoro_onnx", fake)
    voice, reason = load_kokoro(EnglishConfig(True, "Homare", "af_heart", 1.0, str(tmp_path)))
    assert voice is None and "vtuber.kokoro_voice" in reason


def test_load_with_files_warms_up(monkeypatch, tmp_path):
    engine = FakeEngine()
    fake = type(sys)("kokoro_onnx")
    fake.Kokoro = lambda m, v: engine
    monkeypatch.setitem(sys.modules, "kokoro_onnx", fake)
    (tmp_path / MODEL_FILE).write_bytes(b"m")
    (tmp_path / VOICES_FILE).write_bytes(b"v")
    voice, reason = load_kokoro(EnglishConfig(True, "Homare", "af_heart", 1.0, str(tmp_path)))
    assert reason is None and voice is not None and len(engine.calls) == 1


def test_download_fetches_missing_files_only(tmp_path):
    (tmp_path / VOICES_FILE).write_bytes(b"already")
    got = []

    def fetch(url, dest):
        got.append(url)
        dest.write_bytes(b"data")

    saved = download(tmp_path, fetch=fetch)
    assert got == [kokoro_voice.RELEASE + MODEL_FILE]
    assert saved == [tmp_path / MODEL_FILE] and (tmp_path / MODEL_FILE).read_bytes() == b"data"
    assert not list(tmp_path.glob("*.part"))
