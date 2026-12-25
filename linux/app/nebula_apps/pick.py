"""Pick one: chooses fairly from a list, so that deciding takes one second."""

import secrets
import time
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QPlainTextEdit, QVBoxLayout

from nebula_apps.look import NebulaWindow, Switch, art, button, label, read_json, toast, write_json

DATA = "pick.json"
PLACE = "One thing on each line, like:\nPizza\nTacos\nSushi"


def load() -> tuple[list[str], list[dict[str, Any]]]:
    found = read_json(art(DATA), {})
    options = [str(x).strip() for x in found.get("options", []) if str(x).strip()] if isinstance(found, dict) else []
    history = [h for h in found.get("history", []) if isinstance(h, dict) and h.get("text")] if isinstance(found, dict) else []
    return options, history[:12]


class Box(QPlainTextEdit):
    """The list. Ctrl+Enter picks one, while Enter still makes a new line."""

    def __init__(self, pick: Any) -> None:
        super().__init__()
        self._pick = pick
        self.setPlaceholderText(PLACE)
        self.setMinimumHeight(120)

    def keyPressEvent(self, a0: Any) -> None:
        if a0 and a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and a0.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier):
            self._pick()
            a0.accept()
            return
        super().keyPressEvent(a0)


class Pick(NebulaWindow):
    app_name, app_code = "Pick one", "\ue8a9"

    def __init__(self, rest: str = ""):
        super().__init__("Pick one", (600, 520), (480, 420))
        self.options, self.history = load()
        self.rolling = False
        self.marks = 0
        self.last = ""
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(10)

        top = QHBoxLayout()
        top.addWidget(label("Your choices", "h2"))
        top.addStretch(1)
        self.count = label("", "dim")
        top.addWidget(self.count)
        room.addLayout(top)

        self.box = Box(self.pick)
        self.box.setPlainText("\n".join(self.options))
        self.box.textChanged.connect(self._changed)
        room.addWidget(self.box)

        card = QFrame()
        card.setObjectName("card")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(18, 14, 18, 14)
        inside.setSpacing(6)
        self.result = label("Ready when you are", "h1", True)
        self.result.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.result.setMinimumHeight(92)
        inside.addWidget(self.result, 1)
        self.said = label("Write your choices above, then press Pick one", "dim", True)
        self.said.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inside.addWidget(self.said)
        room.addWidget(card, 1)

        tools = QHBoxLayout()
        tools.setSpacing(8)
        self.take_out = Switch(False)
        self.take_out.setAccessibleName("Take the picked one out of the list")
        self.take_out.changed.connect(self._save)
        tools.addWidget(self.take_out)
        tools.addWidget(label("Take it out after picking"))
        tools.addStretch(1)
        self.copy_button = button("Copy result", self._copy)
        tools.addWidget(self.copy_button)
        self.go_button = button("Pick one", self.pick, "main", "")
        tools.addWidget(self.go_button)
        room.addLayout(tools)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.before = label("", "dim", True)
        foot.addWidget(self.before, 1)
        self.forget = button("Clear", self._clear_history, "", "Forget the last picks")
        foot.addWidget(self.forget)
        room.addLayout(foot)

        self.body.addLayout(room, 1)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(400)
        self.wait.timeout.connect(self._save)
        self.roll = QTimer(self)
        self.roll.setInterval(55)
        self.roll.timeout.connect(self._tick)
        self._look()
        if rest:
            extra = [x.strip() for x in rest.split("|") if x.strip()]
            if extra:
                current = self._choices()
                for item in extra:
                    if item not in current:
                        current.append(item)
                self.options = current
                self.box.blockSignals(True)
                self.box.setPlainText("\n".join(self.options))
                self.box.blockSignals(False)
                self._save()

    def _choices(self) -> list[str]:
        return self._split(self.box.toPlainText())

    @staticmethod
    def _split(text: str) -> list[str]:
        return [line.strip() for line in text.splitlines() if line.strip()]

    def _changed(self) -> None:
        self.options = self._choices()
        self._look()
        self.wait.start()

    def _look(self) -> None:
        how = len(self.options)
        self.count.setText(f"{how} {'choice' if how == 1 else 'choices'}")
        if not self.rolling and not self.last:
            self.said.setText("Write your choices above, then press Pick one" if how else "Nothing to pick from yet")
        self.forget.setVisible(bool(self.history))
        if self.history:
            recent = "  ·  ".join(str(h.get("text", "")) for h in self.history[:5])
            self.before.setText("Before:  " + recent)
        else:
            self.before.setText("")

    def _save(self) -> None:
        options = self._choices()
        write_json(art(DATA), {"options": options, "history": self.history[:12]})

    def _clear_history(self) -> None:
        self.history = []
        self.last = ""
        self._save()
        self._look()

    def _copy(self) -> None:
        if not self.last:
            toast(self, "Nothing picked yet")
            return
        if board := QApplication.clipboard():
            board.setText(self.last)
            toast(self, "Copied")

    def pick(self) -> None:
        if self.rolling:
            return
        choices = self._choices()
        if not choices:
            self.result.setText("Add a few choices first")
            self.said.setText("One thing on each line above")
            return
        self.marks = 0
        self.rolling = True
        self.go_button.setEnabled(False)
        self.result.setText(choices[secrets.randbelow(len(choices))])
        self.said.setText("Picking...")
        self.roll.start()

    def _tick(self) -> None:
        choices = self._choices()
        if not choices:
            self.roll.stop()
            self.rolling = False
            self.go_button.setEnabled(True)
            self._look()
            return
        self.result.setText(choices[secrets.randbelow(len(choices))])
        self.marks += 1
        if self.marks >= 16:
            self.roll.stop()
            self._finish(choices)

    def _finish(self, choices: list[str]) -> None:
        choice = choices[secrets.randbelow(len(choices))]
        self.rolling = False
        self.go_button.setEnabled(True)
        self.last = choice
        self.result.setText(choice)
        self.history.insert(0, {"text": choice, "when": int(time.time())})
        self.history = self.history[:12]
        if self.take_out.on and len(choices) > 1:
            choices.remove(choice)
            self.box.blockSignals(True)
            self.box.setPlainText("\n".join(choices))
            self.box.blockSignals(False)
            self.options = choices
        self.said.setText("The one for you. Press Pick one again if you want another")
        self._save()
        self._look()
