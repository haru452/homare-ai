"""英語の声: Kokoro（kokoro-onnx）で、このPCのCPUだけで英語の文を音声（WAV）にする。

モデルのファイルを置く: .venv/Scripts/python -m vtuber.kokoro_voice
"""

import io
import sys
import urllib.request
import wave
from pathlib import Path

import numpy as np

from vtuber.config import EnglishConfig
from vtuber.tts import TtsError

RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL_FILE = "kokoro-v1.0.int8.onnx"  # 約90MB。CPUで十分速い
VOICES_FILE = "voices-v1.0.bin"  # 約30MB（全話者の声）
SETUP_HINT = (
    "英語の声を使うには、次の2つを実行してください:\n"
    "  .venv/Scripts/python -m pip install -e .\n"
    "  .venv/Scripts/python -m vtuber.kokoro_voice"
)


def to_wav(samples: np.ndarray, rate: int) -> bytes:
    """-1〜1 の float を 16bit の WAV にする（VOICEVOX の音と同じ形で再生できるように）。"""
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


class KokoroVoice:
    def __init__(self, engine, cfg: EnglishConfig):
        self.engine = engine
        self.cfg = cfg

    def synthesize(self, text: str) -> bytes:
        try:
            samples, rate = self.engine.create(text, voice=self.cfg.voice, speed=self.cfg.speed, lang="en-us")
        except Exception as e:
            raise TtsError(f"英語の声を作れませんでした: {e}") from e
        return to_wav(samples, rate)

    def warm_up(self) -> None:
        self.synthesize("Hi.")


def load_kokoro(cfg: EnglishConfig) -> tuple[KokoroVoice | None, str | None]:
    """英語の声を用意する。用意できなければ (None, 理由と直し方) を返し、日本語だけで続けられるようにする。"""
    model_dir = Path(cfg.model_dir)
    model, voices = model_dir / MODEL_FILE, model_dir / VOICES_FILE
    try:
        from kokoro_onnx import Kokoro
    except ImportError:
        return None, f"英語の声の部品（kokoro-onnx）がありません。\n{SETUP_HINT}"
    if not model.exists() or not voices.exists():
        return None, f"英語の声のモデルが {model_dir} にありません。\n{SETUP_HINT}"
    try:
        voice = KokoroVoice(Kokoro(str(model), str(voices)), cfg)
        voice.warm_up()
    except Exception as e:
        return None, f"英語の声を準備できませんでした: {e}"
    return voice, None


def download(model_dir: Path, fetch=urllib.request.urlretrieve) -> list[Path]:
    """Kokoro のモデルを model_dir に置く。もうあるファイルは取り直さない。"""
    model_dir.mkdir(parents=True, exist_ok=True)
    saved = []
    for name in (MODEL_FILE, VOICES_FILE):
        path = model_dir / name
        if path.exists():
            continue
        part = path.with_suffix(path.suffix + ".part")  # 途中で止まっても壊れたファイルを残さない
        print(f"{name} をダウンロード中…")
        fetch(RELEASE + name, part)
        part.replace(path)
        saved.append(path)
    return saved


def main() -> None:
    from vtuber.config import load_config
    from vtuber.main import DEFAULT_CONFIG

    model_dir = Path(load_config(DEFAULT_CONFIG).english.model_dir)
    try:
        download(model_dir)
    except OSError as e:
        print(f"ダウンロードできませんでした: {e}")
        sys.exit(1)
    print(f"英語の声の準備ができました（{model_dir}）")


if __name__ == "__main__":
    main()
