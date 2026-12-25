"""The windows and desktops of whatever desktop this is: X11 of any kind, KDE and GNOME on Wayland. The others on Wayland are in tiles.py."""

import json
import logging
import os
import re
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from PyQt6.QtCore import QObject, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication, QIcon, QImage, QPixmap

from nebula_bar import bus

log = logging.getLogger("nebula")
OURS = "nebula-taskbar"


@dataclass(eq=False)
class Window:
    hwnd: int
    title: str = ""
    kind: str = ""  # the program, as the desktop calls it
    process_pid: int = 0
    desktop: int = 0  # its number, from 1. 0 is on all of them
    small: bool = False  # minimized
    front: bool = False
    wants: bool = False  # it asks for attention
    whole: bool = False  # fills the screen
    above: bool = False
    box: tuple[int, int, int, int] = (0, 0, 0, 0)
    key: str = ""  # what the desktop itself calls this window
    stuck: bool = False
    out: str = ""  # the screen it is on, from desktops that say it
    class_name: str = field(default="", repr=False)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Window) and self.hwnd == other.hwnd

    def __hash__(self) -> int:
        return self.hwnd


def wayland() -> bool:
    return bool(os.environ.get("WAYLAND_DISPLAY")) or os.environ.get("XDG_SESSION_TYPE") == "wayland"


def session_name() -> str:
    """kde, gnome, xfce, cinnamon, mate, lxqt, sway... or nothing."""
    said = (os.environ.get("XDG_CURRENT_DESKTOP", "") + ":" + os.environ.get("DESKTOP_SESSION", "")).lower()
    names = (
        "kde", "plasma", "cinnamon", "mate", "xfce", "lxqt", "lxde", "budgie", "pantheon", "deepin", "dde", "cosmic", "unity", "hyprland", "niri", "sway", "labwc", "river", "wayfire",
        "enlightenment", "icewm", "openbox", "fluxbox", "bspwm", "awesome", "qtile", "xmonad", "herbstluftwm", "dwm", "i3", "gnome",
    )  # fmt: skip
    words = re.split(r"[^a-z0-9]+", said)
    for name in names:
        if name in words or len(name) > 3 and name in said:
            return {"plasma": "kde", "unity": "gnome", "dde": "deepin"}.get(name, name)
    return ""


class Desk(QObject):
    """What every kind of desktop can do. windows and spaces are always the last ones that were heard of."""

    changed = pyqtSignal()
    _heard = pyqtSignal(object)
    name = "none"
    loose = False  # our own windows have to be ones that nobody manages, see tiles.py
    own_bar = True
    out = ""  # the name of the screen you are on, if the desktop says it

    def pointer(self) -> Any:
        """Where the mouse is, where Qt can't know it."""
        return None

    def __init__(self) -> None:
        super().__init__()
        self.windows: list[Window] = []  # the one on top first
        self.spaces = 1
        self.space = 1  # from 1
        self._heard.connect(self._take)

    def _take(self, news: Any) -> None:
        self.windows, self.spaces, self.space = news
        self.changed.emit()

    def find(self, hwnd: int) -> Window | None:
        return next((w for w in self.windows if w.hwnd == hwnd), None)

    def front(self) -> Window | None:
        return next((w for w in self.windows if w.front), None)

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def activate(self, hwnd: int) -> None: ...
    def minimize(self, hwnd: int) -> None: ...
    def close(self, hwnd: int) -> None: ...
    def go(self, space: int) -> None: ...
    def send(self, hwnd: int, space: int) -> None: ...
    def set_above(self, hwnd: int, on: bool) -> None: ...
    def place(self, hwnd: int, box: tuple[int, int, int, int]) -> None: ...
    def fade(self, hwnd: int, share: float) -> None: ...
    def show_desktop(self) -> None: ...

    def picture(self, hwnd: int, width: int, height: int) -> QImage | None:
        return None

    def icon(self, window: Window) -> QIcon | None:
        return None

    def screenshot(self) -> QImage | None:
        """All screens in one picture, or None when Qt can do it itself."""
        return None

    def paste(self) -> bool:
        """Presses Ctrl and V in the window in front."""
        return False


# ------------------------------------------------ X11


