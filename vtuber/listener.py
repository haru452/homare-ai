"""マイクの音を聞き続け、話し始めと、話し終えた文を知らせる。"""

from collections.abc import Callable, Iterable, Iterator

import numpy as np

from vtuber.segmenter import Segmenter, SpeechStarted, Utterance
from vtuber.vad import FRAME_SAMPLES, SAMPLE_RATE


class Listener:
    def __init__(
        self,
        frames: Iterable[np.ndarray],
        vad_prob: Callable[[np.ndarray], float],
        segmenter: Segmenter,
        transcribe: Callable[[np.ndarray], str | None],
        on_speech_start: Callable[[], None],
        on_text: Callable[[str], None],
        on_error: Callable[[Exception], None] = lambda e: None,
        deaf: Callable[[], bool] = lambda: False,
    ):
        """deaf が True を返す間（ほまれが話している間など）は、マイクの音を聞き流す。"""
        self.frames = frames
        self.vad_prob = vad_prob
        self.segmenter = segmenter
        self.transcribe = transcribe
        self.on_speech_start = on_speech_start
        self.on_text = on_text
        self.on_error = on_error
        self.deaf = deaf
        self._muted = False
        self.alive = True
        self.last_end_silence_ms = 0  # 直前の発話で、話し終わりと判断するまで黙っていた長さ

    @property
    def muted(self) -> bool:
        return self._muted

    @muted.setter
    def muted(self, value: bool) -> None:
        # ホットキーのスレッドから呼ばれるので、旗を立てるだけにする。
        # 途中まで録った音声の破棄は、聞き取りスレッド側（run）で行う。
        self._muted = value

    def run(self) -> None:
        was_muted = False
        try:
            for frame in self.frames:
                if self._muted or self.deaf():
                    if not was_muted:
                        self.segmenter.reset()  # ミュート前の話しかけ途中の音声は捨てる
                        was_muted = True
                    continue
                was_muted = False
                for event in self.segmenter.feed(frame, self.vad_prob(frame)):
                    if isinstance(event, SpeechStarted):
                        self.on_speech_start()
                    elif isinstance(event, Utterance):
                        self.last_end_silence_ms = event.end_silence_ms
                        self._handle_utterance(event.audio)
        except Exception as e:  # マイクが抜けた等。黙って止まらず知らせる
            self.alive = False
            self.on_error(e)

    def _handle_utterance(self, audio: np.ndarray) -> None:
        try:
            text = self.transcribe(audio)
        except Exception as e:  # 1回の文字起こし失敗（GPUメモリ不足など）では止まらない
            self.on_error(e)
            return
        if text:
            self.on_text(text)


def mic_frames(device: str | None = None) -> Iterator[np.ndarray]:
    """既定のマイク（または device）から 32ms ずつ音を取り出す。最初の next() でマイクを開く。"""
    import sounddevice as sd

    with sd.InputStream(
        samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=FRAME_SAMPLES, device=device
    ) as stream:
        while True:
            data, _overflowed = stream.read(FRAME_SAMPLES)
            yield data[:, 0].copy()
