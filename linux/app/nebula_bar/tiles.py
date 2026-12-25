"""Wayland desktops besides KDE and GNOME: Hyprland, Sway, niri, and all the others that speak the common words (labwc, river, Wayfire, COSMIC...).

Our windows live in Xwayland there. As windows that nobody manages they stay exactly where we put them, on every desktop."""

import json
import logging
import os
import re
import socket
import struct
import threading
import time
from typing import Any

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QImage

from nebula_bar.desk import OURS, _Told, _portal_picture, _side_x, _tool_picture, _type_tool, later

log = logging.getLogger("nebula")
AWAY = "nebula-small"  # where minimized windows wait on Hyprland


def kind() -> str:
    """Which of them this is, or nothing. Only looks, so it can be asked at any time."""
    if not os.environ.get("WAYLAND_DISPLAY"):
        return ""
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    if os.environ.get("NIRI_SOCKET"):
        return "niri"
    if os.environ.get("SWAYSOCK"):
        return "sway"
    return ""


class Tiles(_Told):
    """What all of them have in common. One thread asks the desktop again after something happened."""

    loose = True  # our windows are not managed there
    own_bar = True  # our bar can stay at its place
    poll_after = 4.0  # safety refresh for desktops whose event stream may miss something

    def __init__(self) -> None:
        super().__init__()
        self.x = _side_x()
        self.out = ""  # the name of the screen you are on
        self.wire: Any = None
        self._stop = False
        self._news = threading.Event()
        self._said = ""
        self._room_wanted: dict[str, int] = {}
        self.reconnects = 0
        self.lost_reason = ""

    def _new_wire(self) -> Any:
        from nebula_bar.wire import Wire

        return Wire(self._news.set, self._wire_lost)

    def _wire_lost(self, reason: str) -> None:
        """Called from the protocol thread once when the compositor closes our connection."""
        if not self._stop:
            self.lost_reason = reason
            self._news.set()

    def _reconnect(self) -> None:
        """Opens the Wayland connection again after the compositor closed it."""
        old, self.wire = self.wire, None
        if old is not None:
            try:
                old.close()
            except OSError:
                pass
        try:
            made = self._new_wire()
        except (OSError, struct.error, ValueError) as error:
            log.warning("Could not reconnect to the desktop: %s", error)
            self._news.set()
            return
        self.wire = made
        self.reconnects += 1
        log.info("Wayland connection restored (reconnect %s)", self.reconnects)
        if self._room_wanted:
            try:
                made.room(dict(self._room_wanted))
            except (OSError, ValueError, KeyError):
                log.debug("Room could not be restored after reconnecting", exc_info=True)

    def start(self) -> None:
        try:
            self.wire = self._new_wire()
        except (OSError, struct.error, ValueError):
            log.warning("No room for the bar can be kept", exc_info=True)
        self.look()
        threading.Thread(target=self._run, daemon=True, name="nebula-desktop").start()
        threading.Thread(target=self._listen, daemon=True, name="nebula-desktop-news").start()

    def stop(self) -> None:
        self._stop = True
        if self.wire:
            try:
                self.wire.close()
            except OSError:
                pass

    def _run(self) -> None:
        while not self._stop:
            live = self.wire is not None and not self.wire.closed
            # news drives updates; without a connection, try again every few seconds
            self._news.wait(self.poll_after if live else 2.0)
            if self._stop:
                return
            time.sleep(0.04)  # several things often happen at once
            self._news.clear()
            if self._stop:
                return
            if self.wire is None or self.wire.closed:
                self._reconnect()
                if self._stop:
                    return
                if self.wire is None or self.wire.closed:
                    continue
            try:
                self.look()
            except (OSError, ValueError, KeyError, TypeError):
                log.info("The desktop did not answer", exc_info=True)
                time.sleep(1)

    def look(self) -> None:
        data = self.read()
        text = json.dumps(data)
        if text != self._said:
            self._said = text
            self._hear(text)

    def read(self) -> dict[str, Any]:
        raise NotImplementedError

    def _listen(self) -> None:
        """Waits for news. Tried again when the line breaks."""
        while not self._stop:
            try:
                self.follow()
            except (OSError, ValueError, KeyError, struct.error):
                log.info("No news from the desktop", exc_info=True)
            self._news.set()
            time.sleep(2)

    def follow(self) -> None:
        time.sleep(3600)

    def _key(self, hwnd: int) -> str:
        window = self.find(hwnd)
        return window.key if window else ""

    def later(self, *work: Any) -> None:
        """Not in the thread with the windows, so that a slow desktop never holds up the bar."""

        def run() -> None:
            try:
                work[0](*work[1:])
            except (OSError, ValueError, KeyError):
                log.warning("The desktop did not do that", exc_info=True)
            self._news.set()

        threading.Thread(target=run, daemon=True).start()

    # ---- our own bar

    def room(self, wanted: dict[str, int]) -> None:
        scaled = {name: round(tall / self.ratio(name)) for name, tall in wanted.items()}
        self._room_wanted = scaled
        if self.wire and not self.wire.closed:
            try:
                self.wire.room(scaled)
            except OSError:
                log.warning("No room for the bar", exc_info=True)

    def ratio(self, name: str) -> float:
        """How many of our pixels one of the desktop is."""
        return 1.0

    def below(self, name: str) -> int:
        """What is at the bottom of this screen already, like Waybar."""
        from nebula_bar import waybar

        return waybar.below(name)

    def pointer(self) -> QPoint | None:
        """Where the mouse is. Xwayland only knows that over its own windows."""
        return None

    def dock(self, hwnd: int, edge: int, left: int, right: int) -> None: ...

    def others_below(self, mine: set[int], left: int, right: int) -> int:
        return 0

    def mark(self, hwnd: int, *kinds: str) -> None:
        if self.x:
            self.x.mark(hwnd, *kinds)

    def shown(self, hwnd: int) -> None:
        """Our bar has just come up."""

    def screenshot(self) -> QImage | None:
        return _tool_picture(("grim", "{}")) or _portal_picture()

    def paste(self) -> bool:
        return _type_tool()

    # ---- shortcuts, where the desktop lets us set them while it runs

    keys = False

    def key_news(self, call: Any) -> None:
        """call(keys) when one is pressed."""
        self._pressed = call

    _pressed: Any = None
    _reloaded: Any = None

    def _reload(self) -> None:
        """You changed your settings there, so ours are gone and have to be set again."""
        if self._reloaded:
            self._reloaded()


