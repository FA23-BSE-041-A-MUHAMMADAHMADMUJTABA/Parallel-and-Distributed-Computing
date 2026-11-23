"""GPUShare Client - desktop app for the computer that owns the dataset."""
import os
import shutil
import sys
import time

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit,
                               QMessageBox, QPlainTextEdit, QProgressBar, QSpinBox, QVBoxLayout, QWidget)

from ..common.netutil import discover_servers
from ..common.protocol import (API_PORT, DEVICE_CHOICES, DEVICE_CPU_LOCAL, DEVICE_CPU_SERVER, DEVICE_GPU_SERVER,
                               MODEL_CHOICES, human_bytes, human_time)
from ..common.runtime import app_dir, fix_streams
from ..common.shell import AppWindow, page_header, page_layout
from ..common.theme import T
from ..common.widgets import (KV, Badge, BarCompare, Card, Legend, LineChart, Metric, OptionCard, Segmented, button,
                              divider, icon, label, repolish)
from ..core import trainer
from . import datasets, history
from .api_client import GPUClient
from .runner import JobRunner


class Task(QThread):
    done = Signal(object)
    error = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn())
        except Exception as e:
            self.error.emit(f"{type(e).__name__}: {e}")


class SampleWorker(QThread):
    progress = Signal(int, int)
    done = Signal(str)

    def __init__(self, folder):
        super().__init__()
        self.folder = folder

    def run(self):
        datasets.generate_sample(self.folder, 100_000, lambda d, n: self.progress.emit(d, n))
        self.done.emit(self.folder)


class ServerRow(QFrame):
    clicked = Signal(dict)

    def __init__(self, info):
        super().__init__()
        self.info = info
        self.setObjectName("serverrow")
        self.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 12, 14, 12)
        h.setSpacing(14)
        ib = QFrame()
        ib.setObjectName("panel")
        ib.setFixedSize(40, 40)
        il = QVBoxLayout(ib)
        il.setContentsMargins(0, 0, 0, 0)
        ic = label("")
        ic.setPixmap(icon("server", T["text2"], 20).pixmap(20, 20))
        ic.setAlignment(Qt.AlignCenter)
        il.addWidget(ic)
        h.addWidget(ib)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label(info.get("name", "Server"), "strong"))
        col.addWidget(label(f"{info['ip']} : {info.get('port', API_PORT)}", "mono"))
        h.addLayout(col, 1)
        g = info.get("gpu", {})
        h.addWidget(label(f"{g.get('name', '-')} · {g.get('memory_gb', 0)} GB" if g.get("available") else "CPU only", "caption"))
        busy = info.get("busy")
        h.addWidget(Badge("Busy" if busy else "Ready", "warning" if busy else "success"))
        self.setProperty("selected", False)

    def set_selected(self, on):
        self.setProperty("selected", on)
        repolish(self)

    def mousePressEvent(self, e):
        self.clicked.emit(self.info)


