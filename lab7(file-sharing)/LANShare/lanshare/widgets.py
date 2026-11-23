"""Reusable Qt widgets that mirror the Figma components."""
from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

from .theme import T

_ICONS = {
    "server": '<rect width="20" height="8" x="2" y="2" rx="2"/><rect width="20" height="8" x="2" y="14" rx="2"/><path d="M6 6h.01M6 18h.01"/>',
    "wifi": '<path d="M5 12.55a11 11 0 0 1 14.08 0"/><path d="M1.42 9a16 16 0 0 1 21.16 0"/><path d="M8.53 16.11a6 6 0 0 1 6.95 0"/><path d="M12 20h.01"/>',
    "upload": '<path d="M12 15V3"/><path d="m17 8-5-5-5 5"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>',
    "activity": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    "bars": '<path d="M12 20V10M18 20V4M6 20v-4"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    "info": '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
    "download": '<path d="M12 15V3"/><path d="m7 10 5 5 5-5"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>',
    "file": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "folder": '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
}


def icon(name, color=None, size=18):
    color = color or T["text2"]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">{_ICONS[name]}</svg>')
    r = QSvgRenderer(QByteArray(svg.encode()))
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    r.render(p)
    p.end()
    return QIcon(pm)


def repolish(w):
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


def label(text="", role=None, wrap=False):
    l = QLabel(text)
    if role:
        l.setProperty("role", role)
    l.setWordWrap(wrap)
    return l


def button(text, kind="secondary", ico=None):
    b = QPushButton(text)
    b.setProperty("kind", kind)
    b.setCursor(Qt.PointingHandCursor)
    if ico:
        b.setIcon(icon(ico, "#FFFFFF" if kind == "primary" else T["text2"]))
    return b


def divider():
    f = QFrame()
    f.setObjectName("divider")
    return f


class Badge(QLabel):
    """Pill-shaped status badge (always paired with a text label, never color alone)."""
    _COLORS = {"success": (T["success_bg"], T["success"]), "info": (T["primary_subtle"], T["primary"]),
               "warning": (T["warning_bg"], T["warning"]), "neutral": (T["subtle"], T["text2"]),
               "danger": (T["danger_bg"], T["danger"])}

    def __init__(self, text="", kind="neutral"):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.setFixedHeight(24)
        self.kind = kind
        self.set(text, kind)

    def set(self, text, kind):
        self.kind = kind
        self._text = text
        f = QFont(self.font())
        f.setPixelSize(12)
        f.setWeight(QFont.Medium)
        self.setFont(f)
        self.setFixedWidth(QFontMetrics(f).horizontalAdvance(text) + 42)
        self.update()

    def paintEvent(self, _):
        bg, fg = self._COLORS.get(self.kind, self._COLORS["neutral"])
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(bg))
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 12, 12)
        p.setBrush(QColor(fg))
        p.drawEllipse(QPointF(14, self.height() / 2), 3, 3)
        p.setPen(QColor(fg))
        p.setFont(self.font())
        p.drawText(QRectF(24, 0, self.width() - 24, self.height()), Qt.AlignLeft | Qt.AlignVCenter, self._text)


class Card(QFrame):
    def __init__(self, title=None, spacing=14, margins=20):
        super().__init__()
        self.setObjectName("card")
        sh = QGraphicsDropShadowEffect(self)
        sh.setBlurRadius(8)
        sh.setOffset(0, 1)
        sh.setColor(QColor(24, 34, 47, 18))
        self.setGraphicsEffect(sh)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(margins, margins, margins, margins)
        self.v.setSpacing(spacing)
        if title:
            self.v.addWidget(label(title, "heading"))

    def add(self, w, stretch=0):
        self.v.addWidget(w, stretch)
        return w

    def addl(self, layout):
        self.v.addLayout(layout)


class KV(QWidget):
    """Key / value row: grey key on the left, medium weight value on the right."""

    def __init__(self, key, value="-", mono=False):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 2, 0, 2)
        k = QLabel(key)
        k.setStyleSheet(f"color:{T['text2']};")
        self.val = label(value, "mono" if mono else "strong")
        if mono:
            self.val.setStyleSheet(f"color:{T['text']};")
        self.val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        h.addWidget(k)
        h.addStretch()
        h.addWidget(self.val)

    def set(self, v):
        self.val.setText(str(v))


class Metric(QFrame):
    def __init__(self, title, value="-", sub=""):
        super().__init__()
        self.setObjectName("card")
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(2)
        v.addWidget(label(title, "label"))
        self.value = label(value, "metric")
        v.addWidget(self.value)
        self.sub = label(sub or " ", "faint")
        v.addWidget(self.sub)

    def set(self, value, sub=None):
        self.value.setText(str(value))
        if sub is not None:
            self.sub.setText(sub or " ")


