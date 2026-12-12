import json
import time
from pathlib import Path

from vtuber.avatar_link import AvatarLink, start_avatar
from vtuber.config import AvatarConfig


class FakeStdin:
    def __init__(self, fail=False):
        self.lines = []
        self.fail = fail

    def write(self, s):
        if self.fail:
            raise OSError("pipe closed")
        self.lines.append(s)

    def flush(self):
        pass

    def close(self):
        pass


class FakeProc:
    def __init__(self, fail=False):
        self.stdin = FakeStdin(fail)  # 書き込み先（本番はソケット）

    def poll(self):
        return None

    def kill(self):
        pass


def wait_lines(stdin, n, timeout=2.0):
    end = time.time() + timeout
    while len(stdin.lines) < n and time.time() < end:
        time.sleep(0.01)
    return [json.loads(l) for l in stdin.lines]


def test_commands_are_written_as_json_lines():
    proc = FakeProc()
    link = AvatarLink(proc.stdin, proc)
    link.set_emotion("joy")
    link.set_visible(False)
    msgs = wait_lines(proc.stdin, 2)
    link.close()
    assert msgs[:2] == [{"emotion": "joy"}, {"visible": False}]
    assert all(l.endswith("\n") for l in proc.stdin.lines)


def test_mouth_updates_are_coalesced():
    proc = FakeProc()
    link = AvatarLink(proc.stdin, proc)
    for i in range(1000):
        link.set_mouth(i / 1000)
    link.set_mouth(0.5)
    time.sleep(0.2)
    link.close()
    mouths = [m["mouth"] for m in (json.loads(l) for l in proc.stdin.lines) if "mouth" in m]
    assert 1 <= len(mouths) <= 5
    assert mouths[-1] == 0.5


def test_send_after_process_died_is_ignored():
    proc = FakeProc(fail=True)
    link = AvatarLink(proc.stdin, proc)
    link.set_emotion("joy")
    link.set_mouth(0.3)
    time.sleep(0.1)
    link.close()  # 例外が出なければよい


def make_cfg(tmp_path, vrm=True):
    vrm_path = tmp_path / "a.vrm"
    if vrm:
        vrm_path.write_bytes(b"glTF")
    return AvatarConfig(enabled=True, vrm_path=str(vrm_path), width=360, height=600)


def make_avatar_dir(tmp_path, electron=True):
    d = tmp_path / "avatar"
    exe = d / "node_modules" / "electron" / "dist" / "electron.exe"
    exe.parent.mkdir(parents=True)
    if electron:
        exe.write_bytes(b"")
    return d


def test_start_avatar_disabled(tmp_path):
    cfg = AvatarConfig(enabled=False, vrm_path=None, width=360, height=600)
    assert start_avatar(cfg, tmp_path) == (None, None)


def test_start_avatar_missing_vrm(tmp_path):
    link, reason = start_avatar(make_cfg(tmp_path, vrm=False), make_avatar_dir(tmp_path))
    assert link is None and "VRM" in reason


def test_start_avatar_missing_electron(tmp_path):
    link, reason = start_avatar(make_cfg(tmp_path), make_avatar_dir(tmp_path, electron=False))
    assert link is None and "npm install" in reason


def test_start_avatar_ok_connects_over_local_socket(tmp_path):
    import socket

    received = []

    def popen(args, **kwargs):
        received.append(args)
        port = int(args[args.index("--port") + 1])
        client = socket.create_connection(("127.0.0.1", port))  # Electron の代わりに接続する
        received.append(client)
        return FakeProc()

    cfg = make_cfg(tmp_path)
    d = make_avatar_dir(tmp_path)
    link, reason = start_avatar(cfg, d, popen=popen)
    assert reason is None
    link.set_emotion("joy")
    client = received[1]
    client.settimeout(2)
    data = client.recv(1024).decode()
    link.close()
    client.close()
    args = received[0]
    assert Path(args[0]).name == "electron.exe"
    assert args[1:6] == [str(d), "--vrm", cfg.vrm_path, "--width", "360"]
    assert args[6:8] == ["--height", "600"]
    assert json.loads(data.splitlines()[0]) == {"emotion": "joy"}


