"""Vision lab: see any color through color blindness and keep text readable."""

import random
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication, QColorDialog, QFrame, QHBoxLayout, QLineEdit, QVBoxLayout

from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "visionlab.json"
KINDS = ("Protanopia", "Deuteranopia", "Tritanopia", "Achromatopsia")
STRENGTHS = (("Full", 1.0), ("Moderate", 0.75), ("Mild", 0.5))
MATRICES: dict[str, tuple[tuple[float, float, float], ...]] = {
    "Protanopia": ((0.56667, 0.43333, 0.0), (0.55833, 0.44167, 0.0), (0.0, 0.24167, 0.75833)),
    "Deuteranopia": ((0.625, 0.375, 0.0), (0.7, 0.3, 0.0), (0.0, 0.3, 0.7)),
    "Tritanopia": ((0.95, 0.05, 0.0), (0.0, 0.43333, 0.56667), (0.0, 0.475, 0.525)),
    "Achromatopsia": ((0.2126, 0.7152, 0.0722), (0.2126, 0.7152, 0.0722), (0.2126, 0.7152, 0.0722)),
}
DARK_TEXT = "#0b1124"
LIGHT_TEXT = "#ffffff"


def normalize_hex(text: str) -> str:
    """Reads #2eb4ff, 2eb4ff or #2bf and returns a lowercase #rrggbb color."""
    raw = str(text or "").strip().lower()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) == 3 and all(ch in "0123456789abcdef" for ch in raw):
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6 or any(ch not in "0123456789abcdef" for ch in raw):
        raise ValueError("Type a hex color like #2eb4ff.")
    return "#" + raw


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    clean = normalize_hex(color)
    return int(clean[1:3], 16), int(clean[3:5], 16), int(clean[5:7], 16)


def rgb_to_hex(rgb: tuple[float, float, float] | list[float]) -> str:
    return "#" + "".join(f"{max(0, min(255, int(round(value)))):02x}" for value in rgb)


def simulate(color: str, kind: str, strength: float = 1.0) -> str:
    """Approximates how a color looks with one kind of color blindness. 1.0 is full, 0.5 is mild."""
    if kind not in KINDS:
        raise ValueError(f"Choose one of: {', '.join(KINDS)}.")
    if not isinstance(strength, (int, float)) or isinstance(strength, bool) or not 0.0 <= float(strength) <= 1.0:
        raise ValueError("Choose a strength between 0 and 1.")
    strength = float(strength)
    red, green, blue = hex_to_rgb(color)
    matrix = MATRICES[kind]
    original = (red, green, blue)
    made = []
    for row in range(3):
        full = matrix[row][0] * red + matrix[row][1] * green + matrix[row][2] * blue
        made.append(original[row] + (full - original[row]) * strength)
    return rgb_to_hex(made)


def simulate_all(color: str, strength: float = 1.0) -> dict[str, str]:
    clean = normalize_hex(color)
    return {"Original": clean, **{kind: simulate(clean, kind, strength) for kind in KINDS}}


def _channel(value: int) -> float:
    c = value / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(color: str) -> float:
    red, green, blue = hex_to_rgb(color)
    return 0.2126 * _channel(red) + 0.7152 * _channel(green) + 0.0722 * _channel(blue)


def contrast_ratio(first: str, second: str) -> float:
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def best_text(color: str) -> str:
    """White or dark text, whichever reads better on that color."""
    clean = normalize_hex(color)
    return LIGHT_TEXT if contrast_ratio(clean, LIGHT_TEXT) >= contrast_ratio(clean, DARK_TEXT) else DARK_TEXT


def contrast_summary(color: str) -> str:
    clean = normalize_hex(color)
    return f"white {contrast_ratio(clean, LIGHT_TEXT):.1f} · dark {contrast_ratio(clean, DARK_TEXT):.1f}"


