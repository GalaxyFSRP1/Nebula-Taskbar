"""Puts all open windows next to each other: pick a picture, and they go there."""

import logging
from typing import Any

from PyQt6.QtCore import QEvent, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, look, paint_back

log = logging.getLogger("nebula")
# x, y, width and height of each place, as a share of the screen. The window you used last gets the first.
LAYOUTS: tuple[tuple[str, tuple[tuple[float, float, float, float], ...]], ...] = (
    ("Halves", ((0, 0, 0.5, 1), (0.5, 0, 0.5, 1))),
    ("Two thirds", ((0, 0, 0.66, 1), (0.66, 0, 0.34, 1))),
    ("Three", ((1 / 3, 0, 1 / 3, 1), (0, 0, 1 / 3, 1), (2 / 3, 0, 1 / 3, 1))),
    ("Big and two", ((0, 0, 0.6, 1), (0.6, 0, 0.4, 0.5), (0.6, 0.5, 0.4, 0.5))),
    ("Four", ((0, 0, 0.5, 0.5), (0.5, 0, 0.5, 0.5), (0, 0.5, 0.5, 0.5), (0.5, 0.5, 0.5, 0.5))),
    ("Big middle", ((0.22, 0, 0.56, 1), (0, 0, 0.22, 1), (0.78, 0, 0.22, 1))),
    ("Big and three", ((0, 0, 0.66, 1), (0.66, 0, 0.34, 1 / 3), (0.66, 1 / 3, 0.34, 1 / 3), (0.66, 2 / 3, 0.34, 1 / 3))),
    ("As many as there are", ()),
)
_before: list[tuple[int, tuple[int, int, int, int], bool]] = []


