"""Calm sounds for work and sleep, alone or mixed. All of them are made here, so there is nothing to download."""

import array
import hashlib
import json
import logging
import math
import os
import random
import struct
import subprocess
import threading
import time
from typing import Any

from nebula_apps import win
from nebula_apps.look import art

log = logging.getLogger("nebula")
RATE, LONG = 22050, 14  # seconds, then it starts again without a gap
ALONE = ("rain", "waves", "fire", "brook", "wind", "night", "train", "space", "fan")
KINDS = {"rain": "Rain", "waves": "Waves", "fire": "Campfire", "brook": "Stream", "wind": "Wind", "night": "Summer night", "train": "Train", "space": "Space", "fan": "Fan", "mix": "My mix"}
_now = ""
_play: Any = None
_lock = threading.Lock()
_end: Any = None  # the timer that stops it, and when
_until = 0.0


def _events(kind: str, noise: random.Random) -> list[float]:
    """The single sounds in it. They go around the end by themselves."""
    count = RATE * LONG
    out = [0.0] * count
    if kind == "fire":
        for _ in range(LONG * 9):  # a crack, and often some more right after it
            at, loud = noise.randrange(count), 0.15 + noise.random() ** 4
            for _ in range(noise.choice((1, 1, 2, 5))):
                fade = noise.uniform(12, 70)
                for i in range(round(fade * 5)):
                    out[(at + i) % count] += loud * math.exp(-i / fade) * (noise.random() * 2 - 1)
                at += noise.randrange(300, 2600)
                loud *= noise.uniform(0.4, 0.9)
    elif kind == "brook":
        for _ in range(LONG * 34):  # bubbles: a short tone that goes up
            at, loud, tone, long = noise.randrange(count), noise.random() ** 2 * 0.22, noise.uniform(380, 1500), noise.randrange(500, 1900)
            rise, turn = noise.uniform(1.1, 1.7), 0.0
            for i in range(long):
                share = i / long
                turn += 2 * math.pi * tone * (1 + (rise - 1) * share) / RATE
                out[(at + i) % count] += loud * math.sin(math.pi * share) ** 2 * math.sin(turn)
    elif kind == "night":
        for tone, every, parts, loud, start in ((4310, 0.7, 3, 0.10, 0.0), (3870, 1.0, 4, 0.06, 0.33), (4720, 1.4, 2, 0.05, 0.61)):  # three crickets
            for chirp in range(round(LONG / every)):
                if noise.random() < 0.12:
                    continue
                for part in range(parts):
                    at = round((start + chirp * every + part * 0.045 + noise.uniform(0, 0.012)) * RATE)
                    for i in range(700):
                        out[(at + i) % count] += loud * math.sin(math.pi * i / 700) ** 2 * math.sin(2 * math.pi * tone * i / RATE)
    elif kind == "train":
        for wheel in range(LONG):  # over a gap in the rails, two wheels each time
            for later, loud in ((0.0, 0.8), (0.17, 0.62)):
                at, low = round((wheel + later) * RATE), 0.0
                for i in range(2600):
                    low += 0.16 * (noise.random() * 2 - 1 - low)
                    out[(at + i) % count] += loud * math.exp(-i / 520) * (low * 1.5 + 0.35 * math.sin(2 * math.pi * 74 * i / RATE))
    return out


def raw(kind: str) -> array.array:
    """One sound as loud as it can be. Making it takes a second, so it is kept."""
    path = os.path.join(art("calm"), f"{kind}.raw")
    made = array.array("h")
    try:
        with open(path, "rb") as file:
            made.frombytes(file.read())
        if len(made) == RATE * LONG:
            return made
    except (OSError, ValueError):
        pass
    made = make(kind, 1.0)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".new", "wb") as file:
            file.write(made.tobytes())
        os.replace(path + ".new", path)
    except OSError:
        log.debug("%s was not kept", kind, exc_info=True)
    return made


def mixed(mix: dict[str, int], volume: float) -> array.array:
    parts = [(share / 100, raw(kind)) for kind, share in mix.items()]
    out = [0.0] * (RATE * LONG)
    for share, part in parts:
        out = [a + share * b for a, b in zip(out, part)]
    scale = volume * min(1.0, 32000 / (max(map(abs, out), default=0) or 1.0))
    return array.array("h", (int(v * scale) for v in out))