def _talk(path: str, text: str, wait: float = 4) -> str:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
        line.settimeout(wait)
        line.connect(path)
        line.sendall(text.encode())
        data = b""
        while part := line.recv(65536):
            data += part
    return data.decode("utf-8", "replace")


# ------------------------------------------------ Hyprland


class Hyprland(Tiles):
    name = "hyprland"
    keys = True
    MODS = {"ctrl": 4, "alt": 8, "shift": 1, "win": 64}
    NAMES = {"ctrl": "CTRL", "alt": "ALT", "shift": "SHIFT", "win": "SUPER"}

    def __init__(self) -> None:
        super().__init__()
        sign = os.environ["HYPRLAND_INSTANCE_SIGNATURE"]
        places = [os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "hypr", sign), os.path.join("/tmp/hypr", sign)]
        self.folder = next((p for p in places if os.path.exists(os.path.join(p, ".socket.sock"))), places[0])
        # Since 0.55 its settings can be written in Lua, and then everything we say has to be Lua too
        self.lua = self.ask("eval local nebula = 1").strip().lower() == "ok"
        self._scale: dict[str, float] = {}
        self._pins: set[str] = set()
        self._before = 0
        self._rule()

    def ask(self, text: str) -> str:
        return _talk(os.path.join(self.folder, ".socket.sock"), text)

    def tell(self, old: str, new: str) -> None:
        said = self.ask(f"dispatch {new if self.lua else old}").strip()
        if said and said != "ok":
            log.info("Hyprland to %s: %s", new if self.lua else old, said)

    def _rule(self) -> None:
        """No border, shadow or animation around our own things."""
        mine = f"^({OURS}-bar)$"
        if self.lua:
            self.ask(f'eval hl.window_rule({{ name = "nebula-taskbar", match = {{ class = "{mine}" }}, float = true, pin = true, border_size = 0, no_shadow = true, no_blur = true, no_anim = true, rounding = 0 }})')
            return
        said = self.ask(f"keyword windowrule match:class {mine}, float on, pin on, border_size 0, no_shadow on, no_blur on, no_anim on, rounding 0").strip()
        if said != "ok":  # before 0.53
            for rule in ("float", "pin", "noborder", "noshadow", "noblur", "noanim", "rounding 0"):
                self.ask(f"keyword windowrulev2 {rule}, class:{mine}")

    def read(self) -> dict[str, Any]:
        clients, screens = json.loads(self.ask("j/clients")), json.loads(self.ask("j/monitors"))
        front = json.loads(self.ask("j/activewindow") or "{}").get("address", "")
        names = {m["id"]: m["name"] for m in screens}
        now = next((m for m in screens if m.get("focused")), screens[0] if screens else {})
        self.out = str(now.get("name") or "")
        self._scale = {m["name"]: float(m.get("scale") or 1) for m in screens}
        self._screens = screens
        found, most = [], 1
        for one in sorted(clients, key=lambda c: c.get("focusHistoryID", 999)):
            title, sort = str(one.get("title") or ""), str(one.get("class") or one.get("initialClass") or "")
            if sort == OURS + "-bar":
                if not one.get("pinned") and one.get("floating") and one["address"] not in self._pins:
                    self._pins.add(one["address"])
                    self.later(self._pin, one["address"], True)
                continue
            if not one.get("mapped", True) or (one.get("xwayland") and one.get("floating") and not title) or sort.lower() == OURS:
                continue  # menus of X11 programs, and our own popups
            space = one.get("workspace") or {}
            number, small = int(space.get("id") or 0), str(space.get("name") or "") == "special:" + AWAY
            most = max(most, number)
            whole = one.get("fullscreen")
            found.append({
                "key": one["address"], "title": title or sort, "kind": sort, "pid": max(0, int(one.get("pid") or 0)), "desktop": max(0, number), "small": small,
                "front": one["address"] == front, "wants": bool(one.get("urgent")), "whole": whole is True or (isinstance(whole, int) and whole >= 2),
                "above": bool(one.get("pinned")), "box": [*one["at"], *one["size"]], "out": names.get(one.get("monitor"), ""),
            })  # fmt: skip
        space = int((now.get("activeWorkspace") or {}).get("id") or 1)
        return {"windows": found, "spaces": min(20, max(most, space, 1)), "space": max(1, space)}

    def follow(self) -> None:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
            line.connect(os.path.join(self.folder, ".socket2.sock"))
            rest = b""
            while not self._stop and (part := line.recv(65536)):
                *lines, rest = (rest + part).split(b"\n")
                for raw in lines:
                    what, _, data = raw.decode("utf-8", "replace").partition(">>")
                    if what == "custom":
                        if data.startswith("nebula:") and self._pressed:
                            self._pressed(data[7:].strip())
                    elif what == "configreloaded":
                        self.later(self._rule)
                        self._reload()
                    else:
                        self._news.set()

    def activate(self, hwnd: int) -> None:
        window = self.find(hwnd)
        if window:
            self.later(self._activate, window.key, window.small)

    def _activate(self, key: str, small: bool) -> None:
        if small:
            self.tell(f"movetoworkspacesilent {self.space},address:{key}", f'hl.dsp.window.move({{ workspace = "{self.space}", follow = false, window = "address:{key}" }})')
        self.tell(f"focuswindow address:{key}", f'hl.dsp.focus({{ window = "address:{key}" }})')
        if small:
            return
        self.tell(f"alterzorder top,address:{key}", f'hl.dsp.window.alter_zorder({{ mode = "top", window = "address:{key}" }})')

    def minimize(self, hwnd: int) -> None:
        """Hyprland can't do that, so they wait on a hidden desktop."""
        if key := self._key(hwnd):
            self.later(self.tell, f"movetoworkspacesilent special:{AWAY},address:{key}", f'hl.dsp.window.move({{ workspace = "special:{AWAY}", follow = false, window = "address:{key}" }})')

    def close(self, hwnd: int) -> None:
        if key := self._key(hwnd):
            self.later(self.tell, f"closewindow address:{key}", f'hl.dsp.window.close({{ window = "address:{key}" }})')

    def go(self, space: int) -> None:
        self.later(self.tell, f"workspace {space}", f'hl.dsp.focus({{ workspace = "{space}" }})')

    def send(self, hwnd: int, space: int) -> None:
        if key := self._key(hwnd):
            self.later(self.tell, f"movetoworkspacesilent {space},address:{key}", f'hl.dsp.window.move({{ workspace = "{space}", follow = false, window = "address:{key}" }})')

    def _float(self, key: str) -> None:
        self.tell(f"setfloating address:{key}", f'hl.dsp.window.float({{ action = "on", window = "address:{key}" }})')

    def _pin(self, key: str, on: bool) -> None:
        # The old word turns it over, so it is only said when it is needed
        self.tell(f"pin address:{key}", f'hl.dsp.window.pin({{ action = "{"on" if on else "off"}", window = "address:{key}" }})')

    def set_above(self, hwnd: int, on: bool) -> None:
        window = self.find(hwnd)
        if not window or window.above == on:
            return

        def work() -> None:
            if on:
                self._float(window.key)
            self._pin(window.key, on)

        self.later(work)

    def place(self, hwnd: int, box: tuple[int, int, int, int]) -> None:
        key = self._key(hwnd)
        if not key:
            return
        x, y, w, h = box

        def work() -> None:
            self._float(key)
            self.tell(f"resizewindowpixel exact {w} {h},address:{key}", f'hl.dsp.window.resize({{ x = {w}, y = {h}, relative = false, window = "address:{key}" }})')
            self.tell(f"movewindowpixel exact {x} {y},address:{key}", f'hl.dsp.window.move({{ x = {x}, y = {y}, relative = false, window = "address:{key}" }})')

        self.later(work)

    def fade(self, hwnd: int, share: float) -> None:
        key = self._key(hwnd)
        if not key:
            return

        def work() -> None:
            for name in ("opacity", "opacity_inactive") if self.lua else ("alpha", "alphainactive", "opacity", "opacity_inactive"):
                self.tell(f"setprop address:{key} {name} {share:.2f}", f'hl.dsp.window.set_prop({{ prop = "{name}", value = "{share:.2f}", window = "address:{key}" }})')

        self.later(work)

    def show_desktop(self) -> None:
        """To an empty desktop, and back again."""
        if any(w.desktop == self.space and not w.small for w in self.windows):
            self._before = self.space
            self.later(self.tell, "workspace empty", 'hl.dsp.focus({ workspace = "empty" })')
        elif self._before:
            self.go(self._before)

    def pointer(self) -> QPoint | None:
        try:
            spot = json.loads(self.ask("j/cursorpos"))
            return QPoint(int(spot["x"]), int(spot["y"]))
        except (OSError, ValueError, KeyError):
            return None

    def ratio(self, name: str) -> float:
        try:
            if json.loads(self.ask("j/getoption xwayland:force_zero_scaling")).get("int"):
                return self._scale.get(name, 1.0)
        except (OSError, ValueError):
            pass
        return 1.0

    def below(self, name: str) -> int:
        """It says where our strip ended up, so the bar sits exactly on it."""
        try:
            strip = next(one for level in json.loads(self.ask("j/layers"))[name]["levels"].values() for one in level if one.get("namespace") == "nebula-taskbar-room")
            screen = next(m for m in self._screens if m["name"] == name)
            wide, high = screen["width"], screen["height"]
            if int(screen.get("transform") or 0) % 2:
                wide, high = high, wide
            end = screen["y"] + high / float(screen.get("scale") or 1)
            return max(0, round((end - strip["y"] - strip["h"]) * self.ratio(name)))
        except (OSError, ValueError, KeyError, StopIteration, AttributeError):
            return super().below(name)

    # ---- shortcuts

    def set_keys(self, wanted: dict[str, tuple[list[str], str]], old: dict[str, tuple[list[str], str]]) -> dict[str, str]:
        """wanted: our name for it -> (what is held, the name of the key). A press comes back as an event, so nothing has to be started."""
        said = {}
        for name, (held, key) in old.items():
            if name not in wanted:
                mods = [self.NAMES[h] for h in held]
                self.ask(f'eval hl.unbind("{" + ".join([*mods, key])}")' if self.lua else f"keyword unbind {' '.join(mods)},{key}")
        try:
            theirs = {(int(b.get("modmask") or 0), str(b.get("key") or "").lower()) for b in json.loads(self.ask("j/binds")) if not str(b.get("arg") or "").startswith("nebula:") and not b.get("submap")}
        except ValueError:
            theirs = set()
        for name, (held, key) in wanted.items():
            if name in old:
                said[name] = "ok"
                continue
            if (sum(self.MODS[h] for h in held), key.lower()) in theirs:
                said[name] = "taken"
                continue
            mods = [self.NAMES[h] for h in held]
            if self.lua:
                answer = self.ask(f'eval hl.bind("{" + ".join([*mods, key])}", hl.dsp.event("nebula:{name}"))')
            else:
                answer = self.ask(f"keyword bind {' '.join(mods)},{key},event,nebula:{name}")
            said[name] = "ok" if answer.strip() == "ok" else "wrong"
        return said


