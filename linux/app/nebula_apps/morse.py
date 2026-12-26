"""Morse lab: turn text into Morse code and Morse code back, with a rough sending time."""

import os
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QPlainTextEdit, QSplitter, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "morselab.json"
MOST = 200_000
MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.", "H": "....", "I": "..",
    "J": ".---", "K": "-.-", "L": ".-..", "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
    "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-", "Y": "-.--", "Z": "--..",
    "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-", "5": ".....", "6": "-....",
    "7": "--...", "8": "---..", "9": "----.", ".": ".-.-.-", ",": "--..--", "?": "..--..", "'": ".----.",
    "!": "-.-.--", "/": "-..-.", "(": "-.--.", ")": "-.--.-", "&": ".-...", ":": "---...", ";": "-.-.-.",
    "=": "-...-", "+": ".-.-.", "-": "-....-", "_": "..--.-", '"': ".-..-.", "$": "...-..-", "@": ".--.-.",
}
REVERSE = {code: letter for letter, code in MORSE.items()}
SAMPLE_TEXT = "Hello world. This is Morse code at 15 words a minute."


def encode(text: str) -> str:
    """Text to Morse code. Letters are separated by spaces and words by slashes."""
    words = []
    for word in (text or "").upper().split():
        letters = [MORSE[ch] for ch in word if ch in MORSE]
        if letters:
            words.append(" ".join(letters))
    return " / ".join(words)


def decode(morse: str) -> str:
    """Morse code to text. Accepts dots and dashes, spaces between letters and / between words."""
    clean = (morse or "").replace("\u2022", ".").replace("\u2013", "-").replace("\u2014", "-").replace("|", "/")
    words = []
    for part in clean.split("/"):
        letters = []
        for token in part.split():
            if token in REVERSE:
                letters.append(REVERSE[token])
            else:
                letters.append("?")
        if letters:
            words.append("".join(letters))
    return " ".join(words)


def units_of(morse: str) -> int:
    """Length in Morse timing units: dot 1, dash 3, gap inside a letter 1, between letters 3, between words 7."""
    total = 0
    words = [part.strip() for part in (morse or "").split("/")]
    for wi, word in enumerate(words):
        letters = word.split()
        if not letters:
            continue
        if wi > 0 and total:
            total += 7
        for li, code in enumerate(letters):
            if li > 0:
                total += 3
            for si, mark in enumerate(code):
                if si > 0:
                    total += 1
                total += 1 if mark == "." else 3
    return total


def duration_seconds(morse: str, wpm: int = 15) -> float:
    """Time in seconds at the usual PARIS timing (50 units per word)."""
    if wpm <= 0:
        return 0.0
    return round(units_of(morse) * (1.2 / wpm), 1)


