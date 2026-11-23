"""Thin HTTP/WebSocket client for the GPUShare Server."""
import json
import time

import requests
from websockets.sync.client import connect


class GPUClient:
    def __init__(self, host, port=8765):
        self.base = f"http://{host}:{port}"
        self.ws_base = f"ws://{host}:{port}"
        self.s = requests.Session()
        self.s.trust_env = False   # never route LAN traffic through a system proxy

    def info(self):
        t = time.time()
        r = self.s.get(self.base + "/api/info", timeout=4)
        r.raise_for_status()
        d = r.json()
        d["latency_ms"] = (time.time() - t) * 1000
        return d

    def create_job(self, cfg):
        r = self.s.post(self.base + "/api/jobs", json=cfg, timeout=10)
        r.raise_for_status()
        return r.json()["job_id"]

    def upload(self, job_id, path, progress=None, cancel=lambda: False, chunk=4 * 1024 * 1024):
        """Stream the dataset zip to the server. Returns (bytes, seconds)."""
        import os
        total = os.path.getsize(path)
        t0 = time.time()

        def gen():
            sent = 0
            with open(path, "rb") as f:
                while True:
                    if cancel():
                        raise RuntimeError("Cancelled")
                    b = f.read(chunk)
                    if not b:
                        break
                    sent += len(b)
                    if progress:
                        progress(sent, total, sent / max(time.time() - t0, 1e-6))
                    yield b

        r = self.s.put(f"{self.base}/api/jobs/{job_id}/dataset", data=gen(), timeout=None,
                       headers={"Content-Type": "application/octet-stream"})
        r.raise_for_status()
        return total, time.time() - t0

    def start(self, job_id):
        self.s.post(f"{self.base}/api/jobs/{job_id}/start", timeout=10).raise_for_status()

    def control(self, job_id, action):
        try:
            self.s.post(f"{self.base}/api/jobs/{job_id}/{action}", timeout=5)
        except requests.RequestException:
            pass

    def events(self, job_id):
        """Generator yielding live events until the job finishes."""
        with connect(f"{self.ws_base}/ws/jobs/{job_id}", max_size=None, open_timeout=8) as ws:
            for msg in ws:
                yield json.loads(msg)

    def download(self, job_id, kind, dest):
        r = self.s.get(f"{self.base}/api/jobs/{job_id}/{kind}", stream=True, timeout=30)
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        return dest
