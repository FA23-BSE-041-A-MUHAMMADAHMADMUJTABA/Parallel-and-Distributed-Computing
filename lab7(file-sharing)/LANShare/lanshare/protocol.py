"""Constants and small helpers shared by sender and receiver."""
import json
import struct

APP_NAME = "LANShare"
VERSION = "1.0.0"
TRANSFER_PORT = 8780
DISCOVERY_PORT = 8781
DISCOVER_REQUEST = b"LANSHARE_DISCOVER_V1"
CHUNK = 1024 * 1024


def human_bytes(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def human_time(sec):
    sec = int(max(0, sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h} h {m:02d} min" if h else (f"{m} min {s:02d} s" if m else f"{s} s")


def send_msg(sock, obj):
    data = json.dumps(obj).encode("utf-8")
    sock.sendall(struct.pack("!I", len(data)) + data)


def recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(min(n - len(buf), 1 << 20))
        if not chunk:
            raise ConnectionError("Connection closed by the other computer")
        buf += chunk
    return bytes(buf)


def recv_msg(sock):
    (n,) = struct.unpack("!I", recv_exact(sock, 4))
    if n > 64 * 1024 * 1024:
        raise ValueError("Message too large")
    return json.loads(recv_exact(sock, n).decode("utf-8"))