# ================================================================== pages
class ConnectPage(QWidget):
    connected = Signal(object, dict)

    def __init__(self):
        super().__init__()
        v = page_layout(self)
        self.rescan_btn = button("Rescan network")
        self.rescan_btn.clicked.connect(self.scan)
        v.addLayout(page_header("Connect to a GPU server", "Servers on your direct Ethernet link appear here automatically. No internet is needed.", self.rescan_btn))
        cols = QHBoxLayout()
        cols.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(20)
        self.list_card = Card("Servers found on this network")
        self.list_box = QVBoxLayout()
        self.list_box.setSpacing(10)
        self.list_card.addl(self.list_box)
        self.status = label("", "caption")
        self.list_card.add(self.status)
        left.addWidget(self.list_card)
        man = Card("Connect manually")
        man.add(label("If discovery is blocked by a firewall, enter the address shown on the Server app.", "caption", True))
        row = QHBoxLayout()
        row.setSpacing(12)
        c1, c2 = QVBoxLayout(), QVBoxLayout()
        c1.setSpacing(6), c2.setSpacing(6)
        c1.addWidget(label("Server address", "label"))
        self.addr = QLineEdit()
        self.addr.setPlaceholderText("for example 192.168.1.20")
        c1.addWidget(self.addr)
        c2.addWidget(label("Port", "label"))
        self.port = QLineEdit(str(API_PORT))
        self.port.setFixedWidth(100)
        c2.addWidget(self.port)
        go = button("Connect", "primary")
        go.clicked.connect(lambda: self.connect_to(self.addr.text().strip(), int(self.port.text() or API_PORT)))
        row.addLayout(c1, 1)
        row.addLayout(c2)
        row.addWidget(go, 0, Qt.AlignBottom)
        man.addl(row)
        left.addWidget(man)
        left.addStretch()
        right = QVBoxLayout()
        right.setSpacing(20)
        conn = Card("Connection")
        self.k_link, self.k_lat = KV("Link", "Not connected"), KV("Latency", "-")
        self.k_net, self.k_speed, self.k_gpu = KV("Internet", "Not required"), KV("Last transfer", "-"), KV("Server GPU", "-")
        for k in (self.k_link, self.k_lat, self.k_net, self.k_speed, self.k_gpu):
            conn.add(k)
        right.addWidget(conn)
        note = QFrame()
        note.setObjectName("note")
        nl = QHBoxLayout(note)
        nl.setContentsMargins(16, 14, 16, 14)
        ic = label("")
        ic.setPixmap(icon("info", "#1F5FA8", 18).pixmap(18, 18))
        ic.setAlignment(Qt.AlignTop)
        nl.addWidget(ic)
        nl.addWidget(label("Direct LAN mode. Plug the cable into both computers and start the Server app. The client finds it on its own.", "caption", True), 1)
        right.addWidget(note)
        right.addStretch()
        cols.addLayout(left, 1)
        rw = QWidget()
        rw.setFixedWidth(340)
        rw.setLayout(right)
        right.setContentsMargins(0, 0, 0, 0)
        cols.addWidget(rw)
        v.addLayout(cols, 1)
        self.rows = []
        self._task = None
        self.scan()

    def scan(self):
        self.status.setText("Searching the network ...")
        self.rescan_btn.setEnabled(False)
        self._task = Task(discover_servers)
        self._task.done.connect(self._found)
        self._task.error.connect(lambda e: self.status.setText(e))
        self._task.start()

    def _found(self, servers):
        self.rescan_btn.setEnabled(True)
        while self.list_box.count():
            w = self.list_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.rows = []
        if not servers:
            self.status.setText("No server found yet. Start the Server app on the GPU computer, check the cable, or connect manually below.")
            return
        self.status.setText(f"{len(servers)} server(s) found. Click one to connect.")
        for s in servers:
            r = ServerRow(s)
            r.clicked.connect(lambda info: self.connect_to(info["ip"], info.get("port", API_PORT)))
            self.list_box.addWidget(r)
            self.rows.append(r)

    def connect_to(self, host, port):
        if not host:
            return
        self.status.setText(f"Connecting to {host} ...")
        client = GPUClient(host, port)
        self._task = Task(client.info)
        self._task.done.connect(lambda info: self._ok(client, host, info))
        self._task.error.connect(lambda e: self.status.setText(f"Could not connect to {host}:{port}. {e}"))
        self._task.start()

    def _ok(self, client, host, info):
        info["ip"] = host
        for r in self.rows:
            r.set_selected(r.info["ip"] == host)
        g = info.get("gpu", {})
        self.k_link.set("Direct LAN")
        self.k_lat.set(f"{info['latency_ms']:.1f} ms")
        self.k_gpu.set(g.get("name", "-") if g.get("available") else "CPU only")
        self.status.setText(f"Connected to {info.get('name', host)}.")
        self.connected.emit(client, info)

    def set_speed(self, mbps):
        self.k_speed.set(f"{mbps:.0f} MB/s")


