"""More for the file explorer: small pictures of pictures, a quick look with Space, and what can be done with a picture."""

import logging
import os
import queue
import threading
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QEvent, QFileInfo, QObject, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QImageReader, QPainter, QPen, QPixmap, QTransform
from PyQt6.QtWidgets import QPlainTextEdit, QWidget

from nebula_apps.look import look

log = logging.getLogger("nebula")
SMALL = {"png", "jpg", "jpeg", "gif", "bmp", "webp", "jfif"}


class Thumbs(QObject):
    """Makes small pictures in a thread of its own. What you look at right now comes first."""

    ready = pyqtSignal()
    MOST, SIZE = 500, 256

    def __init__(self, parent: QObject):
        super().__init__(parent)
        self.kept: OrderedDict[tuple[str, int, int], QImage | None] = OrderedDict()
        self.asked: set[tuple[str, int, int]] = set()
        self.line: "queue.LifoQueue[tuple[str, int, int] | None]" = queue.LifoQueue()
        self.thread_: threading.Thread | None = None
        self.over = False

    def of(self, path: str) -> QImage | None:
        if path.lower().rsplit(".", 1)[-1] not in SMALL:
            return None
        info = QFileInfo(path)
        if not info.isFile() or info.size() > 80_000_000:
            return None
        key = (path, info.size(), info.lastModified().toMSecsSinceEpoch())
        if key in self.kept:
            self.kept.move_to_end(key)
            return self.kept[key]
        if key not in self.asked:
            self.asked.add(key)
            self.line.put(key)
            if self.thread_ is None:
                self.thread_ = threading.Thread(target=self._work, daemon=True)
                self.thread_.start()
        return None

    def _work(self) -> None:
        while (key := self.line.get()) is not None and not self.over:
            made = None
            try:
                if getattr(os.stat(key[0]), "st_file_attributes", 0) & 0x441000:
                    raise OSError("It is only in the cloud, and looking would download it")
                reader = QImageReader(key[0])
                reader.setAutoTransform(True)
                whole = reader.size()
                if whole.isValid() and whole.width() * whole.height() < 150_000_000:
                    if max(whole.width(), whole.height()) > self.SIZE:
                        reader.setScaledSize(whole.scaled(self.SIZE, self.SIZE, Qt.AspectRatioMode.KeepAspectRatio).expandedTo(QSize(1, 1)))
                    image = reader.read()
                    made = None if image.isNull() else image
            except Exception:
                log.debug("No small picture of %s", key[0], exc_info=True)
            self.kept[key] = made
            self.asked.discard(key)
            while len(self.kept) > self.MOST:
                self.kept.popitem(last=False)
            try:
                self.ready.emit()
            except RuntimeError:
                return

    def end(self) -> None:
        self.over = True
        self.line.put(None)


