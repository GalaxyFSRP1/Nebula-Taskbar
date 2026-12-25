"""NebulaMapper: when something bright is behind the bar, each island gets as much dark behind it as its text needs."""

import logging
import os
import sys
import threading
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QPoint, QRectF, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QFrame, QWidget

ISLANDS = {"launcher-island", "windows-desktops", "stats-island", "taskbar-widget", "media-island", "tools-island", "tray-island"}
AIM, GLASS, MOST = 0.25, 0.15, 0.93  # how bright it may be behind white text, what the glass does already, the darkest we go


def needed(light: float) -> float:
    """How much dark goes behind an island that has this behind it. 0 is black, 1 is a white window."""
    if light * (1 - GLASS) <= AIM:
        return 0.0
    return min(MOST, 1 - AIM / (light * (1 - GLASS)))


def bright(pixels: bytes | memoryview, wide: int, start: int, end: int) -> float:
    """Of a part of some rows of BGRX pixels. A bright corner counts, a single white dot does not."""
    rows = len(pixels) // (wide * 4)
    start, end = max(0, start), min(wide, end)
    if not rows or end <= start:
        return 0.0
    step = max(1, (end - start) // 60)
    found = sorted((pixels[i + 2] * 0.299 + pixels[i + 1] * 0.587 + pixels[i] * 0.114) / 255 for row in range(rows) for i in range((row * wide + start) * 4, (row * wide + end) * 4, step * 4))
    return found[int(len(found) * 0.8)]


def strip(x: int, y: int, wide: int, tall: int = 1) -> bytes:
    """Pixels of the screen as they are now, in real pixels. Only on Windows, and in any thread."""
    import ctypes
    from ctypes import wintypes

    user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    for part, answer, asks in (
        (user.GetDC, wintypes.HDC, [wintypes.HWND]),
        (user.ReleaseDC, ctypes.c_int, [wintypes.HWND, wintypes.HDC]),
        (gdi.CreateCompatibleDC, wintypes.HDC, [wintypes.HDC]),
        (gdi.CreateDIBSection, wintypes.HBITMAP, [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]),
        (gdi.SelectObject, wintypes.HGDIOBJ, [wintypes.HDC, wintypes.HGDIOBJ]),
        (gdi.BitBlt, wintypes.BOOL, [wintypes.HDC, *[ctypes.c_int] * 4, wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]),
        (gdi.DeleteObject, wintypes.BOOL, [wintypes.HGDIOBJ]),
        (gdi.DeleteDC, wintypes.BOOL, [wintypes.HDC]),
    ):
        part.restype, part.argtypes = answer, asks
    if wide <= 0 or tall <= 0:
        return b""
    head = (ctypes.c_byte * 40)()
    ctypes.memmove(head, b"".join(n.to_bytes(size, "little", signed=True) for n, size in ((40, 4), (wide, 4), (-tall, 4), (1, 2), (32, 2), (0, 4), (0, 4), (0, 4), (0, 4), (0, 4), (0, 4))), 40)
    screen = user.GetDC(None)
    memory = gdi.CreateCompatibleDC(screen)
    bits = ctypes.c_void_p()
    picture = gdi.CreateDIBSection(memory, head, 0, ctypes.byref(bits), None, 0)
    try:
        if not picture or not bits.value:
            return b""
        old = gdi.SelectObject(memory, picture)
        good = gdi.BitBlt(memory, 0, 0, wide, tall, screen, x, y, 0x00CC0020)
        gdi.GdiFlush()
        data = ctypes.string_at(bits, wide * tall * 4) if good else b""
        gdi.SelectObject(memory, old)
        return data
    finally:
        if picture:
            gdi.DeleteObject(picture)
        gdi.DeleteDC(memory)
        user.ReleaseDC(None, screen)


class Shade(QWidget):
    """Lies under the islands and above the glass of the bar. It draws nothing while the bar can be read anyway."""

    seen = pyqtSignal(object)

    def __init__(self, bar: QWidget, under: QWidget, look: Callable[[list[tuple[int, int]]], list[float] | None] | None = None, quiet: Callable[[], bool] = lambda: False):
        super().__init__(under)
        self.bar, self.look_, self.quiet = bar, look, quiet
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.want: list[float] = []
        self.have: list[float] = []
        self.busy, self.same = False, 0
        self.seen.connect(self._seen)
        self.timer = QTimer(self)
        self.timer.setInterval(600)
        self.timer.timeout.connect(self.check)
        self.timer.start()
        self.step = QTimer(self)
        self.step.setInterval(25)
        self.step.timeout.connect(self._fade)
        self.lower()
        self.show()
        QTimer.singleShot(0, self._settle)

    def _settle(self) -> None:
        """Keep the shade under the islands and let the mouse through.
        Qt gives a child that paints itself its own window on Windows, and show() puts it over
        its neighbours; the Qt click-through attribute alone does not cross native windows."""
        try:
            self.lower()
            if sys.platform == "win32":
                import ctypes
                from ctypes import wintypes

                user = ctypes.windll.user32
                user.GetWindowLongPtrW.restype = ctypes.c_ssize_t
                user.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
                user.SetWindowLongPtrW.restype = ctypes.c_ssize_t
                user.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
                user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
                user.SetWindowPos.restype = wintypes.BOOL
                hwnd = int(self.winId())
                style = user.GetWindowLongPtrW(hwnd, -20)
                user.SetWindowLongPtrW(hwnd, -20, style | 0x20 | 0x08000000)  # WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
                user.SetWindowPos(hwnd, wintypes.HWND(1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # bottom, keep size/place, no activate
        except Exception:
            logging.debug("The shade could not be kept out of the way", exc_info=True)

    def showEvent(self, a0: Any) -> None:
        super().showEvent(a0)
        QTimer.singleShot(0, self._settle)

    def islands(self) -> list[QWidget]:
        under = self.parentWidget()
        found = [w for w in under.findChildren(QFrame) if ISLANDS & set(str(w.property("class") or "").split()) and w.isVisible() and w.width() > 4]  # type: ignore[union-attr]
        # One inside another, like the apps in their own frame, only counts once
        return [w for w in found if not any(other is not w and other.isAncestorOf(w) for other in found)]

    def rooms(self) -> list[QRectF]:
        under = self.parentWidget()
        return [QRectF(QPoint(w.mapTo(under, QPoint(0, 0))).toPointF(), w.size().toSizeF()) for w in self.islands()]

    def check(self) -> None:
        try:
            if self.busy or not self.bar.isVisible() or self.quiet():
                return
            under = self.parentWidget()
            if self.geometry() != under.rect():  # type: ignore[union-attr]
                self.setGeometry(under.rect())  # type: ignore[union-attr]
            spans = [(int(r.left()), int(r.right())) for r in self.rooms()]
            if not spans:
                return
            if self.look_:
                if (found := self.look_(spans)) is not None:
                    self._seen(found)
                return
            import ctypes
            from ctypes import wintypes

            room = wintypes.RECT()
            if not ctypes.windll.user32.GetWindowRect(wintypes.HWND(int(self.bar.winId())), ctypes.byref(room)):
                return
            much = (room.right - room.left) / max(1, self.bar.width())
            self.busy = True

            def work() -> None:
                found = None
                try:
                    wide = room.right - room.left
                    # The clear line above the islands, and the one under them
                    rows = [strip(room.left, y, wide) for y in (room.top + 1, room.bottom - max(2, round(3 * much)))]
                    found = [max(bright(row, wide, round(a * much), round(b * much)) for row in rows if row) for a, b in spans] if any(rows) else None
                except Exception:
                    logging.debug("What is behind the bar can't be seen", exc_info=True)
                try:
                    self.seen.emit(found)
                except RuntimeError:
                    pass

            threading.Thread(target=work, daemon=True).start()
        except Exception:
            self.busy = False
            logging.debug("The bar could not look behind itself", exc_info=True)

    def _seen(self, found: list[float] | None) -> None:
        self.busy = False
        if found is None:
            return
        new = [needed(light) for light in found]
        if len(new) != len(self.want):
            self.have = (self.have + [0.0] * len(new))[: len(new)]
        elif all(abs(a - b) < 0.05 for a, b in zip(new, self.want)):
            self.same += 1
            if self.same == 8:
                self.timer.setInterval(1500)  # nothing moves there, so looking less often is enough
            return
        self.same = 0
        self.timer.setInterval(600)
        self.want = new
        self.step.start()

    def _fade(self) -> None:
        self.have = [h + (w - h) * 0.28 if abs(w - h) > 0.01 else w for h, w in zip(self.have, self.want)]
        if self.have == self.want:
            self.step.stop()
        self.update()

    def paintEvent(self, a0: Any) -> None:
        if not any(self.have):
            return
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(Qt.PenStyle.NoPen)
        for room, dark in zip(self.rooms(), self.have):
            if dark > 0:
                paint.setBrush(QColor(6, 9, 24, round(255 * dark)))
                paint.drawRoundedRect(room, 13, 13)


def watch(widget: QWidget) -> None:
    """For the bar of Windows, one for each screen."""
    from core.utils import nebula_windows

    bar = widget.window()
    under = getattr(bar, "bar_frame", None)
    if sys.platform == "win32" and under is not None and not hasattr(bar, "_nebula_shade") and not os.environ.get("NEBULA_NO_SHADE"):
        fit = getattr(bar, "_nebula_fit", None)
        bar._nebula_shade = Shade(bar, under, quiet=lambda: bool(nebula_windows.covered.get(id(fit))))  # type: ignore[attr-defined]
