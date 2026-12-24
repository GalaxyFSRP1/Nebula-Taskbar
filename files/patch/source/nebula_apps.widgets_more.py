"""More cards for the desktop: quick switches, internet speed, battery, drives, clocks of other cities and screen time."""

import logging
import math
import time
from collections import deque
from datetime import date
from typing import Any

from PyQt6.QtCore import QDateTime, QLocale, QPointF, QRectF, Qt, QTimer, QTimeZone
from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QRadialGradient
from PyQt6.QtWidgets import QMenu

from nebula_apps import win
from nebula_apps.look import SOFT, look, when
from nebula_apps.widgets import WIDE, Tile, _Post, _speed, change

log = logging.getLogger("nebula")
MIDDLE, RIGHT = Qt.AlignmentFlag.AlignHCenter, Qt.AlignmentFlag.AlignRight


class Asking(Tile):
    """A card that asks for something slow in the background, and draws what it knew last."""

    every = 5  # seconds

    def __init__(self, desk: Any, item: dict[str, Any]):
        super().__init__(desk, item)
        self.facts: Any = None
        self._busy = False
        self._post = _Post(self)
        self._post.said.connect(self._got)

    def ask(self) -> Any:
        raise NotImplementedError

    def _got(self, facts: Any) -> None:
        self._busy = False
        if facts is not None:
            self.facts = facts
        self.update()

    def again(self) -> None:
        if self._busy:
            return
        self._busy = True

        def work() -> None:
            facts = None
            try:
                facts = self.ask()
            except Exception:
                log.debug("The %s card got no answer", self.item["kind"], exc_info=True)
            try:
                self._post.said.emit(facts)
            except RuntimeError:
                pass  # the card is gone

        win.in_background(work)

    def tick(self) -> None:
        if self.facts is None or self.desk.beat % self.every == 0:
            self.again()

    def bar(self, paint: QPainter, room: QRectF, share: float, bad: bool = False) -> None:
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(255, 255, 255, 30))
        half = room.height() / 2
        paint.drawRoundedRect(room, half, half)
        full = QRectF(room.x(), room.y(), max(room.height(), room.width() * min(1.0, max(0.0, share))), room.height())
        paint.setBrush(QColor("#ff5b78") if bad else look.gradient(room.left(), 0, room.right(), 0))
        paint.drawRoundedRect(full, half, half)


