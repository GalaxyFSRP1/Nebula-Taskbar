"""How busy and how warm the graphics card is: from the kernel for AMD and Intel, from nvidia-smi for NVIDIA."""

import glob
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from typing import Any


@dataclass
class Card:
    utilization: int = 0
    temp: int = 0
    mem_used: int = 0  # MB
    mem_total: int = 0
    name: str = ""


def _number(path: str) -> int | None:
    try:
        with open(path, encoding="ascii") as file:
            return int(file.read().strip())
    except (OSError, ValueError):
        return None


class GpuApi:
    def __init__(self, _which: Any = None):
        self.cards = [os.path.realpath(p) for p in sorted(glob.glob("/sys/class/drm/card[0-9]/device"))]
        self.nvidia = shutil.which("nvidia-smi") if os.path.exists("/proc/driver/nvidia") or os.path.exists("/dev/nvidia0") else None
        self._idle: dict[str, tuple[float, int]] = {}
        self._last: tuple[float, list[Card]] = (0.0, [])

    def there(self) -> bool:
        return bool(self.nvidia) or any(self._busy(path) is not None for path in self.cards)

    def prime(self) -> None:
        for path in self.cards:
            self._busy(path)

    def _busy(self, path: str) -> int | None:
        if (now := _number(os.path.join(path, "gpu_busy_percent"))) is not None:  # AMD
            return now
        # Intel tells how long it was asleep, so the rest of the time it was busy
        for place in glob.glob(os.path.join(path, "drm/card*/gt/gt*/rc6_residency_ms")) + glob.glob(os.path.join(path, "tile*/gt*/gtidle/idle_residency_ms")):
            asleep, moment = _number(place), time.monotonic()
            if asleep is None:
                continue
            before = self._idle.get(place)
            self._idle[place] = (moment, asleep)
            if before and moment > before[0]:
                return min(100, max(0, round(100 - (asleep - before[1]) / (moment - before[0]) / 10)))
            return 0
        return None

    def collect(self) -> list[Card]:
        if time.monotonic() - self._last[0] < 0.7:
            return self._last[1]
        found = []
        if self.nvidia:
            try:
                text = subprocess.run([self.nvidia, "--query-gpu=utilization.gpu,temperature.gpu,memory.used,memory.total,name", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=4).stdout
                for line in text.splitlines():
                    parts = [p.strip() for p in line.split(",")]
                    numbers = [int(p) if re.fullmatch(r"\d+", p) else 0 for p in parts[:4]]
                    found.append(Card(*numbers, name=parts[4]))
            except (OSError, subprocess.SubprocessError, IndexError, TypeError):
                pass
        for path in self.cards:
            busy = self._busy(path)
            if busy is None:
                continue
            heat = next((h for p in glob.glob(os.path.join(path, "hwmon/hwmon*/temp1_input")) if (h := _number(p)) is not None), 0)
            found.append(Card(busy, round(heat / 1000), (_number(os.path.join(path, "mem_info_vram_used")) or 0) >> 20, (_number(os.path.join(path, "mem_info_vram_total")) or 0) >> 20))
        found.sort(key=lambda c: -c.mem_total)  # the big one first, when there are two
        self._last = (time.monotonic(), found)
        return found

    def close(self) -> None: ...
