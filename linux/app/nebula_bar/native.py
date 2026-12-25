"""The bar on niri, as a real Wayland layer-shell surface.

The desktop parts of Nebula (apps, popups, menus) still run in Xwayland, where they can be placed. The bar itself
cannot be placed as an X11 window there, so we render the same Qt bar into a shared-memory layer surface of our own:
anchored to the bottom edge of every screen, with its own exclusive zone, monitor selection and scaling. Pointer
events are handed to the Qt widgets, so the bar keeps its look, animations, themes and menus.

No extra library is needed: this speaks the Wayland wire protocol itself, like wire.py does for the room strips."""

import logging
import mmap
import os
import queue
import threading
import time
from typing import Any

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QObject, QPoint, QPointF, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QEnterEvent, QImage, QKeyEvent, QMouseEvent, QPainter, QWheelEvent
from PyQt6.QtWidgets import QApplication, QWidget

from nebula_bar import wkeys
from nebula_bar.wire import Closed

log = logging.getLogger("nebula")

ANCHOR_TOP, ANCHOR_BOTTOM, ANCHOR_LEFT, ANCHOR_RIGHT = 1, 2, 4, 8
LAYER_TOP = 2
LAYER_OVERLAY = 3
KEYBOARD_NONE = 0
KEYBOARD_EXCLUSIVE = 1
FORMAT_ARGB8888 = 0
DIRTY_EVENTS = {
    QEvent.Type.UpdateRequest, QEvent.Type.LayoutRequest, QEvent.Type.Resize, QEvent.Type.Move,
    QEvent.Type.Show, QEvent.Type.Hide, QEvent.Type.EnabledChange, QEvent.Type.FontChange,
    QEvent.Type.StyleChange, QEvent.Type.PaletteChange, QEvent.Type.ChildAdded, QEvent.Type.ChildRemoved,
    QEvent.Type.PolishRequest, QEvent.Type.ActionChanged, QEvent.Type.ContentsRectChange,
    QEvent.Type.DynamicPropertyChange,
}  # fmt: skip
STATE: dict[str, Any] = {
    "active": False, "renderer": "", "surfaces": 0, "popups": 0, "popup_renderer": "", "keyboard": "",
    "last_error": "", "namespaces": [],
}  # fmt: skip


def _fixed(value: int) -> float:
    return value / 256.0


class _Dirty(QObject):
    """Tells the host that a widget wants to be painted again."""

    def __init__(self, host: "Host"):
        super().__init__(host)
        self.host = host

    def eventFilter(self, obj: Any, event: Any) -> bool:
        if event.type() in DIRTY_EVENTS:
            if event.type() == QEvent.Type.ChildAdded and isinstance(obj, QWidget):
                # New widgets (a new app button, a card, a popup part) are watched at once,
                # so there is no periodic search for them while the bar sits idle.
                owner = self.host.roots.get(id(obj), id(obj))
                self.host._watch(obj, owner)
            for surface in self.host._all_surfaces():
                surface.touch()
            self.host._schedule()
        return False


