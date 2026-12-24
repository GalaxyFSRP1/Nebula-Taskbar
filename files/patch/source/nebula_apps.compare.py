"""Two texts next to each other, with what is different in color."""

import difflib
import os
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QTextCursor, QTextFormat
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QPlainTextEdit, QSplitter, QTextEdit, QVBoxLayout

from nebula_apps import win
from nebula_apps.console import FONT
from nebula_apps.look import NebulaWindow, Switch, button, label, toast

MOST = 4_000_000  # letters


def open_text(path: str) -> str:
    """Raises ValueError for a file that is no text."""
    with open(path, "rb") as opened:
        raw = opened.read(MOST + 1)
    if len(raw) > MOST:
        raise ValueError("That file is too big for this")
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    if b"\0" in raw[:8000]:
        raise ValueError("That is not a text file")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def changes(left: list[str], right: list[str], loose: bool = False) -> list[tuple[str, int, int, int, int]]:
    if loose:
        left, right = [" ".join(x.lower().split()) for x in left], [" ".join(x.lower().split()) for x in right]
    return [c for c in difflib.SequenceMatcher(None, left, right, len(left) + len(right) > 3000).get_opcodes() if c[0] != "equal"]


class Page(QPlainTextEdit):
    """One side. A file can be dropped on it."""

    def __init__(self, hint: str) -> None:
        super().__init__()
        self.setPlaceholderText(hint)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setStyleSheet(f"QPlainTextEdit {{ font-family: {FONT}; font-size: 13px; }} QAbstractScrollArea::corner {{ background: transparent; border: none; }}")
        self.setAcceptDrops(True)

    def dropEvent(self, e: Any) -> None:
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()] if e.mimeData().hasUrls() else []
        if files:
            e.acceptProposedAction()
            self.window().take(self, files)
        else:
            super().dropEvent(e)