class QuickLook(QWidget):
    """The chosen file, big, on top of the window. Space or Esc closes it, the arrows go to the next one."""

    def __init__(self, over: QWidget, path: str, step: Callable[[int], str], words: set[str]):
        super().__init__(over)
        self.step, self.words = step, words
        self.picture, self.path, self.fact = QPixmap(), "", ""
        self.text = QPlainTextEdit(self)
        self.text.setReadOnly(True)
        self.text.installEventFilter(self)
        self.setGeometry(over.rect())
        over.installEventFilter(self)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.show_file(path)
        self.show()
        self.raise_()

    def show_file(self, path: str) -> None:
        from nebula_apps.settings import size

        self.path, self.picture = path, QPixmap()
        info = QFileInfo(path)
        end = info.suffix().lower()
        self.fact = "Folder" if info.isDir() else size(info.size())
        text = ""
        if info.isDir():
            try:
                names = sorted(os.listdir(path), key=str.lower)
                text = "\n".join(n + (os.sep if os.path.isdir(os.path.join(path, n)) else "") for n in names[:500]) or "This folder is empty."
                self.fact = f"{len(names)} inside"
            except OSError:
                text = "Can't look inside."
        elif end in SMALL | {"svg", "ico"} and info.size() < 200_000_000:
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            whole = reader.size()
            if whole.isValid():
                self.fact += f"   {whole.width()} x {whole.height()}"
                room = self.size() * self.devicePixelRatio()
                if whole.width() > room.width() or whole.height() > room.height() or end == "svg":
                    reader.setScaledSize(whole.scaled(room, Qt.AspectRatioMode.KeepAspectRatio))
                self.picture = QPixmap.fromImageReader(reader)
        elif not info.isFile():
            text = "There is no quick look for this."
        elif end == "zip":
            import zipfile

            try:
                with zipfile.ZipFile(path) as opened:
                    items = opened.infolist()
                    text = "\n".join(i.filename for i in items[:1000])
                    self.fact += f"   {len(items)} inside"
            except (OSError, zipfile.BadZipFile, ValueError):
                text = "This zip can't be read."
        else:
            try:
                with open(path, "rb") as file:
                    data = file.read(400_000)
                if end in self.words or b"\0" not in data[:4000]:
                    text = data.decode("utf-8", "replace")
                else:
                    text = "There is no quick look for this kind of file. Enter opens it."
            except OSError as error:
                text = f"It can't be read: {error.strerror}"
        self.text.setVisible(self.picture.isNull())
        self.text.setPlainText(text)
        self._lay()
        (self.text if self.text.isVisibleTo(self) else self).setFocus()
        self.update()

    def _lay(self) -> None:
        self.text.setGeometry(60, 70, max(100, self.width() - 120), max(80, self.height() - 130))

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        paint.fillRect(self.rect(), QColor(4, 6, 18, 238))
        letters = self.font()
        letters.setPixelSize(15)
        letters.setBold(True)
        paint.setFont(letters)
        paint.setPen(QColor("#ffffff"))
        name = paint.fontMetrics().elidedText(f"{os.path.basename(self.path)}   {self.fact}", Qt.TextElideMode.ElideMiddle, self.width() - 120)
        paint.drawText(QRectF(60, 22, self.width() - 120, 34), Qt.AlignmentFlag.AlignCenter, name)
        letters.setPixelSize(12)
        letters.setBold(False)
        paint.setFont(letters)
        paint.setPen(QColor(255, 255, 255, 150))
        paint.drawText(QRectF(60, self.height() - 44, self.width() - 120, 26), Qt.AlignmentFlag.AlignCenter, "Space closes   Left and right show the next one   Enter opens it")
        if not self.picture.isNull():
            room = QRectF(50, 66, self.width() - 100, self.height() - 120)
            much = min(room.width() / self.picture.width(), room.height() / self.picture.height(), 1 / self.devicePixelRatio() if self.picture.width() > 64 else 4)
            spot = QRectF(0, 0, self.picture.width() * much, self.picture.height() * much)
            spot.moveCenter(room.center())
            paint.drawPixmap(spot, self.picture, QRectF(self.picture.rect()))
            paint.setPen(QPen(look.gradient(spot.left(), spot.top(), spot.right() + 1, spot.bottom() + 1), 1.4))
            paint.drawRect(spot)

    def _key(self, a0: Any) -> bool:
        key = a0.key()
        if key in (Qt.Key.Key_Escape, Qt.Key.Key_Space):
            self.leave()
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            if path := self.step(-1 if key == Qt.Key.Key_Left else 1):
                self.show_file(path)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            path, over = self.path, self.parentWidget()
            self.leave()
            over.open_path(path)  # type: ignore[union-attr]
        else:
            return False
        return True

    def keyPressEvent(self, a0: Any) -> None:
        if not self._key(a0):
            super().keyPressEvent(a0)

    def mousePressEvent(self, a0: Any) -> None:
        self.leave()

    def leave(self) -> None:
        if over := self.parentWidget():
            over.removeEventFilter(self)
        self.hide()
        self.deleteLater()
        if over:
            over.stack.currentWidget().setFocus()  # type: ignore[attr-defined]

    def eventFilter(self, a0: Any, a1: Any) -> bool:
        if a0 is self.text and a1.type() == QEvent.Type.KeyPress:
            return self._key(a1)
        if a0 is self.parentWidget() and a1.type() == QEvent.Type.Resize:
            self.setGeometry(0, 0, a1.size().width(), a1.size().height())
            self._lay()
        return False


def change_picture(path: str, what: str, free_name: Callable[[str], str]) -> str:
    """Makes a new file next to the old one, which stays as it is. what: right, left, half, a width like 1920, or an ending like jpg."""
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        return "This picture can't be read"
    base, end = os.path.splitext(path)
    tail = ""
    if what in ("right", "left"):
        image = image.transformed(QTransform().rotate(90 if what == "right" else -90))
        tail = " turned"
    elif what == "half" or what.isdigit():
        wide = max(1, image.width() // 2) if what == "half" else int(what)
        if wide >= image.width():
            return "It is that small already"
        image = image.scaledToWidth(wide, Qt.TransformationMode.SmoothTransformation)
        tail = f" {image.width()}x{image.height()}"
    else:
        end = "." + what
    if end.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        end = ".png"
    if end.lower() in (".jpg", ".jpeg", ".bmp") and image.hasAlphaChannel():  # those have no see-through
        flat = QImage(image.size(), QImage.Format.Format_RGB32)
        flat.fill(QColor("#ffffff"))
        paint = QPainter(flat)
        paint.drawImage(0, 0, image)
        paint.end()
        image = flat
    target = free_name(base + tail + end)
    return f"Made {os.path.basename(target)}" if image.save(target, None, 92) else "It could not be saved here"
