"""VADの確率から「話し始め」と「1発話ぶんの音声」を切り出す。"""

import math
from collections import deque
from dataclasses import dataclass

import numpy as np

FRAME_MS = 32  # 16kHz で 512 サンプル


@dataclass
class SpeechStarted:
    pass


@dataclass
class Utterance:
    audio: np.ndarray
    end_silence_ms: int = 0  # 区切るまでに黙っていた長さ（反応の遅さの内訳を出すため）


def _frames(ms: int) -> int:
    return max(1, math.ceil(ms / FRAME_MS))


class Segmenter:
    def __init__(
        self,
        min_speech_ms: int,
        end_silence_ms: int,
        max_utterance_ms: int = 30_000,
        threshold: float = 0.5,
        preroll_ms: int = 300,
        soft_max_ms: int | None = None,
        soft_silence_ms: int = 250,
    ):
        """soft_max_ms を超えてしゃべり続けたら、soft_silence_ms の短い間（息つぎ）でも区切る。None なら区切らない。"""
        self.min_frames = _frames(min_speech_ms)
        self.end_frames = _frames(end_silence_ms)
        self.max_frames = _frames(max_utterance_ms)
        self.soft_max_frames = _frames(soft_max_ms) if soft_max_ms else None
        self.soft_end_frames = _frames(soft_silence_ms)
        self.threshold = threshold
        self.pending: deque[np.ndarray] = deque(maxlen=_frames(preroll_ms) + self.min_frames)
        self.reset()

    def reset(self) -> None:
        self.pending.clear()
        self.speech_run = 0
        self.silence_run = 0
        self.recording: list[np.ndarray] | None = None

    def feed(self, frame: np.ndarray, prob: float) -> list[SpeechStarted | Utterance]:
        is_speech = prob >= self.threshold
        if self.recording is None:
            self.pending.append(frame)
            self.speech_run = self.speech_run + 1 if is_speech else 0
            if self.speech_run >= self.min_frames:
                self.recording = list(self.pending)
                self.pending.clear()
                self.silence_run = 0
                return [SpeechStarted()]
            return []

        self.recording.append(frame)
        self.silence_run = 0 if is_speech else self.silence_run + 1
        soft_cut = (
            self.soft_max_frames is not None
            and len(self.recording) >= self.soft_max_frames
            and self.silence_run >= self.soft_end_frames
        )
        if soft_cut or self.silence_run >= self.end_frames or len(self.recording) >= self.max_frames:
            audio = np.concatenate(self.recording)
            waited = self.silence_run * FRAME_MS
            self.reset()
            return [Utterance(audio, waited)]
        return []
