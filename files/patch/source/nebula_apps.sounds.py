"""Mix the calm sounds: each with its own loudness, and an end for when you fall asleep."""

from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QSlider, QVBoxLayout

from nebula_apps import calm, win
from nebula_apps.look import Combo, NebulaWindow, button, label, look, toast

READY = {
    "Campfire in the rain": {"rain": 55, "fire": 80},
    "At the sea": {"waves": 90, "wind": 25},
    "Tent in the woods": {"night": 45, "brook": 45, "wind": 30},
    "Night train": {"train": 80, "rain": 35},
    "Far away": {"space": 90, "fan": 20},
}


class Sounds(NebulaWindow):
    app_name, app_code = "Calm sounds", "\ue767"

    def __init__(self, rest: str = ""):
        super().__init__("Calm sounds", (720, 560), (600, 520))
        self.mix = calm.mix()
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(10)
        top = QHBoxLayout()
        self.play = button("", self._play, "main")
        self.play.setMinimumWidth(110)
        top.addWidget(self.play)
        self.said = label("", "dim")
        top.addWidget(self.said, 1)
        top.addWidget(label("Everything", "dim"))
        self.loud = self._slider(5, calm.volume())
        self.loud.valueChanged.connect(lambda: self.wait.start())
        self.loud.setFixedWidth(150)
        top.addWidget(self.loud)
        room.addLayout(top)
        grid = QGridLayout()
        grid.setSpacing(9)
        self.sliders: dict[str, QSlider] = {}
        self.names: dict[str, Any] = {}
        for i, kind in enumerate(calm.ALONE):
            card = QFrame()
            card.setObjectName("tile")
            inside = QVBoxLayout(card)
            inside.setContentsMargins(14, 9, 14, 11)
            inside.setSpacing(5)
            self.names[kind] = label(calm.KINDS[kind])
            inside.addWidget(self.names[kind])
            self.sliders[kind] = self._slider(0, self.mix.get(kind, 0))
            self.sliders[kind].valueChanged.connect(lambda _: self._moved())
            inside.addWidget(self.sliders[kind])
            grid.addWidget(card, i // 3, i % 3)
        room.addLayout(grid, 1)
        ready = QHBoxLayout()
        ready.setSpacing(5)
        for name, mix in READY.items():
            ready.addWidget(button(name, lambda mix=mix: self._ready_one(mix)))
        ready.addStretch(1)
        room.addLayout(ready)
        foot = QHBoxLayout()
        foot.addWidget(label("Stop by itself", "dim"))
        self.end = Combo()
        for name, minutes in (("Never", 0), ("In 15 minutes", 15), ("In 30 minutes", 30), ("In 45 minutes", 45), ("In an hour", 60), ("In 90 minutes", 90), ("In 3 hours", 180)):
            self.end.addItem(name, minutes)
        self.end.activated.connect(lambda _: (calm.stop_in(self.end.currentData()), self._look()))
        foot.addWidget(self.end)
        foot.addStretch(1)
        foot.addWidget(label("It goes on when you close this window", "dim"))
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(450)
        self.wait.timeout.connect(self._changed)
        self.beat = QTimer(self)
        self.beat.setInterval(1000)
        self.beat.timeout.connect(self._look)
        self.beat.start()
        self._names()
        self._look()

    def go(self, rest: str) -> None: ...

    def _slider(self, low: int, value: int) -> QSlider:
        one = QSlider(Qt.Orientation.Horizontal)
        one.setRange(low, 100)
        one.setValue(value)
        return one

    def _names(self) -> None:
        for kind, one in self.names.items():
            on = self.sliders[kind].value() > 0
            one.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {look.colors[0] if on else '#8b95b5'};")

    def _look(self) -> None:
        left, now = calm.left(), calm.now()
        self.play.setText("\ue769  Stop" if now else "\ue768  Play")
        words = "" if not now else "Your mix is playing" if now == "mix" else f"{calm.KINDS[now]} is playing"
        self.said.setText(words + (f", {-(-left // 60)} min left" if left else ""))
        if not left and self.end.currentData() and not self.end.view().isVisible():
            self.end.setCurrentIndex(0)

    def _moved(self) -> None:
        self._names()
        self.wait.start()

    def _changed(self) -> None:
        """When the hand is still for a moment. Mixing takes a little."""
        mix = {kind: one.value() for kind, one in self.sliders.items() if one.value()}
        fresh, loud = mix != self.mix, self.loud.value()
        self.mix = mix
        calm.set_mix(mix)
        what = "mix" if fresh or calm.now() == "mix" else calm.now()

        def work() -> None:
            win.reg_set(win.OWN_KEY, "CalmVolume", loud)
            if what:
                calm.play(what if mix or what != "mix" else "")

        win.in_background(work)

    def _ready_one(self, mix: dict[str, int]) -> None:
        for kind, one in self.sliders.items():
            one.setValue(mix.get(kind, 0))
        self.wait.start()

    def _play(self) -> None:
        self.wait.stop()
        if calm.now():
            win.in_background(lambda: calm.play(""))
            QTimer.singleShot(200, self._look)
            return
        mix = {kind: one.value() for kind, one in self.sliders.items() if one.value()}
        if not mix:
            toast(self, "Move a slider first")
            return
        self.mix = mix
        calm.set_mix(mix)
        win.reg_set(win.OWN_KEY, "Calm", "mix")
        self.said.setText("One moment...")
        win.in_background(lambda: calm.play("mix"))
