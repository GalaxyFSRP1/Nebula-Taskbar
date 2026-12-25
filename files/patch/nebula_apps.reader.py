"""Speed reader: shows one word at a time in one place, so your eyes do not have to move."""

import os
import re
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QPlainTextEdit, QProgressBar, QSlider, QVBoxLayout, QWidget

from nebula_apps.look import DIM, SOFT, TEXT, NebulaWindow, art, button, label, look, read_json, toast, write_json

DATA = "reader.json"
WORDS = re.compile(r"\S+")
SPEEDS = (150, 200, 250, 300, 350, 400, 500, 600, 750, 900)


def split_words(text: str) -> list[str]:
    return WORDS.findall(text or "")


def pivot(word: str) -> int:
    """The letter the eye should land on, about a third of the way in."""
    clean = re.sub(r"[^\w]", "", word)
    if not clean:
        return 0
    at = len(clean) // 3 if len(clean) > 3 else len(clean) // 2
    seen = 0
    for index, letter in enumerate(word):
        if letter.isalnum() or letter == "_":
            if seen == at:
                return index
            seen += 1
    return min(len(word) - 1, at)


def left_after(words: int, wpm: int) -> str:
    if wpm <= 0:
        return ""
    seconds = max(0, round(words * 60 / wpm))
    if seconds < 60:
        return f"{seconds} sec"
    minutes, seconds = divmod(seconds, 60)
    return f"{minutes} min {seconds:02d} sec"


class Stage(QWidget):
    """The word, with its pivot letter in the theme color and a line under it to keep the eye steady."""

    def __init__(self) -> None:
        super().__init__()
        self.word = "Ready"
        self.empty = True
        self.setMinimumHeight(170)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height())
        paint.setPen(QColor(SOFT) if self.empty else QColor(TEXT))
        size = max(26, min(64, int(side * 0.34)))
        font = QFont()
        font.setFamilies(["Nebula Display", "Segoe UI"])
        font.setPixelSize(size)
        font.setBold(not self.empty)
        paint.setFont(font)
        metrics = paint.fontMetrics()
        word = self.word
        at = pivot(word)
        before, letter, after = word[:at], word[at:at + 1], word[at + 1:]
        width_before = metrics.horizontalAdvance(before)
        width_letter = metrics.horizontalAdvance(letter)
        width_after = metrics.horizontalAdvance(after)
        total = width_before + width_letter + width_after
        x = self.width() / 2 - total / 2
        baseline = self.height() / 2 + (metrics.ascent() - metrics.descent()) / 2 - 6
        paint.drawText(int(x), int(baseline), before)
        paint.setPen(QPen(look.gradient(x, baseline - size, x + total, baseline + 6), 1.2))
        paint.drawText(int(x + width_before), int(baseline), letter)
        paint.setPen(QColor(TEXT))
        paint.drawText(int(x + width_before + width_letter), int(baseline), after)
        paint.setPen(QColor(150, 175, 230, 70))
        line = self.width() * 0.30
        paint.drawLine(int(self.width() / 2 - line / 2), int(self.height() / 2 + 16), int(self.width() / 2 + line / 2), int(self.height() / 2 + 16))
        paint.setPen(QColor(look.colors[0]))
        paint.drawLine(int(self.width() / 2 - 9), int(self.height() / 2 + 16), int(self.width() / 2 + 9), int(self.height() / 2 + 16))