class NewJobPage(QWidget):
    submit = Signal(dict, str, str)

    def __init__(self):
        super().__init__()
        self.model = MODEL_CHOICES[1][0]
        v = page_layout(self, 16)
        v.addLayout(page_header("New training job", "Choose the data, the model and the parameters, then send everything to the GPU server."))
        cols = QHBoxLayout()
        cols.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(16)
        # dataset
        ds = Card("1   Dataset")
        ds.add(label("Dataset folder (one sub-folder per class, for example cats/ dogs/)", "label"))
        pr = QHBoxLayout()
        pr.setSpacing(12)
        self.path = QLineEdit()
        self.path.setPlaceholderText("Select a folder with images")
        self.path.editingFinished.connect(self.scan)
        pr.addWidget(self.path, 1)
        b = button("Browse folder", "secondary", "folder")
        b.clicked.connect(self.browse)
        pr.addWidget(b)
        g = button("Create sample (100k)")
        g.clicked.connect(self.make_sample)
        pr.addWidget(g)
        ds.addl(pr)
        st = QHBoxLayout()
        st.setSpacing(12)
        self.stats = {}
        for k in ("Images", "Classes", "Total size", "Format"):
            f = QFrame()
            f.setObjectName("panel")
            fl = QVBoxLayout(f)
            fl.setContentsMargins(12, 10, 12, 10)
            fl.setSpacing(2)
            fl.addWidget(label(k, "caption"))
            val = label("-", "heading")
            fl.addWidget(val)
            self.stats[k] = val
            st.addWidget(f, 1)
        ds.addl(st)
        self.ds_msg = label("", "caption")
        ds.add(self.ds_msg)
        left.addWidget(ds)
        # model
        md = Card("2   CNN model")
        mr = QHBoxLayout()
        mr.setSpacing(12)
        self.opts = {}
        for name, sub in MODEL_CHOICES:
            o = OptionCard(name, sub)
            o.clicked.connect(lambda n=name: self.pick(n))
            mr.addWidget(o, 1)
            self.opts[name] = o
        md.addl(mr)
        left.addWidget(md)
        # parameters
        pm = Card("3   Parameters")
        grid = QHBoxLayout()
        grid.setSpacing(12)
        self.epochs, self.batch = QSpinBox(), QSpinBox()
        self.epochs.setRange(1, 500), self.epochs.setValue(10)
        self.batch.setRange(8, 4096), self.batch.setValue(128), self.batch.setSingleStep(32)
        self.epochs.setButtonSymbols(QSpinBox.NoButtons), self.batch.setButtonSymbols(QSpinBox.NoButtons)
        self.lr = QLineEdit("0.001")
        self.size = QComboBox()
        self.size.addItems(["32 x 32", "48 x 48", "64 x 64"])
        for name, w in (("Epochs", self.epochs), ("Batch size", self.batch), ("Learning rate", self.lr), ("Image size", self.size)):
            c = QVBoxLayout()
            c.setSpacing(6)
            c.addWidget(label(name, "label"))
            c.addWidget(w)
            grid.addLayout(c, 1)
        pm.addl(grid)
        pm.add(label("Run on", "label"))
        self.seg = Segmented(DEVICE_CHOICES)
        pm.add(self.seg)
        left.addWidget(pm)
        left.addStretch()
        # summary
        right = QVBoxLayout()
        sm = Card("Job summary")
        self.s = {k: KV(k, "-") for k in ("Dataset", "Model", "Epochs", "Batch size", "Device")}
        for k in self.s.values():
            sm.add(k)
        sm.add(divider())
        self.s_up, self.s_eta = KV("Upload size", "-"), KV("Estimated transfer", "-")
        sm.add(self.s_up)
        sm.add(self.s_eta)
        self.send = button("Send Training Request", "primary")
        self.send.clicked.connect(self.go)
        sm.add(self.send)
        sm.add(label("The server starts training as soon as the upload finishes. You can keep using this PC.", "caption", True))
        right.addWidget(sm)
        right.addStretch()
        cols.addLayout(left, 1)
        rw = QWidget()
        rw.setFixedWidth(340)
        rw.setLayout(right)
        right.setContentsMargins(0, 0, 0, 0)
        cols.addWidget(rw)
        v.addLayout(cols, 1)
        self.count, self.bytes = 0, 0
        self.pick(self.model)
        for w in (self.epochs, self.batch):
            w.valueChanged.connect(self.refresh)
        self.size.currentIndexChanged.connect(self.refresh)
        self.seg.changed.connect(self.refresh)
        self._task = None
        self._sample = None

    def pick(self, name):
        self.model = name
        for n, o in self.opts.items():
            o.set_selected(n == name)
        self.refresh()

    def refresh(self, *_):
        self.s["Dataset"].set(f"{self.count:,} images" if self.count else "-")
        self.s["Model"].set(self.model)
        self.s["Epochs"].set(self.epochs.value())
        self.s["Batch size"].set(self.batch.value())
        self.s["Device"].set(DEVICE_CHOICES[self.seg.idx])
        self.s_up.set(human_bytes(self.bytes) if self.bytes else "-")
        self.s_eta.set(f"about {human_time(self.bytes / 100e6)}" if self.bytes and self.seg.idx != 2 else "not needed" if self.seg.idx == 2 else "-")

    def browse(self):
        d = QFileDialog.getExistingDirectory(self, "Select dataset folder")
        if d:
            self.path.setText(d)
            self.scan()

    def scan(self):
        p = self.path.text().strip()
        if not os.path.isdir(p):
            return
        self.ds_msg.setText("Scanning folder ...")
        self._task = Task(lambda: trainer.scan_folder(p))
        self._task.done.connect(self._scanned)
        self._task.error.connect(lambda e: self.ds_msg.setText(e))
        self._task.start()

    def _scanned(self, res):
        n, classes, size = res
        self.count, self.bytes = n, size
        self.stats["Images"].setText(f"{n:,}")
        self.stats["Classes"].setText(str(len(classes)))
        self.stats["Total size"].setText(human_bytes(size))
        self.stats["Format"].setText("JPEG / PNG")
        self.ds_msg.setText("" if n else "No images found. Expected sub-folders such as dataset/cats/*.jpg")
        self.refresh()

    def make_sample(self):
        d = QFileDialog.getExistingDirectory(self, "Choose where to create the sample dataset")
        if not d:
            return
        target = os.path.join(d, "gpushare_sample_100k")
        self._sample = SampleWorker(target)
        self._sample.progress.connect(lambda a, b: self.ds_msg.setText(f"Creating sample images {a:,} / {b:,} ..."))
        self._sample.done.connect(lambda f: (self.path.setText(f), self.scan()))
        self._sample.start()

    def go(self):
        p = self.path.text().strip()
        if not os.path.isdir(p) or not self.count:
            QMessageBox.information(self, "Dataset needed", "Please choose a dataset folder that contains images in class sub-folders.")
            return
        try:
            lr = float(self.lr.text())
        except ValueError:
            QMessageBox.information(self, "Learning rate", "Learning rate must be a number such as 0.001.")
            return
        size = int(self.size.currentText().split()[0])
        label_ = DEVICE_CHOICES[self.seg.idx]
        cfg = {"model": self.model, "epochs": self.epochs.value(), "batch_size": self.batch.value(), "lr": lr,
               "image_size": size, "device": "gpu" if label_ == DEVICE_GPU_SERVER else "cpu"}
        self.submit.emit(cfg, p, label_)


