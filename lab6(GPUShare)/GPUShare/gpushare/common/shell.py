"""Window shell shared by both apps: sidebar navigation + stacked pages (matches the Figma frames)."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QStackedWidget,
                               QVBoxLayout, QWidget)

from .theme import T, stylesheet
from .widgets import Badge, icon, label


class Sidebar(QFrame):
    selected = Signal(int)

    def __init__(self, section, items):
        super().__init__()
        self.setObjectName("sidebar")
        self.setFixedWidth(232)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(4)
        brand = QHBoxLayout()
        brand.setContentsMargins(8, 4, 0, 16)
        mark = QLabel("G")
        mark.setProperty("role", "mark")
        mark.setFixedSize(28, 28)
        mark.setAlignment(Qt.AlignCenter)
        brand.addWidget(mark)
        brand.addSpacing(10)
        brand.addWidget(label("GPUShare", "brand"))
        brand.addStretch()
        v.addLayout(brand)
        sec = label("  " + section.upper(), "faint")
        v.addWidget(sec)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons = []
        for i, (text, ico) in enumerate(items):
            b = QPushButton("  " + text)
            b.setProperty("nav", True)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setIconSize(QSize(18, 18))
            b._ico = ico
            b.toggled.connect(lambda on, b=b: b.setIcon(icon(b._ico, T["primary"] if on else T["text2"])))
            b.setIcon(icon(ico, T["text2"]))
            b.clicked.connect(lambda _=False, i=i: self.selected.emit(i))
            self.group.addButton(b, i)
            v.addWidget(b)
            self.buttons.append(b)
        v.addStretch()
        box = QFrame()
        box.setObjectName("card")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(12, 10, 12, 10)
        bl.setSpacing(6)
        self.badge = Badge("Idle", "neutral")
        bl.addWidget(self.badge)
        self.addr = label("-", "mono")
        bl.addWidget(self.addr)
        v.addWidget(box)

    def go(self, i):
        self.buttons[i].setChecked(True)


def page_scroll(widget):
    """Wrap a page so small laptop screens can scroll instead of clipping."""
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setFrameShape(QFrame.NoFrame)
    sc.setWidget(widget)
    return sc


def page_layout(widget, spacing=24):
    widget.setObjectName("page")
    v = QVBoxLayout(widget)
    v.setContentsMargins(32, 28, 32, 28)
    v.setSpacing(spacing)
    return v


def page_header(title, sub, *buttons):
    h = QHBoxLayout()
    t = QVBoxLayout()
    t.setSpacing(4)
    t.addWidget(label(title, "title"))
    t.addWidget(label(sub, "sub"))
    h.addLayout(t, 1)
    for b in buttons:
        h.addWidget(b, 0, Qt.AlignTop)
        h.addSpacing(8)
    return h


class AppWindow(QWidget):
    """Frameless-free standard window: sidebar on the left, pages on the right."""

    def __init__(self, title, section, nav_items, size=(1280, 820)):
        super().__init__()
        self.setObjectName("root")
        self.setWindowTitle(title)
        self.resize(*size)
        self.setMinimumSize(1060, 680)
        self.setStyleSheet(stylesheet())
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.sidebar = Sidebar(section, nav_items)
        h.addWidget(self.sidebar)
        self.stack = QStackedWidget()
        h.addWidget(self.stack, 1)
        self.sidebar.selected.connect(self.stack.setCurrentIndex)
        self.sidebar.go(0)

    def add_page(self, widget):
        self.stack.addWidget(page_scroll(widget))

    def goto(self, i):
        self.sidebar.go(i)
        self.stack.setCurrentIndex(i)
