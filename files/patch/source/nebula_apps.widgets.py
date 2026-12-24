"""Cards on the desktop: clock, weather, music, the PC in numbers, calendar, to-do list, notes, countdown and pictures.

They lie under all windows. One that is covered does nothing, so they cost nothing while you play or work."""

import json
import logging
import math
import os
import random
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QDate, QEvent, QLocale, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTime, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QImage, QImageReader, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QApplication, QLineEdit, QMenu, QPlainTextEdit, QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, art, config_dir, look, paint_back, read_json, style, write_json

log = logging.getLogger("nebula")

SIZES = {"s": 0.8, "m": 1.0, "l": 1.3}
WIDE = 340  # of every card, so that they make straight columns
EDGE, GAP, PULL = 18, 14, 9  # to the side of the screen, between two cards, and how near a card snaps

# What there is: title, what it says about itself, sign
KINDS: dict[str, tuple[str, str, str]] = {
    "clock": ("Clock", "The time, big, with the date.", "\ue823"),
    "weather": ("Weather", "Now and the next days, for the city you set on the bar.", "\ue706"),
    "music": ("Music", "What is playing, with the buttons and bars that move with it.", "\ue8d6"),
    "pc": ("Your PC", "Processor, graphics card, memory and drive.", "\ue9d9"),
    "calendar": ("Calendar", "The month. A dot is a day with a reminder.", "\ue787"),
    "todo": ("To-do list", "The same list as on the bar.", "\ue9d5"),
    "note": ("Note", "Write on it. Right-click it for another one.", "\ue70b"),
    "countdown": ("Countdown", "How many days until something nice.", "\ue787"),
    "picture": ("Pictures", "A new one from your folder every minute.", "\ue8b9"),
}
START = ("clock", "weather", "music", "pc", "todo")  # the first time


# ------------------------------------------------ what is saved


def read() -> dict[str, Any]:
    data = read_json(art("widgets.json"), {})
    listed = data.get("items")
    items = [i for i in (listed if isinstance(listed, list) else []) if isinstance(i, dict) and i.get("kind") in KINDS and i.get("id")]
    return {"on": bool(data.get("on")), "locked": bool(data.get("locked")), "solid": data.get("solid", 0.55), "items": items}


def write(data: dict[str, Any]) -> None:
    write_json(art("widgets.json"), data)


def has(kind: str) -> dict[str, Any] | None:
    return next((i for i in read()["items"] if i["kind"] == kind), None)


def _new(kind: str) -> dict[str, Any]:
    item: dict[str, Any] = {"id": f"{kind}-{int(time.time() * 1000):x}{random.randrange(256):02x}", "kind": kind, "size": "m"}
    if kind == "countdown":
        item |= {"name": "New Year", "day": f"{QDate.currentDate().year() + 1}-01-01"}
    return item


def add(*kinds: str) -> None:
    """Puts cards on the desktop and turns the desktop cards on."""
    data = read()
    data["items"] += [_new(kind) for kind in kinds]
    data["on"] = True
    write(data)


def drop(kind: str = "", one: str = "") -> None:
    data = read()
    data["items"] = [i for i in data["items"] if (i["kind"] != kind if kind else i["id"] != one)]
    write(data)


def change(one: str, **new: Any) -> None:
    data = read()
    for item in data["items"]:
        if item["id"] == one:
            item.update(new)
    write(data)


def change_kind(kind: str, **new: Any) -> None:
    data = read()
    for item in data["items"]:
        if item["kind"] == kind:
            item.update(new)
    write(data)


def set_all(**new: Any) -> None:
    write(read() | new)


def tidy() -> None:
    """Every card forgets its place, so they all line up again."""
    data = read()
    for item in data["items"]:
        for name in ("x", "y", "screen"):
            item.pop(name, None)
    write(data)


# ------------------------------------------------ where the cards get their numbers


class _Post(QObject):
    """Brings something from another thread to the window."""

    said = pyqtSignal(object)


class Numbers:
    """The PC in numbers. Its thread only works while somebody looks at the card."""

    def __init__(self) -> None:
        self.now: dict[str, Any] = {}
        self.past: deque[float] = deque(maxlen=60)
        self._wanted = 0.0
        self._thread: threading.Thread | None = None

    def want(self) -> None:
        self._wanted = time.monotonic()
        if not self._thread or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def _run(self) -> None:
        import psutil

        gpu: Any = None
        try:
            from core.widgets.services.gpu.gpu_api import GpuApi

            gpu = GpuApi({0})
            gpu.prime()
        except Exception:
            log.debug("No numbers of the graphics card", exc_info=True)
        psutil.cpu_percent()
        net, then = psutil.net_io_counters(), time.monotonic()
        try:
            while time.monotonic() - self._wanted < 6:
                time.sleep(2)
                try:
                    memory, net2, now = psutil.virtual_memory(), psutil.net_io_counters(), time.monotonic()
                    found: dict[str, Any] = {"cpu": psutil.cpu_percent(), "memory": memory.percent, "used": memory.used, "down": (net2.bytes_recv - net.bytes_recv) / (now - then), "up": (net2.bytes_sent - net.bytes_sent) / (now - then)}
                    net, then = net2, now
                    cards = gpu.collect() if gpu else []
                    if cards:
                        found |= {"gpu": cards[0].utilization, "heat": cards[0].temp}
                    system = next((d for d in win.drives() if d[0] == win.MAIN_DRIVE), None)
                    if system and system[2]:
                        found |= {"disk": 100 * (1 - system[3] / system[2]), "free": system[3]}
                    self.past.append(found["cpu"])
                    self.now = found
                except Exception:
                    log.debug("Could not read the numbers", exc_info=True)
        finally:
            if gpu:
                try:
                    gpu.close()
                except Exception:
                    log.debug("The graphics card did not let go", exc_info=True)


