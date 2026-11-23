"""Socket-based file and folder transfer (sender + receiver) with size and checksum verification.

Wire format (TCP):
  sender  -> JSON "offer"  {sender, total, files:[{rel,size,extract}], dirs:[...]}
  receiver-> JSON "accept" | "reject" {reason}
  for every file: <size raw bytes> then JSON {crc}
  receiver-> JSON "done"  {ok, received, errors}
"""
import os
import re
import shutil
import socket
import tempfile
import threading
import time
import zipfile
import zlib

from .protocol import CHUNK, TRANSFER_PORT, recv_msg, send_msg

_BAD = re.compile(r'[<>:"|?*\x00-\x1f]')


class Cancelled(Exception):
    pass


def clean_part(name):
    name = _BAD.sub("_", name).strip(" .") or "_"
    return name


def build_manifest(paths, zip_folders=False, tmpdir=None, cancel=lambda: False):
    """Return (files, dirs, temp_files). files = [{rel, size, abs, extract}] with '/' separated rel paths."""
    files, dirs, temps = [], [], []
    for p in paths:
        p = os.path.abspath(p)
        base = os.path.basename(p.rstrip("\\/")) or "root"
        if os.path.isfile(p):
            files.append({"rel": base, "size": os.path.getsize(p), "abs": p})
        elif os.path.isdir(p):
            if zip_folders:
                zp = os.path.join(tmpdir or tempfile.gettempdir(), f"{base}_{int(time.time() * 1000)}.zip")
                with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
                    for root, ds, fs in os.walk(p):
                        if cancel():
                            raise Cancelled()
                        rel_root = os.path.relpath(root, p)
                        if not fs and not ds:
                            z.writestr(zipfile.ZipInfo(rel_root.replace("\\", "/") + "/"), "")
                        for f in fs:
                            z.write(os.path.join(root, f), os.path.normpath(os.path.join(rel_root, f)).replace("\\", "/"))
                temps.append(zp)
                files.append({"rel": base + ".zip", "size": os.path.getsize(zp), "abs": zp, "extract": True})
            else:
                dirs.append(base)
                for root, ds, fs in os.walk(p):
                    rel_root = os.path.relpath(root, p)
                    rel_root = "" if rel_root == "." else rel_root.replace("\\", "/")
                    for d in ds:
                        dirs.append("/".join(x for x in (base, rel_root, d) if x))
                    for f in fs:
                        fp = os.path.join(root, f)
                        try:
                            files.append({"rel": "/".join(x for x in (base, rel_root, f) if x), "size": os.path.getsize(fp), "abs": fp})
                        except OSError:
                            continue
    return files, dirs, temps


def send_items(host, paths, zip_folders=False, port=TRANSFER_PORT, progress=None, cancel=lambda: False, sender_name=None):
    """Send files/folders. progress(sent, total, current_file, speed_bytes_per_s). Returns result dict."""
    tmp = tempfile.mkdtemp(prefix="lanshare_")
    t0 = time.time()
    try:
        files, dirs, temps = build_manifest(paths, zip_folders, tmp, cancel)
        if not files and not dirs:
            raise ValueError("Nothing to send")
        total = sum(f["size"] for f in files)
        sock = socket.create_connection((host, port), timeout=8)
        sock.settimeout(60)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 * 1024 * 1024)
        with sock:
            send_msg(sock, {"type": "offer", "sender": sender_name or socket.gethostname(), "total": total,
                            "files": [{"rel": f["rel"], "size": f["size"], "extract": f.get("extract", False)} for f in files],
                            "dirs": dirs})
            reply = recv_msg(sock)
            if reply.get("type") != "accept":
                raise PermissionError(reply.get("reason", "The receiver refused the transfer"))
            sent, start = 0, time.time()
            for f in files:
                crc = 0
                with open(f["abs"], "rb") as fh:
                    remaining = f["size"]
                    while remaining > 0:
                        if cancel():
                            raise Cancelled()
                        chunk = fh.read(min(CHUNK, remaining))
                        if not chunk:
                            raise IOError(f"File changed while sending: {f['rel']}")
                        sock.sendall(chunk)
                        crc = zlib.crc32(chunk, crc)
                        remaining -= len(chunk)
                        sent += len(chunk)
                        if progress:
                            progress(sent, total, f["rel"], sent / max(time.time() - start, 1e-6))
                send_msg(sock, {"crc": crc & 0xFFFFFFFF})
            done = recv_msg(sock)
        secs = time.time() - start
        return {"ok": bool(done.get("ok")), "files": len(files), "bytes": total, "seconds": secs,
                "speed": total / max(secs, 1e-6), "errors": done.get("errors", []), "peer": host}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


