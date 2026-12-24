"""Notes in colors. Any of them can stay on the screen, above your windows, like paper that sticks there."""

import re
import time
from typing import Any

from PyQt6.QtCore import QPoint, QRect, Qt, QTimer
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPen, QTextCursor
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QPlainTextEdit, QScrollArea, QSizeGrip, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import NebulaWindow, art, button, fill, label, mark, read_json, style, when, write_json

COLORS = ("#2ea0ff", "#8a5cff", "#e8447a", "#ff9d3b", "#ffd84d", "#4fd17a")

OPEN, DONE = "\u2610 ", "\u2611 "  # the boxes in front of a line. They are only letters, so a note stays plain text


class Lines(QPlainTextEdit):
    """Text with boxes to tick. A click on a box ticks it, and Enter after such a line starts the next one."""

    def __init__(self) -> None:
        super().__init__()
        self.setMouseTracking(True)

    def _swap(self, block: Any, old: str, new: str) -> None:
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, len(old))
        cursor.insertText(new)

    def box(self) -> None:
        """Every line you marked gets a box, or loses it."""
        cursor, page = self.textCursor(), self.document()
        if page is None:
            return
        first, last = page.findBlock(cursor.selectionStart()).blockNumber(), page.findBlock(cursor.selectionEnd()).blockNumber()
        rows = [page.findBlockByNumber(i) for i in range(first, last + 1)]
        away = all(row.text().startswith((OPEN, DONE)) for row in rows)
        cursor.beginEditBlock()
        for row in rows:
            if row.text().startswith((OPEN, DONE)):
                if away:
                    self._swap(row, OPEN, "")
            elif row.text().strip() or first == last:
                self._swap(row, "", OPEN)
        cursor.endEditBlock()
        self.setFocus()

    def _at(self, a0: Any) -> Any:
        """The line whose box is under the mouse."""
        cursor = self.cursorForPosition(a0.position().toPoint())
        row = cursor.block()
        if not row.text().startswith((OPEN, DONE)):
            return None
        start = QTextCursor(row)
        left = self.cursorRect(start)
        start.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.MoveAnchor, 2)
        right = self.cursorRect(start)
        return row if left.left() - 2 <= a0.position().x() < right.left() and left.top() <= a0.position().y() <= left.bottom() else None

    def mouseMoveEvent(self, a0: Any) -> None:
        super().mouseMoveEvent(a0)
        if (port := self.viewport()) is not None:
            port.setCursor(Qt.CursorShape.PointingHandCursor if self._at(a0) else Qt.CursorShape.IBeamCursor)

    def mousePressEvent(self, a0: Any) -> None:
        row = self._at(a0) if a0.button() == Qt.MouseButton.LeftButton else None
        if row is None:
            super().mousePressEvent(a0)
        else:
            self._swap(row, OPEN, DONE if row.text().startswith(OPEN) else OPEN)

    def keyPressEvent(self, a0: Any) -> None:
        row = self.textCursor().block()
        if a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.box()
                return
            if not a0.modifiers() and not self.textCursor().hasSelection() and self.textCursor().positionInBlock() >= 2 and row.text().startswith((OPEN, DONE)):
                if row.text().strip() in (OPEN.strip(), DONE.strip()):
                    self._swap(row, OPEN, "")  # Enter on an empty one ends the list
                else:
                    self.textCursor().insertText("\n" + OPEN)
                    self.ensureCursorVisible()
                return
        super().keyPressEvent(a0)