class X11(Desk):
    name = "x11"
    SKIP = ("_NET_WM_WINDOW_TYPE_DOCK", "_NET_WM_WINDOW_TYPE_DESKTOP", "_NET_WM_WINDOW_TYPE_TOOLBAR", "_NET_WM_WINDOW_TYPE_UTILITY", "_NET_WM_WINDOW_TYPE_MENU", "_NET_WM_WINDOW_TYPE_SPLASH", "_NET_WM_WINDOW_TYPE_NOTIFICATION", "_NET_WM_WINDOW_TYPE_DROPDOWN_MENU", "_NET_WM_WINDOW_TYPE_POPUP_MENU", "_NET_WM_WINDOW_TYPE_TOOLTIP")

    def __init__(self) -> None:
        super().__init__()
        from Xlib import X, Xatom, display, error

        self.X, self.Xatom, self.error = X, Xatom, error
        self.d = display.Display()
        self.d.set_error_handler(lambda *_: None)
        self.root = self.d.screen().root
        self.lock = threading.RLock()
        self._atoms: dict[str, int] = {}
        self._blur: tuple[bool, float] = (False, -99.0)
        self._names: dict[int, str] = {}
        self._known: set[int] = set()
        self._icons: dict[int, QIcon | None] = {}
        self._facts: dict[int, tuple[str, int]] = {}
        self._stop = False
        self._wake = threading.Event()
        self._made = False
        self._pictures: dict[int, QImage] = {}

    def forget_caches(self) -> None:
        self._pictures.clear()
        for hwnd in list(self._icons):
            if self.find(hwnd) is None:
                self._icons.pop(hwnd, None)

    # ---- reading

    def atom(self, name: str) -> int:
        if name not in self._atoms:
            self._atoms[name] = self.d.intern_atom(name)
        return self._atoms[name]

    def _atom_name(self, atom: int) -> str:
        if atom not in self._names:
            self._names[atom] = self.d.get_atom_name(atom)
        return self._names[atom]

    def prop(self, window: Any, name: str, kind: int = 0) -> Any:
        try:
            found = window.get_full_property(self.atom(name), kind)
            return found.value if found else None
        except Exception:
            return None

    def text(self, window: Any, name: str) -> str:
        value = self.prop(window, name)
        if value is None:
            return ""
        return value.decode("utf-8", "replace").rstrip("\0") if isinstance(value, bytes) else str(value)

    def _read(self) -> tuple[list[Window], int, int]:
        root = self.root
        order = self.prop(root, "_NET_CLIENT_LIST_STACKING")
        if order is None:
            order = self.prop(root, "_NET_CLIENT_LIST")
        order = list(order if order is not None else [])
        front = self.prop(root, "_NET_ACTIVE_WINDOW")
        front = int(front[0]) if front is not None and len(front) else 0
        count = self.prop(root, "_NET_NUMBER_OF_DESKTOPS")
        now = self.prop(root, "_NET_CURRENT_DESKTOP")
        found = []
        for hwnd in reversed(order):
            window = self.d.create_resource_object("window", hwnd)
            if hwnd not in self._known:
                self._known.add(hwnd)
                try:
                    window.change_attributes(event_mask=self.X.PropertyChangeMask | self.X.StructureNotifyMask)
                except Exception:
                    continue
            state = {self._atom_name(a) for a in (self.prop(window, "_NET_WM_STATE") or [])}
            kinds = {self._atom_name(a) for a in (self.prop(window, "_NET_WM_WINDOW_TYPE") or [])}
            if kinds & set(self.SKIP) or "_NET_WM_STATE_SKIP_TASKBAR" in state:
                continue
            if hwnd not in self._facts:
                try:
                    kind = window.get_wm_class()
                except Exception:
                    kind = None
                pid = self.prop(window, "_NET_WM_PID")
                self._facts[hwnd] = ((kind[1] or kind[0]) if kind else "", int(pid[0]) if pid is not None and len(pid) else 0)
            kind_, pid_ = self._facts[hwnd]
            title = self.text(window, "_NET_WM_NAME") or self.text(window, "WM_NAME")
            if not title and not kind_:
                continue
            space = self.prop(window, "_NET_WM_DESKTOP")
            space = int(space[0]) if space is not None and len(space) else 0
            hints = None
            try:
                hints = window.get_wm_hints()
            except Exception:
                pass
            found.append(
                Window(
                    hwnd,
                    title,
                    kind_,
                    pid_,
                    0 if space >= 0xFFFFFFFF else space + 1,
                    "_NET_WM_STATE_HIDDEN" in state,
                    hwnd == front,
                    "_NET_WM_STATE_DEMANDS_ATTENTION" in state or bool(hints and hints.flags & 256 and hwnd != front),
                    "_NET_WM_STATE_FULLSCREEN" in state,
                    "_NET_WM_STATE_ABOVE" in state,
                    self._box(window),
                )
            )
        self._known &= set(order)
        for old in [h for h in self._facts if h not in order]:
            del self._facts[old]
            self._icons.pop(old, None)
        return found, int(count[0]) if count is not None and len(count) else 1, (int(now[0]) if now is not None and len(now) else 0) + 1

    def _box(self, window: Any) -> tuple[int, int, int, int]:
        """Without the shadow some programs draw around themselves."""
        try:
            size = window.get_geometry()
            spot = window.translate_coords(self.root, 0, 0)
            x, y, w, h = -spot.x, -spot.y, size.width, size.height
            edge = self.prop(window, "_NET_FRAME_EXTENTS")
            if edge is not None and len(edge) == 4:
                x, y, w, h = x - edge[0], y - edge[2], w + edge[0] + edge[1], h + edge[2] + edge[3]
            shade = self.prop(window, "_GTK_FRAME_EXTENTS")
            if shade is not None and len(shade) == 4:
                x, y, w, h = x + shade[0], y + shade[2], w - shade[0] - shade[1], h - shade[2] - shade[3]
            return int(x), int(y), int(w), int(h)
        except Exception:
            return 0, 0, 0, 0

    def start(self) -> None:
        self.root.change_attributes(event_mask=self.X.PropertyChangeMask | self.X.SubstructureNotifyMask)
        with self.lock:
            self._take(self._read())
        threading.Thread(target=self._listen, daemon=True, name="x11").start()

    def _listen(self) -> None:
        import select

        dirty, last = False, 0.0
        while not self._stop:
            try:
                with self.lock:
                    waiting = self.d.pending_events()
                    for _ in range(waiting):
                        event = self.d.next_event()
                        dirty = dirty or event.type in (self.X.PropertyNotify, self.X.ConfigureNotify, self.X.DestroyNotify, self.X.UnmapNotify, self.X.MapNotify)
                        if event.type == self.X.PropertyNotify and event.atom == self._atoms.get("_NET_WM_ICON"):
                            self._icons.pop(event.window.id, None)
                # Many small changes become one look, at most 14 times a second
                if dirty and time.monotonic() - last > 0.07:
                    dirty, last = False, time.monotonic()
                    with self.lock:
                        news = self._read()
                    self._heard.emit(news)
                select.select([self.d.fileno()], [], [], 0.05 if dirty else 1.0)
            except (self.error.ConnectionClosedError, OSError, ValueError):
                log.warning("The X11 connection is gone")
                return
            except Exception:
                log.warning("Could not look at the windows", exc_info=True)
                time.sleep(1)

    def stop(self) -> None:
        self._stop = True

    # ---- doing

    def _ask(self, hwnd: int, what: str, *data: int) -> None:
        from Xlib.protocol import event

        with self.lock:
            window = self.d.create_resource_object("window", hwnd) if hwnd else self.root
            note = event.ClientMessage(window=window, client_type=self.atom(what), data=(32, (list(data) + [0] * 5)[:5]))
            self.root.send_event(note, event_mask=self.X.SubstructureRedirectMask | self.X.SubstructureNotifyMask)
            self.d.flush()

    def activate(self, hwnd: int) -> None:
        window = self.find(hwnd)
        if window and window.desktop and window.desktop != self.space:
            self.go(window.desktop)
        self._ask(hwnd, "_NET_ACTIVE_WINDOW", 2, 0, 0)

    def minimize(self, hwnd: int) -> None:
        self._ask(hwnd, "WM_CHANGE_STATE", 3)

    def close(self, hwnd: int) -> None:
        self._ask(hwnd, "_NET_CLOSE_WINDOW", 0, 2)

    def go(self, space: int) -> None:
        self._ask(0, "_NET_CURRENT_DESKTOP", space - 1, 0)

    def send(self, hwnd: int, space: int) -> None:
        self._ask(hwnd, "_NET_WM_DESKTOP", space - 1 if space else 0xFFFFFFFF, 2)

    def state(self, hwnd: int, name: str, on: bool, other: str = "") -> None:
        self._ask(hwnd, "_NET_WM_STATE", int(on), self.atom(name), self.atom(other) if other else 0, 2)

    def set_above(self, hwnd: int, on: bool) -> None:
        self.state(hwnd, "_NET_WM_STATE_ABOVE", on)

    def place(self, hwnd: int, box: tuple[int, int, int, int]) -> None:
        self.state(hwnd, "_NET_WM_STATE_MAXIMIZED_VERT", False, "_NET_WM_STATE_MAXIMIZED_HORZ")
        with self.lock:
            window = self.d.create_resource_object("window", hwnd)
            left = up = right = down = 0
            edge = self.prop(window, "_NET_FRAME_EXTENTS")
            if edge is not None and len(edge) == 4:
                left, right, up, down = (int(e) for e in edge)
            shade = self.prop(window, "_GTK_FRAME_EXTENTS")
            if shade is not None and len(shade) == 4:
                left, right, up, down = (-int(s) for s in shade)
        x, y, w, h = box
        # Gravity 1 (north west): the place is that of the frame, the size that of what is inside
        spot = (x, y) if left >= 0 else (x + left, y + up)
        self._ask(hwnd, "_NET_MOVERESIZE_WINDOW", 1 | 0xF << 8 | 2 << 12, *(int(v) & 0xFFFFFFFF for v in (*spot, max(80, w - left - right), max(60, h - up - down))))

    def fade(self, hwnd: int, share: float) -> None:
        with self.lock:
            window = self.d.create_resource_object("window", hwnd)
            # The window manager looks at the frame around it, so that one gets it too
            for _ in range(4):
                if share >= 1:
                    window.delete_property(self.atom("_NET_WM_WINDOW_OPACITY"))
                else:
                    window.change_property(self.atom("_NET_WM_WINDOW_OPACITY"), self.Xatom.CARDINAL, 32, [round(0xFFFFFFFF * share)])
                try:
                    above = window.query_tree().parent
                except Exception:
                    break
                if not above or above == self.root or not getattr(above, "id", 0):
                    break
                window = above
            self.d.flush()

    def faded(self, hwnd: int) -> float:
        with self.lock:
            value = self.prop(self.d.create_resource_object("window", hwnd), "_NET_WM_WINDOW_OPACITY")
        return int(value[0]) / 0xFFFFFFFF if value is not None and len(value) else 1.0

    def show_desktop(self) -> None:
        with self.lock:
            now = self.prop(self.root, "_NET_SHOWING_DESKTOP")
        self._ask(0, "_NET_SHOWING_DESKTOP", 0 if now is not None and len(now) and now[0] else 1)

    # ---- pictures

    def icon(self, window: Window) -> QIcon | None:
        """The one the window brings along."""
        if window.hwnd in self._icons:
            return self._icons[window.hwnd]
        made: QIcon | None = None
        with self.lock:
            data = self.prop(self.d.create_resource_object("window", window.hwnd), "_NET_WM_ICON", self.Xatom.CARDINAL)
        if data is not None and len(data) > 2:
            import array

            icon, at = QIcon(), 0
            while at + 2 < len(data):
                wide, high = int(data[at]), int(data[at + 1])
                size = wide * high
                if not 0 < wide <= 1024 or not 0 < high <= 1024 or at + 2 + size > len(data):
                    break
                if wide >= 16:
                    raw = array.array("I", [int(v) & 0xFFFFFFFF for v in data[at + 2 : at + 2 + size]]).tobytes()
                    icon.addPixmap(QPixmap.fromImage(QImage(raw, wide, high, wide * 4, QImage.Format.Format_ARGB32).copy()))
                at += 2 + size
            made = icon if not icon.isNull() else None
        self._icons[window.hwnd] = made
        return made

    def _composite(self) -> bool:
        """Lets the server keep a picture of every window, also of what is behind another one."""
        if not self._made:
            try:
                from Xlib.ext import composite

                self.root.composite_redirect_subwindows(composite.RedirectAutomatic)
                self._made = True
            except Exception:
                log.info("No pictures of windows here", exc_info=True)
                self._made = None  # type: ignore[assignment]
        return bool(self._made)

    def picture(self, hwnd: int, width: int, height: int) -> QImage | None:
        with self.lock:
            if self._made is None or not self._composite():
                return None
            try:
                window = self.d.create_resource_object("window", hwnd)
                top = window
                for _ in range(6):
                    above = top.query_tree().parent
                    if not getattr(above, "id", 0) or above.id == self.root.id:
                        break
                    top = above
                size = top.get_geometry()
                if size.width < 2 or size.height < 2 or top.get_attributes().map_state != self.X.IsViewable:
                    return self._pictures.get(hwnd)
                store = top.composite_name_window_pixmap()
                raw = store.get_image(0, 0, size.width, size.height, self.X.ZPixmap, 0xFFFFFFFF)
                store.free()
            except Exception:
                return self._pictures.get(hwnd)
        data = raw.data if isinstance(raw.data, bytes) else raw.data.encode("latin-1")
        if len(data) < size.width * size.height * 4:
            return None
        image = QImage(data, size.width, size.height, size.width * 4, QImage.Format.Format_RGB32)

        small = image.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation).copy()
        if len(self._pictures) > 60:
            self._pictures.clear()
        self._pictures[hwnd] = small
        return small

    # ---- keys

    def tap(self, *names: str) -> bool:
        from Xlib import XK
        from Xlib.ext import xtest

        with self.lock:
            codes = [self.d.keysym_to_keycode(XK.string_to_keysym(n)) for n in names]
            if not all(codes):
                return False
            for code in codes:
                xtest.fake_input(self.d, self.X.KeyPress, code)
            for code in reversed(codes):
                xtest.fake_input(self.d, self.X.KeyRelease, code)
            self.d.sync()
        return True

    def paste(self) -> bool:
        return self.tap("Control_L", "v")

    def held(self) -> bool:
        with self.lock:
            mask = self.root.query_pointer().mask
        return bool(mask & (self.X.ShiftMask | self.X.ControlMask | self.X.Mod1Mask | self.X.Mod4Mask))

    def alt(self) -> bool:
        with self.lock:
            return bool(self.root.query_pointer().mask & self.X.Mod1Mask)

    # ---- our own bar

    def dock(self, hwnd: int, edge: int, left: int, right: int) -> None:
        """Keeps room for the bar, so that maximized windows stop above it."""
        with self.lock:
            window = self.d.create_resource_object("window", hwnd)
            window.change_property(self.atom("_NET_WM_WINDOW_TYPE"), self.Xatom.ATOM, 32, [self.atom("_NET_WM_WINDOW_TYPE_DOCK")])
            window.change_property(self.atom("_NET_WM_STRUT"), self.Xatom.CARDINAL, 32, [0, 0, 0, edge])
            window.change_property(self.atom("_NET_WM_STRUT_PARTIAL"), self.Xatom.CARDINAL, 32, [0, 0, 0, edge, 0, 0, 0, 0, 0, 0, left, right])
            window.change_property(self.atom("_NET_WM_DESKTOP"), self.Xatom.CARDINAL, 32, [0xFFFFFFFF])
            self.d.flush()

    def others_below(self, mine: set[int], left: int, right: int) -> int:
        """How much room the desktop's own panels take at the bottom of a screen."""
        most = 0
        with self.lock:
            tree = list(self.prop(self.root, "_NET_CLIENT_LIST") or [])
            for hwnd in tree:
                if hwnd in mine:
                    continue
                window = self.d.create_resource_object("window", hwnd)
                strut = self.prop(window, "_NET_WM_STRUT_PARTIAL")
                if strut is not None and len(strut) == 12 and strut[3] and strut[10] < right and strut[11] > left:
                    most = max(most, int(strut[3]))
        return most

    def name_it(self, hwnd: int, name: str) -> None:
        with self.lock:
            self.d.create_resource_object("window", hwnd).set_wm_class(name, name)
            self._facts.pop(hwnd, None)
            self.d.flush()

    def blurs(self) -> bool:
        """KWin says on the root window that it can blur what is behind others."""
        now = time.monotonic()
        if now - self._blur[1] > 5:
            with self.lock:
                atom = self.atom("_KDE_NET_WM_BLUR_BEHIND_REGION")
                try:
                    self._blur = (atom in self.root.list_properties() and clear(), now)
                except Exception:
                    self._blur = (False, now)
        return self._blur[0]

    def blur(self, hwnd: int) -> None:
        with self.lock:
            self.d.create_resource_object("window", hwnd).change_property(self.atom("_KDE_NET_WM_BLUR_BEHIND_REGION"), self.Xatom.CARDINAL, 32, [])
            self.d.flush()

    def mark(self, hwnd: int, *kinds: str) -> None:
        """What kind of window it is, like _NET_WM_WINDOW_TYPE_DESKTOP."""
        with self.lock:
            window = self.d.create_resource_object("window", hwnd)
            window.change_property(self.atom("_NET_WM_WINDOW_TYPE"), self.Xatom.ATOM, 32, [self.atom(k) for k in kinds])
            self.d.flush()


