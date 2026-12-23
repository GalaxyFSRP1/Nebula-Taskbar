"""Your time: how long you used the PC today, and which programs. Counted on this PC, and never sent anywhere."""

import logging
import os
import threading
import time
from datetime import date, timedelta
from typing import Any

from PyQt6.QtCore import QLocale, QRectF, Qt, QTime, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, art, look, read_json, write_json

log = logging.getLogger("nebula")

KEEP = 35  # days
AWAY = 120  # seconds without mouse and keyboard before it stops counting
NOBODY = ("", "nebula-taskbar", "gnome-shell", "plasmashell", "lockapp.exe", "logonui.exe", "searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe", "nebula.exe", "yasb.exe", "taskbarhider.exe")
LIMITS = [("No limit", 0), ("30 minutes", 30), ("1 hour", 60), ("2 hours", 120), ("3 hours", 180), ("4 hours", 240), ("6 hours", 360)]
_lock = threading.RLock()


def is_on() -> bool:
    return bool(win.reg_get(win.OWN_KEY, "Time", 0))


def _good(day: Any) -> dict[str, Any] | None:
    if not isinstance(day, dict) or not isinstance(day.get("apps"), dict):
        return None
    hours = day.get("hours")
    hours = [float(h) if isinstance(h, (int, float)) else 0.0 for h in hours] if isinstance(hours, list) and len(hours) == 24 else [0.0] * 24
    return {"apps": {str(k): float(v) for k, v in day["apps"].items() if isinstance(v, (int, float))}, "hours": hours}


def read() -> dict[str, Any]:
    data = read_json(art("time.json"), {})
    days = data.get("days") if isinstance(data, dict) else None
    limits = data.get("limits") if isinstance(data, dict) else None
    return {
        "days": {str(k): good for k, v in days.items() if (good := _good(v))} if isinstance(days, dict) else {},
        "limits": {str(k): int(v) for k, v in limits.items() if isinstance(v, (int, float)) and v > 0} if isinstance(limits, dict) else {},
    }


def set_limit(program: str, minutes: int) -> None:
    with _lock:
        data = read()
        data["limits"].pop(program, None)
        if minutes:
            data["limits"][program] = int(minutes)
        write_json(art("time.json"), data)


def forget() -> None:
    with _lock:
        write_json(art("time.json"), {"days": {}, "limits": read()["limits"]})
        if Count.now:
            Count.now.fresh = {}


def day(which: date) -> dict[str, Any]:
    """One day, with the last minute that is not written down yet."""
    with _lock:
        found = read()["days"].get(which.isoformat()) or {"apps": {}, "hours": [0.0] * 24}
        if Count.now and (more := Count.now.fresh.get(which.isoformat())):
            _join(found, more)
        return found


def _join(day_: dict[str, Any], more: dict[str, Any]) -> None:
    for name, seconds in more["apps"].items():
        day_["apps"][name] = day_["apps"].get(name, 0.0) + seconds
    day_["hours"] = [a + b for a, b in zip(day_["hours"], more["hours"])]


def total(day_: dict[str, Any]) -> float:
    return sum(day_["apps"].values())


