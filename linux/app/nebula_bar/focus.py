"""The focus timer: 25 minutes of work, 5 minutes of break."""

import time

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from nebula_apps import choices, win


def _minutes() -> dict[str, int]:
    import yaml

    try:
        with open(choices._config(), encoding="utf-8-sig") as file:
            options = (yaml.safe_load(file)["widgets"].get("focus") or {}).get("options") or {}
    except Exception:
        options = {}
    return {"work": int(options.get("work_duration", 25)), "break": int(options.get("break_duration", 5)), "long": int(options.get("long_break_duration", 15))}


class Focus(QObject):
    changed = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.kind, self.round = "work", 1
        self.running = self.started = False
        self.all = self.left = _minutes()["work"] * 60
        self._end = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self._tick)

    def toggle(self) -> None:
        self.running = not self.running
        if self.running:
            if not self.started:
                self.all = self.left = _minutes()[self.kind if self.kind == "work" else "break"] * 60
            self.started = True
            self._end = time.monotonic() + self.left
            self.timer.start()
        else:
            self.timer.stop()
        self.changed.emit()

    def reset(self) -> None:
        self.timer.stop()
        self.running = self.started = False
        self.kind, self.round = "work", 1
        self.all = self.left = _minutes()["work"] * 60
        self.changed.emit()

    def skip(self) -> None:
        long = self.kind == "work" and self.round % 4 == 0
        if self.kind == "break":
            self.round += 1
        self.kind = "break" if self.kind == "work" else "work"
        self.all = self.left = _minutes()["long" if long else self.kind] * 60
        self._end = time.monotonic() + self.left
        self.changed.emit()

    def _tick(self) -> None:
        left = max(0, round(self._end - time.monotonic()))
        if left == self.left:
            return
        self.left = left
        if left <= 0:
            from nebula_apps import hub

            done = self.kind
            self.skip()
            win.beep()
            hub.card.emit("Time for a break" if done == "work" else "Back to work", f"{self.all // 60} minutes. Right-click the timer on the bar to stop it.")
            if done == "break":  # work only starts when you say so
                self.running = False
                self.timer.stop()
        self.changed.emit()


_focus: Focus | None = None


def focus() -> Focus:
    global _focus
    if _focus is None:
        _focus = Focus()
    return _focus
