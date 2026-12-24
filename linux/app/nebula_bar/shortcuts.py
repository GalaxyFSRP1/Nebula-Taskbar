"""The keys that work everywhere. X11 gives them to us directly, KDE and GNOME on Wayland through their own services."""

import json
import logging
import os
import select
import threading
import time
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal

from nebula_apps import keys
from nebula_apps.look import art, write_text
from nebula_bar import bus

log = logging.getLogger("nebula")

SYMS = {"enter": "Return", "esc": "Escape", "pageup": "Prior", "pagedown": "Next", "quote": "apostrophe", "printscreen": "Print", "backspace": "BackSpace", "delete": "Delete", "insert": "Insert",
        "tab": "Tab", "home": "Home", "end": "End", "left": "Left", "up": "Up", "right": "Right", "down": "Down", "multiply": "KP_Multiply", "add": "KP_Add", "subtract": "KP_Subtract",
        "decimal": "KP_Decimal", "divide": "KP_Divide", "capslock": "Caps_Lock", "numlock": "Num_Lock", "scrolllock": "Scroll_Lock", "pause": "Pause"}  # fmt: skip
SYMS |= {f"numpad{n}": f"KP_{n}" for n in range(10)} | {f"f{n}": f"F{n}" for n in range(1, 25)}
QT = {"enter": Qt.Key.Key_Return, "esc": Qt.Key.Key_Escape, "space": Qt.Key.Key_Space, "tab": Qt.Key.Key_Tab, "pageup": Qt.Key.Key_PageUp, "pagedown": Qt.Key.Key_PageDown, "quote": Qt.Key.Key_Apostrophe,
      "printscreen": Qt.Key.Key_Print, "backspace": Qt.Key.Key_Backspace, "delete": Qt.Key.Key_Delete, "insert": Qt.Key.Key_Insert, "home": Qt.Key.Key_Home, "end": Qt.Key.Key_End, "left": Qt.Key.Key_Left,
      "up": Qt.Key.Key_Up, "right": Qt.Key.Key_Right, "down": Qt.Key.Key_Down, "grave": Qt.Key.Key_QuoteLeft, "slash": Qt.Key.Key_Slash, "comma": Qt.Key.Key_Comma, "period": Qt.Key.Key_Period,
      "minus": Qt.Key.Key_Minus, "equal": Qt.Key.Key_Equal, "semicolon": Qt.Key.Key_Semicolon, "backslash": Qt.Key.Key_Backslash, "bracketleft": Qt.Key.Key_BracketLeft, "bracketright": Qt.Key.Key_BracketRight,
      "pause": Qt.Key.Key_Pause}  # fmt: skip
QT |= {f"f{n}": Qt.Key(Qt.Key.Key_F1.value + n - 1) for n in range(1, 25)}
_BACK = {v.lower(): k for k, v in SYMS.items()} | {"kp_enter": "enter", "page_up": "pageup", "page_down": "pagedown"}
_CODES = {name: code for code, name in keys.NAMES.items()}


SPARE = {"alt+space": ("win+space", "alt+shift+space", "ctrl+alt+enter"), "alt+grave": ("ctrl+alt+shift+w", "ctrl+alt+shift+grave")}


def sym(name: str) -> str:
    return SYMS.get(name, name)


def held_names(modifiers: Any) -> set[str]:
    return {n for n, m in (("ctrl", Qt.KeyboardModifier.ControlModifier), ("alt", Qt.KeyboardModifier.AltModifier), ("shift", Qt.KeyboardModifier.ShiftModifier), ("win", Qt.KeyboardModifier.MetaModifier)) if modifiers & m}


def code_of(event: Any) -> int:
    """The number of a key as the shortcut page knows it, whatever Shift makes of it."""
    from Xlib import XK

    from nebula_bar.desk import desk

    here = desk()
    side = here if hasattr(here, "root") else getattr(here, "x", None)
    if side and event.nativeScanCode():
        with side.lock:
            symbol = side.d.keycode_to_keysym(event.nativeScanCode(), 0)
        name = (XK.keysym_to_string(symbol) or "") if symbol else ""
        if len(name) != 1 or not name.isalnum():
            name = next((n[3:] for n in dir(XK) if n.startswith("XK_") and getattr(XK, n) == symbol), name) if symbol else name
        name = _BACK.get(name.lower(), name.lower())
        if name in _CODES:
            return _CODES[name]
    return event.key() if 0x30 <= event.key() <= 0x5A else 0


# ------------------------------------------------ the three ways


