"""LANShare - send files and folders between two PCs over a LAN cable. One app, two modes."""
import os
import socket
import subprocess
import sys
import time

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtWidgets import (QApplication, QCheckBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLineEdit,
                               QMessageBox, QProgressBar, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import history, transfer
from .netutil import DiscoveryResponder, best_ip, discover_receivers
from .protocol import TRANSFER_PORT, human_bytes, human_time
from .runtime import app_dir, fix_streams
from .shell import AppWindow, page_header, page_layout
from .theme import T
from .widgets import KV, Badge, Card, Metric, button, divider, icon, label, repolish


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


class SendWorker(QThread):
    progress = Signal(int, int, str, float)
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, host, paths, zip_folders, port):
        super().__init__()
        self.host, self.paths, self.zip_folders, self.port = host, paths, zip_folders, port
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            res = transfer.send_items(self.host, self.paths, self.zip_folders, self.port,
                                      lambda a, b, c, d: self.progress.emit(a, b, c, d), lambda: self._cancel)
            self.finished_ok.emit(res)
        except transfer.Cancelled:
            self.failed.emit("Cancelled")
        except ConnectionRefusedError:
            self.failed.emit("The receiver is not listening. Start LANShare on the other PC and check the cable.")
        except (socket.timeout, TimeoutError):
            self.failed.emit("The receiver did not answer in time. Check the cable and the firewall.")
        except Exception as e:
            self.failed.emit(str(e) or type(e).__name__)


class ReceiverBridge(QObject):
    event = Signal(dict)


class PeerRow(QFrame):
    clicked = Signal(dict)

    def __init__(self, info):
        super().__init__()
        self.info = info
        self.setObjectName("serverrow")
        self.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(12)
        ic = label("")
        ic.setPixmap(icon("server", T["text2"], 20).pixmap(20, 20))
        h.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label(info.get("name", "PC"), "strong"))
        col.addWidget(label(f"{info['ip']} : {info.get('port', TRANSFER_PORT)}", "mono"))
        h.addLayout(col, 1)
        h.addWidget(Badge("Ready to receive", "success"))
        self.setProperty("selected", False)

    def set_selected(self, on):
        self.setProperty("selected", on)
        repolish(self)

    def mousePressEvent(self, e):
        self.clicked.emit(self.info)


