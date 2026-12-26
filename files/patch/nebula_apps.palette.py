"""Palette lab: color harmonies, tints, shades and CSS variables from one color."""

import random
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication, QColorDialog, QFrame, QHBoxLayout, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout

from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "palettelab.json"
MOST = 40
SCHEMES = ("Complementary", "Analogous", "Triadic", "Tetradic", "Split complementary", "Monochromatic")
HEX = set("0123456789abcdef")
MONO = "QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 13px; }"


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def norm_hex(text: str) -> str:
    """Reads #2eb4ff, 2eb4ff or #2bf and returns a lowercase #rrggbb color."""
    raw = str(text or "").strip().lower()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) == 3 and all(ch in HEX for ch in raw):
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6 or any(ch not in HEX for ch in raw):
        raise ValueError("Type a hex color like #2eb4ff or #2bf.")
    return "#" + raw


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    text = norm_hex(color)
    return int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16)


def rgb_to_hex(rgb: tuple[int, int, int] | list[int]) -> str:
    return "#" + "".join(f"{max(0, min(255, int(round(value)))):02x}" for value in rgb)


def rgb_to_hsl(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    """Hue in degrees, saturation and lightness from 0 to 1."""
    r, g, b = (value / 255.0 for value in rgb)
    high, low = max(r, g, b), min(r, g, b)
    light = (high + low) / 2.0
    spread = high - low
    if spread == 0:
        return 0.0, 0.0, light
    denom = 1.0 - abs(2.0 * light - 1.0)
    saturation = 0.0 if denom == 0 else spread / denom
    if high == r:
        hue = ((g - b) / spread) % 6
    elif high == g:
        hue = (b - r) / spread + 2
    else:
        hue = (r - g) / spread + 4
    return (hue * 60.0) % 360.0, saturation, light


def hsl_to_rgb(hue: float, saturation: float, light: float) -> tuple[int, int, int]:
    h = (hue % 360.0) / 360.0
    s = clamp(saturation)
    l = clamp(light)
    if s == 0:
        value = int(round(l * 255))
        return value, value, value
    q = l * (1 + s) if l < 0.5 else l + s - l * s
    p = 2 * l - q

    def part(t: float) -> float:
        t %= 1.0
        if t < 1 / 6:
            return p + (q - p) * 6 * t
        if t < 1 / 2:
            return q
        if t < 2 / 3:
            return p + (q - p) * (2 / 3 - t) * 6
        return p

    return tuple(int(round(part(h + offset) * 255)) for offset in (1 / 3, 0, -1 / 3))  # type: ignore[return-value]


def from_hsl(hue: float, saturation: float, light: float) -> str:
    return rgb_to_hex(hsl_to_rgb(hue, saturation, light))


def mix(first: str, second: str, amount: float = 0.5) -> str:
    """Blends two colors: 0 keeps the first, 1 gives the second."""
    a = hex_to_rgb(first)
    b = hex_to_rgb(second)
    share = clamp(float(amount))
    return rgb_to_hex([a[i] + (b[i] - a[i]) * share for i in range(3)])


def _luminance(color: str) -> float:
    parts = []
    for value in hex_to_rgb(color):
        c = value / 255.0
        parts.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast_ratio(first: str, second: str) -> float:
    a, b = _luminance(first), _luminance(second)
    high, low = max(a, b), min(a, b)
    return (high + 0.05) / (low + 0.05)


def text_on(color: str) -> str:
    """White or dark navy text, whichever reads better on this color."""
    base = norm_hex(color)
    return "#ffffff" if contrast_ratio(base, "#ffffff") >= contrast_ratio(base, "#07102a") else "#07102a"


def scheme(color: str, kind: str) -> list[str]:
    """The colors of a harmony. The base color is always at the middle or first spot."""
    base = norm_hex(color)
    wanted = str(kind or "").strip().lower()
    names = {name.lower(): name for name in SCHEMES}
    if wanted not in names:
        raise ValueError("Pick Complementary, Analogous, Triadic, Tetradic, Split complementary or Monochromatic.")
    kind = names[wanted]
    hue, saturation, light = rgb_to_hsl(hex_to_rgb(base))

    def turn(degrees: float, light_delta: float = 0.0, sat_delta: float = 0.0) -> str:
        return from_hsl((hue + degrees) % 360.0, clamp(saturation + sat_delta), clamp(light + light_delta, 0.04, 0.96))

    if kind == "Complementary":
        opposite = turn(180.0)
        return [base, opposite, mix(base, "#ffffff", 0.25), mix(opposite, "#ffffff", 0.25), mix(base, "#000000", 0.25)]
    if kind == "Analogous":
        return [turn(degrees) for degrees in (-30, -15, 0, 15, 30)]
    if kind == "Triadic":
        return [turn(degrees) for degrees in (0, 120, 240)]
    if kind == "Tetradic":
        return [turn(degrees) for degrees in (0, 90, 180, 270)]
    if kind == "Split complementary":
        return [turn(degrees) for degrees in (0, 150, 210)]
    return [from_hsl(hue, saturation, clamp(light + delta, 0.04, 0.96)) for delta in (-0.30, -0.15, 0.0, 0.15, 0.30)]


def tints_shades(color: str) -> list[str]:
    """Nine steps from dark to light, with the base color in the middle."""
    base = norm_hex(color)
    dark = [mix(base, "#000000", share) for share in (0.8, 0.6, 0.4, 0.2)]
    light = [mix(base, "#ffffff", share) for share in (0.2, 0.4, 0.6, 0.8)]
    return dark + [base] + light


def css_variables(colors: list[str], name: str = "Palette lab") -> str:
    lines = [f"/* {name} */", ":root {"]
    for index, color in enumerate(colors[:8], 1):
        lines.append(f"  --palette-{index}: {norm_hex(color)};")
    for index, variable in enumerate(("--a", "--b", "--c")):
        if index < len(colors):
            lines.append(f"  {variable}: {norm_hex(colors[index])};")
    lines.append("}")
    for index, color in enumerate(colors[:8], 1):
        lines.append(f".on-palette-{index} {{ color: {text_on(color)}; }}")
    return "\n".join(lines)


def palette_text(colors: list[str], kind: str = "", base: str = "") -> str:
    lines = [f"{kind or 'Palette'} from {norm_hex(base) if base else colors[0]}"]
    for color in colors:
        lines.append(f"{norm_hex(color)}  contrast on #04060f {contrast_ratio(color, '#04060f'):.2f}:1")
    return "\n".join(lines)


class PaletteLab(NebulaWindow):
    app_name, app_code = "Palette lab", "\ue790"

    def __init__(self, _: str = ""):
        super().__init__("Palette lab", (980, 760), (700, 560))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.quiet = True
        self.valid = False
        self.colors: list[str] = []
        self.kind = SCHEMES[1]
        self.base_color = "#2eb4ff"
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Palette lab", "h2"))
        top.addStretch(1)
        top.addWidget(label("Harmonies, tints and CSS from one color", "dim"))
        room.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(label("Base color", "dim"))
        self.entry = QLineEdit()
        self.entry.setAccessibleName("Base hex color")
        self.entry.setPlaceholderText("#2eb4ff")
        self.entry.setMaximumWidth(150)
        self.entry.setMinimumHeight(38)
        self.entry.setStyleSheet("QLineEdit { font-family: Consolas, 'Courier New', monospace; font-size: 15px; }")
        row.addWidget(self.entry)
        row.addWidget(button("Pick", self._pick, "", "Pick a color from a color wheel"))
        row.addWidget(label("Scheme", "dim"))
        self.scheme = Combo()
        self.scheme.setAccessibleName("Color scheme")
        for name in SCHEMES:
            self.scheme.addItem(name)
        self.scheme.setMinimumWidth(184)
        row.addWidget(self.scheme)
        row.addWidget(button("Surprise me", self._random, "", "Pick a random base color"))
        row.addWidget(button("Copy palette", self._copy_palette, "main", "Copy every color and its contrast ratio"))
        row.addWidget(button("Copy CSS", self._copy_css, "", "Copy the CSS variables"))
        row.addStretch(1)
        room.addLayout(row)

        self.preview = QFrame()
        self.preview.setObjectName("palettePreview")
        self.preview.setMinimumHeight(118)
        preview_box = QVBoxLayout(self.preview)
        preview_box.setContentsMargins(20, 16, 20, 16)
        preview_box.setSpacing(4)
        self.preview_title = label("Your palette, everywhere", "h2")
        self.preview_note = label("A bar, its windows and every app wear these colors.", "dim", True)
        preview_box.addWidget(self.preview_title)
        preview_box.addWidget(self.preview_note)
        preview_box.addStretch(1)
        room.addWidget(self.preview)

        room.addWidget(label("Color scheme", "dim"))
        swatch_row = QHBoxLayout()
        swatch_row.setSpacing(8)
        self.swatches: list[QPushButton] = []
        for index in range(5):
            made = QPushButton()
            made.setMinimumHeight(64)
            made.setCursor(Qt.CursorShape.PointingHandCursor)
            made.clicked.connect(lambda _=False, at=index: self._copy_swatch(at))
            self.swatches.append(made)
            swatch_row.addWidget(made, 1)
        room.addLayout(swatch_row)

        room.addWidget(label("Tints and shades", "dim"))
        tint_row = QHBoxLayout()
        tint_row.setSpacing(6)
        self.tints: list[QPushButton] = []
        for index in range(9):
            made = QPushButton()
            made.setMinimumHeight(48)
            made.setCursor(Qt.CursorShape.PointingHandCursor)
            made.clicked.connect(lambda _=False, at=index: self._copy_tint(at))
            self.tints.append(made)
            tint_row.addWidget(made, 1)
        room.addLayout(tint_row)

        room.addWidget(label("CSS variables", "dim"))
        self.css = QPlainTextEdit()
        self.css.setReadOnly(True)
        self.css.setStyleSheet(MONO)
        self.css.setMaximumHeight(180)
        self.css.setAccessibleName("CSS variables for the palette")
        room.addWidget(self.css, 1)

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
        entry = str(saved.get("color") or "#2eb4ff")
        try:
            entry = norm_hex(entry)
        except ValueError:
            entry = "#2eb4ff"
        self.entry.setText(entry)
        kind = str(saved.get("scheme") or "Analogous")
        self.scheme.setCurrentIndex(SCHEMES.index(kind) if kind in SCHEMES else 1)
        self.entry.textChanged.connect(self._soon)
        self.scheme.currentIndexChanged.connect(self._changed)
        self.quiet = False
        self._update()

    def _changed(self, _: Any = None) -> None:
        self._soon()

    def _soon(self) -> None:
        self.wait.start()

    def _swatch_style(self, color: str, small: bool = False) -> str:
        size = "11px" if small else "13px"
        padding = "8px 2px" if small else "14px 6px"
        return (
            f"QPushButton {{ background-color: {color}; color: {text_on(color)}; border: 1px solid rgba(255,255,255,0.18);"
            f" border-radius: 10px; padding: {padding}; font-family: Consolas, 'Courier New', monospace;"
            f" font-weight: 700; font-size: {size}; }}"
            "QPushButton:hover { border: 1px solid #ffffff; }"
        )

    def _update(self) -> None:
        try:
            color = norm_hex(self.entry.text())
        except ValueError as error:
            self.valid = False
            self.colors = []
            for made in self.swatches + self.tints:
                made.hide()
            self.css.clear()
            self.said.setStyleSheet("color: #ff8da1;")
            self.said.setText(str(error))
            return
        self.valid = True
        self.base_color = color
        self.kind = SCHEMES[self.scheme.currentIndex()]
        try:
            colors = scheme(color, self.kind)
        except ValueError as error:
            self.said.setStyleSheet("color: #ff8da1;")
            self.said.setText(str(error))
            return
        self.colors = colors
        for index, made in enumerate(self.swatches):
            if index < len(colors):
                swatch = colors[index]
                made.show()
                made.setText(swatch.upper())
                made.setToolTip(f"Click to copy {swatch.upper()}")
                made.setStyleSheet(self._swatch_style(swatch))
            else:
                made.hide()
        shades = tints_shades(color)
        for index, made in enumerate(self.tints):
            swatch = shades[index]
            made.setText(swatch.upper())
            made.setToolTip(f"Click to copy {swatch.upper()}")
            made.setStyleSheet(self._swatch_style(swatch, True))
        first, second = colors[0], colors[min(1, len(colors) - 1)]
        self.preview.setStyleSheet(
            f"QFrame#palettePreview {{ border-radius: 14px; border: 1px solid rgba(255,255,255,0.16);"
            f" background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {first}, stop:1 {second}); }}"
        )
        self.preview_title.setStyleSheet(f"color: {text_on(first)}; background: transparent;")
        self.preview_note.setStyleSheet(f"color: {text_on(first)}; background: transparent;")
        self.preview_title.setText(f"{self.kind} palette from {color.upper()}")
        self.preview_note.setText(f"{len(colors)} scheme colors and 9 tints and shades. Click any swatch to copy it.")
        self.css.setPlainText(css_variables(colors, f"{self.kind} from {color.upper()}"))
        self.said.setStyleSheet("")
        self.said.setText(f"{self.kind} - {len(colors)} colors. Base contrast on #04060f is {contrast_ratio(color, '#04060f'):.2f}:1. Nothing leaves this PC.")

    def _pick(self) -> None:
        start = QColor(self.base_color if self.valid else "#2eb4ff")
        chosen = QColorDialog.getColor(start, self, "Pick a base color")
        if chosen.isValid():
            self.wait.stop()
            self.entry.setText(chosen.name().lower())
            self._update()

    def _random(self) -> None:
        self.wait.stop()
        color = f"#{random.randint(0, 0xFFFFFF):06x}"
        self.entry.setText(color)
        self._update()
        toast(self, f"New base color {color.upper()}.")

    def _copy_swatch(self, index: int) -> None:
        if 0 <= index < len(self.colors):
            QApplication.clipboard().setText(self.colors[index].upper())
            toast(self, f"Copied {self.colors[index].upper()}.")

    def _copy_tint(self, index: int) -> None:
        shades = tints_shades(self.base_color)
        if 0 <= index < len(shades):
            QApplication.clipboard().setText(shades[index].upper())
            toast(self, f"Copied {shades[index].upper()}.")

    def _copy_palette(self) -> None:
        if not self.valid or not self.colors:
            toast(self, "Fix the base color first.")
            return
        QApplication.clipboard().setText(palette_text(self.colors, self.kind, self.base_color))
        toast(self, f"Copied {len(self.colors)} colors.")

    def _copy_css(self) -> None:
        text = self.css.toPlainText()
        if not text:
            toast(self, "Fix the base color first.")
            return
        QApplication.clipboard().setText(text)
        toast(self, "Copied the CSS variables.")

    def _save(self) -> None:
        if self.quiet:
            return
        write_json(
            art(DATA),
            {
                "color": self.entry.text()[:MOST],
                "scheme": SCHEMES[self.scheme.currentIndex()],
            },
        )

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._save()
        super().closeEvent(a0)
