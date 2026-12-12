"""faster-whisper で、1発話ぶんの音声を文字にする（日本語。英語を使う設定なら英語も）。"""

import unicodedata

import numpy as np

from vtuber.config import VoiceConfig
from vtuber.cuda_paths import add_nvidia_dll_dirs

# 無音や雑音のときに Whisper が出しがちな決まり文句（動画の字幕で学習したため）
NOISE_PHRASES = ("ご視聴ありがとうございました", "チャンネル登録")
# 英語のときに出がちな決まり文句（「thank you」だけは普通の言葉なので入れない）
NOISE_PHRASES_EN = ("thanks for watching", "thank you for watching", "subtitles by", "amara.org")
# 音楽のとき Whisper は ♪ を付けて歌詞を書く
MUSIC_MARKS = ("♪", "♫", "♬", "🎵", "🎶")
# Whisper 自身が「人の声ではなさそう」と見るときの目安（Whisper の既定値と同じ）
NO_SPEECH_PROB = 0.6
LOW_LOGPROB = -1.0


def is_noise_text(text: str) -> bool:
    stripped = text.strip()
    if not any(unicodedata.category(ch)[0] in "LN" for ch in stripped):
        return True  # 文字も数字も無い（空・記号だけ）
    lowered = stripped.lower()
    return any(p in stripped for p in NOISE_PHRASES + MUSIC_MARKS) or any(p in lowered for p in NOISE_PHRASES_EN)


def is_unsure_segment(seg) -> bool:
    """人の声ではなさそうで、聞き取りにも自信が無い区間（音楽や物音）。"""
    return (getattr(seg, "no_speech_prob", 0.0) > NO_SPEECH_PROB
            and getattr(seg, "avg_logprob", 0.0) < LOW_LOGPROB)


def pick_language(info) -> str:
    """Whisper が見積もった言語の確率から、日本語と英語のどちらかを選ぶ（ほかの言語には迷わせない）。"""
    probs = dict(getattr(info, "all_language_probs", None) or [])
    if not probs:
        return "en" if getattr(info, "language", "ja") == "en" else "ja"
    return "en" if probs.get("en", 0.0) > probs.get("ja", 0.0) else "ja"


class Transcriber:
    def __init__(self, model, english: bool = False):
        self.model = model
        self.english = english  # True なら、日本語か英語かを声から見分ける

    def _segments(self, audio: np.ndarray):
        if not self.english:
            segments, _ = self.model.transcribe(audio, language="ja", beam_size=1, vad_filter=False)
            return segments
        # 言語を決めずに呼ぶと Whisper が見積もる。文字にするのは segments を読むときなので、
        # 選び直してもむだな計算はしない
        segments, info = self.model.transcribe(audio, language=None, beam_size=1, vad_filter=False)
        lang = pick_language(info)
        if getattr(info, "language", None) == lang:
            return segments
        segments, _ = self.model.transcribe(audio, language=lang, beam_size=1, vad_filter=False)
        return segments

    def transcribe(self, audio: np.ndarray) -> str | None:
        text = "".join(s.text for s in self._segments(audio) if not is_unsure_segment(s)).strip()
        return None if is_noise_text(text) else text

    def warm_up(self) -> None:
        """初回だけGPU向けの準備に時間がかかるので、起動時に一度済ませておく。"""
        self.transcribe(np.zeros(16000, np.float32))


def load_transcriber(cfg: VoiceConfig, english: bool = False) -> Transcriber:
    add_nvidia_dll_dirs()
    from faster_whisper import WhisperModel

    return Transcriber(WhisperModel(cfg.stt_model, device="cuda", compute_type=cfg.compute_type), english=english)
