"""デスクトップのアバター（avatar/ の Electron アプリ）を起動し、命令を送る。

命令は 127.0.0.1 の TCP 接続に JSON を1行ずつ書く（Windows の Electron は標準入力を読めないため）。口の値は音声の処理スレッドから何度も来るので、
最新の値だけを覚えておき、書き込みスレッドが約30回/秒で送る（呼び出し側を待たせない）。
"""

import json
import socket
import subprocess
import threading
from collections import deque
from collections.abc import Callable
from pathlib import Path

from vtuber.config import AvatarConfig

SEND_INTERVAL = 0.033
MAX_PENDING = 100
SEND_TIMEOUT = 2.0  # アバターが固まって読まなくなっても、これ以上は待たない
LOG_NAME = "avatar.log"


class AvatarLink:
    def __init__(self, stream, proc=None, sock=None, on_dead: Callable[[], None] = lambda: None):
        self.stream = stream  # write/flush/close を持つもの（本番はソケットのファイル）
        self.proc = proc
        self.sock = sock
        self.on_dead = on_dead  # アバターが止まったとき1回だけ呼ぶ
        self._dead = False
        self._last_ledges: list | None = None
        self._lock = threading.Lock()
        self._commands: deque[dict] = deque(maxlen=MAX_PENDING)  # 相手が詰まっても無限に溜めない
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

    def set_ledges(self, ledges: list[tuple[int, int, int]]) -> None:
        """乗れるウィンドウのふち。変わったときだけ送る。"""
        as_lists = [list(l) for l in ledges]
        if as_lists == self._last_ledges:
            return
        self._last_ledges = as_lists
        self._push({"ledges": as_lists})

    def close(self) -> None:
        self._closed.set()
        if self.sock is not None:
            try:  # 先に接続を切る。送信が詰まっていても、書き込みが失敗して戻る
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self._thread.join(timeout=1)
        for closable in (self.stream, self.sock):  # Electron 側は接続が切れたら終了する
            try:
                if closable is not None:
                    closable.close()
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
        if self._dead:
            return
        try:
            self.stream.write(json.dumps(command) + "\n")
            self.stream.flush()
        except (OSError, ValueError):  # アバターが落ちていても会話は続ける
            self._dead = True
            if not self._closed.is_set():
                self.on_dead()


def start_avatar(
    cfg: AvatarConfig,
    avatar_dir: Path,
    popen=subprocess.Popen,
    connect_timeout: float = 20.0,
    on_dead: Callable[[], None] = lambda: None,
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
    server = socket.create_server(("127.0.0.1", 0))  # このPCの中だけ。空いているポートを使う
    server.settimeout(connect_timeout)
    port = server.getsockname()[1]
    try:
        log = open(avatar_dir / LOG_NAME, "w", encoding="utf-8")  # 画面側のエラーはここに残る
        proc = popen(
            [str(exe), str(avatar_dir), "--vrm", cfg.vrm_path, "--width", str(cfg.width),
             "--height", str(cfg.height), "--port", str(port)],
            stdout=log,
            stderr=log,
        )
    except OSError as e:
        server.close()
        return None, f"アバターを起動できませんでした: {e}"
    try:
        conn, _ = server.accept()
    except OSError:
        proc.kill()
        return None, "アバターのアプリとつながりませんでした"
    finally:
        server.close()
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)  # 口パクを遅らせない
    conn.settimeout(SEND_TIMEOUT)
    return AvatarLink(conn.makefile("w", encoding="utf-8"), proc, conn, on_dead), None