class SpeedReader(NebulaWindow):
    app_name, app_code = "Speed reader", "\ue736"

    def __init__(self, rest: str = ""):
        super().__init__("Speed reader", (700, 640), (540, 540))
        self.setAcceptDrops(True)
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.text = str(saved.get("text") or "")
        self.wpm = max(100, min(1200, int(saved.get("wpm") or 300)))
        self.words: list[str] = split_words(self.text)
        self.at = 0
        self.running = False
        self.quiet = True
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(10)

        top = QHBoxLayout()
        top.addWidget(label("Speed reader", "h2"))
        top.addStretch(1)
        self.count = label("", "dim")
        top.addWidget(self.count)
        room.addLayout(top)

        card = QFrame()
        card.setObjectName("card")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(12, 8, 12, 10)
        inside.setSpacing(6)
        self.stage = Stage()
        inside.addWidget(self.stage, 1)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName("How far through the text")
        inside.addWidget(self.progress)
        self.foot = label("", "dim")
        self.foot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inside.addWidget(self.foot)
        room.addWidget(card, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.go_button = button("Start", self._toggle, "main", "Start or pause reading")
        row.addWidget(self.go_button)
        self.back_button = button("Back", self._back, "", "One word back")
        row.addWidget(self.back_button)
        self.skip_button = button("Restart", self._restart, "", "Start from the first word")
        row.addWidget(self.skip_button)
        row.addStretch(1)
        row.addWidget(label("Words a minute", "dim"))
        self.speed = QSlider(Qt.Orientation.Horizontal)
        self.speed.setRange(100, 1200)
        self.speed.setSingleStep(25)
        self.speed.setPageStep(50)
        self.speed.setValue(self.wpm)
        self.speed.setFixedWidth(190)
        self.speed.setAccessibleName("Words a minute")
        self.speed.valueChanged.connect(self._speed_changed)
        row.addWidget(self.speed)
        self.speed_label = label(str(self.wpm), "big")
        self.speed_label.setMinimumWidth(48)
        row.addWidget(self.speed_label)
        room.addLayout(row)

        self.box = QPlainTextEdit()
        self.box.setPlaceholderText("Paste an article, a story or your notes here, then press Start. One word at a time is shown above.")
        self.box.setPlainText(self.text)
        self.box.setMinimumHeight(120)
        self.box.textChanged.connect(self._text_changed)
        room.addWidget(self.box)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.said = label("One word at a time, with the letter your eye should catch in color. Drop a text file on the window to read it.", "dim", True)
        foot.addWidget(self.said, 1)
        room.addLayout(foot)

        self.body.addLayout(room, 1)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(400)
        self.wait.timeout.connect(self._save)
        self.beat = QTimer(self)
        self.beat.timeout.connect(self._tick)
        self.quiet = False
        self._look()
        if rest and os.path.isfile(rest.strip()):
            self._load_file(rest.strip())

    def _load_file(self, path: str) -> None:
        try:
            with open(path, encoding="utf-8", errors="replace") as file:
                text = file.read(400_000)
        except OSError as error:
            toast(self, f"Could not open it: {error.strerror or error}")
            return
        self._set_text(text)
        self.box.setPlainText(text)

    def _set_text(self, text: str) -> None:
        self.text = text
        self.words = split_words(text)
        self.at = 0
        self._stop()
        self._look()

    def _text_changed(self) -> None:
        self.text = self.box.toPlainText()
        self.words = split_words(self.text)
        if self.at > len(self.words):
            self.at = 0
        if not self.running:
            self._look()
        self.wait.start()

    def _speed_changed(self, value: int) -> None:
        self.wpm = value
        self.speed_label.setText(str(value))
        if self.running:
            self.beat.setInterval(max(25, round(60000 / max(100, value))))
        self._look()
        self.wait.start()

    def _look(self) -> None:
        total = len(self.words)
        self.count.setText(f"{total} word{'' if total == 1 else 's'}" if total else "No text yet")
        if not total:
            self.stage.word = "Ready"
            self.stage.empty = True
            self.progress.setValue(0)
            self.foot.setText("Paste some text below")
            self.go_button.setEnabled(False)
        else:
            self.go_button.setEnabled(True)
            word = self.words[min(self.at, total - 1)] if self.at < total else self.words[-1]
            if not self.running:
                self.stage.word = word
                self.stage.empty = True
            self.progress.setValue(round(100 * min(self.at, total) / total))
            left = left_after(max(0, total - self.at), self.wpm)
            self.foot.setText(f"Word {min(self.at + 1, total)} of {total}  \u00b7  {left} left at {self.wpm} a minute")
        self.stage.update()
        self.go_button.setText("Pause" if self.running else ("Start" if self.at == 0 else "Continue"))

    def _toggle(self) -> None:
        if not self.words:
            return
        if self.running:
            self._stop()
            self._look()
            return
        if self.at >= len(self.words):
            self.at = 0
        self.running = True
        self.stage.empty = False
        self.beat.setInterval(max(25, round(60000 / max(100, self.wpm))))
        self._show_word()
        self.beat.start()
        self._look()

    def _stop(self) -> None:
        self.running = False
        self.beat.stop()

    def _restart(self) -> None:
        self._stop()
        self.at = 0
        self._look()

    def _back(self) -> None:
        if not self.words:
            return
        self.at = max(0, self.at - (2 if self.running else 1))
        if self.running:
            self._show_word()
        self._look()

    def _show_word(self) -> None:
        if not self.words:
            return
        self.at = max(0, min(self.at, len(self.words) - 1))
        self.stage.word = self.words[self.at]
        self.stage.empty = False
        self.stage.update()
        self.progress.setValue(round(100 * (self.at + 1) / len(self.words)))
        left = left_after(max(0, len(self.words) - self.at - 1), self.wpm)
        self.foot.setText(f"Word {self.at + 1} of {len(self.words)}  \u00b7  {left} left at {self.wpm} a minute")

    def _tick(self) -> None:
        if not self.running:
            return
        self.at += 1
        if self.at >= len(self.words):
            self._stop()
            self.stage.word = "Done"
            self.stage.empty = True
            self.stage.update()
            self.at = len(self.words)
            self._look()
            return
        self._show_word()

    def _save(self) -> None:
        if self.quiet:
            return
        write_json(art(DATA), {"text": self.text[:200_000], "wpm": self.wpm})

    def go(self, rest: str) -> None:
        rest = (rest or "").strip()
        if rest and os.path.isfile(rest):
            self._load_file(rest)

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()

    def dropEvent(self, a0: Any) -> None:
        for url in a0.mimeData().urls():
            if url.isLocalFile():
                path = url.toLocalFile()
                if os.path.isfile(path):
                    self._load_file(path)
                    break

    def closeEvent(self, a0: Any) -> None:
        self._stop()
        self._save()
        super().closeEvent(a0)
