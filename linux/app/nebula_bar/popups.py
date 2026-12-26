"""What opens above the bar. One at a time, in the look of our apps; a click somewhere else closes it."""

import importlib
import logging
import time
from collections.abc import Callable
from typing import Any

from PyQt6 import sip
from PyQt6.QtCore import QEasingCurve, QEvent, QPoint, QPointF, QPropertyAnimation, QRectF, QTimer, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QRegion
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QSlider, QTabBar, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import button, label, look, paint_back, style
from nebula_bar.desk import clear, desk

log = logging.getLogger("nebula")
now: "Popup | None" = None
_token: object | None = None  # which popup `now` is, so a late destroyed signal cannot clear a newer one
_closed: tuple[str, float] = ("", 0.0)
side = ""  # left or right, when Waybar asked for it


def alive(widget: Any) -> bool:
    """Whether the C++ object behind a Qt wrapper is still there."""
    return widget is not None and not sip.isdeleted(widget)


def current() -> "Popup | None":
    """The popup that is open, if its Qt object still exists. A stale reference is cleared safely."""
    global now, _token
    if now is not None and not alive(now):
        now = None
        _token = None
    return now


def shown() -> bool:
    """Whether there is a popup on screen. Safe even right after one was destroyed."""
    popup = current()
    if popup is None:
        return False
    try:
        return popup.isVisible() and not popup.leaving
    except RuntimeError:
        return False


def _forget(token: object | None) -> None:
    """Clears the module reference only when it still belongs to this popup."""
    global now, _token
    if token is not None and _token is token:
        now = None
        _token = None


def unhook(signal: Any, slot: Any) -> None:
    """Disconnects a signal if that connection is still there; deleted widgets may be gone already."""
    try:
        signal.disconnect(slot)
    except (TypeError, RuntimeError):
        pass

# Which popup is where
PLACES = {
    "home": "small.Home", "systray": "small.Tray", "cpu": "small.Cpu", "gpu": "small.Gpu", "memory": "small.Memory", "drives": "small.Drives",
    "traffic": "small.Traffic", "media": "small.Media", "volume": "small.Volume", "microphone": "small.Microphone", "wifi": "small.Wifi",
    "bluetooth": "small.Bluetooth", "notifications": "small.Bell", "bin": "small.Bin", "updates": "small.Updates", "todo": "panels.Todo",
    "notes": "panels.Notes", "focus": "panels.Focus", "wallpapers": "panels.Wallpapers", "weather": "panels.Weather", "clock": "panels.Calendar",
    "control_center": "panels.Center", "status": "panels.Status", "shortcuts": "panels.Shortcuts", "history": "panels.History",
    "pods": "pods.PodsPanel", "drawer": "finder.Drawer", "search": "finder.Search", "windows": "finder.TaskView",
}  # fmt: skip


def toggle(name: str, part: Any = None) -> None:
    """Opens it, or closes it when it is the one that is open."""
    from nebula_bar import bar

    global now, _token
    open_now = ""
    if (here_now := current()) is not None:
        try:
            if here_now.isVisible() and not here_now.leaving:
                open_now = here_now.name
        except RuntimeError:
            open_now = ""
    # The click that closed it a moment ago was the one on its own button
    just = _closed[0] == name and time.monotonic() - _closed[1] < 0.25
    close()
    if open_now == name or just:
        return
    place = PLACES.get(name)
    if not place:
        return
    try:
        here = part.bar if part is not None and hasattr(part, "bar") else bar.here()
    except RuntimeError:
        return
    if here is None:
        return
    here.preview_close()
    if part is None:
        part = here.parts.get(name if name not in ("shortcuts", "history") else "status")
    module, _, kind = place.partition(".")
    try:
        made: Popup = getattr(importlib.import_module("nebula_bar." + module), kind)(name)
    except Exception:
        log.exception("%s did not open", name)
        return
    now, _token = made, made._token
    try:
        made.come(here, part)
    except Exception:
        log.exception("%s did not open", name)
        close()


