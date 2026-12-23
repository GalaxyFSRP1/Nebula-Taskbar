"""The shelf: a small place at the edge of the screen for files, links and text on their way to somewhere else."""

import logging
import os
from typing import Any

from PyQt6.QtCore import QFileInfo, QMimeData, QRectF, QSize, Qt, QUrl
from PyQt6.QtGui import QColor, QDrag, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QFileIconProvider, QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import art, button, glyph_icon, label, look, paint_back, read_json, style, write_json

log = logging.getLogger("nebula")
MOST = 200
WIDE = 268


def read() -> list[dict[str, str]]:
    """What is on it. A file that has gone in the meantime is left out."""
    found = []
    for one in read_json(art("shelf.json"), []):
        if isinstance(one, dict) and one.get("kind") in ("file", "link", "text") and isinstance(one.get("what"), str):
            if one["kind"] != "file" or os.path.exists(one["what"]):
                found.append({"kind": one["kind"], "what": one["what"]})
    return found[:MOST]


def write(items: list[dict[str, str]]) -> None:
    write_json(art("shelf.json"), items[:MOST])


def from_mime(data: QMimeData) -> list[dict[str, str]]:
    if data.hasUrls():
        return [{"kind": "file", "what": os.path.normpath(u.toLocalFile())} if u.isLocalFile() else {"kind": "link", "what": u.toString()} for u in data.urls()]
    text = data.text().strip() if data.hasText() else ""
    return [{"kind": "link" if text.startswith(("http://", "https://")) and " " not in text and "\n" not in text else "text", "what": text}] if text else []


def to_mime(items: list[dict[str, str]]) -> QMimeData:
    data = QMimeData()
    urls = [QUrl.fromLocalFile(i["what"]) if i["kind"] == "file" else QUrl(i["what"]) for i in items if i["kind"] != "text"]
    if urls:
        data.setUrls(urls)
    words = [i["what"] for i in items if i["kind"] != "file"]
    if words:
        data.setText("\n".join(words))
    return data


def name(item: dict[str, str]) -> str:
    if item["kind"] == "file":
        return os.path.basename(item["what"]) or item["what"]
    if item["kind"] == "link":
        return item["what"].split("://", 1)[-1].removeprefix("www.").rstrip("/")
    return " ".join(item["what"].split())


class Thing(QFrame):
    """One line. Drag it out, or double-click to open it."""

    def __init__(self, shelf: "Shelf", item: dict[str, str]):
        super().__init__()
        self.setObjectName("tile")
        self.shelf, self.item = shelf, item
        self.press: Any = None
        self.setToolTip(item["what"][:500])
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 6, 6, 6)
        row.setSpacing(9)
        picture = QLabel()
        picture.setFixedSize(24, 24)
        self.icon = QFileIconProvider().icon(QFileInfo(item["what"])) if item["kind"] == "file" else glyph_icon("\ue774" if item["kind"] == "link" else "\ue8d2", 24)
        picture.setPixmap(self.icon.pixmap(QSize(24, 24)))
        row.addWidget(picture)
        words = label("", "")
        words.setText(words.fontMetrics().elidedText(name(item), Qt.TextElideMode.ElideMiddle, WIDE - 118))
        row.addWidget(words, 1)
        row.addWidget(button("\ue8bb", lambda: shelf.drop(item), "cross", "Take it off the shelf"))
        self.setFixedHeight(40)

    def mousePressEvent(self, a0: Any) -> None:
        self.press = a0.position().toPoint() if a0.button() == Qt.MouseButton.LeftButton else None

    def mouseMoveEvent(self, a0: Any) -> None:
        if self.press is not None and (a0.position().toPoint() - self.press).manhattanLength() > QApplication.startDragDistance():
            self.press = None
            self.shelf.drag([self.item], self.icon)

    def mouseReleaseEvent(self, a0: Any) -> None:
        self.press = None

    def mouseDoubleClickEvent(self, a0: Any) -> None:
        if self.item["kind"] != "text":
            win.open_it(self.item["what"])


class Handle(QFrame):
    """All of it at once."""

    def __init__(self, shelf: "Shelf", many: int):
        super().__init__()
        self.setObjectName("card")
        self.shelf = shelf
        self.press: Any = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 12, 8)
        row.addWidget(label("\ue8b7", "icon"))
        row.addWidget(label(f"Drag all {many} from here" if many > 1 else "Drag it from here", "title"), 1)

    def mousePressEvent(self, a0: Any) -> None:
        self.press = a0.position().toPoint()

    def mouseMoveEvent(self, a0: Any) -> None:
        if self.press is not None and (a0.position().toPoint() - self.press).manhattanLength() > QApplication.startDragDistance():
            self.press = None
            self.shelf.drag(self.shelf.items, glyph_icon("\ue8b7", 32))