class _X11:
    def __init__(self, call: Callable[[str], None]):
        from Xlib import X, XK, display

        self.X, self.XK, self.call = X, XK, call
        self.d = display.Display()
        self.root = self.d.screen().root
        self.taken: set[tuple[int, int]] = set()
        self.on: dict[tuple[int, int], str] = {}
        self.lock = threading.RLock()
        self.stop = False
        threading.Thread(target=self._listen, daemon=True).start()

    def _code(self, keys_: str) -> tuple[int, int]:
        *held, last = keys_.split("+")
        code = self.d.keysym_to_keycode(self.XK.string_to_keysym(sym(last)))
        mask = 0
        for name in held:
            mask |= {"ctrl": self.X.ControlMask, "alt": self.X.Mod1Mask, "shift": self.X.ShiftMask, "win": self.X.Mod4Mask}[name]
        return code, mask

    def set(self, wanted: list[str]) -> dict[str, str]:
        """Gives back the state of each: ok, taken or wrong."""
        from Xlib import error

        said = {}
        with self.lock:
            for code, mask in self.on:
                for lock in (0, self.X.LockMask, self.X.Mod2Mask, self.X.LockMask | self.X.Mod2Mask):
                    self.root.ungrab_key(code, mask | lock)
            self.on.clear()
            for keys_ in wanted:
                try:
                    code, mask = self._code(keys_)
                except KeyError:
                    said[keys_] = "wrong"
                    continue
                if not code:
                    said[keys_] = "wrong"
                    continue
                failed = error.CatchError(error.BadAccess)
                for lock in (0, self.X.LockMask, self.X.Mod2Mask, self.X.LockMask | self.X.Mod2Mask):
                    self.root.grab_key(code, mask | lock, True, self.X.GrabModeAsync, self.X.GrabModeAsync, onerror=failed)
                self.d.sync()
                if failed.get_error():
                    said[keys_] = "taken"
                    for lock in (0, self.X.LockMask, self.X.Mod2Mask, self.X.LockMask | self.X.Mod2Mask):
                        self.root.ungrab_key(code, mask | lock, onerror=error.CatchError(error.BadAccess))
                else:
                    said[keys_] = "ok"
                    self.on[(code, mask)] = keys_
            self.d.sync()
        return said

    def _listen(self) -> None:
        down: set[int] = set()
        real = self.X.ControlMask | self.X.Mod1Mask | self.X.ShiftMask | self.X.Mod4Mask
        while not self.stop:
            try:
                with self.lock:
                    events = [self.d.next_event() for _ in range(self.d.pending_events())]
                for i, event in enumerate(events):
                    if event.type == self.X.KeyPress:
                        name = self.on.get((event.detail, event.state & real))
                        if name and event.detail not in down:
                            self.call(name)
                        down.add(event.detail)
                    elif event.type == self.X.KeyRelease:
                        # A key that is held down gives a release and a press at the same moment
                        if not any(e.type == self.X.KeyPress and e.detail == event.detail and e.time - event.time < 3 for e in events[i + 1 :]):
                            down.discard(event.detail)
                    elif event.type == self.X.MappingNotify:
                        self.d.refresh_keyboard_mapping(event)
                select.select([self.d.fileno()], [], [], 1.0)
                if down:
                    time.sleep(0.004)  # so that both halves of a repeated key are here
            except Exception:
                log.warning("The keys can't be heard", exc_info=True)
                return

    def close(self) -> None:
        self.stop = True
        self.set([])


