"""NebulaMapper: when the bar gets too full, the least important parts make room and come back later."""

import logging
from typing import Any

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtWidgets import QFrame, QWidget

# The first one goes first. All of them are also in the star menu, the status panel or the app drawer.
ORDER = ("traffic", "bin", "wallpapers", "drives", "snip", "notes", "todo", "weather", "focus", "gpu", "windows", "microphone", "memory")
SPARE = 24


class Fit(QObject):
    def __init__(self, bar: QWidget):
        super().__init__(bar)
        self.bar = bar
        self.gone: list[tuple[QWidget, int]] = []
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.check)
        self.timer.start()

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

    def check(self) -> None:
        try:
            if not self.bar.isVisible():
                return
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
