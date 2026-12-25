"""Speaks to a Wayland desktop itself, without any library: which windows are open, which desktops there are, and room for the bar.

wlroots desktops (Sway, labwc, river, Wayfire, Hyprland...), niri and COSMIC all answer to one or more of these."""

import logging
import os
import socket
import struct
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger("nebula")
BOTTOM = 1  # the layer: Waybar and others are one higher, so they get the edge of the screen


class Closed(OSError):
    """The Wayland connection is gone, so nothing may be sent on it anymore."""


class Args:
    """What comes with a message, one after the other."""

    def __init__(self, data: bytes, fds: list[int] | None = None):
        self.data, self.at = data, 0
        self.fds = fds if fds is not None else []

    def u(self) -> int:
        self.at += 4
        return int(struct.unpack_from("=I", self.data, self.at - 4)[0])

    def i(self) -> int:
        self.at += 4
        return int(struct.unpack_from("=i", self.data, self.at - 4)[0])

    def a(self) -> bytes:
        size = self.u()
        part = self.data[self.at : self.at + size]
        self.at += (size + 3) & ~3
        return part

    def s(self) -> str:
        return self.a().rstrip(b"\0").decode("utf-8", "replace")

    def h(self) -> int:
        """A file descriptor sent alongside the message (wl_keyboard.keymap)."""
        return self.fds.pop(0) if self.fds else -1


@dataclass
class Top:
    """A window."""

    number: int
    title: str = ""
    kind: str = ""
    states: set[int] = field(default_factory=set)  # 0 maximized, 1 minimized, 2 in front, 3 fills the screen
    outs: list[int] = field(default_factory=list)
    spaces: list[int] = field(default_factory=list)
    extra: int = 0  # COSMIC has a second object for the same window


@dataclass
class Space:
    number: int
    name: str = ""
    group: int = 0
    spot: tuple[int, ...] = ()
    state: int = 0


@dataclass
class Strip:
    """An invisible bar of the desktop's own kind, which only keeps room for ours."""

    tall: int
    surface: int
    layer: int
    buffer: int = 0


