"""Beats: make your own music. Click boxes, and it plays them again and again. All sounds are made here."""

import array
import contextlib
import copy
import ctypes
import logging
import math
import os
import random
import re
import subprocess
import threading
import time
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QHBoxLayout, QLineEdit, QMenu, QSlider, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, Ask, Combo, NebulaWindow, art, button, fill, label, look, mark, read_json, style, toast, write_json

log = logging.getLogger("nebula")
RATE, STEPS = 44100, 16
PARTS = "ABCD"
DRUMS = (("kick", "Kick"), ("snare", "Snare"), ("clap", "Clap"), ("hat", "Hat"), ("open", "Open hat"), ("tom", "Tom"))
# Five notes that always sound good together, so there is no wrong box
SCALES = {"happy": ("Happy", (0, 2, 4, 7, 9)), "dark": ("Dark", (0, 3, 5, 7, 10)), "dream": ("Dreamy", (0, 2, 5, 7, 11)), "east": ("Far away", (0, 1, 5, 7, 8))}
VOICES = {"bell": "Bells", "soft": "Soft", "retro": "Retro game", "pluck": "Strings"}
NOTES = [f"n{i}" for i in range(7, -1, -1)]
BASS = [f"b{i}" for i in range(3, -1, -1)]
ROWS = [k for k, _ in DRUMS] + NOTES + BASS
_lock = threading.Lock()


# ------------------------------------------------ the sounds


