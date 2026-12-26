"""Gradient lab: multi-stop gradients, live preview and copy-ready CSS."""

import random
import re
from typing import Any

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QConicalGradient, QImage, QLinearGradient, QPainter, QPainterPath, QRadialGradient
from PyQt6.QtWidgets import QApplication, QColorDialog, QHBoxLayout, QLineEdit, QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget

from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json
from nebula_apps.palette import contrast_ratio, hsl_to_rgb, mix, norm_hex, rgb_to_hex, rgb_to_hsl, text_on

DATA = "gradientlab.json"
MOST = 120
KINDS = ("Linear", "Radial", "Conic")
MONO = "QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 13px; }"
PRESETS = (
    ("Nebula", ("#2eb4ff", "#8a5ae0", "#ff2a55"), "Linear", 135),
    ("Sunset", ("#ffb347", "#ff5e62", "#7a1f6b"), "Linear", 120),
    ("Aurora", ("#9affd8", "#5ad0ff", "#7a6aff", "#ff5ad0"), "Linear", 45),
    ("Ocean", ("#0b3d91", "#1e88e5", "#7fe7ff"), "Radial", 0),
    ("Ember", ("#2a0a0a", "#ff5e3a", "#ffd27a"), "Radial", 0),
    ("Candy", ("#ff9de2", "#b388ff", "#7ad7ff"), "Linear", 160),
    ("Mint", ("#d9fff2", "#6ee7b7", "#0f766e"), "Linear", 90),
    ("Midnight", ("#050816", "#1b2a6b", "#6a3dcf"), "Linear", 200),
    ("Tie-dye", ("#36aef8", "#8a5ae0", "#f62f5b", "#ffd166", "#36aef8"), "Conic", 0),
    ("Halo", ("#e8f1ff", "#7d9cff", "#241a5c"), "Conic", 90),
)
PRESET_NAMES = [entry[0] for entry in PRESETS] + ["Custom"]


def norm_angle(value: Any) -> int:
    """Accepts any whole number of degrees and wraps it into 0 to 359."""
    text = str(value if value is not None else 0).strip().lower().replace("deg", "").strip()
    if text in ("", "+", "-"):
        raise ValueError("Type an angle in degrees, like 135.")
    try:
        number = float(text)
    except ValueError:
        raise ValueError("Type an angle in degrees, like 135.") from None
    if number != int(number):
        number = round(number)
    return int(number) % 360


def parse_stops(text: str) -> list[str]:
    """Reads 2 to 6 hex colors separated by commas, spaces or semicolons."""
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("Type 2 to 6 hex colors like #2eb4ff, #8a5ae0, #ff2a55.")
    parts = [part for part in re.split(r"[\s,;]+", raw) if part]
    if len(parts) < 2:
        raise ValueError("A gradient needs at least two colors, like #2eb4ff, #ff2a55.")
    if len(parts) > 6:
        raise ValueError("Use up to six colors so the gradient stays readable.")
    colors = []
    for part in parts:
        try:
            colors.append(norm_hex(part))
        except ValueError:
            raise ValueError(f"'{part}' is not a hex color. Try #2eb4ff or #2bf.") from None
    return colors


def gradient_stops(stops: list[str], kind: str = "Linear") -> list[tuple[str, float]]:
    """Evenly spaced stops with the first at 0 and the last at 100 percent."""
    colors = [norm_hex(color) for color in stops]
    if len(colors) < 2:
        raise ValueError("A gradient needs at least two colors.")
    if kind == "Conic" and colors[-1] != colors[0]:
        colors.append(colors[0])
    count = len(colors)
    return [(color, round(index * 100.0 / (count - 1), 4)) for index, color in enumerate(colors)]


def gradient_css(stops: list[str], kind: str = "Linear", angle: int = 135) -> str:
    """The value for a CSS background-image property, for Linear, Radial or Conic."""
    style = kind if kind in KINDS else "Linear"
    turn = norm_angle(angle)
    parts = [f"{color} {str(round(percent)).rstrip()}%" if float(percent).is_integer() else f"{color} {percent:g}%" for color, percent in gradient_stops(stops, style)]
    if style == "Radial":
        return f"radial-gradient(circle at 50% 50%, {', '.join(parts)})"
    if style == "Conic":
        return f"conic-gradient(from {turn}deg at 50% 50%, {', '.join(parts)})"
    return f"linear-gradient({turn}deg, {', '.join(parts)})"


def css_block(stops: list[str], kind: str = "Linear", angle: int = 135, selector: str = ".gradient") -> str:
    """A complete CSS rule with a comment naming the style and angle."""
    style = kind if kind in KINDS else "Linear"
    turn = norm_angle(angle)
    lines = [f"/* Gradient lab - {style.lower()}, {turn}deg */", f"{selector} {{", f"  background: {gradient_css(stops, style, turn)};", "}"]
    return "\n".join(lines)