def close() -> None:
    popup = current()
    if popup is None:
        return
    try:
        popup.leave()
    except RuntimeError:
        _forget(getattr(popup, "_token", None))
    except Exception:
        log.exception("A popup did not close cleanly")
        _forget(getattr(popup, "_token", None))
        try:
            if alive(popup):
                popup.close()
        except RuntimeError:
            pass


class Popup(QWidget):
    wide, tall = 340, 0  # tall 0: as much as it needs
    title = ""
    middle = False  # in the middle of the screen, not above a button
    sky = "panel-status.png"
    wants_keyboard = True  # native layer surface takes keyboard focus; hover previews do not

    def __init__(self, name: str):
        super().__init__(None, win.TOOL | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(self.title or "NebulaMapper")
        self.setStyleSheet(style() + EXTRA())
        self._token = object()
        # The cleanup only keeps the token, never a reference to this widget, and can never clear a newer popup.
        self.destroyed.connect(lambda *_, token=self._token: _forget(token))
        # On niri the bar is a Wayland layer surface; on Wayland its popups become anchored layer surfaces too.
        self._native = False
        self._native_host: Any = None
        try:
            here = desk()
            host = getattr(here, "host", None) if getattr(here, "native_bar", False) else None
            self._native = host is not None and hasattr(host, "add_popup")
        except Exception:
            self._native = False
        if self._native:
            # Painted into shared memory and placed by native.py; never an XWayland application window.
            self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.name, self.leaving, self.stay = name, False, False
        self.setFixedWidth(self.wide)
        self.page = QVBoxLayout(self)
        self.page.setContentsMargins(16, 14, 16, 16)
        self.page.setSpacing(10)
        self._anchor: tuple[Any, Any] = (None, None)
        self._placing = False
        self._fresh_wait = False
        self._since = time.monotonic()
        self._watch = QTimer(self)
        self._watch.setInterval(120)
        self._watch.timeout.connect(self._outside)
        self._down = True
        self._front: int | None = None
        self.build()

    def build(self) -> None: ...

    def head(self, text: str, *more: QWidget) -> QHBoxLayout:
        line = QHBoxLayout()
        line.addWidget(label(text, "big"))
        line.addStretch(1)
        for one in more:
            line.addWidget(one)
        self.page.addLayout(line)
        return line

    # ---- coming and going

    def come(self, bar: Any, part: Any) -> None:
        self._anchor = (bar, part)
        self.setScreen(bar.on)
        self._placing = True
        try:
            if self.tall:
                self.setFixedHeight(min(self.tall, bar.on.geometry().height() - bar.tall - 30))
        finally:
            self._placing = False
        self.sit()
        if self._native:
            host = None
            try:
                here = desk()
                host = getattr(here, "host", None) if getattr(here, "native_bar", False) else None
            except Exception:
                host = None
            if host is not None and hasattr(host, "add_popup"):
                self._native_host = host
                self.show()
                # Showing polishes the layout: measure and place again with the real height, then let
                # the native surface read that geometry. Late layout changes re-sit through resizeEvent.
                self.sit()
                try:
                    host.add_popup(self, bar)
                except Exception:
                    log.exception("The native popup could not be shown")
                    self._native_host = None
                    self.leave()
                    return
                self.fresh()
                return
            # No native host after all: show as an ordinary tool window as before.
            self._native = False
            self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
        end = self.pos()
        self.setWindowOpacity(0.0)
        self.move(end + QPoint(0, 14))
        self.show()
        self.fresh()
        self.raise_()
        self.activateWindow()
        win.to_front(int(self.winId()))
        win.glass(int(self.winId()))
        self._move = QPropertyAnimation(self, b"pos", self)
        self._move.setDuration(170)
        self._move.setStartValue(end + QPoint(0, 14))
        self._move.setEndValue(end)
        self._move.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(130)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._move.start()
        self._fade.start()
        self._watch.start()

    def sit(self) -> None:
        """Above its button, but never outside the screen."""
        if self._placing:
            return
        bar, part = self._anchor
        if bar is None or not alive(self):
            return
        self._placing = True
        try:
            if not self.tall:
                if line := self.layout():
                    line.activate()
                self.adjustSize()
                room_now = bar.on.geometry()
                most = min(room_now.height() - bar.tall - 30, max(80, bar.y() - room_now.y() - 16))
                if self.height() > most:
                    self.resize(self.width(), most)
            room, spot = bar.on.geometry(), bar.spot(part)
            x = room.center().x() - self.width() // 2 if self.middle else spot.center().x() - self.width() // 2
            x = max(room.x() + 10, min(x, room.right() - self.width() - 9))
            from nebula_bar import bar as bars, waybar

            if bars.away():  # next to Waybar, wherever that is
                top, tall = waybar.place()
                y = room.y() + tall + 8 if top else room.bottom() + 1 - tall - self.height() - 8
            else:
                y = bar.y() - self.height() - 8
            y = max(room.y() + 8, y)
            target = (x, y, self.width(), self.height())
            changed = (self.x(), self.y(), self.width(), self.height()) != target
            if self._native:
                if changed:
                    self.setGeometry(*target)
                host = self._native_host or getattr(desk(), "host", None)
                if host is not None and hasattr(host, "move_popup") and (changed or self._native_host is not None):
                    host.move_popup(self)
            elif changed:
                self.move(x, y)
        except RuntimeError:
            pass
        finally:
            self._placing = False

    def fresh(self) -> None:
        """After something in it became bigger or smaller: place it again once the layout has settled."""
        if self._fresh_wait or self.leaving:
            return
        self._fresh_wait = True
        QTimer.singleShot(0, self._fresh)

    def _fresh(self) -> None:
        self._fresh_wait = False
        try:
            if not self.leaving and alive(self) and self._anchor[0] is not None:
                self.sit()
        except RuntimeError:
            pass

    def leave(self) -> None:
        global _closed
        if self.leaving:
            return
        if not alive(self):
            _forget(self._token)
            return
        self.leaving = True
        _closed = (self.name, time.monotonic())
        try:
            self._watch.stop()
        except RuntimeError:
            pass
        try:
            self.gone()
        except (RuntimeError, TypeError):
            log.debug("A popup listener was already gone", exc_info=True)
        if self._native:
            host, self._native_host = self._native_host, None
            if host is None:
                try:
                    host = getattr(desk(), "host", None)
                except Exception:
                    host = None
            if host is not None and hasattr(host, "remove_popup"):
                try:
                    host.remove_popup(self)
                except Exception:
                    log.debug("The native popup surface was already gone", exc_info=True)
        _forget(self._token)
        try:
            self.close()
        except RuntimeError:
            pass

    def gone(self) -> None: ...

    def _outside(self) -> None:
        """A click on another window or on the desktop. Not every desktop says that by taking the keyboard away."""
        if not alive(self) or self.leaving or self.stay or current() is not self:
            return
        if self._native:
            return  # Wayland puts keyboard focus elsewhere when you click another window; native_focus_lost closes it
        front = desk().front()
        if desk().loose and time.monotonic() - self._since > 0.5:
            # Another window came to the front: you went on with something else
            if self._front is None:
                self._front = front.hwnd if front else 0
            elif front and front.hwnd != self._front:
                self.leave()
                return
        side = getattr(desk(), "x", desk())
        if not hasattr(side, "root"):
            return
        from PyQt6.QtGui import QCursor
        from PyQt6.QtWidgets import QApplication

        try:
            with side.lock:
                mask = side.root.query_pointer().mask
        except Exception:
            return
        down = bool(mask & (side.X.Button1Mask | side.X.Button3Mask))
        spot = QCursor.pos()
        if down and not self._down and not QApplication.activePopupWidget():
            bar = self._anchor[0]
            if not self.geometry().contains(spot) and not (bar and bar.geometry().contains(spot)) and QApplication.topLevelAt(spot) is None:
                self.leave()
                return
        self._down = down

    def native_focus_lost(self) -> None:
        """The compositor gave keyboard focus to something else: close unless pinned or one of our menus is open."""
        if self._native and not self.leaving and not self.stay and alive(self):
            QTimer.singleShot(90, self._maybe_native)

    def _maybe_native(self) -> None:
        if not alive(self) or self.leaving or self.stay or not self._native:
            return
        from PyQt6.QtWidgets import QApplication

        try:
            if QApplication.activePopupWidget() or QApplication.activeModalWidget():
                return
            self.leave()
        except RuntimeError:
            pass

    def event(self, a0: Any) -> bool:
        if a0.type() == QEvent.Type.WindowDeactivate and not self.stay and not self.leaving and not self._native:
            QTimer.singleShot(60, self._maybe)
        return super().event(a0)

    def _maybe(self) -> None:
        from PyQt6.QtWidgets import QApplication

        if not alive(self) or self._native:
            return
        try:
            if self.leaving or self.stay or current() is not self or self.isActiveWindow() or QApplication.activePopupWidget() or QApplication.activeModalWidget():
                return
            if time.monotonic() - self._since < 0.5:  # the window manager is still busy with showing it
                QTimer.singleShot(400, self._maybe)
                return
            self.leave()
        except RuntimeError:
            pass

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Escape:
            self.leave()
        else:
            super().keyPressEvent(a0)

    def resizeEvent(self, a0: Any) -> None:
        super().resizeEvent(a0)
        if not clear():
            path = QPainterPath()
            path.addRoundedRect(QRectF(self.rect()), 13, 13)
            self.setMask(QRegion(path.toFillPolygon().toPolygon()))
        # A popup whose content changed height after it appeared must stay glued to the bar instead
        # of keeping the old y (which left a bar-sized gap under it on Wayland layer surfaces).
        if not self._placing and self._anchor[0] is not None and not self.leaving:
            self.fresh()

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, max(look.popups, 0.05), 13, self.sky)