def tone(row: str, scale: str) -> float:
    notes = SCALES[scale][1]
    place = int(row[1:])
    step = notes[place % 5] + 12 * (place // 5)
    return (110.0 if row[0] == "b" else 440.0) * 2 ** ((step - 9 + (12 if row[0] == "b" else 0)) / 12) * (0.5 if row[0] == "b" else 1)


def hit(row: str, scale: str, voice: str) -> array.array:
    """One sound, as numbers between -1 and 1."""
    noise, out = random.Random(3), array.array("f")
    turn = low = last = 0.0
    if row in NOTES or row in BASS:
        high = tone(row, scale)
        if row in BASS:
            long = 0.42
            for i in range(round(long * RATE)):
                at = i / RATE
                turn += high / RATE
                wave = math.sin(math.tau * turn) + 0.45 * math.sin(2 * math.tau * turn) * math.exp(-at * 9) + 0.2 * math.sin(3 * math.tau * turn) * math.exp(-at * 14)
                out.append(0.62 * wave * min(1.0, i / 120) * math.exp(-at * 3.6) * min(1.0, (long - at) * 30))
            return out
        long = {"bell": 0.9, "soft": 0.7, "retro": 0.24, "pluck": 0.7}[voice]
        count = round(long * RATE)
        if voice == "pluck":  # a string: noise that goes round and gets softer
            ring = [noise.uniform(-1, 1) for _ in range(max(2, round(RATE / high)))]
            for i in range(count):
                place = i % len(ring)
                now = ring[place]
                ring[place] = 0.4975 * (now + ring[(place + 1) % len(ring)])
                out.append(0.5 * now * min(1.0, (count - i) / 900))
            return out
        for i in range(count):
            at = i / RATE
            if voice == "bell":
                value = 0.34 * math.sin(math.tau * high * at + 1.6 * math.exp(-at * 7) * math.sin(math.tau * high * 3.5 * at)) * math.exp(-at * 4.5)
            elif voice == "soft":
                value = 0.32 * (math.sin(math.tau * high * at) + 0.4 * math.sin(math.tau * high * 1.004 * at)) * min(1.0, at * 22) * math.exp(-at * 3)
            else:
                value = 0.17 * (1 if high * at % 1 < (0.25 if at < 0.05 else 0.5) else -1) * math.exp(-at * 7)
            out.append(value * min(1.0, i / 90) * min(1.0, (count - i) / 500))
        return out
    long = {"kick": 0.34, "snare": 0.22, "clap": 0.24, "hat": 0.055, "open": 0.3, "tom": 0.34}[row]
    count = round(long * RATE)
    for i in range(count):
        at, white = i / RATE, noise.uniform(-1, 1)
        low += 0.25 * (white - low)
        if row == "kick":
            turn += (46 + 130 * math.exp(-at * 34)) / RATE
            value = 0.98 * math.sin(math.tau * turn) * math.exp(-at * 9.5) + 0.25 * white * math.exp(-at * 420)
        elif row == "tom":
            turn += (105 + 90 * math.exp(-at * 18)) / RATE
            value = 0.6 * math.sin(math.tau * turn) * math.exp(-at * 10)
        elif row == "snare":
            turn += (185 + 60 * math.exp(-at * 40)) / RATE
            value = 0.42 * math.sin(math.tau * turn) * math.exp(-at * 22) + 0.46 * (white - 0.4 * low) * math.exp(-at * 19)
        elif row == "clap":  # three hands, one after the other
            hands = sum(math.exp(-(at - when) * 190) for when in (0, 0.011, 0.023) if at >= when) + (math.exp(-(at - 0.031) * 21) if at >= 0.031 else 0)
            value = 0.42 * (white - low) * min(1.3, hands)
        else:
            value = 0.3 * (white - last) * math.exp(-at * (70 if row == "hat" else 13)) * 0.8
            last = white
        out.append(value * min(1.0, (count - i) / 200))
    return out


_hits: dict[tuple[str, str, str], array.array] = {}


def sound(row: str, scale: str, voice: str) -> array.array:
    key = (row, scale if row in NOTES or row in BASS else "", voice if row in NOTES else "")
    with _lock:
        if key not in _hits:
            _hits[key] = hit(row, scale, voice)
        return _hits[key]


# ------------------------------------------------ a song


def song(name: str = "My song") -> dict[str, Any]:
    return {"id": int(time.time() * 1000), "name": name, "speed": 100, "swing": 0, "scale": "dark", "voice": "bell", "order": "A", "parts": {p: {} for p in PARTS}, "loud": {}}


def tidy(one: Any) -> dict[str, Any] | None:
    if not isinstance(one, dict) or not isinstance(one.get("id"), int):
        return None
    new = song(str(one.get("name") or "Song")[:60]) | {"id": one["id"]}
    for key, low, high in (("speed", 50, 200), ("swing", 0, 60)):
        if isinstance(one.get(key), (int, float)):
            new[key] = int(min(high, max(low, one[key])))
    new["scale"] = one["scale"] if one.get("scale") in SCALES else "dark"
    new["voice"] = one["voice"] if one.get("voice") in VOICES else "bell"
    new["order"] = order(str(one.get("order") or "A")) or "A"
    for part, rows in (one.get("parts") or {}).items() if isinstance(one.get("parts"), dict) else ():
        if part in new["parts"] and isinstance(rows, dict):
            new["parts"][part] = {row: sorted({s for s in steps if isinstance(s, int) and 0 <= s < STEPS}) for row, steps in rows.items() if row in ROWS and isinstance(steps, list) and steps}
    if isinstance(one.get("loud"), dict):
        new["loud"] = {row: int(min(100, max(0, v))) for row, v in one["loud"].items() if row in ROWS and isinstance(v, (int, float))}
    return new


def order(text: str) -> str:
    """ "AABA" as it is, and "A4 B2" becomes AAAABB."""
    out = ""
    for letter, count in re.findall(r"([ABCD])\s*(?:x?\s*(\d{1,2}))?", text.upper()):
        out += letter * int(count or 1)
    return out[:64]


def step_at(index: int, one: dict[str, Any]) -> int:
    """Where a step starts, in samples. Swing makes every second one come late."""
    each = 60 / one["speed"] / 4 * RATE
    return round(each * (index + (one["swing"] / 100 if index % 2 else 0)))


def long(one: dict[str, Any]) -> int:
    return round(60 / one["speed"] / 4 * RATE * STEPS)


def render(one: dict[str, Any], parts: str, around: bool = True) -> array.array:
    """The parts one after the other. With around, what still sounds at the end runs into the start."""
    whole = long(one)
    count = whole * len(parts)
    tail = RATE
    out = array.array("f", bytes(4 * (count + tail)))
    for place, part in enumerate(parts):
        for row, steps in one["parts"].get(part, {}).items():
            loud = one["loud"].get(row, 80) / 80
            if not loud:
                continue
            data = sound(row, one["scale"], one["voice"])
            if loud != 1:
                data = array.array("f", (v * loud for v in data))
            for step in steps:
                at = place * whole + step_at(step, one)
                end = min(len(out), at + len(data))
                out[at:end] = array.array("f", map(float.__add__, out[at:end], data[: end - at]))
    if around and count >= tail:
        out[:tail] = array.array("f", map(float.__add__, out[:tail], out[count:]))
        del out[count:]
    # Softly pressed together at the top, so that many sounds at once don't crack
    return array.array("h", (round(32000 * math.tanh(v * 0.8)) for v in out))


# ------------------------------------------------ playing


class _Format(ctypes.Structure):
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = [("tag", ctypes.c_ushort), ("channels", ctypes.c_ushort), ("rate", ctypes.c_uint), ("bytes", ctypes.c_uint), ("block", ctypes.c_ushort), ("bits", ctypes.c_ushort), ("more", ctypes.c_ushort)]


class _Head(ctypes.Structure):
    _fields_ = [("data", ctypes.c_void_p), ("length", ctypes.c_uint), ("done", ctypes.c_uint), ("user", ctypes.c_size_t), ("flags", ctypes.c_uint), ("loops", ctypes.c_uint), ("next", ctypes.c_void_p), ("reserved", ctypes.c_size_t)]


class WindowsOut:
    """The sound of Windows, piece by piece. A few pieces are always waiting, so there is no gap."""

    AHEAD = 4

    def __init__(self) -> None:
        self.dll = ctypes.WinDLL("winmm")
        self.it = ctypes.c_void_p()
        kind = _Format(1, 1, RATE, RATE * 2, 2, 16, 0)
        self.dll.waveOutOpen.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint, ctypes.POINTER(_Format), ctypes.c_size_t, ctypes.c_size_t, ctypes.c_uint]
        for name in ("waveOutPrepareHeader", "waveOutUnprepareHeader", "waveOutWrite"):
            getattr(self.dll, name).argtypes = [ctypes.c_void_p, ctypes.POINTER(_Head), ctypes.c_uint]
        self.dll.waveOutReset.argtypes = self.dll.waveOutClose.argtypes = [ctypes.c_void_p]
        if code := self.dll.waveOutOpen(ctypes.byref(self.it), 0xFFFFFFFF, ctypes.byref(kind), 0, 0, 0):
            raise OSError(f"code {code}")
        self.waiting: list[tuple[_Head, Any]] = []

    def _free(self) -> None:
        while self.waiting and self.waiting[0][0].flags & 1:  # played
            head, _ = self.waiting.pop(0)
            self.dll.waveOutUnprepareHeader(self.it, ctypes.byref(head), ctypes.sizeof(_Head))

    def write(self, data: bytes) -> None:
        for _ in range(400):
            self._free()
            if len(self.waiting) < self.AHEAD:
                break
            time.sleep(0.004)
        else:
            raise OSError("the speaker doesn't take any more")
        room = ctypes.create_string_buffer(data, len(data))
        head = _Head(data=ctypes.addressof(room), length=len(data))
        self.dll.waveOutPrepareHeader(self.it, ctypes.byref(head), ctypes.sizeof(_Head))
        if code := self.dll.waveOutWrite(self.it, ctypes.byref(head), ctypes.sizeof(_Head)):
            raise OSError(f"code {code}")
        self.waiting.append((head, room))

    def late(self) -> float:
        return sum(head.length for head, _ in self.waiting) / 2 / RATE

    def close(self, wait: bool = False) -> None:
        end = time.monotonic() + (2 if wait else 0)
        while wait and self.waiting and time.monotonic() < end:
            self._free()
            time.sleep(0.01)
        self.dll.waveOutReset(self.it)  # gives everything back that is still waiting
        for head, _ in self.waiting:
            self.dll.waveOutUnprepareHeader(self.it, ctypes.byref(head), ctypes.sizeof(_Head))
        self.waiting = []
        self.dll.waveOutClose(self.it)


