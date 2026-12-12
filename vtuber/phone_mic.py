"""スマホのブラウザをマイクにする。

スマホで https://<PCのIP>:<port>/?k=<合言葉> を開くと、マイクの音が WebSocket で届く。
届いた音を、PCのマイクと同じ「16kHz・512サンプル（32ms）ずつの float32」にして Listener に渡す。

スマホのブラウザは HTTPS でないとマイクを使わせてくれないので、初回に自己署名の証明書を作る。
外部のサーバーは使わず、家の Wi-Fi の中だけで完結する。
"""

import base64
import hashlib
import http.server
import queue
import secrets
import socket
import ssl
import struct
import threading
from collections.abc import Iterator
from pathlib import Path

import numpy as np

from vtuber.vad import FRAME_SAMPLES

PAGE_DIR = Path(__file__).resolve().parent / "phone"
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
FRAME_BYTES = FRAME_SAMPLES * 2  # 16bit PCM
SILENCE = np.zeros(FRAME_SAMPLES, np.float32)
MAX_QUEUED_FRAMES = 60  # 約2秒。PC側が詰まったら古い音から捨てて、遅れをためない


# ---- 合言葉と証明書 -------------------------------------------------------


def load_or_create_token(path: Path) -> str:
    """同じ Wi-Fi の他の人がつなげないよう、URL に付ける合言葉。1回作ったら使い回す。"""
    if path.exists():
        token = path.read_text(encoding="utf-8").strip()
        if token:
            return token
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(12)
    path.write_text(token, encoding="utf-8")
    return token


