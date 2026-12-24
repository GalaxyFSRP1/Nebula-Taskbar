"""Changes the text you copied: capitals, sorting, tidy JSON, links and more. Then paste it where you were."""

import base64
import json
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import quote, unquote

from PyQt6.QtCore import QEvent, QRect, Qt, QTimer
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QApplication, QGridLayout, QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import button, label, look, paint_back, style


def _lines(change: Callable[[list[str]], list[str]]) -> Callable[[str], str]:
    return lambda text: "\n".join(change(text.splitlines()))


def _sentence(text: str) -> str:
    return re.sub(r"(^|[.!?]\s+|\n)(\w)", lambda m: m[1] + m[2].upper(), text.lower())


def _numbered(lines: list[str]) -> list[str]:
    return [f"{i}. {line}" for i, line in enumerate(lines, 1)]


def _from64(text: str) -> str:
    text = re.sub(r"\s", "", text).replace("-", "+").replace("_", "/")
    return base64.b64decode(text + "=" * (-len(text) % 4), validate=True).decode("utf-8")


JOBS: tuple[tuple[str, Callable[[str], str]], ...] = (
    ("CAPITALS", str.upper),
    ("small letters", str.lower),
    ("First Letters", lambda text: re.sub(r"\b\w", lambda m: m[0].upper(), text.lower())),
    ("Like a sentence", _sentence),
    ("One space only", _lines(lambda lines: [" ".join(line.split()) for line in lines])),
    ("No empty lines", _lines(lambda lines: [line for line in lines if line.strip()])),
    ("Into one line", lambda text: " ".join(text.split())),
    ("Sort lines", _lines(lambda lines: sorted(lines, key=str.lower))),
    ("No double lines", _lines(lambda lines: list(dict.fromkeys(lines)))),
    ("Number lines", _lines(_numbered)),
    ("Tidy JSON", lambda text: json.dumps(json.loads(text), indent=2, ensure_ascii=False)),
    ("Short JSON", lambda text: json.dumps(json.loads(text), separators=(",", ":"), ensure_ascii=False)),
    ("For a link", lambda text: quote(text, safe="")),
    ("Out of a link", unquote),
    ("To Base64", lambda text: base64.b64encode(text.encode()).decode()),
    ("From Base64", _from64),
)


def facts(text: str) -> str:
    words = len(text.split())
    lines = len(text.splitlines())
    return f"{words} word{'' if words == 1 else 's'}, {len(text)} letters, {lines} line{'' if lines == 1 else 's'}"


class Panel(QWidget):
    now: "Panel | None" = None

    def __init__(self) -> None:
        self.back = win.active_window()
        super().__init__(None, win.TOOL | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        Panel.now = self
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Change copied text")
        self.setStyleSheet(style())
        self.setFixedSize(680, 540)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(16, 14, 16, 14)
        whole.setSpacing(9)
        whole.addWidget(label("Change copied text", "big"))
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("Copy some text first, or type here.")
        if board := QApplication.clipboard():
            self.text.setPlainText(board.text()[:500_000])
        whole.addWidget(self.text, 1)
        self.said = label("", "dim")
        whole.addWidget(self.said)
        grid = QGridLayout()
        grid.setSpacing(6)
        for index, (name, job) in enumerate(JOBS):
            part = button(name, lambda job=job: self.change(job))
            part.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            grid.addWidget(part, index // 4, index % 4)
        whole.addLayout(grid)
        foot = QHBoxLayout()
        foot.addWidget(button("Undo", self.text.undo, tip="Ctrl+Z"))
        self.loud = button("Read it aloud", self.read, tip="What you marked, or everything")
        foot.addWidget(self.loud)
        foot.addStretch(1)
        foot.addWidget(button("Copy", self.copy))
        foot.addWidget(button("Paste it", self.paste, "main", "Ctrl+Enter"))
        whole.addLayout(foot)
        self.text.textChanged.connect(self._facts)
        self.text.installEventFilter(self)
        self._facts()
        spot = QCursor.pos()
        screen = QApplication.screenAt(spot) or QApplication.primaryScreen()
        room = screen.availableGeometry().adjusted(12, 12, -12, -12) if screen else QRect(0, 0, 1900, 1000)
        self.move(max(room.left(), min(spot.x() - self.width() // 2, room.right() - self.width())), max(room.top(), min(spot.y() - 60, room.bottom() - self.height())))

    def come(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        win.to_front(int(self.winId()))
        self.text.setFocus()

    def _facts(self) -> None:
        self.said.setText(facts(self.text.toPlainText()))

    def change(self, job: Callable[[str], str]) -> None:
        """Only what you marked, or everything."""
        spot = self.text.textCursor()
        if not spot.hasSelection():
            spot.select(spot.SelectionType.Document)
        try:
            new = job(spot.selectedText().replace("\u2029", "\n"))
        except ValueError:  # JSON and Base64 that are none
            self.said.setText("That does not work with this text.")
            return
        spot.insertText(new)  # so that Ctrl+Z takes it back

    def read(self) -> None:
        from nebula_apps import aloud

        if aloud.stop():
            self.loud.setText("Read it aloud")
        elif wrong := aloud.read(self.text.textCursor().selectedText().replace("\u2029", "\n") or self.text.toPlainText()):
            self.said.setText(wrong)
        else:
            self.loud.setText("Stop reading")
            self._listen()

    def _listen(self) -> None:
        from nebula_apps import aloud

        if Panel.now is self:
            if aloud.reading():
                QTimer.singleShot(500, self._listen)
            else:
                self.loud.setText("Read it aloud")

    def copy(self) -> None:
        if board := QApplication.clipboard():
            board.setText(self.text.toPlainText())
        self.close()

    def paste(self) -> None:
        back = self.back
        self.copy()
        if back:
            from nebula_apps.clips import _paste

            QTimer.singleShot(60, lambda: _paste(back))

    def eventFilter(self, a0: Any, a1: Any) -> bool:
        if a0 is self.text and a1.type() == QEvent.Type.KeyPress and a1.modifiers() & Qt.KeyboardModifier.ControlModifier and a1.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.paste()
            return True
        return super().eventFilter(a0, a1)

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Escape:
            self.close()

    def closeEvent(self, a0: Any) -> None:
        if Panel.now is self:
            Panel.now = None
        super().closeEvent(a0)

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, max(0.88, look.popups), 12, "panel-tall.png")


def toggle() -> None:
    if Panel.now:
        Panel.now.close()
    else:
        Panel().come()
