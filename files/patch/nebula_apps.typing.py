"""Typing test: type the words on screen and see your speed, accuracy and best score for 15, 30 or 60 seconds."""

import html
import random
import time
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout

from nebula_apps.look import NebulaWindow, Combo, art, button, label, look, read_json, toast, write_json

DATA = "typing.json"
TIMES = (15, 30, 60)
WORDS = (
    "about", "above", "across", "after", "again", "air", "along", "always", "answer", "around", "because", "before",
    "begin", "behind", "below", "better", "between", "blue", "book", "both", "bright", "bring", "build", "calm",
    "care", "carry", "change", "clean", "clear", "close", "cloud", "coffee", "cold", "common", "could", "course",
    "cover", "create", "dark", "deep", "different", "draw", "dream", "drive", "early", "earth", "easy", "else",
    "enough", "evening", "every", "family", "fast", "field", "find", "first", "follow", "forest", "found", "fresh",
    "friend", "future", "garden", "gentle", "given", "glass", "good", "great", "green", "group", "grow", "happy",
    "heard", "heavy", "hello", "help", "house", "human", "idea", "inside", "just", "keep", "kind", "know", "large",
    "later", "learn", "leave", "letter", "level", "light", "line", "listen", "little", "living", "long", "look",
    "made", "make", "many", "maybe", "meaning", "might", "mind", "minute", "money", "morning", "most", "mountain",
    "music", "name", "near", "need", "never", "night", "north", "note", "nothing", "number", "often", "only",
    "open", "other", "outside", "paper", "part", "people", "place", "plan", "plant", "point", "power", "present",
    "quiet", "quick", "rain", "read", "ready", "reason", "record", "remember", "right", "river", "road", "room",
    "round", "running", "same", "school", "sea", "second", "seem", "sentence", "shape", "share", "short", "should",
    "show", "side", "simple", "since", "sing", "small", "smile", "snow", "some", "sound", "space", "speak", "spend",
    "spring", "stand", "start", "still", "stone", "story", "strong", "study", "such", "summer", "sun", "sure",
    "table", "take", "talk", "teacher", "tell", "thank", "that", "their", "them", "then", "there", "these", "thing",
    "think", "this", "those", "thought", "three", "through", "time", "today", "together", "told", "tomorrow", "tree",
    "true", "under", "until", "very", "voice", "wait", "walk", "want", "warm", "watch", "water", "wave", "week",
    "well", "went", "were", "what", "when", "where", "which", "while", "white", "whole", "will", "wind", "winter",
    "with", "word", "work", "world", "would", "write", "year", "yellow", "young",
)


def make_text(count: int = 30, seed: int | None = None) -> str:
    """A few dozen words, in an order that changes every time unless a seed is given."""
    rng = random.Random(seed) if seed is not None else random
    return " ".join(rng.choice(WORDS) for _ in range(max(1, count)))


def compare(typed: str, target: str) -> list[str]:
    """For each letter of the target: ok, bad or todo. Extra letters typed at the end count as bad."""
    states: list[str] = []
    for index, letter in enumerate(target):
        if index >= len(typed):
            states.append("todo")
        elif typed[index] == letter:
            states.append("ok")
        else:
            states.append("bad")
    return states


def score(typed: str, target: str, elapsed: float) -> dict[str, Any]:
    """Words per minute, accuracy and how far along the text is. Elapsed is in seconds."""
    graded = min(len(typed), len(target))
    correct = sum(1 for index in range(graded) if typed[index] == target[index])
    wrong = len(typed) - correct
    seconds = max(0.001, elapsed)
    wpm = round((correct / 5.0) / (seconds / 60.0)) if typed else 0
    accuracy = round(100.0 * correct / len(typed)) if typed else 100
    return {
        "wpm": wpm,
        "accuracy": accuracy,
        "correct": correct,
        "wrong": wrong,
        "typed": len(typed),
        "progress": min(1.0, len(typed) / max(1, len(target))),
        "finished": len(typed) >= len(target),
    }


