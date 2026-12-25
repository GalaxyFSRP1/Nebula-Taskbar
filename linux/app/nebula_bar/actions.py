"""What a shortcut can do by itself: put windows in place, copy a color, keep awake, dim everything else."""

import logging
import subprocess
import threading
from typing import Any

from PyQt6.QtCore import QObject, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPainterPath, QPen, QRegion
from PyQt6.QtWidgets import QApplication, QWidget

from nebula_apps import win
from nebula_apps.look import art, look, read_json, write_json
from nebula_bar.desk import clear, Window, desk, far, near
from nebula_bar.idle import keep_awake, x11_awake

log = logging.getLogger("nebula")


def say(title: str, text: str = "") -> None:
    from nebula_apps import hub

    hub.card.emit(title, text)


def _screen_of(window: Window | None) -> Any:
    if window and (screen := QGuiApplication.screenAt(near(window.box).center())):
        return screen
    return QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()


def room_of(window: Window | None) -> QRect:
    """The part of its screen that no bar covers."""
    screen = _screen_of(window)
    room = QRect(screen.availableGeometry())
    from nebula_bar import bar

    if bar.high and room.bottom() >= screen.geometry().bottom() - 2:
        room.setBottom(screen.geometry().bottom() - bar.high)
    return room


def _front() -> Window | None:
    window = desk().front()
    if not window:
        say("No window", "Click one first.")
    return window


def _third(which: int) -> None:
    if window := _front():
        room = room_of(window)
        wide = room.width() // 3
        desk().place(window.hwnd, far(QRect(room.x() + wide * which, room.y(), wide if which < 2 else room.width() - 2 * wide, room.height())))