# ------------------------------------------------ Sway


class Sway(Tiles):
    name = "sway"
    keys = True
    NAMES = {"ctrl": "Ctrl", "alt": "Mod1", "shift": "Shift", "win": "Mod4"}

    def __init__(self) -> None:
        super().__init__()
        self.path = os.environ["SWAYSOCK"]
        self._before = 0
        self._places: list[dict[str, Any]] = []
        self._floated: set[str] = set()

    @staticmethod
    def _send(line: socket.socket, kind: int, text: str = "") -> None:
        data = text.encode()
        line.sendall(b"i3-ipc" + struct.pack("=II", len(data), kind) + data)

    @staticmethod
    def _get(line: socket.socket) -> tuple[int, Any]:
        def part(size: int) -> bytes:
            data = b""
            while len(data) < size:
                more = line.recv(size - len(data))
                if not more:
                    raise OSError("Sway hung up")
                data += more
            return data

        head = part(14)
        size, kind = struct.unpack("=II", head[6:])
        return kind, json.loads(part(size) or b"null")

    def ask(self, kind: int, text: str = "") -> Any:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
            line.settimeout(4)
            line.connect(self.path)
            self._send(line, kind, text)
            return self._get(line)[1]

    def tell(self, text: str) -> bool:
        said = self.ask(0, text)
        good = all(one.get("success") for one in said or [{}])
        if not good:
            log.info("Sway to %s: %s", text, said)
        return good

    def read(self) -> dict[str, Any]:
        self._places = self.ask(1)
        found: list[dict[str, Any]] = []
        now = next((p for p in self._places if p.get("focused")), {})
        self.out = str(now.get("output") or "")
        order = [p["name"] for p in self._places]

        def number(name: str) -> int:
            """Those without a number get the one of their place."""
            one = next((p for p in self._places if p["name"] == name), None)
            return 0 if one is None else int(one["num"]) if int(one.get("num") or -1) > 0 else order.index(name) + 1

        def walk(node: dict[str, Any], out: str, space: str) -> None:
            if node.get("type") == "output":
                out = str(node.get("name"))
            elif node.get("type") == "workspace":
                space = str(node.get("name"))
            facts = node.get("window_properties") or {}
            if node.get("type") in ("con", "floating_con") and node.get("pid") and not node.get("nodes"):
                sort, title = str(node.get("app_id") or facts.get("class") or ""), str(node.get("name") or "")
                if not sort.startswith(OURS):
                    box = node.get("rect") or {}
                    small = space == "__i3_scratch"
                    found.append({
                        "key": str(node["id"]), "title": title or sort, "kind": sort, "pid": int(node["pid"]), "desktop": 0 if small or node.get("sticky") else number(space), "small": small,
                        "front": bool(node.get("focused")), "wants": bool(node.get("urgent")), "whole": int(node.get("fullscreen_mode") or 0) > 0, "above": bool(node.get("sticky")),
                        "box": [box.get(k, 0) for k in ("x", "y", "width", "height")], "out": self.out if small else out,
                    })  # fmt: skip
            for child in [*(node.get("nodes") or []), *(node.get("floating_nodes") or [])]:
                walk(child, out, space)

        walk(self.ask(4), "", "")
        found.sort(key=lambda w: not w["front"])
        numbers = [number(n) for n in order]
        return {"windows": found, "spaces": min(20, max([1, *numbers])), "space": number(str(now.get("name"))) or 1}

    def follow(self) -> None:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
            line.connect(self.path)
            self._send(line, 2, '["window", "workspace", "binding", "output"]')
            self._get(line)
            while not self._stop:
                kind, data = self._get(line)
                if kind == 0x80000005:
                    command = str((data.get("binding") or {}).get("command") or "")
                    if command.startswith("nop nebula ") and self._pressed:
                        self._pressed(command[11:].strip().strip('"'))
                    continue
                if kind == 0x80000000 and data.get("change") == "reload":
                    self._reload()
                self._news.set()

    def _do(self, hwnd: int, text: str) -> None:
        if key := self._key(hwnd):
            self.later(self.tell, f"[con_id={key}] {text}")

    def activate(self, hwnd: int) -> None:
        window = self.find(hwnd)
        if not window:
            return
        if window.small:
            back = "" if window.key in self._floated else ", floating disable"
            self._do(hwnd, f"scratchpad show{back}")
        else:
            self._do(hwnd, "focus")

    def minimize(self, hwnd: int) -> None:
        """Sway can't do that, so they wait on its scratchpad."""
        self._floated.discard(self._key(hwnd))

        def floats(node: dict[str, Any], key: str, inside: bool) -> bool:
            if str(node.get("id")) == key:
                return inside
            return any(floats(c, key, inside) for c in node.get("nodes") or []) or any(floats(c, key, True) for c in node.get("floating_nodes") or [])

        def work(key: str) -> None:
            if floats(self.ask(4), key, False):
                self._floated.add(key)
            self.tell(f"[con_id={key}] move scratchpad")

        if key := self._key(hwnd):
            self.later(work, key)

    def close(self, hwnd: int) -> None:
        self._do(hwnd, "kill")

    def go(self, space: int) -> None:
        self.later(self.tell, f"workspace number {space}")

    def send(self, hwnd: int, space: int) -> None:
        self._do(hwnd, f"move container to workspace number {space}")

    def set_above(self, hwnd: int, on: bool) -> None:
        self._do(hwnd, "floating enable, sticky enable" if on else "sticky disable")

    def place(self, hwnd: int, box: tuple[int, int, int, int]) -> None:
        x, y, w, h = box
        self._do(hwnd, f"floating enable, resize set width {w} px height {h} px, move absolute position {x} px {y} px")

    def fade(self, hwnd: int, share: float) -> None:
        self._do(hwnd, f"opacity {share:.2f}")

    def show_desktop(self) -> None:
        if any(w.desktop == self.space and not w.small for w in self.windows):
            self._before = self.space
            used = {int(p.get("num") or 0) for p in self._places}
            self.go(next(n for n in range(1, 100) if n not in used))
        elif self._before:
            self.go(self._before)

    def below(self, name: str) -> int:
        """Since 1.10 it says where our strip ended up."""
        if self.native_bar:
            # Our layer-shell bar reserves its own exclusive zone. The only gap needed is for a
            # Waybar running below it; without one, avoid an IPC round trip just to learn that.
            from nebula_bar import waybar

            return waybar.below(name)
        try:
            screen = next(o for o in self.ask(3) if o.get("name") == name)
            strip = next(s for s in screen["layer_shell_surfaces"] if s.get("namespace") == "nebula-taskbar-room")["extent"]
            high = float(screen["rect"]["height"])
            top = strip["y"] - (screen["rect"]["y"] if strip["y"] >= screen["rect"]["y"] + high else 0)
            return max(0, round(high - top - strip["height"]))
        except (OSError, ValueError, KeyError, TypeError, StopIteration):
            return super().below(name)

    # ---- shortcuts

    def _theirs(self) -> set[str]:
        """The keys in your own settings, so that we never take one of them."""
        try:
            text = str(self.ask(9).get("config") or "")
        except (OSError, ValueError, AttributeError):
            return set()
        words = dict(re.findall(r"^\s*set\s+(\$\w+)\s+(\S+)\s*$", text, re.M))
        folder = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "sway")
        import glob

        for path in re.findall(r"^\s*include\s+(\S+)", text, re.M):
            for file in glob.glob(os.path.join(folder, os.path.expanduser(os.path.expandvars(path)))):
                try:
                    with open(file, encoding="utf-8", errors="replace") as opened:
                        text += "\n" + opened.read()
                except OSError:
                    continue
        words |= dict(re.findall(r"^\s*set\s+(\$\w+)\s+(\S+)\s*$", text, re.M))
        found = set()
        for keys in re.findall(r"^\s*bind(?:sym|code)\s+(?:--\S+\s+)*(\S+)\s", text, re.M):
            for word in sorted(words, key=len, reverse=True):
                keys = keys.replace(word, words[word])
            found.add(self._plain(keys))
        return found

    @staticmethod
    def _plain(keys: str) -> str:
        same = {"control": "ctrl", "alt": "mod1", "super": "mod4"}
        return "+".join(sorted(same.get(k, k) for k in keys.lower().split("+")))

    def set_keys(self, wanted: dict[str, tuple[list[str], str]], old: dict[str, tuple[list[str], str]]) -> dict[str, str]:
        said = {}
        for name, (held, key) in old.items():
            if name not in wanted:
                self.tell("unbindsym " + "+".join([*(self.NAMES[h] for h in held), key]))
        theirs = self._theirs()
        for name, (held, key) in wanted.items():
            keys = "+".join([*(self.NAMES[h] for h in held), key])
            if name in old:
                said[name] = "ok"
            elif self._plain(keys) in theirs:
                said[name] = "taken"
            else:
                said[name] = "ok" if self.tell(f"bindsym --no-warn {keys} nop nebula {name}") else "wrong"
        return said


