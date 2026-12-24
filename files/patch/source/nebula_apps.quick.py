"""Quick texts: what you write again and again. Type its short word in the search, press Enter, and it is there."""

import re
import time
from datetime import datetime
from typing import Any

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import NebulaWindow, art, button, fill, label, mark, read_json, toast, write_json

LONGEST = 20_000
# What is filled in when it is used
PARTS = (("Day", "{date}"), ("Time", "{time}"), ("Weekday", "{day}"), ("What I copied", "{copied}"))


def read() -> list[dict[str, Any]]:
    found = read_json(art("quick.json"), [])
    if not isinstance(found, list):
        return []
    return [{"id": f["id"], "name": str(f.get("name") or "")[:80], "short": str(f.get("short") or "")[:20], "text": str(f.get("text") or "")[:LONGEST]} for f in found if isinstance(f, dict) and isinstance(f.get("id"), int)]


def write(rows: list[dict[str, Any]]) -> None:
    write_json(art("quick.json"), rows)


def title(one: dict[str, Any]) -> str:
    return one["name"] or " ".join(one["text"].split())[:40] or "New text"


def find(words: str) -> dict[str, Any] | None:
    rows, words = read(), words.strip().lower()
    return next((r for test in (lambda r: str(r["id"]) == words, lambda r: r["short"].lower() == words, lambda r: r["name"].lower() == words) for r in rows if words and test(r)), None)


def filled(text: str, copied: str = "", now: datetime | None = None) -> str:
    """The text with today's date and so on in it. What was copied goes in as it is, even with such signs in it."""
    now = now or datetime.now()
    have = {"date": f"{now.day} {now.strftime('%B %Y')}", "time": now.strftime("%H:%M"), "day": now.strftime("%A"), "copied": copied}
    return re.sub(r"\{(date|time|day|copied)\}", lambda m: have[m[1]], text)


def copy(one: dict[str, Any]) -> bool:
    board = QApplication.clipboard()
    if not board:
        return False
    text = filled(one["text"], board.text() if "{copied}" in one["text"] else "")
    if text:
        board.setText(text)
    return bool(text)


def use(words: str) -> bool:
    """Copies it and pastes it into the program you came from, as soon as the search is gone."""
    from nebula_apps.clips import _paste

    one = find(words)
    if not one or not copy(one):
        return False

    def go(tries: int = 0) -> None:
        there = win.active_window()
        if there and not QApplication.activeWindow():
            _paste(there)
        elif tries < 8:
            QTimer.singleShot(120, lambda: go(tries + 1))

    QTimer.singleShot(260, go)
    return True