def paint(typed: str, target: str, left: str, middle: str, right: str, wrong: str) -> str:
    """The target as rich text: done letters fade back, wrong ones stand out, the next letter is underlined."""
    parts: list[str] = []
    at = len(typed)
    for index, letter in enumerate(target):
        shown = html.escape(" " if letter == " " else letter)
        if index < len(typed):
            if typed[index] == letter:
                color = right if letter == " " else left
                parts.append(f'<span style="color:{color};">{shown}</span>')
            else:
                parts.append(f'<span style="color:{wrong};background-color:#3a1424;">{shown}</span>')
        elif index == at:
            parts.append(f'<span style="color:{middle};text-decoration:underline;">{shown}</span>')
        else:
            parts.append(f'<span style="color:{middle};">{shown}</span>')
    for index in range(len(target), len(typed)):
        parts.append(f'<span style="color:{wrong};background-color:#3a1424;">{html.escape(typed[index])}</span>')
    return "".join(parts)


class TypingTest(NebulaWindow):
    app_name, app_code = "Typing test", "\ue765"

    def __init__(self, _: str = ""):
        super().__init__("Typing test", (900, 600), (620, 430))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        best = saved.get("best")
        self.best: dict[str, int] = {}
        if isinstance(best, dict):
            for key, value in best.items():
                if str(key) in {str(one) for one in TIMES} and isinstance(value, (int, float)):
                    self.best[str(key)] = int(value)
        self.duration = 30
        self.target = make_text(self.count_for(self.duration))
        self.started = False
        self.done = False
        self.started_at = 0.0
        self.last: dict[str, Any] = score("", self.target, 1.0)

        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Typing test", "h2"))
        top.addStretch(1)
        top.addWidget(label("Seconds", "dim"))
        self.pick_time = Combo()
        self.pick_time.setAccessibleName("Test length in seconds")
        for seconds in TIMES:
            self.pick_time.addItem(f"{seconds} seconds")
        self.pick_time.setCurrentIndex(TIMES.index(30))
        self.pick_time.currentIndexChanged.connect(self._change_time)
        top.addWidget(self.pick_time)
        top.addWidget(button("Restart", self.restart, "main", "Start again with new words"))
        room.addLayout(top)

        self.words = QLabel()
        self.words.setTextFormat(Qt.TextFormat.RichText)
        self.words.setWordWrap(True)
        self.words.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.words.setMinimumHeight(150)
        self.words.setStyleSheet("QWidget { font-family: Consolas, 'Courier New', monospace; font-size: 22px; }")
        room.addWidget(self.words, 1)

        self.box = QLineEdit()
        self.box.setPlaceholderText("Start typing here. The timer starts with your first letter.")
        self.box.setAccessibleName("Type the words shown above")
        self.box.setMinimumHeight(46)
        self.box.setStyleSheet("QLineEdit { font-family: Consolas, 'Courier New', monospace; font-size: 18px; }")
        self.box.textChanged.connect(self._typed)
        room.addWidget(self.box)

        numbers = QHBoxLayout()
        numbers.setSpacing(22)
        self.wpm_value = label("0", "big")
        self.acc_value = label("100%", "big")
        self.time_value = label("30.0 s", "big")
        self.best_value = label("—", "big")
        for value, caption in (
            (self.wpm_value, "words per minute"),
            (self.acc_value, "accuracy"),
            (self.time_value, "time left"),
            (self.best_value, "best for this time"),
        ):
            column = QVBoxLayout()
            column.setSpacing(0)
            column.addWidget(value)
            column.addWidget(label(caption, "dim"))
            numbers.addLayout(column)
        numbers.addStretch(1)
        room.addLayout(numbers)

        self.said = label("Type the words above. Mistakes are marked, and Backspace fixes them.", "dim", True)
        room.addWidget(self.said)
        self.body.addLayout(room, 1)

        self.tick = QTimer(self)
        self.tick.setInterval(100)
        self.tick.timeout.connect(self._clock)
        self._paint()
        self._numbers()

    def count_for(self, seconds: int) -> int:
        return {15: 22, 30: 36, 60: 62}.get(seconds, 30)

    def _change_time(self, index: int) -> None:
        if 0 <= index < len(TIMES):
            self.duration = TIMES[index]
        self.restart()

    def restart(self) -> None:
        self.tick.stop()
        self.started = False
        self.done = False
        self.started_at = 0.0
        self.target = make_text(self.count_for(self.duration))
        self.last = score("", self.target, 1.0)
        self.box.blockSignals(True)
        self.box.clear()
        self.box.blockSignals(False)
        self.box.setReadOnly(False)
        self.box.setFocus()
        self._paint()
        self._numbers()
        self.said.setText("Type the words above. Mistakes are marked, and Backspace fixes them.")
        self.said.setStyleSheet("")

    def _typed(self) -> None:
        if self.done:
            return
        typed = self.box.text()
        if not self.started and typed:
            self.started = True
            self.started_at = time.monotonic()
            self.tick.start()
        elapsed = time.monotonic() - self.started_at if self.started else 1.0
        self.last = score(typed, self.target, elapsed)
        self._paint()
        self._numbers(elapsed)
        if self.last["finished"]:
            self._finish(elapsed)

    def _clock(self) -> None:
        if not self.started or self.done:
            return
        elapsed = time.monotonic() - self.started_at
        self.last = score(self.box.text(), self.target, elapsed)
        self._numbers(elapsed)
        if elapsed >= self.duration:
            self._finish(elapsed)

    def _finish(self, elapsed: float) -> None:
        if self.done:
            return
        self.done = True
        self.tick.stop()
        self.started = False
        elapsed = min(elapsed, float(self.duration)) if elapsed > 0 else 0.1
        self.last = score(self.box.text(), self.target, elapsed)
        self.box.setReadOnly(True)
        self._paint()
        self._numbers(elapsed)
        wpm, acc = self.last["wpm"], self.last["accuracy"]
        key = str(self.duration)
        was_best = wpm > self.best.get(key, -1)
        if wpm > 0 and was_best:
            self.best[key] = wpm
            self._remember()
        self.best_value.setText(str(self.best.get(key, "—")))
        if self.last["finished"]:
            self.said.setText(f"Done in {elapsed:.1f} s: {wpm} words per minute at {acc}% accuracy." + (" A new best!" if was_best and wpm > 0 else ""))
        else:
            self.said.setText(f"Time is up: {wpm} words per minute at {acc}% accuracy." + (" A new best!" if was_best and wpm > 0 else ""))
        self.said.setStyleSheet("")
        self.box.setFocus()
        toast(self, f"{wpm} WPM · {acc}% accuracy" + (" · new best!" if was_best and wpm > 0 else ""))

    def _paint(self) -> None:
        _, b, _ = look.colors
        typed = self.box.text()
        self.words.setText(paint(typed, self.target, "#7ee2a8", b, "#eef4ff", "#ff8da1"))

    def _numbers(self, elapsed: float = 0.0) -> None:
        self.wpm_value.setText(str(self.last["wpm"]))
        self.acc_value.setText(f"{self.last['accuracy']}%")
        left = max(0.0, self.duration - elapsed) if self.started or self.done else float(self.duration)
        self.time_value.setText(f"{left:.1f} s" if self.started else f"{int(round(left))} s")
        best = self.best.get(str(self.duration))
        self.best_value.setText(str(best) if best else "—")

    def _remember(self) -> None:
        write_json(art(DATA), {"best": self.best})

    def closeEvent(self, a0: Any) -> None:
        self.tick.stop()
        self._remember()
        super().closeEvent(a0)
