"""Focus timer: short stretches of work with breaks between them, so starting is easy."""

import time
from datetime import date
from typing import Any

from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from nebula_apps.look import DIM, SOFT, TEXT, Combo, NebulaWindow, Note, Switch, art, button, label, look, read_json, toast, write_json

DATA = "focus.json"
FOCUS = (15, 20, 25, 30, 45, 60)
SHORT = (3, 5, 10)
LONG = (10, 15, 20, 30)
ROUND = 4  # focus sessions before a long break


def clock(seconds: float) -> str:
    whole = max(0, int(seconds + 0.999))
    return f"{whole // 60:02d}:{whole % 60:02d}"


def after(phase: str, done: int) -> str:
    """The stretch that comes after this one. done is how many focus sessions were finished."""
    if phase != "Focus":
        return "Focus"
    return "Long break" if done % ROUND == 0 else "Short break"


def minutes_of(phase: str, focus: int, short: int, long: int) -> int:
    return focus if phase == "Focus" else short if phase == "Short break" else long


class Ring(QWidget):
    """The timer: a ring that fills as the stretch goes on, with the time in the middle."""

    def __init__(self) -> None:
        super().__init__()
        self.share = 0.0
        self.time = "25:00"
        self.phase = "Focus"
        self.note = "Round 1 of 4"
        self.setMinimumSize(250, 250)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) - 18
        box = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        paint.setPen(QPen(QColor(150, 175, 230, 46), 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        paint.setBrush(Qt.BrushStyle.NoBrush)
        paint.drawEllipse(box)
        if self.share > 0.001:
            pen = QPen(look.gradient(box.left(), box.top(), box.right(), box.bottom()), 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            paint.setPen(pen)
            paint.drawArc(box, 90 * 16, -int(round(360 * 16 * min(1.0, self.share))))
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(8, 12, 32, 150))
        inner = box.adjusted(20, 20, -20, -20)
        paint.drawEllipse(inner)
        paint.setPen(QColor(SOFT))
        small = QFont()
        small.setFamilies(["Nebula UI", "Segoe UI"])
        small.setPixelSize(12)
        small.setBold(True)
        paint.setFont(small)
        paint.drawText(QRectF(box.left(), box.center().y() - side * 0.28, box.width(), 20), Qt.AlignmentFlag.AlignCenter, self.phase.upper())
        paint.setPen(QColor(TEXT))
        big = QFont()
        big.setFamilies(["Nebula Display", "Segoe UI"])
        big.setPixelSize(max(34, int(side * 0.20)))
        big.setBold(True)
        paint.setFont(big)
        paint.drawText(QRectF(box.left(), box.center().y() - big.pixelSize() * 0.72, box.width(), big.pixelSize() * 1.5), Qt.AlignmentFlag.AlignCenter, self.time)
        paint.setPen(QColor(DIM))
        paint.setFont(small)
        paint.drawText(QRectF(box.left(), box.center().y() + side * 0.22, box.width(), 20), Qt.AlignmentFlag.AlignCenter, self.note)


class FocusTimer(NebulaWindow):
    app_name, app_code = "Focus timer", "\ue916"

    def __init__(self, rest: str = ""):
        super().__init__("Focus timer", (620, 700), (500, 600))
        self.saved = read_json(art(DATA), {})
        if not isinstance(self.saved, dict):
            self.saved = {}
        self.focus = self._pick(self.saved.get("focus"), FOCUS, 25)
        self.short = self._pick(self.saved.get("short"), SHORT, 5)
        self.long = self._pick(self.saved.get("long"), LONG, 15)
        self.auto = bool(self.saved.get("auto", False))
        self.task = str(self.saved.get("task") or "")[:90]
        today = date.today().isoformat()
        if self.saved.get("day") == today:
            self.done = max(0, int(self.saved.get("done") or 0))
            self.minutes = max(0, int(self.saved.get("minutes") or 0))
        else:
            self.done, self.minutes = 0, 0
        self.phase = "Focus"
        self.running = False
        self.remaining = float(self._seconds())
        self.deadline = 0.0
        self.shown = -1
        self.quiet = True

        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(10)

        top = QHBoxLayout()
        top.addWidget(label("Focus timer", "h2"))
        top.addStretch(1)
        self.today = label("", "dim")
        top.addWidget(self.today)
        room.addLayout(top)

        card = QFrame()
        card.setObjectName("card")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(16, 12, 16, 12)
        inside.setSpacing(8)
        self.ring = Ring()
        inside.addWidget(self.ring, 1)
        self.task_box = QLineEdit()
        self.task_box.setPlaceholderText("What are you working on? (optional)")
        self.task_box.setMaxLength(90)
        self.task_box.setAccessibleName("What are you working on")
        self.task_box.setText(self.task)
        self.task_box.textChanged.connect(self._task_changed)
        self.task_box.editingFinished.connect(self._save)
        inside.addWidget(self.task_box)
        room.addWidget(card, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.go_button = button("Start", self._toggle, "main", "Start or pause the timer")
        row.addWidget(self.go_button)
        self.reset_button = button("Reset", self._reset, "", "Back to the start of this stretch")
        row.addWidget(self.reset_button)
        self.skip_button = button("Skip", self._skip, "", "Go to the next stretch")
        row.addWidget(self.skip_button)
        row.addStretch(1)
        room.addLayout(row)

        settings = QFrame()
        settings.setObjectName("card")
        inside = QVBoxLayout(settings)
        inside.setContentsMargins(16, 10, 16, 10)
        inside.setSpacing(8)
        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(label("Focus", "dim"))
        self.focus_box = self._combo(FOCUS, self.focus, "Minutes of focus")
        line.addWidget(self.focus_box)
        line.addWidget(label("Short break", "dim"))
        self.short_box = self._combo(SHORT, self.short, "Minutes of a short break")
        line.addWidget(self.short_box)
        line.addWidget(label("Long break", "dim"))
        self.long_box = self._combo(LONG, self.long, "Minutes of a long break")
        line.addWidget(self.long_box)
        line.addStretch(1)
        inside.addLayout(line)
        line = QHBoxLayout()
        line.setSpacing(8)
        self.auto_switch = Switch(self.auto)
        self.auto_switch.setAccessibleName("Start the next stretch by itself")
        self.auto_switch.changed.connect(self._auto_changed)
        line.addWidget(self.auto_switch)
        line.addWidget(label("Start the next stretch by itself"))
        line.addStretch(1)
        inside.addLayout(line)
        room.addWidget(settings)

        self.said = label("Pick a stretch of time, then press Start. A card and a sound tell you when it is over.", "dim", True)
        room.addWidget(self.said)

        self.body.addLayout(room, 1)
        self.beat = QTimer(self)
        self.beat.setInterval(200)
        self.beat.timeout.connect(self._tick)
        self.quiet = False
        self._paint()
        if rest.strip().isdigit():
            minutes = max(1, min(240, int(rest.strip())))
            self.task = f"{minutes} minutes"
            self.task_box.setText(self.task)

    @staticmethod
    def _pick(value: Any, choices: tuple[int, ...], fallback: int) -> int:
        try:
            number = int(value)
        except (TypeError, ValueError):
            number = fallback
        return number if number in choices else fallback

    def _combo(self, choices: tuple[int, ...], value: int, tip: str) -> Combo:
        box = Combo()
        box.setAccessibleName(tip)
        for number in choices:
            box.addItem(f"{number} min", number)
        box.setCurrentIndex(choices.index(value))
        box.currentIndexChanged.connect(self._settings_changed)
        return box

    def _seconds(self) -> int:
        return minutes_of(self.phase, self.focus, self.short, self.long) * 60

    def _today_text(self) -> str:
        return f"Today: {self.done} focus {'session' if self.done == 1 else 'sessions'}, {self.minutes} min"

    def _paint(self) -> None:
        total = max(1, self._seconds())
        elapsed = 1.0 - max(0.0, self.remaining) / total
        self.ring.share = elapsed
        self.ring.time = clock(self.remaining)
        self.ring.phase = self.phase
        self.ring.note = f"Round {self.done % ROUND + 1} of {ROUND}" if self.phase == "Focus" else "Break"
        self.ring.update()
        self.today.setText(self._today_text())
        self.go_button.setText("Pause" if self.running else ("Start" if self.remaining >= self._seconds() - 0.5 else "Continue"))
        self.rename(f"Focus timer - {clock(self.remaining)} - {self.phase}" if self.running else "Focus timer")

    def _task_changed(self, text: str) -> None:
        self.task = text.strip()[:90]

    def _auto_changed(self, on: bool) -> None:
        self.auto = on
        self._save()

    def _settings_changed(self) -> None:
        if self.quiet:
            return
        self.focus = int(self.focus_box.currentData())
        self.short = int(self.short_box.currentData())
        self.long = int(self.long_box.currentData())
        if not self.running:
            self.remaining = float(self._seconds())
        self._paint()
        self._save()

    def _lock_settings(self, locked: bool) -> None:
        for widget in (self.focus_box, self.short_box, self.long_box, self.auto_switch, self.task_box):
            widget.setEnabled(not locked)

    def _toggle(self) -> None:
        if self.running:
            self.remaining = max(0.0, self.deadline - time.monotonic())
            self.running = False
            self.beat.stop()
            self._lock_settings(False)
            self._paint()
            self._save()
            return
        if self.remaining <= 0:
            self.remaining = float(self._seconds())
        self.running = True
        self.deadline = time.monotonic() + self.remaining
        self.beat.start()
        self.shown = -1
        self._lock_settings(True)
        self._paint()
        self._save()

    def _reset(self) -> None:
        self.running = False
        self.beat.stop()
        self.remaining = float(self._seconds())
        self._lock_settings(False)
        self._paint()
        self.said.setText("Back to the start of this stretch.")

    def _skip(self) -> None:
        was = self.running
        self.running = False
        self.beat.stop()
        if self.phase == "Focus":
            self.phase = after("Focus", self.done + 1)
        else:
            self.phase = "Focus"
        self.remaining = float(self._seconds())
        self._lock_settings(False)
        self._paint()
        self._save()
        if was:
            self._begin()

    def _begin(self) -> None:
        if self.running or self.phase == "":
            return
        self.running = True
        self.deadline = time.monotonic() + self.remaining
        self.beat.start()
        self.shown = -1
        self._lock_settings(True)
        self._paint()

    def _tick(self) -> None:
        if not self.running:
            return
        left = self.deadline - time.monotonic()
        if left <= 0:
            self._done()
            return
        self.remaining = left
        seconds = int(left + 0.999)
        if seconds != self.shown:
            self.shown = seconds
            self._paint()
        self.ring.share = 1.0 - max(0.0, left) / max(1, self._seconds())
        self.ring.time = clock(left)
        self.ring.update()

    def _done(self) -> None:
        was = self.phase
        self.running = False
        self.beat.stop()
        self.remaining = 0.0
        self._paint()
        QApplication.beep()
        if was == "Focus":
            self.done += 1
            self.minutes += self.focus
            self.phase = after("Focus", self.done)
            title = "Focus done"
            text = f"Nice work. Time for a {minutes_of(self.phase, self.focus, self.short, self.long)} minute break."
            self.said.setText("Focus done. Take the break - you earned it.")
        else:
            self.phase = "Focus"
            title = "Break is over"
            text = "Ready for another focus session?"
            self.said.setText("Break is over. Press Start when you are ready.")
        try:
            Note(title, text, "focus").come()
        except Exception:
            toast(self, title)
        self.remaining = float(self._seconds())
        self._lock_settings(False)
        self._save()
        self._paint()
        if self.auto:
            self._begin()

    def _save(self) -> None:
        if self.quiet:
            return
        write_json(art(DATA), {
            "focus": self.focus,
            "short": self.short,
            "long": self.long,
            "auto": self.auto,
            "task": self.task,
            "day": date.today().isoformat(),
            "done": self.done,
            "minutes": self.minutes,
        })

    def keyPressEvent(self, a0: Any) -> None:
        if a0 and a0.key() == Qt.Key.Key_Space and not isinstance(self.focusWidget(), QLineEdit):
            self._toggle()
            a0.accept()
            return
        super().keyPressEvent(a0)

    def closeEvent(self, a0: Any) -> None:
        if self.running:
            self.remaining = max(0.0, self.deadline - time.monotonic())
        self.beat.stop()
        self._save()
        super().closeEvent(a0)