# ------------------------------------------------ KDE on Wayland

_KWIN = """
function look(w) {
    var spaces = workspace.desktops, at = 0;
    if (!w.onAllDesktops && w.desktops.length) { for (var i = 0; i < spaces.length; i++) if (spaces[i].id == w.desktops[0].id) at = i + 1; }
    var g = w.frameGeometry;
    return { key: String(w.internalId), title: String(w.caption), kind: String(w.desktopFileName || w.resourceClass), pid: w.pid, desktop: at, small: w.minimized, front: w.active,
             wants: w.demandsAttention, whole: w.fullScreen, above: w.keepAbove, box: [g.x, g.y, g.width, g.height] };
}
function tell() {
    var all = workspace.stackingOrder, found = [], spaces = workspace.desktops, now = 1;
    for (var i = all.length - 1; i >= 0; i--) { var w = all[i]; if (w.normalWindow || w.dialog) if (!w.skipTaskbar) found.push(look(w)); }
    for (var j = 0; j < spaces.length; j++) if (spaces[j].id == workspace.currentDesktop.id) now = j + 1;
    callDBus("org.nebula.Taskbar", "/Desk", "org.nebula.Taskbar", "Windows", JSON.stringify({ windows: found, spaces: spaces.length, space: now }));
}
var waiting = false;
var timer = new QTimer(); timer.singleShot = true; timer.interval = 60; timer.timeout.connect(tell);
function soon() { timer.start(); }
function join(w) {
    var all = [w.captionChanged, w.minimizedChanged, w.desktopsChanged, w.demandsAttentionChanged, w.fullScreenChanged, w.keepAboveChanged, w.skipTaskbarChanged, w.frameGeometryChanged];
    for (var i = 0; i < all.length; i++) if (all[i]) all[i].connect(soon);
}
workspace.windowList().forEach(join);
workspace.windowAdded.connect(function (w) { join(w); soon(); });
workspace.windowRemoved.connect(soon);
workspace.windowActivated.connect(soon);
workspace.currentDesktopChanged.connect(soon);
workspace.desktopsChanged.connect(soon);
tell();
"""

