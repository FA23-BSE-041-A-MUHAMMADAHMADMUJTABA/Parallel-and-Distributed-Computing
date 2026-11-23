"""Job queue + background worker. One job trains at a time; others wait in the queue."""
import json
import os
import queue
import shutil
import threading
import time
import zipfile

from ..common.runtime import app_dir
from ..core import trainer


class Job:
    def __init__(self, job_id, cfg, owner):
        self.id, self.cfg, self.owner = job_id, cfg, owner
        self.state = "created"      # created, uploading, queued, running, paused, done, failed, cancelled
        self.dir = app_dir("jobs", f"job_{job_id}")
        self.zip_path = os.path.join(self.dir, "dataset.zip")
        self.events = []            # progress events; clients stream them over WebSocket
        self.last = {}
        self.bytes_received = 0
        self.upload_seconds = 0.0
        self.error = ""
        self.report = None
        self.created = time.time()
        self.cancel_flag = threading.Event()
        self.pause_flag = threading.Event()

    def emit(self, ev):
        ev = dict(ev)
        ev["job"] = self.id
        self.events.append(ev)
        if ev.get("type") == "progress":
            self.last = ev

    def summary(self):
        return {"id": self.id, "state": self.state, "owner": self.owner, "model": self.cfg.get("model"),
                "device": self.cfg.get("device"), "bytes_received": self.bytes_received,
                "error": self.error, "last": self.last, "report": self.report}


class JobManager:
    def __init__(self):
        self.jobs = {}
        self.q = queue.Queue()
        self.logs = []
        self.counter = int(time.time()) % 100000
        self.lock = threading.Lock()
        self.active = None
        threading.Thread(target=self._worker, daemon=True).start()

    def log(self, msg):
        self.logs.append(f"{time.strftime('%H:%M:%S')}  {msg}")
        self.logs[:] = self.logs[-500:]

    def create(self, cfg, owner):
        with self.lock:
            self.counter += 1
            job = Job(f"{self.counter:04d}", cfg, owner)
        self.jobs[job.id] = job
        self.log(f"job {job.id} created by {owner} ({cfg.get('model')}, {cfg.get('device')})")
        return job

    def enqueue(self, job):
        job.state = "queued"
        self.q.put(job.id)
        self.log(f"job {job.id} queued")

    def control(self, job, action):
        if action == "cancel":
            job.cancel_flag.set()
            job.pause_flag.clear()
            if job.state in ("created", "uploading", "queued"):
                job.state = "cancelled"
                job.emit({"type": "state", "state": "cancelled"})
        elif action == "pause" and job.state == "running":
            job.pause_flag.set()
            job.state = "paused"
            job.emit({"type": "state", "state": "paused"})
        elif action == "resume" and job.state == "paused":
            job.pause_flag.clear()
            job.state = "running"
            job.emit({"type": "state", "state": "running"})
        self.log(f"job {job.id}: {action}")

    # ----------------------------------------------------------- worker
    def _worker(self):
        while True:
            jid = self.q.get()
            job = self.jobs.get(jid)
            if not job or job.state == "cancelled":
                continue
            self.active = job
            try:
                self._run(job)
            except trainer.Cancelled:
                job.state = "cancelled"
                job.emit({"type": "state", "state": "cancelled"})
                self.log(f"job {job.id} cancelled")
            except Exception as e:  # report every failure to the client
                job.state, job.error = "failed", f"{type(e).__name__}: {e}"
                job.emit({"type": "state", "state": "failed", "error": job.error})
                self.log(f"job {job.id} failed: {job.error}")
            finally:
                self.active = None
                shutil.rmtree(os.path.join(job.dir, "data"), ignore_errors=True)

    def _run(self, job):
        torch = trainer.torch_mod()
        want_gpu = job.cfg.get("device") == "gpu"
        device = "cuda" if (want_gpu and torch.cuda.is_available()) else "cpu"
        if want_gpu and device == "cpu":
            self.log(f"job {job.id}: no CUDA GPU, falling back to CPU")
        job.state = "running"
        job.emit({"type": "state", "state": "running", "device": device})
        data_dir = os.path.join(job.dir, "data")
        shutil.rmtree(data_dir, ignore_errors=True)
        job.emit({"type": "stage", "text": "Unpacking dataset"})
        with zipfile.ZipFile(job.zip_path) as z:
            z.extractall(data_dir)
        job.emit({"type": "stage", "text": "Loading images into memory"})
        X, y, classes = trainer.load_dataset(
            data_dir, int(job.cfg.get("image_size", 32)),
            progress=lambda d, n: job.emit({"type": "stage", "text": f"Loading images {d:,} / {n:,}"}),
            cancel=job.cancel_flag.is_set)
        self.log(f"job {job.id}: {len(X):,} images, {len(classes)} classes on {device}")
        job.emit({"type": "stage", "text": f"Training on {device.upper()}"})
        state, report = trainer.train(job.cfg, X, y, classes, device, job.emit,
                                      cancel=job.cancel_flag.is_set, paused=job.pause_flag.is_set)
        report["upload_seconds"] = job.upload_seconds
        report["upload_bytes"] = job.bytes_received
        torch.save({"state_dict": state, "classes": classes, "config": job.cfg}, os.path.join(job.dir, "model.pt"))
        with open(os.path.join(job.dir, "report.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        job.report = {k: report[k] for k in ("test_accuracy", "train_seconds", "images_per_second", "device", "params")}
        job.state = "done"
        job.emit({"type": "done", "report": job.report})
        self.log(f"job {job.id} finished: acc {report['test_accuracy']:.1%} in {report['train_seconds']:.0f}s")
