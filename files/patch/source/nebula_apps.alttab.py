"""The Alt+Tab menu. The helper sees the keys and sends them here, see KEYS in __init__ of the hub."""

import ctypes
import logging
from typing import Any

from PyQt6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QFont, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QWidget

from nebula_apps import win
from nebula_apps.look import look, paint_back

log = logging.getLogger("nebula")
ICON, HEAD, PAD, GAP = 24, 40, 10, 14


class AltTab(QWidget):
    def __init__(self) -> None:
        super().__init__(
            None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setWindowTitle("NebulaMapper Alt+Tab")
        self.items: list[Any] = []
        self.boxes: list[QRect] = []
        self.icons: dict[int, Any] = {}
        self.thumbs: dict[int, Any] = {}
        self.at = 0
        self.columns = 1
        self._mouse = QPoint()
        self._watch = QTimer(self)
        self._watch.setInterval(80)
        self._watch.timeout.connect(self._check_alt)
        self._connected = False

    # ---- keys, sent by the helper

    def step(self, by: int, stay: bool = False, same: bool = False) -> None:
        """Opens the menu, or goes to the next window when it is open. stay keeps it open without holding Alt.
        same: to the next window of the same program."""
        if not self.isVisible():
            if not self._open(by, stay):
                return
        elif self.items:
            program = getattr(self.items[self.at], "process_path", None)
            for _ in self.items:
                self.at = (self.at + by) % len(self.items)
                if not same or (program and getattr(self.items[self.at], "process_path", None) == program):
                    break
        self.update()

    def row(self, by: int) -> None:
        if self.isVisible() and self.items:
            spot = self.at + by * self.columns
            if by > 0 and spot >= len(self.items):
                spot = len(self.items) - 1 if self.at // self.columns < (len(self.items) - 1) // self.columns else self.at % self.columns
            elif spot < 0:
                spot = min(len(self.items) - 1, (len(self.items) - 1) // self.columns * self.columns + self.at)
            self.at = spot
            self.update()

    def pick(self, index: int | None = None) -> None:
        if not self.isVisible():
            return
        if index is not None and index >= len(self.items):
            return
        chosen = self.items[self.at if index is None else index] if self.items else None
        self.cancel()
        if chosen and win.user32.IsWindow(chosen.hwnd):
            win.to_front(chosen.hwnd)

    def cancel(self) -> None:
        self._watch.stop()
        self._drop_thumbs()
        self.hide()

    def close_chosen(self) -> None:
        if self.isVisible() and self.items:
            self._close(self.at)

    # ---- building

    def _open(self, by: int, stay: bool) -> bool:
        here = win.active_window()
        try:
            self.items = win.app_windows(win.reg_get(win.OWN_KEY, "AltTabAll", 1) != 0)
        except Exception:
            log.warning("Could not list the windows", exc_info=True)
            return False
        if not self.items:
            return False
        front = next((i for i, item in enumerate(self.items) if item.hwnd == here), -1)
        if front > 0:
            self.items.insert(0, self.items.pop(front))
        self.at = 0 if front < 0 and by > 0 else by % len(self.items)
        self._arrange()
        self._mouse = QCursor.pos()
        self.show()
        self.raise_()
        win.glass(int(self.winId()))
        win.above_all(int(self.winId()))
        self._load_icons()
        self._draw_thumbs()
        if not stay:
            self._watch.start()
        return True

    def _arrange(self) -> None:
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        room = screen.geometry() if screen else QRect(0, 0, 1920, 1080)
        count = len(self.items)
        width = 300
        while width > 90:
            self.columns = max(1, min(count, int((room.width() * 0.88 - 2 * GAP) // (width + GAP)), 6 if count <= 18 else 9 if width > 160 else 14))
            rows = -(-count // self.columns)
            height = HEAD + round(width * 0.58) + PAD
            if rows * (height + GAP) + GAP < room.height() * 0.84:
                break
            width -= 15
        rows = -(-count // self.columns)
        height = HEAD + round(width * 0.58) + PAD
        self.boxes = []
        for index in range(count):
            line, spot = divmod(index, self.columns)
            left = count - line * self.columns
            shift = (self.columns - left) * (width + GAP) // 2 if left < self.columns else 0  # the last row sits in the middle
            self.boxes.append(QRect(GAP + shift + spot * (width + GAP), GAP + line * (height + GAP), width, height))
        size = (GAP + self.columns * (width + GAP), GAP + rows * (height + GAP))
        self.setGeometry(room.x() + (room.width() - size[0]) // 2, room.y() + (room.height() - size[1]) // 2, *size)

    def _load_icons(self) -> None:
        for item in self.items:
            try:
                self.icons[item.hwnd] = win.app_icon(item.hwnd, ICON, self.devicePixelRatioF())
            except Exception:
                log.debug("No icon", exc_info=True)
        if not self._connected:
            self._connected = True
            win.when_icons_change(self._icons_came)

    def _icons_came(self) -> None:
        if self.isVisible():
            self._load_icons()
            self.update()

    def _picture_room(self, box: QRect) -> QRect:
        return box.adjusted(PAD, HEAD, -PAD, -PAD)

    def _draw_thumbs(self) -> None:
        """Live pictures of the windows, drawn by Windows itself."""
        for item, box in zip(self.items, self.boxes):
            if win.user32.IsIconic(item.hwnd):
                continue
            thumb = self.thumbs.get(item.hwnd) or win.make_thumb(int(self.winId()), item.hwnd)
            if thumb:
                self.thumbs[item.hwnd] = thumb
                win.place_thumb(thumb, self._picture_room(box), self.devicePixelRatioF())

    def _drop_thumbs(self) -> None:
        for thumb in self.thumbs.values():
            win.drop_thumb(thumb)
        self.thumbs.clear()

    def _check_alt(self) -> None:
        """If the helper missed the moment Alt was let go, for example on the lock screen, this still sees it."""
        if not win.user32.GetAsyncKeyState(0x12) & 0x8000:
            self.pick()

    # ---- mouse

    def _box_at(self, spot: QPoint) -> int:
        return next((i for i, box in enumerate(self.boxes) if box.contains(spot)), -1)

    def _cross(self, box: QRect) -> QRect:
        return QRect(box.right() - 32, box.top() + 8, 24, 24)

    def _close(self, index: int) -> None:
        gone = self.items.pop(index)
        win.close_window(gone.hwnd)
        self._drop_thumbs()
        if not self.items:
            self.cancel()
            return
        self.at = min(self.at, len(self.items) - 1)
        self._arrange()
        self._draw_thumbs()
        self.update()

    def mouseMoveEvent(self, a0: Any) -> None:
        # The mouse only counts once it really moves, not when the menu opens underneath it
        if (a0.globalPosition().toPoint() - self._mouse).manhattanLength() < 4:
            return
        index = self._box_at(a0.position().toPoint())
        if index >= 0:
            self.at = index
        self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        index = self._box_at(a0.position().toPoint())
        if index < 0:
            return
        if a0.button() == Qt.MouseButton.MiddleButton or self._cross(self.boxes[index]).contains(a0.position().toPoint()):
            self._close(index)
        elif a0.button() == Qt.MouseButton.LeftButton:
            self.pick(index)

    def wheelEvent(self, a0: Any) -> None:
        self.step(-1 if a0.angleDelta().y() > 0 else 1)

    # ---- drawing

    @staticmethod
    def _note(item: Any) -> str:
        if getattr(item, "stuck", False):
            return "Not responding"
        if number := getattr(item, "desktop", 0):
            return f"Desktop {number}"
        return "Minimized" if getattr(item, "small", False) else ""

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, look.popups, 14, "panel-wide.png")
        paint = QPainter(self)
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        font = paint.font()
        font.setFamilies(["Nebula UI", "Segoe UI"])
        font.setPixelSize(13)
        font.setBold(True)
        for index, (item, box) in enumerate(zip(self.items, self.boxes)):
            chosen = index == self.at
            room = QRectF(box)
            paint.setPen(Qt.PenStyle.NoPen)
            if chosen:
                paint.setBrush(look.gradient(room.left(), room.top(), room.right(), room.bottom(), 120))
            else:
                paint.setBrush(QColor(4, 7, 20, 120))
            paint.drawRoundedRect(room, 10, 10)
            if chosen:
                paint.setBrush(Qt.BrushStyle.NoBrush)
                paint.setPen(QPen(look.gradient(room.left(), room.top(), room.right(), room.bottom()), 2.4))
                paint.drawRoundedRect(room.adjusted(1, 1, -1, -1), 10, 10)
            icon = self.icons.get(item.hwnd)
            if icon is not None and not icon.isNull():
                paint.drawPixmap(QRect(box.left() + PAD, box.top() + 8, ICON, ICON), icon)
            paint.setFont(font)
            paint.setPen(QColor("#ffffff"))
            text_room = QRect(box.left() + PAD + ICON + 8, box.top() + 6, box.width() - PAD * 2 - ICON - 8 - (26 if chosen else 14 if index < 9 else 0), 28)
            if note := self._note(item):
                tiny = QFont(font)
                tiny.setPixelSize(11)
                wide = QFontMetrics(tiny).horizontalAdvance(note) + 14
                if text_room.width() - wide > 60:
                    pill = QRect(text_room.right() - wide, text_room.top() + 5, wide, 18)
                    paint.setFont(tiny)
                    paint.setPen(Qt.PenStyle.NoPen)
                    paint.setBrush(QColor(255, 42, 85, 190) if getattr(item, "stuck", False) else QColor(150, 180, 255, 60))
                    paint.drawRoundedRect(QRectF(pill), 9, 9)
                    paint.setPen(QColor("#ffffff"))
                    paint.drawText(pill, Qt.AlignmentFlag.AlignCenter, note)
                    paint.setFont(font)
                    text_room.setRight(pill.left() - 6)
            title = QFontMetrics(font).elidedText(item.title or "Window", Qt.TextElideMode.ElideRight, text_room.width())
            paint.drawText(text_room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, title)
            if index < 9 and not chosen:
                # The key that goes straight to this window
                few = QFont(font)
                few.setPixelSize(11)
                paint.setFont(few)
                paint.setPen(QColor(190, 205, 245, 150))
                paint.drawText(self._cross(box), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(index + 1))
            if chosen:
                paint.setPen(QColor("#ffffff"))
                small = paint.font()
                small.setFamilies(["Nebula UI", "Segoe Fluent Icons"])
                small.setPixelSize(12)
                small.setBold(False)
                paint.setFont(small)
                paint.drawText(self._cross(box), Qt.AlignmentFlag.AlignCenter, "\ue8bb")
            if item.hwnd not in self.thumbs:
                # Minimized windows have no picture, so their icon stands in for it
                inside = self._picture_room(box)
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(QColor(150, 180, 255, 22))
                paint.drawRoundedRect(QRectF(inside), 7, 7)
                if icon is not None and not icon.isNull():
                    paint.drawPixmap(QRect(inside.center().x() - 20, inside.center().y() - 20, 40, 40), icon)
        paint.end()