_ONE = 'var all = workspace.windowList(); for (var i = 0; i < all.length; i++) if (String(all[i].internalId) == "%s") { var w = all[i]; %s }'


class _Told(Desk):
    """A desktop that tells us about its windows in JSON."""

    def _hear(self, text: str) -> None:
        data = json.loads(text)
        windows = []
        for one in data["windows"]:
            key = str(one["key"])
            windows.append(
                Window(
                    abs(hash(key)) & 0x7FFFFFFF or 1, str(one["title"]), str(one["kind"]), int(one["pid"]), int(one["desktop"]), bool(one["small"]), bool(one["front"]),
                    bool(one["wants"]), bool(one["whole"]), bool(one["above"]), tuple(int(v) for v in one["box"]), key, out=str(one.get("out") or ""),  # type: ignore[arg-type]
                )
            )  # fmt: skip
        windows = [w for w in windows if w.kind != OURS + "-bar"]
        self._heard.emit((windows, int(data["spaces"]), int(data["space"])))


class KWin(_Told):
    name = "kwin"

    def __init__(self) -> None:
        super().__init__()
        self._numbers = 0
        self.bus = bus.session()
        self.x = _side_x()

    def start(self) -> None:
        self.bus.serve("/Desk", "org.nebula.Taskbar", Windows=lambda _who, text: self._hear(text))
        self.bus.own("org.nebula.Taskbar")
        self._run(_KWIN, "nebula-windows", keep=True)

    def stop(self) -> None:
        try:
            self.bus.call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript", "s", "nebula-windows", timeout=1)
        except (bus.Gone, OSError):
            pass

    def _run(self, script: str, name: str = "", keep: bool = False) -> None:
        def work() -> None:
            self._numbers += 1
            mine = name or f"nebula-{self._numbers}"
            handle, path = tempfile.mkstemp(".js", "nebula-", os.environ.get("XDG_RUNTIME_DIR") or None)
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                file.write(script)
            try:
                self.bus.call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript", "s", mine)
                number = self.bus.call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "loadScript", "ss", path, mine)[0]
                try:
                    self.bus.call("org.kde.KWin", f"/Scripting/Script{number}", "org.kde.kwin.Script", "run")
                except bus.Gone:
                    self.bus.call("org.kde.KWin", f"/{number}", "org.kde.kwin.Script", "run")  # Plasma 5
                if not keep:
                    self.bus.call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript", "s", mine)
            except (bus.Gone, OSError):
                log.warning("KWin did not do it", exc_info=True)
            finally:
                os.unlink(path)

        threading.Thread(target=work, daemon=True).start()

    def _on(self, hwnd: int, what: str) -> None:
        if window := self.find(hwnd):
            self._run(_ONE % (window.key, what))

    def activate(self, hwnd: int) -> None:
        self._on(hwnd, "w.minimized = false; workspace.activeWindow = w;")

    def minimize(self, hwnd: int) -> None:
        self._on(hwnd, "w.minimized = true;")

    def close(self, hwnd: int) -> None:
        self._on(hwnd, "w.closeWindow();")

    def go(self, space: int) -> None:
        self._run(f"workspace.currentDesktop = workspace.desktops[{space - 1}];")

    def send(self, hwnd: int, space: int) -> None:
        self._on(hwnd, f"w.desktops = [workspace.desktops[{space - 1}]];" if space else "w.onAllDesktops = true;")

    def set_above(self, hwnd: int, on: bool) -> None:
        self._on(hwnd, f"w.keepAbove = {str(on).lower()};")

    def place(self, hwnd: int, box: tuple[int, int, int, int]) -> None:
        x, y, w, h = (int(v) for v in box)
        self._on(hwnd, f"w.setMaximize(false, false); w.frameGeometry = {{ x: {x}, y: {y}, width: {w}, height: {h} }};")

    def fade(self, hwnd: int, share: float) -> None:
        self._on(hwnd, f"w.opacity = {share:.2f};")

    def show_desktop(self) -> None:
        def work() -> None:
            try:
                now = bool(self.bus.all("org.kde.KWin", "/KWin", "org.kde.KWin").get("showingDesktop"))
                self.bus.call("org.kde.KWin", "/KWin", "org.kde.KWin", "showDesktop", "b", not now)
            except (bus.Gone, OSError):
                self._run("workspace.slotToggleShowDesktop();")

        threading.Thread(target=work, daemon=True).start()

    def dock(self, hwnd: int, edge: int, left: int, right: int) -> None:
        if self.x:
            self.x.dock(hwnd, edge, left, right)

    def others_below(self, mine: set[int], left: int, right: int) -> int:
        return 0

    def mark(self, hwnd: int, *kinds: str) -> None:
        if self.x:
            self.x.mark(hwnd, *kinds)

    def screenshot(self) -> QImage | None:
        return _tool_picture(("spectacle", "-b", "-n", "-f", "-o", "{}"))

    def paste(self) -> bool:
        return _type_tool()


