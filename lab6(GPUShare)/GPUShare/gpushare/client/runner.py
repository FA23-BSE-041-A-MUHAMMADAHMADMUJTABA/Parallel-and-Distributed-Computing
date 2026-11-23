"""Background worker that runs one job: pack -> upload -> stream progress -> download results."""
import os
import tempfile
import threading
import time

from PySide6.QtCore import QThread, Signal

from ..common.protocol import DEVICE_CPU_LOCAL, DEVICE_GPU_SERVER, human_bytes
from ..common.runtime import app_dir
from ..core import trainer
from . import datasets


class JobRunner(QThread):
    stage = Signal(str, float)      # text, 0..1 (negative = indeterminate)
    event = Signal(dict)            # training progress events
    log = Signal(str)
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, cfg, folder, device_label, client=None):
        super().__init__()
        self.cfg, self.folder, self.device_label, self.client = cfg, folder, device_label, client
        self._cancel = threading.Event()
        self._pause = threading.Event()
        self.job_id = None

    # controls ---------------------------------------------------------
    def cancel(self):
        self._cancel.set()
        self._pause.clear()
        if self.client and self.job_id:
            self.client.control(self.job_id, "cancel")

    def toggle_pause(self):
        if self._pause.is_set():
            self._pause.clear()
            if self.client and self.job_id:
                self.client.control(self.job_id, "resume")
            return False
        self._pause.set()
        if self.client and self.job_id:
            self.client.control(self.job_id, "pause")
        return True

    # main -------------------------------------------------------------
    def run(self):
        try:
            if self.device_label == DEVICE_CPU_LOCAL:
                self._run_local()
            else:
                self._run_remote()
        except trainer.Cancelled:
            self.failed.emit("Cancelled")
        except Exception as e:
            self.failed.emit("Cancelled" if "Cancelled" in str(e) else f"{type(e).__name__}: {e}")

    def _run_local(self):
        self.stage.emit("Loading images into memory", -1)
        X, y, classes = trainer.load_dataset(self.folder, int(self.cfg["image_size"]),
                                             progress=lambda d, n: self.stage.emit(f"Loading images {d:,} / {n:,}", d / n),
                                             cancel=self._cancel.is_set)
        self.log.emit(f"{len(X):,} images, {len(classes)} classes - training on this PC's CPU")
        self.stage.emit("Training on CPU (this PC)", -1)
        state, report = trainer.train(self.cfg, X, y, classes, "cpu", self.event.emit,
                                      cancel=self._cancel.is_set, paused=self._pause.is_set)
        out = app_dir("Results", f"local_{int(time.time())}")
        torch = trainer.torch_mod()
        torch.save({"state_dict": state, "classes": classes, "config": self.cfg}, os.path.join(out, "model.pt"))
        report.update(upload_seconds=0, upload_bytes=0, folder=out, device_label=self.device_label, job_id="local")
        self._save_report(out, report)
        self.finished_ok.emit(report)

    def _run_remote(self):
        c = self.client
        self.job_id = c.create_job(self.cfg)
        self.log.emit(f"job {self.job_id} created on the server")
        tmp = os.path.join(tempfile.gettempdir(), f"gpushare_{self.job_id}.zip")
        self.stage.emit("Packing dataset", -1)
        n = datasets.pack_zip(self.folder, tmp, lambda d, t: self.stage.emit(f"Packing dataset {d:,} / {t:,}", d / t),
                              cancel=self._cancel.is_set)
        self.log.emit(f"packed {n:,} images ({human_bytes(os.path.getsize(tmp))})")
        up = {}

        def prog(sent, total, speed):
            up["speed"] = speed
            self.stage.emit(f"Uploading {human_bytes(sent)} of {human_bytes(total)}  ·  {speed / 1e6:.0f} MB/s", sent / total)

        size, secs = c.upload(self.job_id, tmp, prog, cancel=self._cancel.is_set)
        os.remove(tmp)
        self.log.emit(f"upload finished: {human_bytes(size)} in {secs:.1f}s ({size / 1e6 / max(secs, 1e-6):.0f} MB/s)")
        c.start(self.job_id)
        result = None
        for ev in c.events(self.job_id):
            t = ev.get("type")
            if t == "stage":
                self.stage.emit(ev["text"], -1)
                self.log.emit(ev["text"])
            elif t in ("progress", "epoch"):
                self.event.emit(ev)
            elif t == "state" and ev.get("state") in ("failed", "cancelled"):
                raise RuntimeError(ev.get("error") or "Cancelled")
            elif t == "done":
                result = ev["report"]
        if result is None:
            raise RuntimeError("Server finished without a result")
        out = app_dir("Results", f"job_{self.job_id}")
        self.stage.emit("Downloading model and report", -1)
        c.download(self.job_id, "model", os.path.join(out, "model.pt"))
        c.download(self.job_id, "report", os.path.join(out, "report.json"))
        import json
        with open(os.path.join(out, "report.json"), encoding="utf-8") as f:
            report = json.load(f)
        report.update(upload_seconds=secs, upload_bytes=size, folder=out, device_label=self.device_label, job_id=self.job_id)
        self._save_report(out, report)
        self.log.emit(f"results saved to {out}")
        self.finished_ok.emit(report)

    @staticmethod
    def _save_report(out, report):
        import json
        with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