def reverse_stops(stops: list[str]) -> list[str]:
    return list(reversed([norm_hex(color) for color in stops]))


def random_stops(rng: random.Random | None = None) -> list[str]:
    """Three pleasant colors spaced around the hue wheel."""
    picker = rng or random
    start = picker.uniform(0, 360)
    gap = picker.uniform(70, 140)
    made = []
    for index in range(3):
        hue = (start + index * gap + picker.uniform(-14, 14)) % 360
        sat = picker.uniform(0.62, 0.92)
        light = picker.uniform(0.42, 0.68)
        made.append(rgb_to_hex(hsl_to_rgb(hue, sat, light)))
    return made


def gradient_report(stops: list[str], kind: str = "Linear", angle: int = 135) -> str:
    colors = [norm_hex(color) for color in stops]
    style = kind if kind in KINDS else "Linear"
    turn = norm_angle(angle)
    lines = [f"{style} gradient, {turn}deg, {len(colors)} colors"]
    for color, percent in gradient_stops(colors, style):
        lines.append(f"  {color}  at {percent:g}%  -  contrast on #04060f {contrast_ratio(color, '#04060f'):.2f}:1")
    lines += ["", gradient_css(colors, style, turn)]
    return "\n".join(lines)


def _stops_for_curve(stops: list[str]) -> list[str]:
    """Conic gradients repeat the first color at the end so they close without a seam."""
    colors = [norm_hex(color) for color in stops]
    if colors[-1] != colors[0]:
        colors.append(colors[0])
    return colors


def paint_gradient(painter: QPainter, rect: QRectF, stops: list[str], kind: str = "Linear", angle: int = 135) -> None:
    """Paints the gradient inside a rectangle, matching the CSS direction closely."""
    style = kind if kind in KINDS else "Linear"
    turn = norm_angle(angle)
    if style == "Conic":
        pairs = gradient_stops(stops, style)
        gradient: Any = QConicalGradient(QPointF(rect.center()), 90.0 - turn)
    elif style == "Radial":
        pairs = gradient_stops(stops, style)
        gradient = QRadialGradient(QPointF(rect.center()), max(rect.width(), rect.height()) / 2.0)
    else:
        pairs = gradient_stops(stops, style)
        import math

        radians = math.radians(turn)
        dx, dy = math.sin(radians), -math.cos(radians)
        half_w, half_h = rect.width() / 2.0, rect.height() / 2.0
        reach = abs(half_w * dx) + abs(half_h * dy)
        cx, cy = rect.center().x(), rect.center().y()
        gradient = QLinearGradient(QPointF(cx - dx * reach, cy - dy * reach), QPointF(cx + dx * reach, cy + dy * reach))
    for color, percent in pairs:
        gradient.setColorAt(max(0.0, min(1.0, float(percent) / 100.0)), QColor(color))
    painter.fillRect(rect, QBrush(gradient))


def render_gradient_image(stops: list[str], kind: str = "Linear", angle: int = 135, width: int = 640, height: int = 320) -> QImage:
    """Paints a gradient into a standalone image; used by tests and exports."""
    image = QImage(max(1, int(width)), max(1, int(height)), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("#000000"))
    painter = QPainter(image)
    try:
        paint_gradient(painter, QRectF(0, 0, image.width(), image.height()), stops, kind, angle)
    finally:
        painter.end()
    return image