class Player:
    """What Windows says is playing. Also only awake while the card can be seen."""

    def __init__(self) -> None:
        self.now: dict[str, Any] = {}
        self.fresh = _Post()
        self._wanted = 0.0
        self._thread: threading.Thread | None = None
        self._wishes: deque[str] = deque()
        self._wake = threading.Event()

    def want(self) -> None:
        self._wanted = time.monotonic()
        if not self._thread or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def do(self, what: str) -> None:
        self._wishes.append(what)
        self._wake.set()
        self.want()

    def _run(self) -> None:
        import asyncio

        try:
            asyncio.run(self._listen())
        except Exception:
            log.warning("Could not see what is playing", exc_info=True)
            time.sleep(20)  # not over and over again

    async def _listen(self) -> None:
        import asyncio

        if win.LINUX:
            await self._linux()
            return

        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Sessions

        manager = await Sessions.request_async()
        last: Any = None
        cover = QImage()
        while time.monotonic() - self._wanted < 5:
            session = manager.get_current_session()
            # The one that plays goes first. Another player may still be there, paused since this morning.
            for other in manager.get_sessions():
                info = other.get_playback_info()
                if info and int(info.playback_status) == 4:
                    if not (session and (mine := session.get_playback_info()) and int(mine.playback_status) == 4):
                        session = other
                    break
            if session is None:
                found: dict[str, Any] = {}
                last = None
            else:
                while self._wishes:
                    wish = self._wishes.popleft()
                    if wish == "play":
                        await session.try_toggle_play_pause_async()
                    elif wish == "next":
                        await session.try_skip_next_async()
                    elif wish == "back":
                        await session.try_skip_previous_async()
                facts = await session.try_get_media_properties_async()
                info, line = session.get_playback_info(), session.get_timeline_properties()
                song = (session.source_app_user_model_id, facts.title, facts.artist)
                if song != last or cover.isNull():
                    cover = await self._cover(facts.thumbnail)
                    last = song
                playing = bool(info) and int(info.playback_status) == 4
                spot = line.position.total_seconds() if line else 0.0
                since = line.last_updated_time.timestamp() if line else 0.0
                found = {"title": facts.title or "", "artist": facts.artist or "", "cover": cover, "playing": playing, "spot": spot, "since": since, "long": line.end_time.total_seconds() if line else 0.0}
            if found != self.now:
                self.now = found
                self.fresh.said.emit(None)
            for _ in range(10):  # a button should not have to wait
                await asyncio.sleep(0.1)
                if self._wake.is_set():
                    self._wake.clear()
                    break

    async def _linux(self) -> None:
        import asyncio

        from nebula_bar.players import players

        while time.monotonic() - self._wanted < 5:
            while self._wishes:
                players().do(self._wishes.popleft())
            now = players().now
            found = {k: now.get(k) for k in ("title", "artist", "cover", "playing", "long")} | {"spot": players().spot(), "since": time.time()} if now else {}
            if found.keys() != self.now.keys() or any(found[k] != self.now[k] for k in found if k not in ("spot", "since")):
                self.fresh.said.emit(None)
            self.now = found
            await asyncio.sleep(0.4)

    @staticmethod
    async def _cover(source: Any) -> QImage:
        from winrt.windows.storage.streams import Buffer, InputStreamOptions

        if source is None:
            return QImage()
        try:
            stream = await source.open_read_async()
            try:
                room = Buffer(stream.size)
                await stream.read_async(room, room.capacity, InputStreamOptions.READ_AHEAD)
                return QImage.fromData(bytes(room)).scaled(240, 240, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            finally:
                stream.close()
        except Exception:
            log.debug("No cover", exc_info=True)
            return QImage()


class Sound(QObject):
    """The bars that move with the music. Uses the same ears as the bar, and lets go of them when nobody looks."""

    BANDS = 34

    def __init__(self, draw: Callable[[], None]):
        super().__init__()
        self.bars = [0.0] * self.BANDS
        self._draw = draw
        self._then = 0.0
        self._token: Any = None
        self._service: Any = None

    def listen(self, on: bool) -> None:
        if on == bool(self._token):
            return
        try:
            if not on:
                self._token.detach()
                self._token = None
                self.bars = [0.0] * self.BANDS
                return
            from core.widgets.services.audio_visualizer.loopback import AudioVisualizerCaptureService
            from core.widgets.services.audio_visualizer.spectrum import SpectrumAnalyzer
            from core.widgets.yasb.audio_visualizer import _ReaderToken

            if self._service is None:
                self._service = AudioVisualizerCaptureService.instance("auto")
                self._shape = SpectrumAnalyzer(bands=self.BANDS, smoothness=0.6, auto_gain=True)
                self._shape.set_sample_rate(self._service.sample_rate)
                self._service.format_changed.connect(self._shape.set_sample_rate)
                self._service.frame_ready.connect(self._frame)
                self._service.audio_stopped.connect(self._still)
            self._token = _ReaderToken(self._service, 30, frozenset({"average"}))
            self._token.attach()
        except Exception:
            log.warning("No bars for the music", exc_info=True)
            self._token = None

    def _frame(self) -> None:
        now = time.monotonic()
        if self._token and now - self._then >= 0.03:
            self.bars = self._shape.map_bands(self._service.magnitudes("average"), min(0.2, now - self._then))
            self._then = now
            self._draw()

    def _still(self) -> None:
        self.bars = [0.0] * self.BANDS
        self._draw()


# ------------------------------------------------ the cards


def font(size: float, bold: bool = False, display: bool = False) -> QFont:
    made = QFont()
    made.setFamilies(["Nebula Display"] if display else ["Nebula UI", "Segoe Fluent Icons", "Segoe UI"])
    made.setPixelSize(max(1, round(size)))
    made.setBold(bold)
    return made


class Tile(QWidget):
    """One card. Drag it anywhere, right-click it for more. Everything on it is drawn for size 1 and then scaled."""

    room = (WIDE, 150)

    def __init__(self, desk: "Desk", item: dict[str, Any]):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnBottomHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setWindowTitle("NebulaMapper card")
        self.desk, self.item = desk, item
        self.size_ = SIZES.get(item.get("size", "m"), 1.0)
        self.setFixedSize(round(self.room[0] * self.size_), round(self.room[1] * self.size_))
        self.spots: list[tuple[QRectF, Callable[[], None]]] = []  # what can be clicked, filled while drawing
        self.over = QPointF(-1, -1)
        self.seen = False
        self._grab: QPoint | None = None
        self._from = QPoint()
        self._moved = False

    # ---- what each kind does

    def draw(self, paint: QPainter) -> None:
        raise NotImplementedError

    def tick(self) -> None:
        """Once a second while the card can be seen."""

    def looked_at(self, seen: bool) -> None:
        """The card came into view, or went out of it."""

    def more(self, menu: QMenu) -> None:
        """Things of its own for the right-click menu."""

    # ---- drawing

    def text(self, paint: QPainter, room: QRectF, words: str, size: float, color: str = TEXT, bold: bool = False, at: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft, display: bool = False) -> float:
        """One line, cut with dots when it is too long. Gives back how wide it is."""
        letters = font(size, bold, display)
        measure = QFontMetricsF(letters)
        words = measure.elidedText(words, Qt.TextElideMode.ElideRight, room.width())
        paint.setFont(letters)
        paint.setPen(QColor(color))
        paint.drawText(room, at | Qt.AlignmentFlag.AlignVCenter, words)
        return measure.horizontalAdvance(words)

    def spot(self, paint: QPainter, room: QRectF, sign: str, action: Callable[[], None], size: float = 16, filled: bool = False) -> None:
        """A round button."""
        over = room.contains(self.over)
        paint.setPen(Qt.PenStyle.NoPen)
        if filled:
            paint.setBrush(look.gradient(room.left(), room.top(), room.right(), room.bottom(), 255 if over else 215))
            paint.drawEllipse(room)
        elif over:
            paint.setBrush(QColor(255, 255, 255, 36))
            paint.drawEllipse(room)
        self.text(paint, room, sign, size, "#ffffff", at=Qt.AlignmentFlag.AlignHCenter)
        self.spots.append((room, action))

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, self.desk.solid, 16 * self.size_)
        paint = QPainter(self)
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        paint.scale(self.size_, self.size_)
        self.spots = []
        try:
            self.draw(paint)
        except Exception:
            log.warning("The %s card could not be drawn", self.item["kind"], exc_info=True)
        paint.end()

    # ---- place, mouse and menu

    def showEvent(self, a0: Any) -> None:
        super().showEvent(a0)
        win.put_on_desktop(int(self.winId()))

    def event(self, a0: Any) -> bool:
        if a0.type() == QEvent.Type.WindowActivate:  # a click makes Windows bring it to the front
            QTimer.singleShot(0, self._down)
        return super().event(a0)

    def _down(self) -> None:
        try:
            win.put_on_desktop(int(self.winId()))
        except RuntimeError:
            pass

    def mousePressEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.LeftButton:
            self._grab, self._from, self._moved = a0.globalPosition().toPoint(), self.pos(), False

    def mouseMoveEvent(self, a0: Any) -> None:
        if self._grab is not None and a0.buttons() & Qt.MouseButton.LeftButton:
            by = a0.globalPosition().toPoint() - self._grab
            if self._moved or by.manhattanLength() > 5:
                if self.desk.locked:
                    return
                self._moved = True
                self.move(self.desk.snap(self, self._from + by))
            return
        self.over = a0.position() / self.size_
        self.setCursor(Qt.CursorShape.PointingHandCursor if any(r.contains(self.over) for r, _ in self.spots) else Qt.CursorShape.ArrowCursor)
        self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        if a0.button() != Qt.MouseButton.LeftButton or self._grab is None:
            return
        self._grab = None
        if self._moved:
            self.desk.moved(self)
            return
        at = a0.position() / self.size_
        for room, action in self.spots:
            if room.contains(at):
                action()
                self.update()
                return

    def leaveEvent(self, a0: Any) -> None:
        self.over = QPointF(-1, -1)
        self.update()

    def contextMenuEvent(self, a0: Any) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(style())
        self.more(menu)
        if menu.actions():
            menu.addSeparator()
        for name, size in (("Small", "s"), ("Normal", "m"), ("Big", "l")):
            one = menu.addAction(name)
            one.setCheckable(True)  # type: ignore[union-attr]
            one.setChecked(self.item.get("size", "m") == size)  # type: ignore[union-attr]
            one.triggered.connect(lambda _=False, size=size: change(self.item["id"], size=size))  # type: ignore[union-attr]
        menu.addSeparator()
        for name, action in (
            ("Let them move" if self.desk.locked else "Keep them where they are", lambda: set_all(locked=not self.desk.locked)),
            ("Line them all up", tidy),
            ("All desktop cards...", lambda: self.desk.open("settings widgets")),
            ("Take this one away", lambda: drop(one=self.item["id"])),
        ):
            menu.addAction(name).triggered.connect(lambda _=False, action=action: action())  # type: ignore[union-attr]
        menu.exec(a0.globalPos())


