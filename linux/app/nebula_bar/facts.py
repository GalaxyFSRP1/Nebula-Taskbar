"""The computer in numbers, read once for everything that shows them."""

import logging
import os
import time
from collections import deque
from datetime import date
from typing import Any

import psutil
from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from nebula_apps.look import art, read_json, write_json

log = logging.getLogger("nebula")
LONG = 900  # half an hour of what was read every 2 seconds


def heat() -> float | None:
    """The processor in degrees Celsius."""
    try:
        all_ = psutil.sensors_temperatures()
    except (AttributeError, OSError):
        return None
    for name in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz"):
        if found := [s.current for s in all_.get(name, []) if s.current and 0 < s.current < 130]:
            return max(found)
    return None


class Facts(QObject):
    fresh = pyqtSignal()
    _cards = pyqtSignal(object)

    def __init__(self) -> None:
        super().__init__()
        self.cpu = self.memory = self.down = self.up = 0.0
        self.used = self.total = 0
        self.heat: float | None = None
        self.gpu: Any = None
        self.past: dict[str, deque[float]] = {name: deque(maxlen=LONG) for name in ("cpu", "gpu", "memory", "down", "up")}
        self.rest = False  # during a game
        self.disk = (0, 0)
        self._net = self._bytes()
        self._then = time.monotonic()
        self._busy = False
        self._api: Any = None
        self._beat = 0
        self._sums = read_json(art("traffic.json"), {})
        self._saved = time.monotonic()
        psutil.cpu_percent()
        self._cards.connect(self._take)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.look)
        self.timer.start(1000)
        self._gpu()
        QTimer.singleShot(300, self.look)

    @staticmethod
    def _bytes() -> tuple[int, int]:
        """Only real cards. What a container or a VPN moves goes through one of those too."""
        try:
            got = sent = 0
            for name, one in psutil.net_io_counters(pernic=True).items():
                if os.path.exists(f"/sys/class/net/{name}/device") or name.startswith(("wl", "en", "eth", "ww", "usb")):
                    got, sent = got + one.bytes_recv, sent + one.bytes_sent
            return got, sent
        except OSError:
            return 0, 0

    def look(self) -> None:
        self._beat += 1
        if self.rest and self._beat % 5:
            return
        now, net = time.monotonic(), self._bytes()
        gone = max(0.2, now - self._then)
        got, sent = max(0, net[0] - self._net[0]), max(0, net[1] - self._net[1])
        self.down, self.up = got / gone, sent / gone
        self._net, self._then = net, now
        today = date.today().isoformat()
        if self._sums.get("day") != today:
            self._sums = {"day": today, "today": [0, 0], "all": self._sums.get("all", [0, 0])}
        for name in ("today", "all"):
            self._sums[name] = [self._sums[name][0] + got, self._sums[name][1] + sent]
        if now - self._saved > 60:
            self.save()
        if self._beat % 2:
            self.cpu = psutil.cpu_percent()
            memory = psutil.virtual_memory()
            self.memory, self.used, self.total = memory.percent, memory.total - memory.available, memory.total
            self.past["cpu"].append(self.cpu)
            self.past["memory"].append(self.memory)
            self.past["gpu"].append(self.gpu.utilization if self.gpu else 0)
            self.past["down"].append(self.down)
            self.past["up"].append(self.up)
            self._gpu()
        if self._beat % 10 == 1:
            self.heat = heat()
        if self._beat % 60 == 1:
            try:
                disk = psutil.disk_usage(os.path.expanduser("~"))
                self.disk = (disk.free, disk.total)
            except OSError:
                pass
        self.fresh.emit()

    def sums(self) -> tuple[list[int], list[int]]:
        return self._sums.get("today", [0, 0]), self._sums.get("all", [0, 0])

    def save(self) -> None:
        self._saved = time.monotonic()
        try:
            write_json(art("traffic.json"), self._sums)
        except OSError:
            log.info("The traffic could not be saved")

    def _gpu(self) -> None:
        if self._busy:
            return
        self._busy = True

        def work() -> None:
            card = None
            try:
                from core.widgets.services.gpu.gpu_api import GpuApi

                if self._api is None:
                    self._api = GpuApi()
                    self._api.prime()
                if self._api.there():
                    card = next(iter(self._api.collect()), None)
                else:
                    self._cards.emit(None)
                    return  # stays busy: there is nothing to ask
            except Exception:
                log.info("No numbers of the graphics card", exc_info=True)
            self._busy = False
            self._cards.emit(card)

        from nebula_apps import win

        win.in_background(work)  # reused worker instead of a new thread every 2 seconds

    def _take(self, card: Any) -> None:
        self.gpu = card


_facts: Facts | None = None


def facts() -> Facts:
    global _facts
    if _facts is None:
        _facts = Facts()
    return _facts


def amount(number: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if number < 1000 or unit == "TB":
            return f"{number:.0f} {unit}" if number >= 10 or unit == "B" else f"{number:.1f} {unit}"
        number /= 1024
    return ""


def speed(number: float) -> str:
    """Bits, like the speed of an internet connection is told."""
    number *= 8
    for unit in ("bps", "Kbps", "Mbps", "Gbps"):
        if number < 1000 or unit == "Gbps":
            return f"{number:.0f} {unit}" if number >= 10 or unit == "bps" else f"{number:.1f} {unit}"
        number /= 1000
    return ""
