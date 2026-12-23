"""What you copied: words, pictures, files and links. Pick one and it is pasted where you were."""

import html
import logging
import os
import re
import time
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QMimeData, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, QUrl
from PyQt6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QMenu, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, art, button, label, look, mark, paint_back, read_json, rgba, style, write_json

log = logging.getLogger("nebula")

MOST, PICTURES, LONGEST = 80, 15, 200_000  # how many are kept, how many of them pictures, and how many letters
LINK = re.compile(r"(https?://|www\.)\S+\Z", re.I)
COLOR = re.compile(r"#(?:[0-9a-f]{3}|[0-9a-f]{6})\Z", re.I)
KINDS = (("All", ""), ("Pinned", "pin"), ("Links", "link"), ("Pictures", "picture"))


def is_on() -> bool:
    return bool(win.reg_get(win.OWN_KEY, "Clips", 0))


def set_on(on: bool) -> None:
    win.reg_set(win.OWN_KEY, "Clips", int(on))
    if not on and Keeper.now:
        Keeper.now.clear()


def kind_of(text: str) -> str:
    text = text.strip()
    return "link" if LINK.match(text) else "color" if COLOR.match(text) else "text"


def _folder() -> str:
    return art("clips")


class Keeper(QObject):
    """Remembers what is copied. Only what you pin is written to the disk, the rest is gone when you sign out."""

    now: "Keeper | None" = None

    def __init__(self) -> None:
        super().__init__()
        Keeper.now = self
        self.list: list[dict[str, Any]] = []
        self.changed: Callable[[], None] | None = None
        self._next = 1
        self._load()
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(150)  # programs often copy the same thing in a few steps
        self._soon.timeout.connect(self._take)
        self._tries = 0
        if board := QApplication.clipboard():
            board.dataChanged.connect(self._heard)

    def _heard(self) -> None:
        self._tries = 0
        if is_on():
            self._soon.start()

    # ---- keeping

    def _take(self) -> None:
        board = QApplication.clipboard()
        if not board or not is_on():
            return
        try:
            private = win.clip_private()
            if private is None:
                self._again()
            if private is not False:
                return
            data = board.mimeData()
        except Exception:
            log.warning("The clipboard could not be read", exc_info=True)
            return
        if data is None or not data.formats():
            self._again()
            return
        paths = [u.toLocalFile() for u in data.urls() if u.isLocalFile()] if data.hasUrls() else []
        if paths:
            self.add({"kind": "files", "files": [os.path.normpath(p) for p in paths[:200]], "text": "\n".join(os.path.normpath(p) for p in paths[:200])})
        elif data.hasText() and data.text().strip():
            text = data.text()
            if len(text) <= LONGEST:
                rich = data.html() if data.hasHtml() and len(data.html()) <= 4 * LONGEST else ""
                self.add({"kind": kind_of(text), "text": text, "html": rich})
        elif data.hasImage():
            image = QImage(data.imageData())
            if not image.isNull() and image.width() * image.height() <= 40_000_000:
                self.add({"kind": "picture", "image": image, "text": f"{image.width()} x {image.height()}"})

    def _again(self) -> None:
        """Another program still has the clipboard open."""
        self._tries += 1
        if self._tries < 5:
            self._soon.start()

    def add(self, new: dict[str, Any]) -> None:
        if new["kind"] == "picture":
            # Packed, because fifteen whole screens would take half a gigabyte
            image = new.pop("image")
            new |= {"png": _png(image), "small": _small(image)}
        same = next((c for c in self.list if self._same(c, new)), None)
        if same:
            self.list.remove(same)
            same["at"] = time.time()
        else:
            same = {"id": self._next, "at": time.time(), "pin": False} | new
            self._next += 1
        self.list.insert(0, same)
        self._trim()
        self._tell()

    @staticmethod
    def _same(old: dict[str, Any], new: dict[str, Any]) -> bool:
        if old["kind"] != new["kind"]:
            return False
        if new["kind"] == "picture":
            return old["png"] == new["png"]
        return old["text"] == new["text"]

    def _trim(self) -> None:
        loose = [c for c in self.list if not c["pin"]]
        away = loose[MOST:] + [c for c in loose if c["kind"] == "picture"][PICTURES:]
        self.list = [c for c in self.list if not any(c is a for a in away)]

    def _tell(self) -> None:
        if self.changed:
            self.changed()

    # ---- pins, which stay

    def _load(self) -> None:
        for one in read_json(art("clips.json"), []):
            if not isinstance(one, dict) or not isinstance(one.get("text"), str) or one.get("kind") not in ("text", "link", "color", "files", "picture"):
                continue
            made = {"id": self._next, "at": float(one.get("at") or 0), "pin": True, "kind": one["kind"], "text": one["text"], "html": str(one.get("html") or "")}
            if one["kind"] == "files":
                made["files"] = one["text"].split("\n")
            if one["kind"] == "picture":
                path = os.path.join(_folder(), os.path.basename(str(one.get("file"))))
                try:
                    with open(path, "rb") as file:
                        made["png"] = file.read()
                except OSError:
                    continue
                image = QImage.fromData(made["png"])
                if image.isNull():
                    continue
                made |= {"small": _small(image), "file": os.path.basename(path)}
            self._next += 1
            self.list.append(made)

    def _save(self) -> None:
        kept = []
        for one in [c for c in self.list if c["pin"]]:
            if one["kind"] == "picture" and "file" not in one:
                os.makedirs(_folder(), exist_ok=True)
                one["file"] = f"{int(time.time() * 1000)}-{one['id']}.png"
                with open(os.path.join(_folder(), one["file"]), "wb") as file:
                    file.write(one["png"])
            kept.append({k: one[k] for k in ("at", "kind", "text", "html", "file") if one.get(k)})
        write_json(art("clips.json"), kept)

    def _unfile(self, one: dict[str, Any]) -> None:
        if name := one.pop("file", None):
            try:
                os.remove(os.path.join(_folder(), name))
            except OSError:
                pass

    def pin(self, one: dict[str, Any]) -> None:
        one["pin"] = not one["pin"]
        if not one["pin"]:
            self._unfile(one)
        self._save()
        self._tell()

    def drop(self, one: dict[str, Any]) -> None:
        self.list = [c for c in self.list if c is not one]
        if one["pin"]:
            self._unfile(one)
            self._save()
        self._tell()

    def clear(self) -> None:
        """Everything but what is pinned."""
        self.list = [c for c in self.list if c["pin"]]
        self._tell()

    # ---- giving back

    def give(self, one: dict[str, Any], plain: bool = False) -> None:
        """Puts it on the clipboard again."""
        data = QMimeData()
        if one["kind"] == "picture":
            data.setImageData(QImage.fromData(one["png"]))
        elif one["kind"] == "files" and not plain:
            data.setUrls([QUrl.fromLocalFile(p) for p in one["files"]])
        else:
            data.setText(one["text"])
            if one.get("html") and not plain:
                data.setHtml(one["html"])
        if board := QApplication.clipboard():
            board.setMimeData(data)