# ------------------------------------------------ niri


class Niri(Tiles):
    """niri: our bar is a native Wayland layer-shell surface (see native.py). Our apps and popups stay in Xwayland."""

    name = "niri"
    own_bar = True  # set per instance in start() when layer shell answers
    loose = False  # without anybody who manages them, ours would have no place at all
    poll_after = 300.0  # niri's EventStream tells windows, workspaces and outputs; only check rarely
    # niri needs no periodic IPC while the native layer-shell bar sits directly at the screen edge.

    def __init__(self) -> None:
        super().__init__()
        self.path = os.environ["NIRI_SOCKET"]
        self._floats: set[int] = set()
        self._rooms: dict[int, tuple[str, int]] = {}
        self._outputs: dict[str, dict[str, Any]] = {}
        self._host: Any = None
        self._remake_pending = False
        self._remake_lock = threading.Lock()

    @property
    def native_bar(self) -> bool:
        return self._host is not None

    @property
    def host(self) -> Any:
        return self._host

    def start(self) -> None:
        super().start()
        layer = bool(self.wire and getattr(self.wire, "shell", 0) and getattr(self.wire, "maker", 0) and getattr(self.wire, "memory", 0))
        self.own_bar = layer
        from PyQt6.QtWidgets import QApplication

        if layer and QApplication.instance() is not None:
            try:
                from nebula_bar.native import Host

                self._host = Host(self)
            except Exception:
                log.exception("The native bar could not start; Waybar can still be used")
                self.own_bar = False
                self._host = None
        elif layer:
            log.info("No bar application here; only the desktop connection was opened")
        else:
            log.warning("niri did not offer zwlr_layer_shell_v1; the standalone bar is off")

    def _reconnect(self) -> None:
        """The layer surfaces live on the Qt thread, so the whole host is rebuilt there."""
        with self._remake_lock:
            if self._remake_pending or self._stop:
                return
            self._remake_pending = True
        later(0, self._remake_wire)

    def _remake_wire(self) -> None:
        with self._remake_lock:
            self._remake_pending = False
        if self._stop:
            return
        try:
            from nebula_bar import popups

            popups.close()  # native surfaces of the old connection cannot carry on in the new host
        except Exception:
            log.debug("Open popups could not be closed for the reconnect", exc_info=True)
        old_host, self._host = self._host, None
        if old_host is not None:
            try:
                old_host.stop()
            except Exception:
                log.debug("The old native host did not stop cleanly", exc_info=True)
            try:
                old_host.release()
            except Exception:
                pass
        old, self.wire = self.wire, None
        if old is not None:
            try:
                old.close()
            except OSError:
                pass
        try:
            made = self._new_wire()
        except (OSError, struct.error, ValueError) as error:
            log.warning("Could not reconnect to the desktop: %s", error)
            self._news.set()
            return
        self.wire = made
        self.reconnects += 1
        log.info("Wayland connection restored (reconnect %s)", self.reconnects)
        layer = bool(made.shell and made.maker and made.memory)
        self.own_bar = layer
        from PyQt6.QtWidgets import QApplication

        if layer and QApplication.instance() is not None:
            try:
                from nebula_bar.native import Host

                self._host = Host(self)
            except Exception:
                log.exception("The native bar could not start again; popups fall back to XWayland")
                self.own_bar = False
                self._host = None
        from nebula_bar import bar as bars_module

        try:
            current_bars = list(bars_module.bars)
        except Exception:
            current_bars = []
        had_native = any(getattr(one, "_native", False) for one in current_bars)
        if self._host is None and had_native:
            # No new layer host: turn the old bar widgets back into ordinary windows.
            for one in current_bars:
                try:
                    one._native = False
                    one.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
                except Exception:
                    pass
            try:
                if bars_module.all_bars is not None:
                    bars_module.all_bars.again()
            except Exception:
                log.debug("The bars could not be rebuilt as ordinary windows", exc_info=True)
        elif self._host is not None and current_bars and not all(getattr(one, "_native", False) for one in current_bars):
            # They were ordinary windows before the reconnect: build fresh native bars.
            try:
                if bars_module.all_bars is not None:
                    bars_module.all_bars.again()
            except Exception:
                log.debug("The bars could not be rebuilt for the new layer surfaces", exc_info=True)
        elif self._host is not None:
            for one in current_bars:
                try:
                    self._host.add(one)
                    self._host.bar_changed(one)
                except Exception:
                    log.debug("A bar could not be put back on its layer surface", exc_info=True)
        self._news.set()

    def stop(self) -> None:
        host, self._host = self._host, None
        with self._remake_lock:
            self._remake_pending = False
        if host is not None:
            host.stop()
        super().stop()  # closes the Wayland connection
        if host is not None:
            host.release()  # now any buffers the compositor had not released can be freed

    def pointer(self) -> QPoint | None:
        host = self._host
        if host is not None and host.pointer_at is not None:
            return host.pointer_at
        return None

    def ask(self, what: Any) -> Any:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
            line.settimeout(4)
            line.connect(self.path)
            line.sendall(json.dumps(what).encode() + b"\n")
            data = b""
            while not data.endswith(b"\n") and (part := line.recv(65536)):
                data += part
        said = json.loads(data)
        if "Ok" not in said:
            log.info("niri to %s: %s", what, said)
            return {}
        return said["Ok"]

    def tell(self, action: str, **facts: Any) -> None:
        self.ask({"Action": {action: facts}})

    def read(self) -> dict[str, Any]:
        spaces = {s["id"]: s for s in self.ask("Workspaces")["Workspaces"]}
        raw_outputs = self.ask("Outputs")["Outputs"]
        screens = {n: (o.get("logical") or {}) for n, o in raw_outputs.items()}
        self._outputs = {
            n: {
                "logical": dict(o.get("logical") or {}),
                "scale": float(o.get("scale") or 1),
                "transform": o.get("transform") or "Normal",
                "layer_shell_surfaces": list(o.get("layer_shell_surfaces") or []),
            }
            for n, o in raw_outputs.items()
        }
        now = next((s for s in spaces.values() if s.get("is_focused")), {})
        self.out = str(now.get("output") or "")
        found = []
        ours_now: set[int] = set()
        for one in self.ask("Windows")["Windows"]:
            sort, title = str(one.get("app_id") or ""), str(one.get("title") or "")
            if sort.lower() == OURS:
                ours_now.add(int(one["id"]))
                if one["id"] not in self._floats:  # a popup of ours
                    self._floats.add(one["id"])
                    if not one.get("is_floating"):
                        self.later(lambda number=one["id"]: self.tell("MoveWindowToFloating", id=number))
                continue
            space = spaces.get(one.get("workspace_id")) or {}
            screen = screens.get(space.get("output")) or {}
            size = (one.get("layout") or {}).get("window_size") or (0, 0)
            box = [int(screen.get("x") or 0), int(screen.get("y") or 0), int(size[0]), int(size[1])]
            when = one.get("focus_timestamp") or {}
            found.append((-(when.get("secs") or 0), {
                "key": str(one["id"]), "title": title or sort, "kind": sort, "pid": int(one.get("pid") or 0), "desktop": int(space.get("idx") or 0), "small": False,
                "front": bool(one.get("is_focused")), "wants": bool(one.get("is_urgent")), "whole": bool(screen) and tuple(size) == (screen.get("width"), screen.get("height")),
                "above": False, "box": box, "out": str(space.get("output") or ""),
            }))  # fmt: skip
        found.sort(key=lambda w: (not w[1]["front"], w[0]))
        self._floats &= ours_now  # forget windows of ours that were closed
        return {"windows": [w for _, w in found], "spaces": sum(s.get("output") == self.out for s in spaces.values()) or 1, "space": int(now.get("idx") or 1)}

    def follow(self) -> None:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
            line.connect(self.path)
            line.sendall(b'"EventStream"\n')
            rest = b""
            while not self._stop and (part := line.recv(65536)):
                *lines, rest = (rest + part).split(b"\n")
                if any(raw.startswith((b'{"Window', b'{"Workspace', b'{"Outputs')) and not raw.startswith(b'{"WindowFocusTimestamp') for raw in lines):
                    self._news.set()

    def activate(self, hwnd: int) -> None:
        if key := self._key(hwnd):
            self.later(lambda: self.tell("FocusWindow", id=int(key)))

    def close(self, hwnd: int) -> None:
        if key := self._key(hwnd):
            self.later(lambda: self.tell("CloseWindow", id=int(key)))

    def go(self, space: int) -> None:
        self.later(lambda: self.tell("FocusWorkspace", reference={"Index": space}))

    def send(self, hwnd: int, space: int) -> None:
        if key := self._key(hwnd):
            self.later(lambda: self.tell("MoveWindowToWorkspace", window_id=int(key), reference={"Index": space}, focus=False))

    def show_desktop(self) -> None:
        """There is always an empty one at the end."""
        self.go(self.spaces)