class _KDE:
    WHO, PATH, FACE = "org.kde.kglobalaccel", "/kglobalaccel", "org.kde.KGlobalAccel"

    def __init__(self, call: Callable[[str], None]):
        self.call, self.bus = call, bus.session()
        self.known: dict[str, str] = {}
        self.names: dict[str, str] = {}
        self.bus.hear(self._heard, "", "org.kde.kglobalaccel.Component", "globalShortcutPressed")

    def _heard(self, _s: str, _p: str, _n: str, body: Any) -> None:
        if body[0] == "nebula-taskbar" and body[1] in self.names:
            self.call(self.names[body[1]])

    @staticmethod
    def number(keys_: str) -> int:
        *held, last = keys_.split("+")
        value = QT.get(last)
        code = value.value if value is not None else ord(last.upper()) if len(last) == 1 else 0
        if not code:
            return 0
        for name in held:
            code |= {"ctrl": 0x04000000, "alt": 0x08000000, "shift": 0x02000000, "win": 0x10000000}[name]
        return code

    def set(self, wanted: list[str]) -> dict[str, str]:
        said = {}
        for name in [n for n, k in self.names.items() if k not in wanted]:
            try:
                self.bus.call(self.WHO, self.PATH, self.FACE, "unregister", "ss", "nebula-taskbar", name)
            except bus.Gone:
                pass
            del self.names[name]
        for keys_ in wanted:
            number = self.number(keys_)
            if not number:
                said[keys_] = "wrong"
                continue
            action = "key-" + keys_
            who = ["nebula-taskbar", action, "Nebula Taskbar", keys.said(keys_)]
            try:
                self.bus.call(self.WHO, self.PATH, self.FACE, "doRegister", "as", who)
                # 4: not the one saved from before, 2: it is there now
                try:
                    got = self.bus.call(self.WHO, self.PATH, self.FACE, "setShortcutKeys", "asa(ai)u", who, [([number, 0, 0, 0],)], 6)[0]
                    got = [k[0][0] for k in got if k[0]]
                except bus.Gone:
                    got = list(self.bus.call(self.WHO, self.PATH, self.FACE, "setShortcut", "asaiu", who, [number], 6)[0])
                said[keys_] = "ok" if number in got else "taken"
                if number in got:
                    self.names[action] = keys_
            except (bus.Gone, OSError) as error:
                log.info("KDE did not take %s: %s", keys_, error)
                said[keys_] = "taken"
        return said

    def close(self) -> None:
        for name in self.names:
            try:
                self.bus.call(self.WHO, self.PATH, self.FACE, "setInactive", "as", ["nebula-taskbar", name, "", ""], timeout=1)
            except (bus.Gone, OSError):
                return


class _Gnome:
    def __init__(self, call: Callable[[str], None]):
        from nebula_bar.desk import Gnome

        self.call, self.g = call, Gnome
        self.names: dict[str, str] = {}
        bus.session().hear(lambda _s, _p, _n, body: self.call(self.names[body[0]]) if body[0] in self.names else None, Gnome.PATH, Gnome.FACE, "Key")

    def set(self, wanted: list[str]) -> dict[str, str]:
        self.names = {}
        for keys_ in wanted:
            *held, last = keys_.split("+")
            self.names["".join({"ctrl": "<Control>", "alt": "<Alt>", "shift": "<Shift>", "win": "<Super>"}[h] for h in held) + sym(last)] = keys_
        try:
            good = json.loads(bus.session().call(self.g.WHO, self.g.PATH, self.g.FACE, "Keys", "s", json.dumps(list(self.names)), timeout=8)[0])
        except (bus.Gone, OSError, ValueError):
            return dict.fromkeys(wanted, "taken")
        return {keys_: "ok" if name in good else "taken" for name, keys_ in self.names.items()}

    def close(self) -> None:
        try:
            bus.session().call(self.g.WHO, self.g.PATH, self.g.FACE, "Keys", "s", "[]", timeout=1)
        except (bus.Gone, OSError):
            pass


class _Tiles:
    """Hyprland and Sway: they let us add keys while they run, and tell us about each press. Your own keys there always win."""

    def __init__(self, call: Callable[[str], None], here: Any):
        self.here, self.on = here, {}  # type: ignore[var-annotated]
        self.lock = threading.Lock()
        here.key_news(call)
        here._reloaded = self._again

    def _again(self) -> None:
        with self.lock:
            self.on = {}
        if now is not None:
            now.stamp = None  # set again at the next look

    def set(self, wanted: list[str]) -> dict[str, str]:
        said, ready = {}, {}
        for keys_ in wanted:
            *held, last = keys_.split("+")
            try:
                ready[keys_] = (held, sym(last))
            except KeyError:
                said[keys_] = "wrong"
        with self.lock:
            try:
                said |= self.here.set_keys(ready, self.on)
            except (OSError, ValueError):
                log.warning("The desktop took no keys", exc_info=True)
                return dict.fromkeys(wanted, "taken")
            self.on = {k: ready[k] for k, s in said.items() if s == "ok"}
        return said

    def close(self) -> None:
        self.set([])


# ------------------------------------------------ which keys, and what happens