def EXTRA() -> str:
    a = QColor(look.colors[0])
    soft = f"rgba({a.red()}, {a.green()}, {a.blue()}, "
    return f"""
QPushButton#line {{ background: transparent; border: 1px solid transparent; border-radius: 9px; text-align: left; padding: 8px 10px; font-weight: 400; font-size: 14px; }}
QPushButton#line:hover {{ background: {soft}0.18); }}
QPushButton#line[on="yes"] {{ background: {soft}0.24); border-color: {soft}0.45); }}
QPushButton#tileb {{ background: rgba(9, 16, 42, 0.50); border: 1px solid {soft}0.18); border-radius: 10px; padding: 9px 6px; font-weight: 400; font-size: 12px; }}
QPushButton#tileb:hover {{ background: {soft}0.24); }}
QPushButton#tileb[on="yes"] {{ background: {soft}0.42); border-color: {soft}0.7); font-weight: 700; }}
QPushButton#chip {{ background: transparent; border: 1px solid {soft}0.22); border-radius: 8px; padding: 6px 12px; font-weight: 400; font-size: 13px; }}
QPushButton#chip:hover {{ background: {soft}0.20); }}
QPushButton#chip[on="yes"] {{ background: {soft}0.30); border-color: {soft}0.6); font-weight: 700; }}
#huge {{ font-family: "Nebula Display"; font-size: 40px; }}
#line2 {{ color: #b9c4dc; font-size: 12px; }}
"""