# ------------------------------------------------ GNOME on Wayland, through our small extension


class Gnome(_Told):
    name = "gnome"
    WHO, PATH, FACE = "org.gnome.Shell", "/org/nebula/Taskbar", "org.nebula.Taskbar"

    def __init__(self) -> None:
        super().__init__()
        self.bus = bus.session()
        self.x = _side_x()
        self._pictures: dict[int, QImage] = {}
        self._busy: set[int] = set()

    def forget_caches(self) -> None:
        self._pictures.clear()

    @staticmethod
    def there() -> bool:
        try:
            bus.session().call(Gnome.WHO, Gnome.PATH, Gnome.FACE, "Windows", timeout=2)
            return True
        except (bus.Gone, OSError):
            return False

    def start(self) -> None:
        self.bus.hear(lambda _s, _p, _n, body: self._hear(body[0]), self.PATH, self.FACE, "Changed")
        self._hear(self.bus.call(self.WHO, self.PATH, self.FACE, "Windows")[0])

    def _do(self, what: str, hwnd: int = 0, *numbers: float) -> str:
        window = self.find(hwnd) if hwnd else None
        if hwnd and not window:
            return ""
        try:
            return str(self.bus.call(self.WHO, self.PATH, self.FACE, "Do", "ssad", what, window.key if window else "", [float(n) for n in numbers], timeout=6)[0])
        except (bus.Gone, OSError):
            log.warning("GNOME did not do %s", what, exc_info=True)
            return ""

    def _later(self, what: str, hwnd: int = 0, *numbers: float) -> None:
        threading.Thread(target=self._do, args=(what, hwnd, *numbers), daemon=True).start()

    def activate(self, hwnd: int) -> None:
        self._later("activate", hwnd)

    def minimize(self, hwnd: int) -> None:
        self._later("minimize", hwnd)

    def close(self, hwnd: int) -> None:
        self._later("close", hwnd)

    def go(self, space: int) -> None:
        self._later("go", 0, space - 1)

    def send(self, hwnd: int, space: int) -> None:
        self._later("send", hwnd, space - 1)

    def set_above(self, hwnd: int, on: bool) -> None:
        self._later("above", hwnd, int(on))

    def place(self, hwnd: int, box: tuple[int, int, int, int]) -> None:
        self._later("place", hwnd, *box)

    def fade(self, hwnd: int, share: float) -> None:
        self._later("fade", hwnd, share)

    def show_desktop(self) -> None:
        self._later("desktop")

    def paste(self) -> bool:
        return self._do("paste") == "ok"

    def dock(self, hwnd: int, edge: int, left: int, right: int) -> None:
        if self.x:
            self.x.dock(hwnd, edge, left, right)

    def others_below(self, mine: set[int], left: int, right: int) -> int:
        return 0

    def mark(self, hwnd: int, *kinds: str) -> None:
        if self.x:
            self.x.mark(hwnd, *kinds)

    def screenshot(self) -> QImage | None:
        path = self._do("picture")
        if not path or not os.path.exists(path):
            return None
        image = QImage(path)
        os.unlink(path)
        return image if not image.isNull() else None

    def picture(self, hwnd: int, width: int, height: int) -> QImage | None:
        """The last one there is. A newer one comes from GNOME meanwhile, for the next time."""

        def work() -> None:
            path = self._do("picture", hwnd)
            if path and os.path.exists(path):
                image = QImage(path)
                os.unlink(path)
                if not image.isNull():
                    if len(self._pictures) > 40:
                        self._pictures.clear()
                    self._pictures[hwnd] = image.scaled(640, 400, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self._busy.discard(hwnd)

        if hwnd not in self._busy:
            self._busy.add(hwnd)
            threading.Thread(target=work, daemon=True).start()
        old = self._pictures.get(hwnd)
        return old.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation) if old else None


