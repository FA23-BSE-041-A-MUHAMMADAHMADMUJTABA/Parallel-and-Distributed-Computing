"""GPUShare Server - desktop app for the computer that owns the GPU."""
import os
import subprocess
import sys
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QHeaderView, QPlainTextEdit, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from ..common.netutil import DiscoveryResponder, best_ip
from ..common.protocol import API_PORT, DISCOVERY_PORT, human_bytes, human_time
from ..common.runtime import app_dir, fix_streams, lower_priority
from ..common.shell import AppWindow, page_header, page_layout
from ..common.widgets import KV, Badge, Card, Metric, button, divider, icon, label
from .api import manager, server_info, start_api

STATE_BADGE = {"created": ("Created", "neutral"), "uploading": ("Receiving data", "info"), "queued": ("Queued", "warning"),
               "running": ("Training", "info"), "paused": ("Paused", "warning"), "done": ("Finished", "success"),
               "failed": ("Failed", "danger"), "cancelled": ("Cancelled", "neutral")}


def read_gpu_stats():
    """Utilization %, memory used/total MB, temperature C via nvidia-smi (None when unavailable)."""
    try:
        flags = 0x08000000 if os.name == "nt" else 0
        out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3,
                             creationflags=flags).stdout.strip().splitlines()[0]
        u, mu, mt, t = [float(x) for x in out.split(",")]
        return {"util": u, "mem_used": mu, "mem_total": mt, "temp": t}
    except Exception:
        return None


