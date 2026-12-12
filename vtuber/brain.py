"""Ollama とやりとりして、キャラの返事を1文ずつ取り出す。"""

import base64
import json
from collections.abc import Callable, Iterator

import httpx

from vtuber.config import CharacterConfig, LlmConfig
from vtuber.emotion import take_emotion_tag
from vtuber.router import SEARCH_WORDS
from vtuber.text import fill_placeholders, split_sentences

RULES = (
    "返事は1〜3文の短い話し言葉にする。"
    "絵文字・顔文字・記号・箇条書き・Markdownは使わない。"
    "あなたの名前は{name}。話している相手はユーザーで、{name}ではない。"
    "ユーザーのことは「{user}」と呼び、ユーザーを{name}と呼ばない。"
    "自分のことは「わたし」と言い、自分を名前で呼ばない（どちらの話か分からなくなるため）。"
    "年号・数字・固有名詞など自信のない事実は推測で答えない。"
    "そのときは、話題の言葉をそのまま入れて「分からないな。『RTX 5080 の性能 調べて』って言ってくれたら調べるよ」のように伝える。"
    "「〇〇」「XX」のような伏せ字は使わず、必ず具体的な言葉で言う。"
    "「自分で調べてみてね」のように、ユーザーに調べるよう勧めない。"
    "あなたが調べられるのはユーザーが「調べて」と頼んだときだけなので、"
    "自分から「調べるね」「調べ直すね」とは言わない。"
    "返事の先頭には、そのときの気持ちを [joy] [angry] [sorrow] [fun] [surprised] [neutral] のどれか1つで付ける。"
    "途中で気持ちが変わったら、その文の先頭にも印を付ける。"
    "（例: [surprised]えっ、もう終わったの？[joy]すごいじゃん！）"
)


# 英語モード（--lang en）のときだけ足す。画面やエラーの指示文は日本語なので、英語で返すよう念を押す
ENGLISH_RULES = (
    "\n\n今は英語モード。ユーザーとは英語で話し、返事は必ず英語の話し言葉にする（あいだに挟まる指示が日本語でも）。"
    "英語のときの名前は {english_name}、自分のことは I と言う。"
    "調べてほしそうなときは「Say 'look up RTX 5080 performance' and I'll search it.」のように、"
    "look up を使った言い方を伝える。"
    "英語の返事にも、先頭に気持ちの印を同じように付ける。"
)


QUERY_SYSTEM = "ユーザーの依頼から、Web検索に使う検索語を1行だけ出力する。説明や記号は付けない。"
QUERY_HISTORY_MESSAGES = 6
QUERY_NUM_PREDICT = 40


class LlmError(Exception):
    pass


def build_system_prompt(character: CharacterConfig, english_name: str | None = None) -> str:
    """english_name を渡すと英語モード: 返事を英語にするルールを足す。"""
    user = character.user_name or "きみ"
    prompt = character.persona.strip() + "\n\n" + RULES.format(name=character.name, user=user)
    if english_name:
        prompt += ENGLISH_RULES.format(english_name=english_name)
    return prompt