def grid(many: int) -> list[tuple[float, float, float, float]]:
    """Every window gets a place of its own, and the last row is always full."""
    many = max(1, many)
    rows = max(1, round((many * 0.6) ** 0.5))
    made, left = [], many
    for row in range(rows):
        here = -(-left // (rows - row))
        made += [(i / here, row / rows, 1 / here, 1 / rows) for i in range(here)]
        left -= here
    return made


def gap() -> int:
    return int(win.reg_get(win.OWN_KEY, "LayoutGap", 8) or 0)


def _screen() -> Any:
    return QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()


def _windows(screen: Any) -> list[tuple[int, tuple[int, int, int, int]]]:
    """Those on this screen that can change their size, the last used one first."""
    room, much = screen.geometry(), screen.devicePixelRatio()
    if win.LINUX:
        much = 1 if win.places_like_qt() else much
    whole = QRect(room.x(), room.y(), round(room.width() * much), round(room.height() * much))
    found = []
    for window in win.app_windows():
        if getattr(window, "small", False) or not win.can_place(window.hwnd):
            continue
        box = win.window_box(window.hwnd)
        if box and whole.contains(QRect(*box).center()):
            found.append((window.hwnd, box))
    return found


def arrange(index: int, screen: Any = None) -> int:
    """How many windows it moved."""
    screen = screen or _screen()
    windows = _windows(screen)
    if not windows:
        return 0
    places = list(LAYOUTS[index][1]) or grid(len(windows))
    _before[:] = [(hwnd, box, win.is_big(hwnd)) for hwnd, box in windows]
    room, between = win.free_room(screen), gap()
    spots: list[tuple[int, QRect]] = []
    for i, (hwnd, _) in enumerate(windows):
        x, y, wide, high = places[min(i, len(places) - 1)]  # more windows than places: they lie on top of each other in the last
        left, top = round(room.width() * x), round(room.height() * y)
        right, bottom = round(room.width() * (x + wide)), round(room.height() * (y + high))
        half = between // 2
        spot = QRect(room.x() + left + (between if x < 0.001 else half), room.y() + top + (between if y < 0.001 else half), 0, 0)
        spot.setRight(room.x() + right - 1 - (between if x + wide > 0.999 else half))
        spot.setBottom(room.y() + bottom - 1 - (between if y + high > 0.999 else half))
        spots.append((hwnd, spot))
    _put(spots)
    if not win.LINUX:
        # A window that was maximized, or comes from a screen with another scale, only knows its real edges now
        QTimer.singleShot(260, lambda: _put([one for one in spots if win.is_window(one[0]) and win.can_place(one[0])]))
    return len(windows)


def _put(spots: list[tuple[int, QRect]]) -> None:
    for hwnd, spot in spots:
        try:
            win.place_window(hwnd, spot)
        except Exception:
            log.warning("A window could not be moved", exc_info=True)


def back() -> int:
    """Where they were before."""
    now, count = list(_before), 0
    _before.clear()
    for hwnd, box, big in now:
        if win.is_window(hwnd):
            win.put_back(hwnd, box, big)
            count += 1
    return count


class Picker(QWidget):
    """The layouts as pictures. Click one, or press its number."""

    now: "Picker | None" = None
    WIDE, HIGH, ROW = 148, 104, 4

    def __init__(self) -> None:
        super().__init__(None, win.TOOL | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        Picker.now = self
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Window layouts")
        self.setMouseTracking(True)
        self.screen_ = _screen()
        self.at = 0
        rows = -(-len(LAYOUTS) // self.ROW)
        self.setFixedSize(self.ROW * (self.WIDE + 10) + 30, rows * (self.HIGH + 34) + 84)
        room = self.screen_.geometry()
        self.move(room.center().x() - self.width() // 2, room.center().y() - self.height() // 2)
        try:
            self.many = len(_windows(self.screen_))
        except Exception:
            log.warning("No windows for the layouts", exc_info=True)
            self.many = 0

    def come(self) -> None:
        self.show()
        self.activateWindow()
        self.setFocus()
        win.above_all(int(self.winId()))
        win.to_front(int(self.winId()))

    def _room(self, i: int) -> QRectF:
        return QRectF(20 + i % self.ROW * (self.WIDE + 10), 50 + i // self.ROW * (self.HIGH + 34), self.WIDE, self.HIGH)

    def _words(self, paint: QPainter, room: QRectF, text: str, size: int, color: str = TEXT, bold: bool = False, at: Any = Qt.AlignmentFlag.AlignCenter) -> None:
        font = QFont("Nebula UI")
        font.setPixelSize(size)
        font.setBold(bold)
        paint.setFont(font)
        paint.setPen(QColor(color))
        paint.drawText(room, at, text)

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, 0.94, 14)
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        left = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        self._words(paint, QRectF(20, 12, 400, 28), "Put your windows", 17, bold=True, at=left)
        self._words(paint, QRectF(self.width() - 260, 12, 240, 28), f"{self.many} windows here" if self.many != 1 else "One window here", 12, SOFT, at=Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
        for i, (name, places) in enumerate(LAYOUTS):
            room, on = self._room(i), i == self.at
            paint.setPen(QPen(QColor(look.colors[0]) if on else QColor(255, 255, 255, 40), 2 if on else 1))
            paint.setBrush(QColor(255, 255, 255, 16 if on else 7))
            paint.drawRoundedRect(room, 9, 9)
            inside = room.adjusted(7, 7, -7, -7)
            for n, (x, y, wide, high) in enumerate(places or grid(max(2, self.many))):
                spot = QRectF(inside.x() + x * inside.width() + 2, inside.y() + y * inside.height() + 2, wide * inside.width() - 4, high * inside.height() - 4)
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(look.gradient(inside.left(), inside.top(), inside.right(), inside.bottom(), 235 if on else 120) if n < max(1, self.many) else QColor(255, 255, 255, 20))
                paint.drawRoundedRect(spot, 4, 4)
            self._words(paint, QRectF(room.x() - 4, room.bottom() + 5, room.width() + 8, 20), f"{i + 1}   {name}", 12, TEXT if on else SOFT, on)
        self._words(paint, QRectF(20, self.height() - 32, self.width() - 40, 22), "Click one, or press its number." + ("   0 puts them back where they were." if _before else ""), 12, SOFT, at=left)

    def _at(self, spot: Any) -> int:
        return next((i for i in range(len(LAYOUTS)) if self._room(i).adjusted(0, 0, 0, 28).contains(spot)), -1)

    def mouseMoveEvent(self, a0: Any) -> None:
        if (at := self._at(a0.position())) >= 0 and at != self.at:
            self.at = at
            self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        if (at := self._at(a0.position())) >= 0:
            self.pick(at)

    def pick(self, index: int) -> None:
        self.close()
        if not arrange(index, self.screen_):
            from nebula_apps import hub

            hub.card.emit("No windows to move", "Those that are minimized or can't change their size stay where they are.")

    def keyPressEvent(self, a0: Any) -> None:
        key = a0.key()
        moves = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: -self.ROW, Qt.Key.Key_Down: self.ROW}
        if key == Qt.Key.Key_Escape:
            self.close()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.pick(self.at)
        elif key in moves:
            self.at = (self.at + moves[key]) % len(LAYOUTS)
            self.update()
        elif key == Qt.Key.Key_0:
            self.close()
            back()
        elif Qt.Key.Key_1 <= key < Qt.Key.Key_1 + len(LAYOUTS):
            self.pick(key - Qt.Key.Key_1)

    def event(self, a0: Any) -> bool:
        if a0.type() == QEvent.Type.WindowDeactivate:
            self.close()
        return super().event(a0)

    def closeEvent(self, a0: Any) -> None:
        Picker.now = None
        super().closeEvent(a0)


def rows() -> list[Any]:
    from nebula_apps.pages import Row, _open

    return [
        Row("Window layouts", "Ctrl+Alt+Shift+K. Puts all open windows next to each other: halves, thirds, four and more.", "button", set=lambda: _open("layouts"), more="Open", words="snap tile windows layout split arrange side by side fancyzones"),
        Row("Room between them", "", "choice", gap, lambda v: win.reg_set(win.OWN_KEY, "LayoutGap", int(v)), [("None", 0), ("A little", 8), ("More", 16)], "window layouts gap snap"),
    ]


def toggle() -> None:
    if Picker.now is not None:
        Picker.now.close()
    elif win.LINUX and not win.can_arrange():
        from nebula_apps import hub

        hub.card.emit("Not on this desktop", "It puts its windows in place by itself, or does not let programs do it.")
    else:
        Picker().come()