class Side(X11):
    """A Wayland desktop we don't know. Only X11 programs can be seen there."""

    name = "xwayland"

    def screenshot(self) -> QImage | None:
        return _tool_picture(("grim", "{}")) or _portal_picture()

    def paste(self) -> bool:
        return _type_tool()


# ------------------------------------------------ small helpers


def clear() -> bool:
    """Whether windows can be see-through. A plain X11 desktop without a compositor paints that black."""
    if wayland() or _desk is None or not hasattr(_desk, "root"):
        return True
    with _desk.lock:
        owner = _desk.d.get_selection_owner(_desk.atom("_NET_WM_CM_S0"))
    return bool(owner and getattr(owner, "id", 0))


def near(box: tuple[int, int, int, int]) -> QRect:
    """A place as the desktop counts it, in real pixels, as Qt counts it. Every screen starts at the same spot for both."""
    x, y, w, h = box
    if _desk is not None and _desk.name not in ("x11", "xwayland"):
        return QRect(x, y, w, h)  # these count like Qt already
    screens = QGuiApplication.screens()
    best, most = None, -1
    for screen in screens:
        room, much = screen.geometry(), screen.devicePixelRatio()
        wide, high = room.width() * much, room.height() * much
        over = max(0, min(x + w, room.x() + wide) - max(x, room.x())) * max(0, min(y + h, room.y() + high) - max(y, room.y()))
        if over > most:
            best, most = screen, over
    if best is None:
        return QRect(x, y, w, h)
    room, much = best.geometry(), best.devicePixelRatio()
    return QRect(room.x() + round((x - room.x()) / much), room.y() + round((y - room.y()) / much), round(w / much), round(h / much))


