"""Ollama とやりとりして、キャラの返事を1文ずつ取り出す。"""

import json
from collections.abc import Iterator

import httpx

from vtuber.config import CharacterConfig, LlmConfig
from vtuber.text import split_sentences

RULES = (
    "返事は1〜3文の短い話し言葉にする。"
    "絵文字・顔文字・記号・箇条書き・Markdownは使わない。"
    "自分の名前は{name}。"
)


class LlmError(Exception):
    pass


def build_system_prompt(character: CharacterConfig) -> str:
    return character.persona.strip() + "\n\n" + RULES.format(name=character.name)


class Brain:
    def __init__(self, client: httpx.Client, cfg: LlmConfig, system_prompt: str):
        self.client = client
        self.cfg = cfg
        self.system_prompt = system_prompt
        self.history: list[dict] = []

    def stream_reply(self, user_text: str) -> Iterator[str]:
        user_msg = {"role": "user", "content": user_text}
        body = {
            "model": self.cfg.model,
            "messages": [{"role": "system", "content": self.system_prompt}, *self.history, user_msg],
            "stream": True,
            "keep_alive": self.cfg.keep_alive,
            "options": {"num_predict": self.cfg.num_predict},
        }
        full = ""
        buffer = ""
        try:
            with self.client.stream("POST", f"{self.cfg.host}/api/chat", json=body, timeout=120) as resp:
                if resp.status_code >= 400:
                    resp.read()
                    raise LlmError(f"Ollama がエラーを返しました（{resp.status_code}）: {_error_text(resp)}")
                for line in resp.iter_lines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except ValueError as e:
                        raise LlmError(f"Ollama の返事を読めませんでした: {line[:80]}") from e
                    if "error" in data:
                        raise LlmError(f"Ollama のエラー: {data['error']}")
                    chunk = data.get("message", {}).get("content", "")
                    full += chunk
                    buffer += chunk
                    sentences, buffer = split_sentences(buffer)
                    yield from sentences
        except httpx.HTTPError as e:
            raise LlmError(f"Ollama に接続できません: {e}") from e

        rest = buffer.strip()
        if rest:
            yield rest
        self.history += [user_msg, {"role": "assistant", "content": full.strip()}]
        self.history = self.history[-self.cfg.max_history_turns * 2 :]


def _error_text(resp: httpx.Response) -> str:
    try:
        return str(resp.json().get("error", resp.text))
    except ValueError:
        return resp.text