class Receiver:
    """Listens for transfers and saves them automatically into save_dir."""

    def __init__(self, save_dir, port=TRANSFER_PORT, on_event=None):
        self.save_dir, self.port = save_dir, port
        self.on_event = on_event or (lambda ev: None)
        self.accepting = True
        self.auto_unzip = True
        self._srv = None
        self._halt = threading.Event()
        self.busy = False

    def start(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("", self.port))
        s.listen(4)
        s.settimeout(0.5)
        self._srv = s
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self._halt.set()
        if self._srv:
            self._srv.close()

    def _loop(self):
        while not self._halt.is_set():
            try:
                conn, addr = self._srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle, args=(conn, addr), daemon=True).start()

    def _unique_top(self, names):
        mapping = {}
        for n in names:
            if n in mapping:
                continue
            clean, cand, i = clean_part(n), clean_part(n), 1
            stem, ext = os.path.splitext(clean)
            while os.path.exists(os.path.join(self.save_dir, cand)) or cand in mapping.values():
                cand = f"{stem} ({i}){ext}"
                i += 1
            mapping[n] = cand
        return mapping

    def _safe(self, mapping, rel):
        parts = [p for p in rel.split("/") if p not in ("", ".")]
        if not parts or any(p == ".." for p in parts):
            raise ValueError(f"Unsafe path refused: {rel}")
        parts = [mapping[parts[0]]] + [clean_part(p) for p in parts[1:]]
        full = os.path.abspath(os.path.join(self.save_dir, *parts))
        root = os.path.abspath(self.save_dir)
        if os.path.commonpath([root, full]) != root:
            raise ValueError(f"Unsafe path refused: {rel}")
        return full

    def _handle(self, conn, addr):
        peer = addr[0]
        ev = self.on_event
        try:
            conn.settimeout(60)
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
            with conn:
                offer = recv_msg(conn)
                if offer.get("type") != "offer":
                    return
                total, files = int(offer["total"]), offer["files"]
                name = offer.get("sender", peer)
                if not self.accepting:
                    send_msg(conn, {"type": "reject", "reason": "The receiver is not accepting files right now"})
                    return
                if self.busy:
                    send_msg(conn, {"type": "reject", "reason": "The receiver is busy with another transfer"})
                    return
                os.makedirs(self.save_dir, exist_ok=True)
                if shutil.disk_usage(self.save_dir).free < total + 50 * 1024 * 1024:
                    send_msg(conn, {"type": "reject", "reason": "Not enough free disk space on the receiver"})
                    ev({"type": "failed", "peer": peer, "name": name, "error": "Not enough free disk space"})
                    return
                self.busy = True
                mapping = self._unique_top([(f["rel"].split("/")[0]) for f in files] + [d.split("/")[0] for d in offer.get("dirs", [])])
                for d in offer.get("dirs", []):
                    os.makedirs(self._safe(mapping, d), exist_ok=True)
                send_msg(conn, {"type": "accept"})
                ev({"type": "started", "peer": peer, "name": name, "total": total, "count": len(files)})
                got, errors, start, saved = 0, [], time.time(), []
                for f in files:
                    dest = self._safe(mapping, f["rel"])
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    crc, remaining = 0, int(f["size"])
                    with open(dest, "wb") as fh:
                        while remaining > 0:
                            chunk = conn.recv(min(CHUNK, remaining))
                            if not chunk:
                                raise ConnectionError("Connection lost during transfer")
                            fh.write(chunk)
                            crc = zlib.crc32(chunk, crc)
                            remaining -= len(chunk)
                            got += len(chunk)
                            ev({"type": "progress", "peer": peer, "got": got, "total": total, "file": f["rel"],
                                "speed": got / max(time.time() - start, 1e-6)})
                    expect = recv_msg(conn).get("crc")
                    if (crc & 0xFFFFFFFF) != expect or os.path.getsize(dest) != f["size"]:
                        errors.append(f"Checksum or size mismatch: {f['rel']}")
                    elif f.get("extract") and self.auto_unzip:
                        try:
                            out = dest[:-4] if dest.lower().endswith(".zip") else dest + "_unzipped"
                            base_out, i = out, 1
                            while os.path.exists(out):
                                out = f"{base_out} ({i})"
                                i += 1
                            with zipfile.ZipFile(dest) as z:
                                for m in z.namelist():
                                    t = os.path.abspath(os.path.join(out, m))
                                    if os.path.commonpath([os.path.abspath(out), t]) != os.path.abspath(out):
                                        raise ValueError("unsafe path in archive")
                                z.extractall(out)
                            os.remove(dest)
                        except Exception as e:
                            errors.append(f"Could not unzip {f['rel']}: {e}")
                    saved.append(dest)
                send_msg(conn, {"type": "done", "ok": not errors, "received": len(saved), "errors": errors})
                secs = time.time() - start
                ev({"type": "done", "peer": peer, "name": name, "files": len(files), "bytes": total, "seconds": secs,
                    "speed": total / max(secs, 1e-6), "errors": errors, "folder": self.save_dir})
        except Exception as e:
            ev({"type": "failed", "peer": peer, "error": f"{type(e).__name__}: {e}"})
        finally:
            self.busy = False
