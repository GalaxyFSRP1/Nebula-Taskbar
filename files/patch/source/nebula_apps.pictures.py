"""The picture viewer: every picture of a folder, zoom, turn, crop, draw, and make a theme from one."""

import logging
import os
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QMimeData, QPointF, QRectF, QSize, Qt, QTimer, QUrl
from PyQt6.QtGui import QColor, QIcon, QImage, QImageReader, QMovie, QPainter, QPainterPath, QPen, QPixmap, QTransform
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QListWidget, QListWidgetItem, QWidget

from nebula_apps import win
from nebula_apps.files import PICTURES, free_name, natural
from nebula_apps.look import Ask, NebulaWindow, button, fill, label, look, mark, toast
from nebula_apps.settings import size

log = logging.getLogger("nebula")
READS = PICTURES | {"tif", "tiff", "jfif"}
QImageReader.setAllocationLimit(1024)  # MB, for very large photos


def is_picture(path: str) -> bool:
    return path.lower().rsplit(".", 1)[-1] in READS


def pictures_in(folder: str) -> list[str]:
    try:
        with os.scandir(folder) as entries:
            found = [entry.path for entry in entries if is_picture(entry.name) and entry.is_file()]
    except OSError:
        return []
    return sorted(found, key=lambda path: natural(os.path.basename(path)))


