"""WAV のバイト列をヘッドホンで再生する。"""

import io
import threading
import time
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


LEVEL_GAIN = 4.0  # 声のRMSはだいたい0.05〜0.25なので、0〜1に広げる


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
        on_level: Callable[[float], None] = lambda v: None,
    ):
        self.device = device
        self.on_underflow = on_underflow
        self.stream_factory = stream_factory
        self.on_level = on_level  # 口パク用。音声の処理スレッドから呼ばれるので、すぐ戻ること
        self._lock = threading.Lock()
        self._stream = None
        self._playing = 0  # 今いくつ再生中か
        self._ended_at = float("-inf")  # 最後に再生が終わった時刻（time.monotonic）
        self.clock = time.monotonic

    def speaking(self, tail_sec: float = 0.0) -> bool:
        """再生中か、終わってから tail_sec 秒以内なら True（自分の声をマイクが拾わないように使う）。"""
        with self._lock:
            return self._playing > 0 or self.clock() - self._ended_at < tail_sec

    def play(self, wav: bytes) -> None:
        with self._lock:
            self._playing += 1
        try:
            self._play(wav)
        finally:
            with self._lock:
                self._playing -= 1
                self._ended_at = self.clock()

    def _play(self, wav: bytes) -> None:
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
            if len(chunk):
                rms = float(np.sqrt(np.mean(chunk * chunk)))
                self.on_level(min(1.0, rms * LEVEL_GAIN))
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
        self.on_level(0.0)  # 話し終わったら口を閉じる
        if underflows:
            self.on_underflow(underflows)

    def stop(self) -> None:
        """別スレッドから呼ぶと、再生中の play() がすぐ戻る。"""
        with self._lock:
            if self._stream is not None:
                self._stream.abort()
