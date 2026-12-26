"""Cipher lab: Caesar, ROT13, Atbash and Vigenere ciphers, both ways, made on this PC."""

from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QPlainTextEdit, QSplitter, QVBoxLayout, QWidget

from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "cipherlab.json"
MOST = 200_000
MODES = ("Caesar", "ROT13", "Atbash", "Vigenere")
SAMPLE = "Meet me by the old bridge at seven. Bring the map and a warm coat."


def caesar(text: str, shift: int, decode: bool = False) -> str:
    """Move every letter by shift places, keeping case and everything else."""
    step = int(shift) % 26
    if decode:
        step = -step
    out = []
    for ch in text or "":
        if ch.isascii() and ch.isalpha():
            base = 65 if ch.isupper() else 97
            out.append(chr((ord(ch) - base + step) % 26 + base))
        else:
            out.append(ch)
    return "".join(out)


def rot13(text: str) -> str:
    return caesar(text, 13)


def atbash(text: str) -> str:
    """Mirror the alphabet: A becomes Z, B becomes Y, and so on."""
    out = []
    for ch in text or "":
        if ch.isascii() and ch.isalpha():
            base = 65 if ch.isupper() else 97
            out.append(chr(base + 25 - (ord(ch) - base)))
        else:
            out.append(ch)
    return "".join(out)


def _key_letters(key: str) -> list[int]:
    values = [ord(ch.lower()) - 97 for ch in (key or "") if ch.isascii() and ch.isalpha()]
    if not values:
        raise ValueError("Type a key with letters for Vigenere, like LEMON.")
    return values


def vigenere(text: str, key: str, decode: bool = False) -> str:
    """Vigenere with a word key. Letters of the key repeat over the letters of the text."""
    values = _key_letters(key)
    out = []
    index = 0
    for ch in text or "":
        if ch.isascii() and ch.isalpha():
            shift = values[index % len(values)]
            if decode:
                shift = -shift
            base = 65 if ch.isupper() else 97
            out.append(chr((ord(ch) - base + shift) % 26 + base))
            index += 1
        else:
            out.append(ch)
    return "".join(out)


def convert(text: str, mode: str, shift: int = 3, key: str = "", decode: bool = False) -> tuple[str, int]:
    """The result and the number of letters changed, for the chosen cipher."""
    mode = (mode or "Caesar").lower()
    if mode == "caesar":
        result = caesar(text, shift, decode)
    elif mode == "rot13":
        result = rot13(text)
    elif mode == "atbash":
        result = atbash(text)
    elif mode in ("vigenere", "vigenère"):
        result = vigenere(text, key, decode)
    else:
        raise ValueError("Pick Caesar, ROT13, Atbash or Vigenere.")
    changed = sum(1 for ch in result if ch.isascii() and ch.isalpha())
    return result, changed


