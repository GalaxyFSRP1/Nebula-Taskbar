"""The network and Bluetooth, looked at now and then in the background."""

import logging
import threading
from typing import Any

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from nebula_bar import net

log = logging.getLogger("nebula")


class Watch(QObject):
    changed = pyqtSignal()
    _got = pyqtSignal(object)

    def __init__(self, read: Any, every: int):
        super().__init__()
        self.read, self.now = read, {}  # type: ignore[var-annotated]
        self._busy = False
        self._got.connect(self._take)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.look)
        self.timer.start(every)
        self.look()

    def look(self) -> None:
        if self._busy:
            return
        self._busy = True

        def work() -> None:
            try:
                found = self.read()
            except Exception:
                log.info("Could not look", exc_info=True)
                found = {}
            self._busy = False
            self._got.emit(found)

        threading.Thread(target=work, daemon=True).start()

    def _take(self, found: dict[str, Any]) -> None:
        if found != self.now:
            self.now = found
            self.changed.emit()


def _blue() -> dict[str, Any]:
    on = net.blue_on()
    names = []
    if on:
        for one in net.blue_devices():
            if one["on"]:
                names.append(one["name"] + (f"  {one['battery']}%" if one["battery"] is not None else ""))
    return {"on": on, "names": names}


_network: Watch | None = None
_blue_watch: Watch | None = None


def network() -> Watch:
    global _network
    if _network is None:
        _network = Watch(net.state, 5000)
    return _network


def bluetooth() -> Watch:
    global _blue_watch
    if _blue_watch is None:
        _blue_watch = Watch(_blue, 8000)
    return _blue_watch