class Switches(Asking):
    room = (WIDE, 172)
    THINGS = (("night", "\ue793", "Night light"), ("quiet", "\ue7ed", "Quiet"), ("dark", "\ue708", "Dark"), ("awake", "\uec32", "Awake"), ("game", "\ue7fc", "Game mode"), ("wificode", "\ue8ea", "Wi-Fi code"))

    def ask(self) -> dict[str, bool]:
        from nebula_apps import extras, warm

        return {"night": warm.is_on(), "quiet": extras._quiet() not in ("", "disabled"), "dark": bool(win.dark_mode()), "awake": bool(win.reg_get(win.OWN_KEY, "Awake", 0)), "game": extras.game_on()}

    def press(self, what: str) -> None:
        from nebula_apps import hub

        if self.facts and what in self.facts:
            self.facts[what] = not self.facts[what]
            self.update()
        hub.do(what)

    def draw(self, paint: QPainter) -> None:
        for i, (key, sign, name) in enumerate(self.THINGS):
            room = QRectF(12 + i % 3 * 107, 12 + i // 3 * 76, 101, 70)
            on = bool((self.facts or {}).get(key))
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(look.gradient(room.left(), room.top(), room.right(), room.bottom(), 190) if on else QColor(255, 255, 255, 38 if room.contains(self.over) else 18))
            paint.drawRoundedRect(room, 11, 11)
            self.text(paint, QRectF(room.x(), room.y() + 9, room.width(), 28), sign, 20, "#ffffff", at=MIDDLE)
            self.text(paint, QRectF(room.x() + 4, room.y() + 42, room.width() - 8, 18), name, 12, "#ffffff" if on else SOFT, at=MIDDLE)
            self.spots.append((room, lambda key=key: self.press(key)))


class Internet(Tile):
    room = (WIDE, 150)

    def __init__(self, desk: Any, item: dict[str, Any]):
        super().__init__(desk, item)
        self.down: deque[float] = deque([0.0] * 60, maxlen=60)
        self.up: deque[float] = deque([0.0] * 60, maxlen=60)
        self._last: tuple[float, int, int] | None = None

    def looked_at(self, seen: bool) -> None:
        self._last = None

    def tick(self) -> None:
        import psutil

        now, net = time.monotonic(), psutil.net_io_counters()
        if self._last and now - self._last[0] > 0.5:
            span = now - self._last[0]
            self.down.append(max(0, net.bytes_recv - self._last[1]) / span)
            self.up.append(max(0, net.bytes_sent - self._last[2]) / span)
        self._last = (now, net.bytes_recv, net.bytes_sent)
        self.update()

    def _line(self, paint: QPainter, values: deque[float], top: float, color: str, fill: bool) -> None:
        path, step = QPainterPath(), (WIDE - 32) / 59
        for i, value in enumerate(values):
            spot = QPointF(16 + i * step, 138 - 78 * min(1.0, value / top))
            path.lineTo(spot) if i else path.moveTo(spot)
        if fill:
            under = QPainterPath(path)
            under.lineTo(WIDE - 16, 138)
            under.lineTo(16, 138)
            paint.fillPath(under, look.gradient(16, 60, WIDE - 16, 138, 70))
        paint.setBrush(Qt.BrushStyle.NoBrush)
        paint.setPen(QPen(QColor(color), 1.8))
        paint.drawPath(path)

    def draw(self, paint: QPainter) -> None:
        top = max(64 * 1024.0, max(self.down), max(self.up)) * 1.1
        self._line(paint, self.down, top, look.colors[0], True)
        self._line(paint, self.up, top, look.colors[1], False)
        self.text(paint, QRectF(16, 12, 150, 26), "\ue74b  " + _speed(self.down[-1]), 18, bold=True)
        self.text(paint, QRectF(174, 12, 150, 26), "\ue74a  " + _speed(self.up[-1]), 18, SOFT, True, RIGHT)
        self.text(paint, QRectF(16, 36, 200, 16), "The last minute", 11, SOFT)


class Battery(Asking):
    room = (WIDE, 120)
    every = 10

    def ask(self) -> Any:
        import psutil

        return psutil.sensors_battery() or False

    def draw(self, paint: QPainter) -> None:
        now = self.facts
        if not now:
            self.text(paint, QRectF(16, 34, 308, 26), "One moment..." if now is None else "No battery", 17, bold=True)
            self.text(paint, QRectF(16, 60, 308, 20), "" if now is None else "This PC is always plugged in.", 12, SOFT)
            return
        self.text(paint, QRectF(16, 14, 200, 48), f"{now.percent:.0f}%", 40, display=True)
        left = now.secsleft
        words = "Full" if now.power_plugged and now.percent >= 99 else "Charging" if now.power_plugged else f"{left // 3600} h {left // 60 % 60} min left" if left and 0 < left < 200000 else "On battery"
        self.text(paint, QRectF(150, 26, 174, 24), words, 14, SOFT, at=RIGHT)
        self.bar(paint, QRectF(16, 78, 308, 14), now.percent / 100, now.percent <= 15 and not now.power_plugged)
        self.spots.append((QRectF(0, 0, WIDE, 120), lambda: self.desk.open("settings power" if not win.LINUX else "settings system battery")))


class Drives(Asking):
    room = (WIDE, 172)
    every = 60

    def ask(self) -> list[Any]:
        return [d for d in win.drives() if d[2]][:3]

    def draw(self, paint: QPainter) -> None:
        for i, (letter, name, total, free) in enumerate(self.facts or []):
            y = 12 + i * 52
            share = 1 - free / total
            self.text(paint, QRectF(16, y, 180, 22), win.drive_title(letter, name), 14, bold=True)
            self.text(paint, QRectF(170, y, 154, 22), f"{free / 1024**3:.0f} GB free", 12, SOFT, at=RIGHT)
            self.bar(paint, QRectF(16, y + 27, 308, 9), share, share > 0.93)
            self.spots.append((QRectF(8, y, 324, 46), lambda letter=letter: self.desk.open(f"files {letter}:\\" if len(letter) == 1 and letter.isalpha() else f"files {letter}")))


CITIES = (("Los Angeles", "America/Los_Angeles"), ("Denver", "America/Denver"), ("Chicago", "America/Chicago"), ("New York", "America/New_York"), ("Sao Paulo", "America/Sao_Paulo"), ("London", "Europe/London"), ("Paris", "Europe/Paris"), ("Berlin", "Europe/Berlin"), ("Athens", "Europe/Athens"), ("Cairo", "Africa/Cairo"), ("Lagos", "Africa/Lagos"), ("Moscow", "Europe/Moscow"), ("Dubai", "Asia/Dubai"), ("Mumbai", "Asia/Kolkata"), ("Bangkok", "Asia/Bangkok"), ("Singapore", "Asia/Singapore"), ("Shanghai", "Asia/Shanghai"), ("Tokyo", "Asia/Tokyo"), ("Seoul", "Asia/Seoul"), ("Sydney", "Australia/Sydney"), ("Auckland", "Pacific/Auckland"))


class World(Tile):
    room = (WIDE, 172)

    def cities(self) -> list[str]:
        saved = self.item.get("cities")
        known = [name for name, _ in CITIES]
        return [c for c in saved if c in known][:4] if isinstance(saved, list) and saved else ["New York", "London", "Tokyo"]

    def tick(self) -> None:
        if self.desk.beat % 10 == 0:
            self.update()

    def draw(self, paint: QPainter) -> None:
        now, place, mine = QDateTime.currentDateTime(), QLocale.system(), self.cities()
        high = 160 / len(mine)
        for i, name in enumerate(mine):
            there = now.toTimeZone(QTimeZone(dict(CITIES)[name].encode()))
            y = 6 + i * high
            away = (there.offsetFromUtc() - now.offsetFromUtc()) / 3600
            day = now.date().daysTo(there.date())
            hint = ("same time as you" if not away else f"{abs(away):g} h {'ahead' if away > 0 else 'behind'}") + (", tomorrow" if day > 0 else ", yesterday" if day < 0 else "")
            light = 7 <= there.time().hour() < 19
            self.text(paint, QRectF(16, y, 26, high), "\ue706" if light else "\ue708", 17, look.colors[1] if light else look.colors[0])
            self.text(paint, QRectF(48, y + high / 2 - 19, 150, 20), name, 15, bold=True)
            self.text(paint, QRectF(48, y + high / 2 + 1, 170, 16), hint, 11, SOFT)
            self.text(paint, QRectF(180, y, 144, high), place.toString(there.time(), QLocale.FormatType.ShortFormat), 21, at=RIGHT, display=True)

    def more(self, menu: QMenu) -> None:
        if inside := menu.addMenu("Cities, up to 4"):
            now = self.cities()
            for name, _ in CITIES:
                if one := inside.addAction(name):
                    one.setCheckable(True)
                    one.setChecked(name in now)
                    one.triggered.connect(lambda on, name=name: self._pick(name, on))

    def _pick(self, name: str, on: bool) -> None:
        now = [c for c in self.cities() if c != name] + ([name] if on else [])
        now = now[-4:] or [name]
        self.item["cities"] = now
        self.desk.quietly(lambda: change(self.item["id"], cities=now))
        self.update()


class Used(Asking):
    """How long you were at the screen today, and what with."""

    room = (WIDE, 172)
    every = 30

    def ask(self) -> Any:
        from datetime import date

        from nebula_apps import times

        if not times.is_on():
            return False
        today = times.day(date.today())
        apps = today.get("apps", {})
        listed = sorted(((name, float(seconds)) for name, seconds in apps.items()), key=lambda a: -a[1])[:3] if isinstance(apps, dict) else []
        return times.total(today), listed

    def draw(self, paint: QPainter) -> None:
        from nebula_apps import times

        self.spots.append((QRectF(0, 0, WIDE, 172), lambda: self.desk.open("settings screentime")))
        if not self.facts:
            self.text(paint, QRectF(16, 60, 308, 26), "One moment..." if self.facts is None else "Screen time is off", 17, bold=True)
            self.text(paint, QRectF(16, 86, 308, 20), "" if self.facts is None else "Click here to turn it on.", 12, SOFT)
            return
        total, apps = self.facts
        self.text(paint, QRectF(16, 10, 220, 38), times.said(total), 28, display=True)
        self.text(paint, QRectF(200, 16, 124, 26), "today", 13, SOFT, at=RIGHT)
        for i, (name, seconds) in enumerate(apps):
            y = 54 + i * 38
            title = name.removesuffix(".exe")
            self.text(paint, QRectF(16, y, 200, 20), title[:1].upper() + title[1:], 13)
            self.text(paint, QRectF(200, y, 124, 20), times.said(seconds), 12, SOFT, at=RIGHT)
            self.bar(paint, QRectF(16, y + 23, 308, 6), seconds / max(1.0, apps[0][1]))


class Shots(Asking):
    """The last four screenshots."""

    room = (WIDE, 226)
    every = 4

    def __init__(self, desk: Any, item: dict[str, Any]):
        super().__init__(desk, item)
        self._known: dict[str, QImage] = {}

    def ask(self) -> list[tuple[str, QImage]]:
        from nebula_apps.gallery import newest, small

        files = [path for path, _ in newest(4)]
        self._known = {path: self._known.get(path) or small(path, 330, 220) for path in files}
        return [(path, image) for path, image in self._known.items() if not image.isNull()]

    def draw(self, paint: QPainter) -> None:
        if not self.facts:
            self.text(paint, QRectF(16, 84, 308, 26), "One moment..." if self.facts is None else "No screenshots yet", 17, bold=True, at=MIDDLE)
            self.text(paint, QRectF(16, 110, 308, 20), "" if self.facts is None else "The ones you save show up here.", 12, SOFT, at=MIDDLE)
            return
        alone = len(self.facts) == 1
        for i, (path, image) in enumerate(self.facts):
            room = QRectF(8, 8, 324, 210) if alone else QRectF(8 + i % 2 * 165, 8 + i // 2 * 107, 159, 103)
            shape = QPainterPath()
            shape.addRoundedRect(room, 9, 9)
            paint.save()
            paint.setClipPath(shape)
            fit = max(room.width() / image.width(), room.height() / image.height())
            wide, high = room.width() / fit, room.height() / fit
            paint.drawImage(room, image, QRectF((image.width() - wide) / 2, (image.height() - high) / 2, wide, high))
            paint.restore()
            paint.setBrush(Qt.BrushStyle.NoBrush)
            paint.setPen(QPen(QColor(look.colors[0]) if room.contains(self.over) else QColor(255, 255, 255, 40), 1.6))
            paint.drawPath(shape)
            self.spots.append((room, lambda path=path: self.desk.open("pictures " + path)))

    def more(self, menu: QMenu) -> None:
        menu.addAction("All screenshots", lambda: self.desk.open("gallery"))
        menu.addAction("Take one", lambda: self.desk.open("shot"))


class Gone(Asking):
    """How much of the day, the week, the month and the year is over."""

    room = (WIDE, 172)
    every = 20

    def ask(self) -> Any:
        return True

    def draw(self, paint: QPainter) -> None:
        now = QDateTime.currentDateTime()
        date = now.date()
        day = now.time().msecsSinceStartOfDay() / 86_400_000
        first = QLocale.system().firstDayOfWeek().value
        parts = (
            ("Today", day),
            ("This week", ((date.dayOfWeek() - first) % 7 + day) / 7),
            (QLocale.system().standaloneMonthName(date.month()), (date.day() - 1 + day) / date.daysInMonth()),
            (str(date.year()), (date.dayOfYear() - 1 + day) / date.daysInYear()),
        )
        for i, (name, share) in enumerate(parts):
            y = 12 + i * 39
            self.text(paint, QRectF(16, y, 200, 20), name[:1].upper() + name[1:], 13, bold=True)
            self.text(paint, QRectF(200, y, 124, 20), f"{share * 100:.0f}%", 13, SOFT, at=RIGHT)
            self.bar(paint, QRectF(16, y + 23, 308, 7), share)


class Fast(Asking):
    """The last speed test."""

    room = (WIDE, 120)
    every = 5

    def ask(self) -> Any:
        from nebula_apps.speed import history

        return history()[-1:]

    def draw(self, paint: QPainter) -> None:
        from nebula_apps.speed import words

        self.spots.append((QRectF(0, 0, WIDE, 120), lambda: self.desk.open("speed")))
        if not self.facts:
            self.text(paint, QRectF(16, 34, 308, 26), "One moment..." if self.facts is None else "No speed test yet", 17, bold=True, at=MIDDLE)
            self.text(paint, QRectF(16, 60, 308, 20), "" if self.facts is None else "Click here for the first one.", 12, SOFT, at=MIDDLE)
            return
        last = self.facts[0]
        for i, (number, name) in enumerate(((words(last["down"]), "down"), (words(last["up"]), "up"), (f"{last['ping']:.0f}", "ms"))):
            room = QRectF(8 + i * 108, 16, 108, 48)
            self.text(paint, room, number, 32, display=True, at=MIDDLE)
            self.text(paint, room.translated(0, 38), name if i == 2 else f"Mbit/s {name}", 12, SOFT, at=MIDDLE)
        self.text(paint, QRectF(16, 94, 308, 18), when(last["at"]), 11, SOFT, at=MIDDLE)


class Daily(Asking):
    """Your habits, to tick them off."""

    room = (WIDE, 214)
    every = 3

    def ask(self) -> Any:
        from nebula_apps import habits

        today = date.today().isoformat()
        return [(one["id"], one["name"], today in one["days"], habits.streak(one)) for one in habits.read()]

    def draw(self, paint: QPainter) -> None:
        if not self.facts:
            self.spots.append((QRectF(0, 0, WIDE, 214), lambda: self.desk.open("habits")))
            self.text(paint, QRectF(16, 80, 308, 26), "One moment..." if self.facts is None else "No habits yet", 17, bold=True, at=MIDDLE)
            self.text(paint, QRectF(16, 106, 308, 20), "" if self.facts is None else "Click here for the first one.", 12, SOFT, at=MIDDLE)
            return
        done = sum(one[2] for one in self.facts)
        self.text(paint, QRectF(16, 10, 200, 24), "Today", 16, bold=True)
        self.text(paint, QRectF(200, 12, 124, 20), "All done" if done == len(self.facts) else f"{done} of {len(self.facts)}", 13, SOFT, at=RIGHT)
        self.bar(paint, QRectF(16, 38, 308, 6), done / len(self.facts))
        self.spots.append((QRectF(0, 0, WIDE, 46), lambda: self.desk.open("habits")))
        for i, (key, name, on, days) in enumerate(self.facts[:4]):
            y = 54 + i * 38
            room = QRectF(8, y, 324, 35)
            if room.contains(self.over):
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(QColor(255, 255, 255, 16))
                paint.drawRoundedRect(room, 8, 8)
            ring = QRectF(17, y + 7, 21, 21)
            paint.setPen(QPen(look.gradient(17, y, 38, y + 28), 2))
            paint.setBrush(look.gradient(17, y, 38, y + 28) if on else Qt.BrushStyle.NoBrush)
            paint.drawEllipse(ring)
            if on:
                paint.setPen(QPen(QColor("#ffffff"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                paint.drawPolyline([QPointF(22.5, y + 18), QPointF(26, y + 21.5), QPointF(32.5, y + 14)])
            self.text(paint, QRectF(48, y + 7, 210, 21), paint.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, 250), 14, SOFT if on else "#ffffff")
            self.text(paint, QRectF(250, y + 8, 74, 20), f"{days} days" if days > 1 else "1 day" if days else "", 12, SOFT, at=RIGHT)
            self.spots.append((room, lambda key=key: self._tick(key)))

    def _tick(self, key: str) -> None:
        from nebula_apps import habits

        habits.flip(key)
        self.again()

    def more(self, menu: QMenu) -> None:
        menu.addAction("All habits", lambda: self.desk.open("habits"))


def moon(moment: float) -> float:
    """How far the moon is on its way: 0 is new, 0.5 is full, and at 1 it starts again."""
    return (moment - 947_182_440) / 86400 / 29.530588853 % 1  # a new moon was on January 6, 2000


class Moon(Asking):
    """What the moon looks like tonight, and when it is full."""

    room = (WIDE, 132)
    every = 600
    NAMES = ("New moon", "Growing crescent", "First half", "Almost full", "Full moon", "Getting smaller", "Last half", "Old crescent")

    def ask(self) -> Any:
        return time.time()

    def draw(self, paint: QPainter) -> None:
        if self.facts is None:
            return
        share = moon(self.facts)
        middle, far = QPointF(66, 66), 46.0
        glow = QRadialGradient(middle, far * 1.45)
        color = QColor(look.colors[0])
        color.setAlpha(90)
        glow.setColorAt(0.55, color)
        color.setAlpha(0)
        glow.setColorAt(1, color)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(glow)
        paint.drawEllipse(middle, far * 1.45, far * 1.45)
        paint.setBrush(QColor(22, 28, 52))
        paint.drawEllipse(middle, far, far)
        # The edge of the light is half of an ellipse, and its width says how far the moon is
        bend = math.cos(2 * math.pi * share)
        lit = QPainterPath(QPointF(middle.x(), middle.y() - far))
        side = 1 if share < 0.5 else -1
        steps = [math.pi * i / 40 - math.pi / 2 for i in range(41)]
        for a in steps:
            lit.lineTo(middle.x() + side * far * math.cos(a), middle.y() + far * math.sin(a))
        for a in reversed(steps):
            lit.lineTo(middle.x() + side * bend * far * math.cos(a), middle.y() + far * math.sin(a))
        lit.closeSubpath()
        face = QRadialGradient(QPointF(middle.x() - 10, middle.y() - 14), far * 1.5)
        face.setColorAt(0, QColor("#ffffff"))
        face.setColorAt(1, QColor("#b8c4e0"))
        paint.setBrush(face)
        paint.drawPath(lit)
        paint.save()
        paint.setClipPath(lit)
        paint.setBrush(QColor(120, 134, 172, 70))
        for x, y, size in ((-14, -12, 11), (10, -20, 7), (15, 8, 12), (-8, 17, 8), (-26, 6, 6), (2, 30, 6)):
            paint.drawEllipse(QPointF(middle.x() + x, middle.y() + y), size, size)
        paint.restore()
        self.text(paint, QRectF(132, 26, 196, 26), self.NAMES[int(share * 8 + 0.5) % 8], 18, bold=True)
        self.text(paint, QRectF(132, 52, 196, 20), f"{(1 - math.cos(2 * math.pi * share)) * 50:.0f}% of it is lit", 13, SOFT)
        left = (0.5 - share) % 1 * 29.530588853
        day = QDateTime.fromSecsSinceEpoch(round(self.facts + left * 86400)).date()
        self.text(paint, QRectF(132, 76, 196, 20), "Full " + ("today" if left < 0.5 or left > 29 else QLocale.system().toString(day, "ddd d MMM")), 13, SOFT)


class Year(Asking):
    """Every day of the year as a dot."""

    room = (WIDE, 176)
    every = 60

    def ask(self) -> Any:
        return True

    def draw(self, paint: QPainter) -> None:
        now = QDateTime.currentDateTime().date()
        whole, day = now.daysInYear(), now.dayOfYear()
        self.text(paint, QRectF(16, 10, 160, 26), str(now.year()), 20, bold=True)
        left = whole - day
        self.text(paint, QRectF(150, 14, 174, 20), "The last day" if not left else f"{left} days left" if left > 1 else "One day left", 13, SOFT, at=RIGHT)
        paint.setPen(Qt.PenStyle.NoPen)
        wide, step = 31, 308 / 31
        full = look.gradient(16, 0, 324, 0)
        for i in range(whole):
            spot = QPointF(16 + (i % wide + 0.5) * step, 47 + (i // wide) * step)
            here = i == day - 1
            paint.setBrush(QColor("#ffffff") if here else full if i < day else QColor(255, 255, 255, 34))
            paint.drawEllipse(spot, 4.2 if here else 3.1, 4.2 if here else 3.1)


class Headlines(Asking):
    """The newest from the websites you picked in News."""

    room = (WIDE, 224)
    every = 600

    def ask(self) -> Any:
        from nebula_apps import news

        return news.newest()[:5]

    def draw(self, paint: QPainter) -> None:
        self.text(paint, QRectF(16, 10, 200, 24), "News", 16, bold=True)
        self.spots.append((QRectF(0, 0, WIDE, 38), lambda: self.desk.open("news")))
        if not self.facts:
            self.text(paint, QRectF(16, 100, 308, 24), "One moment..." if self.facts is None else "No news. Is the internet there?", 14, SOFT, at=MIDDLE)
            return
        for i, row in enumerate(self.facts[:4]):
            y = 40 + i * 44
            room = QRectF(8, y, 324, 42)
            if room.contains(self.over):
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(QColor(255, 255, 255, 16))
                paint.drawRoundedRect(room, 8, 8)
            self.text(paint, QRectF(16, y + 3, 308, 20), str(row["title"]), 13, bold=True)
            self.text(paint, QRectF(16, y + 21, 308, 18), str(row["from"]) + (f"   {when(row['at'])}" if row.get("at") else ""), 11, SOFT)
            self.spots.append((room, lambda row=row: self._read(row)))

    def _read(self, row: dict[str, Any]) -> None:
        from nebula_apps import news

        if address := news._web(row.get("link")):
            win.open_it(address)

    def more(self, menu: QMenu) -> None:
        menu.addAction("All news", lambda: self.desk.open("news"))


class Rain(Asking):
    """If it rains in the next hours, and how good the air is."""

    room = (WIDE, 168)
    every = 1200

    def ask(self) -> Any:
        from nebula_apps import choices, weather

        places = weather.cities()
        if not places:
            return {}
        data = weather.fetch(places[0], choices.metric())
        start = weather.first_hour(data)
        hours = data["hourly"]
        level = next((a for a in weather.AIR if (index := data["air"].get("european_aqi")) is not None and index <= a[0]), None)
        return {"place": places[0]["name"], "says": weather.Weather._rain(data), "wet": [float(v or 0) for v in hours["precipitation_probability"][start : start + 13]], "at": [weather.clock(t).replace(":00", "") for t in hours["time"][start : start + 13]], "air": level[1:] if level else None}

    def draw(self, paint: QPainter) -> None:
        self.spots.append((QRectF(0, 0, WIDE, 168), lambda: self.desk.open("weather")))
        if not self.facts:
            self.text(paint, QRectF(16, 62, 308, 24), "One moment..." if self.facts is None else "Click here and add your city", 14, SOFT, at=MIDDLE)
            return
        now = self.facts
        self.text(paint, QRectF(16, 10, 190, 24), str(now["place"]), 16, bold=True)
        if now["air"]:
            name, color = now["air"]
            self.text(paint, QRectF(180, 12, 144, 20), f"Air: {name.lower()}", 12, color, True, RIGHT)
        self.text(paint, QRectF(16, 34, 308, 20), now["says"], 12, SOFT)
        step = 308 / max(1, len(now["wet"]))
        paint.setPen(Qt.PenStyle.NoPen)
        for i, wet in enumerate(now["wet"]):
            room = QRectF(16 + i * step + 3, 64, step - 6, 74)
            paint.setBrush(QColor(255, 255, 255, 18))
            paint.drawRoundedRect(room, 4, 4)
            tall = max(3.0, room.height() * wet / 100)
            paint.setBrush(look.gradient(0, 138, 0, 64) if wet >= 40 else QColor(120, 175, 255, 120))
            paint.drawRoundedRect(QRectF(room.x(), room.bottom() - tall, room.width(), tall), 4, 4)
        for i in range(0, len(now["at"]), 3):
            self.text(paint, QRectF(16 + i * step - 12, 142, step + 24, 16), now["at"][i], 10, SOFT, at=MIDDLE)
            paint.setPen(Qt.PenStyle.NoPen)


class Purse(Asking):
    """What is left of the month."""

    room = (WIDE, 158)
    every = 10

    def ask(self) -> Any:
        from nebula_apps import money

        saved, today = money.read(), date.today()
        came, went, kinds = money.month_of(saved, today.isoformat()[:7])
        subs = sorted((s for s in saved["subs"] if s["next"] > today.isoformat()), key=lambda s: s["next"])
        return {"sign": saved["sign"], "came": came, "went": went, "budget": saved["budget"], "kinds": kinds, "next": subs[0] if subs else None}

    def draw(self, paint: QPainter) -> None:
        from nebula_apps import money

        self.spots.append((QRectF(0, 0, WIDE, 158), lambda: self.desk.open("money")))
        if not self.facts:
            return
        now = self.facts
        self.text(paint, QRectF(16, 10, 140, 24), "Money", 16, bold=True)
        self.text(paint, QRectF(150, 12, 174, 20), "this month", 12, SOFT, at=RIGHT)
        left = now["budget"] - now["went"] if now["budget"] else now["came"] - now["went"]
        wide = self.text(paint, QRectF(16, 36, 220, 38), money.show(abs(left) if now["budget"] else left, now["sign"]), 28, "#ff7a8a" if left < 0 else "#ffffff", display=True)
        self.text(paint, QRectF(24 + wide, 46, 300 - wide, 22), "over your budget" if now["budget"] and left < 0 else "left to spend" if now["budget"] else "left over", 12, SOFT)
        total = max(1, now["went"], now["budget"])
        x = 16.0
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(255, 255, 255, 26))
        paint.drawRoundedRect(QRectF(16, 82, 308, 9), 4, 4)
        for kind, cents in now["kinds"].items():
            part = 308 * cents / total
            paint.setBrush(QColor(money.KINDS[kind][1]))
            paint.drawRoundedRect(QRectF(x, 82, max(2.0, part - 1.5), 9), 3, 3)
            x += part
        self.text(paint, QRectF(16, 98, 308, 20), f"In {money.show(now['came'], now['sign'])}    Out {money.show(now['went'], now['sign'])}", 12)
        if one := now["next"]:
            self.text(paint, QRectF(16, 122, 308, 20), f"Next: {one['name']}, {money.show(one['cents'], now['sign'])}, {'tomorrow' if (days := (date.fromisoformat(one['next']) - date.today()).days) == 1 else f'in {days} days'}", 12, SOFT)
        else:
            self.text(paint, QRectF(16, 122, 308, 20), "Click here and type: 12.50 lunch", 12, SOFT)

    def more(self, menu: QMenu) -> None:
        menu.addAction("What I pay every month", lambda: self.desk.open("money subs"))
        menu.addAction("My goals", lambda: self.desk.open("money goals"))


class Paid(Asking):
    """The clock for your work, and what you earned."""

    room = (WIDE, 120)
    every = 5

    def ask(self) -> Any:
        from nebula_apps import money, work

        saved = work.read()
        now = saved["running"]
        return {"saved": saved, "sign": money.read()["sign"], "who": work.client(saved, now["client"]) if now else None, "last": work.client(saved, saved["times"][0]["client"]) if saved["times"] else saved["clients"][0] if saved["clients"] else None}

    def draw(self, paint: QPainter) -> None:
        from nebula_apps import money, work

        self.spots.append((QRectF(0, 0, WIDE, 120), lambda: self.desk.open("work")))
        if not self.facts:
            return
        saved, sign, who, last = self.facts["saved"], self.facts["sign"], self.facts["who"], self.facts["last"]
        today = work.earned(saved, work.moment(date.today()))
        self.text(paint, QRectF(16, 10, 240, 24), who["name"] if who else "Work", 16, bold=True)
        if who:
            gone = time.time() - saved["running"]["start"]
            self.text(paint, QRectF(16, 36, 230, 40), f"{int(gone // 3600)}:{int(gone % 3600 // 60):02d}:{int(gone % 60):02d}", 30, display=True)
        else:
            self.text(paint, QRectF(16, 40, 230, 32), f"Start with {last['name']}" if last else "Click here and add a client", 14, SOFT)
        self.text(paint, QRectF(16, 84, 308, 22), f"Today {money.show(today, sign)}", 13, "#39d58a" if today else SOFT, True)
        if who or last:
            self.spots.pop()
            self.spots.append((QRectF(0, 0, 252, 120), lambda: self.desk.open("work")))
            self.spot(paint, QRectF(264, 34, 52, 52), "\ue769" if who else "\ue768", self._press, 20, True)

    def _press(self) -> None:
        from nebula_apps import work

        if self.facts["who"]:
            work.stop()
        elif self.facts["last"]:
            work.start(self.facts["last"]["id"])
        self.again()


class Study(Asking):
    """One card you should know today. Click it to see the answer."""

    room = (WIDE, 158)
    every = 20

    def ask(self) -> Any:
        from nebula_apps import learn

        sets = [(one, learn.due(one)) for one in learn.read()]
        sets = [(one, cards) for one, cards in sets if cards]
        return {"many": sum(len(c) for _, c in sets), "set": sets[0][0] if sets else None, "card": min(sets[0][1], key=lambda c: c["due"] or "9") if sets else None}

    def draw(self, paint: QPainter) -> None:
        if not self.facts:
            return
        one, card = self.facts["set"], self.facts["card"]
        if not card:
            self.spots.append((QRectF(0, 0, WIDE, 158), lambda: self.desk.open("learn")))
            self.text(paint, QRectF(16, 50, 308, 26), "Nothing to learn right now", 15, bold=True, at=MIDDLE)
            self.text(paint, QRectF(16, 78, 308, 20), "Click here for your cards", 12, SOFT, at=MIDDLE)
            return
        open_ = getattr(self, "open", None) == card["a"]
        self.spots.append((QRectF(0, 36, WIDE, 76), self._turn))
        self.spots.append((QRectF(0, 0, WIDE, 34), lambda: self.desk.open("learn")))
        self.text(paint, QRectF(16, 10, 220, 20), one["name"], 12, SOFT)
        self.text(paint, QRectF(224, 10, 100, 20), f"{self.facts['many']} to go", 12, SOFT, at=RIGHT)
        first, second = (card["b"], card["a"]) if one["turned"] else (card["a"], card["b"])
        shown = second if open_ else first
        self.text(paint, QRectF(16, 44, 308, 56), shown, 24 if len(shown) < 22 else 17 if len(shown) < 34 else 13, bold=True, at=MIDDLE)
        if not open_:
            self.text(paint, QRectF(16, 122, 308, 20), "Click to see the answer", 12, SOFT, at=MIDDLE)
            return
        for x, name, knew in ((16, "Not yet", False), (174, "I knew it", True)):
            room = QRectF(x, 114, 150, 32)
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(look.gradient(room.left(), 0, room.right(), 0, 215) if knew else QColor(255, 255, 255, 30))
            paint.drawRoundedRect(room, 9, 9)
            self.text(paint, room, name, 13, bold=True, at=MIDDLE)
            self.spots.append((room, lambda knew=knew: self._say(knew)))

    def _turn(self) -> None:
        self.open = None if getattr(self, "open", None) == self.facts["card"]["a"] else self.facts["card"]["a"]
        self.update()

    def _say(self, knew: bool) -> None:
        from nebula_apps import learn

        # Not known: tomorrow, or it would be the same card again right away
        learn.answer(self.facts["set"]["id"], self.facts["card"], True, late=not knew)
        self.open = None
        self.again()


class Market(Asking):
    """What your coins and currencies cost."""

    room = (WIDE, 176)
    every = 300

    def ask(self) -> Any:
        from nebula_apps import prices

        saved = prices.read()
        return {"in": saved["in"], "mine": saved["mine"][:4], "rows": prices.load() if saved["mine"] else {}}

    def draw(self, paint: QPainter) -> None:
        from nebula_apps import prices

        self.spots.append((QRectF(0, 0, WIDE, 176), lambda: self.desk.open("prices")))
        if not self.facts or not self.facts["rows"]:
            self.text(paint, QRectF(16, 74, 308, 24), "One moment..." if self.facts is None else "Click here and add some", 14, SOFT, at=MIDDLE)
            return
        for i, one in enumerate(self.facts["mine"]):
            y = 10 + i * 40
            if not (row := self.facts["rows"].get(one["id"])):
                continue
            color = prices.UP if row["day"] >= 0 else prices.DOWN
            self.text(paint, QRectF(16, y, 108, 20), one["name"], 13, bold=True)
            self.text(paint, QRectF(16, y + 18, 108, 16), one["sign"], 11, SOFT)
            prices.line_of(paint, row["line"], 128, y + 5, 90, 26, prices.UP if row["line"][-1] >= row["line"][0] else prices.DOWN)
            self.text(paint, QRectF(224, y, 100, 20), prices.show(row["price"], self.facts["in"]), 13, bold=True, at=RIGHT)
            self.text(paint, QRectF(224, y + 18, 100, 16), f"{row['day']:+.2f}%", 11, color, at=RIGHT)


class Sounding(Asking):
    """Calm sounds with one click each."""

    room = (WIDE, 158)
    every = 2
    FOUR = ("rain", "fire", "waves", "mix")

    def ask(self) -> Any:
        from nebula_apps import calm

        return calm.now(), calm.left()

    def draw(self, paint: QPainter) -> None:
        from nebula_apps import calm

        now, left = self.facts or ("", 0)
        self.text(paint, QRectF(16, 10, 200, 26), calm.KINDS.get(now, "Calm sounds"), 16, bold=True)
        self.text(paint, QRectF(200, 10, 90, 26), f"{-(-left // 60)} min left" if left else "", 12, SOFT, at=RIGHT)
        self.spot(paint, QRectF(296, 10, 28, 28), "\ue713", lambda: self.desk.open("sounds"), 13)
        for i, kind in enumerate(self.FOUR):
            room = QRectF(14 + i % 2 * 159, 46 + i // 2 * 50, 153, 44)
            on = kind == now
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(look.gradient(room.left(), room.top(), room.right(), room.bottom()) if on else QColor(255, 255, 255, 44 if room.contains(self.over) else 20))
            paint.drawRoundedRect(room, 11, 11)
            self.text(paint, room, calm.KINDS[kind], 14, "#ffffff", on, MIDDLE)
            self.spots.append((room, lambda kind=kind: self._press(kind)))

    def _press(self, kind: str) -> None:
        from nebula_apps import calm

        self.desk.open("do calm " + ("off" if calm.now() == kind else kind))
        self.facts = ("" if calm.now() == kind else kind), calm.left()
        self.update()

    def more(self, menu: QMenu) -> None:
        from nebula_apps import calm

        for minutes in (30, 60):
            menu.addAction(f"Stop in {minutes} minutes", lambda minutes=minutes: calm.stop_in(minutes))


class Mood(Asking):
    """How today is, with one click, and the last five weeks."""

    room = (WIDE, 164)
    every = 20

    def ask(self) -> Any:
        from datetime import timedelta

        from nebula_apps import diary

        have = set(diary.days())
        list_ = [(date.today() - timedelta(i)).isoformat() for i in range(34, -1, -1)]
        return {"days": [(day, diary.read(day)[1] if day in have else -1) for day in list_], "row": diary.streak(), "words": len(diary.read(list_[-1])[0].split())}

    def draw(self, paint: QPainter) -> None:
        from nebula_apps import diary

        self.spots.append((QRectF(0, 0, WIDE, 164), lambda: self.desk.open("diary")))
        self.text(paint, QRectF(16, 10, 200, 26), "How is today?", 16, bold=True)
        if not self.facts:
            return
        row, today = self.facts["row"], self.facts["days"][-1]
        self.text(paint, QRectF(190, 10, 134, 26), f"{row} days in a row" if row > 1 else "", 12, SOFT, at=RIGHT)
        for i, (name, color) in enumerate(diary.MOODS, 1):
            room, on = QRectF(14 + (i - 1) * 63, 44, 58, 32), i == today[1]
            ink = QColor(color)
            paint.setPen(QPen(ink, 1.3))
            ink.setAlpha(255 if on else 60 if room.contains(self.over) else 18)
            paint.setBrush(ink)
            paint.drawRoundedRect(room, 9, 9)
            self.text(paint, room, name, 12, "#10142a" if on else color, True, MIDDLE)
            self.spots.append((room, lambda i=i, day=today[0], on=on: self._pick(day, 0 if on else i)))
        for i, (day, mood) in enumerate(self.facts["days"]):
            room = QRectF(14 + i * 8.95, 90, 7.4, 22)
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor(diary.MOODS[mood - 1][1]) if mood > 0 else QColor("#aab4d6") if mood == 0 else QColor(255, 255, 255, 24))
            paint.drawRoundedRect(room, 2.5, 2.5)
            self.spots.append((room, lambda day=day: self.desk.open("diary " + day)))
        self.text(paint, QRectF(16, 124, 308, 24), f"{self.facts['words']} words today. Click to go on" if self.facts["words"] else "Click here and write something down", 12, SOFT)

    def _pick(self, day: str, mood: int) -> None:
        from nebula_apps import diary

        try:
            diary.set_mood(day, mood)
        except OSError:
            log.warning("The mood was not saved", exc_info=True)
        self.again()


class Copies(Asking):
    """When the last backup was, with a button."""

    room = (WIDE, 108)
    every = 5

    def ask(self) -> Any:
        from nebula_apps import backup

        jobs, now = backup.read(), time.time()
        old = {j["id"] for j in backup.late(now)}
        return {"jobs": [(j["name"], float(j.get("last") or 0), j.get("good", True) and j["id"] not in old) for j in jobs], "busy": bool(backup.running)}

    def draw(self, paint: QPainter) -> None:
        self.spots.append((QRectF(0, 0, WIDE, 108), lambda: self.desk.open("backup")))
        self.text(paint, QRectF(16, 10, 200, 26), "Backup", 16, bold=True)
        if not self.facts:
            return
        jobs = self.facts["jobs"]
        if not jobs:
            self.text(paint, QRectF(16, 44, 308, 24), "Click here for copies of your folders", 13, SOFT)
            return
        bad = [j for j in jobs if not j[2]]
        name, last, good = bad[0] if bad else min(jobs, key=lambda j: j[1])
        self.text(paint, QRectF(16, 42, 308, 26), "Copying..." if self.facts["busy"] else "Everything is copied" if good and last else "Take a look" if last else "It never ran", 18, "#5fe0a0" if good and last else "#ffb454", True)
        self.text(paint, QRectF(16, 72, 308, 22), f"{name}: {when(last) if last else 'no copies yet'}", 12, SOFT)
        if not self.facts["busy"]:
            room = QRectF(228, 12, 96, 28)
            paint.setPen(QPen(QColor(look.colors[0]), 1.2))
            paint.setBrush(QColor(255, 255, 255, 40 if room.contains(self.over) else 12))
            paint.drawRoundedRect(room, 9, 9)
            self.text(paint, room, "Copy now", 12, "#ffffff", True, MIDDLE)
            self.spots.append((room, self._go))

    def _go(self) -> None:
        from nebula_apps import backup

        win.in_background(backup.all_now)
        self.facts["busy"] = True
        self.update()


class Doing(Asking):
    """What you are at on your plan."""

    room = (WIDE, 196)
    every = 4

    def ask(self) -> Any:
        from nebula_apps import plans

        data = plans.read()
        board = next(b for b in data["boards"] if b["id"] == data["now"])
        lists = board["lists"]
        at = min(1, max(0, len(lists) - 2))  # the one in the middle, where the work is
        return {"name": board["name"], "list": lists[at]["name"] if lists else "", "cards": [(c["title"], c["color"]) for c in lists[at]["cards"]] if lists else [], "wait": len(lists[0]["cards"]) if at else 0, "first": lists[0]["name"] if lists else ""}

    def draw(self, paint: QPainter) -> None:
        self.spots.append((QRectF(0, 0, WIDE, 196), lambda: self.desk.open("plans")))
        if not self.facts:
            self.text(paint, QRectF(16, 10, 200, 26), "Plans", 16, bold=True)
            return
        self.text(paint, QRectF(16, 10, 190, 26), self.facts["list"] or "Plans", 16, bold=True)
        self.text(paint, QRectF(190, 10, 134, 26), self.facts["name"][:18], 12, SOFT, at=RIGHT)
        cards = self.facts["cards"]
        for i, (title, color) in enumerate(cards[:4]):
            y = 42 + i * 29
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor(255, 255, 255, 16))
            paint.drawRoundedRect(QRectF(14, y, 312, 25), 7, 7)
            paint.setBrush(QColor(color or look.colors[0]))
            paint.drawRoundedRect(QRectF(14, y, 5, 25), 2.5, 2.5)
            self.text(paint, QRectF(27, y, 292, 25), title if len(title) < 44 else title[:42] + "\u2026", 13)
        if not cards:
            self.text(paint, QRectF(16, 48, 308, 24), "Nothing here. Drag a card into this list", 13, SOFT)
        more = f"{len(cards) - 4} more" if len(cards) > 4 else ""
        waits = f"{self.facts['wait']} in {self.facts['first']}" if self.facts["wait"] else ""
        self.text(paint, QRectF(16, 164, 308, 22), ",  ".join(p for p in (more, waits) if p) or "Click to open your plan", 12, SOFT)


class Born(Asking):
    """Who has a birthday next."""

    room = (WIDE, 166)
    every = 20

    def ask(self) -> Any:
        from nebula_apps import birthdays

        today = date.today()
        rows = sorted((birthdays.next_day(one), birthdays.words(one, birthdays.next_day(one)), str(one.get("gift") or "")) for one in birthdays.every())
        return {"rows": [((day - today).days, f"{day.day} {day.strftime('%b')}", words, gift) for day, words, gift in rows[:4]]}

    def draw(self, paint: QPainter) -> None:
        self.spots.append((QRectF(0, 0, WIDE, 166), lambda: self.desk.open("birthdays")))
        self.text(paint, QRectF(16, 10, 200, 26), "Birthdays", 16, bold=True)
        rows = self.facts["rows"] if self.facts else []
        for i, (far, day, words, gift) in enumerate(rows):
            y = 42 + i * 29
            self.text(paint, QRectF(16, y, 58, 25), "Today" if not far else str(far), 15, look.colors[2] if far < 8 else look.colors[0], True)
            self.text(paint, QRectF(76, y, 190, 25), (words if len(words) < 27 else words[:25] + "\u2026") + ("  \u2713" if gift and far < 8 else ""), 13)
            self.text(paint, QRectF(250, y, 74, 25), day, 12, SOFT, at=RIGHT)
        if not rows:
            self.text(paint, QRectF(16, 48, 308, 24), "Click here and write down the first one", 13, SOFT)


class Ready(Asking):
    """The first quick texts. A click copies one."""

    room = (WIDE, 166)
    every = 10
    copied = (0, 0.0)

    def ask(self) -> Any:
        from nebula_apps import quick

        return {"rows": [(one["id"], quick.title(one), one["short"]) for one in quick.read()[:4]]}

    def draw(self, paint: QPainter) -> None:
        self.spots.append((QRectF(0, 0, WIDE, 166), lambda: self.desk.open("quick")))
        self.text(paint, QRectF(16, 10, 200, 26), "Quick texts", 16, bold=True)
        rows = self.facts["rows"] if self.facts else []
        for i, (key, name, short) in enumerate(rows):
            room = QRectF(12, 42 + i * 29, 316, 26)
            fresh = self.copied[0] == key and time.time() - self.copied[1] < 1.6
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor(255, 255, 255, 44 if room.contains(self.over) else 14))
            paint.drawRoundedRect(room, 7, 7)
            self.text(paint, room.adjusted(10, 0, -80, 0), name if len(name) < 30 else name[:28] + "\u2026", 13)
            self.text(paint, room.adjusted(200, 0, -10, 0), "Copied" if fresh else short, 12, "#5fe0a0" if fresh else SOFT, at=RIGHT)
            self.spots.append((room, lambda key=key: self._take(key)))
        if not rows:
            self.text(paint, QRectF(16, 48, 308, 24), "Click here and write the first one", 13, SOFT)

    def _take(self, key: int) -> None:
        from nebula_apps import quick

        if (one := quick.find(str(key))) and quick.copy(one):
            self.copied = (key, time.time())
            self.update()
            QTimer.singleShot(1700, self.update)


KINDS: dict[str, tuple[str, str, str]] = {
    "born": ("Birthdays", "Who has one next, and how many days are left.", "\ue77b"),
    "ready": ("Quick texts", "What you write again and again. One click copies it.", "\ue8d2"),
    "plan": ("Plans", "What you are at right now, from your board.", "\ue8a9"),
    "copies": ("Backup", "When your folders were copied last, with a button.", "\ue74e"),
    "mood": ("Diary", "How the day is, with one click, and the last five weeks.", "\ue70b"),
    "calm": ("Calm sounds", "Rain, a campfire, waves or your own mix.", "\ue767"),
    "money": ("Money", "What is left of the month, and what you pay next.", "\ue94c"),
    "work": ("Work", "The clock for your clients, with one button, and what you earned today.", "\ue823"),
    "learn": ("Learn", "One card to learn after the other, right on the desktop.", "\ue7c3"),
    "prices": ("Prices", "What your coins and currencies cost, and which way they go.", "\ue9d2"),
    "news": ("News", "The newest from the websites you picked. Click one to read it.", "\ue8a5"),
    "rain": ("Rain and air", "If it rains in the next 12 hours, and how good the air is.", "\ue706"),
    "daily": ("Habits", "What you want to do every day. Click one when it is done.", "\ue73e"),
    "moon": ("The moon", "What it looks like tonight, and when it is full.", "\ue708"),
    "year": ("The year in dots", "One for each day, and how many are left.", "\ue787"),
    "shots": ("Last screenshots", "The four you saved last. Click one to open it.", "\ue722"),
    "gone": ("Time that is over", "How much of the day, week, month and year.", "\ue823"),
    "fast": ("Speed test", "How fast your internet was. Click it for a new test.", "\ue9d9"),
    "switches": ("Quick switches", "Night light, quiet, dark, awake, game mode, and a code for your Wi-Fi.", "\ue793"),
    "internet": ("Internet speed", "What goes in and out, as a line.", "\ue74b"),
    "battery": ("Battery", "How full it is and how long it lasts.", "\ue83f"),
    "drives": ("Drives", "How full they are. Click one to open it.", "\ueda2"),
    "world": ("Clocks of the world", "Right-click it to pick up to four cities.", "\ue774"),
    "used": ("Screen time", "How long today, and what with.", "\ue823"),
}
TILES: dict[str, type[Tile]] = {"switches": Switches, "internet": Internet, "battery": Battery, "drives": Drives, "world": World, "used": Used, "shots": Shots, "gone": Gone, "fast": Fast, "daily": Daily, "moon": Moon, "year": Year, "news": Headlines, "rain": Rain, "money": Purse, "work": Paid, "prices": Market, "learn": Study, "mood": Mood, "calm": Sounding, "plan": Doing, "copies": Copies, "born": Born, "ready": Ready}