def _png(image: QImage) -> bytes:
    raw = QByteArray()
    buffer = QBuffer(raw)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG", 80)
    return bytes(raw.data())


def _small(image: QImage) -> QImage:
    return image.scaled(QSize(800, 240), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation) if image.width() > 800 or image.height() > 240 else image


def _ago(moment: float) -> str:
    gone = time.time() - moment
    if gone < 60:
        return "just now"
    if gone < 3600:
        return f"{int(gone // 60)} min ago"
    if gone < 86400:
        return f"{int(gone // 3600)} h ago"
    days = int(gone // 86400)
    return "yesterday" if days == 1 else f"{days} days ago"


class Rows(QWidget):
    """The list, drawn by itself."""

    GAP = 6

    def __init__(self, panel: "Panel"):
        super().__init__()
        self.panel = panel
        self.setMouseTracking(True)
        self.list: list[dict[str, Any]] = []
        self.tops: list[int] = []
        self.at = 0
        self.over = QPoint(-1, -1)

    def fill(self, found: list[dict[str, Any]]) -> None:
        self.list = found
        self.at = max(0, min(self.at, len(found) - 1))
        self.lay()

    def lay(self) -> None:
        self.tops, top = [], 0
        for one in self.list:
            self.tops.append(top)
            top += self._high(one) + self.GAP
        self.setFixedHeight(max(top, 40))
        self.update()

    def _font(self, size: int, bold: bool = False) -> QFont:
        made = QFont()
        made.setFamilies(["Nebula UI", "Segoe Fluent Icons", "Segoe UI"])
        made.setPixelSize(size)
        made.setBold(bold)
        return made

    def _lines(self, one: dict[str, Any]) -> list[str]:
        """At most three lines of it, cut to fit."""
        if "lines" not in one or one.get("wide") != self.width():
            measure = QFontMetricsF(self._font(14))
            room = self.width() - 124
            if one["kind"] == "files":
                raw = [os.path.basename(p.rstrip("\\/")) or p for p in one["files"]]
            else:
                raw = [" ".join(line.split()) for line in one["text"][:2000].splitlines() if line.strip()]
            made: list[str] = []
            for line in raw:
                while line and len(made) < 4:
                    count = len(line)
                    if measure.horizontalAdvance(line) > room:
                        low, high = 1, len(line)
                        while low < high:
                            half = (low + high + 1) // 2
                            low, high = (half, high) if measure.horizontalAdvance(line[:half]) <= room else (low, half - 1)
                        space = line.rfind(" ", 1, low + 1)
                        count = space if space > low // 2 else low
                    made.append(line[:count].strip())
                    line = line[count:].strip()
            if len(made) > 3:  # there is more
                made = [*made[:2], measure.elidedText(made[2], Qt.TextElideMode.ElideRight, room - 16).rstrip("\u2026") + "\u2026"]
            one["lines"], one["wide"] = made or [""], self.width()
        return one["lines"]

    def _high(self, one: dict[str, Any]) -> int:
        if one["kind"] == "picture":
            small: QImage = one["small"]
            wide = self.width() - 86
            return round(min(110.0, small.height() * min(1.0, wide / max(1, small.width())))) + 46
        return 19 * len(self._lines(one)) + 40

    def room(self, index: int) -> QRect:
        return QRect(0, self.tops[index], self.width(), self._high(self.list[index]))

    def _tools(self, index: int) -> list[tuple[QRect, str, str]]:
        room = self.room(index)
        return [(QRect(room.right() - 34, room.top() + 6, 28, 28), "\ue74d", "drop"), (QRect(room.right() - 64, room.top() + 6, 28, 28), "\ue718", "pin")]

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        for index, one in enumerate(self.list):
            room = self.room(index)
            if not room.intersects(a0.rect()):
                continue
            chosen = index == self.at
            shape = QRectF(room).adjusted(0.5, 0.5, -0.5, -0.5)
            paint.setPen(QPen(QColor(140, 180, 255, 45), 1) if not chosen else QPen(look.gradient(0, 0, self.width(), 0), 1.4))
            fill = QColor(look.colors[0])
            fill.setAlpha(44)
            paint.setBrush(fill if chosen else QColor(4, 8, 22, 120))
            paint.drawRoundedRect(shape, 9, 9)
            sign = {"link": "\ue774", "files": "\ue8b7", "picture": "\ue8b9", "color": "\ue790"}.get(one["kind"], "\ue8d2")
            spot = QRectF(room.left() + 10, room.top() + 9, 24, 24)
            if one["kind"] == "color":
                paint.setPen(QPen(QColor(255, 255, 255, 90), 1))
                paint.setBrush(QColor(one["text"].strip()))
                paint.drawRoundedRect(spot.adjusted(2, 2, -2, -2), 5, 5)
            else:
                paint.setFont(self._font(16))
                paint.setPen(QColor(look.colors[0]))
                paint.drawText(spot, Qt.AlignmentFlag.AlignCenter, sign)
            left, top = room.left() + 44, room.top() + 10
            if one["kind"] == "picture":
                small: QImage = one["small"]
                high = room.height() - 46
                wide = small.width() * high / max(1, small.height())
                cut = QPainterPath()
                cut.addRoundedRect(QRectF(left, top, wide, high), 6, 6)
                paint.save()
                paint.setClipPath(cut)
                paint.drawImage(QRectF(left, top, wide, high), small)
                paint.restore()
                top += high + 4
            else:
                paint.setFont(self._font(14))
                paint.setPen(QColor(TEXT))
                for line in self._lines(one):
                    paint.drawText(QRectF(left, top, self.width() - 118, 19), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line)
                    top += 19
                top += 1
            words = _ago(one["at"])
            if one["kind"] == "picture":
                words = one["text"] + "   " + words
            elif one["kind"] == "files" and len(one["files"]) > 1:
                words = f"{len(one['files'])} files   " + words
            paint.setFont(self._font(11))
            paint.setPen(QColor(SOFT))
            paint.drawText(QRectF(left, top, 260, 17), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, words)
            inside = room.contains(self.over)
            for spot2, sign, what in self._tools(index):
                on = what == "pin" and one["pin"]
                if not (inside or chosen or on):
                    continue
                if spot2.contains(self.over):
                    paint.setPen(Qt.PenStyle.NoPen)
                    paint.setBrush(QColor(255, 255, 255, 34))
                    paint.drawRoundedRect(QRectF(spot2), 6, 6)
                paint.setFont(self._font(14))
                paint.setPen(QColor(look.colors[0] if on else "#ffffff"))
                paint.drawText(QRectF(spot2), Qt.AlignmentFlag.AlignCenter, sign)

    def _index(self, spot: QPoint) -> int:
        return next((i for i in range(len(self.list)) if self.room(i).contains(spot)), -1)

    def mouseMoveEvent(self, a0: Any) -> None:
        self.over = a0.position().toPoint()
        self.setCursor(Qt.CursorShape.PointingHandCursor if self._index(self.over) >= 0 else Qt.CursorShape.ArrowCursor)
        self.update()

    def leaveEvent(self, a0: Any) -> None:
        self.over = QPoint(-1, -1)
        self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        index = self._index(a0.position().toPoint())
        if a0.button() != Qt.MouseButton.LeftButton or index < 0:
            return
        self.at = index
        for spot, _, what in self._tools(index):
            if spot.contains(a0.position().toPoint()):
                self.panel.act(what)
                return
        self.panel.act("plain" if a0.modifiers() & Qt.KeyboardModifier.ShiftModifier else "paste")

    def contextMenuEvent(self, a0: Any) -> None:
        index = self._index(a0.pos())
        if index < 0:
            return
        self.at = index
        self.update()
        one = self.list[index]
        menu = QMenu(self)
        menu.setStyleSheet(style())
        jobs = [("Paste", "paste"), ("Only copy", "copy")]
        if one.get("html") or one["kind"] == "files":
            jobs.insert(1, ("Paste as plain text", "plain"))
        if one["kind"] in ("link", "files"):
            jobs.append(("Open", "open"))
        jobs += [("Unpin" if one["pin"] else "Pin", "pin"), ("Delete", "drop")]
        for name, what in jobs:
            menu.addAction(name).triggered.connect(lambda _=False, what=what: self.panel.act(what))  # type: ignore[union-attr]
        self.panel.busy = True
        menu.exec(a0.globalPos())
        self.panel.busy = False


class Panel(QWidget):
    """Opens next to the mouse, and is gone again when you pick something or click elsewhere."""

    now: "Panel | None" = None

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        Panel.now = self
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Clipboard")
        self.setStyleSheet(style())
        self.setFixedSize(430, 560)
        self.back = win.active_window()  # where it will be pasted
        self.busy = False
        self.keeper = Keeper.now or Keeper()
        self.kind = ""
        whole = QVBoxLayout(self)
        whole.setContentsMargins(14, 12, 14, 12)
        whole.setSpacing(9)
        top = QHBoxLayout()
        name = label("Clipboard", "h1")
        name.setStyleSheet("font-size: 20px;")
        top.addWidget(name)
        top.addStretch(1)
        self.clear = button("Clear", self.keeper.clear, tip="Everything that is not pinned")
        top.addWidget(self.clear)
        whole.addLayout(top)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find something you copied")
        self.find.textChanged.connect(lambda _: self.fill(first=True))
        self.find.installEventFilter(self)
        whole.addWidget(self.find)
        self.chips = QWidget()
        line = QHBoxLayout(self.chips)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(4)
        self.tabs = {}
        for title, kind in KINDS:
            self.tabs[kind] = button(title, lambda kind=kind: self.show_kind(kind), "nav")
            self.tabs[kind].setFocusPolicy(Qt.FocusPolicy.NoFocus)
            line.addWidget(self.tabs[kind])
        line.addStretch(1)
        whole.addWidget(self.chips)
        self.rows = Rows(self)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setWidget(self.rows)
        whole.addWidget(self.area, 1)
        self.nothing = label("", "dim", True)
        self.nothing.setAlignment(Qt.AlignmentFlag.AlignCenter)
        whole.addWidget(self.nothing, 1)
        self.start = button("Turn it on", self._on, "main")
        whole.addWidget(self.start, 0, Qt.AlignmentFlag.AlignCenter)
        self.foot = label("Enter pastes   Shift+Enter without layout   Ctrl+P pins", "dim")
        whole.addWidget(self.foot)
        self.keeper.changed = self.fill
        self.show_kind("")
        self._place()

    def _place(self) -> None:
        spot = QCursor.pos()
        screen = QApplication.screenAt(spot) or QApplication.primaryScreen()
        room = screen.availableGeometry().adjusted(12, 12, -12, -12) if screen else QRect(0, 0, 1900, 1000)
        self.move(max(room.left(), min(spot.x() - self.width() // 2, room.right() - self.width())), max(room.top(), min(spot.y() - 60, room.bottom() - self.height())))

    def come(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        win.to_front(int(self.winId()))
        self.find.setFocus()
        self.fill()

    def _on(self) -> None:
        set_on(True)
        self.keeper._heard()  # what is on it right now is the first one
        self.fill()

    def show_kind(self, kind: str) -> None:
        self.kind = kind
        for key, part in self.tabs.items():
            mark(part, key == kind)
        self.fill(first=True)

    def fill(self, first: bool = False) -> None:
        words = self.find.text().lower().split()
        found = [c for c in self.keeper.list if (not self.kind or (c["pin"] if self.kind == "pin" else c["kind"] == self.kind)) and all(w in c["text"].lower() for w in words)]
        if not self.kind:
            found.sort(key=lambda c: not c["pin"])
        if first:
            self.rows.at = 0
        self.rows.fill(found)
        on = is_on()
        empty = not found
        self.area.setVisible(not empty)
        self.nothing.setVisible(empty)
        self.nothing.setText(
            "Everything you copy is kept here, so you can paste it again later.\n\nIt stays on this PC and is gone when you sign out. Only what you pin is saved. Passwords from password managers are left out."
            if not on
            else "Nothing like that here."
            if words or self.kind
            else "Copy something, and it is here."
        )
        self.start.setVisible(not on)
        self.find.setVisible(on or not empty)
        self.chips.setVisible(on or not empty)
        self.foot.setVisible(not empty)
        self.clear.setVisible(any(not c["pin"] for c in self.keeper.list))

    # ---- doing

    def act(self, what: str) -> None:
        if not 0 <= self.rows.at < len(self.rows.list):
            return
        one = self.rows.list[self.rows.at]
        if what == "pin":
            self.keeper.pin(one)
        elif what == "drop":
            self.keeper.drop(one)
        elif what == "open":
            self.close()
            win.open_it(one["files"][0] if one["kind"] == "files" else one["text"].strip() if "//" in one["text"] else "https://" + one["text"].strip())
        else:
            self.keeper.give(one, plain=what == "plain")
            back = self.back
            self.close()
            if what != "copy" and back:
                QTimer.singleShot(60, lambda: _paste(back))

    def eventFilter(self, a0: Any, a1: Any) -> bool:
        if a0 is self.find and a1.type() == QEvent.Type.KeyPress:
            key, extra = a1.key(), a1.modifiers()
            control = bool(extra & Qt.KeyboardModifier.ControlModifier)
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_PageDown, Qt.Key.Key_PageUp):
                step = {Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1, Qt.Key.Key_PageDown: 5, Qt.Key.Key_PageUp: -5}[key]
                self.go(self.rows.at + step)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.act("plain" if extra & Qt.KeyboardModifier.ShiftModifier else "paste")
                return True
            if key == Qt.Key.Key_P and control:
                self.act("pin")
                return True
            if key == Qt.Key.Key_Delete and (control or not self.find.text()):
                self.act("drop")
                return True
            if control and Qt.Key.Key_1 <= key <= Qt.Key.Key_9 and key - Qt.Key.Key_1 < len(self.rows.list):
                self.rows.at = key - Qt.Key.Key_1
                self.act("paste")
                return True
        return super().eventFilter(a0, a1)

    def go(self, index: int) -> None:
        if self.rows.list:
            self.rows.at = max(0, min(index, len(self.rows.list) - 1))
            room = self.rows.room(self.rows.at)
            self.area.ensureVisible(0, room.bottom(), 0, 8)
            self.area.ensureVisible(0, room.top(), 0, 8)
            self.rows.update()

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Escape:
            self.close()

    def changeEvent(self, a0: Any) -> None:
        super().changeEvent(a0)
        if a0.type() == QEvent.Type.ActivationChange and self.isVisible() and not self.isActiveWindow() and not self.busy:
            QTimer.singleShot(0, self._gone)

    def _gone(self) -> None:
        try:
            if not self.isActiveWindow() and not self.busy:
                self.close()
        except RuntimeError:
            pass

    def closeEvent(self, a0: Any) -> None:
        self.keeper.changed = None
        if Panel.now is self:
            Panel.now = None
        super().closeEvent(a0)

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, max(0.86, look.popups), 12, "panel-tall.png")


def _paste(hwnd: int, tries: int = 0) -> None:
    """Back to where you were, and Ctrl+V. Waits until your own fingers are off the keys."""
    if tries == 0:
        win.to_front(hwnd)
    if win.held():
        if tries < 60:
            QTimer.singleShot(40, lambda: _paste(hwnd, tries + 1))
        return
    if tries < 2:  # the window needs a moment to take the keyboard
        QTimer.singleShot(60, lambda: _paste(hwnd, max(tries, 1) + 1))
        return
    if win.active_window() == hwnd:
        win.tap(0x11, 0x56)


def toggle() -> None:
    if Panel.now:
        Panel.now.close()
    else:
        Panel().come()