class Surface:
    """One layer-shell surface showing the bar of one screen."""

    kind = "bar"

    def __init__(self, host: "Host", bar: Any):
        self.host = host
        self.bar = bar  # the bar of this screen (for a popup: the bar it is anchored over)
        self.widget = bar  # the Qt widget this surface shows
        self.name = ""
        self.output = 0
        self.surface = 0
        self.layer = 0
        self.viewport = 0
        self.fractional = 0
        self.fractional_scale = 0.0
        self.initial = False
        self.configured = False
        self.logical_w = 0
        self.logical_h = 0
        self.buffer_scale = 1
        self.buffers: list[dict[str, Any]] = []
        self.retiring: list[dict[str, Any]] = []  # old buffers the compositor is still reading
        self.pool = 0
        self.memfd = -1
        self.dead = False
        self.dirty = True
        self.version = 0
        self.waiting = False
        self.visible = False
        self.hidden = False
        self._size = (0, 0)
        self._props = (0, 0, 0)  # height, exclusive zone, bottom margin

    def touch(self, wake: bool = False) -> None:
        """Marks this surface as needing a paint. Protocol callbacks pass wake=True."""
        self.dirty = True
        self.version += 1
        if wake:
            self.host.notify()

    def _send(self, who: int, op: int, kinds: str = "", *values: Any, file: int = -1) -> bool:
        """Sends one request only while the Wayland connection is alive, and never raises BrokenPipe into Qt."""
        wire = self.host.wire
        if not who or wire is None or wire.closed:
            return False
        try:
            wire._say(who, op, kinds, *values, file=file)
            return True
        except (Closed, OSError):
            self.dead = True
            return False

    def _drop(self, who: int, op: int = 0) -> None:
        """Destroys a protocol object once; never sends on a dead wire and never raises BrokenPipe."""
        wire = self.host.wire
        if not who or wire is None:
            return
        destroy = getattr(wire, "_destroy", None)
        if destroy is not None:
            try:
                destroy(who, op)
            except (Closed, OSError, ValueError):
                pass
            return
        if wire.closed:
            return
        try:
            wire._say(who, op)
        except (Closed, OSError, ValueError):
            pass

    def find_output(self) -> int:
        wire = self.host.wire
        name = self.bar.on.name() if self.bar is not None else ""
        for out, called in list(wire.outs.items()):
            if called and called == name:
                self.name = called
                return out
        named = [out for out, called in list(wire.outs.items()) if called]
        if len(named) == 1:
            self.name = wire.outs[named[0]]
            return named[0]
        # Screens and the compositor sometimes number them differently: use the matching order as a last resort
        try:
            screens = [s.name() for s in self.host.app.screens()]
            index = screens.index(name)
        except (ValueError, AttributeError):
            index = 0
        wire_names = sorted(named, key=lambda out: wire.outs.get(out, ""))
        if index < len(wire_names):
            self.name = wire.outs[wire_names[index]]
            return wire_names[index]
        return 0

    def create(self) -> bool:
        if self.surface:
            return True
        self.output = self.find_output()
        if not self.output:
            return False
        wire = self.host.wire
        if wire is None or wire.closed:
            self.dead = True
            return False
        if not (wire.shell and wire.maker and wire.memory):
            self.host.error("the compositor has no zwlr_layer_shell_v1")
            self.dead = True
            return False
        try:
            from nebula_apps import win

            lift = int(win.reg_get(win.OWN_KEY, "BarUp", 0) or 0)
            gap = self.bar.gap()
            tall = int(self.bar.tall)
            zone = tall + lift
            self._props = (tall, zone, gap)
            with wire.lock:
                if wire.closed:
                    self.dead = True
                    return False
                self.surface = wire._new(self._surface_event, "bar-surface")
                self.layer = wire._new(self._layer_event, "bar-layer")
                # wl_compositor.create_surface, then zwlr_layer_shell_v1.get_layer_surface
                ok = self._send(wire.maker, 0, "u", self.surface) and self._send(wire.shell, 0, "uuuus", self.layer, self.surface, self.output, LAYER_TOP, "nebula-taskbar")
                if ok and wire.viewporter:
                    self.viewport = wire._new(lambda _op, _args: None, "bar-viewport")
                    ok = self._send(wire.viewporter, 1, "uu", self.viewport, self.surface)
                if ok and wire.fractional:
                    self.fractional = wire._new(self._fractional_event, "bar-fractional")
                    ok = self._send(wire.fractional, 1, "uu", self.fractional, self.surface)
                if ok:
                    ok = (
                        self._send(self.layer, 0, "uu", 0, tall)  # set_size: full width, bar height
                        and self._send(self.layer, 1, "u", ANCHOR_BOTTOM | ANCHOR_LEFT | ANCHOR_RIGHT)
                        and self._send(self.layer, 2, "i", zone)
                        and self._send(self.layer, 3, "iiii", 0, 0, gap, 0)  # top, right, bottom, left
                        and self._send(self.layer, 4, "u", KEYBOARD_NONE)
                        and self._send(self.surface, 8, "i", 1)  # buffer scale: the viewport does the scaling
                        and self._send(self.surface, 6)  # commit, so that the compositor sends configure
                    )
                if not ok:
                    self.dead = True
                    if not wire.closed:
                        self.host.error("the layer surface could not be made")
                    return False
            self.host.by_surface[self.surface] = self
            log.info("Native bar surface on %s", self.name)
            return True
        except (OSError, ValueError, KeyError) as error:
            if wire.closed:
                self.dead = True
                return False
            self.host.error(f"layer surface: {error}")
            log.warning("No native bar surface on %s", self.bar.on.name(), exc_info=True)
            self.dead = True
            return False

    # ---- events from the protocol thread

    def _surface_event(self, op: int, args: Any) -> None:
        if op == 0:  # enter
            args.u()
        elif op == 1:  # leave
            args.u()
        elif op == 2:  # preferred_buffer_scale
            self.touch(wake=True)
        elif op == 3:  # preferred_buffer_transform
            args.u()

    def _fractional_event(self, op: int, args: Any) -> None:
        if op == 0:
            self.fractional_scale = max(1.0, args.u() / 120.0)
            self.touch(wake=True)

    def _layer_event(self, op: int, args: Any) -> None:
        if op == 0:  # configure(serial, width, height)
            serial, wide, high = args.u(), args.u(), args.u()
            if self.dead or not self.layer:
                return  # a configure for a surface we already let go of: never send to a destroyed object
            with self.host.wire.lock:
                self._send(self.layer, 6, "u", serial)  # ack_configure
            if wide <= 0:
                wide = max(1, int(self.bar.width()))
            if high <= 0:
                high = max(1, int(self.bar.tall))
            self.logical_w, self.logical_h = int(wide), int(high)
            self.configured = True
            self.touch(wake=True)
        elif op == 1:  # closed
            self.dead = True
            self.host.notify()

    def _buffer_release(self, op: int, args: Any, one: dict[str, Any]) -> None:
        if op != 0:
            return
        wire = self.host.wire
        with wire.lock:
            one["busy"] = False
            if one.get("retiring"):
                # The compositor is done with an old buffer after a resize: release its memory
                # now instead of keeping every past bar image until the process ends.
                one["retiring"] = False
                try:
                    self.retiring.remove(one)
                except ValueError:
                    pass
                self._free_buffer(one)
                return
            if self.waiting:
                self.waiting = False
                self.host.notify()

    # ---- drawing

    def _scale(self) -> float:
        wire = self.host.wire
        if self.fractional_scale > 0:
            return self.fractional_scale
        facts = wire.outputs.get(self.output, {})
        what = float(facts.get("scale") or 1)
        info = (getattr(self.host.desk, "_outputs", {}) or {}).get(self.name) or {}
        try:
            what = max(what, float(info.get("scale") or 0))
        except (TypeError, ValueError):
            pass
        return max(1.0, what)

    def _ensure_buffers(self) -> bool:
        wire = self.host.wire
        if wire is None or wire.closed:
            self.dead = True
            return False
        scale = self._scale()
        viewport = bool(self.viewport and wire.viewporter)
        if viewport:
            self.buffer_scale = 1
            pixel_scale = scale
        else:
            self.buffer_scale = max(1, round(scale))
            pixel_scale = float(self.buffer_scale)
        wide = max(1, round(self.logical_w * pixel_scale))
        high = max(1, round(self.logical_h * pixel_scale))
        with wire.lock:
            if (wide, high) == self._size and self.buffers:
                return True
            if any(one["busy"] for one in self.buffers):
                return False  # the compositor is still reading one; wait for its release
            self._retire_buffers()
        try:
            for _ in range(2):
                img = QImage(wide, high, QImage.Format.Format_ARGB32_Premultiplied)
                stride = img.bytesPerLine()
                size = stride * high
                file = os.memfd_create("nebula-" + self.kind, os.MFD_CLOEXEC)
                one: dict[str, Any] = {
                    "id": 0, "busy": False, "retiring": False, "w": wide, "h": high, "stride": stride, "size": size,
                    "mm": None, "img": img,
                }  # fmt: skip
                try:
                    os.ftruncate(file, size)
                    memory = mmap.mmap(file, size)
                    one["mm"] = memory
                    with wire.lock:
                        if wire.closed:
                            raise Closed("the Wayland connection closed while making a buffer")
                        pool = wire._new(label=self.kind + "-pool")
                        if not self._send(wire.memory, 0, "ui", pool, size, file=file):
                            raise Closed("the Wayland connection closed before the pool was made")
                        one["id"] = wire._new(lambda op, args, slot=one: self._buffer_release(op, args, slot), self.kind + "-buffer")
                        if not self._send(pool, 0, "uiiiiu", one["id"], 0, wide, high, stride, FORMAT_ARGB8888):
                            raise Closed("the Wayland connection closed before the buffer was made")
                        if not self._send(pool, 1):  # destroy the pool: the buffer keeps the memory
                            raise Closed("the Wayland connection closed while the pool was released")
                    self.buffers.append(one)
                except (OSError, ValueError):
                    if one["mm"] is not None:
                        one["mm"].close()
                    raise
                finally:
                    os.close(file)
            with wire.lock:
                ok = True
                if viewport:
                    ok = self._send(self.viewport, 2, "ii", self.logical_w, self.logical_h)
                ok = ok and self._send(self.surface, 8, "i", self.buffer_scale) and self._send(self.surface, 6)
                if not ok:
                    self.dead = True
                    return False
            self._size = (wide, high)
            self.host.dirty = True
            return True
        except Closed:
            self.dead = True
            return False
        except (OSError, ValueError) as error:
            if wire.closed:
                self.dead = True
                return False
            self.host.error(f"shared memory: {error}")
            log.warning("No shared memory for the %s", self.kind, exc_info=True)
            return False

    def _free_buffer(self, one: dict[str, Any]) -> None:
        """Destroys the wl_buffer and releases its shared memory. Only for buffers nobody reads."""
        wire = self.host.wire
        number = one.get("id") or 0
        if number:
            self._drop(number, 0)  # wl_buffer.destroy
        one["id"] = 0
        mm, one["mm"] = one.get("mm"), None
        if mm is not None:
            try:
                mm.close()
            except (OSError, BufferError):
                pass

    def _retire_buffers(self) -> None:
        """Lets go of the current buffers. A busy one is freed when its release event arrives."""
        wire = self.host.wire
        lock = wire.lock if wire is not None else None
        if lock is not None:
            lock.acquire()
        try:
            for one in self.buffers:
                if one["busy"]:
                    one["retiring"] = True
                    if one not in self.retiring:
                        self.retiring.append(one)
                else:
                    self._free_buffer(one)
            self.buffers = []
            self._size = (0, 0)
        finally:
            if lock is not None:
                lock.release()

    def sync_props(self) -> None:
        """Updates height, exclusive zone and bottom margin when the bar moved or changed its size."""
        if not self.surface or self.bar is None:
            return
        wire = self.host.wire
        if wire is None or wire.closed:
            return
        try:
            from nebula_apps import win

            lift = int(win.reg_get(win.OWN_KEY, "BarUp", 0) or 0)
            tall = int(self.bar.tall)
            gap = self.bar.gap() if not getattr(self.bar, "_whole", False) else self.bar.gap()
            want = (tall, tall + lift, gap)
        except (RuntimeError, ValueError):
            return
        if want == self._props:
            return
        old = self._props
        self._props = want
        with wire.lock:
            if wire.closed:
                return
            ok = True
            if want[0] != old[0]:
                ok = self._send(self.layer, 0, "uu", 0, want[0])
            if ok and want[1] != old[1]:
                ok = self._send(self.layer, 2, "i", want[1])
            if ok and want[2] != old[2]:
                ok = self._send(self.layer, 3, "iiii", 0, 0, want[2], 0)
            ok = ok and self._send(self.surface, 6)
        self.dirty = True
        self.host.dirty = True

    def hide(self) -> None:
        if self.visible and self.surface and not self.dead:
            wire = self.host.wire
            if wire is not None and not wire.closed:
                with wire.lock:
                    if self._send(self.surface, 1, "uii", 0, 0, 0) and self._send(self.surface, 6):
                        self.visible = False
                        self._props = (0, 0, 0)
            else:
                self.visible = False

    def render(self) -> bool:
        seen = self.version  # any touch from here on, even by the protocol thread, asks for another frame
        wire = self.host.wire
        if wire is None or wire.closed:
            self.dead = True
            self.dirty = self.version != seen
            return True
        if self.dead:
            self.dirty = self.version != seen
            return True
        if not self.surface and not self.create():
            self.dirty = self.version != seen
            return True
        if not self.configured or self.surface == 0:
            self.dirty = self.version != seen  # the configure event will ask for the first frame
            return True
        bar = self.bar
        try:
            visible = not bar.isHidden() and not self.hidden
        except RuntimeError:
            return True
        if not visible:
            self.hide()
            self.dirty = self.version != seen
            return True
        self.sync_props()
        if not self.configured:
            self.dirty = self.version != seen
            return True
        if self.logical_w <= 0 or self.logical_h <= 0:
            self.dirty = self.version != seen
            return True
        if not self._ensure_buffers():
            if not self.dead:
                self.waiting = True
            self.dirty = self.version != seen
            return self.dead
        free = next((one for one in self.buffers if not one["busy"]), None)
        if free is None:
            self.waiting = True
            return False
        if bar.width() != self.logical_w or bar.height() != self.logical_h:
            bar.tall = max(1, self.logical_h)
            bar.setGeometry(bar.x(), bar.y(), self.logical_w, self.logical_h)
            if hasattr(bar, "back"):
                bar.back.setGeometry(0, 0, self.logical_w, self.logical_h)
            bar.fit()
        img: QImage = free["img"]
        img.fill(0)
        painter = QPainter(img)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.scale(free["w"] / max(1, self.logical_w), free["h"] / max(1, self.logical_h))
            bar.render(painter)
        finally:
            painter.end()
        bits = img.constBits()
        data = bits.asstring(img.sizeInBytes())
        memory = free["mm"]
        if len(data) == len(memory):
            memory[:] = data
        else:
            memory[: len(data)] = data
        free["busy"] = True
        with wire.lock:
            ok = self._send(self.surface, 1, "uii", free["id"], 0, 0) and self._send(self.surface, 2, "iiii", 0, 0, self.logical_w, self.logical_h) and self._send(self.surface, 6)
            if not ok:
                self.dead = True
                self.dirty = self.version != seen
                return True
        self.visible = True
        # A widget may ask for another frame while it is being painted; keep that request.
        self.dirty = self.version != seen
        return True

    def close(self) -> None:
        if self.dead and not self.surface:
            return
        self.dead = True
        self.hide()
        self._retire_buffers()
        if self.fractional:
            self._drop(self.fractional, 0)
        if self.viewport:
            self._drop(self.viewport, 0)
        if self.layer:
            self._drop(self.layer, 7)  # layer surface before its wl_surface
        if self.surface:
            self._drop(self.surface, 0)
        if self.surface:
            self.host.by_surface.pop(self.surface, None)
        self.fractional = self.viewport = self.layer = self.surface = 0