def far(room: QRect) -> tuple[int, int, int, int]:
    """The other way round."""
    if _desk is not None and _desk.name not in ("x11", "xwayland"):
        return room.x(), room.y(), room.width(), room.height()
    screen = QGuiApplication.screenAt(room.center()) or QGuiApplication.primaryScreen()
    if not screen:
        return room.x(), room.y(), room.width(), room.height()
    all_, much = screen.geometry(), screen.devicePixelRatio()
    return all_.x() + round((room.x() - all_.x()) * much), all_.y() + round((room.y() - all_.y()) * much), round(room.width() * much), round(room.height() * much)


_side: X11 | None = None


def _side_x() -> X11 | None:
    """Our own windows live in Xwayland, also on a Wayland desktop."""
    global _side
    if _side is None:
        try:
            _side = X11()
        except Exception:
            log.warning("No X11 for our own windows", exc_info=True)
    return _side


def _type_tool() -> bool:
    """Wayland doesn't let programs press keys, unless one of these is installed."""
    import shutil

    for command in (("wtype", "-M", "ctrl", "v", "-m", "ctrl"), ("ydotool", "key", "29:1", "47:1", "47:0", "29:0")):
        if shutil.which(command[0]):
            try:
                if subprocess.run(command, timeout=3, capture_output=True).returncode == 0:
                    return True
            except (OSError, subprocess.SubprocessError):
                continue
    return False