class LinuxOut:
    def __init__(self) -> None:
        import shutil

        for command in ([["pacat", "--playback", "--format=s16le", f"--rate={RATE}", "--channels=1", "--latency-msec=90", "--client-name=NebulaMapper", "--stream-name=Beats"], ["pw-cat", "-p", "--format=s16", f"--rate={RATE}", "--channels=1", "--latency=90ms", "-"], ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(RATE), "-c", "1", "--buffer-time=120000"]]):
            if shutil.which(command[0]):
                self.player = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                break
        else:
            raise OSError("there is no player")
        with contextlib.suppress(OSError, AttributeError, ImportError):
            import fcntl

            fcntl.fcntl(self.player.stdin, fcntl.F_SETPIPE_SZ, 8192)  # type: ignore[arg-type]

    def write(self, data: bytes) -> None:
        self.player.stdin.write(data)  # type: ignore[union-attr]
        self.player.stdin.flush()  # type: ignore[union-attr]

    def late(self) -> float:
        return 0.18

    def close(self, wait: bool = False) -> None:
        with contextlib.suppress(OSError, ValueError):
            self.player.stdin.close()  # type: ignore[union-attr]
        if not wait:
            self.player.terminate()
        try:
            self.player.wait(3)
        except subprocess.TimeoutExpired:
            self.player.kill()