class Shortcuts(QObject):
    pressed = pyqtSignal(str)

    def __init__(self, act: Callable[[str, str], None]):
        """act(kind, what): bar and "part/action", or own and what the file says."""
        super().__init__()
        self.act = act
        self.actions: dict[str, tuple[str, str]] = {}
        self.stamp: Any = None
        self.paused = False
        self.search = "alt+space"
        self.lost: list[str] = []  # keys another program has
        self.way: Any = None
        self.pressed.connect(self._do)
        from nebula_bar.desk import desk, wayland

        here = desk()
        try:
            if getattr(here, "keys", False):
                self.way = _Tiles(self.pressed.emit, here)
            elif here.name == "gnome":
                self.way = _Gnome(self.pressed.emit)
            elif wayland():
                if bus.session().has("org.kde.kglobalaccel") or here.name == "kwin":
                    self.way = _KDE(self.pressed.emit)
            else:
                self.way = _X11(self.pressed.emit)
        except Exception:
            log.warning("No shortcuts on this desktop", exc_info=True)
        self.tick = QTimer(self)
        self.tick.setInterval(1200)
        self.tick.timeout.connect(self.look)
        self.tick.start()
        self.look()

    def _stamp(self) -> tuple[Any, ...]:
        from nebula_apps import choices, win

        found: list[Any] = [win.reg_get(win.OWN_KEY, n, 0) for n in ("Clips", "OurApps", "PrintKey", "AltTab", "ShotKey")]
        for path in (art("keys.json"), keys._file(), choices._config()):
            try:
                found.append(os.stat(path).st_mtime_ns)
            except OSError:
                found.append(0)
        return tuple(found)

    def look(self) -> None:
        """Your changes work a second later."""
        if self.paused or not self.way or (now := self._stamp()) == self.stamp:
            return
        self.stamp = now
        self.set()

    def set(self) -> None:
        from nebula_apps import win

        wanted: dict[str, tuple[str, str]] = {}
        bar_rows, own_rows, twice = [], [], []
        own = keys.own()
        for one in own:
            if keys.refused(one.keys):
                own_rows.append((one.keys, "wrong"))
            elif one.keys in wanted:
                own_rows.append((one.keys, "twice"))
            else:
                wanted[one.keys] = ("own", one.what)
                own_rows.append((one.keys, ""))
        for one in keys.bar(plain=True):
            if not one.keys:
                continue
            if one.keys in wanted:
                twice.append((one.name, one.keys))
                continue
            wanted[one.keys] = ("bar", one.name)
            bar_rows.append((one.name, one.keys))
        for keys_, name, what in (("win+v", "Clips", "clips"), ("win+e", "OurApps", "files"), ("win+i", "OurApps", "settings"), ("win+r", "OurApps", "runbox"), ("win+period", "OurApps", "emoji"), ("ctrl+shift+esc", "OurApps", "tasks"), ("printscreen", "PrintKey", "shot"), ("ctrl+printscreen", "PrintKey", "shot screen")):
            if win.reg_get(win.OWN_KEY, name, 0) and keys_ not in wanted:
                wanted[keys_] = ("own", "nebula:" + what)
        if win.reg_get(win.OWN_KEY, "ShotKey", 1) and "win+shift+s" not in wanted:
            wanted["win+shift+s"] = ("own", "nebula:shot")
        if isinstance(self.way, _X11) and win.reg_get(win.OWN_KEY, "AltTab", 0):
            wanted |= {"alt+tab": ("switch", "1"), "alt+shift+tab": ("switch", "-1")}
        self.actions = wanted
        order = list(wanted)

        def work() -> None:
            said = self.way.set(order)
            # Most desktops keep Alt+Space for themselves, so the search gets the next best keys
            spare: dict[str, str] = {}
            now = list(order)
            for first in order:
                if said.get(first) != "taken" or wanted[first][0] != "bar":
                    continue
                others = SPARE.get(first) or (() if "shift" in first else ("+".join([*first.split("+")[:-1], "shift", first.split("+")[-1]]),))
                for keys_ in others:
                    if keys_ not in wanted and self.way.set([*now, keys_]).get(keys_) == "ok":
                        self.actions[keys_] = wanted[first]
                        spare[first] = keys_
                        now.append(keys_)
                        break
            self.search = spare.get("alt+space", "alt+space")
            self.lost = [keys.said(k) for k, s in said.items() if s == "taken" and k not in spare and k != "win+shift+s"]
            write_text(art("keys-bar.txt"), "".join(f"bar|{n}|{k}|{said.get(k, 'taken')}|{spare.get(k, '')}|\n" for n, k in bar_rows) + "".join(f"bar|{n}|{k}|twice||\n" for n, k in twice))
            write_text(art("keys-own.txt"), "".join(f"{k}|{s or said.get(k, 'taken')}\n" for k, s in own_rows))

        threading.Thread(target=work, daemon=True).start()

    def _do(self, name: str) -> None:
        if found := self.actions.get(name):
            try:
                self.act(*found)
            except Exception:
                log.exception("%s did not work", name)

    def pause(self, on: bool) -> None:
        self.paused = on
        if on and self.way:
            self.way.set([])
        self.stamp = None

    def close(self) -> None:
        if self.way:
            self.way.close()


now: Shortcuts | None = None


def pause(on: bool) -> None:
    if now:
        now.pause(on)