def test_start_avatar_gives_up_when_app_never_connects(tmp_path):
    killed = []

    class Silent(FakeProc):
        def kill(self):
            killed.append(True)

    link, reason = start_avatar(make_cfg(tmp_path), make_avatar_dir(tmp_path), popen=lambda a, **k: Silent(),
                                connect_timeout=0.3)
    assert link is None and "つながりません" in reason
    assert killed == [True]


def test_close_returns_when_write_is_blocked():
    import threading

    release = threading.Event()

    class BlockingStream:
        def write(self, s):
            release.wait(5)  # 相手が読まず、送信が詰まった状態
            raise OSError("broken")

        def flush(self):
            pass

        def close(self):
            pass

    class Sock:
        def shutdown(self, how):
            release.set()  # 接続を切ると、詰まっていた書き込みが失敗して戻る

        def close(self):
            pass

    link = AvatarLink(BlockingStream(), FakeProc(), Sock())
    link.set_emotion("joy")
    time.sleep(0.1)
    start = time.time()
    link.close()
    assert time.time() - start < 2


def test_reports_dead_avatar_once():
    dead = []
    proc = FakeProc(fail=True)
    link = AvatarLink(proc.stdin, proc, on_dead=lambda: dead.append(1))
    link.set_emotion("joy")
    link.set_visible(True)
    time.sleep(0.2)
    link.close()
    assert dead == [1]



def launch_args(tmp_path, cfg, **kwargs):
    """start_avatar が Electron に渡す引数を返す（Electron の代わりにソケットへつなぐ）。"""
    import socket

    received = []

    def popen(args, **kw):
        received.append(args)
        port = int(args[args.index("--port") + 1])
        received.append(socket.create_connection(("127.0.0.1", port)))
        return FakeProc()

    link, reason = start_avatar(cfg, make_avatar_dir(tmp_path), popen=popen, **kwargs)
    assert reason is None
    link.close()
    received[1].close()
    return received[0]


def test_start_avatar_without_face_has_no_camera_flags(tmp_path):
    args = launch_args(tmp_path, make_cfg(tmp_path))
    assert "--face" not in args and "--camera" not in args


def test_start_avatar_with_face_passes_camera_name(tmp_path):
    from dataclasses import replace

    cfg = replace(make_cfg(tmp_path), camera="Pixel")
    args = launch_args(tmp_path, cfg, face=True)
    assert "--face" in args
    assert args[args.index("--camera") + 1] == "Pixel"


def test_start_avatar_with_face_and_any_camera(tmp_path):
    args = launch_args(tmp_path, make_cfg(tmp_path), face=True)
    assert "--face" in args and "--camera" not in args


def test_head_touch_from_avatar_is_reported():
    import socket

    ours, theirs = socket.socketpair()
    ours.settimeout(0.2)  # 本番と同じく送信用の待ち時間があっても、読み続ける
    touched = []
    link = AvatarLink(ours.makefile("w", encoding="utf-8"), FakeProc(), ours, on_touch=touched.append)
    time.sleep(0.5)  # 待ち時間を1回以上またぐ
    theirs.sendall(b'{"touch": "head"}\n{"touch": "foot"}\nnot json\n{"tou')
    theirs.sendall(b'ch": "head"}\n')
    deadline = time.time() + 2
    while len(touched) < 2 and time.time() < deadline:
        time.sleep(0.02)
    assert touched == ["head", "head"]
    link.close()
    theirs.close()


def test_window_rect_scales_and_hides():
    from vtuber.avatar_link import window_rect

    assert window_rect({"x": 100, "y": 50, "w": 270, "h": 450, "scale": 1.5, "visible": True}) == (150, 75, 405, 675)
    assert window_rect({"x": 1, "y": 1, "w": 1, "h": 1, "scale": 1, "visible": False}) is None
    assert window_rect({"x": "a"}) is None


def test_window_position_from_avatar_is_kept():
    link = AvatarLink(FakeProc().stdin, FakeProc())
    assert link.window_rect() is None
    link._handle_line(b'{"window": {"x": 10, "y": 20, "w": 30, "h": 40, "scale": 2, "visible": true}}')
    assert link.window_rect() == (20, 40, 60, 80)
    link.close()