def _center() -> None:
    if window := _front():
        room, now = room_of(window), near(window.box)
        w, h = min(now.width(), room.width()), min(now.height(), room.height())
        desk().place(window.hwnd, far(QRect(room.x() + (room.width() - w) // 2, room.y() + (room.height() - h) // 2, w, h)))


_before: dict[int, tuple[tuple[int, int, int, int], bool]] = {}


def _mini() -> None:
    if not (window := _front()):
        return
    if window.hwnd in _before:
        box, above = _before.pop(window.hwnd)
        desk().set_above(window.hwnd, above)
        desk().place(window.hwnd, box)
        return
    room = room_of(window)
    _before[window.hwnd] = (window.box, window.above)
    wide = max(360, room.width() // 4)
    high = round(wide * 0.6)
    desk().place(window.hwnd, far(QRect(room.right() - wide - 16, room.bottom() - high - 16, wide, high)))
    desk().set_above(window.hwnd, True)


_shares: dict[int, float] = {}


def _see_through() -> None:
    if window := _front():
        steps = [1.0, 0.85, 0.7, 0.5]
        now = _shares.get(window.hwnd, 1.0)
        new = steps[(steps.index(now) + 1) % len(steps)] if now in steps else 1.0
        _shares[window.hwnd] = new
        desk().fade(window.hwnd, new)
        say("Solid again" if new == 1 else f"{round(100 - new * 100)}% see-through", "" if new == 1 else "Press again for more.")


def _top() -> None:
    if window := _front():
        on = not window.above
        desk().set_above(window.hwnd, on)
        say("It stays on top" if on else "Not on top anymore", window.title[:60])


def _save() -> None:
    rows = [{"kind": w.kind, "title": w.title, "box": list(w.box), "desktop": w.desktop} for w in desk().windows if not w.small]
    write_json(art("places.json"), rows)
    say("Remembered", f"{len(rows)} window" + ("s" if len(rows) != 1 else ""))


def _restore() -> None:
    rows = read_json(art("places.json"), [])
    if not rows:
        say("Nothing remembered yet", "Ctrl+Alt+Q does that.")
        return
    left, moved = list(desk().windows), 0
    for same in (True, False):  # first those with the same title, then those of the same program
        for row in list(rows):
            window = next((w for w in left if w.kind == row.get("kind") and (not same or w.title == row.get("title"))), None)
            if window:
                desk().place(window.hwnd, tuple(row["box"]))
                left.remove(window)
                rows.remove(row)
                moved += 1
    say("They are back", f"{moved} window" + ("s" if moved != 1 else ""))


def _color() -> None:
    screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
    picture = win.grab(screen).toImage()
    much = picture.width() / max(1, screen.geometry().width())  # type: ignore[union-attr]
    here = QCursor.pos() - screen.geometry().topLeft()  # type: ignore[union-attr]
    color = picture.pixelColor(min(picture.width() - 1, round(here.x() * much)), min(picture.height() - 1, round(here.y() * much)))
    if board := QApplication.clipboard():
        board.setText(color.name().upper())
    say(color.name().upper(), "The color under the mouse is copied.")


def _plain() -> None:
    board = QApplication.clipboard()
    text = board.text() if board else ""
    if not board or not text:
        say("No text to paste")
        return
    board.setText(text)
    _paste_soon()


def _paste_soon(tries: int = 40) -> None:
    """Not before you let go of the keys, or it would be Ctrl+Alt+V."""
    if tries and win.held():
        QTimer.singleShot(40, lambda: _paste_soon(tries - 1))
    else:
        QTimer.singleShot(40, lambda: win.tap(0x11, 0x56))


def _type(text: str) -> None:
    """Through the clipboard, so that every letter of every language works. What you copied comes back after it."""
    board = QApplication.clipboard()
    if not board:
        return
    old = board.text()
    board.setText(text)
    _paste_soon()
    if old:
        QTimer.singleShot(2600, lambda: board.setText(old) if board.text() == text else None)


def awake() -> None:
    """Follows the switch in the settings."""
    on = bool(win.reg_get(win.OWN_KEY, "Awake", 0))
    keep_awake(on)
    if on:
        x11_awake()


def do(what: str) -> None:
    """A line of shortcuts.txt."""
    from nebula_apps import hub

    name, _, rest = what.partition(" ")
    name = name.lower()
    if name == "@type":
        _type(rest)
    elif name == "@glow":
        on = 0 if win.reg_get(win.OWN_KEY, "Glow", 0) else 1
        win.reg_set(win.OWN_KEY, "Glow", on)
        overlays().look()
        say("Glowing borders are on" if on else "Glowing borders are off")
    elif name == "@awake":
        hub.do("awake")
    elif name == "@update":
        win.start_updater("check")
        say("Looking for a new version...")
    elif name == "@alt-tab":
        hub.switcher().step(1, stay=True)
    elif name == "@spotlight":
        overlays().flip_dark()
    elif name.startswith("@"):
        {"@color": _color, "@plain": _plain, "@center": _center, "@left-third": lambda: _third(0), "@middle-third": lambda: _third(1), "@right-third": lambda: _third(2), "@see-through": _see_through, "@save-windows": _save, "@restore-windows": _restore, "@top": _top, "@mini": _mini}.get(name, lambda: log.warning("Nobody knows %s", name))()
    elif name.startswith("nebula:"):
        hub.open_app(what[7:].strip())  # your own shortcut may do everything
    else:
        import re

        found = re.match(r'"([^"]+)"\s*(.*)', what)
        win.open_it(found[1] if found else what, found[2] if found else "")


# ------------------------------------------------ over the screen: the glowing edge, and the dark around a window


class _Over(QWidget):
    """A window that clicks go through."""

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.BypassWindowManagerHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


class Glow(_Over):
    WIDE = 9

    def around(self, box: QRect) -> None:
        w = self.WIDE
        room = box.adjusted(-w, -w, w, w)
        if room != self.geometry():
            self.setGeometry(room)
            self.clear = clear()
            if self.clear:
                self.setMask(QRegion(self.rect()) - QRegion(self.rect().adjusted(w + 6, w + 6, -w - 6, -w - 6)))
            else:  # only a line
                self.setMask(QRegion(self.rect().adjusted(w - 3, w - 3, 3 - w, 3 - w)) - QRegion(self.rect().adjusted(w, w, -w, -w)))
            self.update()
        if not self.isVisible():
            self.show()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.WIDE
        if not self.clear:
            paint.fillRect(self.rect(), look.gradient(0, 0, self.width(), self.height(), 255))
            return
        for i in range(w):
            share = (1 - i / w) ** 2 * 90
            line = look.gradient(0, 0, self.width(), self.height(), round(share))
            paint.setPen(QPen(line, 1.6))
            room = QRectF(self.rect()).adjusted(w - i, w - i, i - w, i - w)
            paint.drawRoundedRect(room, 10 + i, 10 + i)
        paint.setPen(QPen(look.gradient(0, 0, self.width(), self.height(), 235), 2))
        paint.drawRoundedRect(QRectF(self.rect()).adjusted(w, w, -w, -w), 9, 9)


class Dark(_Over):
    def __init__(self) -> None:
        super().__init__()
        self.hole = QRectF()

    def around(self, box: QRect) -> None:
        every = QGuiApplication.primaryScreen().virtualGeometry()  # type: ignore[union-attr]
        self.setGeometry(every)
        self.hole = QRectF(box.translated(-every.topLeft()))
        self.setMask(QRegion(self.rect()) - QRegion(self.hole.toRect())) if not clear() else self.clearMask()
        self.update()
        self.show()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRect(QRectF(self.rect()))
        if not self.hole.isEmpty():
            inner = QPainterPath()
            inner.addRoundedRect(self.hole, 9, 9)
            path -= inner
        paint.fillPath(path, QColor(2, 4, 14, 190))
        if not self.hole.isEmpty():
            paint.setPen(QPen(look.gradient(self.hole.left(), self.hole.top(), self.hole.right(), self.hole.bottom(), 200), 2))
            paint.drawRoundedRect(self.hole, 9, 9)


class Overlays(QObject):
    def __init__(self) -> None:
        super().__init__()
        self.glow: Glow | None = None
        self.dark: Dark | None = None
        self.dim = False
        desk().changed.connect(self.look)
        self.tick = QTimer(self)
        self.tick.setInterval(1000)
        self.tick.timeout.connect(self.look)
        # Only the glowing border needs a clock (to notice mouse buttons held down). With Glow
        # off, which is the default, the changed signal of the desktop is enough.
        if win.reg_get(win.OWN_KEY, "Glow", 0):
            self.tick.start()

    def flip_dark(self) -> None:
        if not self.dim and not desk().front():
            say("No window", "Click one first.")
            return
        self.dim = not self.dim
        self.look()

    def look(self) -> None:
        glowing = bool(win.reg_get(win.OWN_KEY, "Glow", 0))
        if glowing and not self.tick.isActive():
            self.tick.start()
        elif not glowing and not self.dim and self.tick.isActive():
            self.tick.stop()
        front = desk().front()
        busy = QApplication.mouseButtons() != Qt.MouseButton.NoButton
        want = glowing and front is not None and not front.whole and not front.small and front.box[2] > 60
        box = near(front.box) if front else None
        if want and box and not (self.dim or busy and self.glow is None):
            self.glow = self.glow or Glow()
            self.glow.around(box)
        elif self.glow and self.glow.isVisible():
            self.glow.hide()
        if self.dim and box:
            self.dark = self.dark or Dark()
            self.dark.around(box)
        elif self.dark and self.dark.isVisible():
            self.dim = False
            self.dark.hide()


_overlays: Overlays | None = None


def overlays() -> Overlays:
    global _overlays
    if _overlays is None:
        _overlays = Overlays()
    return _overlays


def in_thread(command: list[str]) -> None:
    threading.Thread(target=lambda: subprocess.run(command, capture_output=True), daemon=True).start()