class Compare(NebulaWindow):
    app_name, app_code = "Compare", "\ue8c8"

    def __init__(self, rest: str = ""):
        super().__init__("Compare", (1060, 720), (700, 420))
        self.found: list[tuple[str, int, int, int, int]] = []
        self.at, self.loose = -1, False
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 14, 12)
        room.setSpacing(9)
        top = QHBoxLayout()
        self.pages = [Page("Paste the old text here, or drop a file"), Page("Paste the new text here, or drop a file")]
        top.addWidget(button("Open the old one", lambda: self._open(0)))
        top.addWidget(button("Open the new one", lambda: self._open(1)))
        top.addWidget(button("Swap", self._swap))
        self.easy = Switch()
        self.easy.setAccessibleName("Spaces and capitals don't count")
        self.easy.changed.connect(lambda _: self._loose())
        top.addSpacing(8)
        top.addWidget(self.easy)
        top.addWidget(label("Spaces and capitals don't count"))
        top.addStretch(1)
        top.addWidget(button("\ue70e", lambda: self.jump(-1), "tool", "The one before (Shift+F3)"))
        top.addWidget(button("\ue70d", lambda: self.jump(1), "tool", "The next difference (F3)"))
        room.addLayout(top)
        both = QSplitter(Qt.Orientation.Horizontal)
        both.setChildrenCollapsible(False)
        for page in self.pages:
            both.addWidget(page)
            page.textChanged.connect(self._soon)
        room.addWidget(both, 1)
        foot = QHBoxLayout()
        self.said = label("Two texts, and what is different gets a color", "dim")
        foot.addWidget(self.said, 1)
        foot.addWidget(button("Copy the differences", self._copy))
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(350)
        self.wait.timeout.connect(self.look_at)
        self.moving = False
        for i in (0, 1):
            self.pages[i].verticalScrollBar().valueChanged.connect(lambda value, i=i: self._follow(i, value))
        if rest:
            self.go(rest)

    def go(self, rest: str) -> None:
        """One path, or two with a | between them."""
        files = [p.strip().strip('"') for p in rest.split("|")]
        self.take(self.pages[0], [f for f in files if os.path.isfile(f)])

    def take(self, page: QPlainTextEdit, files: list[str]) -> None:
        where = [page] if len(files) == 1 else self.pages
        for one, file in zip(where, files):
            try:
                one.setPlainText(open_text(file))
                one.setToolTip(file)
            except (OSError, ValueError) as error:
                toast(self, str(error) if isinstance(error, ValueError) else "That file can't be read")

    def _open(self, side: int) -> None:
        file, _ = QFileDialog.getOpenFileName(self, "A text file", win.known_folder("Documents"))
        if file:
            self.take(self.pages[side], [file])

    def _swap(self) -> None:
        a, b = (p.toPlainText() for p in self.pages)
        self.pages[0].setPlainText(b)
        self.pages[1].setPlainText(a)

    def _loose(self) -> None:
        self.loose = self.easy.on
        self.look_at()

    def _soon(self) -> None:
        self.wait.start()

    def _follow(self, side: int, value: int) -> None:
        """Both sides move together, and stay next to each other after lines that only one has."""
        if self.moving:
            return
        self.moving = True
        here, there = (1, 3) if side == 0 else (3, 1)
        far = 0
        for one in self.found:
            if one[here + 1] <= value:
                far = one[there + 1] - one[here + 1]
        self.pages[1 - side].verticalScrollBar().setValue(max(0, value + far))
        self.moving = False

    def look_at(self) -> None:
        texts = [p.toPlainText().split("\n") for p in self.pages]
        if max(len(t) for t in texts) > 30000:
            self.said.setText("That is more than 30,000 lines, too much for this")
            return
        self.found, self.at = changes(texts[0], texts[1], self.loose), -1
        if not any(p.toPlainText() for p in self.pages):
            self.found = []
        for side, page in enumerate(self.pages):
            marks = []
            for kind, a, b, c, d in self.found:
                first, last = ((a, b), (c, d))[side]
                color = QColor("#ff5b78") if side == 0 else QColor("#39d58a")
                color.setAlpha(52)
                for line in range(first, min(last, first + 4000)):
                    marks.append(self._mark(page, line, 0, -1, color))
                if kind == "replace" and b - a == d - c and b - a < 200:  # the words in the line that changed
                    strong = QColor(color)
                    strong.setAlpha(120)
                    for i in range(b - a):
                        for what, p, q, r, s in difflib.SequenceMatcher(None, texts[0][a + i][:600], texts[1][c + i][:600], False).get_opcodes():
                            start, end = ((p, q), (r, s))[side]
                            if what != "equal" and end > start:
                                marks.append(self._mark(page, first + i, start, end, strong))
            page.setExtraSelections(marks)
        many = len(self.found)
        self.said.setText(("One difference" if many == 1 else f"{many} differences") + f"   {sum(c[2] - c[1] for c in self.found)} lines gone, {sum(c[4] - c[3] for c in self.found)} lines new" if many else "They are the same" if any(p.toPlainText() for p in self.pages) else "Two texts, and what is different gets a color")

    @staticmethod
    def _mark(page: QPlainTextEdit, line: int, start: int, end: int, color: QColor) -> QTextEdit.ExtraSelection:
        made = QTextEdit.ExtraSelection()
        made.format.setBackground(color)  # type: ignore[attr-defined]
        block = page.document().findBlockByNumber(line)
        cursor = QTextCursor(block)
        if end < 0:
            made.format.setProperty(QTextFormat.Property.FullWidthSelection, True)  # type: ignore[attr-defined]
        else:
            cursor.setPosition(block.position() + start)
            cursor.setPosition(block.position() + end, QTextCursor.MoveMode.KeepAnchor)
        made.cursor = cursor  # type: ignore[attr-defined]
        return made

    def jump(self, way: int) -> None:
        if not self.found:
            return
        self.at = (self.at + way) % len(self.found) if self.at >= 0 or way > 0 else len(self.found) - 1
        one = self.found[self.at]
        self.moving = True
        for page, line in zip(self.pages, (one[1], one[3])):
            page.setTextCursor(QTextCursor(page.document().findBlockByNumber(min(line, page.blockCount() - 1))))
            page.verticalScrollBar().setValue(max(0, line - 6))
        self.moving = False
        self.said.setText(f"{self.at + 1} of {len(self.found)}")

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_F3:
            self.jump(-1 if a0.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1)
        else:
            super().keyPressEvent(a0)

    def _copy(self) -> None:
        a, b = (p.toPlainText().splitlines() for p in self.pages)
        QApplication.clipboard().setText("\n".join(difflib.unified_diff(a, b, "old", "new", lineterm="")))  # type: ignore[union-attr]
        toast(self, "Copied")
