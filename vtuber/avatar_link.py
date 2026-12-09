"""デスクトップのアバター（avatar/ の Electron アプリ）を起動し、命令を送る。

命令は標準入力に JSON を1行ずつ書く。口の値は音声の処理スレッドから何度も来るので、
最新の値だけを覚えておき、書き込みスレッドが約30回/秒で送る（呼び出し側を待たせない）。
"""

import json
import subprocess
import threading
from collections import deque
from pathlib import Path

from vtuber.config import AvatarConfig

SEND_INTERVAL = 0.033


class AvatarLink:
    def __init__(self, proc):
        self.proc = proc
        self._lock = threading.Lock()
        self._commands: deque[dict] = deque()
        self._mouth: float | None = None
        self._sent_mouth: float | None = None
        self._closed = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def set_mouth(self, value: float) -> None:
        with self._lock:
            self._mouth = round(value, 3)

    def set_emotion(self, emotion: str) -> None:
        self._push({"emotion": emotion})

    def set_visible(self, visible: bool) -> None:
        self._push({"visible": visible})

    def close(self) -> None:
        self._closed.set()
        self._thread.join(timeout=1)
        try:
            self.proc.stdin.close()  # Electron 側は標準入力が閉じたら終了する
        except OSError:
            pass

    def _push(self, command: dict) -> None:
        with self._lock:
            self._commands.append(command)

    def _run(self) -> None:
        while True:
            closing = self._closed.wait(SEND_INTERVAL)
            with self._lock:
                batch = list(self._commands)
                self._commands.clear()
                if self._mouth is not None and self._mouth != self._sent_mouth:
                    batch.append({"mouth": self._mouth})
                    self._sent_mouth = self._mouth
            for command in batch:
                self._write(command)
            if closing:
                return

    def _write(self, command: dict) -> None:
        try:
            self.proc.stdin.write(json.dumps(command) + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError):  # アバターが落ちていても会話は続ける
            pass


def start_avatar(
    cfg: AvatarConfig, avatar_dir: Path, popen=subprocess.Popen
) -> tuple[AvatarLink | None, str | None]:
    if not cfg.enabled:
        return None, None
    if not cfg.vrm_path or not Path(cfg.vrm_path).is_file():
        return None, f"VRMファイルが見つかりません: {cfg.vrm_path}"
    exe = avatar_dir / "node_modules" / "electron" / "dist" / "electron.exe"
    if not exe.is_file():
        return None, (
            "アバターの準備ができていません。avatar フォルダで "
            "npm install と node node_modules/electron/install.js を実行してください"
        )
    try:
        proc = popen(
            [str(exe), str(avatar_dir), "--vrm", cfg.vrm_path, "--width", str(cfg.width), "--height", str(cfg.height)],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
        )
    except OSError as e:
        return None, f"アバターを起動できませんでした: {e}"
    return AvatarLink(proc), None
