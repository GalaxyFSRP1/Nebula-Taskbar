"""Makes passwords nobody can guess. None of them is saved anywhere."""

import math
import secrets
import string
from typing import Any

from PyQt6.QtCore import QMimeData, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QSlider, QVBoxLayout, QWidget

from nebula_apps.look import NebulaWindow, Switch, button, label, mark, toast

KINDS = {"letters": ("Letters and signs", 8, 64, 20), "words": ("Words", 3, 12, 6), "pin": ("Only numbers", 4, 16, 6)}
SIGNS = "!#$%&*+-=?@_"
ALIKE = "Il1O0o"
CLEAR = 45  # seconds until it is gone from the clipboard


def words() -> list[str]:
    from nebula_apps.arcade import Typing

    return sorted({w for w in Typing.WORDS if len(w) > 3})


def make(kind: str, long: int, signs: bool = True, alike: bool = False) -> tuple[str, float]:
    """The password, and how many bits there are to guess. secrets asks the system for real chance."""
    if kind == "words":
        known = words()
        picked = [secrets.choice(known) for _ in range(long)]
        extra = str(secrets.randbelow(90) + 10)
        return "-".join(w.capitalize() for w in picked) + "-" + extra, long * math.log2(len(known)) + math.log2(90)
    if kind == "pin":
        return "".join(secrets.choice(string.digits) for _ in range(long)), long * math.log2(10)
    groups = [string.ascii_lowercase, string.ascii_uppercase, string.digits, *([SIGNS] if signs else [])]
    if not alike:
        groups = ["".join(c for c in g if c not in ALIKE) for g in groups]
    every = "".join(groups)
    while True:  # websites want one of each, so all of those that miss one are thrown away
        made = "".join(secrets.choice(every) for _ in range(long))
        if all(any(c in g for c in made) for g in groups):
            return made, long * math.log2(len(every))


def strength(bits: float) -> tuple[str, str, float]:
    """In words, a color and a share. For somebody who has the stolen list of a website and tries on their own PC."""
    for most, said, color in ((34, "Weak. Only for something that locks after a few tries, like a phone", "#ff5b78"), (52, "Fair. Not for anything important", "#ffb454"), (72, "Good", "#a8d84a")):
        if bits < most:
            return said, color, bits / 110
    return "Very strong", "#39d58a", min(1.0, bits / 110)


def copy(text: str) -> None:
    """Marked as private, so that no clipboard history keeps it, and gone after a moment."""
    data = QMimeData()
    data.setText(text)
    data.setData("x-kde-passwordManagerHint", b"secret")
    for name, value in (("ExcludeClipboardContentFromMonitorProcessing", b"\0"), ("CanIncludeInClipboardHistory", b"\0\0\0\0"), ("CanUploadToCloudClipboard", b"\0\0\0\0")):
        data.setData(f'application/x-qt-windows-mime;value="{name}"', value)
    if board := QApplication.clipboard():
        board.setMimeData(data)
        QTimer.singleShot(CLEAR * 1000, lambda: board.clear() if board.text() == text else None)


class Meter(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.share, self.color = 0.0, "#ffffff"
        self.setFixedHeight(7)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(255, 255, 255, 26))
        paint.drawRoundedRect(self.rect(), 3, 3)
        paint.setBrush(QColor(self.color))
        paint.drawRoundedRect(0, 0, round(self.width() * self.share), self.height(), 3, 3)


class Passwords(NebulaWindow):
    app_name, app_code = "Passwords", "\ue72e"

    def __init__(self, rest: str = ""):
        super().__init__("Passwords", (640, 480), (560, 440))
        self.kind, self.longs = "letters", {k: v[3] for k, v in KINDS.items()}
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.picks = {}
        for key, (name, *_) in KINDS.items():
            self.picks[key] = button(name, lambda key=key: self.pick(key), "nav")
            top.addWidget(self.picks[key])
        top.addStretch(1)
        room.addLayout(top)
        card = QFrame()
        card.setObjectName("card")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(18, 16, 18, 14)
        inside.setSpacing(10)
        self.text = label("", "", True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.text.setMinimumHeight(84)
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inside.addWidget(self.text, 1)
        self.meter = Meter()
        inside.addWidget(self.meter)
        self.said = label("", "dim", True)
        inside.addWidget(self.said)
        room.addWidget(card, 1)
        row = QHBoxLayout()
        self.many = label("", "title")
        self.many.setMinimumWidth(90)
        self.slide = QSlider(Qt.Orientation.Horizontal)
        self.slide.setAccessibleName("How long")
        self.slide.valueChanged.connect(self._long)
        row.addWidget(self.many)
        row.addWidget(self.slide, 1)
        room.addLayout(row)
        self.more = QWidget()
        line = QHBoxLayout(self.more)
        line.setContentsMargins(0, 0, 0, 0)
        self.signs, self.alike = Switch(True), Switch(False)
        for part, name in ((self.signs, "With signs"), (self.alike, "With I, l, 1, O and 0, which look alike")):
            part.setAccessibleName(name)
            part.changed.connect(lambda _: self.new())
            line.addWidget(part)
            line.addWidget(label(name))
            line.addSpacing(16)
        line.addStretch(1)
        room.addWidget(self.more)
        foot = QHBoxLayout()
        foot.addWidget(label("It is not saved here. Keep it in your browser or a password manager.", "dim", True), 1)
        foot.addWidget(button("Another one", self.new, "", "Space"))
        foot.addWidget(button("Copy", self._copy, "main", "Ctrl+C"))
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self.pick(rest if rest in KINDS else "letters")

    def go(self, rest: str) -> None:
        self.pick(rest if rest in KINDS else self.kind)

    def pick(self, kind: str) -> None:
        self.kind = kind
        for key, part in self.picks.items():
            mark(part, key == kind)
        self.slide.blockSignals(True)
        self.slide.setRange(KINDS[kind][1], KINDS[kind][2])
        self.slide.setValue(self.longs[kind])
        self.slide.blockSignals(False)
        self.more.setVisible(kind == "letters")
        self.new()

    def _long(self, value: int) -> None:
        self.longs[self.kind] = value
        self.new()

    def new(self) -> None:
        long = self.longs[self.kind]
        made, bits = make(self.kind, long, self.signs.on, self.alike.on)
        self.many.setText(f"{long} {'words' if self.kind == 'words' else 'long'}")
        self.text.setText(made)
        size = 34 if len(made) < 22 else 26 if len(made) < 44 else 20
        self.text.setStyleSheet(f'font-family: "Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Nebula UI"; font-size: {size}px; font-weight: 700;')
        said, self.meter.color, self.meter.share = strength(bits)
        self.said.setText(f"{said}.  {round(bits)} bits")
        self.meter.update()

    def _copy(self) -> None:
        copy(self.text.text())
        toast(self, f"Copied. It is gone from the clipboard in {CLEAR} seconds")

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Space:
            self.new()
        elif a0.key() == Qt.Key.Key_C and a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._copy()
        else:
            super().keyPressEvent(a0)
