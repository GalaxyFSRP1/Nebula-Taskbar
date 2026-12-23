"""The clock: other cities, timers, a stopwatch and alarms. Timers and alarms go on when the window is closed."""

import math
import os
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from PyQt6.QtCore import QLocale, QPointF, QRectF, Qt, QTime, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QCompleter, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps.look import SOFT, TEXT, NebulaWindow, Switch, art, button, label, look, mark, read_json, toast, write_json

PLACES = {
    "Amsterdam": "Europe/Amsterdam", "Anchorage": "America/Anchorage", "Athens": "Europe/Athens", "Atlanta": "America/New_York", "Auckland": "Pacific/Auckland",
    "Bangkok": "Asia/Bangkok", "Barcelona": "Europe/Madrid", "Beijing": "Asia/Shanghai", "Berlin": "Europe/Berlin", "Bogota": "America/Bogota",
    "Boston": "America/New_York", "Brussels": "Europe/Brussels", "Buenos Aires": "America/Argentina/Buenos_Aires", "Cairo": "Africa/Cairo",
    "Cape Town": "Africa/Johannesburg", "Charlotte": "America/New_York", "Chicago": "America/Chicago", "Copenhagen": "Europe/Copenhagen", "Dallas": "America/Chicago",
    "Delhi": "Asia/Kolkata", "Denver": "America/Denver", "Dubai": "Asia/Dubai", "Dublin": "Europe/Dublin", "Halifax": "America/Halifax", "Helsinki": "Europe/Helsinki",
    "Hong Kong": "Asia/Hong_Kong", "Honolulu": "Pacific/Honolulu", "Houston": "America/Chicago", "Istanbul": "Europe/Istanbul", "Jakarta": "Asia/Jakarta",
    "Karachi": "Asia/Karachi", "Kyiv": "Europe/Kyiv", "Lagos": "Africa/Lagos", "Lima": "America/Lima", "Lisbon": "Europe/Lisbon", "London": "Europe/London",
    "Los Angeles": "America/Los_Angeles", "Madrid": "Europe/Madrid", "Manila": "Asia/Manila", "Melbourne": "Australia/Melbourne", "Mexico City": "America/Mexico_City",
    "Miami": "America/New_York", "Montreal": "America/Toronto", "Moscow": "Europe/Moscow", "Mumbai": "Asia/Kolkata", "Nairobi": "Africa/Nairobi",
    "New York": "America/New_York", "Oslo": "Europe/Oslo", "Paris": "Europe/Paris", "Perth": "Australia/Perth", "Phoenix": "America/Phoenix", "Prague": "Europe/Prague",
    "Rome": "Europe/Rome", "San Francisco": "America/Los_Angeles", "Santiago": "America/Santiago", "Sao Paulo": "America/Sao_Paulo", "Seattle": "America/Los_Angeles",
    "Seoul": "Asia/Seoul", "Singapore": "Asia/Singapore", "Stockholm": "Europe/Stockholm", "Sydney": "Australia/Sydney", "Taipei": "Asia/Taipei", "Tehran": "Asia/Tehran",
    "Tokyo": "Asia/Tokyo", "Toronto": "America/Toronto", "UTC": "UTC", "Vancouver": "America/Vancouver", "Vienna": "Europe/Vienna", "Warsaw": "Europe/Warsaw",
    "Zurich": "Europe/Zurich",
}  # fmt: skip
START = ["London", "Los Angeles", "Tokyo"]
LENGTHS = (1, 3, 5, 10, 15, 25, 45, 60)
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
LATE = 600  # seconds: an alarm the PC slept through is still told for this long


# ------------------------------------------------ what is kept, in clock.json


def _path() -> str:
    return art("clock.json")


def read() -> dict[str, Any]:
    data = read_json(_path(), {})
    data = data if isinstance(data, dict) else {}
    cities = data.get("cities")
    watch = data.get("watch")
    return {
        "cities": [c for c in cities if c in PLACES] if isinstance(cities, list) else list(START),
        "timers": [t for t in data.get("timers") or [] if isinstance(t, dict) and isinstance(t.get("length"), (int, float)) and isinstance(t.get("id"), int)],
        "alarms": [a for a in data.get("alarms") or [] if isinstance(a, dict) and isinstance(a.get("at"), str) and QTime.fromString(a["at"], "HH:mm").isValid()],
        "watch": watch if isinstance(watch, dict) and isinstance(watch.get("sum"), (int, float)) else {"sum": 0.0, "since": None, "laps": []},
    }


