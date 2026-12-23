"""Paint: a sheet, pens, shapes and text. Opens and saves pictures, and copies them."""

import math
import os
from typing import Any

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QImage, QImageReader, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QColorDialog, QFileDialog, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Ask, NebulaWindow, button, label, look, mark, toast

COLORS = ("#ffffff", "#c3ccdd", "#7d8699", "#000000", "#ff3b4e", "#ff8a2b", "#ffd23b", "#46d160", "#18c7c2", "#2ea0ff", "#3b5bff", "#8a5cff", "#e052d8", "#8b5a2b")
TOOLS = (
    ("pen", "Pen", "P"),
    ("marker", "Marker", "M"),
    ("spray", "Spray", "Y"),
    ("rubber", "Eraser", "E"),
    ("fill", "Fill", "F"),
    ("line", "Line", "L"),
    ("arrow", "Arrow", "A"),
    ("box", "Box", "B"),
    ("oval", "Circle", "O"),
    ("text", "Text", "T"),
    ("pick", "Pick a color", "I"),
    ("select", "Select", "S"),
)
SHAPES = ("line", "arrow", "box", "oval")


def flood(image: QImage, spot: QPoint, color: QColor, near: int = 28) -> None:
    """Fills everything that has about the same color and touches it, a row at a time."""
    wide, tall = image.width(), image.height()
    if not image.rect().contains(spot):
        return
    bits = image.bits()
    if bits is None:
        return
    bits.setsize(image.sizeInBytes())
    data = memoryview(bits).cast("B").cast("I")  # type: ignore[arg-type]
    line = image.bytesPerLine() // 4
    first = data[spot.y() * line + spot.x()]
    alpha = color.alpha()
    new = alpha << 24 | color.red() * alpha // 255 << 16 | color.green() * alpha // 255 << 8 | color.blue() * alpha // 255
    if first == new:
        return
    known: dict[int, bool] = {}

    def same(value: int) -> bool:
        if value not in known:
            known[value] = value != new and all(abs((value >> s & 255) - (first >> s & 255)) <= near for s in (0, 8, 16, 24))
        return known[value]

    todo = [(spot.x(), spot.y())]
    while todo:
        x, y = todo.pop()
        row = y * line
        if not same(data[row + x]):
            continue
        left = right = x
        while left and same(data[row + left - 1]):
            left -= 1
        while right < wide - 1 and same(data[row + right + 1]):
            right += 1
        for at in range(row + left, row + right + 1):
            data[at] = new
        for next_y in (y - 1, y + 1):
            if 0 <= next_y < tall:
                inside = False
                for at in range(left, right + 1):
                    good = same(data[next_y * line + at])
                    if good and not inside:
                        todo.append((at, next_y))
                    inside = good


