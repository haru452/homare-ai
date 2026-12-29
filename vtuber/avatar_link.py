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
    def __init__(
        self,
        stream,
        proc=None,
        sock=None,
        on_dead: Callable[[], None] = lambda: None,
        on_touch: Callable[[str], None] = lambda part: None,
    ):
        self.stream = stream  # write/flush/close を持つもの（本番はソケットのファイル）
        self.proc = proc
        self.sock = sock
        self.on_dead = on_dead  # アバターが止まったとき1回だけ呼ぶ
        self._dead = False
        self._lock = threading.Lock()
        self._commands: deque[dict] = deque(maxlen=MAX_PENDING)  # 相手が詰まっても無限に溜めない
        self._mouth: float | None = None
        self._sent_mouth: float | None = None
        self._closed = threading.Event()
        self.on_touch = on_touch  # アバターをさわられたとき（"head"）。読み取りスレッドから呼ばれる
        self._window: tuple[int, int, int, int] | None = None  # アバターのウィンドウ（画面の実ピクセル）
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        if sock is not None:
            threading.Thread(target=self._read, daemon=True).start()

    def set_mouth(self, value: float) -> None:
        with self._lock:
            self._mouth = round(value, 3)

    def set_emotion(self, emotion: str) -> None:
        self._push({"emotion": emotion})

    def set_visible(self, visible: bool) -> None:
        self._push({"visible": visible})

    def set_outfit(self, name: str) -> None:
        self._push({"outfit": name})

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

    def _read(self) -> None:
        """アバターから来る1行ずつの JSON（今は {"touch": "head"} だけ）を受け取る。"""
        buffer = b""
        while not self._closed.is_set():
            try:
                data = self.sock.recv(4096)
            except TimeoutError:
                continue  # 送信用に付けた待ち時間。読む側は待ち続ける
            except (OSError, AttributeError):  # 接続が切れた（テストの偽ソケットには recv が無い）
                return
            if not data:
                return
            buffer += data
            *lines, buffer = buffer.split(b"\n")
            for line in lines:
                self._handle_line(line)
            buffer = buffer[-4096:]  # 改行の来ない長い行で溜め込まない

    def _handle_line(self, line: bytes) -> None:
        try:
            message = json.loads(line)
        except ValueError:
            return
        if not isinstance(message, dict):
            return
        if message.get("touch") == "head":
            self.on_touch("head")
        window = message.get("window")
        if isinstance(window, dict):
            self._window = window_rect(window)

    def window_rect(self) -> tuple[int, int, int, int] | None:
        """アバターが見えていれば、そのウィンドウの (左, 上, 幅, 高さ)。画面の実ピクセルで。"""
        return self._window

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


def window_rect(window: dict) -> tuple[int, int, int, int] | None:
    """Electron から来た場所（拡大率を掛ける前の値）を、画面の実ピクセルに直す。隠れていれば None。"""
    try:
        if not window.get("visible", True):
            return None
        scale = float(window.get("scale", 1.0))
        x, y, w, h = (float(window[k]) for k in ("x", "y", "w", "h"))
    except (KeyError, TypeError, ValueError):
        return None
    return round(x * scale), round(y * scale), round(w * scale), round(h * scale)


def start_avatar(
    cfg: AvatarConfig,
    avatar_dir: Path,
    popen=subprocess.Popen,
    connect_timeout: float = 20.0,
    on_dead: Callable[[], None] = lambda: None,
    face: bool = False,
    on_touch: Callable[[str], None] = lambda part: None,
) -> tuple[AvatarLink | None, str | None]:
    """face=True なら、カメラで読んだ顔の動きをアバターにまねさせる（配信モード用）。"""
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
    args = [str(exe), str(avatar_dir), "--vrm", cfg.vrm_path, "--width", str(cfg.width),
            "--height", str(cfg.height), "--port", str(port)]
    if face:
        args.append("--face")
        if cfg.camera:
            args += ["--camera", cfg.camera]
    try:
        log = open(avatar_dir / LOG_NAME, "w", encoding="utf-8")  # 画面側のエラーはここに残る
        proc = popen(
            args,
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
    return AvatarLink(conn.makefile("w", encoding="utf-8"), proc, conn, on_dead, on_touch), None
