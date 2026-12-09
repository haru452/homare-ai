"""キーボードで話しかけると、キャラが声で返事するコンソールアプリ。

使い方: .venv/Scripts/python -m vtuber.main [--config config.yaml]
"""

import argparse
import os
import sys
from pathlib import Path

import httpx

from vtuber.assistant import Assistant
from vtuber.brain import Brain, LlmError, build_system_prompt
from vtuber.config import Config, load_config
from vtuber.pipeline import run_turn
from vtuber.player import Player
from vtuber.search import SerperSearch, load_api_key
from vtuber.tts import TtsError, Voicevox
from vtuber.unity_log import default_log_path

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config.yaml"


def check_services(llm_client: httpx.Client, cfg: Config, vv: Voicevox) -> list[str]:
    problems: list[str] = []
    try:
        r = llm_client.get(f"{cfg.llm.host}/api/tags", timeout=5)
        r.raise_for_status()
        names = {m.get("name") for m in r.json().get("models", [])}
        if cfg.llm.model not in names:
            problems.append(
                f"モデル {cfg.llm.model} がありません。ollama pull {cfg.llm.model} を実行してください。"
            )
    except httpx.HTTPError:
        problems.append("Ollamaが起動していません。Ollamaアプリを起動してください。")
    try:
        vv.version()
    except TtsError:
        problems.append("VOICEVOXが起動していません。VOICEVOXアプリを起動してください。")
    return problems


def warm_up(client: httpx.Client, cfg: Config) -> None:
    """モデルを先にVRAMへ載せて、1回目の返事が遅くならないようにする。"""
    client.post(
        f"{cfg.llm.host}/api/chat",
        json={"model": cfg.llm.model, "messages": [], "keep_alive": cfg.llm.keep_alive},
        timeout=300,
    )


def prepare(client: httpx.Client, cfg: Config, vv: Voicevox) -> list[str]:
    """モデルと話者を先に読み込む。失敗したら案内メッセージを返す。"""
    problems: list[str] = []
    try:
        warm_up(client, cfg)
    except httpx.HTTPError:
        problems.append(
            f"Ollamaでモデル {cfg.llm.model} を読み込めませんでした。Ollamaを再起動して、もう一度試してください。"
        )
    try:
        vv.initialize_speaker(cfg.character.speaker_id)
    except TtsError:
        problems.append(
            f"話者ID {cfg.character.speaker_id} を準備できませんでした。config.yaml の speaker_id を確認してください。"
        )
    return problems


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()

    try:
        cfg = load_config(args.config)
    except ValueError as e:
        print(e)
        sys.exit(1)
    name = cfg.character.name
    client = httpx.Client()
    vv = Voicevox(client, cfg.tts)

    problems = check_services(client, cfg, vv)
    if problems:
        for p in problems:
            print(p)
        sys.exit(1)

    print(f"{name}: 準備中...")
    problems = prepare(client, cfg, vv)
    if problems:
        for p in problems:
            print(p)
        sys.exit(1)
    brain = Brain(client, cfg.llm, build_system_prompt(cfg.character))
    player = Player(cfg.audio.output_device)
    api_key = load_api_key(os.environ)
    searcher = SerperSearch(client, api_key) if api_key else None
    if searcher is None:
        print("（検索APIキー未設定: 調べものはできません）")
    log_path = Path(cfg.unity.log_path) if cfg.unity.log_path else default_log_path()
    assistant = Assistant(brain, searcher, log_path, lambda line: print(f"  {line}", flush=True))

    def synthesize(text: str) -> bytes:
        return vv.synthesize(text, cfg.character.speaker_id)

    print(f"{name}: 準備できたよ！（終わるときは exit）")
    try:
        while True:
            user_text = input("> ").strip()
            if not user_text:
                continue
            if user_text == "exit":
                break
            try:
                stats = run_turn(
                    user_text,
                    assistant.respond,
                    synthesize,
                    player.play,
                    on_speak=lambda line: print(f"{name}: {line}", flush=True),
                )
            except LlmError as e:
                print(f"[エラー] {e}")
                continue
            except Exception as e:  # 想定外の失敗でも会話は続ける
                print(f"[予期しないエラー] {type(e).__name__}: {e}")
                continue
            if stats.skipped:
                print(f"[読み上げ失敗: {len(stats.skipped)}文]")
            first = "-" if stats.first_audio_sec is None else f"{stats.first_audio_sec:.1f}秒"
            print(f"[最初の声まで {first} / 全体 {stats.total_sec:.1f}秒]")
    except (KeyboardInterrupt, EOFError):
        print()
    print(f"{name}: またね！")
    try:
        player.play(synthesize("またね！"))
    except Exception:  # 最後のあいさつが鳴らなくても終了はする
        pass


if __name__ == "__main__":
    main()