def said(seconds: float) -> str:
    hours, minutes = divmod(int(seconds // 60), 60)
    return f"{hours} h {minutes} min" if hours and minutes else f"{hours} h" if hours else f"{minutes} min"


class Count:
    """look() is called every few seconds from a thread. It gives back a word when a limit is reached."""

    now: "Count | None" = None

    def __init__(self) -> None:
        Count.now = self
        self.fresh: dict[str, dict[str, Any]] = {}  # not on the disk yet
        self._then = time.monotonic()
        self._saved = self._then
        self._told: set[tuple[str, str]] = set()

    def look(self, moment: float | None = None) -> tuple[str, str] | None:
        now = moment if moment is not None else time.monotonic()
        gone, self._then = now - self._then, now
        if not is_on():
            if self.fresh:
                self.save()
            return None
        if gone > 30:  # the PC was asleep
            gone = 5
        program = win.front_program()
        if program in NOBODY or (win.idle_seconds() > AWAY and not win.full_screen()):
            if self.fresh and now - self._saved >= 60:
                self.save()
            return None
        today = date.today().isoformat()
        with _lock:
            part = self.fresh.setdefault(today, {"apps": {}, "hours": [0.0] * 24})
            part["apps"][program] = part["apps"].get(program, 0.0) + gone
            part["hours"][time.localtime().tm_hour] += gone
        if now - self._saved < 60:
            return None
        self._saved = now
        self.save()
        return self._limit(today, program)

    def _limit(self, today: str, program: str) -> tuple[str, str] | None:
        minutes = read()["limits"].get(program)
        if not minutes or (today, program) in self._told or day(date.today())["apps"].get(program, 0) < minutes * 60:
            return None
        self._told.add((today, program))
        from nebula_apps.routines import _nice

        return f"{said(minutes * 60)} of {_nice(program)} today", "That is the limit you picked. Time for a break?"

    def save(self) -> None:
        with _lock:
            data = read()
            for which, more in self.fresh.items():
                _join(data["days"].setdefault(which, {"apps": {}, "hours": [0.0] * 24}), more)
            old = (date.today() - timedelta(KEEP)).isoformat()
            data["days"] = {
                k: {"apps": {n: round(s, 1) for n, s in v["apps"].items()}, "hours": [round(h, 1) for h in v["hours"]]}
                for k, v in sorted(data["days"].items())
                if k >= old
            }  # fmt: skip
            try:
                write_json(art("time.json"), data)
                self.fresh = {}
            except OSError:
                log.warning("The time could not be saved", exc_info=True)


def file_there() -> bool:
    return os.path.exists(art("time.json"))


class Bars(QWidget):
    """Bars in a row, one of them chosen. For the week, and for the hours of a day."""

    picked = pyqtSignal(int)

    def __init__(self, values: list[float], names: list[str], at: int = -1, high: int = 150, words: bool = False):
        super().__init__()
        self.values, self.names, self.at, self.words = values, names, at, words
        self.over = -1
        self.setFixedHeight(high)
        self.setMouseTracking(True)

    def _index(self, x: float) -> int:
        index = int((x - 14) / max(1.0, (self.width() - 28) / len(self.values)))
        return index if 0 <= index < len(self.values) else -1

    def mouseMoveEvent(self, a0: Any) -> None:
        self.over = self._index(a0.position().x())
        if self.words:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        elif self.over >= 0:
            self.setToolTip(f"{said(self.values[self.over])}" if self.values[self.over] >= 60 else "")
        self.update()

    def leaveEvent(self, a0: Any) -> None:
        self.over = -1
        self.update()

    def mousePressEvent(self, a0: Any) -> None:
        if self.words and (index := self._index(a0.position().x())) >= 0:
            self.picked.emit(index)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(QPen(QColor(140, 180, 255, 40), 1))
        paint.setBrush(QColor(4, 8, 22, 120))
        paint.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)
        font = QFont()
        font.setFamilies(["Nebula UI", "Segoe UI"])
        font.setPixelSize(12)
        paint.setFont(font)
        wide = (self.width() - 28) / len(self.values)
        top, bottom = 30.0 if self.words else 14.0, self.height() - 28.0
        most = max([*self.values, 60.0])
        for i, value in enumerate(self.values):
            left = 14 + i * wide
            thick = min(54.0, wide * 0.62)
            high = max(3.0, (bottom - top) * value / most) if value > 0 else 3.0
            bar = QRectF(left + (wide - thick) / 2, bottom - high, thick, high)
            paint.setPen(Qt.PenStyle.NoPen)
            chosen = i == self.at or i == self.over
            if value > 0:
                paint.setBrush(look.gradient(14, 0, self.width() - 14, 0, 255 if chosen or not self.words else 130))
            else:
                paint.setBrush(QColor(255, 255, 255, 24))
            round_ = min(5.0, thick / 3, high / 2)
            paint.drawRoundedRect(bar, round_, round_)
            paint.setPen(QColor(TEXT if chosen else SOFT))
            paint.drawText(QRectF(left - 6, bottom + 5, wide + 12, 18), Qt.AlignmentFlag.AlignCenter, self.names[i])
            if self.words and value >= 60:
                hours, minutes = divmod(int(value // 60), 60)
                paint.drawText(QRectF(left - 6, bar.top() - 20, wide + 12, 16), Qt.AlignmentFlag.AlignCenter, f"{hours}:{minutes:02d}")


class Share(QWidget):
    """A thin line that shows how much of the day a program took."""

    def __init__(self, part: float):
        super().__init__()
        self.part = part
        self.setFixedSize(170, 8)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(150, 175, 230, 45))
        paint.drawRoundedRect(QRectF(0, 1, 170, 6), 3, 3)
        paint.setBrush(look.gradient(0, 0, 170, 0))
        paint.drawRoundedRect(QRectF(0, 1, max(6.0, 170 * self.part), 6), 3, 3)


def week(until: date) -> tuple[list[float], list[str], list[date]]:
    dates = [until - timedelta(6 - i) for i in range(7)]
    place = QLocale.system()
    return [total(day(d)) for d in dates], ["Today" if d == date.today() else place.dayName(d.isoweekday(), QLocale.FormatType.ShortFormat) for d in dates], dates


def hour_names() -> list[str]:
    place = QLocale.system()
    half = "AP" in place.timeFormat(QLocale.FormatType.ShortFormat).upper()
    return [(QTime(h, 0).toString("h AP").lower() if half else str(h)) if h % 3 == 0 else "" for h in range(24)]
