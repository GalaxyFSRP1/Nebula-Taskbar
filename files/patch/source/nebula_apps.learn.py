"""Cards with a question and an answer. What you know comes back later and later, what you don't know comes back soon."""

import random
import re
import time
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QMenu, QPlainTextEdit, QProgressBar, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from nebula_apps.look import SOFT, Ask, NebulaWindow, art, button, label, look, read_json, style, toast, write_json

STEPS = (0, 1, 3, 7, 16, 35, 90)  # days until a card comes back, by how often you knew it
MOST = 2000


def read() -> list[dict[str, Any]]:
    found = read_json(art("learn.json"), [])
    sets = []
    for one in found if isinstance(found, list) else []:
        if isinstance(one, dict) and one.get("id") and one.get("name"):
            cards = [{"a": str(c["a"]), "b": str(c["b"]), "box": min(len(STEPS) - 1, max(0, c["box"])) if isinstance(c.get("box"), int) else 0, "due": str(c.get("due") or "")} for c in one.get("cards") or [] if isinstance(c, dict) and c.get("a") and c.get("b")]
            sets.append({"id": one["id"], "name": str(one["name"]), "turned": bool(one.get("turned")), "cards": cards})
    return sets


def write(sets: list[dict[str, Any]]) -> None:
    write_json(art("learn.json"), sets)


def change(key: Any, work: Callable[[dict[str, Any]], Any]) -> None:
    sets = read()
    for one in sets:
        if one["id"] == key:
            work(one)
    write(sets)


def due(one: dict[str, Any]) -> list[dict[str, Any]]:
    today = date.today().isoformat()
    return [c for c in one["cards"] if c["due"] <= today]


def answer(key: Any, card: dict[str, Any], knew: bool, late: bool = False) -> None:
    """late: you knew it only after you missed it, so it comes back tomorrow."""
    def work(one: dict[str, Any]) -> None:
        for c in one["cards"]:
            if c["a"] == card["a"] and c["b"] == card["b"]:
                c["box"] = min(c["box"] + 1, len(STEPS) - 1) if knew and not late else 0
                c["due"] = (date.today() + timedelta(1 if late else STEPS[c["box"]])).isoformat()

    change(key, work)


def understand(text: str) -> list[tuple[str, str]]:
    """One card in each line: hola = hello. Also with a tab, which is what other programs and tables give you."""
    cards = []
    for line in text.splitlines():
        parts = re.split(r"\t+|\s+=\s+|\s+[\u2013\u2014]\s+|\s*;\s+", line.strip(), maxsplit=1)
        if len(parts) == 1:
            parts = line.strip().split("=", 1)
        if len(parts) == 2 and parts[0].strip() and parts[1].strip():
            cards.append((parts[0].strip()[:400], parts[1].strip()[:400]))
    return list(dict.fromkeys(cards))[:MOST]


class Sheet(QWidget):
    """The big card. A click turns it."""

    def __init__(self, turn: Callable[[], None]):
        super().__init__()
        self.turn = turn
        self.text, self.more, self.open = "", "", False
        self.setMinimumHeight(220)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def tell(self, text: str, more: str, open_: bool) -> None:
        self.text, self.more, self.open = text, more, open_
        self.setAccessibleName(text + (f". {more}" if open_ else ""))
        self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        self.turn()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        room = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        paint.setPen(QPen(look.gradient(room.left(), room.top(), room.right(), room.bottom()), 1.8))
        paint.setBrush(QColor(8, 13, 32, 190))
        paint.drawRoundedRect(room, 16, 16)
        flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
        inside = room.adjusted(28, 18, -28, -18)
        top = QRectF(inside.x(), inside.y(), inside.width(), inside.height() * (0.42 if self.open else 0.86))

        def words(text: str, place: QRectF, big: int, color: str) -> None:
            font = QFont("Nebula UI")
            font.setBold(True)
            for size in range(big, 12, -2):
                font.setPixelSize(size)
                need = QFontMetrics(font).boundingRect(place.toRect(), int(flags), text)
                if need.height() <= place.height() and need.width() <= place.width():
                    break
            paint.setFont(font)
            paint.setPen(QColor(color))
            paint.drawText(place, int(flags), text)

        words(self.text, top, 26 if self.open else 38, SOFT if self.open else "#ffffff")
        if self.open:
            paint.setPen(QPen(QColor(255, 255, 255, 40), 1))
            paint.drawLine(int(inside.x()), int(top.bottom() + 6), int(inside.right()), int(top.bottom() + 6))
            words(self.more, QRectF(inside.x(), top.bottom() + 12, inside.width(), inside.bottom() - top.bottom() - 12), 38, "#ffffff")
        elif self.more:
            font = QFont("Nebula UI")
            font.setPixelSize(13)
            paint.setFont(font)
            paint.setPen(QColor(SOFT))
            paint.drawText(QRectF(inside.x(), inside.bottom() - 20, inside.width(), 20), int(Qt.AlignmentFlag.AlignCenter), "Click or press Space to see the answer")


