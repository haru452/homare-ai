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
    ):
        self.frames = frames
        self.vad_prob = vad_prob
        self.segmenter = segmenter
        self.transcribe = transcribe
        self.on_speech_start = on_speech_start
        self.on_text = on_text
        self._muted = False

    @property
    def muted(self) -> bool:
        return self._muted

    @muted.setter
    def muted(self, value: bool) -> None:
        if value and not self._muted:
            self.segmenter.reset()  # ミュート前の話しかけ途中の音声は捨てる
        self._muted = value

    def run(self) -> None:
        for frame in self.frames:
            if self._muted:
                continue
            for event in self.segmenter.feed(frame, self.vad_prob(frame)):
                if isinstance(event, SpeechStarted):
                    self.on_speech_start()
                elif isinstance(event, Utterance):
                    text = self.transcribe(event.audio)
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
