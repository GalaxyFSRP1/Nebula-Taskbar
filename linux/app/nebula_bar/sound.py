"""Volume, devices, a volume for every program, and the bars that move with the music. PulseAudio and PipeWire."""

import array
import cmath
import json
import logging
import math
import os
import re
import shutil
import subprocess
import threading
import time
from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal

log = logging.getLogger("nebula")
_ENV = os.environ | {"LC_ALL": "C.UTF-8", "LANG": "C.UTF-8", "LANGUAGE": "C"}


def _run(*command: str) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=5, env=_ENV, stdin=subprocess.DEVNULL).stdout or ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _list(what: str) -> list[dict[str, Any]]:
    """What pactl knows about sinks, sources or sink-inputs."""
    text = _run("pactl", "-f", "json", "list", what)
    try:
        data = json.loads(text) if text.strip() else []
        if isinstance(data, list):
            return data
    except ValueError:
        pass
    # Older ones have no JSON
    found: list[dict[str, Any]] = []
    now: dict[str, Any] = {}
    for line in _run("pactl", "list", what).splitlines():
        if match := re.match(r"^\S.* #(\d+)$", line):
            now = {"index": int(match[1]), "properties": {}, "volume": {}}
            found.append(now)
        elif match := re.match(r"^\t(Name|Description|Mute|Monitor of Sink|Sink|Source): (.*)$", line):
            key = {"Name": "name", "Description": "description", "Mute": "mute", "Monitor of Sink": "monitor_source", "Sink": "sink", "Source": "source"}[match[1]]
            now[key] = match[2] == "yes" if key == "mute" else match[2]
        elif match := re.match(r"^\tVolume: .*?(\d+)%", line):
            now["volume"] = {"all": {"value_percent": match[1] + "%"}}
        elif match := re.match(r'^\t\t([\w.-]+) = "(.*)"$', line):
            now["properties"][match[1]] = match[2]
    return found


def _percent(one: dict[str, Any]) -> int:
    values = [int(str(v.get("value_percent", "0")).strip().rstrip("%") or 0) for v in (one.get("volume") or {}).values() if isinstance(v, dict)]
    return max(values, default=0)


class Sound(QObject):
    changed = pyqtSignal()
    _news = pyqtSignal(object)

    def __init__(self) -> None:
        super().__init__()
        self.there = bool(shutil.which("pactl"))
        self.level, self.mute = 0, False
        self.mic_level, self.mic_mute, self.mic = 0, False, False
        self.out, self.into = "", ""
        self.sinks: list[dict[str, Any]] = []
        self.sources: list[dict[str, Any]] = []
        self.apps: list[dict[str, Any]] = []
        self._news.connect(self._take)
        self._dirty = threading.Event()
        self._set: dict[tuple[str, ...], str] = {}
        self._own = 0.0
        if self.there:
            threading.Thread(target=self._listen, daemon=True).start()
            threading.Thread(target=self._work, daemon=True).start()

    def _listen(self) -> None:
        """pactl tells about every change."""
        while True:
            self._dirty.set()
            try:
                with subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True, env=_ENV) as child:
                    for line in child.stdout:  # type: ignore[union-attr]
                        if "client" not in line:
                            self._dirty.set()
            except OSError:
                return
            time.sleep(5)  # the sound server is starting again

    def _work(self) -> None:
        while True:
            self._dirty.wait()
            self._dirty.clear()
            wishes, self._set = self._set, {}
            for command, value in wishes.items():
                _run(*command, value)
            if not self._dirty.is_set():
                self._news.emit(self.read())
            time.sleep(0.06)

    def read(self) -> dict[str, Any]:
        info = _run("pactl", "info")
        out = re.search(r"Default Sink: (.*)", info)
        into = re.search(r"Default Source: (.*)", info)
        sinks = _list("sinks")
        sources = [s for s in _list("sources") if not str(s.get("name", "")).endswith(".monitor")]
        return {"out": out[1].strip() if out else "", "into": into[1].strip() if into else "", "sinks": sinks, "sources": sources, "apps": _list("sink-inputs")}

    def _take(self, news: dict[str, Any]) -> None:
        self.sinks, self.sources, self.out, self.into = news["sinks"], news["sources"], news["out"], news["into"]
        self.apps = [a for a in news["apps"] if a.get("properties", {}).get("media.name") != "nebula-ears"]
        now = next((s for s in self.sinks if s.get("name") == self.out), None)
        mic = next((s for s in self.sources if s.get("name") == self.into), None)
        if time.monotonic() - self._own > 0.4:  # while you drag, the answer of a moment ago would pull it back
            self.level, self.mute = (_percent(now), bool(now.get("mute"))) if now else (0, True)
        self.mic = mic is not None
        self.mic_level, self.mic_mute = (_percent(mic), bool(mic.get("mute"))) if mic else (0, True)
        self.changed.emit()

    def _later(self, value: str, *command: str) -> None:
        self._set[command] = value
        self._dirty.set()

    def set_level(self, level: int) -> None:
        self._own = time.monotonic()
        self.level = min(100, max(0, level))
        self._later(f"{self.level}%", "pactl", "set-sink-volume", "@DEFAULT_SINK@")
        if self.mute and level:
            self.set_mute(False)
        self.changed.emit()

    def step(self, by: int) -> None:
        self.set_level(self.level + by)

    def set_mute(self, on: bool) -> None:
        self._own = time.monotonic()
        self.mute = on
        self._later(str(int(on)), "pactl", "set-sink-mute", "@DEFAULT_SINK@")
        self.changed.emit()

    def flip_mute(self) -> None:
        self.set_mute(not self.mute)

    def set_mic(self, level: int) -> None:
        self._later(f"{level}%", "pactl", "set-source-volume", "@DEFAULT_SOURCE@")

    def flip_mic(self) -> None:
        self.mic_mute = not self.mic_mute
        self._later(str(int(self.mic_mute)), "pactl", "set-source-mute", "@DEFAULT_SOURCE@")
        self.changed.emit()

    def set_app(self, index: int, level: int) -> None:
        self._later(f"{level}%", "pactl", "set-sink-input-volume", str(index))

    def mute_app(self, index: int, on: bool) -> None:
        self._later(str(int(on)), "pactl", "set-sink-input-mute", str(index))

    def use(self, name: str) -> None:
        """Everything that plays goes along to the new speaker."""
        self._later(name, "pactl", "set-default-sink")
        for app in self.apps:
            self._later(name, "pactl", "move-sink-input", str(app.get("index")))

    def use_mic(self, name: str) -> None:
        self._later(name, "pactl", "set-default-source")