def ordered(notes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The ones you pinned are always on top."""
    return sorted(notes, key=lambda n: not n.get("pin"))


def boxes(note: dict[str, Any]) -> str:
    lines = str(note.get("text")).splitlines()
    ready, all_ = sum(line.startswith(DONE) for line in lines), sum(line.startswith((OPEN, DONE)) for line in lines)
    return f"   {ready} of {all_} done" if all_ else ""


class Store:
    """All notes. Windows and pieces of paper look at the same ones."""

    def __init__(self) -> None:
        found = read_json(art("notes.json"), [])
        self.notes: list[dict[str, Any]] = [n for n in found if isinstance(n, dict) and "id" in n] if isinstance(found, list) else []
        self.papers: dict[int, "Paper"] = {}
        self.window: "Notes | None" = None
        self.later = QTimer()
        self.later.setSingleShot(True)
        self.later.setInterval(500)
        self.later.timeout.connect(self.write)

    def write(self) -> None:
        self.later.stop()
        write_json(art("notes.json"), self.notes)

    def new(self, text: str = "") -> dict[str, Any]:
        note = {"id": max((n["id"] for n in self.notes), default=0) + 1, "text": text, "color": COLORS[len(self.notes) % len(COLORS)], "when": time.time()}
        self.notes.insert(0, note)
        self.later.start()
        return note

    def change(self, note: dict[str, Any], by: Any, **new: Any) -> None:
        note.update(new)
        if "text" in new:
            note["when"] = time.time()
        self.later.start()
        if (paper := self.papers.get(note["id"])) and paper is not by:
            paper.again()
        if self.window and self.window is not by:
            self.window.again()

    def drop(self, note: dict[str, Any]) -> None:
        if paper := self.papers.pop(note["id"], None):
            paper.close()
        self.notes = [n for n in self.notes if n is not note]
        self.write()

    def stick(self, note: dict[str, Any], on: bool) -> None:
        note["stick"] = on
        self.later.start()
        if on and note["id"] not in self.papers:
            self.papers[note["id"]] = paper = Paper(note)
            paper.show()
            win.above_all(int(paper.winId()))
        elif not on and (paper := self.papers.pop(note["id"], None)):
            paper.close()


_store: Store | None = None


def store() -> Store:
    global _store
    _store = _store or Store()
    return _store


def bring_back() -> None:
    """When the PC starts: the pieces of paper that were on the screen."""
    if any(isinstance(n, dict) and n.get("stick") for n in read_json(art("notes.json"), []) or []):
        for note in store().notes:
            if note.get("stick"):
                store().stick(note, True)


def first_line(note: dict[str, Any]) -> str:
    return next((line.strip(" #*-\u2610\u2611") for line in str(note.get("text")).splitlines() if line.strip()), "Empty note")


class Paper(QWidget):
    def __init__(self, note: dict[str, Any]):
        super().__init__(None, win.TOOL | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.note = note
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Note")
        self.setMinimumSize(170, 110)
        self.grab_: QPoint | None = None
        whole = QVBoxLayout(self)
        whole.setContentsMargins(10, 6, 8, 6)
        whole.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(0)
        top.addStretch(1)
        for code, action, tip in (("\ue73a", lambda: self.text.box(), "A box to tick in front of the line (Ctrl+Enter)"), ("\ue710", self.another, "Another note"), ("\ue790", self.color, "Another color"), ("\ue70b", self.all, "All notes"), ("\ue8bb", lambda: store().stick(self.note, False), "Take it off the screen. The note stays")):
            top.addWidget(button(code, action, "cross", tip))
        whole.addLayout(top)
        self.text = Lines()
        self.text.setPlaceholderText("Write something")
        self.text.textChanged.connect(self._typed)
        whole.addWidget(self.text, 1)
        whole.addWidget(QSizeGrip(self), 0, Qt.AlignmentFlag.AlignRight)
        self.again()
        room = note.get("room")
        screens = [s.availableGeometry() for s in QGuiApplication.screens()]
        if isinstance(room, list) and len(room) == 4 and any(s.intersects(QRect(*room)) for s in screens):
            self.setGeometry(*room)
        else:
            where = screens[0] if screens else QRect(0, 0, 1900, 1000)
            shift = 26 * (len(store().papers) % 8)
            self.setGeometry(where.right() - 290 - shift, where.top() + 40 + shift, 260, 220)

    def again(self) -> None:
        self.setStyleSheet(style() + "QPlainTextEdit { background: transparent; border: none; font-size: 14px; padding: 2px; color: #ffffff; } QPushButton#cross { min-width: 24px; max-width: 24px; min-height: 22px; max-height: 22px; font-size: 13px; color: #ffffff; }")
        if self.text.toPlainText() != self.note["text"]:
            self.text.blockSignals(True)
            self.text.setPlainText(self.note["text"])
            self.text.blockSignals(False)
        self.update()

    def _typed(self) -> None:
        store().change(self.note, self, text=self.text.toPlainText())

    def another(self) -> None:
        store().stick(store().new(), True)
        if store().window:
            store().window.again()  # type: ignore[union-attr]

    def color(self) -> None:
        now = self.note.get("color")
        store().change(self.note, self, color=COLORS[(COLORS.index(now) + 1) % len(COLORS) if now in COLORS else 0])
        self.update()

    def all(self) -> None:
        from nebula_apps.hub import open_app

        open_app("notes")

    def mousePressEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.LeftButton:
            handle = self.windowHandle()
            if win.LINUX and handle and handle.startSystemMove():
                return
            self.grab_ = a0.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, a0: Any) -> None:
        if self.grab_ is not None and a0.buttons() & Qt.MouseButton.LeftButton:
            self.move(a0.globalPosition().toPoint() - self.grab_)

    def mouseReleaseEvent(self, a0: Any) -> None:
        self.grab_ = None

    def _place(self) -> None:
        if self.isVisible():
            room = self.geometry()
            store().change(self.note, self, room=[room.x(), room.y(), room.width(), room.height()])

    def moveEvent(self, a0: Any) -> None:
        self._place()

    def resizeEvent(self, a0: Any) -> None:
        self._place()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(str(self.note.get("color")))
        ground = QColor.fromHslF(max(0.0, color.hslHueF()), 0.55, 0.17, 0.95)
        paint.setPen(QPen(color, 1.4))
        paint.setBrush(ground)
        paint.drawRoundedRect(self.rect().toRectF().adjusted(1, 1, -1, -1), 11, 11)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(color)
        paint.drawRoundedRect(12, 12, 34, 5, 2.5, 2.5)


class Card(QFrame):
    def __init__(self, note: dict[str, Any], action: Any, on: bool):
        super().__init__()
        self.setObjectName("tile")
        self.action = action
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"#tile {{ border-left: 4px solid {note.get('color')};" + (f" background: {QColor(str(note.get('color'))).darker(260).name()};" if on else "") + " }")
        inside = QVBoxLayout(self)
        inside.setContentsMargins(12, 8, 10, 8)
        inside.setSpacing(2)
        inside.addWidget(label(("\ue718  " if note.get("pin") else "") + first_line(note)[:32], "title"))
        inside.addWidget(label(when(float(note.get("when") or 0)) + boxes(note) + ("   on the screen" if note.get("stick") else ""), "dim"))

    def mousePressEvent(self, a0: Any) -> None:
        self.action()


class Notes(NebulaWindow):
    app_name, app_code = "Notes", "\ue718"

    def __init__(self, rest: str = ""):
        super().__init__("Notes", (860, 560), (600, 360))
        self.store = store()
        self.store.window = self
        self.destroyed.connect(lambda *_: setattr(store(), "window", None))
        self.tools.addWidget(button("\ue710", self.new, "tool", "New note (Ctrl+N)"))
        room = QHBoxLayout()
        room.setContentsMargins(14, 2, 14, 14)
        room.setSpacing(12)
        left = QVBoxLayout()
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find in your notes")
        self.find.textChanged.connect(self.again)
        left.addWidget(self.find)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFixedWidth(262)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.setSpacing(6)
        area.setWidget(holder)
        left.addWidget(area, 1)
        room.addLayout(left)
        right = QVBoxLayout()
        self.text = Lines()
        self.text.setPlaceholderText("Write something. It is saved by itself.")
        self.text.textChanged.connect(self._typed)
        right.addWidget(fill(self.text), 1)
        foot = QHBoxLayout()
        foot.setSpacing(6)
        for color in COLORS:
            dot = button("", lambda color=color: self._set(color=color), "", "This color")
            dot.setFixedSize(24, 24)
            dot.setStyleSheet(f"background: {color}; border: 1px solid rgba(255,255,255,0.3); border-radius: 12px; padding: 0;")
            foot.addWidget(dot)
        foot.addStretch(1)
        foot.addWidget(button("\ue73a", lambda: self.text.box(), "tool", "A box to tick in front of the line, or all lines you marked (Ctrl+Enter)"))
        self.pin = button("\ue718", lambda: self._set(pin=not self.note.get("pin")), "tool", "Keep it at the top of the list")
        foot.addWidget(self.pin)
        self.stick = button("\ue7f4  On the screen", self._stick, "", "It stays above your windows")
        foot.addWidget(self.stick)
        foot.addWidget(button("\ue74d", self._drop, "tool", "Delete this note"))
        right.addLayout(foot)
        room.addLayout(right, 1)
        self.body.addLayout(room, 1)
        self.note = self.store.notes[0] if self.store.notes else self.store.new()
        if rest == "new":
            self.new()
        self._load()

    def go(self, rest: str) -> None:
        if rest == "new":
            self.new()

    def _load(self) -> None:
        self.text.blockSignals(True)
        self.text.setPlainText(self.note["text"])
        self.text.blockSignals(False)
        self.again()

    def again(self) -> None:
        if self.text.toPlainText() != self.note["text"]:
            self.text.blockSignals(True)
            self.text.setPlainText(self.note["text"])
            self.text.blockSignals(False)
        while self.list.count():
            if made := self.list.takeAt(0).widget():  # type: ignore[union-attr]
                made.hide()
                made.deleteLater()
        words = self.find.text().lower().split()
        for note in ordered(self.store.notes):
            if all(w in note["text"].lower() for w in words):
                self.list.addWidget(Card(note, lambda note=note: self.pick(note), note is self.note))
        self.list.addStretch(1)
        mark(self.stick, bool(self.note.get("stick")))
        self.stick.setText("\ue7f4  Take it off" if self.note.get("stick") else "\ue7f4  On the screen")
        mark(self.pin, bool(self.note.get("pin")))

    def pick(self, note: dict[str, Any]) -> None:
        self.note = note
        QTimer.singleShot(0, self._load)

    def new(self) -> None:
        self.find.clear()
        self.note = self.store.new()
        self._load()
        self.text.setFocus()

    def _typed(self) -> None:
        self.store.change(self.note, self, text=self.text.toPlainText())
        self.again()

    def _set(self, **new: Any) -> None:
        self.store.change(self.note, self, **new)
        self.again()

    def _stick(self) -> None:
        self.store.stick(self.note, not self.note.get("stick"))
        self.again()

    def _drop(self) -> None:
        from nebula_apps.look import Ask

        def go() -> None:
            self.store.drop(self.note)
            self.note = self.store.notes[0] if self.store.notes else self.store.new()
            self._load()

        Ask(self, "Delete this note?", first_line(self.note)[:80], [("Delete", go), ("Keep it", None)]) if self.note["text"].strip() else go()

    def closeEvent(self, a0: Any) -> None:
        self.store.window = None
        self.store.notes = [n for n in self.store.notes if re.search(r"\S", n["text"]) or n.get("stick")]
        self.store.write()
        super().closeEvent(a0)

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_N and a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.new()