class Clock(Tile):
    room = (WIDE, 150)

    def tick(self) -> None:
        self.update()

    def draw(self, paint: QPainter) -> None:
        from nebula_apps import choices

        now, today = QTime.currentTime(), QDate.currentDate()
        if self.desk.beat % 30 == 0 or not hasattr(self, "_24"):
            self._24 = choices.clock24()
        words = now.toString("HH:mm" if self._24 else "h:mm AP").split(" ")
        letters = font(70, display=True)
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.WindingFill)
        paint.translate(10, 0)
        path.addText(0, 0, letters, words[0])
        box = path.boundingRect()
        half = QFontMetricsF(font(17, True)).horizontalAdvance(words[1]) + 9 if len(words) > 1 else 0
        paint.save()
        paint.translate((320 - box.width() - half) / 2 - box.left(), 84)
        paint.fillPath(path, look.gradient(box.left(), 0, box.right(), 0))
        paint.fillPath(path, QColor(255, 255, 255, 120))
        paint.restore()
        if half:
            self.text(paint, QRectF((320 + box.width() - half) / 2 + 8, 62, 60, 24), words[1], 17, bold=True)
        self.text(paint, QRectF(16, 98, 288, 24), QLocale.system().toString(today, QLocale.FormatType.LongFormat), 15, SOFT, at=Qt.AlignmentFlag.AlignHCenter)
        # The minute fills up along the bottom
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(255, 255, 255, 26))
        paint.drawRoundedRect(QRectF(40, 129, 240, 4), 2, 2)
        paint.setBrush(look.gradient(40, 0, 280, 0))
        paint.drawRoundedRect(QRectF(40, 129, max(4.0, 240 * (now.second() + 1) / 60), 4), 2, 2)