def save(data: dict[str, Any]) -> None:
    write_json(_path(), data)


def _new_id(every: list[dict[str, Any]]) -> int:
    return max((int(e.get("id", 0)) for e in every), default=0) + 1


def left(timer: dict[str, Any], now: float) -> float:
    """Seconds to go. A timer has an end while it runs, and what was left while it waits."""
    end = timer.get("end")
    return max(0.0, float(end) - now) if end else float(timer.get("left", timer["length"]))


def start_timer(seconds: float, text: str = "") -> None:
    data = read()
    data["timers"].append({"id": _new_id(data["timers"]), "length": seconds, "text": text, "end": time.time() + seconds})
    save(data)


def due_alarm(alarm: dict[str, Any], now: datetime) -> bool:
    """Whether it should go off, and has not for this moment already."""
    if not alarm.get("on", True):
        return False
    hour, minute = map(int, alarm["at"].split(":"))
    then = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if then > now:
        then -= timedelta(days=1)  # just before midnight, told just after it
    days = alarm.get("days") or []
    if days and then.weekday() not in days:
        return False
    # Not for a moment before the alarm was made or changed
    return (now - then).total_seconds() < LATE and float(alarm.get("told") or 0) < then.timestamp()


def next_alarm(alarm: dict[str, Any], now: datetime) -> datetime:
    hour, minute = map(int, alarm["at"].split(":"))
    then = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    for _ in range(8):
        if then > now and (not alarm.get("days") or then.weekday() in alarm["days"]):
            break
        then += timedelta(days=1)
    return then


class Bell:
    """Asked every second by the part that is always there."""

    def __init__(self) -> None:
        self.stamp: Any = None
        self.data: dict[str, Any] | None = None

    def ring(self, now: float | None = None) -> list[str]:
        """What has to be said now. A timer goes away after it, an alarm without days switches itself off."""
        try:
            facts = os.stat(_path())
        except OSError:
            return []
        stamp = (facts.st_mtime_ns, facts.st_size)
        if stamp != self.stamp:
            self.stamp, self.data = stamp, read()
        data, now = self.data, now or time.time()
        if not data:
            return []
        moment = datetime.fromtimestamp(now)
        timers = [t for t in data["timers"] if t.get("end") and t["end"] <= now]
        alarms = [a for a in data["alarms"] if due_alarm(a, moment)]
        if not timers and not alarms:
            return []
        data = read()  # the window may have changed something in the meantime
        done = {t["id"] for t in timers}
        data["timers"] = [t for t in data["timers"] if t["id"] not in done]
        ids = {a.get("id") for a in alarms}
        for alarm in data["alarms"]:
            if alarm.get("id") in ids:
                alarm["told"] = now
                if not alarm.get("days"):
                    alarm["on"] = False
        save(data)
        return [str(t.get("text") or f"{said_length(t['length'])} are over") for t in timers] + [str(a.get("text") or "Alarm") for a in alarms]


