"""LAN helpers: local addresses, server discovery (UDP broadcast) and the discovery responder."""
import json
import socket
import threading
import time

from .protocol import DISCOVERY_PORT, DISCOVER_REQUEST


def local_ips():
    ips = set()
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not ip.startswith("127."):
                ips.add(ip)
    except OSError:
        pass
    try:  # the address used for the default route (works without internet on most systems)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return sorted(i for i in ips if not i.startswith("127.") and i != "0.0.0.0")


def best_ip():
    ips = local_ips()
    for pref in ("192.168.", "10.", "172.", "169.254."):
        for ip in ips:
            if ip.startswith(pref):
                return ip
    return ips[0] if ips else "127.0.0.1"


def _broadcast_targets(ip):
    parts = ip.split(".")
    targets = {"255.255.255.255", ".".join(parts[:3] + ["255"])}
    if ip.startswith("169.254."):
        targets.add("169.254.255.255")
    return targets


def discover_servers(timeout=1.6, port=DISCOVERY_PORT):
    """Broadcast on every local interface and return a list of server dicts."""
    found = {}
    socks = []
    for ip in local_ips() or ["0.0.0.0"]:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.bind((ip, 0))
            s.settimeout(0.2)
            for t in _broadcast_targets(ip):
                try:
                    s.sendto(DISCOVER_REQUEST, (t, port))
                except OSError:
                    pass
            socks.append(s)
        except OSError:
            continue
    end = time.time() + timeout
    while time.time() < end:
        for s in socks:
            try:
                data, addr = s.recvfrom(4096)
                info = json.loads(data.decode("utf-8"))
                info["ip"] = addr[0]
                found[addr[0]] = info
            except (socket.timeout, OSError, ValueError):
                pass
    for s in socks:
        s.close()
    return list(found.values())


class DiscoveryResponder(threading.Thread):
    """Answers client broadcasts so the Server is found automatically (plug and play)."""

    def __init__(self, info_fn, port=DISCOVERY_PORT):
        super().__init__(daemon=True)
        self.info_fn = info_fn
        self.port = port
        self._stop = threading.Event()

    def run(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("", self.port))
            s.settimeout(0.5)
        except OSError:
            return
        while not self._stop.is_set():
            try:
                data, addr = s.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                break
            if data == DISCOVER_REQUEST:
                try:
                    s.sendto(json.dumps(self.info_fn()).encode("utf-8"), addr)
                except OSError:
                    pass
        s.close()

    def stop(self):
        self._stop.set()
