"""WAV のバイト列をスピーカー（ヘッドホン）で再生する。"""

import io
import wave

import numpy as np


def decode_wav(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data), "rb") as w:
        rate = w.getframerate()
        channels = w.getnchannels()
        frames = w.readframes(w.getnframes())
    samples = np.frombuffer(frames, dtype=np.int16)
    if channels > 1:
        samples = samples.reshape(-1, channels)
    return samples, rate


class Player:
    def __init__(self, device: str | None):
        self.device = device

    def play(self, wav: bytes) -> None:
        import sounddevice as sd  # 音声デバイスが無い環境でもテストを動かすため遅延 import

        samples, rate = decode_wav(wav)
        sd.play(samples, rate, device=self.device)
        sd.wait()

    def stop(self) -> None:
        """別スレッドから呼ぶと、再生中の play() がすぐ戻る。"""
        import sounddevice as sd

        sd.stop()