def said_length(seconds: float) -> str:
    minutes, rest = divmod(round(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    parts = [f"{n} {word}{'' if n == 1 else 's'}" for n, word in ((hours, "hour"), (minutes, "minute"), (rest, "second")) if n]
    return " ".join(parts) or "0 seconds"


def digits(seconds: float, parts: bool = False) -> str:
    whole = int(seconds) if parts else math.ceil(seconds - 0.001)
    text = f"{whole // 3600}:{whole // 60 % 60:02d}:{whole % 60:02d}" if whole >= 3600 else f"{whole // 60:02d}:{whole % 60:02d}"
    return text + (f".{int(seconds * 100) % 100:02d}" if parts else "")


def apart(zone: str, now: datetime | None = None) -> str:
    """How much later or earlier it is there."""
    now = now or datetime.now().astimezone()
    there, here = now.astimezone(ZoneInfo(zone)), now.astimezone()
    offset = ((there.utcoffset() or timedelta()) - (here.utcoffset() or timedelta())).total_seconds() / 3600
    days = (there.date() - here.date()).days
    day = "Tomorrow" if days > 0 else "Yesterday" if days < 0 else "Today"
    if not offset:
        return f"{day}, same time"
    return f"{day}, {f'{abs(offset):g}'} {'hour' if abs(offset) == 1 else 'hours'} {'later' if offset > 0 else 'earlier'}"


# ------------------------------------------------ parts of the window


class Dial(QWidget):
    """A round clock. Darker when it is night there."""

    def __init__(self, zone: str = "", size: int = 74):
        super().__init__()
        self.zone = zone
        self.setFixedSize(size, size)

    def paintEvent(self, a0: Any) -> None:
        now = datetime.now(ZoneInfo(self.zone)) if self.zone else datetime.now()
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        half = self.width() / 2
        day = 7 <= now.hour < 19
        paint.setPen(QPen(look.gradient(0, 0, self.width(), self.width()), 2))
        paint.setBrush(QColor(226, 234, 252) if day else QColor(8, 12, 32))
        paint.drawEllipse(QRectF(2, 2, self.width() - 4, self.width() - 4))
        paint.translate(half, half)
        ink = QColor("#101a38") if day else QColor("#e9efff")
        paint.setPen(QPen(ink, 1.6, cap=Qt.PenCapStyle.RoundCap))
        for _ in range(12):
            paint.drawLine(QPointF(0, -half + 6), QPointF(0, -half + 9))
            paint.rotate(30)
        for turn, far, thick, color in (
            ((now.hour % 12 + now.minute / 60) * 30, 0.48, 3.4, ink),
            ((now.minute + now.second / 60) * 6, 0.70, 2.4, ink),
            (now.second * 6, 0.74, 1.3, QColor(look.colors[2])),
        ):
            paint.save()
            paint.rotate(turn)
            paint.setPen(QPen(color, thick, cap=Qt.PenCapStyle.RoundCap))
            paint.drawLine(QPointF(0, half * 0.1), QPointF(0, -half * far))
            paint.restore()


class Ring(QWidget):
    """A timer: what is left as a ring, and in numbers."""

    def __init__(self, timer: dict[str, Any]):
        super().__init__()
        self.timer = timer
        self.setFixedSize(150, 150)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        room = QRectF(8, 8, self.width() - 16, self.height() - 16)
        paint.setPen(QPen(QColor(150, 175, 230, 50), 7))
        paint.drawEllipse(room)
        rest = left(self.timer, time.time())
        paint.setPen(QPen(look.gradient(0, 0, self.width(), self.height(), 255 if self.timer.get("end") else 110), 7, cap=Qt.PenCapStyle.RoundCap))
        if rest > 0:
            paint.drawArc(room, 90 * 16, round(-360 * 16 * min(1, rest / max(1, self.timer["length"]))))
        font = QFont()
        font.setFamilies(["Nebula UI", "Segoe UI"])
        font.setPixelSize(30 if rest < 3600 else 24)
        font.setBold(True)
        paint.setFont(font)
        paint.setPen(QColor(TEXT if self.timer.get("end") else SOFT))
        paint.drawText(room, Qt.AlignmentFlag.AlignCenter, digits(rest))


def _box(*parts: QWidget, down: bool = False) -> QFrame:
    made = QFrame()
    made.setObjectName("card")
    line = QVBoxLayout(made) if down else QHBoxLayout(made)
    line.setContentsMargins(16, 12, 14, 12)
    line.setSpacing(10)
    for part in parts:
        line.addWidget(part)
    return made


def _row(*parts: QWidget | int) -> QWidget:
    box = QWidget()
    line = QHBoxLayout(box)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(8)
    for part in parts:
        if isinstance(part, int):
            line.addStretch(part)
        else:
            line.addWidget(part)
    return box


class Clock(NebulaWindow):
    app_name, app_code = "Clock", "\ue823"
    TABS = (("world", "Cities"), ("timers", "Timers"), ("watch", "Stopwatch"), ("alarms", "Alarms"))

    def __init__(self, page: str = ""):
        super().__init__("Clock", (700, 600), (560, 460))
        self.buttons: dict[str, Any] = {}
        top = QHBoxLayout()
        top.setContentsMargins(16, 6, 16, 8)
        top.setSpacing(6)
        for key, name in self.TABS:
            made = button(name, lambda key=key: self.go(key), "nav")
            self.buttons[key] = made
            top.addWidget(made)
        top.addStretch(1)
        self.body.addLayout(top)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body.addWidget(self.scroll, 1)
        self.ticks: list[Callable[[], Any]] = []
        self.seen: Any = None
        self.beat = QTimer(self)
        self.beat.timeout.connect(self._tick)
        self.page = ""
        self.go(page if page in self.buttons else "world")

    def go(self, page: str) -> None:
        self.page = page
        for key, made in self.buttons.items():
            mark(made, key == page)
        inside = QWidget()
        self.column = QVBoxLayout(inside)
        self.column.setContentsMargins(16, 2, 14, 16)
        self.column.setSpacing(8)
        self.ticks = []
        self.data = read()
        self.seen = self._stamp()
        {"world": self._world, "timers": self._timers, "watch": self._watch, "alarms": self._alarms}[page]()
        self.column.addStretch(1)
        self.scroll.setWidget(inside)
        self.beat.start(40 if page == "watch" and self.data["watch"].get("since") else 250)

    def again(self) -> None:
        spot = self.scroll.verticalScrollBar().value()  # type: ignore[union-attr]
        self.go(self.page)
        QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(spot))  # type: ignore[union-attr]

    @staticmethod
    def _stamp() -> Any:
        try:
            return os.stat(_path()).st_mtime_ns
        except OSError:
            return None

    def _tick(self) -> None:
        if self.isMinimized() or not self.isVisible():
            return
        if self._stamp() != self.seen and not isinstance(self.focusWidget(), QLineEdit):
            self.again()  # a timer ended, for example
            return
        for tick in self.ticks:
            tick()

    def _save(self) -> None:
        save(self.data)
        self.again()

    # ---- cities

    def _world(self) -> None:
        now = label("", "h1")
        date = label("", "dim")
        dial = Dial(size=96)
        words = QWidget()
        lines = QVBoxLayout(words)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(2)
        lines.addStretch(1)
        lines.addWidget(now)
        lines.addWidget(date)
        lines.addStretch(1)
        self.column.addWidget(_row(dial, words, 1))

        def tick() -> None:
            here = datetime.now()
            now.setText(QLocale.system().toString(QTime(here.hour, here.minute, here.second), "h:mm:ss AP" if "AP" in QLocale.system().timeFormat(QLocale.FormatType.ShortFormat).upper() else "HH:mm:ss"))
            date.setText(QLocale.system().toString(here.date(), QLocale.FormatType.LongFormat))
            dial.update()

        self.ticks.append(tick)
        tick()
        grid_box = QWidget()
        grid = QGridLayout(grid_box)
        grid.setContentsMargins(0, 6, 0, 0)
        grid.setSpacing(8)
        for index, city in enumerate(self.data["cities"]):
            zone = PLACES[city]
            small, clock_ = Dial(zone, 62), label("", "big")
            text = QWidget()
            column = QVBoxLayout(text)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(0)
            column.addWidget(label(city, "title"))
            column.addWidget(clock_)
            column.addWidget(label(apart(zone), "dim"))

            def show(zone: str = zone, small: Dial = small, clock_: Any = clock_) -> None:
                there = datetime.now(ZoneInfo(zone))
                clock_.setText(QLocale.system().toString(QTime(there.hour, there.minute), QLocale.FormatType.ShortFormat))
                small.update()

            def drop(city: str = city) -> None:
                self.data["cities"].remove(city)
                self._save()

            self.ticks.append(show)
            show()
            card = _box(small, text)
            card.layout().setStretch(1, 1)  # type: ignore[union-attr]
            card.layout().addWidget(button("\ue8bb", drop, "cross", "Take it away"), 0, Qt.AlignmentFlag.AlignTop)  # type: ignore[union-attr,call-arg]
            grid.addWidget(card, index // 2, index % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.column.addWidget(grid_box)
        field = QLineEdit()
        field.setPlaceholderText("Add a city, like Berlin")
        field.setFixedWidth(260)
        helper = QCompleter(sorted(PLACES), field)
        helper.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        field.setCompleter(helper)

        def add(text: str = "") -> None:
            wish = (text or field.text()).strip().lower()
            if not wish:
                return
            city = next((c for c in PLACES if c.lower() == wish), None) or next((c for c in PLACES if c.lower().startswith(wish)), None)
            if not city:
                toast(self, "That city is not in the list. Try a big one near it")
            elif city in self.data["cities"]:
                toast(self, f"{city} is there already")
            else:
                self.data["cities"].append(city)
                field.clear()
                self.setFocus()
                self._save()

        field.returnPressed.connect(add)
        helper.activated.connect(lambda text: QTimer.singleShot(0, lambda: add(text) if field.text() else None))
        self.column.addWidget(_row(field, button("Add", add), 1))

    # ---- timers

    def _timers(self) -> None:
        name = QLineEdit()
        name.setPlaceholderText("What for? (not needed)")
        length = QLineEdit()
        length.setPlaceholderText("Minutes, or 1:30")
        length.setFixedWidth(150)

        def begin(minutes: float) -> None:
            start_timer(minutes * 60, name.text().strip()[:80])
            self.setFocus()
            self.again()

        def typed() -> None:
            seconds = read_length(length.text())
            if seconds:
                begin(seconds / 60)
            else:
                toast(self, "Type minutes, like 12, or 1:30 for one and a half")

        length.returnPressed.connect(typed)
        name.returnPressed.connect(typed)
        quick = QWidget()
        grid = QGridLayout(quick)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        for index, minutes in enumerate(LENGTHS):
            grid.addWidget(button(f"{minutes} min" if minutes < 60 else "1 hour", lambda minutes=minutes: begin(minutes)), 0, index)
        self.column.addWidget(_box(_row(name, length, button("Start", typed, "main")), quick, down=True))
        if not self.data["timers"]:
            self.column.addWidget(label("No timers. They go on when you close this window, and also after a restart.", "dim", True))
            return
        box = QWidget()
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setSpacing(8)
        for index, timer in enumerate(self.data["timers"]):
            ring = Ring(timer)
            self.ticks.append(ring.update)

            def flip(timer: dict[str, Any] = timer) -> None:
                if timer.get("end"):
                    timer["left"], timer["end"] = left(timer, time.time()), None
                else:
                    timer["end"] = time.time() + left(timer, time.time())
                self._save()

            def drop(timer: dict[str, Any] = timer) -> None:
                self.data["timers"].remove(timer)
                self._save()

            def more(timer: dict[str, Any] = timer) -> None:
                rest = left(timer, time.time()) + 60
                timer["length"] = max(timer["length"], rest)
                timer["end" if timer.get("end") else "left"] = rest + (time.time() if timer.get("end") else 0)
                self._save()

            title = label(timer.get("text") or said_length(timer["length"]), "title")
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card = _box(title, _row(1, ring, 1), _row(1, button("\ue769" if timer.get("end") else "\ue768", flip, "tool", "Pause" if timer.get("end") else "Go on"), button("+1 min", more), button("\ue74d", drop, "tool", "Remove"), 1), down=True)
            grid.addWidget(card, index // 3, index % 3)
        for column in range(3):
            grid.setColumnStretch(column, 1)
        self.column.addWidget(box)

    # ---- stopwatch

    def _watch(self) -> None:
        watch = self.data["watch"]
        shown = label("", "h1")
        shown.setAlignment(Qt.AlignmentFlag.AlignCenter)
        shown.setStyleSheet("font-size: 58px;")
        shown.setMinimumHeight(110)

        def total() -> float:
            return watch["sum"] + (max(0.0, time.time() - watch["since"]) if watch.get("since") else 0)

        def tick() -> None:
            shown.setText(digits(total(), parts=True))

        def flip() -> None:
            if watch.get("since"):
                watch["sum"], watch["since"] = total(), None
            else:
                watch["since"] = time.time()
            self._save()

        def lap() -> None:
            watch["laps"] = [*(watch.get("laps") or []), total()][-99:]
            self._save()

        def reset() -> None:
            self.data["watch"] = {"sum": 0.0, "since": None, "laps": []}
            self._save()

        self.ticks.append(tick)
        tick()
        self.column.addWidget(shown)
        go = button("Stop" if watch.get("since") else "Go on" if watch["sum"] else "Start", flip, "main")
        go.setMinimumWidth(120)
        second = button("Lap", lap) if watch.get("since") else button("Back to zero", reset)
        second.setMinimumWidth(120)
        second.setEnabled(bool(watch.get("since") or watch["sum"]))
        self.column.addWidget(_row(1, go, second, 1))
        self.flip, self.lap = flip, lap
        laps = watch.get("laps") or []
        if not laps:
            self.column.addWidget(label("Space starts and stops, L is a lap.", "dim"), 0, Qt.AlignmentFlag.AlignHCenter)
            return
        each = [b - a for a, b in zip([0.0, *laps], laps)]
        for index in reversed(range(len(laps))):
            note = "Fastest" if len(each) > 2 and each[index] == min(each) else "Slowest" if len(each) > 2 and each[index] == max(each) else ""
            self.column.addWidget(_box(_row(label(f"Lap {index + 1}", "title"), label(note, "dim"), 1, label(digits(each[index], True), "title"), label(digits(laps[index], True), "dim"))))

    # ---- alarms

    def _alarms(self) -> None:
        at = QLineEdit()
        at.setPlaceholderText("Time, like 7:30 or 6 pm")
        at.setFixedWidth(180)
        name = QLineEdit()
        name.setPlaceholderText("What for? (not needed)")

        def add() -> None:
            clock_ = read_clock(at.text())
            if not clock_:
                toast(self, "Type a time, like 7:30 or 6 pm")
                return
            self.data["alarms"].append({"id": _new_id(self.data["alarms"]), "at": clock_, "text": name.text().strip()[:80], "days": [], "on": True, "told": time.time()})
            self.setFocus()
            self._save()

        at.returnPressed.connect(add)
        name.returnPressed.connect(add)
        self.column.addWidget(_box(_row(at, name, button("Add", add, "main"))))
        if not self.data["alarms"]:
            self.column.addWidget(label("No alarms. They need the PC to be on: one that sleeps can't ring.", "dim", True))
        now = datetime.now()
        for alarm in sorted(self.data["alarms"], key=lambda a: a["at"]):
            on = Switch(bool(alarm.get("on", True)))

            def flip(state: bool, alarm: dict[str, Any] = alarm) -> None:
                alarm["on"], alarm["told"] = state, time.time()
                self._save()

            def drop(alarm: dict[str, Any] = alarm) -> None:
                self.data["alarms"].remove(alarm)
                self._save()

            on.changed.connect(flip)
            days = QWidget()
            line = QHBoxLayout(days)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(3)
            for number, day in enumerate(DAYS):

                def turn(number: int = number, alarm: dict[str, Any] = alarm) -> None:
                    had = set(alarm.get("days") or [])
                    alarm["days"], alarm["told"], alarm["on"] = sorted(had ^ {number}), time.time(), True
                    self._save()

                chip = button(day, turn, "nav")
                mark(chip, number in (alarm.get("days") or []))
                line.addWidget(chip)
            line.addStretch(1)
            soon = next_alarm(alarm, now)
            wait = soon - now
            hint = f"In {said_length(max(60, wait.total_seconds() // 60 * 60))}" if wait < timedelta(hours=24) else QLocale.system().dayName(soon.isoweekday())
            hour = QLocale.system().toString(QTime.fromString(alarm["at"], "HH:mm"), QLocale.FormatType.ShortFormat)
            top = _row(label(hour, "big"), label(str(alarm.get("text") or ""), "title"), label(hint if alarm.get("on", True) else "Off", "dim"), 1, on, button("\ue74d", drop, "tool", "Remove"))
            self.column.addWidget(_box(top, days, down=True))
        if self.data["alarms"]:
            self.column.addWidget(label("Without a day it rings once. They need the PC to be on.", "dim", True))

    def keyPressEvent(self, a0: Any) -> None:
        if self.page == "watch" and a0.key() == Qt.Key.Key_Space:
            self.flip()
        elif self.page == "watch" and a0.key() == Qt.Key.Key_L and self.data["watch"].get("since"):
            self.lap()
        else:
            super().keyPressEvent(a0)


def read_length(text: str) -> float:
    """Seconds: 12 is minutes, 1:30 is minutes and seconds, 1:00:00 has hours too. Also 90s and 2h."""
    text = text.strip().lower().replace(",", ".")
    try:
        if ":" in text:
            total = 0.0
            for part in text.split(":"):
                total = total * 60 + float(part)
            seconds = total
        elif text.endswith("h"):
            seconds = float(text[:-1]) * 3600
        elif text.endswith("s"):
            seconds = float(text[:-1])
        else:
            seconds = float(text.removesuffix("min").removesuffix("m")) * 60
    except ValueError:
        return 0
    return seconds if 1 <= seconds <= 100 * 3600 else 0


def read_clock(text: str) -> str:
    """7:30, 730, 7.30 pm or 18 as HH:MM, or nothing."""
    import re

    found = re.fullmatch(r"\s*(\d{1,2})(?:[:.h ]?(\d{2}))?\s*(am|pm|a|p)?\s*", text.lower())
    if not found:
        return ""
    hour, minute = int(found[1]), int(found[2] or 0)
    if found[3]:
        if not 1 <= hour <= 12:
            return ""
        hour = hour % 12 + (12 if found[3][0] == "p" else 0)
    return f"{hour:02d}:{minute:02d}" if hour < 24 and minute < 60 else ""
