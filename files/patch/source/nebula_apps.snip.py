"""Screenshots with the tool of the system itself, in our colors: a glowing frame while you choose, and afterwards a
card with what you can do with the picture. Our own tool is only used when somebody chose it in the settings."""

import logging
import os
import tempfile
import time
from typing import Any

from PyQt6.QtCore import QMimeData, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QDrag, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import button, dark, label, look, style

log = logging.getLogger("nebula")
# The programs that show Windows' own way to choose a part of the screen
TOOLS = ("snippingtool.exe", "screenclippinghost.exe", "screensketch.exe")
DEEP = 26  # how far the glow comes in


def system() -> bool:
    """Whether the system's own tool is wanted, which it is unless you chose ours."""
    return win.reg_get(win.OWN_KEY, "Shots", "system") != "ours"


def _wants(name: str) -> bool:
    return bool(win.reg_get(win.OWN_KEY, name, 1))


class Glow(QWidget):
    """One side of a screen that glows in the colors of the theme. Clicks go through it, and no picture shows it."""

    def __init__(self, room: QRect, side: str):
        super().__init__(None, win.TOOL | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Nebula glow")
        self.side, self.turn = side, 0.0
        flat = side in ("top", "bottom")
        self.setGeometry(
            room.x() if side != "right" else room.right() + 1 - DEEP,
            room.y() if side != "bottom" else room.bottom() + 1 - DEEP,
            room.width() if flat else DEEP,
            DEEP if flat else room.height(),
        )

    def come(self) -> None:
        self.show()
        hwnd = int(self.winId())
        win.not_in_pictures(hwnd)
        win.above_all(hwnd)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        room, flat = QRectF(self.rect()), self.side in ("top", "bottom")
        along = QLinearGradient(QPointF(0, 0), QPointF(room.width(), 0) if flat else QPointF(0, room.height()))
        colors = [QColor(c) for c in (*look.colors, look.colors[1])]
        for step in range(9):  # the colors walk around the screen
            place = (step / 8 * len(colors) + self.turn) % len(colors)
            first, second, share = colors[int(place)], colors[(int(place) + 1) % len(colors)], place % 1
            along.setColorAt(step / 8, QColor(*(round(a + (b - a) * share) for a, b in zip(first.getRgb()[:3], second.getRgb()[:3]))))
        paint.fillRect(room, along)
        ends = {"top": (0, 0, 0, 1), "bottom": (0, 1, 0, 0), "left": (0, 0, 1, 0), "right": (1, 0, 0, 0)}[self.side]
        soft = QLinearGradient(QPointF(ends[0] * room.width(), ends[1] * room.height()), QPointF(ends[2] * room.width(), ends[3] * room.height()))
        soft.setColorAt(0, QColor(0, 0, 0, 255))
        soft.setColorAt(0.11, QColor(0, 0, 0, 235))
        soft.setColorAt(0.14, QColor(0, 0, 0, 105))
        soft.setColorAt(1, QColor(0, 0, 0, 0))
        paint.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        paint.fillRect(room, soft)


class Watch(QObject):
    """From the moment you ask for a screenshot until the picture is on the clipboard, or you changed your mind."""

    done = pyqtSignal(object)  # what a tool on Linux gave back
    none = pyqtSignal(str)  # there is no such tool

    def __init__(self) -> None:
        super().__init__()
        self.sides: list[Glow] = []
        self.then, self.on, self.seen, self.tries = "", False, False, 0
        self.gone, self.count = 0.0, 0
        self.beat = QTimer(self)
        self.beat.setInterval(60)
        self.beat.timeout.connect(self._look)
        self.done.connect(self._made)
        self.none.connect(_ours)
        if board := QGuiApplication.clipboard():
            board.dataChanged.connect(self._heard)

    def begin(self, then: str = "") -> None:
        self.then, self.on, self.seen, self.tries = then, True, False, 0
        self.gone, self.count = time.monotonic(), 0
        self.beat.start()

    def _look(self) -> None:
        now = time.monotonic()
        self.count += 1
        if self.count % 3 == 1:  # who is in front does not have to be asked for every picture of the glow
            here = win.front_program() in TOOLS
            if here:
                self.seen, self.gone = True, now
                if not self.sides and _wants("SnipGlow"):
                    self._glow()
            elif self.sides and now - self.gone > 0.3:
                self._dark()
            # The picture comes a moment after the tool is gone. Later than that, what is copied is something else.
            if now - self.gone > (5 if self.seen else 12):
                self.end()
                return
        for one in self.sides:
            one.turn += 0.03
            one.update()

    def _glow(self) -> None:
        for screen in QGuiApplication.screens():
            for side in ("top", "bottom", "left", "right"):
                one = Glow(screen.geometry(), side)
                self.sides.append(one)
                one.come()

    def _dark(self) -> None:
        for one in self.sides:
            one.close()
            one.deleteLater()
        self.sides = []

    def end(self) -> None:
        self.on = False
        self.beat.stop()
        self._dark()

    def _heard(self) -> None:
        if self.on:
            self.tries = 0
            QTimer.singleShot(60, self._take)

    def _take(self) -> None:
        if not self.on:
            return
        board = QGuiApplication.clipboard()
        if not board or board.ownsClipboard():
            return
        image = board.image()
        if image.isNull():
            self.tries += 1
            if self.tries < 6:  # the tool may still have the clipboard open
                QTimer.singleShot(120, self._take)
            return
        self.end()
        self.use(image)

    def _made(self, image: Any) -> None:
        if isinstance(image, QImage) and not image.isNull():
            from nebula_apps.capture import copy

            copy(image)
            self.use(image)

    def use(self, image: QImage) -> None:
        from nebula_apps import capture

        if self.then == "text":
            capture.read_words(image)
        elif self.then == "pin":
            capture.pin(image)
        elif _wants("SnipCard"):
            Shown(image).come()


_watch: Watch | None = None


def watch() -> Watch:
    global _watch
    _watch = _watch or Watch()
    return _watch


def seen() -> None:
    """Win+Shift+S was pressed. Windows does the rest itself, we only add the colors."""
    watch().begin()


def take(then: str = "") -> None:
    """The same from a button of ours, or for something we do with the picture afterwards."""
    here = watch()
    if not win.LINUX:
        here.begin(then)
        QTimer.singleShot(200, lambda: win.open_it("ms-screenclip:"))  # the star menu needs a moment to go away
        return
    here.then = then

    def work() -> None:
        image = win.system_shot()
        if image is None:  # this desktop has nothing of its own
            here.none.emit(then)
        else:
            here.done.emit(image)

    win.in_background(work)


def _ours(then: str) -> None:
    from nebula_apps import capture

    capture.start(then or "area")


class Shown(QWidget):
    """The picture you just took, small, with what you may want to do with it. Drag it into any other program."""

    now: "Shown | None" = None

    def __init__(self, image: QImage):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | win.TOOL | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Nebula screenshot")
        self.setStyleSheet(style())
        self.image, self.path = image, ""
        self.small = QPixmap.fromImage(image.scaled(QSize(420, 260), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation) if image.width() > 420 or image.height() > 260 else image)
        scale = min(1.0, 210 / max(1, self.small.width()), 130 / max(1, self.small.height()))
        self.wide, self.high = max(40, round(self.small.width() * scale)), max(28, round(self.small.height() * scale))
        self._from: QPoint | None = None
        self.left = 1.0  # of its time
        row = QHBoxLayout(self)
        row.setContentsMargins(18 + self.wide + 16, 14, 16, 16)
        words = QVBoxLayout()
        words.setSpacing(4)
        words.addStretch(1)
        words.addWidget(label("Copied", "title"))
        words.addWidget(label(f"{image.width()} x {image.height()}. Paste it, or drag it from here.", "dim"))
        words.addSpacing(6)
        line = QHBoxLayout()
        line.setSpacing(6)
        for text, action, tip in (
            ("Edit", self._edit, "Opens it in Paint"),
            ("Read text", self._read, "Copies the words in it"),
            ("Pin", self._pin, "Keeps it over your windows"),
            ("Save", self._save, "In Pictures, Screenshots"),
            ("All", self._all, "Every screenshot you have"),
        ):
            line.addWidget(button(text, action, "main" if text == "Edit" else "", tip))
        line.addStretch(1)
        words.addLayout(line)
        words.addStretch(1)
        row.addLayout(words)
        self.setMinimumHeight(self.high + 32)
        self.beat = QTimer(self)
        self.beat.setInterval(50)
        self.beat.timeout.connect(self._older)

    def come(self) -> None:
        if Shown.now is not None:
            Shown.now.close()
        Shown.now = self
        self.adjustSize()
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if screen:
            room = screen.availableGeometry()
            self.move(room.center().x() - self.width() // 2, room.bottom() - self.height() - 18)
        self.show()
        win.above_all(int(self.winId()))
        self.beat.start()

    def _older(self) -> None:
        if self.rect().contains(self.mapFromGlobal(QCursor.pos())):
            self.left = 1.0  # it waits while you look at it
        else:
            self.left -= 0.05 / 9
        if self.left <= 0:
            self.close()
        else:
            self.update()

    def closeEvent(self, a0: Any) -> None:
        self.beat.stop()
        if Shown.now is self:
            Shown.now = None
        super().closeEvent(a0)

    def _file(self) -> str:
        """The picture as a file, for programs that want one. The folder for temporary files is cleaned by the system."""
        if not self.path:
            handle, path = tempfile.mkstemp(".png", "Screenshot ")
            os.close(handle)
            if self.image.save(path):
                self.path = path
        return self.path

    def _edit(self) -> None:
        from nebula_apps.hub import open_app

        if path := self._file():
            open_app("paint " + path)
        self.close()

    def _read(self) -> None:
        from nebula_apps import capture

        capture.read_words(self.image)
        self.close()

    def _pin(self) -> None:
        from nebula_apps import capture

        capture.pin(self.image)
        self.close()

    def _save(self) -> None:
        from nebula_apps import capture

        path = capture.save(self.image)
        capture.say("Saved", os.path.basename(path)) if path else capture.say("It could not be saved", "Is the drive full?")
        self.close()

    def _all(self) -> None:
        from nebula_apps.hub import open_app

        open_app("gallery")
        self.close()

    def _spot(self) -> QRectF:
        return QRectF(18, 16, self.wide, self.high)

    def mousePressEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.RightButton:
            self.close()
        elif self._spot().contains(a0.position()):
            self._from = a0.position().toPoint()

    def mouseMoveEvent(self, a0: Any) -> None:
        if self._from is None or (a0.position().toPoint() - self._from).manhattanLength() < QApplication.startDragDistance():
            return
        self._from = None
        data = QMimeData()
        data.setImageData(self.image)
        if path := self._file():
            data.setUrls([QUrl.fromLocalFile(path)])
        drag = QDrag(self)
        drag.setMimeData(data)
        drag.setPixmap(self.small.scaled(160, 100, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        drag.exec(Qt.DropAction.CopyAction)

    def mouseReleaseEvent(self, a0: Any) -> None:
        if self._from is not None:  # a click, not a drag
            self._from = None
            self._edit()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        room = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        paint.setPen(QColor(look.colors[0]))
        paint.setBrush(QColor(*dark(look.colors[0], 0.075)))
        paint.drawRoundedRect(room, 13, 13)
        spot, shape = self._spot(), QPainterPath()
        shape.addRoundedRect(spot, 8, 8)
        paint.save()
        paint.setClipPath(shape)
        paint.drawPixmap(spot, self.small, QRectF(self.small.rect()))
        paint.restore()
        paint.setBrush(Qt.BrushStyle.NoBrush)
        paint.setPen(QColor(look.colors[1]))
        paint.drawPath(shape)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(look.gradient(room.left(), 0, room.right(), 0))
        paint.drawRoundedRect(QRectF(16, room.bottom() - 5, (room.width() - 32) * max(0.0, self.left), 3), 1.5, 1.5)


_MESSAGE = r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings\Microsoft.ScreenSketch_8wekyb3d8bbwe!App"


def rows() -> list[Any]:
    """What can be chosen about it in the settings."""
    from nebula_apps.pages import Row

    def on(name: str, title: str, hint: str, words: str) -> Row:
        return Row(title, hint, "switch", lambda: _wants(name), lambda want: win.reg_set(win.OWN_KEY, name, int(want)), words=words)

    whose = "your desktop" if win.LINUX else "Windows"
    found = [
        Row("Screenshot tool", f"The one of {whose} is what you know, with our colors around it. Ours can also draw, pin and pick colors while you choose.", "choice", lambda: "system" if system() else "ours", lambda v: win.reg_set(win.OWN_KEY, "Shots", str(v)), [(f"The one of {whose}", "system"), ("Ours", "ours")], "screenshot snipping tool win shift s default engine capture"),
        on("SnipCard", "Card after a screenshot", "Edit, read text, pin or save it, or drag it into another program.", "screenshot card preview thumbnail"),
    ]
    if not win.LINUX:
        found.insert(1, on("SnipGlow", "Glow in my colors", "The edges of the screen glow while you choose. It is never in the picture.", "screenshot theme glow snipping border"))
        found.append(Row("Message of the Snipping Tool", "The one from Windows. Our card does the same, so you may not need both.", "switch", lambda: win.reg_get(_MESSAGE, "Enabled", 1) != 0, lambda want: win.reg_set(_MESSAGE, "Enabled", int(want)), words="screenshot notification toast"))
    return found