class Brain:
    def __init__(self, client: httpx.Client, cfg: LlmConfig, system_prompt: str):
        self.client = client
        self.cfg = cfg
        self.system_prompt = system_prompt
        self.history: list[dict] = []
        self.on_emotion: Callable[[str], None] = lambda e: None
        self._aside_markers: set[str] = set()  # 自分から話しかけたときの「きっかけ」の文

    def stream_reply(
        self,
        user_text: str,
        context: str | None = None,
        images: list[bytes] | None = None,
        remember: bool = True,
    ) -> Iterator[str]:
        """context・images があればLLMにはそれを送り、履歴には user_text だけを残す。"""
        user_msg = {"role": "user", "content": user_text}
        sent_msg: dict = {"role": "user", "content": context or user_text}
        if images:
            sent_msg["images"] = [base64.b64encode(img).decode("ascii") for img in images]
        body = {
            "model": self.cfg.model,
            "messages": [{"role": "system", "content": self.system_prompt}, *self.history, sent_msg],
            "stream": True,
            "keep_alive": self.cfg.keep_alive,
            "options": {"num_predict": self.cfg.num_predict},
        }
        full = ""
        buffer = ""
        tag_done = False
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
                    buffer += chunk
                    if tag_done:
                        full += chunk
                    else:
                        emotion, buffer, tag_done = take_emotion_tag(buffer)
                        if not tag_done:
                            continue
                        self.on_emotion(emotion or "neutral")
                        full = buffer  # 印を除いた、ここまでの本文
                    sentences, buffer = split_sentences(buffer)
                    yield from (fill_placeholders(s) for s in sentences)
        except httpx.HTTPError as e:
            raise LlmError(f"Ollama に接続できません: {e}") from e

        if not tag_done:  # 返事が短すぎて判定できなかった
            emotion, buffer, _ = take_emotion_tag(buffer)
            self.on_emotion(emotion or "neutral")
            full = buffer
        rest = buffer.strip()
        if rest:
            yield fill_placeholders(rest)
        if remember:
            self.remember(user_text, fill_placeholders(full.strip()))  # 伏せ字を履歴に残すと、まねして繰り返すので

    def settle_interrupted(self, user_text: str, spoken: str) -> None:
        """さえぎられたターンの履歴を「実際に話し終えた分」にそろえる。

        返事の生成が先に終わっていると、聞かれていない全文が履歴に入っているので置き換える。
        """
        last = self.history[-2:]
        if len(last) == 2 and last[0] == {"role": "user", "content": user_text} and last[1]["role"] == "assistant":
            last[1]["content"] = spoken
        else:
            self.remember(user_text, spoken)

    def remember_aside(self, marker: str, reply_text: str) -> None:
        """自分から話しかけた内容を覚える。最新の1つだけ残し、本当の会話を押し出さない。

        画面から読んだ内容を含むので、検索語づくりには使わない（make_search_query で除く）。
        """
        self._aside_markers.add(marker)
        kept: list[dict] = []
        skip_next = False
        for m in self.history:
            if skip_next:
                skip_next = False
                if m["role"] == "assistant":
                    continue
            if m["role"] == "user" and m["content"] == marker:
                skip_next = True
                continue
            kept.append(m)
        self.history = kept
        self.remember(marker, reply_text)

    def remember(self, user_text: str, reply_text: str) -> None:
        self.history += [{"role": "user", "content": user_text}, {"role": "assistant", "content": reply_text}]
        self.history = self.history[-self.cfg.max_history_turns * 2 :]


    def make_search_query(self, request: str, extra: str | None = None) -> str:
        lines = []
        skip_next = False
        for m in self.history[-QUERY_HISTORY_MESSAGES:]:
            if skip_next:  # 自分から画面について話した内容は、外の検索に送らない
                skip_next = False
                if m["role"] == "assistant":
                    continue
            if m["role"] == "user" and m["content"] in self._aside_markers:
                skip_next = True
                continue
            who = "ユーザー" if m["role"] == "user" else "キャラ"
            lines.append(f"{who}: {m['content']}")
        if extra:
            lines.append(f"直前のエラー: {extra}")
        lines.append(f"依頼: {request}")
        body = {
            "model": self.cfg.model,
            "messages": [
                {"role": "system", "content": QUERY_SYSTEM},
                {"role": "user", "content": "\n".join(lines)},
            ],
            "stream": False,
            "keep_alive": self.cfg.keep_alive,
            "options": {"num_predict": QUERY_NUM_PREDICT},
        }
        try:
            r = self.client.post(f"{self.cfg.host}/api/chat", json=body, timeout=60)
            r.raise_for_status()
            data = r.json()
            content = data["message"]["content"] if isinstance(data, dict) else None
            if not isinstance(content, str):
                raise ValueError("予期しない応答の形です")
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            raise LlmError(f"検索語を作れませんでした: {e}") from e
        first = content.strip().splitlines()[0] if content.strip() else ""
        query = first.strip().strip("「」\"'").strip()
        if query:
            return query
        for w in SEARCH_WORDS:
            request = request.replace(w, "")
        return request.strip()


def _error_text(resp: httpx.Response) -> str:
    try:
        return str(resp.json().get("error", resp.text))
    except ValueError:
        return resp.text
