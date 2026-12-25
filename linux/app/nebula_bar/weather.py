"""The weather from open-meteo.com, kept so that the bar has it at once after a start."""

import logging
import time
from typing import Any

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from core.widgets.services.open_meteo.api import GeocodingFetcher, OpenMeteoDataFetcher
from core.widgets.services.open_meteo.icons import get_weather_icon
from nebula_apps import choices
from nebula_apps.look import art, read_json, write_json

log = logging.getLogger("nebula")


class Weather(QObject):
    changed = pyqtSignal()
    found = pyqtSignal(list)

    def __init__(self) -> None:
        super().__init__()
        self._file = art("weather.json")
        self.where: dict[str, Any] = read_json(self._file, {}).get("weather") or {}
        self.data: dict[str, Any] = self.where.get("cached_data") or {}
        self.metric = choices.metric()
        if self.data and (self.data.get("current_units") or {}).get("temperature_2m") != ("°C" if self.metric else "°F"):
            self.data = {}
        self._ask: Any = None
        self._finder = GeocodingFetcher(self)
        self._finder.results_ready.connect(self.found.emit)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._maybe)
        self.timer.start(60_000)
        QTimer.singleShot(1200, self._maybe)

    @property
    def place(self) -> str:
        return str(self.where.get("name") or "")

    def now(self) -> dict[str, Any]:
        return self.data.get("current") or {}

    def kind(self) -> str:
        return get_weather_icon(int(self.now().get("weather_code") or 0), bool(self.now().get("is_day", 1)))[1]

    def _maybe(self) -> None:
        metric = choices.metric()
        old = time.time() - (self.where.get("last_updated_ms") or 0) / 1000 > 1800
        if self.where.get("latitude") is not None and (old or metric != self.metric or not self.data):
            self.metric = metric
            self.fetch()

    def fetch(self) -> None:
        if self._ask is not None:
            self._ask.deleteLater()
        self._ask = OpenMeteoDataFetcher(self, self.where["latitude"], self.where["longitude"], 1_800_000, "metric" if self.metric else "imperial")
        self._ask.finished.connect(self._got)
        self._ask.make_request()

    def _got(self, data: dict[str, Any]) -> None:
        if not data.get("current"):
            return
        self.data = data
        self.where |= {"cached_data": data, "last_updated_ms": int(time.time() * 1000)}
        write_json(self._file, {"weather": self.where})
        self.changed.emit()

    def look_for(self, name: str) -> None:
        self._finder.search(name, 12)

    def choose(self, place: dict[str, Any]) -> None:
        self.where = {k: place.get(k) for k in ("latitude", "longitude", "name", "country", "admin1", "timezone")}
        self.data = {}
        write_json(self._file, {"weather": self.where})
        self.changed.emit()
        self.fetch()


_weather: Weather | None = None


def forget_caches() -> None:
    """The forecast itself stays; Qt's shared picture cache is dropped by perf.trim_memory."""




def weather() -> Weather:
    global _weather
    if _weather is None:
        _weather = Weather()
    return _weather
