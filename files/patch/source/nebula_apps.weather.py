"""The weather: now, hour by hour, ten days, rain, wind, sun and air, for as many cities as you like. From open-meteo.com."""

import html
import json
import logging
import math
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any

from PyQt6.QtCore import QLocale, QObject, QPointF, QRectF, Qt, QTime, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLineEdit, QMenu, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import choices, win
from nebula_apps.look import SOFT, TEXT, NebulaWindow, art, button, label, look, mark, read_json, style, write_json

log = logging.getLogger("nebula")
FILE = "cities-weather.json"
HOURLY = "temperature_2m,apparent_temperature,precipitation_probability,precipitation,weather_code,wind_speed_10m,is_day,uv_index"
DAILY = "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,sunrise,sunset,uv_index_max,wind_speed_10m_max"
CURRENT = "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,is_day,wind_speed_10m,wind_direction_10m,wind_gusts_10m,surface_pressure,cloud_cover,visibility,precipitation"
AIR = ((20, "Good", "#3ddc84"), (40, "Fair", "#b8e04a"), (60, "Moderate", "#ffd02e"), (80, "Poor", "#ff8a3a"), (100, "Very poor", "#ff4a5a"), (9999, "Extremely poor", "#c04aff"))
WAYS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def _get(address: str, **what: Any) -> dict[str, Any]:
    ask = urllib.request.Request(address + "?" + urllib.parse.urlencode(what), headers={"User-Agent": "NebulaMapper"})
    with urllib.request.urlopen(ask, timeout=12) as answer:
        found = json.loads(answer.read(3_000_000))
    return found if isinstance(found, dict) else {}


def fetch(place: dict[str, Any], metric: bool) -> dict[str, Any]:
    """Slow, so not for the main thread."""
    where = {"latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto"}
    units = {} if metric else {"temperature_unit": "fahrenheit", "wind_speed_unit": "mph", "precipitation_unit": "inch"}
    data = _get("https://api.open-meteo.com/v1/forecast", **where, **units, hourly=HOURLY, daily=DAILY, current=CURRENT, forecast_days=10)
    if not data.get("current"):
        raise ValueError("no weather came")
    try:
        data["air"] = _get("https://air-quality-api.open-meteo.com/v1/air-quality", **where, current="european_aqi,pm2_5,pm10,ozone").get("current") or {}
    except (OSError, ValueError):
        data["air"] = {}  # it is a second server, and the weather is good without it
    data["at"], data["metric"] = time.time(), metric
    return data


def cities() -> list[dict[str, Any]]:
    """Yours. The one on the bar is the first, until you change that."""
    saved = read_json(art(FILE), [])
    found = [c for c in saved if isinstance(c, dict) and isinstance(c.get("latitude"), (int, float)) and isinstance(c.get("longitude"), (int, float)) and c.get("name")] if isinstance(saved, list) else []
    if not found and not os.path.exists(art(FILE)):
        try:
            with open(win.weather_file(), encoding="utf-8") as file:
                every = [v for v in json.load(file).values() if isinstance(v, dict) and v.get("latitude") is not None]
            found = [{k: v.get(k) for k in ("name", "country", "latitude", "longitude")} for v in every[:1]]
        except (OSError, ValueError, AttributeError):
            pass
    return found


_signs: dict[tuple[str, int], QPixmap] = {}


def sign(code: int, day: bool, size: int) -> tuple[QPixmap, str]:
    from core.widgets.services.open_meteo.icons import get_weather_icon
    from PyQt6.QtSvg import QSvgRenderer

    svg, name, words = get_weather_icon(int(code or 0), day)
    if (name, size) not in _signs:
        picture = QPixmap(size * 2, size * 2)
        picture.fill(Qt.GlobalColor.transparent)
        paint = QPainter(picture)
        QSvgRenderer(svg.encode()).render(paint)
        paint.end()
        picture.setDevicePixelRatio(2)
        _signs[name, size] = picture
    return _signs[name, size], words


def clock(text: str) -> str:
    """2026-12-22T17:04 as people here write it."""
    return QLocale.system().toString(QTime.fromString(text[11:16], "HH:mm"), QLocale.FormatType.ShortFormat)


def first_hour(data: dict[str, Any]) -> int:
    """Where in the hours of a place it is now."""
    now = str((data.get("current") or {}).get("time") or "")[:13]
    return next((i for i, t in enumerate((data.get("hourly") or {}).get("time") or []) if t[:13] == now), 0)