class Wire:
    def __init__(self, heard: Callable[[], None], lost: Callable[[str], None] | None = None):
        self.heard = heard
        self.lost_cb = lost
        self.lock = threading.RLock()
        self.next = 2
        self.there: dict[str, tuple[int, int]] = {}  # name -> number, version
        self.who: dict[int, Callable[[int, Args], None]] = {1: self._display}
        self.names: dict[int, str] = {}  # object number -> a name for messages and error reports
        self.outs: dict[int, str] = {}
        self.out_names: dict[int, int] = {}  # its number in the list -> our object
        self.tops: dict[int, Top] = {}
        self.spaces: dict[int, Space] = {}
        self.groups: dict[int, set[int]] = {}  # group -> screens
        self.strips: dict[int, Strip] = {}
        self.outputs: dict[int, dict[str, Any]] = {}  # wl_output -> name, scale, mode, transform, geometry
        self.errors: list[str] = []
        self.fatal = ""  # the wl_display.error that made the compositor hang up
        self.wanted: dict[str, int] = {}
        self.seat = self.shell = self.maker = self.memory = self.info = self.boss = self.space_boss = 0
        self.wlr = False
        self.closed = False
        self.closing = True  # no reconnect while the first words are still being exchanged
        self.lost = ""  # why the connection ended
        self._announced = False
        self.gone: set[int] = set()  # objects we already sent the protocol's destroy request for
        self._fds: list[int] = []  # descriptors received with messages (keyboard keymap)
        self.last_request = ""
        self.idle_since = 0.0  # when you went away, 0 while you are there
        place = os.environ.get("WAYLAND_DISPLAY") or "wayland-0"
        path = place if place.startswith("/") else os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", place)
        self.line = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.line.settimeout(5)
        try:
            self.line.connect(path)
            self._wait: dict[int, threading.Event] = {}
            self.registry = self._new(self._listed, "wl_registry")
            self._say(1, 1, "u", self.registry)
            self._sync_now()
            self._bind_all()
            self._sync_now()
            self.line.settimeout(None)
            self.closing = False
        except Exception:
            try:
                self.line.close()
            except OSError:
                pass
            raise
        threading.Thread(target=self._read, daemon=True, name="nebula-wayland").start()

    # ---- the line itself

    def _new(self, call: Callable[[int, Args], None] | None = None, label: str = "") -> int:
        """Reserves a new object number. Safe from the Qt thread and the protocol thread at once."""
        with self.lock:
            number, self.next = self.next, self.next + 1
            self.gone.discard(number)
            self.who[number] = call or (lambda _op, _args: None)
            if label:
                self.names[number] = label
            return number

    @property
    def alive(self) -> bool:
        return not self.closed

    def _mark_lost_locked(self, why: str) -> None:
        """Under the lock: remembers why the connection died and closes the socket once."""
        if not self.lost:
            self.lost = why
        self.closed = True
        try:
            self.line.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.line.close()
        except OSError:
            pass

    def _say(self, who: int, op: int, kinds: str = "", *values: Any, file: int = -1, gone_ok: bool = False) -> None:
        if who <= 0:
            raise ValueError("cannot send a request to no object")
        body = b""
        for kind, value in zip(kinds, values, strict=True):
            if kind == "s":
                text = str(value).encode() + b"\0"
                body += struct.pack("=I", len(text)) + text + b"\0" * (-len(text) % 4)
            else:
                body += struct.pack("=i" if kind == "i" else "=I", int(value))
        data = struct.pack("=II", who, (len(body) + 8) << 16 | op) + body
        why = ""
        with self.lock:
            if who in self.gone and not gone_ok:
                return  # a stale callback tried to talk to an object we already destroyed
            if self.closed:
                raise Closed(self.lost or "the Wayland connection is closed")
            self.last_request = f"{self.names.get(who, 'object')} {who} op {op}"
            try:
                if file >= 0:
                    sent = self.line.sendmsg([data], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", file))])
                    data = data[sent:]
                if data:
                    self.line.sendall(data)
            except OSError as error:
                why = f"sending {self.last_request} failed: {error}"
                self._mark_lost_locked(why)
        if why:
            # No destruction request is ever attempted after a broken pipe: the socket is already closed above.
            self._announce(why)
            raise Closed(why)

    def _destroy(self, who: int, op: int = 0, kinds: str = "", *values: Any) -> None:
        """Sends a destroy request once, never on a closed socket and never twice for the same object."""
        if not who:
            return
        with self.lock:
            if who in self.gone:
                return
            self.gone.add(who)
            if self.closed:
                return
            try:
                self._say(who, op, kinds, *values, gone_ok=True)
            except (Closed, OSError, ValueError):
                pass

    _rest = b""

    _anc_size = getattr(socket, "CMSG_SPACE", lambda n: 128)(4 * 8)

    def _take(self) -> bool:
        anc_size = self._anc_size
        flags = getattr(socket, "MSG_CMSG_CLOEXEC", 0)
        data, ancdata, _flags, _address = self.line.recvmsg(65536, anc_size, flags)
        rights = getattr(socket, "SCM_RIGHTS", None)
        for level, kind, cdata in ancdata:
            if rights is not None and level == socket.SOL_SOCKET and kind == rights and len(cdata) >= 4:
                count = len(cdata) // 4
                self._fds.extend(struct.unpack(f"={count}i", cdata[: count * 4]))
        if not data:
            return False
        self._rest += data
        while len(self._rest) >= 8:
            who, much = struct.unpack_from("=II", self._rest)
            size = much >> 16
            if size < 8 or len(self._rest) < size:
                break
            body, self._rest = self._rest[8:size], self._rest[size:]
            if call := self.who.get(who):
                try:
                    call(much & 0xFFFF, Args(body, self._fds))
                except Closed:
                    raise
                except struct.error:
                    log.warning("The desktop said something we don't understand", exc_info=True)
                except Exception:
                    log.warning("A message from the desktop could not be handled", exc_info=True)
        return True

    def _sync_now(self) -> None:
        """Only before the thread is there."""
        done = []
        number = self._new(lambda _op, _args: done.append(1), "wl_callback")
        self._say(1, 0, "u", number)
        while not done:
            if not self._take():
                raise OSError("the desktop hung up")

    def _announce(self, why: str | None = None) -> None:
        """Tells the rest of the program once that the connection is gone, so it can reconnect."""
        with self.lock:
            if self._announced or self.closing:
                return
            self._announced = True
            if why and not self.lost:
                self.lost = why
            reason = self.lost or why or "the desktop closed the Wayland connection"
            if self.fatal and self.fatal not in reason:
                reason += f" ({self.fatal})"
            self.lost = reason
            callback = self.lost_cb
        log.warning("Wayland connection lost: %s", reason)
        if callback is not None:
            try:
                callback(reason)
            except Exception:
                log.debug("Connection-lost listener failed", exc_info=True)
        try:
            self.heard()
        except Exception:
            log.debug("Connection-lost wake-up failed", exc_info=True)

    def _read(self) -> None:
        why = ""
        try:
            while not self.closed and self._take():
                pass
            if not self.closed:
                why = "the compositor closed the Wayland connection"
        except Closed as error:
            if not self.lost:
                why = str(error)
        except OSError as error:
            if not self.closed:
                why = f"reading from the desktop failed: {error}"
        except Exception as error:  # never leave the socket open without a reader
            if not self.closed:
                why = f"the Wayland reader stopped: {error}"
            log.warning("The Wayland reader stopped", exc_info=True)
        finally:
            with self.lock:
                if not self.closed:
                    self.closed = True
                    if not self.lost:
                        self.lost = why or "the Wayland connection ended"
                leftovers, self._fds = self._fds, []
            for fd in leftovers:
                try:
                    os.close(fd)
                except OSError:
                    pass
        if not self.closing:
            self._announce(why or self.lost)

    def close(self) -> None:
        """We are done with this desktop connection; no reconnect is wanted."""
        with self.lock:
            self.closing = True
            self.closed = True
            if not self.lost:
                self.lost = "closed by the bar"
            leftovers, self._fds = self._fds, []
            try:
                self.line.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self.line.close()
            except OSError:
                pass
        for fd in leftovers:
            try:
                os.close(fd)
            except OSError:
                pass

    def _display(self, op: int, args: Args) -> None:
        if op == 0:
            who, code, said = args.u(), args.u(), args.s()
            name = self.names.get(who, "")
            told = f"object {who}{(' (' + name + ')') if name else ''}, code {code}: {said}"
            self.errors.append(told)
            self.fatal = f"the desktop refused a request: {told}"
            log.warning("The desktop refuses something: %s", told)
        elif op == 1:
            number = args.u()
            self.who.pop(number, None)
            self.names.pop(number, None)

    def _listed(self, op: int, args: Args) -> None:
        if op == 0:
            number, name, version = args.u(), args.s(), args.u()
            if name == "wl_output":
                if self.maker:  # a new screen, later on
                    self._screen(number, version)
                else:
                    self.there[f"wl_output {number}"] = (number, version)
            else:
                self.there[name] = (number, version)
        elif op == 1:
            gone = self.out_names.pop(args.u(), 0)
            if gone:
                self.outs.pop(gone, None)
                self.outputs.pop(gone, None)
                strip = self.strips.pop(gone, None)
                if strip is not None:
                    self._destroy(strip.layer, 7)  # layer surface before its wl_surface
                    self._destroy(strip.surface, 0)
                    self._destroy(strip.buffer, 0)
                self.heard()

    def _bind(self, name: str, most: int, call: Callable[[int, Args], None] | None = None) -> int:
        if name not in self.there:
            return 0
        number, version = self.there[name]
        with self.lock:
            made = self._new(call, name.split(" ")[0])
            self._say(self.registry, 0, "usuu", number, name.split(" ")[0], min(version, most), made)
        return made

    def _screen(self, number: int, version: int) -> None:
        self.there[f"wl_output {number}"] = (number, version)

        with self.lock:
            made = self._new(label="wl_output")
            self.outs[made] = ""
            self.out_names[number] = made
            self.outputs[made] = {"name": "", "scale": 1, "transform": 0, "mode": (0, 0, 0), "geometry": (0, 0)}
            self.who[made] = lambda op, args: self._output_said(made, op, args)
            self._say(self.registry, 0, "usuu", number, "wl_output", min(version, 4), made)

    def _output_said(self, out: int, op: int, args: Args) -> None:
        facts = self.outputs.setdefault(out, {})
        if op == 0:  # geometry
            x, y, wide, high, sub = args.i(), args.i(), args.i(), args.i(), args.i()
            make, model = args.s(), args.s()
            facts["geometry"] = (x, y)
            facts["physical"] = (wide, high)
            facts["make"], facts["model"] = make, model
            facts["transform"] = args.i()
        elif op == 1:  # mode
            flags, wide, high, rate = args.u(), args.i(), args.i(), args.i()
            if not facts.get("mode") or flags & 1:
                facts["mode"] = (wide, high, rate)
        elif op == 2:  # done
            self.heard()
        elif op == 3:  # scale
            facts["scale"] = max(1, args.i())
        elif op == 4:  # name
            name = args.s()
            facts["name"] = name
            self.outs[out] = name
            self._strips()
            self.heard()
        elif op == 5:  # description
            facts["description"] = args.s()

    def _bind_all(self) -> None:
        self.maker = self._bind("wl_compositor", 4)
        self.memory = self._bind("wl_shm", 1)
        self.seat = self._bind("wl_seat", 4)  # 4 brings keyboard repeat info; pointer events stay the same
        self.shell = self._bind("zwlr_layer_shell_v1", 3)
        self.idles = self._bind("ext_idle_notifier_v1", 1)
        if self.idles and self.seat:

            def idle(op: int, _args: Args) -> None:
                self.idle_since = time.monotonic() - 60 if op == 0 else 0.0

            self._say(self.idles, 1, "uuu", self._new(idle), 60_000, self.seat)
        for name in [n for n in self.there if n.startswith("wl_output ")]:
            self._screen(*self.there[name])
        self.space_boss = self._bind("ext_workspace_manager_v1", 1, self._space_news)
        if "zwlr_foreign_toplevel_manager_v1" in self.there:
            self.wlr = True
            self._bind("zwlr_foreign_toplevel_manager_v1", 3, self._wlr_new)
        elif "ext_foreign_toplevel_list_v1" in self.there:
            if self.there.get("zcosmic_toplevel_info_v1", (0, 0))[1] >= 2:
                self.info = self._bind("zcosmic_toplevel_info_v1", 3, lambda _op, _args: self.heard())
                self.boss = self._bind("zcosmic_toplevel_manager_v1", 4)
            self._bind("ext_foreign_toplevel_list_v1", 1, self._ext_new)

    @property
    def sees(self) -> bool:
        return self.wlr or "ext_foreign_toplevel_list_v1" in self.there

    # ---- windows

    def _wlr_new(self, op: int, args: Args) -> None:
        if op == 0:
            top = Top(args.u())
            self.tops[top.number] = top
            self.who[top.number] = lambda op, args: self._wlr_said(top, op, args)

    def _wlr_said(self, top: Top, op: int, args: Args) -> None:
        if op == 0:
            top.title = args.s()
        elif op == 1:
            top.kind = args.s()
        elif op == 2:
            top.outs.append(args.u())
        elif op == 3:
            if (out := args.u()) in top.outs:
                top.outs.remove(out)
        elif op == 4:
            top.states = _numbers(args.a())
        elif op == 5:
            self.heard()
        elif op == 6:
            self.tops.pop(top.number, None)
            self._destroy(top.number, 7)  # zwlr_foreign_toplevel_handle_v1.destroy (declared before the v2 requests)
            self.heard()

    def _ext_new(self, op: int, args: Args) -> None:
        if op != 0:
            return
        top = Top(args.u())
        self.tops[top.number] = top
        self.who[top.number] = lambda op, args: self._ext_said(top, op, args)
        if self.info:
            with self.lock:
                top.extra = self._new(lambda op, args: self._cosmic_said(top, op, args))
                self._say(self.info, 1, "uu", top.extra, top.number)

    def _ext_said(self, top: Top, op: int, args: Args) -> None:
        if op == 0:
            self.tops.pop(top.number, None)
            if top.extra:
                self._destroy(top.extra, 0)
            self._destroy(top.number, 0)
            self.heard()
        elif op == 1:
            self.heard()
        elif op == 2:
            top.title = args.s()
        elif op == 3:
            top.kind = args.s()

    def _cosmic_said(self, top: Top, op: int, args: Args) -> None:
        if op == 4:
            top.outs.append(args.u())
        elif op == 5:
            if (out := args.u()) in top.outs:
                top.outs.remove(out)
        elif op == 8:
            top.states = _numbers(args.a())
        elif op == 10:
            top.spaces.append(args.u())
        elif op == 11:
            if (space := args.u()) in top.spaces:
                top.spaces.remove(space)

    def activate(self, number: int) -> None:
        if (top := self.tops.get(number)) is None or not self.seat:
            return
        if self.wlr:
            if 1 in top.states:
                self._say(number, 3)
            self._say(number, 4, "u", self.seat)
        elif self.boss and top.extra:
            if 1 in top.states:
                self._say(self.boss, 6, "u", top.extra)
            self._say(self.boss, 2, "uu", top.extra, self.seat)

    def minimize(self, number: int) -> None:
        if (top := self.tops.get(number)) is None:
            return
        if self.wlr:
            self._say(number, 2)
        elif self.boss and top.extra:
            self._say(self.boss, 5, "u", top.extra)

    def shut(self, number: int) -> None:
        if (top := self.tops.get(number)) is None:
            return
        if self.wlr:
            self._say(number, 5)
        elif self.boss and top.extra:
            self._say(self.boss, 1, "u", top.extra)

    # ---- desktops

    def _space_news(self, op: int, args: Args) -> None:
        if op == 0:
            group = args.u()
            self.groups[group] = set()

            def said(op: int, args: Args) -> None:
                if op == 1:
                    self.groups.setdefault(group, set()).add(args.u())
                elif op == 2:
                    self.groups.get(group, set()).discard(args.u())
                elif op == 3:
                    if one := self.spaces.get(args.u()):
                        one.group = group
                elif op == 5:
                    self.groups.pop(group, None)
                    self._destroy(group, 1)

            self.who[group] = said
        elif op == 1:
            space = Space(args.u())
            self.spaces[space.number] = space

            def told(op: int, args: Args) -> None:
                if op == 1:
                    space.name = args.s()
                elif op == 2:
                    data = args.a()
                    space.spot = struct.unpack(f"={len(data) // 4}I", data)
                elif op == 3:
                    space.state = args.u()
                elif op == 5:
                    self.spaces.pop(space.number, None)
                    self._destroy(space.number, 0)

            self.who[space.number] = told
        elif op == 2:
            self.heard()

    def rows(self) -> list[Space]:
        """The desktops of the screen that has the most to say, in their order."""
        there = [s for s in list(self.spaces.values()) if not s.state & 4]
        groups = {s.group for s in there}
        if len(groups) > 1:
            front = next((t for t in list(self.tops.values()) if 2 in t.states and t.outs), None)
            mine = next((g for g in groups if front and front.outs[0] in self.groups.get(g, ())), min(groups))
            there = [s for s in there if s.group == mine]
        return sorted(there, key=lambda s: (s.spot, s.number))

    def go(self, index: int) -> None:
        rows = self.rows()
        if 0 <= index < len(rows):
            with self.lock:
                self._say(rows[index].number, 1)
                self._say(self.space_boss, 0)

    # ---- room for the bar

    def room(self, wanted: dict[str, int]) -> None:
        """How many pixels at the bottom of each screen no window should cover."""
        if self.closed or not (self.shell and self.maker and self.memory):
            return
        self.wanted = dict(wanted)
        self._strips()

    def _drop_strip(self, strip: Strip) -> None:
        self._destroy(strip.layer, 7)
        self._destroy(strip.surface, 0)
        self._destroy(strip.buffer, 0)

    def _strips(self) -> None:
        with self.lock:
            for out, name in list(self.outs.items()):
                # Older desktops don't say the names of their screens
                tall = self.wanted.get(name, 0) if name else max(self.wanted.values(), default=0) if len(self.outs) == 1 else 0
                old = self.strips.get(out)
                if old is not None and old.tall != tall:
                    del self.strips[out]
                    self._drop_strip(old)
                    old = None
                if tall > 0 and old is None:
                    self._strip(out, tall)

    def _strip(self, out: int, tall: int) -> None:
        surface = self._new(label="room-surface")
        self._say(self.maker, 0, "u", surface)
        layer = self.next
        done: list[tuple[int, int]] = []

        def said(op: int, args: Args) -> None:
            if op == 0:
                number, wide, high = args.u(), args.u(), args.u()
                with self.lock:
                    strip = self.strips.get(out)
                    if strip is None or strip.layer != layer:
                        return
                    self._say(layer, 6, "u", number)
                    if done != [(wide, high)]:
                        done[:] = [(wide, high)]
                        old, strip.buffer = strip.buffer, 0
                        if old:
                            self._destroy(old, 0)
                        strip.buffer = self._fill(surface, max(1, wide), max(1, high))
                    else:
                        self._say(surface, 6)
            elif op == 1:
                strip = self.strips.get(out)
                if strip is not None and strip.layer == layer:
                    self.strips.pop(out, None)
                    with self.lock:
                        self._drop_strip(strip)

        self._new(said, "room-layer")
        self._say(self.shell, 0, "uuuus", layer, surface, out, BOTTOM, "nebula-taskbar-room")
        self.strips[out] = Strip(tall, surface, layer)
        self._say(layer, 0, "uu", 0, tall)
        self._say(layer, 1, "u", 2 | 4 | 8)
        self._say(layer, 2, "i", tall)
        nothing = self._new(label="room-region")  # clicks go through it
        self._say(self.maker, 1, "u", nothing)
        self._say(surface, 5, "u", nothing)
        self._destroy(nothing, 0)
        self._say(surface, 6)

    def _fill(self, surface: int, wide: int, high: int) -> int:
        """An empty picture. New memory is all zeros, and that is see-through."""
        size = wide * high * 4
        file = os.memfd_create("nebula-room", os.MFD_CLOEXEC)
        try:
            os.ftruncate(file, size)
            pool = self._new(label="room-pool")
            self._say(self.memory, 0, "ui", pool, size, file=file)
            picture = self._new(label="room-buffer")
            self._say(pool, 0, "uiiiiu", picture, 0, wide, high, wide * 4, 0)
            self._say(pool, 1)
            self._say(surface, 1, "uii", picture, 0, 0)
            self._say(surface, 2, "iiii", 0, 0, wide, high)
            self._say(surface, 6)
            self.gone.add(pool)
            return picture
        finally:
            os.close(file)


def _numbers(data: bytes) -> set[int]:
    return set(struct.unpack(f"={len(data) // 4}I", data[: len(data) // 4 * 4]))