class MonitorPage(QWidget):
    pause_clicked = Signal()
    cancel_clicked = Signal()

    def __init__(self):
        super().__init__()
        v = page_layout(self)
        self.pause_btn = button("Pause")
        self.cancel_btn = button("Cancel job", "danger")
        self.pause_btn.clicked.connect(self.pause_clicked)
        self.cancel_btn.clicked.connect(self.cancel_clicked)
        self.sub = label("No job running", "sub")
        h = page_header("Live monitor", "", self.pause_btn, self.cancel_btn)
        h.itemAt(0).layout().itemAt(1).widget().deleteLater()
        h.itemAt(0).layout().addWidget(self.sub)
        v.addLayout(h)
        pc = Card("Training progress", 10)
        top = QHBoxLayout()
        self.badge = Badge("Idle", "neutral")
        self.stage = label("Waiting for a job", "sub")
        self.eta = label("", "strong")
        top.addWidget(self.badge)
        top.addSpacing(8)
        top.addWidget(self.stage)
        top.addStretch()
        top.addWidget(self.eta)
        pc.addl(top)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        pc.add(self.bar)
        v.addWidget(pc)
        mr = QHBoxLayout()
        mr.setSpacing(16)
        self.m_loss, self.m_acc = Metric("Loss", "-", ""), Metric("Accuracy", "-", "validation")
        self.m_ips, self.m_el = Metric("Throughput", "-", ""), Metric("Elapsed", "-", "")
        for m in (self.m_loss, self.m_acc, self.m_ips, self.m_el):
            mr.addWidget(m, 1)
        v.addLayout(mr)
        cr = QHBoxLayout()
        cr.setSpacing(16)
        self.c_loss, self.c_acc = LineChart("{:.2f}"), LineChart("{:.0%}")
        for title, ch in (("Loss", self.c_loss), ("Accuracy", self.c_acc)):
            c = Card(title)
            c.add(Legend([("Train", T["gpu"], False), ("Validation", T["cpu"], True)]))
            c.add(ch, 1)
            cr.addWidget(c, 1)
        v.addLayout(cr, 1)
        lg = Card("Activity log", 8)
        self.logv = QPlainTextEdit()
        self.logv.setReadOnly(True)
        self.logv.setFixedHeight(110)
        lg.add(self.logv)
        v.addWidget(lg)
        self.reset(10)

    def reset(self, epochs):
        self.epochs = epochs
        self.tl, self.ta, self.vl, self.va = [], [], [], []
        self.bar.setValue(0)
        self.logv.clear()
        self.m_loss.set("-", ""), self.m_acc.set("-", "validation"), self.m_ips.set("-", ""), self.m_el.set("-", "")
        self._plot()

    def _plot(self):
        self.c_loss.set_series([("Train", self.tl, T["gpu"], False), ("Validation", self.vl, T["cpu"], True)], self.epochs)
        self.c_acc.set_series([("Train", self.ta, T["gpu"], False), ("Validation", self.va, T["cpu"], True)], self.epochs)

    def start(self, desc, kind, epochs):
        self.reset(epochs)
        self.sub.setText(desc)
        self.badge.set(kind, "info")
        self.pause_btn.setEnabled(True)
        self.cancel_btn.setEnabled(True)
        self.pause_btn.setText("Pause")

    def on_stage(self, text, frac):
        self.stage.setText(text)
        if frac >= 0:
            self.bar.setValue(int(frac * 1000))

    def on_log(self, text):
        self.logv.appendPlainText(f"{time.strftime('%H:%M:%S')}  {text}")

    def on_event(self, ev):
        if ev["type"] == "progress":
            x = ev["epoch"] - 1 + ev["batch"] / ev["batches"]
            if not self.tl or x - self.tl[-1][0] > self.epochs / 300:
                self.tl.append((x, ev["loss"]))
                self.ta.append((x, ev["acc"]))
            self.m_loss.set(f"{ev['loss']:.3f}", f"epoch {ev['epoch']} of {ev['epochs']}")
            self.m_acc.set(f"{(ev['val_acc'] or ev['acc']) * 100:.1f}%", "validation" if ev["val_acc"] else "training")
            self.m_ips.set(f"{ev['ips']:,.0f} img/s", "")
            self.m_el.set(human_time(ev["elapsed"]), "")
            self.bar.setValue(int(ev["fraction"] * 1000))
            self.stage.setText(f"Epoch {ev['epoch']} of {ev['epochs']} · batch {ev['batch']} / {ev['batches']}")
            self.eta.setText(f"Time left about {human_time(ev['eta'])}")
        else:
            self.vl.append((ev["epoch"], ev["val_loss"]))
            self.va.append((ev["epoch"], ev["val_acc"]))
            self.on_log(f"epoch {ev['epoch']}: loss {ev['loss']:.3f}, validation accuracy {ev['val_acc'] * 100:.1f}%")
        self._plot()

    def finish(self, text, kind):
        self.badge.set(text, kind)
        self.eta.setText("")
        self.pause_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)