_sound: Sound | None = None


def sound() -> Sound:
    global _sound
    if _sound is None:
        _sound = Sound()
    return _sound


# ------------------------------------------------ what the music looks like

SIZE = 1024
RATE = 22050
_TURN = [cmath.exp(-2j * math.pi * k / SIZE) for k in range(SIZE // 2)]
_WINDOW = [0.5 - 0.5 * math.cos(2 * math.pi * i / (SIZE - 1)) for i in range(SIZE)]


def spectrum(values: list[float]) -> list[float]:
    """How strong every tone is. Written out here so that nothing big has to be installed."""

    def work(part: list[complex], step: int) -> list[complex]:
        n = len(part)
        if n == 1:
            return part
        if n == 2:
            a, b = part
            return [a + b, a - b]
        even, odd = work(part[0::2], step * 2), work(part[1::2], step * 2)
        turned = [o * _TURN[k * step] for k, o in enumerate(odd)]
        return [e + t for e, t in zip(even, turned)] + [e - t for e, t in zip(even, turned)]

    found = work([v * w for v, w in zip(values, _WINDOW)], 1)
    return [abs(c) for c in found[: SIZE // 2]]


class Ears(QObject):
    """Hears what the speakers play, only while somebody looks. All that want the bars share it."""

    frame = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.tones = [0.0] * (SIZE // 2)
        self.loud = 0.0
        self._wanted = 0
        self._child: Any = None
        self._lock = threading.Lock()

    def want(self, on: bool) -> None:
        with self._lock:
            self._wanted = max(0, self._wanted + (1 if on else -1))
            if self._wanted and self._child is None and (shutil.which("parec") or shutil.which("pw-record")):
                self._child = True
                threading.Thread(target=self._hear, daemon=True).start()
            elif not self._wanted and self._child not in (None, True):
                self._child.terminate()

    def _hear(self) -> None:
        command = ["parec", "-d", "@DEFAULT_MONITOR@", "--format=s16le", f"--rate={RATE}", "--channels=1", "--latency-msec=40", "--stream-name=nebula-ears"]
        if not shutil.which("parec"):
            command = ["pw-record", "-P", "{ stream.capture.sink=true }", "--format=s16", f"--rate={RATE}", "--channels=1", "--latency=40ms", "-"]
        try:
            child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=_ENV)
        except OSError:
            self._child = None
            return
        self._child = child
        if not self._wanted:
            child.terminate()
        past = [0.0] * SIZE
        quiet = 0
        step = RATE // 25  # 25 pictures a second
        try:
            while data := child.stdout.read(step * 2):  # type: ignore[union-attr]
                values = array.array("h", data[: len(data) // 2 * 2])
                loud = max((abs(v) for v in values), default=0)
                past = (past + [v / 32768 for v in values])[-SIZE:]
                if loud < 12:
                    quiet += 1
                    if quiet == 8:
                        self.tones, self.loud = [0.0] * (SIZE // 2), 0.0
                        self.frame.emit()
                    if quiet >= 8:
                        continue
                else:
                    quiet = 0
                self.tones, self.loud = spectrum(past), loud / 32768
                self.frame.emit()
        except (OSError, ValueError):
            pass
        finally:
            child.wait()
            self._child = None
            self.tones, self.loud = [0.0] * (SIZE // 2), 0.0
            if self._wanted:  # the sound server went away for a moment
                time.sleep(3)
                with self._lock:
                    if self._wanted and self._child is None:
                        self._child = True
                        threading.Thread(target=self._hear, daemon=True).start()


_ears: Ears | None = None


def ears() -> Ears:
    global _ears
    if _ears is None:
        _ears = Ears()
    return _ears


class Bands:
    """Turns the tones into bars that fall softly, always about as high, also for quiet music."""

    def __init__(self, count: int):
        self.count = count
        self.bars = [0.0] * count
        self._top = 0.05
        edges = [40 * (9000 / 40) ** (i / count) for i in range(count + 1)]
        self._parts = []
        for low, high in zip(edges, edges[1:]):
            first = max(1, int(low * SIZE / RATE))
            self._parts.append((first, max(first + 1, int(high * SIZE / RATE) + 1)))

    def feed(self, tones: list[float]) -> list[float]:
        found = [math.sqrt(max(tones[a:b])) * (1 + i / self.count) for i, (a, b) in enumerate(self._parts)]
        most = max(found, default=0.0)
        self._top = max(0.4, most, self._top * 0.985)
        for i, value in enumerate(found):
            now = value / self._top if most > 0.02 else 0.0
            self.bars[i] = now if now > self.bars[i] else self.bars[i] * 0.78 + now * 0.22
            if self.bars[i] < 0.005:
                self.bars[i] = 0.0
        return self.bars
