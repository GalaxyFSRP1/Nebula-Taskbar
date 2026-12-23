"""NebulaMapper: when the bar gets too full, the least important parts make room and come back later."""

import json
import logging
import os
from typing import Any

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtWidgets import QFrame, QWidget

from core.utils import nebula_windows

# The first one goes first. All of them are also in the star menu, the status panel or the app drawer.
ORDER = ("traffic", "bin", "wallpapers", "drives", "snip", "notes", "todo", "weather", "focus", "gpu", "windows", "microphone", "memory")
SPARE = 24
QUIET = ("search", "status")  # these are hidden when switched off, the others are not made at all


class Fit(QObject):
    def __init__(self, bar: QWidget):
        super().__init__(bar)
        self.bar = bar
        self.gone: list[tuple[QWidget, int]] = []
        self.off: set[str] = set()
        self.seen: object = None
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.check)
        self.timer.start()
        key = id(self)
        self.destroyed.connect(lambda *_: nebula_windows.covered.pop(key, None))

    def _parts(self) -> dict[str, QWidget]:
        found: dict[str, QWidget] = {}
        for group in self.bar.findChildren(QWidget):
            names: Any = getattr(group, "_child_widget_names", None)
            if isinstance(names, dict):
                found.update({name: widget for widget, name in names.items()})
        return found

    def _need(self) -> int:
        sides = [f for f in self.bar.findChildren(QFrame) if str(f.property("class") or "").startswith("container container-")]
        return sum(side.sizeHint().width() for side in sides)

    def _hide(self, widget: Any) -> None:
        # Some parts, like internet speed, show themselves again at every update. Remember that until there is room.
        widget.hide()
        widget._nebula_wanted = True
        widget.setVisible = lambda on: setattr(widget, "_nebula_wanted", bool(on))

    def _show(self, widget: Any) -> None:
        widget.__dict__.pop("setVisible", None)
        if widget.__dict__.pop("_nebula_wanted", True):
            widget.show()

    def _follow_choices(self) -> None:
        """Hides what was switched off in Settings > The bar, but keeps its shortcut."""
        path = os.path.join(os.path.dirname(nebula_windows.file()), "choices.json")
        try:
            seen = os.stat(path).st_mtime_ns
            if seen == self.seen:
                return
            with open(path, encoding="utf-8-sig") as file:
                wishes = json.load(file).get("parts", {})
        except OSError, ValueError, AttributeError:
            return
        self.seen = seen
        parts = self._parts()
        for name in QUIET:
            widget = parts.get(name)
            if widget is None:
                continue
            if wishes.get(name) is False and name not in self.off:
                self.off.add(name)
                self._hide(widget)
            elif wishes.get(name) is not False and name in self.off:
                self.off.discard(name)
                self._show(widget)

    def check(self) -> None:
        try:
            if not self.bar.isVisible():
                return
            # Nobody sees the bar behind a game, so it does less until the game is gone
            hidden = nebula_windows.covered[id(self)] = nebula_windows.is_covered(int(self.bar.winId()))
            if hidden:
                return
            self._follow_choices()
            room = self.bar.width() - SPARE
            need = self._need()
            if need > room:
                parts = self._parts()
                for name in ORDER:
                    widget = parts.get(name)
                    if widget is None or not widget.isVisible():
                        continue
                    wide = widget.width()
                    self.gone = [(w, n) for w, n in self.gone if w is not widget] + [(widget, wide)]
                    self._hide(widget)
                    need -= wide
                    if need <= room:
                        break
            elif self.gone and need + self.gone[-1][1] + 40 <= room:
                self._show(self.gone.pop()[0])
        except Exception:
            logging.debug("The bar could not be fitted", exc_info=True)


def watch(widget: QWidget) -> None:
    """One for each bar, so also one for each screen."""
    bar = widget.window()
    if bar is not None and not hasattr(bar, "_nebula_fit"):
        bar._nebula_fit = Fit(bar)  # type: ignore[attr-defined]
        try:
            from core.utils import nebula_shade

            nebula_shade.watch(widget)
        except Exception:
            logging.warning("The bar can't look behind itself", exc_info=True)