class ServerWindow(AppWindow):
    def __init__(self):
        super().__init__("GPUShare Server", "Server", [("Dashboard", "server"), ("Job queue", "list"), ("Activity log", "activity")])
        self.ip = best_ip()
        self.gpu = {}
        self.sidebar.badge.set("Listening", "success")
        self.sidebar.addr.setText(f"{self.ip}:{API_PORT}")
        self._log_i = 0
        self._build_dashboard()
        self._build_queue()
        self._build_log()
        self._poll_gpu()
        t = QTimer(self)
        t.timeout.connect(self.refresh)
        t.start(500)
        g = QTimer(self)
        g.timeout.connect(self._poll_gpu)
        g.start(2500)
        self.refresh()

    # ------------------------------------------------------------ pages
    def _build_dashboard(self):
        page = QWidget()
        v = page_layout(page)
        self.pause_btn = button("Pause")
        self.cancel_btn = button("Cancel job", "danger")
        open_btn = button("Open results folder", "secondary", "folder")
        self.pause_btn.clicked.connect(self._toggle_pause)
        self.cancel_btn.clicked.connect(lambda: manager.active and manager.control(manager.active, "cancel"))
        open_btn.clicked.connect(lambda: self._open(app_dir("jobs")))
        self.sub = label("Waiting for a client on the network. You can keep using this computer as usual.", "sub")
        h = page_header("Server dashboard", "", self.pause_btn, self.cancel_btn, open_btn)
        h.itemAt(0).layout().itemAt(1).widget().deleteLater()
        h.itemAt(0).layout().addWidget(self.sub)
        v.addLayout(h)
        row = QHBoxLayout()
        row.setSpacing(16)
        self.m_util, self.m_mem = Metric("GPU utilization", "-", "waiting"), Metric("GPU memory", "-", "")
        self.m_temp, self.m_ips = Metric("Temperature", "-", ""), Metric("Throughput", "0 img/s", "idle")
        for m in (self.m_util, self.m_mem, self.m_temp, self.m_ips):
            row.addWidget(m, 1)
        v.addLayout(row)
        cols = QHBoxLayout()
        cols.setSpacing(16)
        left, right = QVBoxLayout(), QVBoxLayout()
        left.setSpacing(16)
        right.setSpacing(16)
        # network
        net = Card("Network address")
        box = QFrame()
        box.setObjectName("panel")
        bl = QHBoxLayout(box)
        bl.setContentsMargins(16, 14, 16, 14)
        bl.addWidget(label(f"{self.ip} : {API_PORT}", "bigmono"))
        net.add(box)
        net.add(label("Clients find this server automatically. If a firewall blocks discovery, type this address into the Client app.", "caption", True))
        net.add(divider())
        net.add(KV("Discovery", f"Broadcast active (UDP {DISCOVERY_PORT})"))
        net.add(KV("Internet", "Not required"))
        left.addWidget(net)
        # active job
        self.job_card = Card("Active job")
        top = QHBoxLayout()
        self.job_title = label("No active job", "strong")
        self.job_badge = Badge("Idle", "neutral")
        top.addWidget(self.job_title)
        top.addStretch()
        top.addWidget(self.job_badge)
        self.job_card.addl(top)
        pr = QHBoxLayout()
        self.job_epoch = label("-", "sub")
        self.job_pct = label("0%", "strong")
        pr.addWidget(self.job_epoch)
        pr.addStretch()
        pr.addWidget(self.job_pct)
        self.job_card.addl(pr)
        from PySide6.QtWidgets import QProgressBar
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.job_card.add(self.bar)
        self.job_card.add(divider())
        self.kv_data, self.kv_el = KV("Dataset received", "-"), KV("Elapsed", "-")
        self.kv_eta, self.kv_loss = KV("Estimated finish", "-"), KV("Latest loss / accuracy", "-")
        for k in (self.kv_data, self.kv_el, self.kv_eta, self.kv_loss):
            self.job_card.add(k)
        left.addWidget(self.job_card, 1)
        # gpu + queue
        gc = Card("Graphics card")
        info = server_info()["gpu"]
        gc.add(KV("Model", info.get("name", "-")))
        gc.add(KV("Video memory", f"{info.get('memory_gb', 0)} GB" if info.get("available") else "-"))
        self.gpu_note = label("", "caption", True)
        gc.add(self.gpu_note)
        if not info.get("available"):
            self.gpu_note.setText("No CUDA GPU detected. Jobs asking for the GPU will run on the CPU instead.")
        right.addWidget(gc)
        self.mini_q = Card("Job queue")
        self.mini_q_body = QVBoxLayout()
        self.mini_q_body.setSpacing(8)
        self.mini_q.addl(self.mini_q_body)
        right.addWidget(self.mini_q)
        note = QFrame()
        note.setObjectName("note")
        nl = QHBoxLayout(note)
        nl.setContentsMargins(16, 14, 16, 14)
        ic = label("")
        ic.setPixmap(icon("info", "#1F5FA8", 18).pixmap(18, 18))
        ic.setAlignment(Qt.AlignTop)
        nl.addWidget(ic)
        nl.addWidget(label("Training runs at lower priority and in the background, so your own apps stay responsive.", "caption", True), 1)
        right.addWidget(note)
        right.addStretch()
        cols.addLayout(left, 1)
        rw = QWidget()
        rw.setFixedWidth(380)
        rw.setLayout(right)
        right.setContentsMargins(0, 0, 0, 0)
        cols.addWidget(rw)
        v.addLayout(cols, 1)
        self.add_page(page)

    def _build_queue(self):
        page = QWidget()
        v = page_layout(page)
        v.addLayout(page_header("Job queue", "Every job received since this server started."))
        card = Card()
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Job", "Client", "Model", "Device", "State"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        card.add(self.table, 1)
        v.addWidget(card, 1)
        self.add_page(page)

    def _build_log(self):
        page = QWidget()
        v = page_layout(page)
        v.addLayout(page_header("Activity log", "What the server is doing, newest at the bottom."))
        card = Card()
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        card.add(self.log_view, 1)
        v.addWidget(card, 1)
        self.add_page(page)

    # ------------------------------------------------------------ behaviour
    def _open(self, path):
        try:
            if os.name == "nt":
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception:
            pass

    def _toggle_pause(self):
        j = manager.active
        if j:
            manager.control(j, "resume" if j.state == "paused" else "pause")

    def _poll_gpu(self):
        def work():
            self.gpu = read_gpu_stats() or {}
        threading.Thread(target=work, daemon=True).start()

    def refresh(self):
        j = manager.active
        g = self.gpu
        if g:
            self.m_util.set(f"{g['util']:.0f}%", "NVIDIA GPU")
            self.m_mem.set(f"{g['mem_used'] / 1024:.1f} GB", f"of {g['mem_total'] / 1024:.0f} GB")
            self.m_temp.set(f"{g['temp']:.0f} °C", "")
        else:
            self.m_util.set("-", "nvidia-smi not available")
            self.m_mem.set("-", "")
            self.m_temp.set("-", "")
        self.pause_btn.setEnabled(bool(j))
        self.cancel_btn.setEnabled(bool(j))
        if j:
            text, kind = STATE_BADGE.get(j.state, (j.state, "neutral"))
            last = j.last or {}
            self.job_title.setText(f"{j.cfg.get('model')} · image size {j.cfg.get('image_size')} · batch {j.cfg.get('batch_size')}")
            self.job_badge.set(text, kind)
            self.sub.setText(f"Job {j.id} from {j.owner} is running.")
            self.sidebar.badge.set("Training" if j.state == "running" else text, kind)
            self.pause_btn.setText("Resume" if j.state == "paused" else "Pause")
            if last:
                self.job_epoch.setText(f"Epoch {last['epoch']} of {last['epochs']}")
                self.job_pct.setText(f"{last['fraction'] * 100:.0f}%")
                self.bar.setValue(int(last["fraction"] * 1000))
                self.kv_el.set(human_time(last["elapsed"]))
                self.kv_eta.set("about " + human_time(last["eta"]))
                self.kv_loss.set(f"{last['loss']:.3f} / {last['acc'] * 100:.1f}%")
                self.m_ips.set(f"{last['ips']:,.0f} img/s", f"epoch {last['epoch']} of {last['epochs']}")
            else:
                self.job_epoch.setText("Preparing data")
            self.kv_data.set(f"{human_bytes(j.bytes_received)} at {j.bytes_received / 1e6 / max(j.upload_seconds, 1e-6):.0f} MB/s")
        else:
            self.job_title.setText("No active job")
            self.job_badge.set("Idle", "neutral")
            self.sub.setText("Waiting for a client on the network. You can keep using this computer as usual.")
            self.sidebar.badge.set("Listening", "success")
            self.pause_btn.setText("Pause")
            self.m_ips.set("0 img/s", "idle")
        jobs = sorted(manager.jobs.values(), key=lambda x: x.created, reverse=True)
        # mini queue
        while self.mini_q_body.count():
            w = self.mini_q_body.takeAt(0).widget()
            if w:
                w.deleteLater()
        if not jobs:
            self.mini_q_body.addWidget(label("No jobs yet. Jobs sent from a client appear here.", "caption", True))
        for jb in jobs[:4]:
            row = QWidget()
            hl = QHBoxLayout(row)
            hl.setContentsMargins(0, 0, 0, 0)
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(f"Job {jb.id}", "strong"))
            col.addWidget(label(jb.owner, "faint"))
            hl.addLayout(col)
            hl.addStretch()
            t, k = STATE_BADGE.get(jb.state, (jb.state, "neutral"))
            hl.addWidget(Badge(t, k))
            self.mini_q_body.addWidget(row)
        # table
        self.table.setRowCount(len(jobs))
        for r, jb in enumerate(jobs):
            for c, val in enumerate([f"Job {jb.id}", jb.owner, jb.cfg.get("model", ""), jb.cfg.get("device", ""), STATE_BADGE.get(jb.state, (jb.state,))[0]]):
                self.table.setItem(r, c, QTableWidgetItem(str(val)))
        # log
        while self._log_i < len(manager.logs):
            self.log_view.appendPlainText(manager.logs[self._log_i])
            self._log_i += 1


def main():
    fix_streams()
    lower_priority()
    app = QApplication(sys.argv)
    app.setApplicationName("GPUShare Server")
    try:
        start_api(API_PORT)
    except OSError as e:
        print("API start failed:", e)
    DiscoveryResponder(server_info).start()
    win = ServerWindow()
    win.show()
    manager.log(f"server ready on {win.ip}:{API_PORT}")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