def speaker() -> Any:
    return LinuxOut() if win.LINUX else WindowsOut()


class Loop:
    """Plays something again and again. New sounds go in where it is right now, without a break."""

    PIECE = round(RATE * 0.04)

    def __init__(self, data: array.array, ended: Callable[[str], Any] = lambda _: None):
        self.data, self.ended = data, ended
        self.at, self.loud = 0, 1.0
        self.halt = threading.Event()
        self.out: Any = None
        threading.Thread(target=self._run, daemon=True).start()

    def swap(self, data: array.array) -> None:
        if len(data) != len(self.data) and self.data:
            self.at = round(self.at / len(self.data) * len(data)) if data else 0
        self.data = data

    def place(self) -> float:
        """How far it is, 0 to 1, as far as one can hear."""
        data, out = self.data, self.out
        if not data or out is None:
            return 0.0
        with contextlib.suppress(Exception):
            return ((self.at - out.late() * RATE) % len(data)) / len(data)
        return 0.0

    def _run(self) -> None:
        said = ""
        try:
            self.out = speaker()
            while not self.halt.is_set():
                data, at = self.data, self.at
                at = at if at < len(data) else 0
                piece = data[at : at + self.PIECE]
                self.at = (at + len(piece)) % len(data)
                if self.loud != 1:
                    loud = self.loud
                    piece = array.array("h", (int(v * loud) for v in piece))
                self.out.write(piece.tobytes())
        except (OSError, ValueError):
            if not self.halt.is_set():
                log.warning("The music stopped", exc_info=True)
                said = "No sound came out. Is a speaker connected?"
        finally:
            with contextlib.suppress(Exception):
                if self.out:
                    self.out.close()
        self.ended(said)

    def stop(self) -> None:
        self.halt.set()


def once(data: array.array, loud: float) -> None:
    """One sound, to hear what a row is."""

    def work() -> None:
        out = speaker()
        try:
            whole = array.array("h", (round(32000 * loud * math.tanh(v * 0.8)) for v in data)).tobytes()
            for at in range(0, len(whole), 4096):
                out.write(whole[at : at + 4096])
        finally:
            out.close(True)

    win.in_background(work)