class Weather(Tile):
    room = (WIDE, 190)

    def __init__(self, desk: "Desk", item: dict[str, Any]):
        super().__init__(desk, item)
        self.place, self.data = "", {}
        self._stamp: Any = None
        self._asked = 0.0
        self._fetch: Any = None
        self._own = 0.0  # when we got newer weather than the bar has
        self._signs: dict[str, QPixmap] = {}
        self._load()

    def tick(self) -> None:
        if self.desk.beat % 20 == 0:
            self._load()
            self.update()

    def _load(self) -> None:
        """The bar already gets the weather and keeps it, so usually nobody has to ask for it again."""
        path = win.weather_file()
        try:
            stamp = os.stat(path).st_mtime_ns
            if stamp != self._stamp:
                with open(path, encoding="utf-8") as file:
                    every = [v for v in json.load(file).values() if isinstance(v, dict) and v.get("latitude") is not None]
                self._stamp = stamp
                self._where = max(every, key=lambda v: v.get("last_updated_ms") or 0) if every else None
                if self._where:
                    self.place = str(self._where.get("name") or "")
                    fetched = (self._where.get("last_updated_ms") or 0) / 1000
                    if self._where.get("cached_data") and fetched > self._own:
                        self.data, self._own = self._where["cached_data"], fetched
            where = self._where
        except (OSError, ValueError):
            return
        if where and time.time() - self._own > 5400 and time.time() - self._asked > 900:
            self._asked = time.time()
            self._ask(where)

    def _ask(self, where: dict[str, Any]) -> None:
        """The weather is switched off on the bar, so nobody else gets it."""
        try:
            from core.widgets.services.open_meteo.api import OpenMeteoDataFetcher

            from nebula_apps import choices

            self._fetch = OpenMeteoDataFetcher(self, where["latitude"], where["longitude"], 900_000, "metric" if choices.metric() else "imperial")
            self._fetch.finished.connect(self._got)
            self._fetch.make_request()
        except Exception:
            log.warning("No new weather", exc_info=True)

    def _got(self, data: dict[str, Any]) -> None:
        if data.get("current"):
            self.data, self._own = data, time.time()
            self.update()

    def _sign(self, code: int, day: bool, size: int) -> tuple[QPixmap, str]:
        from core.widgets.services.open_meteo.icons import get_weather_icon
        from PyQt6.QtSvg import QSvgRenderer

        svg, name, words = get_weather_icon(code, day)
        key = f"{name}{size}"
        if key not in self._signs:
            scale = 2 * self.size_
            picture = QPixmap(round(size * scale), round(size * scale))
            picture.fill(Qt.GlobalColor.transparent)
            paint = QPainter(picture)
            QSvgRenderer(svg.encode()).render(paint)
            paint.end()
            self._signs[key] = picture
        return self._signs[key], words

    def draw(self, paint: QPainter) -> None:
        now, days = self.data.get("current") or {}, self.data.get("daily") or {}
        if not now:
            self.text(paint, QRectF(14, 60, 312, 30), "No city yet" if not self.place else "Waiting for the weather", 18, bold=True, at=Qt.AlignmentFlag.AlignHCenter)
            self.text(paint, QRectF(14, 90, 312, 24), "Click the weather on the bar to pick one." if not self.place else self.place, 13, SOFT, at=Qt.AlignmentFlag.AlignHCenter)
            return
        sign, words = self._sign(int(now.get("weather_code") or 0), bool(now.get("is_day", 1)), 64)
        paint.drawPixmap(QRectF(16, 12, 64, 64), sign, QRectF(sign.rect()))
        self.spots.append((QRectF(0, 0, WIDE, 190), lambda: self.desk.open("weather")))
        self.text(paint, QRectF(88, 12, 104, 62), f"{now.get('temperature_2m', 0):.0f}°", 46, display=True)
        self.text(paint, QRectF(186, 16, 138, 22), self.place, 15, bold=True, at=Qt.AlignmentFlag.AlignRight)
        self.text(paint, QRectF(186, 38, 138, 18), words, 12, SOFT, at=Qt.AlignmentFlag.AlignRight)
        feels = now.get("apparent_temperature")
        if feels is not None:
            self.text(paint, QRectF(186, 55, 138, 18), f"Feels like {feels:.0f}°", 12, SOFT, at=Qt.AlignmentFlag.AlignRight)
        names, codes, high, low, wet = (days.get(k) or [] for k in ("time", "weather_code", "temperature_2m_max", "temperature_2m_min", "precipitation_probability_max"))
        today = QDate.currentDate()
        columns = [i for i, day in enumerate(names) if QDate.fromString(str(day), Qt.DateFormat.ISODate) >= today and i < min(len(codes), len(high), len(low))][:5]
        paint.setPen(QPen(QColor(255, 255, 255, 26), 1))
        paint.drawLine(QPointF(18, 84), QPointF(322, 84))
        wide = 308 / 5
        for place, i in enumerate(columns):
            left, day = 16 + place * wide, QDate.fromString(str(names[i]), Qt.DateFormat.ISODate)
            title = "Today" if day == today else QLocale.system().dayName(day.dayOfWeek(), QLocale.FormatType.ShortFormat)
            self.text(paint, QRectF(left, 90, wide, 18), title, 12, SOFT, at=Qt.AlignmentFlag.AlignHCenter)
            small, _ = self._sign(int(codes[i] or 0), True, 32)
            paint.drawPixmap(QRectF(left + (wide - 32) / 2, 109, 32, 32), small, QRectF(small.rect()))
            self.text(paint, QRectF(left, 141, wide, 18), f"{high[i] or 0:.0f}°  {low[i] or 0:.0f}°", 12, at=Qt.AlignmentFlag.AlignHCenter)
            rain = wet[i] if i < len(wet) and wet[i] else 0
            if rain >= 20:
                self.text(paint, QRectF(left, 158, wide, 16), f"{rain:.0f}% {'snow' if codes[i] in (71, 73, 75, 77, 85, 86) else 'rain'}", 10, "#7cc8ff", at=Qt.AlignmentFlag.AlignHCenter)