class GradientPreview(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.stops: list[str] = ["#2eb4ff", "#8a5ae0", "#ff2a55"]
        self.kind = "Linear"
        self.turn = 135
        self.setMinimumHeight(170)
        self.setAccessibleName("Gradient preview")

    def set_gradient(self, stops: list[str], kind: str, angle: int) -> None:
        self.stops, self.kind, self.turn = list(stops), kind, int(angle)
        self.update()

    def paintEvent(self, _: Any) -> None:
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
            path = QPainterPath()
            path.addRoundedRect(box, 14, 14)
            painter.setClipPath(path)
            paint_gradient(painter, box, self.stops, self.kind, self.turn)
            painter.setClipping(False)
            painter.setPen(QColor(255, 255, 255, 46))
            painter.drawRoundedRect(box, 14, 14)
        finally:
            painter.end()


class GradientLab(NebulaWindow):
    app_name, app_code = "Gradient lab", "\ue790"

    def __init__(self, _: str = ""):
        super().__init__("Gradient lab", (980, 760), (700, 560))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.quiet = True
        self.valid = False
        self.colors: list[str] = ["#2eb4ff", "#8a5ae0", "#ff2a55"]
        self.kind = "Linear"
        self.turn = 135
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Gradient lab", "h2"))
        top.addStretch(1)
        top.addWidget(label("Gradients, stops and CSS from your colors", "dim"))
        room.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(label("Colors", "dim"))
        self.entry = QLineEdit()
        self.entry.setAccessibleName("Gradient colors")
        self.entry.setPlaceholderText("#2eb4ff, #8a5ae0, #ff2a55")
        self.entry.setMinimumHeight(38)
        self.entry.setStyleSheet("QLineEdit { font-family: Consolas, 'Courier New', monospace; font-size: 14px; }")
        row.addWidget(self.entry, 1)
        row.addWidget(button("Add stop", self._add_stop, "", "Add another color, up to six"))
        row.addWidget(button("Remove stop", self._remove_stop, "", "Remove the last color"))
        row.addWidget(button("Reverse", self._reverse, "", "Flip the color order"))
        room.addLayout(row)

        swatch_row = QHBoxLayout()
        swatch_row.setSpacing(6)
        self.swatches: list[QPushButton] = []
        for index in range(6):
            made = QPushButton()
            made.setMinimumHeight(46)
            made.setCursor(Qt.CursorShape.PointingHandCursor)
            made.clicked.connect(lambda _=False, at=index: self._pick_stop(at))
            self.swatches.append(made)
            swatch_row.addWidget(made, 1)
        room.addLayout(swatch_row)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        row2.addWidget(label("Style", "dim"))
        self.kind_box = Combo()
        self.kind_box.setAccessibleName("Gradient style")
        for name in KINDS:
            self.kind_box.addItem(name)
        self.kind_box.setMinimumWidth(120)
        row2.addWidget(self.kind_box)
        row2.addWidget(label("Angle", "dim"))
        self.angle = QSpinBox()
        self.angle.setAccessibleName("Gradient angle in degrees")
        self.angle.setRange(-360, 360)
        self.angle.setSingleStep(15)
        self.angle.setSuffix(" deg")
        self.angle.setMinimumHeight(36)
        row2.addWidget(self.angle)
        row2.addWidget(label("Preset", "dim"))
        self.preset = Combo()
        self.preset.setAccessibleName("Gradient preset")
        for name in PRESET_NAMES:
            self.preset.addItem(name)
        self.preset.setMinimumWidth(150)
        row2.addWidget(self.preset)
        row2.addWidget(button("Surprise me", self._random, "", "Make a random three-color gradient"))
        row2.addWidget(button("Copy CSS", self._copy_css, "main", "Copy the CSS rule for this gradient"))
        row2.addStretch(1)
        room.addLayout(row2)

        self.preview = GradientPreview()
        room.addWidget(self.preview)

        room.addWidget(label("CSS", "dim"))
        self.css = QPlainTextEdit()
        self.css.setReadOnly(True)
        self.css.setStyleSheet(MONO)
        self.css.setMaximumHeight(150)
        self.css.setAccessibleName("CSS for the gradient")
        room.addWidget(self.css)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        foot.addWidget(button("Copy stops", self._copy_stops, "", "Copy the hex colors and their positions"))
        foot.addWidget(button("Copy colors", self._copy_colors, "", "Copy only the hex colors"))
        self.said = label("", "dim", True)
        foot.addWidget(self.said, 1)
        room.addLayout(foot)
        self.body.addLayout(room, 1)

        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(110)
        self.wait.timeout.connect(self._update)
        self.entry.textChanged.connect(self._soon)
        self.kind_box.currentIndexChanged.connect(self._changed)
        self.angle.valueChanged.connect(self._changed)
        self.preset.currentIndexChanged.connect(self._preset_changed)
        saved_stops = saved.get("stops")
        if isinstance(saved_stops, (list, tuple)) and 2 <= len(saved_stops) <= 6:
            try:
                self.colors = [norm_hex(color) for color in saved_stops]
            except ValueError:
                self.colors = ["#2eb4ff", "#8a5ae0", "#ff2a55"]
        kind = str(saved.get("kind") or "Linear")
        self.kind = kind if kind in KINDS else "Linear"
        try:
            self.turn = norm_angle(saved.get("angle") if saved.get("angle") is not None else 135)
        except ValueError:
            self.turn = 135
        self.entry.setText(", ".join(self.colors))
        self.kind_box.setCurrentIndex(KINDS.index(self.kind))
        self.angle.setValue(self.turn)
        self.preset.setCurrentIndex(len(PRESET_NAMES) - 1)
        self.quiet = False
        self._update()

    def _changed(self, _: Any = None) -> None:
        self._soon()

    def _soon(self) -> None:
        self.wait.start()

    def _sync_preset(self) -> None:
        self.preset.blockSignals(True)
        found = len(PRESET_NAMES) - 1
        for index, (_, colors, kind, angle) in enumerate(PRESETS):
            if kind == self.kind and norm_angle(angle) == self.turn and tuple(colors) == tuple(self.colors):
                found = index
                break
        self.preset.setCurrentIndex(found)
        self.preset.blockSignals(False)

    def _preset_changed(self, _: Any = None) -> None:
        index = self.preset.currentIndex()
        if index < 0 or index >= len(PRESETS):
            return
        self.wait.stop()
        _, colors, kind, angle = PRESETS[index]
        self.entry.setText(", ".join(colors))
        self.kind_box.setCurrentIndex(KINDS.index(kind))
        self.angle.setValue(angle)
        self._update()

    def _swatch_style(self, color: str) -> str:
        return (
            f"QPushButton {{ background-color: {color}; color: {text_on(color)}; border: 1px solid rgba(255,255,255,0.18);"
            " border-radius: 10px; padding: 8px 4px; font-family: Consolas, 'Courier New', monospace; font-weight: 700; font-size: 12px; }"
            "QPushButton:hover { border: 1px solid #ffffff; }"
        )

    def _update(self) -> None:
        try:
            colors = parse_stops(self.entry.text())
        except ValueError as error:
            self.valid = False
            self.css.clear()
            self.said.setStyleSheet("color: #ff8da1;")
            self.said.setText(str(error))
            return
        self.colors = colors
        self.kind = KINDS[self.kind_box.currentIndex()]
        try:
            self.turn = norm_angle(self.angle.value())
        except ValueError:
            self.turn = 0
        self.valid = True
        for index, made in enumerate(self.swatches):
            if index < len(colors):
                color = colors[index]
                made.show()
                made.setText(color.upper())
                made.setToolTip(f"Click to change color {index + 1}: {color.upper()}")
                made.setStyleSheet(self._swatch_style(color))
            else:
                made.hide()
        self.preview.set_gradient(colors, self.kind, self.turn)
        self.css.setPlainText(css_block(colors, self.kind, self.turn))
        self._sync_preset()
        self.said.setStyleSheet("")
        self.said.setText(f"{self.kind} - {len(colors)} colors - {self.turn} deg. Nothing leaves this PC.")

    def _pick_stop(self, index: int) -> None:
        if index >= len(self.colors):
            return
        chosen = QColorDialog.getColor(QColor(self.colors[index]), self, f"Pick color {index + 1}")
        if chosen.isValid():
            self.wait.stop()
            colors = list(self.colors)
            colors[index] = chosen.name().lower()
            self.entry.setText(", ".join(colors))
            self._update()

    def _add_stop(self) -> None:
        self.wait.stop()
        self._update()
        if not self.valid:
            return
        if len(self.colors) >= 6:
            toast(self, "A gradient can have up to six colors.")
            return
        colors = list(self.colors)
        if len(colors) >= 2:
            fresh = mix(colors[-2], colors[-1], 0.5)
        else:
            fresh = "#ffffff"
        colors.append(fresh)
        self.entry.setText(", ".join(colors))
        self._update()
        toast(self, f"Added {fresh.upper()}.")

    def _remove_stop(self) -> None:
        self.wait.stop()
        self._update()
        if not self.valid:
            return
        if len(self.colors) <= 2:
            toast(self, "A gradient needs at least two colors.")
            return
        colors = list(self.colors[:-1])
        self.entry.setText(", ".join(colors))
        self._update()

    def _reverse(self) -> None:
        self.wait.stop()
        self._update()
        if not self.valid:
            return
        self.entry.setText(", ".join(reverse_stops(self.colors)))
        self._update()

    def _random(self) -> None:
        self.wait.stop()
        colors = random_stops()
        self.entry.setText(", ".join(colors))
        self._update()
        toast(self, "New gradient colors.")

    def _copy_css(self) -> None:
        text = self.css.toPlainText()
        if not self.valid or not text:
            toast(self, "Fix the colors first.")
            return
        QApplication.clipboard().setText(text)
        toast(self, "Copied the gradient CSS.")

    def _copy_stops(self) -> None:
        if not self.valid:
            toast(self, "Fix the colors first.")
            return
        lines = [f"{color} {percent:g}%" for color, percent in gradient_stops(self.colors, self.kind)]
        QApplication.clipboard().setText("\n".join(lines))
        toast(self, f"Copied {len(lines)} stops.")

    def _copy_colors(self) -> None:
        if not self.valid:
            toast(self, "Fix the colors first.")
            return
        text = ", ".join(self.colors)
        QApplication.clipboard().setText(text)
        toast(self, f"Copied {len(self.colors)} colors.")

    def _save(self) -> None:
        if self.quiet:
            return
        write_json(art(DATA), {"stops": self.colors[:6], "kind": self.kind, "angle": int(self.angle.value())})

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._save()
        super().closeEvent(a0)
