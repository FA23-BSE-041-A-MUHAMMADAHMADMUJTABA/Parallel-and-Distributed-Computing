"""
Automatic direct-LAN-cable setup (replaces setup_lan_ip_client.bat / setup_lan_ip_server.bat).

At program start (Windows only) this:
  1. finds PHYSICAL ETHERNET adapters that are connected (cable plugged) but have NO real IP
     (nothing or only 169.254.x.x "APIPA") -> i.e. a direct PC-to-PC cable without DHCP;
  2. gives that adapter a static IP:  Computer A (client) 192.168.1.10   Computer B (server) 192.168.1.20;
  3. opens the Windows firewall (TCP 5000, UDP 5005, ping);
  4. restores the adapter to automatic (DHCP) when the program closes.
It NEVER touches Wi-Fi, or an Ethernet adapter that already has a normal IP (router / DHCP / manual).
Needs Administrator rights (the .exe asks for them); without them it only reports what it could not do.
"""
import atexit
import json
import subprocess
import sys
import time
from typing import Dict, List, Any

ROLE_IPS = {"client": "192.168.1.10", "server": "192.168.1.20"}
MASK = "255.255.255.0"

_changed: List[str] = []   # adapter names we put on a static IP (restored on exit)


def _flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _run(cmd: List[str], timeout: int = 25) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          creationflags=_flags(), errors="replace")


def is_admin() -> bool:
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
    except Exception:
        return False


def list_adapters() -> List[Dict[str, Any]]:
    """Connected physical adapters: [{name, media, ips:[...]}]"""
    ps = ("Get-NetAdapter -Physical | Where-Object {$_.Status -eq 'Up'} | ForEach-Object { $a=$_; "
          "[pscustomobject]@{Name=$a.Name; Media=[string]$a.PhysicalMediaType; "
          "Ips=@(Get-NetIPAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue "
          "| ForEach-Object {$_.IPAddress})} } | ConvertTo-Json -Compress")
    res = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps])
    out = (res.stdout or "").strip()
    if not out:
        return []
    data = json.loads(out)
    if isinstance(data, dict):
        data = [data]
    items = []
    for d in data:
        ips = d.get("Ips") or []
        if isinstance(ips, str):
            ips = [ips]
        items.append({"name": d.get("Name", ""), "media": d.get("Media", ""), "ips": list(ips)})
    return items


def pick_direct_cable_adapters(adapters: List[Dict[str, Any]]) -> List[str]:
    """Pure decision logic: names of Ethernet adapters that need the static direct-cable IP."""
    chosen = []
    for a in adapters:
        media = str(a.get("media", "")).lower()
        if "802.3" not in media and "ethernet" not in media:
            continue                              # Wi-Fi / Bluetooth / other -> never touch
        real = [ip for ip in a.get("ips", []) if ip and not ip.startswith("169.254.")]
        if real:
            continue                              # already has a normal IP (router/DHCP/manual) -> leave alone
        chosen.append(a["name"])
    return chosen


def _firewall() -> str:
    parts = []
    for rule, extra in (("CSC334-Lab4-TCP5000", ["protocol=TCP", "localport=5000"]),
                        ("CSC334-Lab4-UDP5005", ["protocol=UDP", "localport=5005"]),
                        ("CSC334-Lab4-ICMP", ["protocol=ICMPv4"])):
        chk = _run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={rule}"])
        if "No rules match" in (chk.stdout or "") or chk.returncode != 0:
            add = _run(["netsh", "advfirewall", "firewall", "add", "rule", f"name={rule}", "dir=in",
                        "action=allow"] + extra)
            parts.append(f"{rule}:{'added' if add.returncode == 0 else 'FAILED'}")
        else:
            parts.append(f"{rule}:ok")
    return ", ".join(parts)


def auto_setup(role: str) -> List[str]:
    """Runs the whole automatic setup. Returns human-readable log lines. Never raises."""
    log: List[str] = []
    if sys.platform != "win32":
        return ["[AUTO-LAN] Skipped (not Windows)."]
    try:
        if not is_admin():
            log.append("[AUTO-LAN] Not running as Administrator -> cannot auto-set IP/firewall. "
                       "Right-click the .exe -> Run as administrator (or just accept the UAC prompt).")
            return log
        log.append("[AUTO-LAN] Checking network cable / adapters...")
        first = pick_direct_cable_adapters(list_adapters())
        if first:
            time.sleep(8)       # give DHCP a chance (router networks) before assuming a direct cable
            second = pick_direct_cable_adapters(list_adapters())
            first = [n for n in first if n in second]
        ip = ROLE_IPS.get(role, ROLE_IPS["client"])
        if not first:
            log.append("[AUTO-LAN] No direct-cable adapter needs configuring (Wi-Fi/router/own IP in use, or cable unplugged).")
        for name in first:
            res = _run(["netsh", "interface", "ipv4", "set", "address", f"name={name}", "static", ip, MASK])
            if res.returncode == 0:
                _changed.append(name)
                log.append(f"[AUTO-LAN] ✅ '{name}' set to {ip} / {MASK} (direct cable). "
                           f"Computer A = {ROLE_IPS['client']}, Computer B = {ROLE_IPS['server']}.")
            else:
                log.append(f"[AUTO-LAN] ❌ Could not set IP on '{name}': {(res.stdout or res.stderr).strip()[:150]}")
        log.append(f"[AUTO-LAN] Firewall: {_firewall()}")
    except Exception as e:  # noqa: BLE001
        log.append(f"[AUTO-LAN] Setup error (ignored): {e}")
    return log


def restore() -> None:
    """Puts adapters we changed back to automatic IP (DHCP). Called at exit."""
    for name in list(_changed):
        try:
            _run(["netsh", "interface", "ipv4", "set", "address", f"name={name}", "source=dhcp"], timeout=15)
            _run(["netsh", "interface", "ipv4", "set", "dnsservers", f"name={name}", "source=dhcp"], timeout=15)
        except Exception:
            pass
    _changed.clear()


atexit.register(restore)
