import base64
import os
import queue
import socket
import ssl
import struct
import time
import io

import numpy as np
import pytest

from vtuber.phone_mic import (
    FRAME_BYTES,
    FrameAssembler,
    PhoneMic,
    ensure_cert,
    load_or_create_token,
    read_ws_frame,
    ws_accept_key,
)
from vtuber.vad import FRAME_SAMPLES


def masked_frame(opcode: int, payload: bytes) -> bytes:
    """ブラウザが送るのと同じ、マスク付きのフレームを作る。"""
    mask = os.urandom(4)
    body = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    n = len(payload)
    if n < 126:
        head = bytes([0x80 | opcode, 0x80 | n])
    elif n < 1 << 16:
        head = bytes([0x80 | opcode, 0x80 | 126]) + struct.pack(">H", n)
    else:
        head = bytes([0x80 | opcode, 0x80 | 127]) + struct.pack(">Q", n)
    return head + mask + body


def test_ws_accept_key_matches_rfc_example():
    assert ws_accept_key("dGhlIHNhbXBsZSBub25jZQ==") == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="


@pytest.mark.parametrize("size", [10, 1024, 70000])
def test_read_ws_frame_unmasks_payload(size):
    payload = os.urandom(size)
    opcode, got = read_ws_frame(io.BytesIO(masked_frame(0x2, payload)))
    assert opcode == 0x2
    assert got == payload


def test_read_ws_frame_raises_when_cut_off():
    with pytest.raises(ConnectionError):
        read_ws_frame(io.BytesIO(masked_frame(0x2, b"abcdef")[:-2]))


def test_frame_assembler_splits_into_512_sample_frames():
    pcm = (np.arange(FRAME_SAMPLES * 2 + 100) % 1000).astype("<i2").tobytes()
    asm = FrameAssembler()
    frames = asm.feed(pcm[:700]) + asm.feed(pcm[700:])
    assert len(frames) == 2
    assert all(f.shape == (FRAME_SAMPLES,) and f.dtype == np.float32 for f in frames)
    assert frames[1][0] == pytest.approx((FRAME_SAMPLES % 1000) / 32768)


def test_token_is_created_once_and_reused(tmp_path):
    path = tmp_path / "t.txt"
    a = load_or_create_token(path)
    assert len(a) >= 12
    assert load_or_create_token(path) == a


def test_push_drops_oldest_when_full():
    mic = PhoneMic(0, "x")
    for i in range(mic.frames.maxsize + 5):
        mic.push(np.full(FRAME_SAMPLES, i, np.float32))
    assert mic.frames.qsize() == mic.frames.maxsize
    assert mic.frames.get_nowait()[0] == 5


def test_iter_frames_gives_silence_when_nobody_is_connected():
    mic = PhoneMic(0, "x")
    frame = next(mic.iter_frames())
    assert frame.shape == (FRAME_SAMPLES,)
    assert not frame.any()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _open(port: int, path: str) -> tuple[ssl.SSLSocket, bytes]:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    sock = ctx.wrap_socket(socket.create_connection(("127.0.0.1", port), timeout=5))
    key = base64.b64encode(os.urandom(16)).decode()
    sock.sendall(
        (
            f"GET {path} HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        ).encode()
    )
    head = b""
    while b"\r\n\r\n" not in head:
        chunk = sock.recv(4096)
        if not chunk:
            break
        head += chunk
    return sock, head


@pytest.fixture
def server(tmp_path):
    cert, key = ensure_cert(tmp_path, "127.0.0.1")
    mic = PhoneMic(_free_port(), "secret")
    mic.start(cert, key)
    yield mic
    mic.stop()


def test_wrong_token_is_refused(server):
    sock, head = _open(server.port, "/ws?k=wrong")
    assert head.startswith(b"HTTP/1.1 403")
    sock.close()


def test_audio_from_phone_comes_out_as_frames(server):
    sock, head = _open(server.port, "/ws?k=secret")
    assert head.startswith(b"HTTP/1.1 101")
    pcm = np.full(FRAME_SAMPLES * 3, 16384, "<i2").tobytes()
    sock.sendall(masked_frame(0x2, pcm[:1000]) + masked_frame(0x2, pcm[1000:]))
    frames = [server.frames.get(timeout=3) for _ in range(3)]
    assert all(f[0] == pytest.approx(0.5) for f in frames)
    assert server.connected.is_set()
    sock.sendall(masked_frame(0x8, b""))
    sock.close()
    deadline = time.time() + 3
    while server.connected.is_set() and time.time() < deadline:
        time.sleep(0.05)
    assert not server.connected.is_set()


def test_page_is_served_with_token(server):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with ctx.wrap_socket(socket.create_connection(("127.0.0.1", server.port), timeout=5)) as s:
        s.sendall(b"GET /?k=secret HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
        data = b""
        while chunk := s.recv(65536):
            data += chunk
    assert data.startswith(b"HTTP/1.1 200")
    assert "ほまれ マイク".encode() in data
