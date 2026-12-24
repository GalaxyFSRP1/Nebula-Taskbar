"""Put the mouse into a corner of the screen, and something happens. Off until you choose something for a corner."""

import logging
import time
from typing import Any

from PyQt6.QtCore import QObject, QPoint, Qt, QTimer
from PyQt6.QtGui import QCursor, QGuiApplication

from nebula_apps import win

log = logging.getLogger("nebula")
PLACES = (("TL", "Top left"), ("TR", "Top right"), ("BL", "Bottom left"), ("BR", "Bottom right"))
WAIT = 0.28  # seconds in the corner, so that it does not happen on the way to somewhere else


def there() -> bool:
    """Not every desktop on Linux tells where the mouse is."""
    if not win.LINUX:
        return True
    from nebula_bar.desk import wayland

    return not wayland()


def choices() -> list[tuple[str, str]]:
    from nebula_apps import wheel

    return [("Nothing", ""), ("The wheel", "wheel"), *((name, key) for key, (name, _) in wheel.THINGS.items())]


def get(place: str) -> str:
    return str(win.reg_get(win.OWN_KEY, "Corner" + place, "") or "")


def put(place: str, what: str) -> None:
    win.reg_set(win.OWN_KEY, "Corner" + place, what)
    if Corners.now:
        Corners.now.read()


class Corners(QObject):
    now: "Corners | None" = None

    def __init__(self) -> None:
        super().__init__()
        Corners.now = self
        self.wants: dict[str, str] = {}
        self.here, self.since, self.did = "", 0.0, False
        self.beat = QTimer(self)
        self.beat.setInterval(90)
        self.beat.timeout.connect(self._look)
        self.read()

    def read(self) -> None:
        self.wants = {place: what for place, _ in PLACES if (what := get(place))}
        if self.wants and there():
            self.beat.start()
        else:
            self.beat.stop()

    def _place(self) -> str:
        spot = QCursor.pos()
        screen = QGuiApplication.screenAt(spot)
        if screen is None:
            return ""
        room = screen.geometry()
        side = "L" if spot.x() <= room.left() + 1 else "R" if spot.x() >= room.right() - 1 else ""
        end = "T" if spot.y() <= room.top() + 1 else "B" if spot.y() >= room.bottom() - 1 else ""
        if not side or not end:
            return ""
        # Between two screens there is no corner, the mouse goes on to the next one
        beside = QPoint(room.left() - 4 if side == "L" else room.right() + 4, spot.y())
        return "" if QGuiApplication.screenAt(beside) else end + side

    def _look(self) -> None:
        place = self._place()
        now = time.monotonic()
        if place != self.here:
            self.here, self.since, self.did = place, now, False
            return
        if not place or self.did or now - self.since < WAIT or place not in self.wants:
            return
        if QGuiApplication.mouseButtons() != Qt.MouseButton.NoButton or win.held():
            return  # something is being dragged there
        self.did = True
        if win.full_screen():
            return  # a game
        from nebula_apps import wheel

        try:
            wheel.run(self.wants[place])
        except Exception:
            log.exception("The corner did not work")


def rows() -> list[Any]:
    from nebula_apps.pages import Row

    return [Row(title, "", "choice", lambda place=place: get(place), lambda what, place=place: put(place, str(what)), choices, "hot corner mouse screen edge") for place, title in PLACES]