# ------------------------------------------------ pieces they share


def card(*rows: Any, space: int = 8) -> QFrame:
    made = QFrame()
    made.setObjectName("card")
    line = QVBoxLayout(made)
    line.setContentsMargins(12, 10, 12, 10)
    line.setSpacing(space)
    for one in rows:
        line.addWidget(one) if isinstance(one, QWidget) else line.addLayout(one)
    return made


def line(*things: Any, space: int = 8) -> QHBoxLayout:
    """Next to each other. None is a gap that stretches."""
    made = QHBoxLayout()
    made.setSpacing(space)
    for one in things:
        if one is None:
            made.addStretch(1)
        elif isinstance(one, QWidget):
            made.addWidget(one, 1 if isinstance(one, QSlider) else 0)
        else:
            made.addLayout(one)
    return made


def slider(value: int, change: Callable[[int], Any], low: int = 0, high: int = 100) -> QSlider:
    made = QSlider(Qt.Orientation.Horizontal)
    made.setRange(low, high)
    made.setValue(value)
    made.setPageStep(max(1, (high - low) // 10))
    made.valueChanged.connect(change)
    return made


def quietly(widget: QSlider, value: int) -> None:
    """Moves it without asking for a change, and never while it is held."""
    if not widget.isSliderDown():
        widget.blockSignals(True)
        widget.setValue(value)
        widget.blockSignals(False)
        widget.update()


def scroll(inside: QWidget) -> QScrollArea:
    made = QScrollArea()
    made.setWidgetResizable(True)
    made.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    made.setWidget(inside)
    return made


def empty(layout: Any) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if widget := item.widget():
            widget.hide()
            widget.deleteLater()
        elif item.layout():
            empty(item.layout())


def tool(sign: str, call: Callable[[], Any], tip: str) -> Any:
    return button(sign, call, "tool", tip)


def short(widget: Any, text: str, wide: int) -> None:
    widget.setText(widget.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, wide))
    widget.setToolTip(text)


class Pages(QTabBar):
    """Tabs without a cross."""

    def __init__(self) -> None:
        super().__init__()
        self.setExpanding(False)
        self.setUsesScrollButtons(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class Graph(QWidget):
    """The last while as a line, with the theme's colors."""

    def __init__(self, tall: int, read: Callable[[], list[list[float]]], most: float = 100, text: Callable[[float], str] = lambda v: f"{v:.0f}%"):
        super().__init__()
        self.setFixedHeight(tall)
        self.read, self.most, self.text = read, most, text
        self.setMouseTracking(True)
        self.at: float | None = None

    def mouseMoveEvent(self, a0: Any) -> None:
        self.at = a0.position().x()
        self.update()

    def leaveEvent(self, a0: Any) -> None:
        self.at = None
        self.update()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        room = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        frame = QPainterPath()
        frame.addRoundedRect(room, 9, 9)
        paint.fillPath(frame, QColor(5, 9, 27, 130))
        paint.setClipPath(frame)
        paint.setPen(QPen(QColor(140, 180, 255, 24), 1))
        for i in range(1, 4):
            y = room.top() + room.height() * i / 4
            paint.drawLine(QPointF(room.left(), y), QPointF(room.right(), y))
        lines = self.read()
        most = self.most or max([1.0, *(max(v, default=0) for v in lines)]) * 1.15
        for number, values in enumerate(lines):
            if len(values) < 2:
                continue
            step = room.width() / (len(values) - 1)
            dots = [QPointF(room.left() + i * step, room.bottom() - 2 - min(1.0, v / most) * (room.height() - 6)) for i, v in enumerate(values)]
            path = QPainterPath(dots[0])
            for a, b in zip(dots, dots[1:]):
                middle = (a.x() + b.x()) / 2
                path.cubicTo(QPointF(middle, a.y()), QPointF(middle, b.y()), b)
            if number == 0:
                below = QPainterPath(path)
                below.lineTo(room.right(), room.bottom())
                below.lineTo(room.left(), room.bottom())
                paint.fillPath(below, look.gradient(room.left(), 0, room.right(), 0, 60))
            paint.setPen(QPen(look.gradient(room.left(), 0, room.right(), 0) if number == 0 else QColor(look.colors[2]), 2))
            paint.setBrush(Qt.BrushStyle.NoBrush)
            paint.drawPath(path)
        if self.at is not None and lines and len(lines[0]) > 1:
            values = lines[0]
            i = min(len(values) - 1, max(0, round((self.at - room.left()) / room.width() * (len(values) - 1))))
            x = room.left() + i * room.width() / (len(values) - 1)
            paint.setPen(QPen(QColor(255, 255, 255, 90), 1))
            paint.drawLine(QPointF(x, room.top()), QPointF(x, room.bottom()))
            words = "  ".join(self.text(v[i]) for v in lines if i < len(v))
            wide = paint.fontMetrics().horizontalAdvance(words) + 14
            box = QRectF(min(max(room.left() + 4, x - wide / 2), room.right() - wide - 4), room.top() + 4, wide, 22)
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor(5, 9, 27, 220))
            paint.drawRoundedRect(box, 6, 6)
            paint.setPen(QColor("#eef4ff"))
            paint.drawText(box, Qt.AlignmentFlag.AlignCenter, words)


