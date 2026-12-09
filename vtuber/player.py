"""WAV のバイト列をヘッドホンで再生する。"""

import io
import threading
import wave
from collections.abc import Callable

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


def _default_stream(**kwargs):
    import sounddevice as sd  # 音声デバイスが無い環境でもテストを動かすため遅延 import

    return sd.OutputStream(**kwargs)


def _callback_stop() -> Exception:
    try:
        import sounddevice as sd

        return sd.CallbackStop()
    except ImportError:  # pragma: no cover
        return StopIteration()


class Player:
    """1文ずつ再生する。PC側で音の送り出しが間に合わなかった回数（アンダーフロー）を報告する。

    声が途切れたとき、報告があればPC側、無ければBluetoothなど外側が原因と切り分けられる。
    """

    def __init__(
        self,
        device: str | None,
        on_underflow: Callable[[int], None] = lambda n: None,
        stream_factory: Callable = _default_stream,
    ):
        self.device = device
        self.on_underflow = on_underflow
        self.stream_factory = stream_factory
        self._lock = threading.Lock()
        self._stream = None

    def play(self, wav: bytes) -> None:
        samples, rate = decode_wav(wav)
        audio = samples.reshape(len(samples), -1)[:, :1].astype(np.float32) / 32768
        pos = 0
        underflows = 0
        done = threading.Event()

        def callback(out, frames, _time, status):
            nonlocal pos, underflows
            if status.output_underflow:
                underflows += 1
            chunk = audio[pos : pos + frames]
            out[: len(chunk)] = chunk
            out[len(chunk) :] = 0
            pos += frames
            if pos >= len(audio):
                raise _callback_stop()

        stream = self.stream_factory(
            samplerate=rate,
            channels=1,
            dtype="float32",
            callback=callback,
            finished_callback=done.set,
            device=self.device,
        )
        with stream:
            with self._lock:
                self._stream = stream
            done.wait()
            with self._lock:
                self._stream = None
        if underflows:
            self.on_underflow(underflows)

    def stop(self) -> None:
        """別スレッドから呼ぶと、再生中の play() がすぐ戻る。"""
        with self._lock:
            if self._stream is not None:
                self._stream.abort()