class PopupSurface(Surface):
    """A bar popup as an anchored Wayland layer surface of its own, above the bar and on its screen.

    The Qt popup widget is never a window on screen (WA_DontShowOnScreen): it is painted into shared memory,
    placed with layer-shell margins, and gets pointer and keyboard input through the host."""

    kind = "popup"

    def __init__(self, host: "Host", popup: Any, bar: Any):
        super().__init__(host, bar)
        self.popup = popup
        self.widget = popup
        self.want = (max(1, int(popup.width())), max(1, int(popup.height())))
        self.margins = (0, 0, 0, 0)  # top, right, bottom, left
        self._place: tuple[int, int, int, int] | None = None

    def place_from_widget(self) -> None:
        """Reads the widget's logical position on its screen and turns it into layer-shell margins."""
        popup, bar = self.popup, self.bar
        if popup is None or bar is None or sip.isdeleted(popup):
            return
        try:
            screen = bar.on.geometry()
            box = popup.geometry()
            x, y, w, h = box.x(), box.y(), max(1, box.width()), max(1, box.height())
        except RuntimeError:
            return
        left = max(0, int(x - screen.x()))
        bottom = max(0, int(screen.y() + screen.height() - (y + h)))
        want = (w, h, left, bottom)
        if want == self._place:
            return
        self._place = want
        self.want = (w, h)
        self.margins = (0, 0, bottom, left)
        if self.surface and self.layer:
            if (w, h) != (self.logical_w, self.logical_h):
                self.configured = False  # wait for the configure that matches the new size
            if self.host.wire is not None and not self.host.wire.closed:
                with self.host.wire.lock:
                    self._send_geometry()

    def _send_geometry(self) -> None:
        self._send(self.layer, 0, "uu", self.want[0], self.want[1])
        self._send(self.layer, 1, "u", ANCHOR_BOTTOM | ANCHOR_LEFT)
        self._send(self.layer, 3, "iiii", 0, 0, self.margins[2], self.margins[3])
        self._send(self.surface, 6)

    def create(self) -> bool:
        if self.surface:
            return True
        self.output = self.find_output()
        if not self.output:
            return False
        wire = self.host.wire
        if wire is None or wire.closed:
            self.dead = True
            return False
        if not (wire.shell and wire.maker and wire.memory):
            self.host.error("the compositor has no zwlr_layer_shell_v1")
            self.dead = True
            return False
        try:
            self.place_from_widget()
            with wire.lock:
                if wire.closed:
                    self.dead = True
                    return False
                self.surface = wire._new(self._surface_event, "popup-surface")
                self.layer = wire._new(self._layer_event, "popup-layer")
                ok = self._send(wire.maker, 0, "u", self.surface) and self._send(
                    wire.shell, 0, "uuuus", self.layer, self.surface, self.output, LAYER_OVERLAY, "nebula-taskbar-popup"
                )
                if ok and wire.viewporter:
                    self.viewport = wire._new(lambda _op, _args: None, "popup-viewport")
                    ok = self._send(wire.viewporter, 1, "uu", self.viewport, self.surface)
                if ok and wire.fractional:
                    self.fractional = wire._new(self._fractional_event, "popup-fractional")
                    ok = self._send(wire.fractional, 1, "uu", self.fractional, self.surface)
                if ok:
                    ok = (
                        self._send(self.layer, 0, "uu", self.want[0], self.want[1])  # set_size: the popup's own size
                        and self._send(self.layer, 1, "u", ANCHOR_BOTTOM | ANCHOR_LEFT)
                        and self._send(self.layer, 2, "i", 0)  # no exclusive zone
                        and self._send(self.layer, 3, "iiii", 0, 0, self.margins[2], self.margins[3])
                        and self._send(self.layer, 4, "u", KEYBOARD_EXCLUSIVE if getattr(self.popup, "wants_keyboard", True) else KEYBOARD_NONE)
                        and self._send(self.surface, 8, "i", 1)
                        and self._send(self.surface, 6)
                    )
                if not ok:
                    self.dead = True
                    if not wire.closed:
                        self.host.error("the popup surface could not be made")
                    return False
            self.host.by_surface[self.surface] = self
            return True
        except (OSError, ValueError, KeyError) as error:
            if wire.closed:
                self.dead = True
                return False
            self.host.error(f"popup surface: {error}")
            log.warning("No native popup surface", exc_info=True)
            self.dead = True
            return False

    def _layer_event(self, op: int, args: Any) -> None:
        if op == 0:  # configure(serial, width, height)
            serial, wide, high = args.u(), args.u(), args.u()
            if self.dead or not self.layer:
                return
            with self.host.wire.lock:
                self._send(self.layer, 6, "u", serial)
            wide = int(wide) if wide > 0 else self.want[0]
            high = int(high) if high > 0 else self.want[1]
            if (max(1, wide), max(1, high)) != (self.logical_w, self.logical_h):
                self.logical_w, self.logical_h = max(1, wide), max(1, high)
            self.configured = True
            self.touch(wake=True)
        elif op == 1:  # closed
            self.dead = True
            self.host.notify()

    def sync_props(self) -> None:
        """Popups have no exclusive zone or bar height; their geometry is updated in place_from_widget."""

    def render(self) -> bool:
        seen = self.version
        wire = self.host.wire
        if wire is None or wire.closed:
            self.dead = True
            self.dirty = self.version != seen
            return True
        if self.dead:
            self.dirty = self.version != seen
            return True
        popup = self.popup
        if popup is None or sip.isdeleted(popup):
            self.dead = True
            self.dirty = self.version != seen
            return True
        if not self.surface and not self.create():
            self.dirty = self.version != seen
            return True
        if not self.configured or self.surface == 0:
            self.dirty = self.version != seen
            return True
        try:
            visible = not popup.isHidden() and not self.hidden and not getattr(popup, "leaving", False)
        except RuntimeError:
            self.dead = True
            self.dirty = self.version != seen
            return True
        if not visible:
            self.hide()
            self.dirty = self.version != seen
            return True
        self.place_from_widget()
        if not self.configured or self.logical_w <= 0 or self.logical_h <= 0:
            self.dirty = self.version != seen
            return True
        if not self._ensure_buffers():
            if not self.dead:
                self.waiting = True
            self.dirty = self.version != seen
            return self.dead
        free = next((one for one in self.buffers if not one["busy"]), None)
        if free is None:
            self.waiting = True
            return False
        img: QImage = free["img"]
        img.fill(0)
        painter = QPainter(img)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.scale(free["w"] / max(1, self.logical_w), free["h"] / max(1, self.logical_h))
            popup.render(painter)
        finally:
            painter.end()
        bits = img.constBits()
        data = bits.asstring(img.sizeInBytes())
        memory = free["mm"]
        if len(data) == len(memory):
            memory[:] = data
        else:
            memory[: len(data)] = data
        free["busy"] = True
        with wire.lock:
            ok = self._send(self.surface, 1, "uii", free["id"], 0, 0) and self._send(self.surface, 2, "iiii", 0, 0, self.logical_w, self.logical_h) and self._send(self.surface, 6)
            if not ok:
                self.dead = True
                self.dirty = self.version != seen
                return True
        self.visible = True
        self.dirty = self.version != seen
        return True