def save_wav(path: str, data: array.array) -> None:
    import wave

    with wave.open(path + ".part", "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(data.tobytes())
    os.replace(path + ".part", path)


def surprise(one: dict[str, Any], dice: random.Random | None = None) -> None:
    """A new beat that already sounds like one. It fills A and B and plays them AABA."""
    dice = dice or random.Random()
    one.update(speed=dice.choice((84, 92, 100, 110, 122, 128)), swing=dice.choice((0, 0, 14, 28)), scale=dice.choice(list(SCALES)), voice=dice.choice(list(VOICES)), order="AABA")
    kicks = dice.choice(([0, 4, 8, 12], [0, 6, 10], [0, 7, 8, 14], [0, 3, 8, 11]))
    line = [dice.randrange(1, 6)]
    while len(line) < 8:  # a melody goes in small steps, and jumps now and then
        line.append(min(7, max(0, line[-1] + dice.choice((-2, -1, -1, 0, 1, 1, 2, 3)))))
    places = sorted(dice.sample(range(STEPS), dice.randrange(5, 8)) + [0])
    for part in "AB":
        rows: dict[str, list[int]] = {"kick": list(kicks), dice.choice(("snare", "clap")): [4, 12], "hat": list(range(0, 16, dice.choice((1, 2, 2))))}
        if part == "B":
            rows["tom"] = dice.sample((10, 13, 14, 15), 2)
            line = [min(7, max(0, n + dice.choice((-1, 0, 1, 2)))) for n in line]
        rows["open"] = dice.choice(([14], [6, 14], [2, 6, 10, 14]))
        rows["hat"] = [s for s in rows["hat"] if s not in rows["open"]]
        for note, step in zip(line, dict.fromkeys(places)):
            rows.setdefault(f"n{note}", []).append(step)
        for step in kicks:
            rows.setdefault(f"b{dice.choice((0, 0, 0, 1, 2) if part == 'A' else (0, 2, 3))}", []).append(step)
        one["parts"][part] = {row: sorted(set(steps)) for row, steps in rows.items()}


# ------------------------------------------------ the window


class Grid(QWidget):
    """The boxes. Drag over them to fill or empty many."""

    LEFT = 104

    def __init__(self, home: "Beats"):
        super().__init__()
        self.home = home
        self.over: tuple[int, int] | None = None
        self.brush: bool | None = None
        self.step = -1
        self.at = (0, 0)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(560, 372)

    def _tall(self) -> float:
        return (self.height() - 16) / len(ROWS)

    def room(self, row: int, step: int) -> QRectF:
        wide = (self.width() - self.LEFT - 12) / STEPS
        gap = (8 if row >= len(DRUMS) else 0) + (8 if row >= len(DRUMS) + len(NOTES) else 0)
        return QRectF(self.LEFT + step * wide + step // 4 * 4, row * self._tall() + gap, wide, self._tall()).adjusted(1.5, 1.5, -1.5, -1.5)

    def _spot(self, where: Any) -> tuple[int, int] | None:
        for row in range(len(ROWS)):
            first = self.room(row, 0)
            if first.top() - 2 <= where.y() <= first.bottom() + 2:
                if where.x() < self.LEFT:
                    return row, -1
                return next(((row, step) for step in range(STEPS) if self.room(row, step).adjusted(-2, 0, 2, 0).contains(QPointF(where.x(), first.center().y()))), None)
        return None

    def mousePressEvent(self, a0: Any) -> None:
        self.setFocus()
        if not (spot := self._spot(a0.position())):
            return
        row = ROWS[spot[0]]
        if spot[1] < 0:
            if a0.button() == Qt.MouseButton.RightButton:
                self.home.loud_menu(row, a0.globalPosition().toPoint())
            else:
                self.home.hear(row)
            return
        self.brush = spot[1] not in self.home.steps(row) if a0.button() == Qt.MouseButton.LeftButton else False
        self.home.keep()
        self.home.put(row, spot[1], self.brush)
        if self.brush and not self.home.loop:
            self.home.hear(row)

    def mouseMoveEvent(self, a0: Any) -> None:
        spot = self._spot(a0.position())
        if spot != self.over:
            self.over = spot
            if self.brush is not None and spot and spot[1] >= 0:
                self.home.put(ROWS[spot[0]], spot[1], self.brush)
            self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        self.brush = None

    def leaveEvent(self, a0: Any) -> None:
        self.over = None
        self.update()

    def keyPressEvent(self, a0: Any) -> None:
        way = {Qt.Key.Key_Left: (0, -1), Qt.Key.Key_Right: (0, 1), Qt.Key.Key_Up: (-1, 0), Qt.Key.Key_Down: (1, 0)}.get(a0.key())
        if way:
            self.at = ((self.at[0] + way[0]) % len(ROWS), (self.at[1] + way[1]) % STEPS)
            self.update()
        elif a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            row = ROWS[self.at[0]]
            self.home.keep()
            self.home.put(row, self.at[1], self.at[1] not in self.home.steps(row))
        else:
            super().keyPressEvent(a0)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont("Nebula UI")
        font.setPixelSize(12)
        paint.setFont(font)
        a, b, c = (QColor(x) for x in look.colors)
        names = dict(DRUMS)
        for index, row in enumerate(ROWS):
            color = c if row in names else a if row in NOTES else b
            first, on = self.room(index, 0), self.home.steps(row)
            quiet = self.home.song["loud"].get(row, 80) == 0
            name = names.get(row) or (("High" if row == NOTES[0] else "Melody" if row == NOTES[3] else "") if row in NOTES else "Bass" if row == BASS[1] else "")
            here = self.over is not None and self.over[0] == index
            paint.setPen(QColor("#ffffff") if here and self.over and self.over[1] < 0 else QColor(110, 122, 158) if quiet else QColor(SOFT))
            paint.drawText(QRectF(4, first.top(), self.LEFT - 12, first.height()), Qt.AlignmentFlag.AlignVCenter, name + (" (off)" if quiet and name else ""))
            for step in range(STEPS):
                room = self.room(index, step)
                lit = step in on
                now = step == self.step
                fill_ = QColor(color)
                if lit:
                    fill_ = fill_.lighter(135) if now else fill_
                    fill_.setAlpha(90 if quiet else 245)
                else:
                    fill_ = QColor(255, 255, 255, (34 if now else 24 if self.over == (index, step) else 15 if step // 4 % 2 == 0 else 9))
                paint.setPen(QPen(QColor("#ffffff"), 1.3) if self.hasFocus() and self.at == (index, step) else Qt.PenStyle.NoPen)
                paint.setBrush(fill_)
                paint.drawRoundedRect(room, 4, 4)


class _Post(QObject):
    ended = pyqtSignal(object, str)
    ready = pyqtSignal(int, object)
    saved = pyqtSignal(str)


class Beats(NebulaWindow):
    app_name, app_code = "Beats", "\uec4f"

    def __init__(self, rest: str = ""):
        super().__init__("Beats", (960, 680), (780, 560))
        found = read_json(art("beats.json"), {})
        self.songs = [s for s in map(tidy, found.get("songs") or []) if s] if isinstance(found, dict) and isinstance(found.get("songs"), list) else []
        if not self.songs:
            self.songs = [song("First beat")]
            surprise(self.songs[0], random.Random(11))
        now = found.get("now") if isinstance(found, dict) else 0
        self.song = next((s for s in self.songs if s["id"] == now), self.songs[0])
        self.part, self.whole = "A", False
        self.loop: Loop | None = None
        self.undo: list[dict[str, Any]] = []
        self.turn = 0
        self.post = _Post(self)
        self.post.ended.connect(self._ended)
        self.post.ready.connect(self._got)
        self.post.saved.connect(lambda path: toast(self, f"Saved: {os.path.basename(path)}" if path else "It could not be saved"))
        self.tools.addWidget(button("\ue7a7", self.back, "tool", "Undo (Ctrl+Z)"))
        self.tools.addWidget(button("Save as sound...", self._save, "", "A WAV file that every program can open"))
        room = QVBoxLayout()
        room.setContentsMargins(16, 0, 16, 14)
        room.setSpacing(9)
        top = QHBoxLayout()
        top.setSpacing(7)
        self.play = button("", self.flip, "main", "Space")
        self.play.setMinimumWidth(96)
        top.addWidget(self.play)
        self.pick = Combo()
        self.pick.setMinimumWidth(170)
        self.pick.activated.connect(lambda i: self.take(self.pick.itemData(i)))
        top.addWidget(self.pick)
        top.addWidget(button("\ue712", self._menu, "tool", "Songs"))
        top.addStretch(1)
        self.scale, self.voice = Combo(), Combo()
        for box, rows, name in ((self.scale, {k: v[0] for k, v in SCALES.items()}, "scale"), (self.voice, VOICES, "voice")):
            for key, title in rows.items():
                box.addItem(title, key)
            box.activated.connect(lambda _, box=box, name=name: self._set(name, box.currentData()))
            top.addWidget(box)
        top.addWidget(button("Surprise me", self._surprise, "", "Fills the parts A and B with something new"))
        room.addLayout(top)
        self.grid = Grid(self)
        room.addWidget(fill(self.grid), 1)
        line = QHBoxLayout()
        line.setSpacing(6)
        self.parts = {}
        for part in PARTS:
            self.parts[part] = button(part, lambda part=part: self.show_part(part), "tool", f"Part {part}")
            line.addWidget(self.parts[part])
        line.addWidget(button("Copy it to...", self._copy, "", "This part into another one"))
        line.addWidget(button("Clear", lambda: (self.keep(), self.song["parts"].update({self.part: {}}), self.changed()), "", "Empties this part"))
        line.addSpacing(8)
        line.addWidget(label("The song goes", "dim"))
        self.order = QLineEdit()
        self.order.setMinimumWidth(80)
        self.order.setMaximumWidth(220)
        self.order.setPlaceholderText("AABA")
        self.order.setToolTip("The parts one after the other, like AABA, or A4 B2")
        self.order.editingFinished.connect(self._order)
        line.addWidget(self.order, 1)
        self.both = button("Play all of it", self._both, "", "The whole song, or only the part you see")
        line.addWidget(self.both)
        line.addStretch(1)
        room.addLayout(line)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.speed, self.swing, self.loud = self._slider(50, 200), self._slider(0, 60), self._slider(5, 100)
        self.fast, self.late = label("", "dim"), label("", "dim")
        self.fast.setMinimumWidth(92)
        self.late.setMinimumWidth(80)
        foot.addWidget(self.fast)
        foot.addWidget(self.speed, 2)
        foot.addWidget(self.late)
        foot.addWidget(self.swing, 1)
        foot.addWidget(label("Loud", "dim"))
        foot.addWidget(self.loud, 1)
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        value = win.reg_get(win.OWN_KEY, "BeatsLoud", 60)
        self.loud.setValue(value if isinstance(value, int) else 60)
        self.speed.valueChanged.connect(lambda v: self._set("speed", v))
        self.swing.valueChanged.connect(lambda v: self._set("swing", v))
        self.loud.valueChanged.connect(self._loud)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(60)
        self.wait.timeout.connect(self._render)
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.setInterval(700)
        self.later.timeout.connect(self.write)
        self.beat = QTimer(self)
        self.beat.setInterval(25)
        self.beat.timeout.connect(self._walk)
        self.show_song()

    def go(self, rest: str) -> None: ...

    @staticmethod
    def _slider(low: int, high: int) -> QSlider:
        one = QSlider(Qt.Orientation.Horizontal)
        one.setRange(low, high)
        return one

    # ---- what is in it

    def write(self) -> None:
        self.later.stop()
        write_json(art("beats.json"), {"songs": self.songs, "now": self.song["id"]})

    def steps(self, row: str) -> list[int]:
        return self.song["parts"][self.part].get(row, [])

    def keep(self) -> None:
        self.undo = [*self.undo[-60:], copy.deepcopy(self.song)]

    def put(self, row: str, step: int, on: bool) -> None:
        steps = set(self.steps(row))
        if (step in steps) != on:
            steps.symmetric_difference_update({step})
            rows = self.song["parts"][self.part]
            rows[row] = sorted(steps)
            if not steps:
                del rows[row]
            self.changed()

    def changed(self) -> None:
        self.later.start()
        self.grid.update()
        self._names()
        if self.loop:
            self.wait.start()

    def back(self) -> None:
        if not self.undo:
            toast(self, "There is nothing to take back")
            return
        old = self.undo.pop()
        at = next((i for i, s in enumerate(self.songs) if s["id"] == old["id"]), None)
        if at is None:
            self.songs.append(old)
        else:
            self.songs[at] = old
        self.song = old
        self.show_song()
        self.changed()

    def _set(self, name: str, value: Any) -> None:
        if self.song[name] != value:
            self.song[name] = value
            self.changed()

    def _names(self) -> None:
        self.fast.setText(f"{self.song['speed']} beats/min")
        self.late.setText("No swing" if not self.song["swing"] else f"Swing {self.song['swing']}")
        for part, one in self.parts.items():
            mark(one, part == self.part)
            one.setText(part if self.song["parts"][part] else part.lower())
        mark(self.both, self.whole)
        self.both.setText("Only this part" if self.whole else "Play all of it")
        self.play.setText("\ue769  Stop" if self.loop else "\ue768  Play")

    def show_song(self) -> None:
        self.pick.clear()
        for one in self.songs:
            self.pick.addItem(one["name"], one["id"])
        self.pick.setCurrentIndex(self.pick.findData(self.song["id"]))
        for box, name in ((self.scale, "scale"), (self.voice, "voice")):
            box.setCurrentIndex(box.findData(self.song[name]))
        for slider, name in ((self.speed, "speed"), (self.swing, "swing")):
            slider.blockSignals(True)
            slider.setValue(self.song[name])
            slider.blockSignals(False)
        self.order.setText(self.song["order"])
        self._names()
        self.grid.update()

    def take(self, one: int) -> None:
        self.song = next((s for s in self.songs if s["id"] == one), self.songs[0])
        self.part = "A"
        self.show_song()
        self.changed()

    def show_part(self, part: str) -> None:
        self.part = part
        self.changed()

    def _order(self) -> None:
        new = order(self.order.text()) or "A"
        self.order.setText(new)
        self._set("order", new)

    def _both(self) -> None:
        self.whole = not self.whole
        self.changed()

    def _surprise(self) -> None:
        self.keep()
        surprise(self.song)
        self.show_song()
        self.changed()
        if not self.loop:
            self.flip()

    def _copy(self) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(style())
        for part in PARTS:
            if part != self.part:
                menu.addAction(f"Part {part}", lambda part=part: (self.keep(), self.song["parts"].update({part: copy.deepcopy(self.song["parts"][self.part])}), self.show_part(part)))
        menu.exec(self.cursor().pos())

    def _menu(self) -> None:
        def add(new: dict[str, Any]) -> None:
            self.songs.append(new)
            self.take(new["id"])
            self.write()

        def gone() -> None:
            self.keep()
            self.songs = [s for s in self.songs if s is not self.song] or [song("My song")]
            self.take(self.songs[0]["id"])
            toast(self, "It is gone. Ctrl+Z brings it back")

        menu = QMenu(self)
        menu.setStyleSheet(style())
        menu.addAction("New song", lambda: add(song(f"Song {len(self.songs) + 1}")))
        menu.addAction("A copy of this one", lambda: add(copy.deepcopy(self.song) | {"id": song()["id"], "name": f"{self.song['name']} 2"[:60]}))
        menu.addAction("Change its name...", lambda: Ask(self, "The name of this song", "", [("Save", lambda name: (self.song.update(name=name.strip()[:60] or "Song"), self.show_song(), self.changed())), ("Cancel", lambda _: None)], self.song["name"]))
        menu.addSeparator()
        menu.addAction("Delete it", gone)
        menu.exec(self.cursor().pos())

    def loud_menu(self, row: str, where: Any) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(style())
        for name, value in (("Loud", 110), ("Normal", 80), ("Quiet", 45), ("Very quiet", 22), ("Off", 0)):
            chosen = min(100, value)
            action = menu.addAction(name, lambda v=chosen: (self.keep(), self.song["loud"].update({row: v}), self.changed()))
            if action:
                action.setCheckable(True)
                action.setChecked(self.song["loud"].get(row, 80) == chosen)
        menu.exec(where)

    # ---- hearing it

    def _loud(self, value: int) -> None:
        win.reg_set(win.OWN_KEY, "BeatsLoud", value)
        if self.loop:
            self.loop.loud = (value / 100) ** 1.5

    def hear(self, row: str) -> None:
        scale, voice, loud = self.song["scale"], self.song["voice"], (self.loud.value() / 100) ** 1.5
        win.in_background(lambda: once(sound(row, scale, voice), loud))

    def _playing(self) -> str:
        return self.song["order"] if self.whole else self.part

    def _render(self) -> None:
        self.turn += 1
        turn, one, parts = self.turn, copy.deepcopy(self.song), self._playing()

        def work() -> None:
            data = render(one, parts)
            with contextlib.suppress(RuntimeError):
                self.post.ready.emit(turn, data)

        win.in_background(work)

    def _got(self, turn: int, data: Any) -> None:
        if turn != self.turn or not self.wanted:
            return
        if self.loop:
            self.loop.swap(data)
        else:
            post = self.post

            def ended(said: str) -> None:
                with contextlib.suppress(RuntimeError):
                    post.ended.emit(made, said)

            made = Loop(data, lambda said: ended(said))
            made.loud = (self.loud.value() / 100) ** 1.5
            self.loop = made
            self.beat.start()
        self._names()

    wanted = False

    def flip(self) -> None:
        if self.wanted:
            self.stop()
        else:
            self.wanted = True
            self.play.setText("...")
            self._render()

    def stop(self) -> None:
        self.wanted = False
        if self.loop:
            self.loop.stop()
        self.loop = None
        self.beat.stop()
        self.grid.step = -1
        self.grid.update()
        self._names()

    def _ended(self, loop: Any, said: str) -> None:
        if loop is self.loop:
            self.stop()
            if said:
                toast(self, said)

    def _walk(self) -> None:
        if not self.loop:
            return
        parts = self._playing()
        place = self.loop.place() * len(parts)
        part = parts[min(len(parts) - 1, int(place))]
        step = min(STEPS - 1, int(place % 1 * STEPS)) if part == self.part else -1
        if step != self.grid.step:
            self.grid.step = step
            self.grid.update()

    def _save(self) -> None:
        from PyQt6.QtWidgets import QFileDialog

        name = "".join(c for c in self.song["name"] if c not in '<>:"/\\|?*').strip() or "Beat"
        path, _ = QFileDialog.getSaveFileName(self, "Save the song", os.path.join(win.known_folder("Music"), name + ".wav"), "Sound (*.wav)")
        if not path:
            return
        path = path if path.lower().endswith(".wav") else path + ".wav"
        self.save_to(path)

    def save_to(self, path: str) -> None:
        one = copy.deepcopy(self.song)
        parts = one["order"] * (2 if len(one["order"]) < 3 else 1)
        toast(self, "One moment...")

        def work() -> None:
            try:
                save_wav(path, render(one, parts, False))
                done = path
            except OSError:
                log.warning("The song was not saved", exc_info=True)
                done = ""
            with contextlib.suppress(RuntimeError):
                self.post.saved.emit(done)

        win.in_background(work)

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Space:
            self.flip()
        elif a0.key() == Qt.Key.Key_Z and a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.back()
        elif a0.text().upper() in PARTS and a0.text():
            self.show_part(a0.text().upper())
        else:
            super().keyPressEvent(a0)

    def closeEvent(self, a0: Any) -> None:
        self.stop()
        self.write()
        super().closeEvent(a0)