class Sheet(QWidget):
    def __init__(self, window: "Paint"):
        super().__init__()
        self.window_ = window
        self.image = QImage(1100, 700, QImage.Format.Format_ARGB32_Premultiplied)
        self.image.fill(Qt.GlobalColor.white)
        self.zoom = 1.0
        self.tool, self.color, self.wide = "pen", QColor("#000000"), 4
        self.undone: list[QImage] = []
        self.before: list[QImage] = []
        self.start: QPointF | None = None
        self.last = QPointF()
        self.first: QImage | None = None  # the picture as it was when the mouse went down
        self.part = QRect()  # what is selected
        self.held: QImage | None = None  # the selected part while it moves
        self.shift = QPoint()
        self.dirty = False
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.fit()

    def fit(self) -> None:
        self.setFixedSize(QSize(max(1, round(self.image.width() * self.zoom)), max(1, round(self.image.height() * self.zoom))))
        self.update()

    def keep(self) -> None:
        """Before every change, so that Ctrl+Z can take it back."""
        self.before.append(self.image.copy())
        most = max(4, min(40, 300_000_000 // max(1, self.image.sizeInBytes())))
        del self.before[:-most]
        self.undone.clear()
        self.dirty = True

    def step(self, back: bool) -> None:
        take, give = (self.before, self.undone) if back else (self.undone, self.before)
        self.drop()
        if take:
            give.append(self.image)
            self.image = take.pop()
            self.dirty = True
            self.fit()
            self.window_.say()

    def drop(self) -> None:
        """A part that was moved stays where it is now."""
        if self.held is not None:
            paint = QPainter(self.image)
            paint.drawImage(self.part.topLeft(), self.held)
            paint.end()
            self.held = None
        self.part = QRect()
        self.update()

    def spot(self, event: Any) -> QPointF:
        return event.position() / self.zoom

    def pen(self) -> QPen:
        color, wide = QColor(self.color), float(self.wide)
        if self.tool == "marker":
            color.setAlpha(90)
            wide *= 4
        elif self.tool == "rubber":
            color, wide = QColor("#ffffff"), wide * 3
        return QPen(color, wide, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)

    def mousePressEvent(self, a0: Any) -> None:
        spot = self.spot(a0)
        if a0.button() == Qt.MouseButton.RightButton or self.tool == "pick":
            if self.image.rect().contains(spot.toPoint()):
                self.window_.use(self.image.pixelColor(spot.toPoint()).name())
            return
        if a0.button() != Qt.MouseButton.LeftButton:
            return
        if self.tool == "select":
            if self.part.contains(spot.toPoint()):
                if self.held is None:
                    self.keep()
                    self.held = self.image.copy(self.part)
                    if not a0.modifiers() & Qt.KeyboardModifier.ControlModifier:  # with Ctrl it is a copy
                        paint = QPainter(self.image)
                        paint.fillRect(self.part, Qt.GlobalColor.white)
                        paint.end()
                self.shift = spot.toPoint() - self.part.topLeft()
                self.start = None
            else:
                self.drop()
                self.start = spot
            return
        if self.tool == "text":
            Ask(self.window_, "Which text?", "It gets the color and size you chose.", [("Put it there", lambda text: self.write(spot, text)), ("Cancel", None)], "")
            return
        self.keep()
        if self.tool == "fill":
            flood(self.image, spot.toPoint(), self.color)
            self.update()
            return
        self.start = self.last = spot
        self.first = self.image.copy()
        self.path = QPainterPath(spot)
        self.draw(spot)

    def write(self, spot: QPointF, text: str) -> None:
        if not text.strip():
            return
        self.keep()
        paint = QPainter(self.image)
        paint.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        font = QFont("Nebula UI")
        font.setPixelSize(12 + self.wide * 4)
        paint.setFont(font)
        paint.setPen(self.color)
        paint.drawText(spot, text)
        paint.end()
        self.update()

    def draw(self, spot: QPointF, straight: bool = False) -> None:
        start = self.start
        if start is None:
            return
        if self.tool == "spray":
            import random

            paint = QPainter(self.image)
            paint.setPen(QPen(self.color, 1.4))
            size = self.wide * 3 + 6
            for _ in range(self.wide * 3 + 14):
                turn, far = random.random() * 6.283, size * math.sqrt(random.random())
                paint.drawPoint(spot + QPointF(math.cos(turn) * far, math.sin(turn) * far))
            paint.end()
            self.update()
            return
        if self.tool in SHAPES or self.tool == "marker":  # drawn anew each time, on the picture from before
            assert self.first is not None
            self.image = self.first.copy()
        paint = QPainter(self.image)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(self.pen())
        if self.tool in SHAPES:
            if straight:
                gap = spot - start
                if self.tool in ("box", "oval"):
                    side = max(abs(gap.x()), abs(gap.y()))
                    spot = start + QPointF(math.copysign(side, gap.x()), math.copysign(side, gap.y()))
                else:
                    turn = round(math.atan2(gap.y(), gap.x()) / (math.pi / 4)) * math.pi / 4
                    far = math.hypot(gap.x(), gap.y())
                    spot = start + QPointF(math.cos(turn) * far, math.sin(turn) * far)
            if self.window_.solid and self.tool in ("box", "oval"):
                paint.setBrush(self.color)
            if self.tool == "box":
                paint.drawRect(QRectF(start, spot).normalized())
            elif self.tool == "oval":
                paint.drawEllipse(QRectF(start, spot).normalized())
            else:
                paint.drawLine(start, spot)
            if self.tool == "arrow":
                turn, far = math.atan2(spot.y() - start.y(), spot.x() - start.x()), 8.0 + self.wide * 2.6
                paint.setBrush(self.color)
                paint.drawPolygon(QPolygonF([spot, *(spot - QPointF(math.cos(turn + side) * far, math.sin(turn + side) * far) for side in (0.45, -0.45))]))
        elif self.tool == "marker":
            self.path.lineTo(spot + QPointF(0.01, 0))
            paint.drawPath(self.path)
        else:
            paint.drawLine(self.last, spot + QPointF(0.01, 0))
        paint.end()
        self.last = spot
        self.update()

    def mouseMoveEvent(self, a0: Any) -> None:
        spot = self.spot(a0)
        self.window_.where(spot.toPoint())
        if self.tool == "select":
            inside = self.part.contains(spot.toPoint())
            self.setCursor(Qt.CursorShape.SizeAllCursor if inside else Qt.CursorShape.CrossCursor)
            if a0.buttons() & Qt.MouseButton.LeftButton:
                if self.start is not None:
                    self.part = QRectF(self.start, spot).normalized().toRect().intersected(self.image.rect())
                elif self.held is not None:
                    self.part.moveTopLeft(spot.toPoint() - self.shift)
                self.update()
        elif a0.buttons() & Qt.MouseButton.LeftButton:
            self.draw(spot, bool(a0.modifiers() & Qt.KeyboardModifier.ShiftModifier))

    def mouseReleaseEvent(self, a0: Any) -> None:
        self.start = self.first = None
        self.window_.say()

    def wheelEvent(self, a0: Any) -> None:
        if a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.window_.set_zoom(self.zoom * (1.2 if a0.angleDelta().y() > 0 else 1 / 1.2))
            a0.accept()
        else:
            super().wheelEvent(a0)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.zoom < 1)
        room = a0.rect()
        for x in range(room.left() // 12 * 12, room.right() + 1, 12):  # what is empty looks like a chess board
            for y in range(room.top() // 12 * 12, room.bottom() + 1, 12):
                paint.fillRect(x, y, 12, 12, QColor("#ffffff" if (x + y) // 12 % 2 else "#dfe4ee"))
        paint.scale(self.zoom, self.zoom)
        paint.drawImage(0, 0, self.image)
        if self.held is not None:
            paint.drawImage(self.part.topLeft(), self.held)
        if not self.part.isEmpty():
            for color, style in (("#ffffff", Qt.PenStyle.SolidLine), ("#101828", Qt.PenStyle.DashLine)):
                pen = QPen(QColor(color), 1.5, style)
                pen.setCosmetic(True)
                paint.setPen(pen)
                paint.drawRect(self.part)


class Paint(NebulaWindow):
    app_name, app_code = "Paint", "\ue790"

    def __init__(self, path: str = ""):
        super().__init__("Paint", (1180, 780), (820, 460))
        self.path, self.solid = "", False
        self.setAcceptDrops(True)
        for code, action, tip in (
            ("\ue710", self.new, "New (Ctrl+N)"),
            ("\ue8b7", self.open, "Open (Ctrl+O)"),
            ("\ue74e", self.save, "Save (Ctrl+S)"),
            ("\ue7a7", lambda: self.sheet.step(True), "Undo (Ctrl+Z)"),
            ("\ue7a6", lambda: self.sheet.step(False), "Do it again (Ctrl+Y)"),
        ):
            self.tools.addWidget(button(code, action, "tool", tip))
        self.tools.addSpacing(8)
        for text, action, tip in (("Crop", self.crop, "Keeps only what is selected"), ("Turn", self.turn, "A quarter to the right"), ("Mirror", self.mirror, "Left becomes right"), ("Size", self.resize_, "Width x height of the picture")):
            self.tools.addWidget(button(text, action, "", tip))
        self.sheet = Sheet(self)

        middle = QHBoxLayout()
        middle.setContentsMargins(12, 2, 12, 4)
        middle.setSpacing(10)
        side = QVBoxLayout()
        side.setSpacing(3)
        self.picks: dict[str, Any] = {}
        for name, title, key in TOOLS:
            made = button(title, lambda name=name: self.take(name), "nav", f"{title} ({key})")
            made.setFixedWidth(118)
            self.picks[name] = made
            side.addWidget(made)
        side.addSpacing(6)
        self.full = button("Filled shapes", self._full, "nav", "Boxes and circles are filled")
        self.full.setFixedWidth(118)
        side.addWidget(self.full)
        side.addStretch(1)
        middle.addLayout(side)
        self.area = QScrollArea()
        self.area.setWidget(self.sheet)
        self.area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        middle.addWidget(self.area, 1)
        self.body.addLayout(middle, 1)

        foot = QHBoxLayout()
        foot.setContentsMargins(14, 4, 14, 12)
        foot.setSpacing(6)
        self.now = button("", self.other, "", "Any other color")
        self.now.setFixedSize(38, 30)
        foot.addWidget(self.now)
        for color in COLORS:
            dot = button("", lambda color=color: self.use(color), "", color)
            dot.setFixedSize(24, 24)
            dot.setStyleSheet(f"QPushButton {{ background: {color}; border: 1px solid rgba(255,255,255,0.35); border-radius: 12px; padding: 0; }} QPushButton:hover {{ border: 2px solid {look.colors[0]}; }}")
            foot.addWidget(dot)
        from nebula_apps.settings import Slide

        foot.addSpacing(10)
        foot.addWidget(label("Size", "dim"))
        foot.addWidget(Slide(1, 40, " px", 4, self._wide, 110))
        foot.addStretch(1)
        self.said = label("", "dim")
        foot.addWidget(self.said)
        self.body.addLayout(foot)
        self.take("pen")
        self.use("#000000")
        self.say()
        if path:
            self.open_path(path)

    # ---- tools

    def _wide(self, value: int) -> None:
        self.sheet.wide = value

    def _full(self) -> None:
        self.solid = not self.solid
        mark(self.full, self.solid)

    def take(self, name: str) -> None:
        if name != "select":
            self.sheet.drop()
        self.sheet.tool = name
        self.sheet.setCursor(Qt.CursorShape.IBeamCursor if name == "text" else Qt.CursorShape.CrossCursor)
        for other, made in self.picks.items():
            mark(made, other == name)

    def use(self, color: str) -> None:
        self.sheet.color = QColor(color)
        self.now.setStyleSheet(f"background: {color}; border: 2px solid rgba(255,255,255,0.7); border-radius: 9px;")
        if self.sheet.tool in ("pick", "rubber"):
            self.take("pen")

    def other(self) -> None:
        box = QColorDialog(self.sheet.color, self)
        box.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog)
        box.setWindowTitle("Pick a color")
        box.setStyleSheet("QDialog { background: #0b1024; } QLabel { color: #eef4ff; }")
        if box.exec():
            self.use(box.selectedColor().name())

    def where(self, spot: QPoint) -> None:
        part = self.sheet.part
        self.said.setText(f"{part.width()} x {part.height()} selected" if not part.isEmpty() else f"{spot.x()}, {spot.y()}")

    def say(self) -> None:
        image = self.sheet.image
        self.said.setText(f"{image.width()} x {image.height()}   {round(self.sheet.zoom * 100)}%")
        self.rename((os.path.basename(self.path) or "Paint") + (" *" if self.sheet.dirty else ""))

    def set_zoom(self, zoom: float) -> None:
        self.sheet.zoom = 1.0 if 0.92 < zoom < 1.09 else min(12.0, max(0.1, zoom))
        self.sheet.fit()
        self.say()

    # ---- the whole picture

    def _put(self, image: QImage) -> None:
        self.sheet.drop()
        self.sheet.keep()
        self.sheet.image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        self.sheet.fit()
        self.say()

    def crop(self) -> None:
        part = self.sheet.part.intersected(self.sheet.image.rect())
        if part.isEmpty():
            self.take("select")
            toast(self, "Drag over the part you want to keep, then press Crop")
        else:
            self._put(self.sheet.image.copy(part))

    def turn(self) -> None:
        from PyQt6.QtGui import QTransform

        self._put(self.sheet.image.transformed(QTransform().rotate(90)))

    def mirror(self) -> None:
        self._put(self.sheet.image.flipped(Qt.Orientation.Horizontal) if hasattr(self.sheet.image, "flipped") else self.sheet.image.mirrored(True, False))

    def resize_(self) -> None:
        image = self.sheet.image

        def go(text: str, stretch: bool) -> None:
            import re

            sizes = [int(n) for n in re.findall(r"\d+", text)][:2]
            if len(sizes) != 2 or not all(1 <= n <= 12000 for n in sizes):
                toast(self, "Write it like 1920 x 1080")
                return
            if stretch:
                self._put(image.scaled(*sizes, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation))
                return
            made = QImage(*sizes, QImage.Format.Format_ARGB32_Premultiplied)
            made.fill(Qt.GlobalColor.white)
            paint = QPainter(made)
            paint.drawImage(0, 0, image)
            paint.end()
            self._put(made)

        Ask(self, "How big?", "Stretch makes the picture bigger or smaller. Paper only adds or cuts off at the right and the bottom.", [("Stretch", lambda t: go(t, True)), ("Paper", lambda t: go(t, False)), ("Cancel", None)], f"{image.width()} x {image.height()}")

    # ---- files

    def leave(self, then: Any) -> None:
        if self.sheet.dirty:
            Ask(self, "Save the picture?", "", [("Save", lambda: self.save() and then()), ("Don't save", then), ("Stay", None)])
        else:
            then()

    def _fresh(self, image: QImage, path: str) -> None:
        self.sheet.drop()
        self.sheet.image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        self.sheet.before.clear()
        self.sheet.undone.clear()
        self.sheet.dirty = False
        self.path = path
        room = self.area.viewport().size() if self.isVisible() else QSize(980, 620)  # type: ignore[union-attr]
        self.set_zoom(min(1.0, room.width() / image.width(), room.height() / image.height()))

    def new(self) -> None:
        def go() -> None:
            image = QImage(1100, 700, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.white)
            self._fresh(image, "")

        self.leave(go)

    def open(self) -> None:
        def go() -> None:
            path, _ = QFileDialog.getOpenFileName(self, "Open a picture", os.path.dirname(self.path) or win.known_folder("Pictures"), "Pictures (*.png *.jpg *.jpeg *.bmp *.webp *.gif)")
            if path:
                self.open_path(path)

        self.leave(go)

    def open_path(self, path: str) -> None:
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            toast(self, "This picture can't be opened")
        else:
            self._fresh(image, path)

    def go(self, path: str) -> None:
        self.leave(lambda: self.open_path(path))

    def save(self, other: bool = False) -> bool:
        path = self.path
        if other or not path or path.lower().endswith((".gif", ".webp")):
            start = os.path.splitext(path)[0] + ".png" if path else os.path.join(win.known_folder("Pictures"), "Drawing.png")
            path, _ = QFileDialog.getSaveFileName(self, "Save", start, "PNG (*.png);;JPEG (*.jpg);;Bitmap (*.bmp)")
            if not path:
                return False
            if not os.path.splitext(path)[1]:
                path += ".png"
        self.sheet.drop()
        if not self.sheet.image.save(path, quality=94 if path.lower().endswith((".jpg", ".jpeg")) else -1):
            toast(self, "It could not be saved there")
            return False
        self.path, self.sheet.dirty = path, False
        self.say()
        toast(self, "Saved")
        return True

    def closeEvent(self, a0: Any) -> None:
        if self.sheet.dirty and not getattr(self, "_sure", False):
            a0.ignore()

            def go() -> None:
                self._sure = True
                self.close()

            self.leave(go)
            return
        super().closeEvent(a0)

    def keep(self) -> None:
        """Before the program ends: nothing is lost, it only gets a name of its own."""
        if self.sheet.dirty:
            from datetime import datetime

            self.sheet.image.save(os.path.join(win.known_folder("Pictures"), datetime.now().strftime("Drawing %Y-%m-%d %H.%M.%S.png")))
        self._sure = True

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()

    def dropEvent(self, a0: Any) -> None:
        if path := a0.mimeData().urls()[0].toLocalFile():
            self.go(path)

    # ---- keys

    def copy(self) -> None:
        part = self.sheet.part
        QGuiApplication.clipboard().setImage(self.sheet.held or (self.sheet.image.copy(part) if not part.isEmpty() else self.sheet.image))  # type: ignore[union-attr]
        toast(self, "Copied")

    def paste(self) -> None:
        image = QGuiApplication.clipboard().image()  # type: ignore[union-attr]
        if image.isNull():
            toast(self, "Copy a picture first")
            return
        sheet = self.sheet
        self.take("select")
        sheet.drop()
        sheet.keep()
        if image.width() > sheet.image.width() or image.height() > sheet.image.height():
            made = QImage(sheet.image.size().expandedTo(image.size()), QImage.Format.Format_ARGB32_Premultiplied)
            made.fill(Qt.GlobalColor.white)
            paint = QPainter(made)
            paint.drawImage(0, 0, sheet.image)
            paint.end()
            sheet.image = made
            sheet.fit()
        sheet.held, sheet.part = image, QRect(QPoint(0, 0), image.size())
        self.say()

    def delete(self) -> None:
        sheet = self.sheet
        if sheet.held is not None:
            sheet.held, sheet.part = None, QRect()
        elif not sheet.part.isEmpty():
            sheet.keep()
            paint = QPainter(sheet.image)
            paint.fillRect(sheet.part, Qt.GlobalColor.white)
            paint.end()
            sheet.part = QRect()
        sheet.update()

    def keyPressEvent(self, a0: Any) -> None:
        key = a0.key()
        if a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            K = Qt.Key
            jobs = {K.Key_Z: lambda: self.sheet.step(True), K.Key_Y: lambda: self.sheet.step(False), K.Key_S: lambda: self.save(bool(a0.modifiers() & Qt.KeyboardModifier.ShiftModifier)), K.Key_O: self.open, K.Key_N: self.new, K.Key_C: self.copy, K.Key_V: self.paste, K.Key_0: lambda: self.set_zoom(1), K.Key_Plus: lambda: self.set_zoom(self.sheet.zoom * 1.2), K.Key_Minus: lambda: self.set_zoom(self.sheet.zoom / 1.2)}  # fmt: skip
            if key == K.Key_X:
                self.copy()
                self.delete()
            elif key == K.Key_A:
                self.take("select")
                self.sheet.part = self.sheet.image.rect()
                self.sheet.update()
            elif key in jobs:
                jobs[key]()
            return
        if key == Qt.Key.Key_Delete:
            self.delete()
        elif key == Qt.Key.Key_Escape:
            self.sheet.drop()
        else:
            for name, _, sign in TOOLS:
                if a0.text().upper() == sign:
                    self.take(name)