class Shelf(QWidget):
    now: "Shelf | None" = None

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Shelf")
        self.setStyleSheet(style())
        self.setAcceptDrops(True)
        self.setFixedWidth(WIDE)
        self.items = read()
        self.over = self.dragging = False
        self.grab: Any = None
        whole = QVBoxLayout(self)
        whole.setContentsMargins(12, 8, 12, 12)
        whole.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(2)
        top.addWidget(label("Shelf", "title"), 1)
        top.addWidget(button("\ue8c8", self.paste, "tool", "Put on it what you copied"))
        self.empty = button("\ue74d", self.clear, "tool", "Empty it. The files stay where they are")
        top.addWidget(self.empty)
        top.addWidget(button("\ue8bb", self.close, "tool", "Close. What is on it stays"))
        whole.addLayout(top)
        self.list = QScrollArea()
        self.list.setWidgetResizable(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        whole.addWidget(self.list)
        self.fill()

    def fill(self) -> None:
        inside = QWidget()
        column = QVBoxLayout(inside)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(5)
        if self.items:
            column.addWidget(Handle(self, len(self.items)))
            for item in self.items:
                column.addWidget(Thing(self, item))
        else:
            hint = label("Drag files, links or text here.\nLater, drag them out again somewhere else.", "dim", True)
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hint.setMinimumHeight(120)
            column.addWidget(hint)
        column.addStretch(1)
        self.list.setWidget(inside)
        self.empty.setEnabled(bool(self.items))
        self.list.setFixedHeight(130 if not self.items else min(420, 50 + 45 * len(self.items)))
        bottom = self.geometry().bottom()
        self.adjustSize()
        if self.isVisible():
            self.move(self.x(), bottom - self.height() + 1)

    def come(self) -> None:
        Shelf.now = self
        self.adjustSize()
        screen = QApplication.screenAt(self.cursor().pos()) or QApplication.primaryScreen()
        if screen:
            room = screen.availableGeometry()
            self.move(room.right() - self.width() - 14, room.bottom() - self.height() - 14)
        self.show()
        self.raise_()

    # ---- on and off the shelf

    def add(self, new: list[dict[str, str]]) -> None:
        self.items = (self.items + [n for n in new if n not in self.items])[:MOST]
        write(self.items)
        self.fill()

    def drop(self, item: dict[str, str]) -> None:
        self.items = [i for i in self.items if i is not item]
        write(self.items)
        self.fill()

    def clear(self) -> None:
        self.items = []
        write([])
        self.fill()

    def paste(self) -> None:
        board = QApplication.clipboard()
        data = board.mimeData() if board else None
        if data and (new := from_mime(data)):
            self.add(new)

    def drag(self, items: list[dict[str, str]], icon: Any) -> None:
        drag = QDrag(self)
        drag.setMimeData(to_mime(items))
        drag.setPixmap(icon.pixmap(QSize(36, 36)))
        self.dragging = True
        try:
            # Copies, unless the place you drop it on asks for something else, like with Shift in a folder
            drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction | Qt.DropAction.LinkAction, Qt.DropAction.CopyAction)
        finally:
            self.dragging = False
        self.items = [i for i in self.items if i["kind"] != "file" or os.path.exists(i["what"])]  # moved ones have gone
        write(self.items)
        self.fill()

    def dragEnterEvent(self, a0: Any) -> None:
        if not self.dragging and (a0.mimeData().hasUrls() or a0.mimeData().hasText()):
            self.over = True
            self.update()
            a0.setDropAction(Qt.DropAction.CopyAction)
            a0.accept()

    def dragMoveEvent(self, a0: Any) -> None:
        a0.setDropAction(Qt.DropAction.CopyAction)
        a0.accept()

    def dragLeaveEvent(self, a0: Any) -> None:
        self.over = False
        self.update()

    def dropEvent(self, a0: Any) -> None:
        self.over = False
        self.update()
        a0.setDropAction(Qt.DropAction.CopyAction)  # the file stays where it is
        a0.accept()
        self.add(from_mime(a0.mimeData()))

    # ---- the window

    def mousePressEvent(self, a0: Any) -> None:
        self.grab = a0.globalPosition().toPoint() - self.pos() if a0.button() == Qt.MouseButton.LeftButton else None

    def mouseMoveEvent(self, a0: Any) -> None:
        if self.grab is not None:
            self.move(a0.globalPosition().toPoint() - self.grab)

    def mouseReleaseEvent(self, a0: Any) -> None:
        self.grab = None

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Escape:
            self.close()

    def closeEvent(self, a0: Any) -> None:
        if Shelf.now is self:
            Shelf.now = None
        super().closeEvent(a0)

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, max(look.windows, 0.86), 12)
        if self.over:
            paint = QPainter(self)
            paint.setRenderHint(QPainter.RenderHint.Antialiasing)
            paint.setPen(QPen(QColor(look.colors[0]), 2, Qt.PenStyle.DashLine))
            paint.drawRoundedRect(QRectF(self.rect()).adjusted(3, 3, -3, -3), 10, 10)


def toggle() -> None:
    if Shelf.now:
        Shelf.now.close()
    else:
        Shelf().come()


def put(paths: list[str]) -> None:
    """From the Files app: puts files on it and shows it."""
    if not Shelf.now:
        Shelf().come()
    if Shelf.now:
        Shelf.now.add([{"kind": "file", "what": os.path.normpath(p)} for p in paths])