class Music(Tile):
    room = (WIDE, 150)

    def __init__(self, desk: "Desk", item: dict[str, Any]):
        super().__init__(desk, item)
        self.sound = Sound(self.update)
        desk.player.fresh.said.connect(self.update)

    def looked_at(self, seen: bool) -> None:
        self.sound.listen(seen)

    def tick(self) -> None:
        self.desk.player.want()
        if self.desk.player.now.get("playing"):
            self.update()

    def closeEvent(self, a0: Any) -> None:
        self.sound.listen(False)
        super().closeEvent(a0)

    def draw(self, paint: QPainter) -> None:
        song = self.desk.player.now
        # The bars stand behind the words and buttons, from the bottom up
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(look.gradient(0, 0, 340, 0, 105))
        wide = 182 / len(self.sound.bars)
        for i, value in enumerate(self.sound.bars):
            high = max(0.0, min(1.0, value)) * 92
            if high > 1:
                paint.drawRoundedRect(QRectF(144 + i * wide + 0.8, 142 - high, wide - 1.6, high), 1.8, 1.8)
        cover = song.get("cover")
        room = QRectF(16, 16, 118, 118)
        shape = QPainterPath()
        shape.addRoundedRect(room, 12, 12)
        if song and isinstance(cover, QImage) and not cover.isNull():
            paint.save()
            paint.setClipPath(shape)
            side = min(cover.width(), cover.height())
            paint.drawImage(room, cover, QRectF((cover.width() - side) / 2, (cover.height() - side) / 2, side, side))
            paint.restore()
        else:
            paint.fillPath(shape, look.gradient(16, 16, 134, 134, 150))
            self.text(paint, room, "\ue8d6", 44, "#ffffff", at=Qt.AlignmentFlag.AlignHCenter)
        if not song:
            self.text(paint, QRectF(150, 44, 174, 26), "Nothing is playing", 17, bold=True)
            self.text(paint, QRectF(150, 70, 174, 22), "Start a song and it shows up here.", 12, SOFT)
            return
        self.text(paint, QRectF(150, 18, 174, 24), song["title"] or "No title", 17, bold=True)
        self.text(paint, QRectF(150, 41, 174, 20), song["artist"], 13, SOFT)
        long, spot = song["long"], song["spot"]
        if song["playing"] and song["since"] > 0:
            spot += time.time() - song["since"]
        if long > 1:
            spot = min(long, max(0.0, spot))
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor(255, 255, 255, 40))
            paint.drawRoundedRect(QRectF(150, 72, 174, 4), 2, 2)
            paint.setBrush(QColor(look.colors[0]))
            paint.drawRoundedRect(QRectF(150, 72, max(4.0, 174 * spot / long), 4), 2, 2)
            self.text(paint, QRectF(150, 78, 100, 16), _minutes(spot), 10, SOFT)
            self.text(paint, QRectF(224, 78, 100, 16), _minutes(long), 10, SOFT, at=Qt.AlignmentFlag.AlignRight)
        do = self.desk.player.do
        self.spot(paint, QRectF(172, 98, 34, 34), "\ue892", lambda: do("back"))
        self.spot(paint, QRectF(218, 96, 38, 38), "\ue769" if song["playing"] else "\ue768", lambda: do("play"), 17, True)
        self.spot(paint, QRectF(268, 98, 34, 34), "\ue893", lambda: do("next"))