class MorseLab(NebulaWindow):
    app_name, app_code = "Morse lab", "\ue8d2"

    def __init__(self, rest: str = ""):
        super().__init__("Morse lab", (960, 640), (680, 450))
        self.setAcceptDrops(True)
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.quiet = True
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(9)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Morse lab", "h2"))
        top.addStretch(1)
        top.addWidget(label("Text and Morse code both ways, with timing", "dim"))
        room.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(label("Mode", "dim"))
        self.mode = Combo()
        self.mode.setAccessibleName("Morse direction")
        self.mode.addItem("Text to Morse")
        self.mode.addItem("Morse to text")
        self.mode.setMinimumWidth(190)
        row.addWidget(self.mode)
        row.addStretch(1)
        row.addWidget(button("Open file", self._open, "", "Open a text file"))
        row.addWidget(button("Sample", self._sample, "", "Fill the page with a sample"))
        row.addWidget(button("Copy result", self._copy, "main", "Copy the result"))
        row.addWidget(button("Clear", self._clear, "", "Clear both sides"))
        room.addLayout(row)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        left = QWidget()
        left_box = QVBoxLayout(left)
        left_box.setContentsMargins(0, 0, 0, 0)
        left_box.setSpacing(6)
        self.input_label = label("Your text", "dim")
        left_box.addWidget(self.input_label)
        self.box = QPlainTextEdit()
        self.box.setPlaceholderText("Type or paste text here...")
        left_box.addWidget(self.box, 1)
        split.addWidget(left)

        right = QWidget()
        right_box = QVBoxLayout(right)
        right_box.setContentsMargins(0, 0, 0, 0)
        right_box.setSpacing(6)
        self.output_label = label("Morse code", "dim")
        right_box.addWidget(self.output_label)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText("The translation appears here.")
        self.output.setStyleSheet("QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 14px; }")
        right_box.addWidget(self.output, 1)
        split.addWidget(right)
        split.setSizes([500, 480])
        room.addWidget(split, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.said = label("", "dim", True)
        foot.addWidget(self.said, 1)
        room.addLayout(foot)
        self.body.addLayout(room, 1)

        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(120)
        self.wait.timeout.connect(self._update)
        self.mode.setCurrentIndex(1 if saved.get("mode") == 1 else 0)
        self._set_labels()
        saved_text = str(saved.get("text") or "")
        self.box.setPlainText(saved_text if saved_text else (encode(SAMPLE_TEXT) if self.mode.currentIndex() == 1 else SAMPLE_TEXT))
        self.box.textChanged.connect(self._soon)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.quiet = False
        self._update()
        if rest and os.path.isfile(rest.strip()):
            self._load_file(rest.strip())

    def _set_labels(self) -> None:
        into_morse = self.mode.currentIndex() == 0
        self.input_label.setText("Your text" if into_morse else "Morse code")
        self.output_label.setText("Morse code" if into_morse else "Plain text")
        self.box.setPlaceholderText("Type or paste text here, like SOS..." if into_morse else "Paste Morse code here, like ... --- ...")
        self.output.setPlaceholderText("The Morse code appears here." if into_morse else "The plain text appears here.")

    def _mode_changed(self, _: Any = None) -> None:
        self._set_labels()
        self.wait.stop()
        if not self.quiet:
            self._update()

    def _soon(self) -> None:
        self.wait.start()

    def _result(self) -> str:
        text = self.box.toPlainText()
        return encode(text) if self.mode.currentIndex() == 0 else decode(text)

    def _update(self) -> None:
        result = self._result()
        self.output.setPlainText(result)
        if not self.box.toPlainText().strip():
            self.said.setStyleSheet("")
            self.said.setText("Type something and it is translated right here. Nothing leaves this PC.")
            return
        if not result:
            self.said.setStyleSheet("color: #ff8da1;")
            self.said.setText("Nothing in that could be translated. Try letters, numbers or Morse dots and dashes.")
            return
        self.said.setStyleSheet("")
        if self.mode.currentIndex() == 0:
            self.said.setText(f"{len(result.replace(' ', '').replace('/', ''))} marks - about {duration_seconds(result, 15):.1f} seconds at 15 words a minute. Nothing leaves this PC.")
        else:
            words = len([word for word in result.split() if word])
            self.said.setText(f"{words} word{'s' if words != 1 else ''} decoded. Nothing leaves this PC.")

    def _sample(self) -> None:
        self.wait.stop()
        self.box.setPlainText(encode(SAMPLE_TEXT) if self.mode.currentIndex() == 1 else SAMPLE_TEXT)
        self._update()
        toast(self, "Filled the page with a sample.")

    def _clear(self) -> None:
        self.wait.stop()
        self.box.clear()
        self._update()
        self.box.setFocus()
        toast(self, "Cleared.")

    def _copy(self) -> None:
        text = self.output.toPlainText()
        if not text:
            toast(self, "There is nothing to copy yet.")
            return
        QApplication.clipboard().setText(text)
        toast(self, "Copied the Morse code." if self.mode.currentIndex() == 0 else "Copied the plain text.")

    def _open(self) -> None:
        file, _ = QFileDialog.getOpenFileName(self, "A text file", win.known_folder("Documents"), "Text files (*.txt *.md *.log);;All files (*)")
        if file:
            self._load_file(file)

    def _load_file(self, path: str) -> None:
        try:
            with open(path, "rb") as opened:
                raw = opened.read(MOST + 1)
        except OSError as error:
            toast(self, f"Could not open it: {error.strerror or error}")
            return
        if len(raw) > MOST:
            toast(self, "That file is too big for Morse lab.")
            return
        if b"\0" in raw[:8000]:
            toast(self, "That is not a text file.")
            return
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", "replace")
        self.box.setPlainText(text)
        self._update()
        toast(self, f"Opened {os.path.basename(path)}.")

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()
        else:
            super().dragEnterEvent(a0)

    def dropEvent(self, a0: Any) -> None:
        files = [one.toLocalFile() for one in a0.mimeData().urls() if one.isLocalFile()] if a0.mimeData().hasUrls() else []
        if files:
            a0.acceptProposedAction()
            self._load_file(files[0])
        else:
            super().dropEvent(a0)

    def _save(self) -> None:
        if self.quiet:
            return
        write_json(art(DATA), {"mode": self.mode.currentIndex(), "text": self.box.toPlainText()[:MOST]})

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._save()
        super().closeEvent(a0)