def make(kind: str, volume: float) -> array.array:
    """One round of it. The end runs over into the start, so nobody hears where it begins."""
    count, over = RATE * LONG, RATE * 2
    noise = random.Random(7)
    out: list[float] = []
    low = deep = slow = whistle = spin = 0.0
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
        elif kind == "fire":
            out.append((deep * 0.7 + low * 0.16) * (0.8 + 0.2 * math.sin(3 * turn)) + (white - low) * 0.022)
        elif kind == "brook":
            out.append(low * 0.34 + (white - low) * 0.05 * (0.8 + 0.2 * math.sin(5 * turn)))
        elif kind == "wind":
            blow = 0.5 + 0.28 * math.sin(turn) + 0.22 * math.sin(3 * turn + 1.3)
            pitch = 2 * math.sin(math.pi * (260 + 420 * blow) / RATE)  # it whistles higher when it blows more
            whistle += pitch * spin
            spin += pitch * (white - whistle - 0.16 * spin)
            out.append((0.12 + blow**2) * (spin * 0.3 + deep * 1.1))
        elif kind == "night":
            out.append(deep * 0.16 + (white - low) * 0.006)
        elif kind == "train":
            out.append(deep * 1.1 + low * 0.26 * (0.8 + 0.2 * math.sin(7 * turn)))
        else:
            out.append(deep * 3.4 + low * 0.35 + 0.03 * math.sin(118 * LONG * turn))
    for i in range(over):  # the last two seconds are mixed under the first two
        share = i / over
        out[i] = out[i] * math.sqrt(share) + out[count + i] * math.sqrt(1 - share)
    if kind in ("fire", "brook", "night", "train"):
        out = [a + b for a, b in zip(out, _events(kind, noise))]
    top = max(map(abs, out[:count])) or 1.0
    # Loud drops may be cut a little, so that the rest is not too quiet
    scale = 32000 * volume / (top * {"rain": 0.62, "fire": 0.5, "brook": 0.7}.get(kind, 1.0))
    return array.array("h", (max(-32000, min(32000, int(v * scale))) for v in out[:count]))


def mix() -> dict[str, int]:
    """The loudness of each sound in your own mix."""
    try:
        found = json.loads(str(win.reg_get(win.OWN_KEY, "CalmMix", "") or "{}"))
    except ValueError:
        found = {}
    good = {k: min(100, v) for k, v in found.items() if k in ALONE and isinstance(v, int) and v > 0} if isinstance(found, dict) else {}
    return good or {"rain": 55, "fire": 80}


def set_mix(new: dict[str, int]) -> None:
    win.reg_set(win.OWN_KEY, "CalmMix", json.dumps(new))


def _file(kind: str, volume: float) -> str:
    own = mix() if kind == "mix" else {}
    path = os.path.join(art("calm"), f"{kind}-{hashlib.md5(json.dumps(own, sort_keys=True).encode()).hexdigest()[:8] if own else ''}{round(volume * 100)}.wav")
    if os.path.isfile(path) and os.path.getsize(path) == 44 + RATE * LONG * 2:
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for name in os.listdir(os.path.dirname(path)):  # other volumes of the same
        if name.startswith(kind + "-") and name.endswith(".wav"):
            try:
                os.unlink(os.path.join(os.path.dirname(path), name))
            except OSError:
                pass
    data = (mixed(own, volume) if own else array.array("h", (int(v * volume) for v in raw(kind)))).tobytes()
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


def left() -> int:
    """Seconds until it stops by itself, or 0."""
    return max(0, round(_until - time.time())) if _until else 0


def stop_in(minutes: int) -> None:
    global _end, _until
    if _end:
        _end.cancel()
    _end, _until = None, 0.0
    if minutes > 0:
        _until = time.time() + minutes * 60
        _end = threading.Timer(minutes * 60, _over)
        _end.daemon = True
        _end.start()


def _over() -> None:
    stop_in(0)
    play("")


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
            stop_in(0)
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
