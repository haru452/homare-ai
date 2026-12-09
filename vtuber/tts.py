"""VOICEVOX エンジンで文を音声（WAV）にする。"""

import httpx

from vtuber.config import TtsConfig


class TtsError(Exception):
    pass


class Voicevox:
    def __init__(self, client: httpx.Client, cfg: TtsConfig):
        self.client = client
        self.cfg = cfg

    def synthesize(self, text: str, speaker_id: int) -> bytes:
        try:
            q = self.client.post(
                f"{self.cfg.host}/audio_query",
                params={"text": text, "speaker": speaker_id},
                timeout=30,
            )
            q.raise_for_status()
            query = q.json()
            query["speedScale"] = self.cfg.speed_scale
            s = self.client.post(
                f"{self.cfg.host}/synthesis",
                params={"speaker": speaker_id},
                json=query,
                timeout=60,
            )
            s.raise_for_status()
            return s.content
        except (httpx.HTTPError, ValueError) as e:
            raise TtsError(f"VOICEVOX で音声を作れませんでした: {e}") from e

    def initialize_speaker(self, speaker_id: int) -> None:
        """話者の音声モデルを先に読み込んで、最初の読み上げが遅くならないようにする。"""
        try:
            r = self.client.post(
                f"{self.cfg.host}/initialize_speaker",
                params={"speaker": speaker_id, "skip_reinit": "true"},
                timeout=120,
            )
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise TtsError(f"VOICEVOX の話者を準備できません: {e}") from e

    def version(self) -> str:
        try:
            r = self.client.get(f"{self.cfg.host}/version", timeout=5)
            r.raise_for_status()
            return str(r.json())
        except httpx.HTTPError as e:
            raise TtsError(f"VOICEVOX に接続できません: {e}") from e