class Quick(NebulaWindow):
    app_name, app_code = "Quick texts", "\ue8d2"

    def __init__(self, rest: str = ""):
        super().__init__("Quick texts", (860, 560), (660, 420))
        self.rows = read()
        self.id = self.rows[0]["id"] if self.rows else 0
        self.filling = False
        self.tools.addWidget(button("New text", self.new, "", "Ctrl+N"))
        whole = QHBoxLayout()
        whole.setContentsMargins(14, 2, 16, 14)
        whole.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find")
        self.search.textChanged.connect(lambda _: self.show_())
        left.addWidget(self.search)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFixedWidth(226)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 4, 0)
        self.list.setSpacing(4)
        area.setWidget(holder)
        left.addWidget(area, 1)
        whole.addLayout(left)
        right = QVBoxLayout()
        right.setSpacing(8)
        names = QHBoxLayout()
        self.name, self.short = QLineEdit(), QLineEdit()
        self.name.setPlaceholderText("Its name, like: My address")
        self.short.setPlaceholderText("Short word, like: adr")
        self.short.setToolTip("Type it in the search, press Enter, and the text is pasted where you were")
        self.short.setMaxLength(20)
        self.name.setMaxLength(80)
        names.addWidget(self.name, 3)
        names.addWidget(self.short, 2)
        right.addLayout(names)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("The text itself")
        right.addWidget(fill(self.text), 1)
        parts = QHBoxLayout()
        parts.setSpacing(5)
        parts.addWidget(label("Fill in", "dim"))
        for name, sign in PARTS:
            parts.addWidget(button(name, lambda sign=sign: (self.text.insertPlainText(sign), self.text.setFocus()), "", sign))
        parts.addStretch(1)
        right.addLayout(parts)
        foot = QHBoxLayout()
        self.hint = label("", "dim", True)
        foot.addWidget(self.hint, 1)
        foot.addWidget(button("Delete", self.drop))
        foot.addWidget(button("Copy it", self.take, "main"))
        right.addLayout(foot)
        whole.addLayout(right, 1)
        self.body.addLayout(whole, 1)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(400)
        self.wait.timeout.connect(self.keep)
        for box in (self.name, self.short, self.text):
            box.textChanged.connect(self._typed)
        self.gone: tuple[int, dict[str, Any]] | None = None
        if not self.rows:
            self.new()
        self.pick(self.id)

    def go(self, rest: str) -> None: ...

    def one(self) -> dict[str, Any] | None:
        return next((r for r in self.rows if r["id"] == self.id), None)

    def new(self) -> None:
        self.keep()
        empty = next((r for r in self.rows if not r["name"] and not r["text"]), None)
        if not empty:
            empty = {"id": max(int(time.time() * 1000), max((r["id"] for r in self.rows), default=0) + 1), "name": "", "short": "", "text": ""}
            self.rows.insert(0, empty)
        self.search.clear()
        self.pick(empty["id"])
        self.name.setFocus()

    def pick(self, key: int) -> None:
        if key != self.id:
            self.keep()
        self.id = key
        one = self.one() or {"name": "", "short": "", "text": ""}
        self.filling = True
        self.name.setText(one["name"])
        self.short.setText(one["short"])
        self.text.setPlainText(one["text"])
        self.filling = False
        self.show_()

    def _typed(self) -> None:
        if not self.filling:
            self.wait.start()

    def keep(self) -> None:
        self.wait.stop()
        if one := self.one():
            new = {"name": self.name.text().strip(), "short": "".join(self.short.text().split()), "text": self.text.toPlainText()[:LONGEST]}
            if any(one[k] != v for k, v in new.items()):
                one.update(new)
                write([r for r in self.rows if r["name"] or r["text"]])
                self.show_()

    def show_(self) -> None:
        while item := self.list.takeAt(0):
            if made := item.widget():
                made.deleteLater()
        words = self.search.text().lower().split()
        for one in self.rows:
            if all(w in f"{one['name']} {one['short']} {one['text']}".lower() for w in words):
                made = button(title(one)[:24] + (f"\n{one['short']}" if one["short"] else ""), lambda key=one["id"]: self.pick(key), "nav")
                made.setMinimumHeight(46 if one["short"] else 34)
                mark(made, one["id"] == self.id)
                self.list.addWidget(made)
        self.list.addStretch(1)
        one = self.one()
        short = one["short"] if one else ""
        twice = short and sum(r["short"].lower() == short.lower() for r in self.rows) > 1
        self.hint.setText("Another text has this short word already" if twice else f"Open the search, type {short} and press Enter: it is pasted where you were" if short else "With a short word you can paste it from the search")

    def take(self) -> None:
        self.keep()
        one = self.one()
        toast(self, "Copied. Ctrl+V pastes it" if one and copy(one) else "There is no text yet")

    def drop(self) -> None:
        if not (one := self.one()):
            return
        self.wait.stop()
        self.gone = (self.rows.index(one), one)
        self.rows.remove(one)
        write([r for r in self.rows if r["name"] or r["text"]])
        self.id = 0
        if self.rows:
            self.pick(self.rows[min(self.gone[0], len(self.rows) - 1)]["id"])
        else:
            self.new()
        if one["name"] or one["text"]:
            toast(self, "It is gone. Ctrl+Z brings it back")

    def back(self) -> None:
        if self.gone:
            at, one = self.gone
            self.gone = None
            self.rows.insert(at, one)
            write([r for r in self.rows if r["name"] or r["text"]])
            self.pick(one["id"])

    def keyPressEvent(self, a0: Any) -> None:
        from PyQt6.QtCore import Qt

        if a0.modifiers() & Qt.KeyboardModifier.ControlModifier and a0.key() in (Qt.Key.Key_N, Qt.Key.Key_Z):
            self.new() if a0.key() == Qt.Key.Key_N else self.back()
        else:
            super().keyPressEvent(a0)

    def closeEvent(self, a0: Any) -> None:
        self.keep()
        super().closeEvent(a0)
