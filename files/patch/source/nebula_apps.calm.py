"""Calm sounds for work and sleep: rain, waves, space and a fan. All of them are made here, so there is nothing to download."""

import array
import logging
import math
import os
import random
import struct
import subprocess
import threading
from typing import Any

from nebula_apps import win
from nebula_apps.look import art

log = logging.getLogger("nebula")
RATE, LONG = 22050, 14  # seconds, then it starts again without a gap
KINDS = {"rain": "Rain", "waves": "Waves", "space": "Space", "fan": "Fan"}
_now = ""
_play: Any = None
_lock = threading.Lock()


def make(kind: str, volume: float) -> array.array:
    """One round of it. The end runs over into the start, so nobody hears where it begins."""
    count, over = RATE * LONG, RATE * 2
    noise = random.Random(7)
    out: list[float] = []
    low = deep = slow = 0.0
    drops = [0.0] * (count + over)
    if kind == "rain":
        for _ in range(LONG * 75):
            at, loud, tone = noise.randrange(count), noise.random() ** 3 * 0.5, noise.uniform(0.35, 1.1)
            for i in range(180):
                drops[at + i] += loud * math.exp(-i / 34) * math.sin(tone * i)
    for i in range(count + over):
        white = noise.random() * 2 - 1
        low += 0.18 * (white - low)
        deep += 0.02 * (white - deep)
        slow += 0.0035 * (white - slow)
        turn = 2 * math.pi * i / count  # whole turns in one round, so that they meet too
        if kind == "rain":
            out.append(0.55 * (white - low) * 0.42 + low * 0.5 + drops[i])
        elif kind == "waves":
            swell = 0.5 - 0.5 * math.cos(2 * turn)
            out.append((0.25 + 0.95 * swell**2) * (deep * 2.6 + low * 0.55 * swell + (white - low) * 0.1 * swell**3))
        elif kind == "space":
            tone = 0.10 * math.sin(55 * LONG * turn) + 0.07 * math.sin(82 * LONG * turn + math.sin(turn)) + 0.05 * math.sin(110 * LONG * turn + 2 * math.sin(2 * turn))
            out.append(slow * 9 + deep * 0.9 + tone * (0.75 + 0.25 * math.sin(turn)))
        else:
            out.append(deep * 3.4 + low * 0.35 + 0.03 * math.sin(118 * LONG * turn))
    for i in range(over):  # the last two seconds are mixed under the first two
        share = i / over
        out[i] = out[i] * math.sqrt(share) + out[count + i] * math.sqrt(1 - share)
    top = max(map(abs, out[:count])) or 1.0
    # Loud drops may be cut a little, so that the rest is not too quiet
    scale = 32000 * volume / (top * (0.62 if kind == "rain" else 1.0))
    return array.array("h", (max(-32000, min(32000, int(v * scale))) for v in out[:count]))


def _file(kind: str, volume: float) -> str:
    path = os.path.join(art("calm"), f"{kind}-{round(volume * 100)}.wav")
    if os.path.isfile(path) and os.path.getsize(path) == 44 + RATE * LONG * 2:
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for name in os.listdir(os.path.dirname(path)):  # other volumes of the same
        if name.startswith(kind + "-") and name.endswith(".wav"):
            try:
                os.unlink(os.path.join(os.path.dirname(path), name))
            except OSError:
                pass
    data = make(kind, volume).tobytes()
    with open(path + ".new", "wb") as file:
        file.write(b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE * 2, 2, 16) + b"data" + struct.pack("<I", len(data)) + data)
    os.replace(path + ".new", path)
    return path


class _Pipe:
    """Linux: a player that gets the sound again and again."""

    def __init__(self, path: str):
        import shutil

        for command in (["pacat", "--playback", "--format=s16le", f"--rate={RATE}", "--channels=1", "--client-name=NebulaMapper", "--stream-name=Calm sounds"], ["pw-cat", "-p", "--format=s16", f"--rate={RATE}", "--channels=1", "-"], ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(RATE), "-c", "1"]):
            if shutil.which(command[0]):
                self.player = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                break
        else:
            raise OSError("there is no player")
        with open(path, "rb") as file:
            self.data = file.read()[44:]
        threading.Thread(target=self._feed, daemon=True).start()

    def _feed(self) -> None:
        try:
            while self.player.stdin:
                self.player.stdin.write(self.data)
        except (OSError, ValueError):
            pass  # stopped

    def stop(self) -> None:
        self.player.terminate()
        try:
            self.player.wait(2)
        except subprocess.TimeoutExpired:
            self.player.kill()


def now() -> str:
    return _now


def volume() -> int:
    value = win.reg_get(win.OWN_KEY, "CalmVolume", 40)
    return min(100, max(5, value)) if isinstance(value, int) else 40


def set_volume(value: int) -> None:
    win.reg_set(win.OWN_KEY, "CalmVolume", int(value))
    if _now:
        play(_now)


def _stop() -> None:
    global _play
    if win.LINUX:
        if _play:
            _play.stop()
    elif _play:
        import winsound

        winsound.PlaySound(None, 0)
    _play = None


def play(kind: str) -> bool:
    """An empty kind is quiet. Making a sound takes a moment, so call this from a thread."""
    global _now, _play
    with _lock:
        _stop()
        _now = ""
        if kind not in KINDS:
            return True
        try:
            path = _file(kind, volume() / 100)
            if win.LINUX:
                _play = _Pipe(path)
            else:
                _wind(path)
                _play = path
        except (OSError, RuntimeError):
            log.warning("%s can't be played", kind, exc_info=True)
            return False
        _now = kind
        return True


def _wind(path: str) -> None:
    import winsound

    winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP | winsound.SND_NODEFAULT)


def again() -> None:
    """Windows plays one sound at a time for a program, so a bell of ours ends this one. It goes on after the bell."""
    if not win.LINUX and _play:
        def later() -> None:
            with _lock:
                if _play:
                    _wind(_play)

        timer = threading.Timer(2.5, later)
        timer.daemon = True
        timer.start()


def close() -> None:
    with _lock:
        _stop()