class ResultsPage(QWidget):
    def __init__(self):
        super().__init__()
        v = page_layout(self)
        self.save_report, self.save_model = button("Save report"), button("Download model (.pt)", "primary")
        self.save_report.clicked.connect(lambda: self._save("report.json", "Save report"))
        self.save_model.clicked.connect(lambda: self._save("model.pt", "Save model"))
        self.sub = label("Run a job to see results here.", "sub")
        h = page_header("Results", "", self.save_report, self.save_model)
        h.itemAt(0).layout().itemAt(1).widget().deleteLater()
        h.itemAt(0).layout().addWidget(self.sub)
        v.addLayout(h)
        mr = QHBoxLayout()
        mr.setSpacing(16)
        self.m_acc, self.m_time = Metric("Test accuracy", "-", ""), Metric("Training time", "-", "")
        self.m_tr, self.m_model = Metric("Dataset transfer", "-", ""), Metric("Model file", "-", "")
        for m in (self.m_acc, self.m_time, self.m_tr, self.m_model):
            mr.addWidget(m, 1)
        v.addLayout(mr)
        row = QHBoxLayout()
        row.setSpacing(16)
        cmp = Card("CPU vs GPU training time")
        cmp.add(label("Latest run for each device. Shorter is better.", "caption"))
        self.bars = BarCompare()
        cmp.add(self.bars, 1)
        self.speed = QFrame()
        self.speed.setObjectName("good")
        sl = QHBoxLayout(self.speed)
        sl.setContentsMargins(14, 12, 14, 12)
        self.speed_t = label("", "good", True)
        sl.addWidget(self.speed_t)
        cmp.add(self.speed)
        self.speed.hide()
        row.addWidget(cmp, 1)
        hc = Card("Experiment history")
        hc.setFixedWidth(470)
        self.hist = QGridLayout()
        self.hist.setHorizontalSpacing(14)
        self.hist.setVerticalSpacing(8)
        hc.addl(self.hist)
        hc.v.addStretch()
        row.addWidget(hc)
        v.addLayout(row, 1)
        self.folder = None
        self.refresh()

    def show_report(self, r):
        self.folder = r.get("folder")
        self.sub.setText(f"Job {r.get('job_id', '')} finished · {r['model']} · {r['images']:,} images · {r.get('device_label', '')}")
        self.m_acc.set(f"{r['test_accuracy'] * 100:.1f}%", f"{r['epochs']} epochs")
        self.m_time.set(human_time(r["train_seconds"]), r.get("device_label", ""))
        if r.get("upload_seconds"):
            self.m_tr.set(f"{r['upload_bytes'] / 1e6 / r['upload_seconds']:.0f} MB/s", f"{human_bytes(r['upload_bytes'])} in {r['upload_seconds']:.0f} s")
        else:
            self.m_tr.set("-", "no transfer (local)")
        mp = os.path.join(self.folder or "", "model.pt")
        self.m_model.set(human_bytes(os.path.getsize(mp)) if os.path.exists(mp) else "-", r["model"])
        history.add({"job": r.get("job_id"), "device": r.get("device_label"), "seconds": r["train_seconds"],
                     "acc": r["test_accuracy"], "ips": r["images_per_second"], "model": r["model"]})
        self.refresh()

    def refresh(self):
        h = history.load()
        latest = {}
        for e in h:
            latest[e["device"]] = e
        colors = {DEVICE_CPU_LOCAL: T["cpu"], DEVICE_CPU_SERVER: T["violet"], DEVICE_GPU_SERVER: T["gpu"]}
        order = [DEVICE_CPU_LOCAL, DEVICE_CPU_SERVER, DEVICE_GPU_SERVER]
        self.bars.set_rows([(d, latest[d]["seconds"], colors[d], human_time(latest[d]["seconds"])) for d in order if d in latest])
        g, cl, cs = latest.get(DEVICE_GPU_SERVER), latest.get(DEVICE_CPU_LOCAL), latest.get(DEVICE_CPU_SERVER)
        parts = []
        if g and cl:
            parts.append(f"{cl['seconds'] / g['seconds']:.1f}x faster than CPU on this PC")
        if g and cs:
            parts.append(f"{cs['seconds'] / g['seconds']:.1f}x faster than CPU on the server")
        self.speed.setVisible(bool(parts))
        if parts:
            self.speed_t.setText("GPU on the server was " + " and ".join(parts) + ".")
        while self.hist.count():
            w = self.hist.takeAt(0).widget()
            if w:
                w.deleteLater()
        for c, t in enumerate(("Job", "Device", "Time", "Accuracy")):
            self.hist.addWidget(label(t, "faint"), 0, c)
        for r, e in enumerate(reversed(h[-8:]), 1):
            vals = (f"Job {e.get('job')}", e.get("device", ""), human_time(e["seconds"]), f"{e['acc'] * 100:.1f}%")
            for c, t in enumerate(vals):
                self.hist.addWidget(label(t, "strong" if c == 0 else "caption"), r, c)

    def _save(self, name, title):
        if not self.folder or not os.path.exists(os.path.join(self.folder, name)):
            QMessageBox.information(self, title, "No finished job yet.")
            return
        dest, _ = QFileDialog.getSaveFileName(self, title, name)
        if dest:
            shutil.copyfile(os.path.join(self.folder, name), dest)