class SendPage(QWidget):
    sent = Signal(dict)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.paths, self.target, self.worker, self.rows = [], None, None, []
        v = page_layout(self)
        self.rescan_btn = button("Rescan")
        self.rescan_btn.clicked.connect(self.scan)
        v.addLayout(page_header("Send files", "Pick the files or folders, pick the receiving PC, and press Send. No USB drive and no internet needed.", self.rescan_btn))
        cols = QHBoxLayout()
        cols.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(16)
        pc = Card("1   Receiving PC")
        self.list_box = QVBoxLayout()
        self.list_box.setSpacing(8)
        pc.addl(self.list_box)
        self.peer_msg = label("", "caption", True)
        pc.add(self.peer_msg)
        pc.add(divider())
        mr = QHBoxLayout()
        mr.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(6)
        col.addWidget(label("Or type its address", "label"))
        self.addr = QLineEdit()
        self.addr.setPlaceholderText("for example 192.168.1.20")
        self.addr.textChanged.connect(self._manual)
        col.addWidget(self.addr)
        mr.addLayout(col, 1)
        pc.addl(mr)
        left.addWidget(pc)
        it = Card("2   Files and folders")
        bar = QHBoxLayout()
        bar.setSpacing(10)
        for text, ico, fn in (("Add files", "file", self.add_files), ("Add folder", "folder", self.add_folder)):
            b = button(text, "secondary", ico)
            b.clicked.connect(fn)
            bar.addWidget(b)
        rm = button("Remove selected")
        rm.clicked.connect(self.remove_sel)
        clr = button("Clear")
        clr.clicked.connect(self.clear)
        bar.addWidget(rm)
        bar.addWidget(clr)
        bar.addStretch()
        it.addl(bar)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Name", "Type", "Size"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setMinimumHeight(150)
        it.add(self.table, 1)
        self.drop_hint = label("Tip: you can also drag files and folders into this window.", "faint")
        it.add(self.drop_hint)
        self.zip_box = QCheckBox("Compress folders into one ZIP before sending (faster for many small files)")
        it.add(self.zip_box)
        left.addWidget(it, 1)
        right = QVBoxLayout()
        right.setSpacing(16)
        tr = Card("3   Transfer")
        top = QHBoxLayout()
        self.badge = Badge("Ready", "neutral")
        top.addWidget(self.badge)
        top.addStretch()
        tr.addl(top)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        tr.add(self.bar)
        self.k_total, self.k_speed = KV("Total size", "-"), KV("Speed", "-")
        self.k_sent, self.k_eta = KV("Sent", "-"), KV("Time left", "-")
        for k in (self.k_total, self.k_speed, self.k_sent, self.k_eta):
            tr.add(k)
        self.cur = label("", "faint", True)
        tr.add(self.cur)
        self.send_btn = button("Send", "primary", "upload")
        self.send_btn.clicked.connect(self.start)
        self.cancel_btn = button("Cancel", "danger")
        self.cancel_btn.clicked.connect(self.cancel)
        self.cancel_btn.setEnabled(False)
        tr.add(self.send_btn)
        tr.add(self.cancel_btn)
        self.msg = label("", "caption", True)
        tr.add(self.msg)
        right.addWidget(tr)
        right.addStretch()
        cols.addLayout(left, 1)
        rw = QWidget()
        rw.setFixedWidth(340)
        rw.setLayout(right)
        right.setContentsMargins(0, 0, 0, 0)
        cols.addWidget(rw)
        v.addLayout(cols, 1)
        self._task = None
        self.scan()

    # ------------------------------------------------ receivers
    def scan(self):
        self.peer_msg.setText("Searching the network ...")
        self.rescan_btn.setEnabled(False)
        self._task = Task(discover_receivers)
        self._task.done.connect(self._found)
        self._task.error.connect(lambda e: self.peer_msg.setText(e))
        self._task.start()

    def _found(self, peers):
        self.rescan_btn.setEnabled(True)
        while self.list_box.count():
            w = self.list_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.rows = []
        if not peers:
            self.peer_msg.setText("No receiving PC found yet. Open LANShare on the other PC, check the cable, or type its address below.")
            return
        self.peer_msg.setText(f"{len(peers)} PC found. Click one to choose it.")
        for p in peers:
            r = PeerRow(p)
            r.clicked.connect(self.choose)
            self.list_box.addWidget(r)
            self.rows.append(r)
        if len(peers) == 1:
            self.choose(peers[0])

    def choose(self, info):
        self.target = (info["ip"], int(info.get("port", TRANSFER_PORT)))
        for r in self.rows:
            r.set_selected(r.info["ip"] == info["ip"])
        self.addr.blockSignals(True)
        self.addr.setText(info["ip"])
        self.addr.blockSignals(False)

    def _manual(self, text):
        text = text.strip()
        self.target = (text, TRANSFER_PORT) if text else None
        for r in self.rows:
            r.set_selected(False)

    # ------------------------------------------------ items
    def _add(self, paths):
        for p in paths:
            p = os.path.abspath(p)
            if p not in self.paths and os.path.exists(p):
                self.paths.append(p)
        self._refresh_items()

    def add_files(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "Choose files to send")
        self._add(fs)

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Choose a folder to send")
        if d:
            self._add([d])

    def remove_sel(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            del self.paths[r]
        self._refresh_items()

    def clear(self):
        self.paths = []
        self._refresh_items()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self._add([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def _refresh_items(self):
        self.table.setRowCount(len(self.paths))
        total = 0
        for r, p in enumerate(self.paths):
            if os.path.isdir(p):
                size = sum(os.path.getsize(os.path.join(a, f)) for a, _, fs in os.walk(p) for f in fs if os.path.exists(os.path.join(a, f)))
                kind = "Folder"
            else:
                size, kind = os.path.getsize(p), "File"
            total += size
            for c, t in enumerate((p, kind, human_bytes(size))):
                self.table.setItem(r, c, QTableWidgetItem(t))
        self.k_total.set(human_bytes(total) if self.paths else "-")

    # ------------------------------------------------ transfer
    def start(self):
        if self.worker and self.worker.isRunning():
            return
        if not self.paths:
            QMessageBox.information(self, "Nothing to send", "Add at least one file or folder first.")
            return
        if not self.target:
            QMessageBox.information(self, "Choose a receiver", "Pick the receiving PC from the list or type its address.")
            return
        self.worker = SendWorker(self.target[0], list(self.paths), self.zip_box.isChecked(), self.target[1])
        self.worker.progress.connect(self._progress)
        self.worker.finished_ok.connect(self._done)
        self.worker.failed.connect(self._failed)
        self.badge.set("Sending", "info")
        self.send_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.msg.setText("")
        self.bar.setValue(0)
        self._t0 = time.time()
        self.worker.start()

    def cancel(self):
        if self.worker:
            self.worker.cancel()

    def _progress(self, sent, total, cur, speed):
        self.bar.setValue(int(1000 * sent / max(total, 1)))
        self.k_total.set(human_bytes(total))
        self.k_sent.set(human_bytes(sent))
        self.k_speed.set(f"{speed / 1e6:.1f} MB/s")
        self.k_eta.set(human_time((total - sent) / max(speed, 1)))
        self.cur.setText(cur)

    def _finish_ui(self):
        self.send_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.cur.setText("")

    def _done(self, res):
        self._finish_ui()
        self.bar.setValue(1000)
        ok = res["ok"]
        self.badge.set("Finished" if ok else "Finished with errors", "success" if ok else "warning")
        self.msg.setText(f"Sent {res['files']} file(s), {human_bytes(res['bytes'])} in {human_time(res['seconds'])} at {res['speed'] / 1e6:.1f} MB/s." + ("" if ok else "  " + "; ".join(res["errors"])))
        history.add({"direction": "Sent", "files": res["files"], "bytes": res["bytes"], "seconds": res["seconds"], "speed": res["speed"], "peer": res["peer"], "status": "OK" if ok else "Errors"})
        self.sent.emit(res)

    def _failed(self, msg):
        self._finish_ui()
        self.badge.set("Cancelled" if msg == "Cancelled" else "Failed", "neutral" if msg == "Cancelled" else "danger")
        self.msg.setText(msg)
        history.add({"direction": "Sent", "files": 0, "bytes": 0, "seconds": 0, "speed": 0, "peer": self.target[0] if self.target else "", "status": msg[:60]})
        self.sent.emit({})


class ReceivePage(QWidget):
    changed = Signal()

    def __init__(self, receiver, bridge):
        super().__init__()
        self.receiver = receiver
        v = page_layout(self)
        self.state = Badge("Listening", "success")
        h = page_header("Receive files", "Keep this window open. Anything sent to this PC is saved automatically.")
        h.addWidget(self.state, 0, Qt.AlignTop)
        v.addLayout(h)
        row = QHBoxLayout()
        row.setSpacing(16)
        self.m_last, self.m_count, self.m_speed = Metric("Last transfer", "-", ""), Metric("Files received", "0", "this session"), Metric("Last speed", "-", "")
        for m in (self.m_last, self.m_count, self.m_speed):
            row.addWidget(m, 1)
        v.addLayout(row)
        cols = QHBoxLayout()
        cols.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(16)
        ac = Card("This PC's address")
        box = QFrame()
        box.setObjectName("panel")
        bl = QHBoxLayout(box)
        bl.setContentsMargins(16, 14, 16, 14)
        self.ip = best_ip()
        bl.addWidget(label(f"{self.ip} : {TRANSFER_PORT}", "bigmono"))
        ac.add(box)
        ac.add(label("The sender finds this PC by itself. If it does not, type this address on the sender.", "caption", True))
        left.addWidget(ac)
        sc = Card("Save location")
        pr = QHBoxLayout()
        pr.setSpacing(12)
        self.path = QLineEdit(receiver.save_dir)
        self.path.setReadOnly(True)
        pr.addWidget(self.path, 1)
        ch = button("Change folder", "secondary", "folder")
        ch.clicked.connect(self.change)
        op = button("Open folder")
        op.clicked.connect(self.open_folder)
        pr.addWidget(ch)
        pr.addWidget(op)
        sc.addl(pr)
        self.accept_box = QCheckBox("Accept incoming files")
        self.accept_box.setChecked(True)
        self.accept_box.toggled.connect(self._toggle)
        self.unzip_box = QCheckBox("Unzip ZIP folders automatically")
        self.unzip_box.setChecked(True)
        self.unzip_box.toggled.connect(lambda on: setattr(receiver, "auto_unzip", on))
        sc.add(self.accept_box)
        sc.add(self.unzip_box)
        left.addWidget(sc)
        left.addStretch()
        right = QVBoxLayout()
        inc = Card("Incoming transfer")
        self.badge = Badge("Waiting", "neutral")
        inc.add(self.badge)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        inc.add(self.bar)
        self.k_from, self.k_speed, self.k_got = KV("From", "-"), KV("Speed", "-"), KV("Received", "-")
        for k in (self.k_from, self.k_speed, self.k_got):
            inc.add(k)
        self.cur = label("", "faint", True)
        inc.add(self.cur)
        self.msg = label("", "caption", True)
        inc.add(self.msg)
        right.addWidget(inc)
        right.addStretch()
        cols.addLayout(left, 1)
        rw = QWidget()
        rw.setFixedWidth(380)
        rw.setLayout(right)
        right.setContentsMargins(0, 0, 0, 0)
        cols.addWidget(rw)
        v.addLayout(cols, 1)
        self.count = 0
        bridge.event.connect(self.on_event)

    def _toggle(self, on):
        self.receiver.accepting = on
        self.state.set("Listening" if on else "Paused", "success" if on else "warning")
        self.changed.emit()

    def change(self):
        d = QFileDialog.getExistingDirectory(self, "Choose where received files are saved", self.receiver.save_dir)
        if d:
            self.receiver.save_dir = d
            self.path.setText(d)

    def open_folder(self):
        os.makedirs(self.receiver.save_dir, exist_ok=True)
        try:
            if os.name == "nt":
                os.startfile(self.receiver.save_dir)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self.receiver.save_dir])
            else:
                subprocess.Popen(["xdg-open", self.receiver.save_dir])
        except Exception:
            pass

    def on_event(self, ev):
        t = ev["type"]
        if t == "started":
            self.badge.set("Receiving", "info")
            self.k_from.set(f"{ev.get('name', ev['peer'])} ({ev['peer']})")
            self.bar.setValue(0)
            self.msg.setText("")
        elif t == "progress":
            self.bar.setValue(int(1000 * ev["got"] / max(ev["total"], 1)))
            self.k_got.set(f"{human_bytes(ev['got'])} of {human_bytes(ev['total'])}")
            self.k_speed.set(f"{ev['speed'] / 1e6:.1f} MB/s")
            self.cur.setText(ev["file"])
        elif t == "done":
            ok = not ev["errors"]
            self.badge.set("Saved" if ok else "Saved with errors", "success" if ok else "warning")
            self.bar.setValue(1000)
            self.cur.setText("")
            self.count += ev["files"]
            self.m_last.set(human_bytes(ev["bytes"]), f"from {ev.get('name', ev['peer'])}")
            self.m_count.set(self.count, "this session")
            self.m_speed.set(f"{ev['speed'] / 1e6:.1f} MB/s", f"{ev['files']} file(s) in {human_time(ev['seconds'])}")
            self.msg.setText(f"Saved to {ev['folder']}" + ("" if ok else ".  " + "; ".join(ev["errors"])))
            history.add({"direction": "Received", "files": ev["files"], "bytes": ev["bytes"], "seconds": ev["seconds"], "speed": ev["speed"], "peer": ev["peer"], "status": "OK" if ok else "Errors"})
            self.changed.emit()
        elif t == "failed":
            self.badge.set("Failed", "danger")
            self.msg.setText(ev["error"])
            self.cur.setText("")
            history.add({"direction": "Received", "files": 0, "bytes": 0, "seconds": 0, "speed": 0, "peer": ev.get("peer", ""), "status": ev["error"][:60]})
            self.changed.emit()


class HistoryPage(QWidget):
    def __init__(self):
        super().__init__()
        v = page_layout(self)
        clr = button("Clear history")
        clr.clicked.connect(lambda: (history.clear(), self.refresh()))
        v.addLayout(page_header("Transfer history", "Every file transfer done on this PC.", clr))
        card = Card()
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["When", "Direction", "Other PC", "Files", "Size", "Speed / status"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        card.add(self.table, 1)
        v.addWidget(card, 1)
        self.refresh()

    def refresh(self):
        h = list(reversed(history.load()))
        self.table.setRowCount(len(h))
        for r, e in enumerate(h):
            speed = f"{e['speed'] / 1e6:.1f} MB/s" if e.get("status") in ("OK", "Errors") else e.get("status", "")
            vals = (e.get("when", ""), e.get("direction", ""), e.get("peer", ""), e.get("files", ""), human_bytes(e.get("bytes", 0)), speed)
            for c, t in enumerate(vals):
                self.table.setItem(r, c, QTableWidgetItem(str(t)))


class MainWindow(AppWindow):
    def __init__(self, receiver, bridge):
        super().__init__("LANShare", "Transfer", [("Send", "upload"), ("Receive", "download"), ("History", "clock")], (1280, 800))
        self.send, self.recv, self.hist = SendPage(), ReceivePage(receiver, bridge), HistoryPage()
        for p in (self.send, self.recv, self.hist):
            self.add_page(p)
        self.sidebar.badge.set("Receiver on", "success")
        self.sidebar.addr.setText(f"{self.recv.ip}:{TRANSFER_PORT}")
        self.send.sent.connect(self.hist.refresh)
        self.recv.changed.connect(self.hist.refresh)
        self.recv.changed.connect(lambda: self.sidebar.badge.set("Receiver on" if receiver.accepting else "Receiver paused", "success" if receiver.accepting else "warning"))
        bridge.event.connect(lambda ev: ev["type"] == "started" and self.goto(1))


def main():
    fix_streams()
    app = QApplication(sys.argv)
    app.setApplicationName("LANShare")
    bridge = ReceiverBridge()
    save_dir = app_dir("Received")
    receiver = transfer.Receiver(save_dir, TRANSFER_PORT, bridge.event.emit)
    try:
        receiver.start()
    except OSError as e:
        QMessageBox.warning(None, "LANShare", f"Could not start receiving on port {TRANSFER_PORT}: {e}\nSending still works.")
    DiscoveryResponder(lambda: {"name": socket.gethostname(), "port": TRANSFER_PORT} if receiver.accepting else None).start()
    win = MainWindow(receiver, bridge)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