class Host(QObject):
    """Owns the layer surfaces of the bar and feeds the Qt widgets with input."""

    _wake = pyqtSignal()

    def __init__(self, desk: Any):
        super().__init__()
        self.desk = desk
        self.wire = desk.wire
        self.app = QApplication.instance()
        self.surfaces: dict[int, Surface] = {}
        self.popups: dict[int, PopupSurface] = {}
        self.by_surface: dict[int, Surface] = {}
        self.events: queue.Queue[tuple[Any, ...]] = queue.Queue()
        self.pointer = 0
        self.keyboard = 0
        self.keyboard_surface = 0
        self.keys: Any = None
        self.key_mods = (0, 0, 0, 0)
        self.entered = 0
        self.pointer_x = 0.0
        self.pointer_y = 0.0
        self.pointer_at: QPoint | None = None
        self.buttons = Qt.MouseButton.NoButton
        self.grab: Any = None
        self.hover: Any = None
        self.retired: list[Any] = []  # shared memory still owned by a closed connection, released at stop
        self.last_click: tuple[int, int, float, float] = (0, 0, 0.0, 0.0)
        self.dirty = True
        self.filters: dict[int, Any] = {}  # id -> widget, so ids are never reused while watched
        self.roots: dict[int, int] = {}  # id(widget) -> id(bar or popup it belongs to)
        self.watcher = _Dirty(self)
        self._wake_lock = threading.Lock()
        self._woken = False
        self._wake.connect(self._woken_up)
        # One single-shot frame timer: it only runs when something actually changed.
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._render)
        wire = self.wire
        if wire is None or wire.closed:
            raise OSError("the Wayland connection is closed")
        try:
            if "wp_viewporter" in wire.there and not getattr(wire, "viewporter", 0):
                wire.viewporter = wire._bind("wp_viewporter", 1)
            else:
                wire.viewporter = getattr(wire, "viewporter", 0)
            if "wp_fractional_scale_manager_v1" in wire.there and not getattr(wire, "fractional", 0):
                wire.fractional = wire._bind("wp_fractional_scale_manager_v1", 1)
            else:
                wire.fractional = getattr(wire, "fractional", 0)
            with wire.lock:
                if not wire.closed and wire.seat:
                    self.pointer = wire._new(self._pointer_event, "wl_pointer")
                    self.keyboard = wire._new(self._keyboard_event, "wl_keyboard")
                    wire._say(wire.seat, 0, "u", self.pointer)  # wl_seat.get_pointer
                    wire._say(wire.seat, 1, "u", self.keyboard)  # wl_seat.get_keyboard
        except (Closed, OSError) as error:
            raise OSError(str(error)) from error
        STATE.update({
            "active": True, "renderer": "Wayland layer-shell (wl_shm) with Qt Widgets", "popup_renderer": "Wayland layer-shell (anchored, native)",
            "popups": 0, "keyboard": "waiting for keymap", "last_error": "",
        })  # fmt: skip
        log.info("Native Wayland bar host ready (layer shell, viewporter=%s, fractional=%s)", bool(wire.viewporter), bool(wire.fractional))

    def _all_surfaces(self) -> list[Surface]:
        return [*self.surfaces.values(), *self.popups.values()]

    def error(self, text: str) -> None:
        STATE["last_error"] = text
        log.warning("Native bar: %s", text)

    # ---- waking the Qt thread from protocol threads

    def notify(self) -> None:
        """Thread-safe, coalesced wake-up. Many pointer events become one queued signal."""
        with self._wake_lock:
            if self._woken:
                return
            self._woken = True
        try:
            self._wake.emit()
        except RuntimeError:
            pass

    def _woken_up(self) -> None:
        with self._wake_lock:
            self._woken = False
        self._drain()
        self._schedule()

    def _schedule(self) -> None:
        if (self.surfaces or self.popups) and any(s.dirty for s in self._all_surfaces()):
            if not self.timer.isActive():
                self.timer.start()

    # ---- bars

    def add(self, bar: Any) -> None:
        key = id(bar)
        if key in self.surfaces:
            return
        surface = Surface(self, bar)
        self.surfaces[key] = surface
        STATE["surfaces"] = len(self.surfaces)
        surface.touch()
        self.dirty = True
        self._watch(bar, key)
        self._schedule()
        if not surface.create():
            # The output may not be known yet; try again when the protocol has said its name
            if not surface.dead:
                QTimer.singleShot(400, lambda s=surface: self._retry(s))

    def _retry(self, surface: Surface) -> None:
        if surface.dead or surface.surface or surface.bar is None or id(surface.bar) not in self.surfaces:
            return
        if not surface.create() and not surface.dead:
            QTimer.singleShot(400, lambda s=surface: self._retry(s))

    def remove(self, bar: Any) -> None:
        for key, popup_surface in list(self.popups.items()):
            if popup_surface.bar is not bar:
                continue
            popup = popup_surface.widget
            self.remove_popup(popup)
            if popup is not None and not sip.isdeleted(popup):
                try:
                    leave = getattr(popup, "leave", None)
                    if callable(leave):
                        leave()
                    else:
                        popup.hide()
                except (RuntimeError, AttributeError):
                    pass
        surface = self.surfaces.pop(id(bar), None)
        if surface is None:
            return
        self._unwatch(bar)
        if surface.surface:
            self.by_surface.pop(surface.surface, None)
        surface.bar = None
        surface.widget = None
        surface.close()
        STATE["surfaces"] = len(self.surfaces)
        if not self.surfaces and not self.popups:
            self.timer.stop()

    def bar_changed(self, bar: Any) -> None:
        surface = self.surfaces.get(id(bar))
        if surface is not None:
            surface.sync_props()
            surface.touch()
        for popup_surface in list(self.popups.values()):
            if popup_surface.bar is bar and popup_surface.widget is not None and not sip.isdeleted(popup_surface.widget):
                try:
                    popup_surface.widget.sit()
                except RuntimeError:
                    pass
        self._schedule()

    # ---- popups

    def add_popup(self, popup: Any, bar: Any) -> None:
        """Shows a Qt popup as an anchored Wayland layer surface instead of an Xwayland window."""
        key = id(popup)
        if key in self.popups:
            return
        if bar is None or self.wire is None or self.wire.closed:
            return
        surface = PopupSurface(self, popup, bar)
        self.popups[key] = surface
        surface.place_from_widget()
        STATE["popups"] = len(self.popups)
        surface.touch()
        self.dirty = True
        self._watch(popup, key)
        try:
            popup.destroyed.connect(lambda *_, k=key: self._popup_destroyed(k))
        except (RuntimeError, TypeError):
            pass
        self._schedule()
        if not surface.create() and not surface.dead:
            QTimer.singleShot(200, lambda s=surface, k=key: self._retry_popup(k, s))

    def _popup_destroyed(self, key: int) -> None:
        """The Qt popup was deleted by someone else: let its layer surface and buffers go too."""
        surface = self.popups.pop(key, None)
        if surface is None:
            return
        self._unwatch_id(key)
        if surface.surface:
            self.by_surface.pop(surface.surface, None)
        surface.widget = None
        surface.popup = None
        surface.close()
        STATE["popups"] = len(self.popups)
        if not self.surfaces and not self.popups:
            self.timer.stop()

    def _retry_popup(self, key: int, surface: PopupSurface) -> None:
        if surface.dead or surface.surface or self.popups.get(key) is not surface:
            return
        if surface.widget is None or sip.isdeleted(surface.widget):
            self.popups.pop(key, None)
            surface.close()
            STATE["popups"] = len(self.popups)
            return
        if not surface.create() and not surface.dead:
            QTimer.singleShot(200, lambda s=surface, k=key: self._retry_popup(k, s))

    def move_popup(self, popup: Any) -> None:
        surface = self.popups.get(id(popup))
        if surface is None or surface.widget is None or sip.isdeleted(popup):
            return
        surface.place_from_widget()
        surface.touch()
        self._schedule()

    def remove_popup(self, popup: Any) -> None:
        key = id(popup)
        surface = self.popups.pop(key, None)
        if surface is None:
            return
        self._unwatch(popup)
        if surface.surface:
            self.by_surface.pop(surface.surface, None)
        surface.widget = None
        surface.popup = None
        surface.close()
        STATE["popups"] = len(self.popups)
        if not self.surfaces and not self.popups:
            self.timer.stop()

    def stop(self) -> None:
        self.timer.stop()
        for key in list(self.popups):
            surface = self.popups.pop(key)
            if surface.widget is not None:
                self._unwatch(surface.widget)
            surface.widget = None
            surface.popup = None
            surface.close()
            if surface.retiring:
                self.retired.extend(surface.retiring)
                surface.retiring.clear()
        for key in list(self.surfaces):
            surface = self.surfaces.pop(key)
            if surface.bar is not None:
                self._unwatch(surface.bar)
            surface.bar = None
            surface.widget = None
            surface.close()
            if surface.retiring:
                self.retired.extend(surface.retiring)
                surface.retiring.clear()
        self.by_surface.clear()
        self.keyboard_surface = 0
        self.keyboard = self.pointer = 0
        if self.keys is not None:
            try:
                self.keys.close()
            except Exception:
                pass
            self.keys = None
        STATE["active"] = False
        STATE["surfaces"] = 0
        STATE["popups"] = 0
        STATE["keyboard"] = ""

    def release(self) -> None:
        """After the Wayland connection is closed nobody reads the old buffers: let their memory go."""
        for mm in self.retired:
            try:
                mm.close()
            except (OSError, BufferError):
                pass
        self.retired.clear()

    # ---- painting

    def _unwatch(self, root: Any) -> None:
        self._unwatch_id(id(root))

    def _unwatch_id(self, root_id: int) -> None:
        for key, widget in list(self.filters.items()):
            owner = self.roots.get(key, key)
            if owner != root_id and key != root_id:
                continue
            self.filters.pop(key, None)
            self.roots.pop(key, None)
            try:
                widget.removeEventFilter(self.watcher)
            except RuntimeError:
                pass

    def _watch(self, root: Any, owner: int | None = None) -> None:
        if owner is None:
            owner = id(root)
        try:
            items = [root, *root.findChildren(QWidget)]
        except RuntimeError:
            return
        for widget in items:
            key = id(widget)
            if key in self.filters:
                continue
            self.filters[key] = widget
            self.roots[key] = owner
            try:
                widget.installEventFilter(self.watcher)
                widget.destroyed.connect(lambda _=None, k=key: (self.filters.pop(k, None), self.roots.pop(k, None)))
            except (RuntimeError, TypeError):
                self.filters.pop(key, None)
                self.roots.pop(key, None)

    def _render(self) -> None:
        self._drain()
        pending = False
        for key, surface in list(self.surfaces.items()):
            if surface.bar is None or id(surface.bar) != key:
                continue
            if not surface.dirty:
                continue
            surface.waiting = False
            if not surface.render():
                pending = True
        for key, popup_surface in list(self.popups.items()):
            if popup_surface.widget is None or id(popup_surface.widget) != key:
                continue
            if popup_surface.dead:
                # The compositor closed the layer surface or the connection died: let the Qt popup go too.
                widget = popup_surface.widget
                if not sip.isdeleted(widget):
                    try:
                        leave = getattr(widget, "leave", None)
                        if callable(leave):
                            leave()
                        else:
                            widget.hide()
                    except RuntimeError:
                        pass
                if self.popups.get(key) is popup_surface:
                    self.popups.pop(key, None)
                    self._unwatch_id(key)
                    if popup_surface.surface:
                        self.by_surface.pop(popup_surface.surface, None)
                    popup_surface.widget = None
                    popup_surface.popup = None
                    popup_surface.close()
                    STATE["popups"] = len(self.popups)
                continue
            if not popup_surface.dirty:
                continue
            popup_surface.waiting = False
            if not popup_surface.render():
                pending = True
        self.dirty = pending or any(s.dirty for s in self._all_surfaces())
        if self.dirty and not self.timer.isActive():
            self.timer.start()

    # ---- pointer events from the protocol thread

    def _queue(self, item: tuple[Any, ...]) -> None:
        self.events.put(item)
        self.notify()

    def _pointer_event(self, op: int, args: Any) -> None:
        if op == 0:  # enter(serial, surface, x, y)
            args.u()
            surface = args.u()
            x, y = _fixed(args.i()), _fixed(args.i())
            self.entered = surface
            self.pointer_x, self.pointer_y = x, y
            self._queue(("enter", surface, x, y))
        elif op == 1:  # leave(serial, surface)
            args.u()
            surface = args.u()
            if surface == self.entered:
                self.entered = 0
            self._queue(("leave", surface))
        elif op == 2:  # motion(time, x, y)
            args.u()
            x, y = _fixed(args.i()), _fixed(args.i())
            self.pointer_x, self.pointer_y = x, y
            self._queue(("motion", self.entered, x, y))
        elif op == 3:  # button(serial, time, button, state)
            args.u(), args.u()
            code, state = args.u(), args.u()
            self._queue(("button", self.entered, code, state, self.pointer_x, self.pointer_y))
        elif op == 4:  # axis(time, axis, value)
            args.u()
            axis = args.u()
            value = _fixed(args.i())
            self._queue(("axis", self.entered, axis, value, self.pointer_x, self.pointer_y))

    def _keyboard_event(self, op: int, args: Any) -> None:
        if op == 0:  # keymap(format, fd, size)
            args.u()
            fd = args.h()
            size = args.u()
            data = b""
            try:
                if fd >= 0:
                    while len(data) < size:
                        part = os.read(fd, min(65536, size - len(data)))
                        if not part:
                            break
                        data += part
            except OSError:
                pass
            finally:
                if fd >= 0:
                    try:
                        os.close(fd)
                    except OSError:
                        pass
            self._queue(("keymap", data))
        elif op == 1:  # enter(serial, surface, keys)
            args.u()
            surface = args.u()
            args.a()
            self.keyboard_surface = surface
            self._queue(("kbfocus", surface, True))
        elif op == 2:  # leave(serial, surface)
            args.u()
            surface = args.u()
            if surface == self.keyboard_surface:
                self.keyboard_surface = 0
            self._queue(("kbfocus", surface, False))
        elif op == 3:  # key(serial, time, key, state)
            args.u(), args.u()
            code, state = args.u(), args.u()
            self._queue(("key", self.keyboard_surface, code, state))
        elif op == 4:  # modifiers(serial, depressed, latched, locked, group)
            args.u()
            depressed, latched, locked, group = args.u(), args.u(), args.u(), args.u()
            self.key_mods = (depressed, latched, locked, group)
            self._queue(("mods", depressed, latched, locked, group))

    # ---- input in the Qt thread

    def _drain(self) -> None:
        while True:
            try:
                item = self.events.get_nowait()
            except queue.Empty:
                return
            try:
                if item[0] in ("keymap", "mods", "kbfocus", "key"):
                    self._handle_key(item)
                else:
                    self._handle(item)
            except RuntimeError:
                continue
            except Exception:
                log.warning("An event could not be given to the bar", exc_info=True)

    def _surface_of(self, surface_id: int) -> Surface | None:
        surface = self.by_surface.get(surface_id)
        if surface is None or surface.surface != surface_id:
            surface = None
            for one in self._all_surfaces():
                if one.surface == surface_id:
                    surface = one
                    self.by_surface[surface_id] = one
                    break
        return surface

    def _handle(self, item: tuple[Any, ...]) -> None:
        kind = item[0]
        surface = self._surface_of(item[1])
        if surface is None or surface.widget is None or sip.isdeleted(surface.widget):
            return
        bar = surface.widget
        if surface.dead:
            return
        try:
            if bar.isHidden():
                return
        except RuntimeError:
            return
        if kind == "leave":
            if self._set_hover(None, bar):
                surface.touch()
                self._schedule()
            self.pointer_at = None
            return
        if kind in ("enter", "motion"):
            x, y = float(item[2]), float(item[3])
        elif kind == "button":
            code, state = int(item[2]), int(item[3])
            x, y = float(item[4]), float(item[5])
        elif kind == "axis":
            axis, value = int(item[2]), float(item[3])
            x, y = float(item[4]), float(item[5])
        else:
            return
        self.pointer_at = QPoint(int(bar.x() + x), int(bar.y() + y))
        before = self.hover
        if kind == "enter":
            self._move(bar, x, y)
        elif kind == "motion":
            self._move(bar, x, y)
        elif kind == "button":
            self._button(bar, code, state, x, y, isinstance(surface, PopupSurface) and bool(getattr(surface.widget, "wants_keyboard", True)))
        elif kind == "axis":
            self._axis(bar, axis, value, x, y)
        # Moving over the same widget changes nothing on screen by itself: repaint only when the
        # hovered widget changed or a click/wheel may have altered it. Dragging still repaints
        # through the widgets' own update() calls, which the event filter sees.
        if self.hover is not before or kind in ("button", "axis"):
            surface.touch()
            self._schedule()

    def hovered(self, root: Any) -> bool:
        """Whether the forwarded pointer is over this widget (or one of its children)."""
        hover = self.hover
        if hover is None or root is None:
            return False
        try:
            return hover is root or root.isAncestorOf(hover)
        except RuntimeError:
            return False

    def _popup_of_surface(self, surface_id: int) -> PopupSurface | None:
        surface = self.by_surface.get(surface_id)
        if surface is None or surface.surface != surface_id:
            surface = next((one for one in self.popups.values() if one.surface == surface_id), None)
            if surface is not None:
                self.by_surface[surface_id] = surface
        return surface if isinstance(surface, PopupSurface) else None

    def _qmods(self) -> Any:
        depressed = self.key_mods[0] if self.key_mods else 0
        mods = Qt.KeyboardModifier.NoModifier
        if depressed & 0x01:
            mods |= Qt.KeyboardModifier.ShiftModifier
        if depressed & 0x04:
            mods |= Qt.KeyboardModifier.ControlModifier
        if depressed & 0x08:
            mods |= Qt.KeyboardModifier.AltModifier
        if depressed & 0x40:
            mods |= Qt.KeyboardModifier.MetaModifier
        return mods

    def _handle_key(self, item: tuple[Any, ...]) -> None:
        kind = item[0]
        if kind == "keymap":
            old, self.keys = self.keys, None
            if old is not None:
                try:
                    old.close()
                except Exception:
                    pass
            try:
                self.keys = wkeys.Keys(item[1] or b"")
            except Exception:
                log.warning("The keyboard map could not be read", exc_info=True)
                self.keys = wkeys.Keys(b"")
            self.keys.set_mods(*self.key_mods)
            STATE["keyboard"] = "xkbcommon" if getattr(self.keys, "xkb", False) else "basic keys"
            log.info("Native popups keyboard ready (%s)", STATE["keyboard"])
            return
        if kind == "mods":
            self.key_mods = (int(item[1]), int(item[2]), int(item[3]), int(item[4]))
            if self.keys is not None:
                self.keys.set_mods(*self.key_mods)
            return
        if kind == "kbfocus":
            surface = self._popup_of_surface(int(item[1]))
            if surface is None or surface.widget is None or sip.isdeleted(surface.widget):
                return
            popup = surface.widget
            if item[2]:  # gained keyboard focus
                self.grab = None
                self.buttons = Qt.MouseButton.NoButton
                return
            leave = getattr(popup, "native_focus_lost", None)
            if leave is not None:
                try:
                    leave()
                except RuntimeError:
                    pass
            return
        if kind == "key":
            surface = self._popup_of_surface(int(item[1]))
            if surface is None or surface.widget is None or sip.isdeleted(surface.widget):
                return
            popup = surface.widget
            if self.keys is None:
                self.keys = wkeys.Keys(b"")
                STATE["keyboard"] = "basic keys"
            if self.keys.mods != self.key_mods:
                self.keys.set_mods(*self.key_mods)
            key, text = self.keys.key(int(item[2]))
            self._deliver_key(popup, key, text, self._qmods(), int(item[3]) == 1)

    def _deliver_key(self, popup: Any, key: int, text: str, mods: Any, pressed: bool) -> None:
        if not key and not text:
            return
        try:
            target = popup.focusWidget()
        except RuntimeError:
            return
        if target is None or sip.isdeleted(target):
            target = popup
        event_type = QEvent.Type.KeyPress if pressed else QEvent.Type.KeyRelease
        widget = target
        tab = key in (0x01000001, 0x01000002)
        while widget is not None:
            try:
                event = QKeyEvent(event_type, int(key), mods, text if pressed else "", False, 1)
                QApplication.sendEvent(widget, event)
                if event.isAccepted() or widget is popup:
                    break
            except RuntimeError:
                return
            if pressed and tab:
                try:
                    if popup.focusNextPrevChild(key == 0x01000001):
                        break
                except RuntimeError:
                    return
            try:
                widget = widget.parentWidget()
            except RuntimeError:
                return
            if widget is not None and widget is not popup and not popup.isAncestorOf(widget):
                return

    def _under(self, bar: Any, x: float, y: float) -> Any:
        try:
            found = bar.childAt(int(x), int(y))
        except (RuntimeError, AttributeError):
            found = None
        return found or bar

    def _local(self, bar: Any, widget: Any, x: float, y: float) -> QPointF:
        if widget is bar:
            return QPointF(x, y)
        try:
            point = widget.mapFrom(bar, QPoint(round(x), round(y)))
            return QPointF(point)
        except (RuntimeError, AttributeError):
            return QPointF(x, y)

    def _global(self, bar: Any, x: float, y: float) -> QPointF:
        try:
            point = bar.mapToGlobal(QPoint(round(x), round(y)))
            return QPointF(point)
        except (RuntimeError, AttributeError):
            return QPointF(bar.x() + x, bar.y() + y)

    def _set_hover(self, widget: Any, bar: Any = None, x: float = 0.0, y: float = 0.0) -> bool:
        if widget is self.hover:
            return False
        old = self.hover
        self.hover = widget
        if old is not None:
            try:
                if bar is not None:
                    ev = QEvent(QEvent.Type.Leave)
                    QApplication.sendEvent(old, ev)
            except RuntimeError:
                pass
        if widget is not None and bar is not None:
            try:
                local, glob = self._local(bar, widget, x, y), self._global(bar, x, y)
                QApplication.sendEvent(widget, QEnterEvent(local, local, glob))
            except RuntimeError:
                pass
        return True

    def _move(self, bar: Any, x: float, y: float) -> None:
        if self.grab is not None:
            target = self.grab
        else:
            target = self._under(bar, x, y)
            self._set_hover(target, bar, x, y)
        if target is None:
            return
        local, glob = self._local(bar, target, x, y), self._global(bar, x, y)
        event = QMouseEvent(QEvent.Type.MouseMove, local, glob, Qt.MouseButton.NoButton, self.buttons, Qt.KeyboardModifier.NoModifier)
        self._send_mouse(bar, target, event, x, y, self.buttons)

    def _button(self, bar: Any, code: int, state: int, x: float, y: float, popup: bool = False) -> None:
        mapping = {
            0x110: Qt.MouseButton.LeftButton,
            0x111: Qt.MouseButton.RightButton,
            0x112: Qt.MouseButton.MiddleButton,
            0x113: Qt.MouseButton.BackButton,
            0x114: Qt.MouseButton.ForwardButton,
        }
        qbutton = mapping.get(code)
        if qbutton is None:
            return
        pressed = state == 1
        now = time.monotonic()
        if pressed:
            target = self._under(bar, x, y)
            self._set_hover(target, bar, x, y)
            self.grab = target
            self.buttons |= qbutton
            if popup:
                self._focus_from(target, bar)
            double = self.last_click[0] == id(target) and self.last_click[1] == int(qbutton.value) and now - self.last_click[2] < 0.4 and abs(x - self.last_click[3]) < 8
            if double:
                kind = QEvent.Type.MouseButtonDblClick
            else:
                kind = QEvent.Type.MouseButtonPress
                self.last_click = (id(target), int(qbutton.value), now, x)
        else:
            target = self.grab or self._under(bar, x, y)
            kind = QEvent.Type.MouseButtonRelease
            self.buttons &= ~qbutton
        if target is None:
            self.grab = None
            return
        local, glob = self._local(bar, target, x, y), self._global(bar, x, y)
        event = QMouseEvent(kind, local, glob, qbutton, self.buttons, Qt.KeyboardModifier.NoModifier)
        self._send_mouse(bar, target, event, x, y, self.buttons)
        if not pressed:
            self.grab = None

    def _focus_from(self, target: Any, root: Any) -> None:
        """A click into a native popup puts keyboard focus on the clicked control (its window is never active on screen)."""
        widget = target
        while widget is not None and widget is not root:
            try:
                if widget.focusPolicy() != Qt.FocusPolicy.NoFocus:
                    widget.setFocus(Qt.FocusReason.MouseFocusReason)
                    return
                widget = widget.parentWidget()
            except RuntimeError:
                return

    def _send_mouse(self, bar: Any, target: Any, event: Any, x: float, y: float, buttons: Any) -> None:
        widget = target
        first = True
        while widget is not None:
            try:
                if widget is not bar and not bar.isAncestorOf(widget):
                    break
                if first:
                    ev = event
                else:
                    local, glob = self._local(bar, widget, x, y), self._global(bar, x, y)
                    ev = QMouseEvent(event.type(), local, glob, event.button(), event.buttons(), event.modifiers())
                QApplication.sendEvent(widget, ev)
                if ev.isAccepted():
                    return
            except RuntimeError:
                return
            first = False
            try:
                widget = widget.parentWidget()
            except RuntimeError:
                return
            if widget is not None and widget is not bar and not bar.isAncestorOf(widget):
                return

    def _axis(self, bar: Any, axis: int, value: float, x: float, y: float) -> None:
        target = self._under(bar, x, y)
        if target is None:
            return
        # Wayland sends 15 units per wheel click; Qt wants 120 per click
        step = int(round(-value * 8))
        angle = QPoint(0, step) if axis == 0 else QPoint(step, 0)
        widget = target
        while widget is not None:
            try:
                if widget is not bar and not bar.isAncestorOf(widget):
                    break
                local, glob = self._local(bar, widget, x, y), self._global(bar, x, y)
                try:
                    ev = QWheelEvent(local, glob, QPoint(), angle, self.buttons, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.ScrollUpdate, False)
                except TypeError:
                    ev = QWheelEvent(local, glob, QPoint(), angle, self.buttons, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.ScrollUpdate, False, Qt.MouseEventSource.MouseEventNotSynthesized)
                QApplication.sendEvent(widget, ev)
                if ev.isAccepted():
                    return
            except RuntimeError:
                return
            try:
                widget = widget.parentWidget()
            except RuntimeError:
                return
            if widget is not None and widget is not bar and not bar.isAncestorOf(widget):
                return