class View(QWidget):
    """The picture itself. zoom 0 means that it fits the window."""

    def __init__(self, changed: Callable[[], None]):
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumSize(200, 150)
        self.changed = changed
        self.image = QImage()
        self.shown = QPixmap()
        self.zoom = 0.0
        self.middle = QPointF()
        self.tool = ""  # "", "draw" or "crop"
        self.ink = QColor(look.colors[0])
        self.line: list[QPointF] = []
        self.frame = QRectF()
        self.before: list[QImage] = []
        self._from: QPointF | None = None
        self._kept = QPointF()

    def show_image(self, image: QImage, keep: bool = False) -> None:
        self.image, self.shown = image, QPixmap.fromImage(image)
        if not keep:
            self.zoom = 0.0
        self.middle = QPointF(image.width() / 2, image.height() / 2)
        self.frame = QRectF()
        self.update()

    def fit(self) -> float:
        if self.image.isNull():
            return 1.0
        return min(1.0, self.width() / self.image.width(), self.height() / self.image.height())

    def scale(self) -> float:
        return self.zoom or self.fit()

    def set_zoom(self, zoom: float, at: QPointF | None = None) -> None:
        """Zooms so that the spot under the mouse stays where it is."""
        if self.image.isNull():
            return
        spot = at or QPointF(self.width() / 2, self.height() / 2)
        under = self._to_image(spot)
        zoom = min(32.0, zoom)
        self.zoom = zoom if zoom > self.fit() else 0.0
        now = self.scale()
        self.middle = QPointF(under.x() - (spot.x() - self.width() / 2) / now, under.y() - (spot.y() - self.height() / 2) / now)
        self._hold()
        self.changed()
        self.update()

    def _hold(self) -> None:
        """The picture can't be pushed out of the window."""
        now = self.scale()
        for wide, room, read, write in (
            (self.image.width(), self.width(), self.middle.x, self.middle.setX),
            (self.image.height(), self.height(), self.middle.y, self.middle.setY),
        ):
            half = room / now / 2
            write(wide / 2 if wide <= half * 2 else min(wide - half, max(half, read())))

    def _corner(self) -> QPointF:
        now = self.scale()
        return QPointF(self.width() / 2 - self.middle.x() * now, self.height() / 2 - self.middle.y() * now)

    def _to_image(self, spot: QPointF) -> QPointF:
        return (spot - self._corner()) / self.scale()

    # ---- changes, each can be undone

    def remember(self) -> None:
        self.before.append(self.image.copy())
        # Large photos take a lot of memory
        del self.before[: -4 if self.image.width() * self.image.height() > 12_000_000 else -20]

    def undo(self) -> bool:
        if not self.before:
            return False
        self.show_image(self.before.pop())
        return True

    def turn(self, by: int = 90) -> None:
        self.remember()
        self.show_image(self.image.transformed(QTransform().rotate(by)))

    def mirror(self) -> None:
        self.remember()
        self.show_image(self.image.transformed(QTransform().scale(-1, 1)))

    def crop(self) -> bool:
        room = self.frame.normalized().toRect().intersected(self.image.rect())
        if room.width() < 4 or room.height() < 4:
            return False
        self.remember()
        self.show_image(self.image.copy(room))
        return True

    # ---- mouse

    def resizeEvent(self, a0: Any) -> None:
        self._hold()

    def wheelEvent(self, a0: Any) -> None:
        self.set_zoom(self.scale() * 1.2 ** (a0.angleDelta().y() / 120), a0.position())

    def mouseDoubleClickEvent(self, a0: Any) -> None:
        if not self.tool:
            self.set_zoom(0.0 if self.zoom else max(1.0, self.fit() * 2), a0.position())

    def mousePressEvent(self, a0: Any) -> None:
        if a0.button() != Qt.MouseButton.LeftButton or self.image.isNull():
            a0.ignore()
            return
        spot = self._to_image(a0.position())
        if self.tool == "draw":
            self.line = [spot]
        elif self.tool == "crop":
            self.frame = QRectF(spot, spot)
        else:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self._from, self._kept = a0.position(), QPointF(self.middle)

    def mouseMoveEvent(self, a0: Any) -> None:
        if self._from is None:
            self.setCursor(Qt.CursorShape.CrossCursor if self.tool else Qt.CursorShape.OpenHandCursor if self.zoom else Qt.CursorShape.ArrowCursor)
            return
        if self.tool == "draw":
            self.line.append(self._to_image(a0.position()))
        elif self.tool == "crop":
            self.frame.setBottomRight(self._to_image(a0.position()))
        else:
            self.middle = self._kept - (a0.position() - self._from) / self.scale()
            self._hold()
        self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        if self._from is None or a0.button() != Qt.MouseButton.LeftButton:
            return
        self._from = None
        self.unsetCursor()
        if self.tool == "draw" and self.line:
            self.remember()
            if self.image.format() != QImage.Format.Format_ARGB32_Premultiplied:
                self.image = self.image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
            paint = QPainter(self.image)
            self._ink(paint)
            paint.end()
            self.line = []
            self.shown = QPixmap.fromImage(self.image)
        self.changed()
        self.update()

    def _ink(self, paint: QPainter) -> None:
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        wide = max(2.0, 4 / self.scale())
        paint.setPen(QPen(self.ink, wide, cap=Qt.PenCapStyle.RoundCap, join=Qt.PenJoinStyle.RoundJoin))
        if len(self.line) == 1:
            paint.drawPoint(self.line[0])
            return
        path = QPainterPath(self.line[0])
        for one, two in zip(self.line[1:], self.line[2:]):
            path.quadTo(one, (one + two) / 2)
        path.lineTo(self.line[-1])
        paint.drawPath(path)

    def paintEvent(self, a0: Any) -> None:
        if self.shown.isNull():
            return
        paint = QPainter(self)
        now = self.scale()
        # Small pictures that are zoomed in a lot show their real pixels
        paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, now < 4)
        corner = self._corner()
        paint.translate(corner)
        paint.scale(now, now)
        paint.drawPixmap(0, 0, self.shown)
        if self.line:
            self._ink(paint)
        if self.tool == "crop" and not self.frame.isNull():
            frame = self.frame.normalized().intersected(QRectF(self.image.rect()))
            shade = QPainterPath()
            shade.addRect(QRectF(self.image.rect()))
            shade.addRect(frame)
            paint.fillPath(shade, QColor(2, 4, 14, 165))
            paint.setPen(QPen(QColor(look.colors[0]), 2 / now))
            paint.drawRect(frame)
        paint.end()