def ensure_cert(cert_dir: Path, ip: str) -> tuple[Path, Path]:
    """自己署名の証明書を作る（無ければ）。スマホでは初回に「安全でないサイトへ進む」を押す。"""
    cert, key = cert_dir / "phone-mic.crt", cert_dir / "phone-mic.key"
    if cert.exists() and key.exists():
        return cert, key
    import datetime
    import ipaddress

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    cert_dir.mkdir(parents=True, exist_ok=True)
    pkey = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "homare phone mic")])
    now = datetime.datetime.now(datetime.timezone.utc)
    alt = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    try:
        alt.append(x509.IPAddress(ipaddress.ip_address(ip)))
    except ValueError:
        pass
    c = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(pkey.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=825))
        .add_extension(x509.SubjectAlternativeName(alt), critical=False)
        .sign(pkey, hashes.SHA256())
    )
    key.write_bytes(
        pkey.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    cert.write_bytes(c.public_bytes(serialization.Encoding.PEM))
    return cert, key


def lan_ip() -> str:
    """家の Wi-Fi / LAN での、このPCのIPアドレス。実際に通信はしない。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


# ---- WebSocket（受け取りだけの最小限） -------------------------------------


def ws_accept_key(client_key: str) -> str:
    return base64.b64encode(hashlib.sha1((client_key + WS_GUID).encode()).digest()).decode()


def _read_exact(rfile, n: int) -> bytes:
    data = rfile.read(n)
    if data is None or len(data) < n:
        raise ConnectionError("接続が切れました")
    return data


def read_ws_frame(rfile) -> tuple[int, bytes]:
    """WebSocket のフレームを1つ読み、(opcode, payload) を返す。"""
    b1, b2 = _read_exact(rfile, 2)
    opcode = b1 & 0x0F
    masked = b2 & 0x80
    length = b2 & 0x7F
    if length == 126:
        (length,) = struct.unpack(">H", _read_exact(rfile, 2))
    elif length == 127:
        (length,) = struct.unpack(">Q", _read_exact(rfile, 8))
    if length > 1 << 20:
        raise ConnectionError("フレームが大きすぎます")
    mask = _read_exact(rfile, 4) if masked else b""
    payload = _read_exact(rfile, length)
    if masked:
        payload = (np.frombuffer(payload, np.uint8) ^ np.resize(np.frombuffer(mask, np.uint8), length)).tobytes()
    return opcode, payload


def ws_frame(opcode: int, payload: bytes = b"") -> bytes:
    """サーバーから送るフレーム（マスク無し・125バイトまで）。"""
    return bytes([0x80 | opcode, len(payload)]) + payload


# ---- 音をフレームにそろえる -----------------------------------------------


class FrameAssembler:
    """届いた 16bit PCM のかたまりを、512サンプルずつの float32 に切りそろえる。"""

    def __init__(self):
        self._buf = b""

    def feed(self, data: bytes) -> list[np.ndarray]:
        self._buf += data
        frames = []
        while len(self._buf) >= FRAME_BYTES:
            chunk, self._buf = self._buf[:FRAME_BYTES], self._buf[FRAME_BYTES:]
            frames.append(np.frombuffer(chunk, "<i2").astype(np.float32) / 32768.0)
        return frames

    def reset(self) -> None:
        self._buf = b""


# ---- サーバー ---------------------------------------------------------------


class _QuietServer(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # 証明書の警告で引き返したブラウザなどの、よくある切断ではエラーを並べない
        pass


class PhoneMic:
    def __init__(self, port: int, token: str):
        self.port = port
        self.token = token
        self.frames: queue.Queue[np.ndarray] = queue.Queue(maxsize=MAX_QUEUED_FRAMES)
        self.connected = threading.Event()
        self._lock = threading.Lock()
        self._active = 0  # つないでいるスマホの数（新しくつないだら古い方は切る）
        self._generation = 0
        self._server: http.server.ThreadingHTTPServer | None = None

    def push(self, frame: np.ndarray) -> None:
        try:
            self.frames.put_nowait(frame)
        except queue.Full:
            try:
                self.frames.get_nowait()
            except queue.Empty:
                pass
            self.frames.put_nowait(frame)

    def _make_handler(self):
        mic = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self):
                # TLS のあいさつは各接続のスレッドで行う（証明書の警告で止まったブラウザが、受付全体を止めないように）
                self.request.settimeout(10)
                self.request.do_handshake()
                self.request.settimeout(None)
                super().setup()

            def log_message(self, fmt, *args):  # アクセスのたびにターミナルを汚さない
                pass

            def _token_ok(self) -> bool:
                from urllib.parse import parse_qs, urlparse

                q = parse_qs(urlparse(self.path).query)
                return secrets.compare_digest(q.get("k", [""])[0], mic.token)

            def _send_file(self, name: str, ctype: str) -> None:
                body = (PAGE_DIR / name).read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path = self.path.split("?", 1)[0]
                if path == "/worklet.js":
                    return self._send_file("worklet.js", "text/javascript; charset=utf-8")
                if not self._token_ok():
                    self.send_error(403, "Forbidden", "URL が違います。ターミナルに出た URL をそのまま開いてください")
                    return
                if path == "/":
                    return self._send_file("index.html", "text/html; charset=utf-8")
                if path == "/ws" and self.headers.get("Upgrade", "").lower() == "websocket":
                    return self._websocket()
                self.send_error(404)

            def _websocket(self):
                key = self.headers.get("Sec-WebSocket-Key", "")
                self.send_response(101)
                self.send_header("Upgrade", "websocket")
                self.send_header("Connection", "Upgrade")
                self.send_header("Sec-WebSocket-Accept", ws_accept_key(key))
                self.end_headers()
                self.close_connection = True
                with mic._lock:
                    mic._generation += 1
                    me = mic._generation
                    mic._active += 1
                    mic.connected.set()
                print("[スマホのマイク] つながりました", flush=True)
                assembler = FrameAssembler()
                try:
                    while me == mic._generation:
                        opcode, payload = read_ws_frame(self.rfile)
                        if opcode == 0x2:
                            for f in assembler.feed(payload):
                                mic.push(f)
                        elif opcode == 0x9:
                            self.wfile.write(ws_frame(0xA, payload[:125]))
                        elif opcode == 0x8:
                            self.wfile.write(ws_frame(0x8))
                            break
                except (ConnectionError, OSError, ValueError):
                    pass
                finally:
                    with mic._lock:
                        mic._active -= 1
                        if mic._active <= 0:
                            mic._active = 0
                            mic.connected.clear()
                    print("[スマホのマイク] 切れました（スマホでページを開き直すと戻ります）", flush=True)

        return Handler

    def start(self, cert: Path, key: Path) -> None:
        server = _QuietServer(("0.0.0.0", self.port), self._make_handler())
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(str(cert), str(key))
        server.socket = ctx.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        self._server = server
        threading.Thread(target=server.serve_forever, daemon=True).start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()

    def iter_frames(self) -> Iterator[np.ndarray]:
        """つながっていない間は、32msごとに無音を出す（聞き取り側を止めないため）。"""
        while True:
            timeout = 1.0 if self.connected.is_set() else FRAME_SAMPLES / 16000
            try:
                yield self.frames.get(timeout=timeout)
            except queue.Empty:
                yield SILENCE


def phone_frames(port: int, state_dir: Path) -> Iterator[np.ndarray]:
    """スマホのマイクの音を 32ms ずつ出す。最初の next() でサーバーを立てて URL を表示する。"""
    ip = lan_ip()
    token = load_or_create_token(state_dir / "phone-mic-token.txt")
    cert, key = ensure_cert(state_dir, ip)
    mic = PhoneMic(port, token)
    mic.start(cert, key)
    print(
        "\n[スマホのマイク] スマホ（同じWi-Fi）の Chrome でこのURLを開いてください:\n"
        f"    https://{ip}:{port}/?k={token}\n"
        "  初回は「この接続ではプライバシーが保護されません」と出るので、"
        "「詳細設定」→「安全でないサイトへ移動」を押します。\n",
        flush=True,
    )
    try:
        yield from mic.iter_frames()
    finally:
        mic.stop()