class Learn(NebulaWindow):
    app_name, app_code = "Learn", "\ue7c3"

    def __init__(self, rest: str = ""):
        super().__init__("Learn", (780, 620), (620, 440))
        self.now: dict[str, Any] | None = None
        self.queue: list[dict[str, Any]] = []
        self.done = self.wrong = 0
        self.open = self.every = False
        self.stack = QStackedWidget()
        self.stack.addWidget(self._first())
        self.stack.addWidget(self._writing())
        self.stack.addWidget(self._asking())
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 14, 14)
        room.addWidget(self.stack)
        self.body.addLayout(room, 1)
        self.seen: Any = None
        self.beat = QTimer(self)
        self.beat.setInterval(3000)
        self.beat.timeout.connect(self._look)
        self.beat.start()
        self._look()

    # ---- the list

    def _first(self) -> QWidget:
        page = QWidget()
        room = QVBoxLayout(page)
        room.setContentsMargins(0, 0, 0, 0)
        room.setSpacing(9)
        top = QHBoxLayout()
        self.line = QLineEdit()
        self.line.setPlaceholderText("A new set, like: Spanish, chapter 3")
        self.line.returnPressed.connect(self._new)
        top.addWidget(self.line, 1)
        top.addWidget(button("Add", self._new, "main"))
        room.addLayout(top)
        area = QScrollArea()
        area.setWidgetResizable(True)
        self.area = area
        room.addWidget(area, 1)
        return page

    def _look(self) -> None:
        """The desktop card changes them too."""
        now = (read(), date.today())
        if self.stack.currentIndex() == 0 and now != self.seen:
            self.seen = now
            self._show(now[0])

    def home(self) -> None:
        self.stack.setCurrentIndex(0)
        self.seen = None
        self._look()

    def _show(self, sets: list[dict[str, Any]]) -> None:
        holder = QWidget()
        room = QVBoxLayout(holder)
        room.setContentsMargins(0, 0, 6, 0)
        room.setSpacing(8)
        for one in sets:
            card = QFrame()
            card.setObjectName("card")
            row = QHBoxLayout(card)
            row.setContentsMargins(16, 11, 10, 11)
            row.setSpacing(10)
            words = QVBoxLayout()
            words.setSpacing(5)
            words.addWidget(label(one["name"], "title", True))
            many, wait = len(one["cards"]), len(due(one))
            known = sum(c["box"] >= 3 for c in one["cards"])
            words.addWidget(label(f"{many} card{'' if many == 1 else 's'},  {known} known well" if many else "No cards yet", "dim"))
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setFixedHeight(5)
            bar.setRange(0, max(1, many * 3))
            bar.setValue(sum(min(3, c["box"]) for c in one["cards"]))
            words.addWidget(bar)
            row.addLayout(words, 1)
            if wait:
                row.addWidget(button(f"Learn {wait}", lambda one=one: self.start(one), "main"))
            elif many:
                row.addWidget(button("Practice", lambda one=one: self.start(one, True), "", "Nothing is due today. This goes through all of them"))
            row.addWidget(button("Cards", lambda one=one: self.edit(one)))
            row.addWidget(button("\ue712", lambda one=one: self._menu(one), "tool", "More"))
            room.addWidget(card)
        if not sets:
            room.addWidget(label("Add a set, then write its cards like this, one in each line:\n\nhola = hello\ngracias = thank you\n\nWhat you know comes back after 1, 3, 7, 16, 35 and 90 days. What you don't know comes back right away.", "dim", True))
        room.addStretch(1)
        self.area.setWidget(holder)

    def _new(self) -> None:
        if name := self.line.text().strip()[:80]:
            one = {"id": int(time.time() * 1000), "name": name, "turned": False, "cards": []}
            write([one, *read()])
            self.line.clear()
            self.edit(one)

    def _menu(self, one: dict[str, Any]) -> None:
        def drop() -> None:
            write([s for s in read() if s["id"] != one["id"]])
            self.home()

        def update(**new: Any) -> None:
            change(one["id"], lambda s: s.update(new))
            self.home()

        menu = QMenu(self)
        menu.setStyleSheet(style())
        menu.addAction("Ask for the first side" if one["turned"] else "Ask the other way around", lambda: update(turned=not one["turned"]))
        menu.addAction("Rename...", lambda: Ask(self, "Rename", "What is it about?", [("Save", lambda text: update(name=text.strip()[:80] or one["name"])), ("Cancel", None)], one["name"]))
        menu.addAction("Start over", lambda: Ask(self, "Start over?", "All cards are new again.", [("Start over", lambda: update(cards=[{**c, "box": 0, "due": ""} for c in one["cards"]])), ("Cancel", None)]))
        menu.addSeparator()
        menu.addAction("Remove", lambda: Ask(self, f"Remove {one['name']}?", "Its cards are gone then.", [("Remove", drop), ("Cancel", None)]))
        menu.exec(self.cursor().pos())

    # ---- writing cards

    def _writing(self) -> QWidget:
        page = QWidget()
        room = QVBoxLayout(page)
        room.setContentsMargins(0, 0, 0, 0)
        room.setSpacing(9)
        self.title = label("", "big")
        room.addWidget(self.title)
        room.addWidget(label("One card in each line, with = between the two sides. You can paste a table from Excel or Quizlet too.", "dim", True))
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("hola = hello\ngracias = thank you")
        self.text.textChanged.connect(self._count)
        room.addWidget(self.text, 1)
        foot = QHBoxLayout()
        self.said = label("", "dim")
        foot.addWidget(self.said, 1)
        foot.addWidget(button("Cancel", self.home))
        foot.addWidget(button("Save", self._save, "main"))
        room.addLayout(foot)
        return page

    def edit(self, one: dict[str, Any]) -> None:
        self.now = one
        self.title.setText(one["name"])
        self.text.setPlainText("\n".join(f"{c['a']} = {c['b']}" for c in one["cards"]))
        self.stack.setCurrentIndex(1)
        self.text.setFocus()
        self._count()

    def _count(self) -> None:
        lines = [x for x in self.text.toPlainText().splitlines() if x.strip()]
        good = len(understand(self.text.toPlainText()))
        bad = sum(not understand(x) for x in lines)
        self.said.setText(f"{good} cards" + (f",  {bad} line{'' if bad == 1 else 's'} without an answer" if bad else ""))

    def _save(self) -> None:
        cards = understand(self.text.toPlainText())

        def work(one: dict[str, Any]) -> None:
            old = {(c["a"], c["b"]): c for c in one["cards"]}
            one["cards"] = [old.get(c) or {"a": c[0], "b": c[1], "box": 0, "due": ""} for c in cards]

        if self.now:
            change(self.now["id"], work)
        self.home()

    # ---- asking

    def _asking(self) -> QWidget:
        page = QWidget()
        room = QVBoxLayout(page)
        room.setContentsMargins(0, 0, 0, 0)
        room.setSpacing(10)
        top = QHBoxLayout()
        top.addWidget(button("Back", self.home))
        self.left = label("", "dim")
        top.addWidget(self.left)
        top.addStretch(1)
        room.addLayout(top)
        self.way = QProgressBar()
        self.way.setTextVisible(False)
        self.way.setFixedHeight(5)
        room.addWidget(self.way)
        self.sheet = Sheet(self.turn)
        room.addWidget(self.sheet, 1)
        foot = QHBoxLayout()
        self.buttons = [button("Not yet", lambda: self.say(False), "", "1"), button("I knew it", lambda: self.say(True), "main", "2")]
        for part in self.buttons:
            part.setMinimumHeight(44)
            part.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            foot.addWidget(part, 1)
        room.addLayout(foot)
        return page

    def start(self, one: dict[str, Any], all_: bool = False) -> None:
        self.now = one
        self.queue = list(one["cards"] if all_ else due(one))
        random.shuffle(self.queue)
        self.done = self.wrong = 0
        self.every = all_
        self.stack.setCurrentIndex(2)
        self.setFocus()
        self._next()

    def _next(self) -> None:
        self.open = False
        for part in self.buttons:
            part.setEnabled(False)
        self.way.setRange(0, max(1, self.done + len(self.queue)))
        self.way.setValue(self.done)
        if not self.queue:
            self.left.setText("")
            self.sheet.tell("All done", "", False)
            toast(self, f"{self.done} cards" + (f", {self.wrong} of them took you more than once" if self.wrong else ", all of them right away"))
            QTimer.singleShot(1600, lambda: self.home() if self.stack.currentIndex() == 2 and not self.queue else None)
            return
        self.left.setText(f"{len(self.queue)} to go")
        self._tell()

    def _tell(self) -> None:
        card, turned = self.queue[0], bool(self.now and self.now["turned"])
        self.sheet.tell(card["b"] if turned else card["a"], card["a"] if turned else card["b"], self.open)

    def turn(self) -> None:
        if self.queue and self.stack.currentIndex() == 2:
            self.open = not self.open
            for part in self.buttons:
                part.setEnabled(self.open)
            self._tell()

    def say(self, knew: bool) -> None:
        if not self.queue or not self.open or not self.now:
            return
        card = self.queue.pop(0)
        again = card.get("again")
        if not knew and not again:
            answer(self.now["id"], card, False)
        elif knew and (again or not self.every):  # going through all of them for practice doesn't push them further away
            answer(self.now["id"], card, True, bool(again))
        if knew:
            self.done += 1
        else:
            self.wrong += not again
            self.queue.insert(min(len(self.queue), 4), {**card, "again": True})
        self._next()

    def keyPressEvent(self, a0: Any) -> None:
        if self.stack.currentIndex() == 2 and a0.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.turn()
        elif self.stack.currentIndex() == 2 and a0.key() in (Qt.Key.Key_1, Qt.Key.Key_Left, Qt.Key.Key_2, Qt.Key.Key_Right):
            self.say(a0.key() in (Qt.Key.Key_2, Qt.Key.Key_Right))
        elif self.stack.currentIndex() and a0.key() == Qt.Key.Key_Escape:
            self.home()
        else:
            super().keyPressEvent(a0)