# ================================================================== window
class ClientWindow(AppWindow):
    def __init__(self):
        super().__init__("GPUShare Client", "Workspace", [("Connect", "wifi"), ("New job", "upload"), ("Live monitor", "activity"), ("Results", "bars")])
        self.client, self.info, self.runner = None, None, None
        self.p_connect, self.p_job, self.p_mon, self.p_res = ConnectPage(), NewJobPage(), MonitorPage(), ResultsPage()
        for p in (self.p_connect, self.p_job, self.p_mon, self.p_res):
            self.add_page(p)
        self.sidebar.badge.set("Not connected", "neutral")
        self.sidebar.addr.setText("-")
        self.p_connect.connected.connect(self.on_connected)
        self.p_job.submit.connect(self.on_submit)
        self.p_mon.pause_clicked.connect(self.on_pause)
        self.p_mon.cancel_clicked.connect(lambda: self.runner and self.runner.cancel())

    def on_connected(self, client, info):
        self.client, self.info = client, info
        self.sidebar.badge.set("Connected", "success")
        self.sidebar.addr.setText(f"{info['ip']}:{info.get('port', API_PORT)}")
        self.goto(1)

    def on_submit(self, cfg, folder, device_label):
        if self.runner and self.runner.isRunning():
            QMessageBox.information(self, "Busy", "A job is already running on this client.")
            return
        if device_label != DEVICE_CPU_LOCAL and not self.client:
            QMessageBox.information(self, "Not connected", "Connect to a server first, or choose 'CPU on this PC'.")
            self.goto(0)
            return
        self.runner = JobRunner(cfg, folder, device_label, self.client)
        r = self.runner
        r.stage.connect(self.p_mon.on_stage)
        r.event.connect(self.p_mon.on_event)
        r.log.connect(self.p_mon.on_log)
        r.finished_ok.connect(self.on_done)
        r.failed.connect(self.on_failed)
        self.p_mon.start(f"{cfg['model']} · {cfg['epochs']} epochs · {device_label}", "Working", cfg["epochs"])
        r.start()
        self.goto(2)

    def on_pause(self):
        if self.runner:
            paused = self.runner.toggle_pause()
            self.p_mon.pause_btn.setText("Resume" if paused else "Pause")
            self.p_mon.badge.set("Paused" if paused else "Training", "warning" if paused else "info")

    def on_done(self, report):
        speed = report.get("upload_bytes", 0) / 1e6 / max(report.get("upload_seconds", 0) or 1e-9, 1e-9) if report.get("upload_seconds") else 0
        if speed:
            self.p_connect.set_speed(speed)
        self.p_mon.finish("Finished", "success")
        self.p_mon.bar.setValue(1000)
        self.p_mon.stage.setText("Training finished. Model and report saved.")
        self.p_res.show_report(report)
        self.goto(3)

    def on_failed(self, msg):
        self.p_mon.finish("Cancelled" if msg == "Cancelled" else "Failed", "neutral" if msg == "Cancelled" else "danger")
        self.p_mon.stage.setText(msg)
        self.p_mon.on_log(msg)


def main():
    fix_streams()
    app = QApplication(sys.argv)
    app.setApplicationName("GPUShare Client")
    win = ClientWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
