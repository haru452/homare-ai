"""faster-whisper で、1発話ぶんの音声を日本語の文字にする。"""

import unicodedata

import numpy as np

from vtuber.config import VoiceConfig
from vtuber.cuda_paths import add_nvidia_dll_dirs

# 無音や雑音のときに Whisper が出しがちな決まり文句（動画の字幕で学習したため）
NOISE_PHRASES = ("ご視聴ありがとうございました", "チャンネル登録")
# 音楽のとき Whisper は ♪ を付けて歌詞を書く
MUSIC_MARKS = ("♪", "♫", "♬", "🎵", "🎶")
# Whisper 自身が「人の声ではなさそう」と見るときの目安（Whisper の既定値と同じ）
NO_SPEECH_PROB = 0.6
LOW_LOGPROB = -1.0


def is_noise_text(text: str) -> bool:
    stripped = text.strip()
    if not any(unicodedata.category(ch)[0] in "LN" for ch in stripped):
        return True  # 文字も数字も無い（空・記号だけ）
    return any(p in stripped for p in NOISE_PHRASES + MUSIC_MARKS)


def is_unsure_segment(seg) -> bool:
    """人の声ではなさそうで、聞き取りにも自信が無い区間（音楽や物音）。"""
    return (getattr(seg, "no_speech_prob", 0.0) > NO_SPEECH_PROB
            and getattr(seg, "avg_logprob", 0.0) < LOW_LOGPROB)


class Transcriber:
    def __init__(self, model):
        self.model = model

    def transcribe(self, audio: np.ndarray) -> str | None:
        segments, _ = self.model.transcribe(audio, language="ja", beam_size=1, vad_filter=False)
        text = "".join(s.text for s in segments if not is_unsure_segment(s)).strip()
        return None if is_noise_text(text) else text

    def warm_up(self) -> None:
        """初回だけGPU向けの準備に時間がかかるので、起動時に一度済ませておく。"""
        self.transcribe(np.zeros(16000, np.float32))


def load_transcriber(cfg: VoiceConfig) -> Transcriber:
    add_nvidia_dll_dirs()
    from faster_whisper import WhisperModel

    return Transcriber(WhisperModel(cfg.stt_model, device="cuda", compute_type=cfg.compute_type))