class Pictures(NebulaWindow):
    app_name, app_code = "Pictures", "\ue8b9"

    def __init__(self, path: str = ""):
        super().__init__("Pictures", (1160, 780), (640, 420))
        self.setAcceptDrops(True)
        self.path = ""
        self.all: list[str] = []
        self.movie: QMovie | None = None
        self.changed = False

        bar = QHBoxLayout()
        bar.setContentsMargins(10, 0, 10, 6)
        bar.setSpacing(4)
        self.tool_buttons = {
            "draw": button("\ue70f", lambda: self.use("draw"), "tool", "Draw (D)"),
            "crop": button("Crop", lambda: self.use("crop"), "", "Drag a frame, then press Enter (C)"),
        }
        self.inks = []
        for part in (
            button("\ue8e5", self.open, "tool", "Open (Ctrl+O)"),
            button("\ue74e", self.save, "tool", "Save as a copy (Ctrl+S)"),
            button("\ue8c8", self.copy, "tool", "Copy the picture (Ctrl+C)"),
            button("\ue74d", self.delete, "tool", "To the recycle bin (Del)"),
            button("\ue72c", lambda: self.change(self.view.turn), "tool", "Turn (R)"),
            button("\ue8ab", lambda: self.change(self.view.mirror), "tool", "Mirror (H)"),
            self.tool_buttons["draw"],
            self.tool_buttons["crop"],
            button("\ue7a7", self.undo, "tool", "Undo (Ctrl+Z)"),
        ):
            bar.addWidget(part)
        for index in range(4):
            ink = button("", lambda index=index: self.pick_ink(index), "", "Pen color")
            ink.setFixedSize(24, 24)
            ink.hide()
            self.inks.append(ink)
            bar.addWidget(ink)
        self.done = button("Crop it", self.finish_crop, "main")
        self.done.hide()
        bar.addWidget(self.done)
        bar.addStretch(1)
        self.playing = button("\ue768", self.play, "tool", "Slideshow (Space)")
        bar.addWidget(self.playing)
        bar.addWidget(button("Wallpaper", self.wallpaper, "", "Use it as your wallpaper"))
        bar.addWidget(button("Make a theme", self.theme, "", "The bar and all windows in the colors of this picture"))
        self.body.addLayout(bar)

        middle = QHBoxLayout()
        middle.setContentsMargins(6, 0, 6, 0)
        middle.setSpacing(4)
        self.view = View(self._facts)
        middle.addWidget(button("\ue76b", lambda: self.step(-1), "tool", "The one before (Left)"))
        middle.addWidget(fill(self.view), 1)
        middle.addWidget(button("\ue76c", lambda: self.step(1), "tool", "The next one (Right)"))
        self.body.addLayout(middle, 1)

        self.strip = QListWidget()
        self.strip.setFlow(QListWidget.Flow.LeftToRight)
        self.strip.setIconSize(QSize(84, 56))
        self.strip.setFixedHeight(82)
        self.strip.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.strip.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.strip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.strip.itemClicked.connect(lambda item: self.leave(lambda: self.open_path(item.data(Qt.ItemDataRole.UserRole))))
        line = QHBoxLayout()
        line.setContentsMargins(10, 6, 10, 4)
        line.addWidget(self.strip)
        self.body.addLayout(line)
        foot = QHBoxLayout()
        foot.setContentsMargins(14, 0, 14, 8)
        self.facts = label("", "foot")
        self.zoomed = label("", "foot")
        foot.addWidget(self.facts, 1)
        foot.addWidget(self.zoomed)
        self.body.addLayout(foot)

        self._thumbs = QTimer(self)
        self._thumbs.setInterval(0)
        self._thumbs.timeout.connect(self._next_thumb)
        self._show = QTimer(self)
        self._show.setInterval(4000)
        self._show.timeout.connect(lambda: self.step(1))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.pick_ink(0)
        if path and os.path.isfile(path):
            self.open_path(path)
        else:
            folder = win.known_folder("Pictures")
            found = pictures_in(folder) or pictures_in(os.path.join(folder, "Screenshots"))
            if found:
                self.open_path(max(found, key=lambda p: os.path.getmtime(p) if os.path.exists(p) else 0))
            else:
                self.facts.setText("Open a picture, or drop one in here")

    # ---- which picture

    def open_path(self, path: str) -> None:
        path = os.path.normpath(path)
        self._stop_movie()
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        reader.setDecideFormatFromContent(True)
        moves = reader.supportsAnimation() and reader.imageCount() != 1
        image = reader.read()
        folder = os.path.dirname(path)
        if self.path == "" or os.path.dirname(self.path) != folder or path not in self.all:
            self.all = pictures_in(folder)
            if path not in self.all:
                self.all.append(path)
            self._fill_strip()
        self.path, self.changed = path, False
        self.view.before.clear()
        self.use("")
        self.view.show_image(image)
        self.rename(os.path.basename(path))
        self.strip.setCurrentRow(self.all.index(path))
        if item := self.strip.currentItem():
            self.strip.scrollToItem(item, QListWidget.ScrollHint.PositionAtCenter)
        if image.isNull():
            self.facts.setText("This picture can't be shown")
            self.zoomed.clear()
            return
        if moves:
            self.movie = QMovie(path, parent=self)
            self.movie.frameChanged.connect(lambda _: self._frame())
            self.movie.start()
        self._facts()

    def _frame(self) -> None:
        if self.movie and not self.changed:
            self.view.shown = self.movie.currentPixmap()
            self.view.update()

    def _stop_movie(self) -> None:
        if self.movie:
            self.movie.stop()
            self.movie.deleteLater()
            self.movie = None

    def step(self, by: int) -> None:
        if len(self.all) > 1 and self.path in self.all:
            self.leave(lambda: self.open_path(self.all[(self.all.index(self.path) + by) % len(self.all)]))

    def leave(self, then: Callable[[], Any]) -> None:
        """Asks first when there are changes that nobody saved."""
        if not self.changed:
            then()
            return
        self._pause()

        def keep() -> None:
            if self.save():
                then()

        Ask(self, "Keep your changes?", "They go into a new file. The picture itself stays as it is.", [("Save a copy", keep), ("Drop them", lambda: (setattr(self, "changed", False), then())), ("Back", None)])

    def _facts(self) -> None:
        image = self.view.image
        if not self.path or image.isNull():
            return
        try:
            weight = size(os.path.getsize(self.path))
        except OSError:
            weight = ""
        parts = [f"{self.all.index(self.path) + 1} of {len(self.all)}", f"{image.width()} x {image.height()}", weight]
        if self.changed:
            parts.append("changed, not saved")
        self.facts.setText("     ".join(part for part in parts if part))
        self.zoomed.setText(f"{round(self.view.scale() * 100)}%")

    def _fill_strip(self) -> None:
        self.strip.clear()
        blank = QPixmap(84, 56)
        blank.fill(QColor(150, 180, 255, 25))
        for path in self.all[:600]:
            item = QListWidgetItem(QIcon(blank), "")
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(os.path.basename(path))
            item.setSizeHint(QSize(96, 66))
            self.strip.addItem(item)
        self._todo = list(range(self.strip.count()))
        self._thumbs.start()

    def _next_thumb(self) -> None:
        """One small picture at a time, the ones near the open picture first."""
        if not self._todo:
            self._thumbs.stop()
            return
        now = max(0, self.strip.currentRow())
        index = min(self._todo, key=lambda i: abs(i - now))
        self._todo.remove(index)
        item = self.strip.item(index)
        if item is None:
            return
        reader = QImageReader(item.data(Qt.ItemDataRole.UserRole))
        reader.setAutoTransform(True)
        whole = reader.size()
        if whole.isValid():
            reader.setScaledSize(whole.scaled(168, 112, Qt.AspectRatioMode.KeepAspectRatioByExpanding))
        small = reader.read()
        if not small.isNull():
            small = small.scaled(168, 112, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            item.setIcon(QIcon(QPixmap.fromImage(small.copy((small.width() - 168) // 2, (small.height() - 112) // 2, 168, 112))))

    # ---- tools

    def use(self, tool: str) -> None:
        self.view.tool = "" if self.view.tool == tool or self.view.image.isNull() else tool
        self.view.frame = QRectF()
        for name, part in self.tool_buttons.items():
            mark(part, name == self.view.tool)
        for ink in self.inks:
            ink.setVisible(self.view.tool == "draw")
        self.done.setVisible(self.view.tool == "crop")
        self._pause()
        self.view.changed = self._drawn if self.view.tool == "draw" else self._facts
        self.view.update()

    def _drawn(self) -> None:
        self.changed = self.changed or bool(self.view.before)
        self._facts()

    def pick_ink(self, index: int) -> None:
        colors = [*look.colors, "#ffffff"]
        self.view.ink = QColor(colors[index])
        for number, (ink, color) in enumerate(zip(self.inks, colors)):
            ink.setStyleSheet(f"background: {color}; border: {'3px solid #ffffff' if number == index else '1px solid rgba(0,0,0,0.5)'}; border-radius: 12px; padding: 0;")

    def change(self, what: Callable[[], Any]) -> None:
        if self.view.image.isNull():
            return
        self._pause()
        self._stop_movie()
        what()
        self.changed = True
        self._facts()

    def finish_crop(self) -> None:
        if self.view.crop():
            self.changed = True
            self.use("")
            self._facts()
        else:
            toast(self, "Drag a frame over the picture first")

    def undo(self) -> None:
        if self.view.undo():
            self.changed = bool(self.view.before)
            self._facts()

    def play(self) -> None:
        if self._show.isActive():
            self._pause()
        elif len(self.all) > 1:
            self.use("")
            self._show.start()
            self.playing.setText("\ue769")

    def _pause(self) -> None:
        self._show.stop()
        self.playing.setText("\ue768")

    # ---- files

    def open(self) -> None:
        kinds = " ".join(f"*.{kind}" for kind in sorted(READS))
        path, _ = QFileDialog.getOpenFileName(self, "Open a picture", os.path.dirname(self.path) or win.known_folder("Pictures"), f"Pictures ({kinds})")
        if path:
            self.leave(lambda: self.open_path(path))

    def save(self) -> bool:
        """Always a new file, so that the first one can't be lost."""
        if self.view.image.isNull():
            return False
        root, end = os.path.splitext(self.path)
        end = end if end.lower() in (".png", ".jpg", ".jpeg", ".bmp", ".webp") else ".png"
        path = free_name(f"{root} edited{end}")
        if not self.view.image.save(path, quality=95):
            toast(self, "It could not be saved here")
            return False
        self.changed = False
        self.all.insert(self.all.index(self.path) + 1, path)
        self._fill_strip()
        self.strip.setCurrentRow(self.all.index(self.path))
        self._facts()
        toast(self, "Saved as " + os.path.basename(path))
        return True

    def keep(self) -> None:
        """Windows or an update closes everything, so there is nobody to ask."""
        if self.changed:
            self.save()
        self.changed = False

    def copy(self) -> None:
        board = QApplication.clipboard()
        if self.view.image.isNull() or not board:
            return
        data = QMimeData()
        data.setImageData(self.view.image)
        if not self.changed:
            data.setUrls([QUrl.fromLocalFile(self.path)])
        board.setMimeData(data)
        toast(self, "Copied")

    def delete(self) -> None:
        if not self.path or not os.path.exists(self.path):
            return
        self._stop_movie()
        gone, at = self.path, self.all.index(self.path)

        def look_again() -> None:
            if os.path.exists(gone):
                return
            self.all = [path for path in self.all if path != gone]
            self.changed = False
            if self.all:
                next_one = self.all[min(at, len(self.all) - 1)]
                self._fill_strip()
                self.open_path(next_one)
            else:
                self.path = ""
                self.strip.clear()
                self._todo = []
                self.view.show_image(QImage())
                self.rename("Pictures")
                self.facts.setText("No more pictures in this folder")
                self.zoomed.clear()

        win.file_job("delete", [gone])
        QTimer.singleShot(400, look_again)

    def wallpaper(self) -> None:
        if self.path:
            win.set_wallpaper(self.path)
            toast(self, "That is your wallpaper now")

    def theme(self) -> None:
        from nebula_apps import themes

        colors = themes.from_picture(self.path) if self.path and not self.view.image.isNull() else None
        if not colors:
            toast(self, "This picture has no colors to use")
            return
        toast(self, "One moment...")
        themes.use(colors, self)

    # ---- keys and dropping

    def keyPressEvent(self, a0: Any) -> None:
        key, ctrl = a0.key(), bool(a0.modifiers() & Qt.KeyboardModifier.ControlModifier)
        actions: dict[Any, Callable[[], Any]] = (
            {Qt.Key.Key_O: self.open, Qt.Key.Key_S: self.save, Qt.Key.Key_C: self.copy, Qt.Key.Key_Z: self.undo, Qt.Key.Key_0: lambda: self.view.set_zoom(0.0)}
            if ctrl
            else {
                Qt.Key.Key_Left: lambda: self.step(-1),
                Qt.Key.Key_Right: lambda: self.step(1),
                Qt.Key.Key_Space: self.play,
                Qt.Key.Key_Delete: self.delete,
                Qt.Key.Key_R: lambda: self.change(self.view.turn),
                Qt.Key.Key_H: lambda: self.change(self.view.mirror),
                Qt.Key.Key_D: lambda: self.use("draw"),
                Qt.Key.Key_C: lambda: self.use("crop"),
                Qt.Key.Key_Plus: lambda: self.view.set_zoom(self.view.scale() * 1.25),
                Qt.Key.Key_Minus: lambda: self.view.set_zoom(self.view.scale() / 1.25),
                Qt.Key.Key_F11: self.toggle_max,
                Qt.Key.Key_F: self.toggle_max,
            }
        )
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.view.tool == "crop":
            self.finish_crop()
        elif key == Qt.Key.Key_Escape and self.view.tool:
            self.use("")
        elif key == Qt.Key.Key_Escape and self._show.isActive():
            self._pause()
        elif key in actions:
            actions[key]()
        else:
            super().keyPressEvent(a0)

    def dragEnterEvent(self, a0: Any) -> None:
        if any(is_picture(url.toLocalFile()) for url in a0.mimeData().urls()):
            a0.acceptProposedAction()

    def dropEvent(self, a0: Any) -> None:
        path = next((url.toLocalFile() for url in a0.mimeData().urls() if is_picture(url.toLocalFile())), "")
        if path:
            self.leave(lambda: self.open_path(path))

    def closeEvent(self, a0: Any) -> None:
        if self.changed:
            a0.ignore()
            self.leave(self.close)
            return
        self._stop_movie()
        super().closeEvent(a0)