class Post(QObject):
    got = pyqtSignal(object, object, str)  # the place, what came, what went wrong
    found = pyqtSignal(str, list)


class Paint(QWidget):
    """Something that is drawn from the data."""

    def __init__(self, high: int):
        super().__init__()
        self.setFixedHeight(high)
        self.data: dict[str, Any] = {}

    def show_data(self, data: dict[str, Any]) -> None:
        self.data = data
        self.update()

    def words(self, paint: QPainter, room: QRectF, text: str, size: int, color: Any = TEXT, bold: bool = False, at: Any = Qt.AlignmentFlag.AlignCenter, display: bool = False) -> None:
        font = QFont("Nebula Display" if display else "Nebula UI")
        font.setPixelSize(size)
        font.setBold(bold)
        paint.setFont(font)
        paint.setPen(QColor(color))
        paint.drawText(room, at, text)


class Hours(Paint):
    """The next day as a line, with the chance of rain under it. The mouse tells more."""

    MANY = 25

    def __init__(self) -> None:
        super().__init__(236)
        self.setMouseTracking(True)
        self.at = -1

    def mouseMoveEvent(self, a0: Any) -> None:
        self.at = max(0, min(self.MANY - 1, round((a0.position().x() - 26) / max(1.0, (self.width() - 52) / (self.MANY - 1)))))
        self.update()

    def leaveEvent(self, a0: Any) -> None:
        self.at = -1
        self.update()

    def paintEvent(self, a0: Any) -> None:
        hours = self.data.get("hourly") or {}
        start = first_hour(self.data)
        cut = {k: (hours.get(k) or [])[start : start + self.MANY] for k in ("time", "temperature_2m", "apparent_temperature", "precipitation_probability", "precipitation", "weather_code", "wind_speed_10m", "is_day", "uv_index")}
        warm = [float(t or 0) for t in cut["temperature_2m"]]
        if len(warm) < 2:
            return
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        step, low, high = (self.width() - 52) / (len(warm) - 1), min(warm), max(warm)
        spots = [QPointF(26 + i * step, 128 - 58 * (t - low) / max(1.0, high - low)) for i, t in enumerate(warm)]
        line = QPainterPath(spots[0])
        for a, b in zip(spots, spots[1:]):
            half = (a.x() + b.x()) / 2
            line.cubicTo(QPointF(half, a.y()), QPointF(half, b.y()), b)
        under = QPainterPath(line)
        under.lineTo(spots[-1].x(), 168)
        under.lineTo(spots[0].x(), 168)
        under.closeSubpath()
        fade = QLinearGradient(0, 60, 0, 168)
        first = QColor(look.colors[0])
        first.setAlpha(95)
        fade.setColorAt(0, first)
        first.setAlpha(0)
        fade.setColorAt(1, first)
        paint.fillPath(under, fade)
        for i, wet in enumerate(cut["precipitation_probability"]):
            tall = 26 * float(wet or 0) / 100
            if tall >= 1:
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(QColor(90, 170, 255, 60 + round(1.5 * float(wet))))
                paint.drawRoundedRect(QRectF(spots[i].x() - step * 0.32, 196 - tall, step * 0.64, tall), 3, 3)
        paint.setPen(QPen(look.gradient(0, 0, self.width(), 0), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        paint.setBrush(Qt.BrushStyle.NoBrush)
        paint.drawPath(line)
        every = 2 if step > 24 else 3
        for i in range(0, len(warm), every):
            x = spots[i].x()
            picture, _ = sign(cut["weather_code"][i], bool(cut["is_day"][i]), 30)
            paint.drawPixmap(QPointF(x - 15, 8), picture)
            self.words(paint, QRectF(x - 24, spots[i].y() - 27, 48, 20), f"{warm[i]:.0f}\u00b0", 13, bold=True)
            wet = float(cut["precipitation_probability"][i] or 0)
            if wet >= 10:
                self.words(paint, QRectF(x - 24, 198, 48, 14), f"{wet:.0f}%", 10, "#8ac4ff")
            self.words(paint, QRectF(x - 28, 214, 56, 18), "Now" if not i else clock(cut["time"][i]).replace(":00", ""), 11, SOFT)
        if self.at >= 0 and self.at < len(warm):
            i, spot = self.at, spots[self.at]
            paint.setPen(QPen(QColor(255, 255, 255, 60), 1))
            paint.drawLine(QPointF(spot.x(), 40), QPointF(spot.x(), 196))
            paint.setPen(QPen(QColor("#ffffff"), 2))
            paint.setBrush(QColor(look.colors[1]))
            paint.drawEllipse(spot, 5, 5)
            units = "km/h" if self.data.get("metric") else "mph"
            lines = (clock(cut["time"][i]) + "   " + sign(cut["weather_code"][i], bool(cut["is_day"][i]), 30)[1], f"{warm[i]:.0f}\u00b0, feels like {float(cut['apparent_temperature'][i] or 0):.0f}\u00b0", f"Rain {float(cut['precipitation_probability'][i] or 0):.0f}%    Wind {float(cut['wind_speed_10m'][i] or 0):.0f} {units}    UV {float(cut['uv_index'][i] or 0):.0f}")
            card = QRectF(min(max(4.0, spot.x() + 14 if spot.x() < self.width() / 2 else spot.x() - 254), self.width() - 244.0), 96, 240, 70)
            paint.setPen(QPen(QColor(look.colors[0]), 1))
            paint.setBrush(QColor(8, 13, 34, 238))
            paint.drawRoundedRect(card, 9, 9)
            for n, text in enumerate(lines):
                self.words(paint, card.adjusted(12, 8 + n * 19, -8, 0), text, 12, TEXT if not n else SOFT, not n, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)


class Days(Paint):
    """Ten days, each with its coldest and warmest on one scale."""

    ROW = 38

    def __init__(self) -> None:
        super().__init__(self.ROW * 10 + 8)

    def paintEvent(self, a0: Any) -> None:
        days = self.data.get("daily") or {}
        lows, highs = [float(t or 0) for t in days.get("temperature_2m_min") or []], [float(t or 0) for t in days.get("temperature_2m_max") or []]
        if not lows:
            return
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        low, high, wide = min(lows), max(highs), self.width()
        left, right = 230.0, wide - 60.0
        left_ = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        for i, (cold, warm) in enumerate(zip(lows, highs)):
            y = 4 + i * self.ROW
            when = datetime.fromisoformat(days["time"][i])
            name = "Today" if not i else QLocale.system().dayName(when.isoweekday())
            if i % 2 == 0:
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(QColor(255, 255, 255, 9))
                paint.drawRoundedRect(QRectF(0, y, wide, self.ROW), 8, 8)
            self.words(paint, QRectF(12, y, 110, self.ROW), name[:1].upper() + name[1:], 13, bold=not i, at=left_)
            paint.drawPixmap(QPointF(118, y + 5), sign(days["weather_code"][i], True, 28)[0])
            wet = float((days.get("precipitation_probability_max") or [0] * 20)[i] or 0)
            self.words(paint, QRectF(148, y, 42, self.ROW), f"{wet:.0f}%" if wet >= 5 else "", 12, "#8ac4ff")
            self.words(paint, QRectF(left - 44, y, 38, self.ROW), f"{cold:.0f}\u00b0", 13, SOFT, at=Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
            self.words(paint, QRectF(right + 8, y, 44, self.ROW), f"{warm:.0f}\u00b0", 13, bold=True, at=left_)
            line = QRectF(left, y + self.ROW / 2 - 3, right - left, 6)
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor(255, 255, 255, 22))
            paint.drawRoundedRect(line, 3, 3)
            scale = line.width() / max(1.0, high - low)
            paint.setBrush(look.gradient(line.left(), 0, line.right(), 0))
            paint.drawRoundedRect(QRectF(line.x() + (cold - low) * scale, line.y(), max(6.0, (warm - cold) * scale), 6), 3, 3)


class Sun(Paint):
    """Where the sun is between coming up and going down."""

    def __init__(self) -> None:
        super().__init__(128)

    def paintEvent(self, a0: Any) -> None:
        days, now = self.data.get("daily") or {}, str((self.data.get("current") or {}).get("time") or "")
        if not days.get("sunrise") or not now:
            return
        up, down = days["sunrise"][0], days["sunset"][0]

        def minutes(text: str) -> int:
            return int(text[11:13]) * 60 + int(text[14:16])

        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        share = (minutes(now) - minutes(up)) / max(1, minutes(down) - minutes(up))
        middle, far = QPointF(self.width() / 2, 96), min(self.width() / 2 - 24, 150)
        round_ = QRectF(middle.x() - far, middle.y() - 78, 2 * far, 156)
        paint.setPen(QPen(QColor(255, 255, 255, 45), 2, Qt.PenStyle.DashLine))
        paint.drawArc(round_, 0, 180 * 16)
        done = max(0.0, min(1.0, share))
        paint.setPen(QPen(look.gradient(round_.left(), 0, round_.right(), 0), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        paint.drawArc(round_, 180 * 16, -round(180 * 16 * done))
        if 0 <= share <= 1:
            turn = math.pi * (1 - share)
            spot = QPointF(middle.x() + far * math.cos(turn), middle.y() - 78 * math.sin(turn))
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor(255, 200, 80, 60))
            paint.drawEllipse(spot, 17, 17)
            paint.setBrush(QColor("#ffd05a"))
            paint.drawEllipse(spot, 9, 9)
        long = minutes(down) - minutes(up)
        self.words(paint, QRectF(middle.x() - 90, 58, 180, 22), f"{long // 60} h {long % 60} min of light", 12, SOFT)
        self.words(paint, QRectF(middle.x() - far - 30, 102, 100, 20), clock(up), 13, bold=True)
        self.words(paint, QRectF(middle.x() + far - 70, 102, 100, 20), clock(down), 13, bold=True)


class Weather(NebulaWindow):
    app_name, app_code = "Weather", "\ue706"

    def __init__(self, rest: str = ""):
        super().__init__("Weather", (940, 760), (700, 460))
        self.post, self.kept, self.asking = Post(), {}, set()  # type: ignore[var-annotated]
        self.post.got.connect(self._got)
        self.post.found.connect(self._found)
        self.places = cities()
        self.at = 0
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 8, 12)
        room.setSpacing(8)
        top = QHBoxLayout()
        self.find = QLineEdit()
        self.find.setPlaceholderText("Add a city, and press Enter")
        self.find.setFixedWidth(250)
        self.find.returnPressed.connect(self._look_for)
        top.addWidget(self.find)
        top.addWidget(button("Add", self._look_for))
        self.tabs = QHBoxLayout()
        self.tabs.setSpacing(3)
        top.addLayout(self.tabs)
        top.addStretch(1)
        self.unit = button("", self._units, "", "Celsius or Fahrenheit, on the bar too")
        top.addWidget(self.unit)
        top.addWidget(button("\ue72c", lambda: self._load(True), "tool", "Ask again"))
        room.addLayout(top)
        self.hits = QVBoxLayout()
        self.hits.setSpacing(3)
        room.addLayout(self.hits)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        inside = QVBoxLayout(holder)
        inside.setContentsMargins(0, 0, 8, 0)
        inside.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(18)
        self.big = label("")
        self.big.setFixedSize(110, 110)
        self.warm = label("")
        self.said = label("", "", True)
        for part in (self.warm, self.said):
            part.setTextFormat(Qt.TextFormat.RichText)
        head.addWidget(self.big)
        head.addWidget(self.warm)
        head.addWidget(self.said, 1)
        inside.addLayout(head)
        self.hours, self.days, self.sun = Hours(), Days(), Sun()
        self.boxes = []
        for title, part in (("The next 24 hours", self.hours), ("Ten days", self.days)):
            inside.addWidget(self._box(title, part))
        both = QHBoxLayout()
        both.setSpacing(10)
        both.addWidget(self._box("The sun", self.sun), 1)
        air = QWidget()
        grid = QGridLayout(air)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(8)
        self.facts: dict[str, Any] = {}
        for i, name in enumerate(("Air", "Wind", "Humidity", "Pressure", "UV today", "How far you see", "Clouds", "Rain today")):
            grid.addWidget(label(name, "dim"), i // 2, i % 2 * 2)
            self.facts[name] = label("")
            self.facts[name].setTextFormat(Qt.TextFormat.RichText)
            grid.addWidget(self.facts[name], i // 2, i % 2 * 2 + 1)
        both.addWidget(self._box("Air and wind", air), 1)
        inside.addLayout(both)
        inside.addStretch(1)
        area.setWidget(holder)
        self.area = area
        room.addWidget(area, 1)
        self.body.addLayout(room, 1)
        self.beat = QTimer(self)
        self.beat.setInterval(60_000)
        self.beat.timeout.connect(self._load)
        self.beat.start()
        self._tabs()
        if rest:
            self.go(rest)

    def _box(self, title: str, part: QWidget) -> QFrame:
        box = QFrame()
        box.setObjectName("card")
        inside = QVBoxLayout(box)
        inside.setContentsMargins(14, 10, 14, 10)
        inside.addWidget(label(title, "h2"))
        inside.addWidget(part)
        self.boxes.append(box)
        return box

    def go(self, name: str) -> None:
        for i, place in enumerate(self.places):
            if str(place["name"]).lower() == name.lower():
                self._pick(i)
                return
        self.find.setText(name)
        self._look_for()

    # ---- cities

    def _tabs(self) -> None:
        while item := self.tabs.takeAt(0):
            if widget := item.widget():
                widget.deleteLater()
        for i, place in enumerate(self.places[:6]):
            one = button(str(place["name"])[:18], lambda i=i: self._pick(i), "nav", ", ".join(str(place[k]) for k in ("name", "admin1", "country") if place.get(k)))
            one.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            one.customContextMenuRequested.connect(lambda _, i=i: self._menu(i))
            mark(one, i == self.at)
            self.tabs.addWidget(one)
        self.at = min(self.at, max(0, len(self.places) - 1))
        self._show()
        self._load()

    def _pick(self, index: int) -> None:
        self.at = index
        for i in range(self.tabs.count()):
            mark(self.tabs.itemAt(i).widget(), i == index)  # type: ignore[union-attr, arg-type]
        self._show()
        self._load()

    def _menu(self, index: int) -> None:
        def move() -> None:
            self.places.insert(0, self.places.pop(index))
            self.at = 0
            done()

        def drop() -> None:
            self.places.pop(index)
            self.at = 0
            done()

        def done() -> None:
            write_json(art(FILE), self.places)
            self._tabs()

        menu = QMenu(self)
        menu.setStyleSheet(style())
        if index:
            menu.addAction("Put it first", move)
        menu.addAction("Remove it", drop)
        menu.exec(self.cursor().pos())

    def _look_for(self) -> None:
        name = self.find.text().strip()
        if len(name) < 2:
            return

        def work() -> None:
            try:
                found = _get("https://geocoding-api.open-meteo.com/v1/search", name=name, count=6, language="en", format="json").get("results") or []
            except (OSError, ValueError):
                found = [None]
            try:
                self.post.found.emit(name, found)
            except RuntimeError:
                pass  # the window is closed

        win.in_background(work)

    def _found(self, name: str, found: list[Any]) -> None:
        self._no_hits()
        if found == [None]:
            self.hits.addWidget(label("The internet does not answer. Try again.", "dim"))
        elif not found:
            self.hits.addWidget(label(f"No city called {name}", "dim"))
        for place in found:
            if place:
                self.hits.addWidget(button(", ".join(str(place[k]) for k in ("name", "admin1", "country") if place.get(k)), lambda place=place: self._add(place)))

    def _no_hits(self) -> None:
        while item := self.hits.takeAt(0):
            if widget := item.widget():
                widget.hide()
                widget.deleteLater()

    def _add(self, place: dict[str, Any]) -> None:
        self._no_hits()
        self.find.clear()
        one = {k: place.get(k) for k in ("name", "admin1", "country", "latitude", "longitude")}
        self.places = [p for p in self.places if (p["latitude"], p["longitude"]) != (one["latitude"], one["longitude"])][:5] + [one]
        self.at = len(self.places) - 1
        write_json(art(FILE), self.places)
        self._tabs()

    def _units(self) -> None:
        choices.set_metric(not choices.metric())
        self.kept.clear()
        self._show()
        self._load()

    # ---- the weather

    def _key(self, place: dict[str, Any]) -> tuple[float, float]:
        return place["latitude"], place["longitude"]

    def _load(self, now: bool = False) -> None:
        if not self.places or self.isMinimized():
            return
        place, metric = self.places[self.at], choices.metric()
        key = self._key(place)
        kept = self.kept.get(key)
        if key in self.asking or not now and kept and time.time() - kept["at"] < 900:
            return
        self.asking.add(key)

        def work() -> None:
            data, wrong = None, ""
            try:
                data = fetch(place, metric)
            except (OSError, ValueError) as error:
                wrong = "The internet does not answer. It tries again in a minute."
                log.info("No weather: %s", error)
            try:
                self.post.got.emit(place, data, wrong)
            except RuntimeError:
                pass

        win.in_background(work)

    def _got(self, place: dict[str, Any], data: Any, wrong: str) -> None:
        self.asking.discard(self._key(place))
        if data:
            self.kept[self._key(place)] = data
        if self.places and self._key(place) == self._key(self.places[self.at]):
            self._show(wrong)

    def _show(self, wrong: str = "") -> None:
        self.unit.setText("\u00b0C" if choices.metric() else "\u00b0F")
        data = self.kept.get(self._key(self.places[self.at])) if self.places else None
        for box in self.boxes:
            box.setVisible(bool(data))
        self.big.setVisible(bool(data))
        self.warm.setVisible(bool(data))
        if not data:
            self.said.setText(wrong or ("One moment..." if self.places else "Type the name of your city up there."))
            return
        now, days, air = data["current"], data["daily"], data.get("air") or {}
        metric = data["metric"]
        picture, words = sign(now.get("weather_code"), bool(now.get("is_day", 1)), 110)
        self.big.setPixmap(picture)
        self.warm.setText(f"<span style=\"font-family:'Nebula Display'; font-size:62px;\">{now['temperature_2m']:.0f}\u00b0</span>")
        place = self.places[self.at]
        rain = self._rain(data)
        self.said.setText(f"<span style='font-size:21px; font-weight:700;'>{html.escape(str(place['name']))}</span><br><span style='font-size:15px;'>{words}. Feels like {now['apparent_temperature']:.0f}\u00b0. {days['temperature_2m_min'][0]:.0f}\u00b0 to {days['temperature_2m_max'][0]:.0f}\u00b0 today.</span><br><span style='color:{SOFT};'>{rain}</span>")
        for part in (self.hours, self.days, self.sun):
            part.show_data(data)
        speed, long, wet = ("km/h", "km", "mm") if metric else ("mph", "miles", "in")
        index = air.get("european_aqi")
        level = next((a for a in AIR if index is not None and index <= a[0]), None)
        seen = float(now.get("visibility") or 0) / (1000 if metric else 5280)
        self.facts["Air"].setText(f"<b style='color:{level[2]}'>{level[1]}</b> ({index:.0f})" if level else "Not known here")
        self.facts["Air"].setToolTip(f"PM2.5 {air.get('pm2_5', '?')}   PM10 {air.get('pm10', '?')}   Ozone {air.get('ozone', '?')}   \u00b5g/m\u00b3")
        self.facts["Wind"].setText(f"<b>{now['wind_speed_10m']:.0f} {speed}</b> {WAYS[round((now.get('wind_direction_10m') or 0) / 45) % 8]}, up to {now.get('wind_gusts_10m') or 0:.0f}")
        self.facts["Humidity"].setText(f"<b>{now.get('relative_humidity_2m', 0):.0f}%</b>")
        self.facts["Pressure"].setText(f"<b>{now.get('surface_pressure') or 0:.0f} hPa</b>")
        self.facts["UV today"].setText(f"<b>{(days.get('uv_index_max') or [0])[0] or 0:.0f}</b>")
        self.facts["How far you see"].setText(f"<b>{seen:.0f} {long}</b>" if seen else "")
        self.facts["Clouds"].setText(f"<b>{now.get('cloud_cover') or 0:.0f}%</b>")
        self.facts["Rain today"].setText(f"<b>{(days.get('precipitation_sum') or [0])[0] or 0:g} {wet}</b>")

    @staticmethod
    def _rain(data: dict[str, Any]) -> str:
        """The one thing most people want to know, in a sentence."""
        hours, start = data["hourly"], first_hour(data)
        chance = [float(c or 0) for c in hours["precipitation_probability"][start : start + 13]]
        if not chance:
            return ""
        cold = [float(c or 0) for c in hours["temperature_2m"][start : start + 13]]
        what = "Snow" if min(cold) < (1 if data["metric"] else 34) else "Rain"
        if chance[0] >= 50:
            end = next((i for i, c in enumerate(chance) if c < 40), None)
            return f"{what} now, less likely from {clock(hours['time'][start + end])}." if end else f"{what} for the next hours."
        next_ = next((i for i, c in enumerate(chance) if c >= 50), None)
        return f"{what} is likely from {clock(hours['time'][start + next_])}." if next_ is not None else "It should stay dry for the next 12 hours." if max(chance) < 30 else f"A small chance of {what.lower()} in the next 12 hours."