class CipherLab(NebulaWindow):
    app_name, app_code = "Cipher lab", "\ue72e"

    def __init__(self, _: str = ""):
        super().__init__("Cipher lab", (980, 650), (700, 450))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.quiet = True
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(9)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Cipher lab", "h2"))
        top.addStretch(1)
        top.addWidget(label("Caesar, ROT13, Atbash and Vigenere, both ways", "dim"))
        room.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(label("Cipher", "dim"))
        self.mode = Combo()
        self.mode.setAccessibleName("Cipher")
        for name in MODES:
            self.mode.addItem(name)
        self.mode.setMinimumWidth(120)
        row.addWidget(self.mode)
        self.shift_label = label("Shift", "dim")
        row.addWidget(self.shift_label)
        self.shift = Combo()
        self.shift.setAccessibleName("Caesar shift")
        for value in range(1, 26):
            self.shift.addItem(str(value))
        self.shift.setCurrentIndex(2)
        self.shift.setMinimumWidth(76)
        row.addWidget(self.shift)
        self.key_label = label("Key", "dim")
        row.addWidget(self.key_label)
        self.key = QLineEdit()
        self.key.setAccessibleName("Vigenere key")
        self.key.setPlaceholderText("Like LEMON")
        self.key.setMaximumWidth(150)
        self.key.setMinimumHeight(38)
        row.addWidget(self.key)
        row.addWidget(label("Direction", "dim"))
        self.direction = Combo()
        self.direction.setAccessibleName("Encode or decode")
        self.direction.addItem("Encode")
        self.direction.addItem("Decode")
        self.direction.setMinimumWidth(110)
        row.addWidget(self.direction)
        row.addStretch(1)
        room.addLayout(row)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(button("Sample", self._sample, "", "Fill the page with a sample"))
        actions.addWidget(button("Copy result", self._copy, "main", "Copy the result"))
        actions.addWidget(button("Clear", self._clear, "", "Clear both sides"))
        actions.addStretch(1)
        room.addLayout(actions)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        left = QWidget()
        left_box = QVBoxLayout(left)
        left_box.setContentsMargins(0, 0, 0, 0)
        left_box.setSpacing(6)
        left_box.addWidget(label("Input", "dim"))
        self.box = QPlainTextEdit()
        self.box.setPlaceholderText("Type or paste the text to change...")
        left_box.addWidget(self.box, 1)
        split.addWidget(left)

        right = QWidget()
        right_box = QVBoxLayout(right)
        right_box.setContentsMargins(0, 0, 0, 0)
        right_box.setSpacing(6)
        right_box.addWidget(label("Result", "dim"))
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText("The changed text appears here.")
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
        self.mode.setCurrentIndex(max(0, min(len(MODES) - 1, int(saved.get("mode", 0) or 0))))
        self.shift.setCurrentIndex(max(0, min(24, int(saved.get("shift", 3) or 3) - 1)))
        self.key.setText(str(saved.get("key") or "LEMON"))
        self.direction.setCurrentIndex(1 if saved.get("direction") == 1 else 0)
        self.box.setPlainText(str(saved.get("text") or SAMPLE))
        self._show_fields()
        self.box.textChanged.connect(self._soon)
        self.mode.currentIndexChanged.connect(self._changed)
        self.shift.currentIndexChanged.connect(self._changed)
        self.key.textChanged.connect(self._changed)
        self.direction.currentIndexChanged.connect(self._changed)
        self.quiet = False
        self._update()

    def _show_fields(self) -> None:
        mode = self.mode.currentIndex()
        caesar_mode = mode == 0
        vig = mode == 3
        self.shift_label.setVisible(caesar_mode)
        self.shift.setVisible(caesar_mode)
        self.key_label.setVisible(vig)
        self.key.setVisible(vig)
        self.direction.setEnabled(mode in (0, 3))

    def _changed(self, _: Any = None) -> None:
        self._show_fields()
        self._soon()

    def _soon(self) -> None:
        self.wait.start()

    def _update(self) -> None:
        text = self.box.toPlainText()
        mode = MODES[self.mode.currentIndex()]
        shift = self.shift.currentIndex() + 1
        key = self.key.text()
        decode = self.direction.currentIndex() == 1
        if not text.strip():
            self.output.clear()
            self.said.setStyleSheet("")
            self.said.setText("Type something on the left and the result appears here. Nothing leaves this PC.")
            return
        try:
            result, changed = convert(text, mode, shift, key, decode)
        except ValueError as error:
            self.output.clear()
            self.said.setStyleSheet("color: #ff8da1;")
            self.said.setText(str(error))
            return
        self.output.setPlainText(result)
        self.said.setStyleSheet("")
        what = f"{mode} {'decode' if decode else 'encode'}" if mode in ("Caesar", "Vigenere") else mode
        if mode == "Caesar":
            what += f", shift {shift}"
        elif mode == "Vigenere":
            what += f", key {key.strip() or key}"
        self.said.setText(f"{what} - {changed} letter{'s' if changed != 1 else ''} changed. Nothing leaves this PC.")

    def _sample(self) -> None:
        self.wait.stop()
        self.box.setPlainText(SAMPLE)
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
        toast(self, "Copied the result.")

    def _save(self) -> None:
        if self.quiet:
            return
        write_json(
            art(DATA),
            {
                "mode": self.mode.currentIndex(),
                "shift": self.shift.currentIndex() + 1,
                "key": self.key.text()[:120],
                "direction": self.direction.currentIndex(),
                "text": self.box.toPlainText()[:MOST],
            },
        )

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._save()
        super().closeEvent(a0)