class VisionLab(NebulaWindow):
    app_name, app_code = "Vision lab", "\ue7b3"

    def __init__(self, _: str = ""):
        super().__init__("Vision lab", (1060, 680), (760, 520))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.original = ""
        self.simulated: dict[str, str] = {}
        self.cards: dict[str, tuple[QFrame, Any, Any]] = {}
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Vision lab", "h2"))
        top.addWidget(label("How colors look with color blindness, and which text still reads", "dim"))
        room.addLayout(top)

        color_row = QHBoxLayout()
        color_row.setSpacing(8)
        color_row.addWidget(label("Color", "dim"))
        self.color = QLineEdit("#2eb4ff")
        self.color.setAccessibleName("Hex color to test")
        self.color.setMaximumWidth(190)
        self.color.setMinimumHeight(36)
        color_row.addWidget(self.color)
        color_row.addWidget(button("Random color", self._random, "", "Try a random hex color"))
        color_row.addWidget(button("Pick color", self._pick, "", "Pick a color from the color picker"))
        color_row.addWidget(label("Strength", "dim"))
        self.strength = Combo()
        self.strength.setAccessibleName("Color blindness strength")
        for name, value in STRENGTHS:
            self.strength.addItem(name, value)
        self.strength.setMinimumWidth(110)
        color_row.addWidget(self.strength)
        color_row.addWidget(button("Copy original", self._copy_original, "", "Copy the color you typed"))
        color_row.addWidget(button("Copy all", self._copy_all, "", "Copy the color and every simulated version"))
        color_row.addStretch(1)
        room.addLayout(color_row)

        rows_box = QVBoxLayout()
        rows_box.setSpacing(6)
        for name in ("Original", *KINDS):
            row = QHBoxLayout()
            row.setSpacing(12)
            title = label(name, "", False)
            title.setMinimumWidth(140)
            swatch = QFrame()
            swatch.setFixedSize(150, 38)
            swatch.setStyleSheet("border: 1px solid rgba(255,255,255,0.35); border-radius: 9px;")
            code = label("", "", False)
            code.setMinimumWidth(90)
            code.setStyleSheet("font-family: Consolas, 'Courier New', monospace; font-size: 14px;")
            info = label("", "dim", False)
            row.addWidget(title)
            row.addWidget(swatch)
            row.addWidget(code)
            row.addWidget(info, 1)
            rows_box.addLayout(row)
            self.cards[name] = (swatch, code, info)
        room.addLayout(rows_box)

        room.addWidget(label("Pick a color, or press Random color. Every row shows its hex code and how white and dark text read on it. Nothing leaves this PC.", "dim", True))
        self.said = label("Nothing leaves this PC.", "dim", True)
        room.addWidget(self.said)
        room.addStretch(1)
        self.body.addLayout(room, 1)

        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(250)
        self.wait.timeout.connect(self._remember)

        stored = saved.get("color")
        if isinstance(stored, str) and stored.strip():
            try:
                self.color.setText(normalize_hex(stored))
            except ValueError:
                pass
        strength = saved.get("strength")
        if isinstance(strength, (int, float)) and not isinstance(strength, bool):
            for index, (_, value) in enumerate(STRENGTHS):
                if abs(float(value) - float(strength)) < 0.01:
                    self.strength.setCurrentIndex(index)
                    break
        self.color.textChanged.connect(self._refresh)
        self.strength.currentIndexChanged.connect(self._refresh)
        self._refresh()

    def _refresh(self, _: Any = None) -> None:
        try:
            colors = simulate_all(self.color.text(), float(self.strength.currentData() or 1.0))
        except ValueError as error:
            self.said.setText(str(error))
            self.said.setStyleSheet("color: #ff8a9a;")
            return
        self.said.setStyleSheet("")
        self.said.setText("Nothing leaves this PC.")
        self.original = colors["Original"]
        self.simulated = {kind: colors[kind] for kind in KINDS}
        for name, (swatch, code, info) in self.cards.items():
            value = colors[name]
            swatch.setStyleSheet(f"background: {value}; border: 1px solid rgba(255,255,255,0.35); border-radius: 9px;")
            code.setText(value)
            info.setText(contrast_summary(value))
        self.wait.start()

    def _random(self) -> None:
        self.color.setText(f"#{random.SystemRandom().randrange(0x1000000):06x}")

    def _pick(self) -> None:
        start = QColor(self.original or "#2eb4ff")
        chosen = QColorDialog.getColor(start, self, "Pick a color")
        if chosen.isValid():
            self.color.setText(chosen.name())

    def _copy_original(self) -> None:
        if not self.original:
            toast(self, "Type a valid hex color first.")
            return
        QApplication.clipboard().setText(self.original)
        toast(self, f"Copied {self.original}.")
        self.said.setStyleSheet("")
        self.said.setText(f"Copied {self.original}.")

    def _copy_all(self) -> None:
        if not self.original:
            toast(self, "Type a valid hex color first.")
            return
        text = "\n".join([f"Original: {self.original}", *[f"{kind}: {self.simulated[kind]}" for kind in KINDS]])
        QApplication.clipboard().setText(text)
        toast(self, "Copied every color.")
        self.said.setStyleSheet("")
        self.said.setText("Copied the original and every simulated color.")

    def _remember(self) -> None:
        if self.original:
            write_json(art(DATA), {"color": self.original, "strength": float(self.strength.currentData() or 1.0)})

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._remember()
        super().closeEvent(a0)