def _tool_picture(command: tuple[str, ...]) -> QImage | None:
    import shutil

    if not shutil.which(command[0]):
        return _portal_picture() if command[0] == "spectacle" else None
    handle, path = tempfile.mkstemp(".png", "nebula-")
    os.close(handle)
    try:
        subprocess.run([part.replace("{}", path) for part in command], timeout=8, capture_output=True)
        image = QImage(path)
        return image if not image.isNull() else None
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        os.unlink(path)


def _portal_picture(choose: bool = False) -> Any:
    """The desktop asks you once whether we may see the screen. With choose it shows its own tool, and False means
    that you changed your mind."""
    from urllib.parse import unquote, urlparse

    try:
        line = bus.session()
        token = f"nebula{int(time.time() * 1000) % 100000000}"
        path = f"/org/freedesktop/portal/desktop/request/{line.name[1:].replace('.', '_')}/{token}"
        done, answer = threading.Event(), {}

        def heard(_s: str, _p: str, _n: str, body: Any) -> None:
            answer["code"], answer["facts"] = body[0], bus.plain(body[1])
            done.set()

        line.hear(heard, path, "org.freedesktop.portal.Request", "Response")
        line.call("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop", "org.freedesktop.portal.Screenshot", "Screenshot", "sa{sv}", "", {"handle_token": ("s", token), "interactive": ("b", choose)}, timeout=10)
        if not done.wait(180 if choose else 40) or answer.get("code") != 0:
            return False if choose else None
        file = unquote(urlparse(str(answer["facts"]["uri"])).path)
        image = QImage(file)
        if not choose:
            os.unlink(file)
        return image if not image.isNull() else None
    except (bus.Gone, OSError, KeyError):
        log.warning("No picture of the screen", exc_info=True)
        return None


_desk: Any = None


def forget_caches() -> None:
    one = _desk
    call = getattr(one, "forget_caches", None) if one is not None else None
    if call is not None:
        call()


def desk() -> Any:
    """The one for this desktop."""
    global _desk
    if _desk is None:
        try:
            if wayland():
                line = bus.session()
                if line.has("org.kde.KWin"):
                    _desk = KWin()
                elif line.has("org.gnome.Shell") and Gnome.there():
                    _desk = Gnome()
                else:
                    from nebula_bar import tiles

                    _desk = tiles.make() or Side()
            else:
                _desk = X11()
            _desk.start()
        except Exception:
            log.exception("The windows of this desktop can't be seen")
            _desk = _desk or Desk()
        log.info("Desktop: %s", _desk.name)
    return _desk


class _Post(QObject):
    said = pyqtSignal(int, object)

    def __init__(self) -> None:
        super().__init__()
        self.said.connect(self._start)

    @staticmethod
    def _start(milliseconds: int, call: Callable[[], Any]) -> None:
        QTimer.singleShot(milliseconds, call)


_post: _Post | None = None


def ready() -> None:
    """In the thread with the windows, before anything calls later."""
    global _post
    _post = _post or _Post()


def later(milliseconds: int, call: Callable[[], Any]) -> None:
    """Does it in the thread with the windows, whoever asks."""
    if _post is None:
        ready()
    _post.said.emit(milliseconds, call)  # type: ignore[union-attr]