class Segmented(QFrame):
    changed = Signal(int)

    def __init__(self, options):
        super().__init__()
        self.setObjectName("segwrap")
        h = QHBoxLayout(self)
        h.setContentsMargins(3, 3, 3, 3)
        h.setSpacing(2)
        self.btns = []
        for i, o in enumerate(options):
            b = QPushButton(o)
            b.setProperty("seg", True)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: self.select(i))
            h.addWidget(b, 1)
            self.btns.append(b)
        self.select(0, False)

    def select(self, i, emit=True):
        self.idx = i
        for j, b in enumerate(self.btns):
            b.setChecked(j == i)
        if emit:
            self.changed.emit(i)


class OptionCard(QFrame):
    clicked = Signal()

    def __init__(self, title, sub):
        super().__init__()
        self.setObjectName("option")
        self.setCursor(Qt.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(2)
        self.t = label(title, "strong")
        v.addWidget(self.t)
        self.s = label(sub, "caption", True)
        v.addWidget(self.s)
        self.setProperty("selected", False)

    def set_selected(self, on):
        self.setProperty("selected", on)
        self.t.setStyleSheet(f"color:{T['primary'] if on else T['text']};")
        repolish(self)

    def mousePressEvent(self, e):
        self.clicked.emit()


class LineChart(QWidget):
    """Lightweight line chart. Series points are (x, y) with x measured in epochs (0..xmax)."""

    def __init__(self, fmt="{:.2f}"):
        super().__init__()
        self.series = []   # (name, [(x, y)], color, dashed)
        self.xmax = 1
        self.fmt = fmt
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_series(self, series, xmax=None):
        self.series = series
        if xmax:
            self.xmax = max(1, xmax)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        left, bottom, top = 42, 20, 6
        rect = QRectF(left, top, w - left - 8, h - top - bottom)
        vals = [pt[1] for s in self.series for pt in s[1]]
        lo, hi = (min(vals), max(vals)) if vals else (0.0, 1.0)
        if hi - lo < 1e-9:
            hi = lo + 1.0
        pad = (hi - lo) * 0.08
        lo, hi = lo - pad, hi + pad
        f = QFont(self.font())
        f.setPixelSize(11)
        p.setFont(f)
        for i in range(5):
            y = rect.top() + rect.height() * i / 4
            p.setPen(QPen(QColor(T["grid"]), 1))
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            p.setPen(QColor(T["text3"]))
            p.drawText(QRectF(0, y - 8, left - 6, 16), Qt.AlignRight | Qt.AlignVCenter, self.fmt.format(hi - (hi - lo) * i / 4))
        for name, pts, color, dashed in self.series:
            if not pts:
                continue
            path = QPainterPath()
            for i, (xv, yv) in enumerate(pts):
                x = rect.left() + rect.width() * min(xv / self.xmax, 1.0)
                y = rect.bottom() - (yv - lo) / (hi - lo) * rect.height()
                path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
            pen = QPen(QColor(color), 2.4)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            if dashed:
                pen.setStyle(Qt.CustomDashLine)
                pen.setDashPattern([3, 2.5])
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.setPen(QColor(T["text3"]))
        p.drawText(QRectF(rect.left(), h - bottom + 4, 200, 14), Qt.AlignLeft, "Epoch 0")
        p.drawText(QRectF(rect.right() - 200, h - bottom + 4, 200, 14), Qt.AlignRight, f"Epoch {self.xmax}")


class Legend(QWidget):
    def __init__(self, items):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(16)
        for text, color, dashed in items:
            sw = QFrame()
            sw.setFixedSize(16, 3)
            sw.setStyleSheet(f"background:{color};border-radius:1px;")
            h.addWidget(sw)
            h.addWidget(label(text + (" (dashed)" if dashed else ""), "caption"))
        h.addStretch()


class BarCompare(QWidget):
    """Horizontal bars comparing durations (shorter is better)."""

    def __init__(self):
        super().__init__()
        self.rows = []  # (label, seconds, color, text)
        self.setMinimumHeight(60)

    def set_rows(self, rows):
        self.rows = rows
        self.setMinimumHeight(max(60, 52 * len(rows)))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.rows:
            p.setPen(QColor(T["text3"]))
            p.drawText(self.rect(), Qt.AlignCenter, "Run an experiment to compare devices")
            return
        top = max(r[1] for r in self.rows) or 1
        y = 0
        for name, sec, color, text in self.rows:
            f = QFont(self.font())
            f.setPixelSize(14)
            f.setWeight(QFont.Medium)
            p.setFont(f)
            p.setPen(QColor(T["text"]))
            p.drawText(QRectF(0, y, self.width() / 2, 20), Qt.AlignLeft | Qt.AlignVCenter, name)
            f.setWeight(QFont.Normal)
            p.setFont(f)
            p.setPen(QColor(T["text2"]))
            p.drawText(QRectF(self.width() / 2, y, self.width() / 2, 20), Qt.AlignRight | Qt.AlignVCenter, text)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["subtle"]))
            p.drawRoundedRect(QRectF(0, y + 26, self.width(), 12), 4, 4)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(0, y + 26, max(8, self.width() * sec / top), 12), 4, 4)
            y += 52