# ------------------------------------------------ all the others


class Common(Tiles):
    """labwc, river, Wayfire, COSMIC and whoever else speaks the common words."""

    name = "wayland"

    @staticmethod
    def try_it() -> "Common | None":
        try:
            made = Common()
            made.wire = made._new_wire()
            if made.wire.sees:
                return made
            made.wire.close()
        except (OSError, struct.error, ValueError):
            log.info("This desktop does not speak the common words", exc_info=True)
        return None

    def start(self) -> None:
        self.look()
        threading.Thread(target=self._run, daemon=True).start()

    def read(self) -> dict[str, Any]:
        wire = self.wire
        rows = wire.rows()
        now = next((i for i, s in enumerate(rows, 1) if s.state & 1), 1)
        places = {s.number: i for i, s in enumerate(rows, 1)}
        found = []
        for top in list(wire.tops.values()):
            if top.kind.lower().startswith(OURS) or not (top.title or top.kind):
                continue
            out = next((wire.outs.get(o, "") for o in top.outs), "")
            if 2 in top.states and out:
                self.out = out
            found.append({
                "key": str(top.number), "title": top.title or top.kind, "kind": top.kind, "pid": 0, "desktop": next((places[s] for s in top.spaces if s in places), 0),
                "small": 1 in top.states, "front": 2 in top.states, "wants": False, "whole": 3 in top.states, "above": False, "box": [0, 0, 0, 0], "out": out,
            })  # fmt: skip
        found.sort(key=lambda w: not w["front"])
        return {"windows": found, "spaces": max(1, len(rows)), "space": now}

    def activate(self, hwnd: int) -> None:
        if key := self._key(hwnd):
            self.later(self.wire.activate, int(key))

    def minimize(self, hwnd: int) -> None:
        if key := self._key(hwnd):
            self.later(self.wire.minimize, int(key))

    def close(self, hwnd: int) -> None:
        if key := self._key(hwnd):
            self.later(self.wire.shut, int(key))

    def go(self, space: int) -> None:
        self.later(self.wire.go, space - 1)

    def show_desktop(self) -> None:
        there = [w for w in self.windows if not w.small]
        if there:
            self._hidden = [w.key for w in there]
            self.later(lambda: [self.wire.minimize(int(k)) for k in self._hidden])
        else:
            self.later(lambda: [self.wire.activate(int(k)) for k in reversed(self._hidden)])
            self._hidden = []

    _hidden: list[str] = []


def make() -> Tiles | None:
    """The right one for this desktop, or nothing."""
    made = {"hyprland": Hyprland, "sway": Sway, "niri": Niri}.get(kind())
    if made:
        try:
            return made()
        except (OSError, ValueError, KeyError):
            log.warning("%s did not answer", kind(), exc_info=True)
    return Common.try_it()