def _minutes(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 3600}:{whole // 60 % 60:02d}:{whole % 60:02d}" if whole >= 3600 else f"{whole // 60}:{whole % 60:02d}"


def _speed(number: float) -> str:
    number = max(0.0, number) / 1024
    return f"{number:.0f} KB/s" if number < 1000 else f"{number / 1024:.1f} MB/s"


class Pc(Tile):
    room = (WIDE, 160)

    def tick(self) -> None:
        self.desk.numbers.want()
        if self.desk.beat % 2 == 0:
            self.update()

    def draw(self, paint: QPainter) -> None:
        now = self.desk.numbers.now
        rings = [("Processor", now.get("cpu"), ""), ("Graphics", now.get("gpu"), self._heat(now.get("heat"))), ("Memory", now.get("memory"), f"{now['used'] / 1024**3:.1f} GB" if "used" in now else ""), ("Drive", now.get("disk"), f"{now['free'] / 1024**3:.0f} GB free" if "free" in now else "")]
        rings = [r for r in rings if r[1] is not None or not now]
        wide = 324 / max(1, len(rings))
        for i, (name, value, more) in enumerate(rings):
            middle, side = 8 + wide * (i + 0.5), 66
            room = QRectF(middle - side / 2, 16, side, side)
            pen = QPen(QColor(255, 255, 255, 28), 7)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            paint.setBrush(Qt.BrushStyle.NoBrush)
            paint.setPen(pen)
            paint.drawArc(room, 0, 5760)
            share = min(100.0, max(0.0, float(value or 0)))
            if share > 0.5:
                pen.setBrush(QColor("#ff5b78") if share >= 92 else look.gradient(room.left(), room.top(), room.right(), room.bottom()))
                paint.setPen(pen)
                paint.drawArc(room, 1440, -round(57.6 * share))
            self.text(paint, room, f"{share:.0f}%" if value is not None else "...", 16, bold=True, at=Qt.AlignmentFlag.AlignHCenter)
            self.text(paint, QRectF(middle - wide / 2, 90, wide, 18), name, 12, at=Qt.AlignmentFlag.AlignHCenter)
            self.text(paint, QRectF(middle - wide / 2, 106, wide, 16), more, 11, SOFT, at=Qt.AlignmentFlag.AlignHCenter)
        if now:
            self.text(paint, QRectF(24, 130, 160, 18), "\ue74b  " + _speed(now["down"]), 12, SOFT)
            self.text(paint, QRectF(156, 130, 160, 18), "\ue74a  " + _speed(now["up"]), 12, SOFT, at=Qt.AlignmentFlag.AlignRight)
        self.spots.append((QRectF(0, 0, 340, 126), lambda: self.desk.open("tasks")))

    def _heat(self, degrees: Any) -> str:
        if not degrees:
            return ""
        if self.desk.beat % 30 == 0 or not hasattr(self, "_metric"):
            from nebula_apps import choices

            self._metric = choices.metric()
        return f"{degrees:.0f}°C" if self._metric else f"{degrees * 9 / 5 + 32:.0f}°F"


class Calendar(Tile):
    room = (WIDE, 278)

    def __init__(self, desk: "Desk", item: dict[str, Any]):
        super().__init__(desk, item)
        self.month = QDate.currentDate()
        self._today = QDate.currentDate()
        self._marks: set[str] = set()
        self._read()

    def _read(self) -> None:
        from datetime import datetime

        from nebula_apps import extras

        self._marks = {datetime.fromtimestamp(r["when"]).strftime("%Y-%m-%d") for r in extras.reminders()}
        self._marks |= {str(i.get("day")) for i in read()["items"] if i["kind"] == "countdown"}

    def tick(self) -> None:
        if QDate.currentDate() != self._today:  # midnight
            self._today = self.month = QDate.currentDate()
            self.update()
        elif self.desk.beat % 30 == 0:
            before = self._marks
            self._read()
            if before != self._marks:
                self.update()

    def _turn(self, by: int) -> None:
        self.month = self.month.addMonths(by) if by else self._today

    def draw(self, paint: QPainter) -> None:
        locale = QLocale.system()
        name = locale.standaloneMonthName(self.month.month(), QLocale.FormatType.LongFormat)
        self.text(paint, QRectF(20, 12, 180, 30), f"{name[:1].upper()}{name[1:]} {self.month.year()}", 16, bold=True)
        self.spots.append((QRectF(20, 12, 180, 30), lambda: self._turn(0)))
        self.spot(paint, QRectF(262, 13, 28, 28), "\ue76b", lambda: self._turn(-1), 12)
        self.spot(paint, QRectF(294, 13, 28, 28), "\ue76c", lambda: self._turn(1), 12)
        start = locale.firstDayOfWeek().value
        cell = 304 / 7
        for i in range(7):
            self.text(paint, QRectF(18 + i * cell, 46, cell, 20), locale.standaloneDayName((start - 1 + i) % 7 + 1, QLocale.FormatType.ShortFormat)[:3], 11, SOFT, at=Qt.AlignmentFlag.AlignHCenter)
        first = QDate(self.month.year(), self.month.month(), 1)
        day = first.addDays(-((first.dayOfWeek() - start) % 7))
        for i in range(42):
            if i % 7 == 0 and i >= 28 and day.month() != self.month.month():
                break
            room = QRectF(18 + i % 7 * cell, 68 + i // 7 * 33, cell, 33)
            here = day.month() == self.month.month()
            if day == self._today:
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(look.gradient(room.left(), room.top(), room.right(), room.bottom()))
                paint.drawEllipse(room.center(), 14, 14)
            self.text(paint, room, str(day.day()), 13, "#ffffff" if day == self._today else TEXT if here else "#5d6886", bold=day == self._today, at=Qt.AlignmentFlag.AlignHCenter)
            if here and day.toString(Qt.DateFormat.ISODate) in self._marks:
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(QColor("#ffffff" if day == self._today else look.colors[2]))
                paint.drawEllipse(QPointF(room.center().x(), room.bottom() - 5), 2, 2)
            day = day.addDays(1)


class Todo(Tile):
    room = (WIDE, 270)
    LINES = 6

    def __init__(self, desk: "Desk", item: dict[str, Any]):
        super().__init__(desk, item)
        self.tasks: list[dict[str, Any]] = []
        self._stamp: Any = None
        self.line = QLineEdit(self)
        self.line.setPlaceholderText("Add something")
        self.line.setMaxLength(100)
        self.line.setStyleSheet(style() + f"QLineEdit {{ font-size: {round(13 * self.size_)}px; padding: 4px 10px; }}")
        self.line.setGeometry(QRectF(14 * self.size_, 224 * self.size_, 312 * self.size_, 34 * self.size_).toRect())
        self.line.returnPressed.connect(self._add)
        self._load()

    @staticmethod
    def path() -> str:
        return os.path.join(config_dir(), "todo.json")

    def _load(self) -> bool:
        try:
            facts = os.stat(self.path())
            stamp = (facts.st_mtime_ns, facts.st_size)
        except OSError:
            stamp = None
        if stamp == self._stamp:
            return False
        self._stamp = stamp
        self.tasks = [t for t in read_json(self.path(), []) if isinstance(t, dict) and t.get("title")]
        return True

    def tick(self) -> None:
        if self._load():
            self.update()

    def _save(self, change: Callable[[list[dict[str, Any]]], None]) -> None:
        """Reads the list again first, because the bar may have changed it."""
        tasks = read_json(self.path(), [])
        change(tasks)
        write_json(self.path(), tasks)
        self._load()
        self.update()

    def _add(self) -> None:
        from datetime import datetime

        title = self.line.text().strip()
        if title:
            # The way the to-do list on the bar writes them
            self._save(lambda tasks: tasks.insert(0, {"id": int(time.time() * 1000), "title": title, "description": "", "category": "default", "created_at": datetime.now().isoformat(), "completed": False, "order": max((int(t.get("order") or 0) for t in tasks), default=-1) + 1}))
        self.line.clear()

    def _tick_off(self, one: Any) -> None:
        def mark(tasks: list[dict[str, Any]]) -> None:
            for task in tasks:
                if task.get("id") == one:
                    task["completed"] = True

        self._save(mark)

    def draw(self, paint: QPainter) -> None:
        from nebula_apps import todos

        left = todos.order([t for t in self.tasks if not t.get("completed")])
        self.spots.append((QRectF(0, 0, WIDE, 40), lambda: self.desk.open("todo")))
        self.text(paint, QRectF(20, 12, 180, 28), "To do", 16, bold=True)
        self.text(paint, QRectF(230, 12, 90, 28), str(len(left)) if left else "", 14, look.colors[0], True, Qt.AlignmentFlag.AlignRight)
        if not left:
            self.text(paint, QRectF(20, 100, 300, 24), "All done", 16, SOFT, at=Qt.AlignmentFlag.AlignHCenter)
        for i, task in enumerate(left[: self.LINES]):
            row = QRectF(14, 44 + i * 29, 312, 28)
            over = row.contains(self.over)
            circle = QRectF(row.left() + 6, row.top() + 6, 16, 16)
            paint.setPen(QPen(QColor(look.colors[0]), 1.6))
            paint.setBrush(QColor(255, 255, 255, 36) if over else Qt.BrushStyle.NoBrush)
            paint.drawEllipse(circle)
            if over:
                self.text(paint, circle, "\ue73e", 9, "#ffffff", at=Qt.AlignmentFlag.AlignHCenter)
            day, late = todos.day_words(str(task.get("due") or ""))
            room = min(96.0, self.text(paint, QRectF(row.right() - 96, row.top(), 90, row.height()), day, 11, "#ff7a8a" if late else SOFT, at=Qt.AlignmentFlag.AlignRight) + 12) if day else 6
            self.text(paint, QRectF(row.left() + 32, row.top(), row.width() - 32 - room, row.height()), str(task["title"]), 13, bold=bool(task.get("star")))
            self.spots.append((row, lambda one=task.get("id"): self._tick_off(one)))
        if len(left) > self.LINES:
            paint.fillRect(QRectF(14, 215, 312, 1), QColor(255, 255, 255, 18))


class Paper(Tile):
    room = (WIDE, 200)

    def __init__(self, desk: "Desk", item: dict[str, Any]):
        super().__init__(desk, item)
        self.words = QPlainTextEdit(self)
        self.words.setPlaceholderText("Write something down")
        self.words.setPlainText(str(item.get("text", "")))
        self.words.setStyleSheet(style() + f"QPlainTextEdit {{ background: transparent; border: none; font-size: {round(15 * self.size_)}px; padding: 0; }}")
        self.words.setGeometry(QRectF(14 * self.size_, 26 * self.size_, 314 * self.size_, 162 * self.size_).toRect())
        self.words.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self._wait = QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.setInterval(700)
        self._wait.timeout.connect(self._keep)
        self.words.textChanged.connect(self._wait.start)

    def _keep(self) -> None:
        self._wait.stop()
        self.item["text"] = self.words.toPlainText()[:20000]
        self.desk.quietly(lambda: change(self.item["id"], text=self.item["text"]))

    def closeEvent(self, a0: Any) -> None:
        if self._wait.isActive():
            self._keep()
        super().closeEvent(a0)

    def more(self, menu: QMenu) -> None:
        menu.addAction("Another note").triggered.connect(lambda: add("note"))  # type: ignore[union-attr]
        menu.addAction("Copy the text").triggered.connect(lambda: QApplication.clipboard().setText(self.words.toPlainText()))  # type: ignore[union-attr]

    def draw(self, paint: QPainter) -> None:
        # The strip on top is what you drag it by
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(look.gradient(0, 0, 340, 0, 130))
        paint.drawRoundedRect(QRectF(140, 10, 60, 5), 2.5, 2.5)


class Countdown(Tile):
    room = (WIDE, 140)

    def tick(self) -> None:
        if self.desk.beat % 30 == 0:
            self.update()

    def draw(self, paint: QPainter) -> None:
        day = QDate.fromString(str(self.item.get("day", "")), Qt.DateFormat.ISODate)
        left = QDate.currentDate().daysTo(day) if day.isValid() else 0
        words = "Today!" if left == 0 else str(abs(left))
        letters = font(46 if left == 0 else 62, display=True)
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.WindingFill)
        path.addText(0, 0, letters, words)
        box = path.boundingRect()
        paint.save()
        fit = min(1.0, 200 / max(1.0, box.width()))
        paint.translate(170, 70)
        paint.scale(fit, fit)
        paint.translate(-box.center().x(), 0)
        paint.fillPath(path, look.gradient(box.left(), 0, box.right(), 0))
        paint.fillPath(path, QColor(255, 255, 255, 110))
        paint.restore()
        unit = "" if left == 0 else ("day" if abs(left) == 1 else "days") + (" until" if left > 0 else " since")
        self.text(paint, QRectF(16, 79, 308, 20), unit, 13, SOFT, at=Qt.AlignmentFlag.AlignHCenter)
        self.text(paint, QRectF(16, 99, 308, 26), str(self.item.get("name") or "Something nice"), 17, bold=True, at=Qt.AlignmentFlag.AlignHCenter)

    def more(self, menu: QMenu) -> None:
        menu.addAction("Another countdown").triggered.connect(lambda: add("countdown"))  # type: ignore[union-attr]
        menu.addAction("Change the day...").triggered.connect(lambda: self.desk.open("settings widgets"))  # type: ignore[union-attr]


class Picture(Tile):
    room = (WIDE, 226)

    def __init__(self, desk: "Desk", item: dict[str, Any]):
        super().__init__(desk, item)
        self.shown = QPixmap()
        self.path = ""
        self._since = 0.0
        self._post = _Post()
        self._post.said.connect(self._got)
        self.next()

    def next(self) -> None:
        self._since = time.monotonic()
        folder, now, size = self.folder(), self.path, self.size() * 2

        def find() -> None:
            from nebula_apps.pictures import is_picture

            with os.scandir(folder) as inside:
                every = [e.path for e in inside if is_picture(e.name) and e.is_file() and e.path != now]
            if not every:
                return
            path = random.choice(every)
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            whole = reader.size()
            if whole.isValid():  # large photos are made small while they are read
                reader.setScaledSize(whole.scaled(size, Qt.AspectRatioMode.KeepAspectRatioByExpanding).boundedTo(whole))
            image = reader.read()
            if not image.isNull():
                self._post.said.emit((path, image))

        win.in_background(find)

    def folder(self) -> str:
        from nebula_apps import extras

        return str(self.item.get("folder") or extras.slides_folder())

    def _got(self, found: Any) -> None:
        self.path, self.shown = found[0], QPixmap.fromImage(found[1])
        self.update()

    def tick(self) -> None:
        if time.monotonic() - self._since > 60:
            self.next()

    def draw(self, paint: QPainter) -> None:
        room = QRectF(5, 5, 330, 216)
        if self.shown.isNull():
            self.text(paint, room, "No pictures in that folder", 14, SOFT, at=Qt.AlignmentFlag.AlignHCenter)
            return
        shape = QPainterPath()
        shape.addRoundedRect(room, 12, 12)
        paint.setClipPath(shape)
        fit = max(room.width() / self.shown.width(), room.height() / self.shown.height())
        wide, high = room.width() / fit, room.height() / fit
        paint.drawPixmap(room, self.shown, QRectF((self.shown.width() - wide) / 2, (self.shown.height() - high) / 2, wide, high))
        if self.rect().contains(self.mapFromGlobal(self.cursor().pos())) and self.over.x() >= 0:
            self.spot(paint, QRectF(294, 180, 34, 34), "\ue76c", self.next, 14, True)
        self.spots.append((room, lambda: self.desk.open("pictures " + self.path)))

    def more(self, menu: QMenu) -> None:
        menu.addAction("Next picture").triggered.connect(lambda: self.next())  # type: ignore[union-attr]
        menu.addAction("Make it my wallpaper").triggered.connect(lambda: self.path and win.set_wallpaper(self.path))  # type: ignore[union-attr]


TILES: dict[str, type[Tile]] = {"clock": Clock, "weather": Weather, "music": Music, "pc": Pc, "calendar": Calendar, "todo": Todo, "note": Paper, "countdown": Countdown, "picture": Picture}

from nebula_apps import widgets_more  # noqa: E402  they need what is above

KINDS |= widgets_more.KINDS
TILES |= widgets_more.TILES


# ------------------------------------------------ all of them together


class Desk(QObject):
    """Looks after the cards: which there are, where they lie, and which of them can be seen."""

    def __init__(self, open_: Callable[[str], None]):
        super().__init__()
        self.open = open_
        self.numbers, self.player = Numbers(), Player()
        self.tiles: dict[str, Tile] = {}
        self.locked, self.solid = False, 0.55
        self.beat = 0
        self._stamp: Any = None
        self._screens: Any = None
        self._colors = look.colors
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self.refresh()

    def _now(self) -> Any:
        try:
            facts = os.stat(art("widgets.json"))
            return facts.st_mtime_ns, facts.st_size, facts.st_ino
        except OSError:
            return None

    def quietly(self, work: Callable[[], None]) -> None:
        """For what a card changes about itself, so that it is not made again."""
        work()
        self._stamp = self._now()

    def _tick(self) -> None:
        self.beat += 1
        screens = [(s.name(), s.availableGeometry()) for s in QApplication.screens()]
        if self._now() != self._stamp or screens != self._screens:
            self.refresh()
        if look.colors != self._colors:
            self._colors = look.colors
            self.restyle()
        for one, tile in list(self.tiles.items()):
            hwnd = int(tile.winId())
            if self.beat % 3 == 0 and not win.on_desktop(hwnd):
                self._again(one)  # Explorer started again
                continue
            seen = win.is_seen(hwnd)
            if seen != tile.seen:
                tile.seen = seen
                tile.looked_at(seen)
                if seen:
                    tile.update()
            if seen:
                try:
                    tile.tick()
                except Exception:
                    log.warning("The %s card did not work", tile.item["kind"], exc_info=True)

    def _again(self, one: str) -> None:
        tile = self.tiles[one]
        if win.is_window(int(tile.winId())):
            win.put_on_desktop(int(tile.winId()))
            return
        item, spot = tile.item, tile.pos()
        self._take(one)
        self._put(item, spot)

    def refresh(self) -> None:
        data = read()
        self._stamp = self._now()
        self._screens = [(s.name(), s.availableGeometry()) for s in QApplication.screens()]
        self.locked = data["locked"]
        solid = data["solid"]
        self.solid = min(1.0, max(0.1, float(solid))) if isinstance(solid, (int, float)) else 0.55
        wanted = {i["id"]: i for i in data["items"]} if data["on"] else {}
        for one, tile in list(self.tiles.items()):
            same = wanted.get(one)
            # A new text in a note, or a new place, is no reason to make the card again
            if same is None or any(same.get(k) != tile.item.get(k) for k in ("kind", "size", "folder", "text")):
                self._take(one)
            else:
                tile.item = same
        for one, item in wanted.items():
            if one not in self.tiles:
                self._put(item, None)
        placed = [t for t in self.tiles.values() if "x" in t.item]
        for tile in placed:
            tile.move(self._inside(tile, self._at(tile)))
        taken = [t.geometry() for t in placed]
        for tile in self.tiles.values():
            if "x" not in tile.item:
                tile.move(self._free(tile, taken))
                taken.append(tile.geometry())
            tile.update()

    def _put(self, item: dict[str, Any], spot: QPoint | None) -> None:
        try:
            tile = TILES[item["kind"]](self, item)
        except Exception:
            log.warning("The %s card could not be made", item["kind"], exc_info=True)
            return
        self.tiles[item["id"]] = tile
        if spot is not None:
            tile.move(spot)
        # Shown a moment later, when all of them have their place
        QTimer.singleShot(0, lambda: self._show(item["id"]))

    def _show(self, one: str) -> None:
        if one in self.tiles:
            self.tiles[one].show()

    def _take(self, one: str) -> None:
        tile = self.tiles.pop(one)
        tile.looked_at(False)
        tile.close()
        tile.deleteLater()

    def restyle(self) -> None:
        for tile in self.tiles.values():
            tile.update()

    def close(self) -> None:
        self._timer.stop()
        for one in list(self.tiles):
            self._take(one)

    # ---- places

    def _room(self, name: Any = None) -> QRect:
        screens = QApplication.screens()
        screen = next((s for s in screens if s.name() == name), None) or QApplication.primaryScreen()
        return screen.availableGeometry() if screen else QRect(0, 0, 1920, 1040)

    def _at(self, tile: Tile) -> QPoint:
        try:
            return self._room(tile.item.get("screen")).topLeft() + QPoint(int(tile.item["x"]), int(tile.item["y"]))
        except (TypeError, ValueError):
            return self._room().topLeft()

    def _inside(self, tile: Tile, spot: QPoint) -> QPoint:
        room = self._room(tile.item.get("screen"))
        return QPoint(max(room.left(), min(spot.x(), room.right() + 1 - tile.width())), max(room.top(), min(spot.y(), room.bottom() + 1 - tile.height())))

    def _free(self, tile: Tile, taken: list[QRect]) -> QPoint:
        """From the top right corner down, then the next column. The icons are usually on the left."""
        room = self._room().adjusted(EDGE, EDGE, -EDGE, -EDGE)
        right = room.right() + 1
        while right - tile.width() >= room.left():
            top, column = room.top(), right
            while top + tile.height() <= room.bottom() + 1:
                here = QRect(right - tile.width(), top, tile.width(), tile.height())
                hit = next((t for t in taken if t.adjusted(-GAP + 1, -GAP + 1, GAP - 1, GAP - 1).intersects(here)), None)
                if hit is None:
                    return here.topLeft()
                column = min(column, hit.left())
                top = hit.bottom() + 1 + GAP
            right = min(column - GAP, right - 40)
        return room.topLeft() + QPoint(20 * (len(taken) % 10), 20 * (len(taken) % 10))

    def snap(self, tile: Tile, spot: QPoint) -> QPoint:
        """Pulls a card to the edges of the screen and in line with the others."""
        screen = QApplication.screenAt(spot + QPoint(tile.width() // 2, tile.height() // 2)) or tile.screen()
        room = screen.availableGeometry() if screen else self._room()
        others = [t.geometry() for t in self.tiles.values() if t is not tile]
        x = [room.left() + EDGE, room.right() + 1 - EDGE - tile.width()]
        y = [room.top() + EDGE, room.bottom() + 1 - EDGE - tile.height()]
        for other in others:
            x += [other.left(), other.right() + 1 - tile.width(), other.right() + 1 + GAP, other.left() - GAP - tile.width()]
            y += [other.top(), other.bottom() + 1 - tile.height(), other.bottom() + 1 + GAP, other.top() - GAP - tile.height()]

        def near(now: int, lines: list[int]) -> int:
            best = min(lines, key=lambda line: abs(line - now))
            return best if abs(best - now) <= PULL else now

        return QPoint(near(spot.x(), x), near(spot.y(), y))

    def moved(self, tile: Tile) -> None:
        screen = QApplication.screenAt(tile.geometry().center()) or QApplication.primaryScreen()
        room = screen.availableGeometry() if screen else QRect()
        spot = tile.pos() - room.topLeft()
        tile.item |= {"x": spot.x(), "y": spot.y(), "screen": screen.name() if screen else ""}
        # The others keep their places too, or they would all shift when one is moved away
        data = read()
        for item in data["items"]:
            other = self.tiles.get(item["id"])
            if other and other is not tile and "x" not in item:
                home = other.screen()
                corner = home.availableGeometry().topLeft() if home else QPoint()
                other.item |= {"x": other.x() - corner.x(), "y": other.y() - corner.y(), "screen": home.name() if home else ""}
            if other:
                item.update({k: other.item[k] for k in ("x", "y", "screen") if k in other.item})
        self.quietly(lambda: write(data))
        tile.move(self._inside(tile, tile.pos()))
