"""Things you want to do every day, and how many days in a row you did them."""

import time
from datetime import date, timedelta
from typing import Any

from PyQt6.QtCore import QLocale, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QMenu, QScrollArea, QVBoxLayout, QWidget

from nebula_apps.look import Ask, NebulaWindow, art, button, label, look, read_json, style, write_json

SHOWN = 21  # days


def read() -> list[dict[str, Any]]:
    found = read_json(art("habits.json"), [])
    return [{"id": str(f["id"]), "name": str(f["name"]), "days": [d for d in f.get("days", []) if isinstance(d, str)]} for f in found if isinstance(f, dict) and f.get("id") and f.get("name")] if isinstance(found, list) else []


def write(habits: list[dict[str, Any]]) -> None:
    write_json(art("habits.json"), habits)


def flip(key: str, day: str = "") -> None:
    day = day or date.today().isoformat()
    habits = read()
    for one in habits:
        if one["id"] == key:
            one["days"] = [d for d in one["days"] if d != day] if day in one["days"] else sorted([*one["days"], day])
    write(habits)


def add(name: str) -> None:
    if name.strip():
        write([*read(), {"id": f"{int(time.time() * 1000):x}", "name": name.strip()[:60], "days": []}])


def streak(one: dict[str, Any]) -> int:
    """Days in a row. Today only counts when it is done, but it doesn't end anything before it is over."""
    done, day, count = set(one["days"]), date.today(), 0
    if day.isoformat() not in done:
        day -= timedelta(1)
    while day.isoformat() in done:
        count += 1
        day -= timedelta(1)
    return count


class Days(QWidget):
    """The last three weeks as small squares. Click one if you forgot it."""

    clicked = pyqtSignal(str)

    def __init__(self, done: set[str]):
        super().__init__()
        self.done = done
        self.setFixedSize(SHOWN * 22 + 2, 36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def day(self, index: int) -> date:
        return date.today() - timedelta(SHOWN - 1 - index)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = paint.font()
        font.setPixelSize(9)
        paint.setFont(font)
        for i in range(SHOWN):
            day = self.day(i)
            room = QRectF(i * 22 + 1, 1, 19, 19)
            paint.setPen(QPen(QColor(255, 255, 255, 130 if i == SHOWN - 1 else 28), 1.3))
            paint.setBrush(look.gradient(0, 0, self.width(), 0) if day.isoformat() in self.done else QColor(255, 255, 255, 12))
            paint.drawRoundedRect(room, 5, 5)
            paint.setPen(QColor(200, 210, 235, 130))
            letter = QLocale.system().dayName(day.isoweekday(), QLocale.FormatType.NarrowFormat)
            if letter.isdigit():  # some languages have no letters for it here
                letter = QLocale.system().dayName(day.isoweekday(), QLocale.FormatType.ShortFormat)[:1]
            paint.drawText(QRectF(i * 22 - 2, 21, 25, 14), Qt.AlignmentFlag.AlignCenter, letter)

    def mouseMoveEvent(self, a0: Any) -> None:
        i = int(a0.position().x() // 22)
        self.setToolTip(QLocale.system().toString(self.day(i), QLocale.FormatType.LongFormat) if 0 <= i < SHOWN else "")

    def mouseReleaseEvent(self, a0: Any) -> None:
        i = int(a0.position().x() // 22)
        if 0 <= i < SHOWN:
            self.clicked.emit(self.day(i).isoformat())


class Habits(NebulaWindow):
    app_name, app_code = "Habits", "\ue9d5"

    def __init__(self, _: str = ""):
        super().__init__("Habits", (820, 560), (760, 360))
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 10, 14)
        room.setSpacing(9)
        top = QHBoxLayout()
        self.new = QLineEdit()
        self.new.setPlaceholderText("Something you want to do every day, like: drink water, read, practice")
        self.new.returnPressed.connect(self._add)
        top.addWidget(self.new, 1)
        top.addWidget(button("Add", self._add, "main"))
        room.addLayout(top)
        self.said = label("", "dim")
        room.addWidget(self.said)
        area = QScrollArea()
        area.setWidgetResizable(True)
        self.holder = QWidget()
        self.list = QVBoxLayout(self.holder)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.setSpacing(8)
        area.setWidget(self.holder)
        room.addWidget(area, 1)
        self.body.addLayout(room, 1)
        self.seen: Any = None
        self.beat = QTimer(self)
        self.beat.setInterval(2000)
        self.beat.timeout.connect(self._look)
        self.beat.start()
        self._look()

    def _look(self) -> None:
        """The card on the desktop changes them too, and at midnight there is a new day."""
        now = (read(), date.today())
        if now != self.seen:
            self.seen = now
            self._show(now[0])

    def _show(self, habits: list[dict[str, Any]]) -> None:
        while item := self.list.takeAt(0):
            if widget := item.widget():
                widget.deleteLater()
        today = date.today().isoformat()
        for one in habits:
            card = QFrame()
            card.setObjectName("card")
            row = QHBoxLayout(card)
            row.setContentsMargins(14, 10, 12, 8)
            row.setSpacing(12)
            done = today in one["days"]
            row.addWidget(button("Done" if done else "Do it", lambda key=one["id"]: self._flip(key, ""), "main" if done else "", "Today"))
            words = QVBoxLayout()
            words.setSpacing(1)
            words.addWidget(label(one["name"], "title", True))
            days = streak(one)
            words.addWidget(label(f"{days} days in a row" if days > 1 else "One day in a row" if days else "Starts today", "dim"))
            row.addLayout(words, 1)
            squares = Days(set(one["days"]))
            squares.clicked.connect(lambda day, key=one["id"]: self._flip(key, day))
            row.addWidget(squares)
            row.addWidget(button("\ue712", lambda one=one: self._menu(one), "tool", "More"))
            self.list.addWidget(card)
        self.list.addStretch(1)
        count = sum(today in one["days"] for one in habits)
        self.said.setText(("All done for today." if count == len(habits) else f"{count} of {len(habits)} done today.") + " Click a square if you forgot one." if habits else "Nothing here yet. Start with one, small and easy.")

    def _add(self) -> None:
        add(self.new.text())
        self.new.clear()
        self._look()

    def _flip(self, key: str, day: str) -> None:
        flip(key, day)
        self._look()

    def _menu(self, one: dict[str, Any]) -> None:
        def rename(text: str) -> None:
            if text.strip():
                write([h | {"name": text.strip()[:60]} if h["id"] == one["id"] else h for h in read()])
                self._look()

        def remove() -> None:
            write([h for h in read() if h["id"] != one["id"]])
            self._look()

        def up() -> None:
            habits = read()
            at = next((i for i, h in enumerate(habits) if h["id"] == one["id"]), 0)
            if at:
                habits[at - 1], habits[at] = habits[at], habits[at - 1]
                write(habits)
                self._look()

        menu = QMenu(self)
        menu.setStyleSheet(style())
        menu.addAction("Rename", lambda: Ask(self, "Another name", "", [("Save", rename), ("Cancel", None)], one["name"]))
        menu.addAction("Move up", up)
        menu.addAction("Remove", lambda: Ask(self, f"Remove {one['name']}?", "Its days are gone then too.", [("Remove", remove), ("Cancel", None)]))
        menu.exec(self.cursor().pos())
