"""Contrast lab: WCAG contrast checks for text and background colors, with a live preview and a safe fix."""

import re
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout

from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "contrast.json"
HEX = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
PRESETS: tuple[tuple[str, str, str], ...] = (
    ("Body text on dark", "#eef2ff", "#0b1124"),
    ("Muted text on dark", "#aebadb", "#0b1124"),
    ("Blue link on dark", "#2eb4ff", "#04060f"),
    ("Black on white", "#000000", "#ffffff"),
    ("Low contrast warning", "#777777", "#ffffff"),
    ("Amber on navy", "#ffb020", "#0b1124"),
    ("Red on dark", "#ff2a55", "#04060f"),
)


def normalize_hex(text: str) -> str:
    """'#ABC', 'abc' or '#aabbcc' as a lowercase #rrggbb color."""
    raw = (text or "").strip()
    match = HEX.match(raw)
    if not match:
        raise ValueError(f"'{raw}' is not a hex color. Try #2eb4ff.")
    digits = match.group(1).lower()
    if len(digits) == 3:
        digits = "".join(ch * 2 for ch in digits)
    return "#" + digits


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    clean = normalize_hex(color)
    return int(clean[1:3], 16), int(clean[3:5], 16), int(clean[5:7], 16)


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(round(value)))) for value in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def _channel(value: int) -> float:
    c = value / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(color: str) -> float:
    """Relative luminance as WCAG defines it, from 0 for black to 1 for white."""
    r, g, b = hex_to_rgb(color)
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(foreground: str, background: str) -> float:
    first, second = luminance(foreground), luminance(background)
    high, low = max(first, second), min(first, second)
    return (high + 0.05) / (low + 0.05)


def grade(ratio: float) -> dict[str, Any]:
    return {
        "aa": ratio >= 4.5,
        "aaa": ratio >= 7.0,
        "aa_large": ratio >= 3.0,
        "aaa_large": ratio >= 4.5,
        "level": "AAA" if ratio >= 7.0 else "AA" if ratio >= 4.5 else "AA large" if ratio >= 3.0 else "Fail",
    }


def check(foreground: str, background: str) -> dict[str, Any]:
    fg, bg = normalize_hex(foreground), normalize_hex(background)
    ratio = contrast_ratio(fg, bg)
    return {"fg": fg, "bg": bg, "ratio": ratio, "ratio_text": f"{ratio:.2f}", "fg_rgb": hex_to_rgb(fg), "bg_rgb": hex_to_rgb(bg), **grade(ratio)}


def closest_pass(foreground: str, background: str, target: float = 4.5) -> str:
    """The closest mix of foreground toward white or black that reaches the target contrast."""
    start = hex_to_rgb(foreground)
    bg = normalize_hex(background)
    fg = normalize_hex(foreground)
    if contrast_ratio(fg, bg) >= target:
        return fg
    best: tuple[int, str] | None = None
    for goal in ((255, 255, 255), (0, 0, 0)):
        for step in range(1, 101):
            amount = step / 100
            mixed = tuple(round(value + (end - value) * amount) for value, end in zip(start, goal))
            candidate = rgb_to_hex(mixed)  # type: ignore[arg-type]
            if contrast_ratio(candidate, bg) >= target:
                if best is None or step < best[0]:
                    best = (step, candidate)
                break
    if best:
        return best[1]
    white, black = contrast_ratio("#ffffff", bg), contrast_ratio("#000000", bg)
    return "#ffffff" if white >= black else "#000000"


class ContrastLab(NebulaWindow):
    app_name, app_code = "Contrast lab", "\ue790"

    def __init__(self, _: str = ""):
        super().__init__("Contrast lab", (860, 590), (620, 450))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.info: dict[str, Any] | None = None
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Contrast lab", "h2"))
        top.addStretch(1)
        top.addWidget(label("Examples", "dim"))
        self.presets = Combo()
        self.presets.setAccessibleName("Contrast examples")
        self.presets.addItem("Choose one...")
        for name, _, _ in PRESETS:
            self.presets.addItem(name)
        self.presets.setMinimumWidth(210)
        self.presets.currentIndexChanged.connect(self._preset)
        top.addWidget(self.presets)
        room.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(label("Text", "dim"))
        self.fg_edit = QLineEdit()
        self.fg_edit.setPlaceholderText("#eef2ff")
        self.fg_edit.setAccessibleName("Text color")
        self.fg_edit.setMaximumWidth(120)
        self.fg_edit.setMinimumHeight(38)
        self.fg_edit.textChanged.connect(self._show)
        row.addWidget(self.fg_edit)
        self.fg_swatch = QLabel()
        self.fg_swatch.setFixedSize(34, 34)
        row.addWidget(self.fg_swatch)
        row.addSpacing(6)
        row.addWidget(label("Background", "dim"))
        self.bg_edit = QLineEdit()
        self.bg_edit.setPlaceholderText("#0b1124")
        self.bg_edit.setAccessibleName("Background color")
        self.bg_edit.setMaximumWidth(120)
        self.bg_edit.setMinimumHeight(38)
        self.bg_edit.textChanged.connect(self._show)
        row.addWidget(self.bg_edit)
        self.bg_swatch = QLabel()
        self.bg_swatch.setFixedSize(34, 34)
        row.addWidget(self.bg_swatch)
        row.addStretch(1)
        row.addWidget(button("Swap colors", self._swap, "", "Swap the text and background colors"))
        room.addLayout(row)

        self.preview = QLabel("The quick brown fox jumps over the lazy dog.\nSmall text at 14 px and large text at 24 px.")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(118)
        self.preview.setWordWrap(True)
        room.addWidget(self.preview)

        result = QHBoxLayout()
        result.setSpacing(10)
        self.ratio_label = label("", "big")
        self.verdict = label("", "h2")
        result.addWidget(self.ratio_label)
        result.addWidget(self.verdict)
        result.addStretch(1)
        result.addWidget(button("Fix text color", self._fix, "", "Find the closest text color that passes AA for normal text"))
        result.addWidget(button("Copy CSS", self._copy, "main", "Copy the colors as CSS"))
        room.addLayout(result)

        check_row = QHBoxLayout()
        check_row.setSpacing(12)
        self.checks: dict[str, QLabel] = {}
        for key, title in (
            ("aa", "Normal AA (4.5)"),
            ("aaa", "Normal AAA (7)"),
            ("aa_large", "Large AA (3)"),
            ("aaa_large", "Large AAA (4.5)"),
        ):
            column = QVBoxLayout()
            column.setSpacing(2)
            column.addWidget(label(title, "dim"))
            value = label("--", "h2")
            column.addWidget(value)
            self.checks[key] = value
            check_row.addLayout(column)
        check_row.addStretch(1)
        room.addLayout(check_row)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.said = label("Type two hex colors, like #eef2ff and #0b1124.", "dim", True)
        foot.addWidget(self.said, 1)
        room.addLayout(foot)
        self.body.addLayout(room, 1)

        self.fg_edit.setText(str(saved.get("fg") or "#eef2ff"))
        self.bg_edit.setText(str(saved.get("bg") or "#0b1124"))
        self._show()

    def _preset(self, index: int) -> None:
        if index <= 0 or index > len(PRESETS):
            return
        _, fg, bg = PRESETS[index - 1]
        self.fg_edit.setText(fg)
        self.bg_edit.setText(bg)
        self.presets.blockSignals(True)
        self.presets.setCurrentIndex(0)
        self.presets.blockSignals(False)
        self.fg_edit.setFocus()

    def _show(self) -> None:
        try:
            info = check(self.fg_edit.text(), self.bg_edit.text())
        except ValueError as error:
            self.info = None
            self.ratio_label.setText("Check the colors")
            self.verdict.setText("")
            for value in self.checks.values():
                value.setText("--")
                value.setStyleSheet("")
            self.preview.setStyleSheet("QLabel { border: 1px solid #202b4d; border-radius: 12px; padding: 16px; color: #aebadb; background-color: #0b1124; font-size: 16px; }")
            self.fg_swatch.setStyleSheet("background-color: #202b4d; border-radius: 9px;")
            self.bg_swatch.setStyleSheet("background-color: #202b4d; border-radius: 9px;")
            self.said.setStyleSheet("color: #ff8da1;")
            self.said.setText(str(error))
            return
        self.info = info
        self.said.setStyleSheet("")
        self.ratio_label.setText(f"{info['ratio']:.2f} : 1")
        self.verdict.setText(info["level"])
        level_color = "#8fe3b0" if info["aa"] else "#ffb020" if info["aa_large"] else "#ff8da1"
        self.verdict.setStyleSheet(f"color: {level_color};")
        for key, value in self.checks.items():
            passed = bool(info[key])
            value.setText("Pass" if passed else "Fail")
            value.setStyleSheet(f"color: {'#8fe3b0' if passed else '#ff8da1'};")
        self.preview.setStyleSheet(
            f"QLabel {{ background-color: {info['bg']}; color: {info['fg']}; border: 1px solid {info['fg']}; "
            f"border-radius: 12px; padding: 16px; font-size: 16px; }}"
        )
        self.fg_swatch.setStyleSheet(f"background-color: {info['fg']}; border: 1px solid #ffffff55; border-radius: 9px;")
        self.bg_swatch.setStyleSheet(f"background-color: {info['bg']}; border: 1px solid #ffffff55; border-radius: 9px;")
        self.said.setText(f"Text {info['fg']} on {info['bg']}. Aim for 4.5:1 for normal text and 3:1 for large text.")

    def _swap(self) -> None:
        fg, bg = self.fg_edit.text(), self.bg_edit.text()
        self.fg_edit.setText(bg)
        self.bg_edit.setText(fg)

    def _fix(self) -> None:
        if not self.info:
            toast(self, "Fix the colors first.")
            return
        if self.info["aa"]:
            toast(self, "This pair already passes AA for normal text.")
            return
        fixed = closest_pass(self.info["fg"], self.info["bg"], 4.5)
        self.fg_edit.setText(fixed)
        toast(self, f"Adjusted the text color to {fixed} so it passes AA.")

    def _copy(self) -> None:
        if not self.info:
            toast(self, "Fix the colors first.")
            return
        css = f"/* Contrast {self.info['ratio']:.2f} : 1 ({self.info['level']}) */\ncolor: {self.info['fg']};\nbackground-color: {self.info['bg']};\n"
        QApplication.clipboard().setText(css)
        toast(self, "Copied the CSS.")

    def _save(self) -> None:
        write_json(art(DATA), {"fg": self.fg_edit.text().strip(), "bg": self.bg_edit.text().strip()})

    def closeEvent(self, a0: Any) -> None:
        self._save()
        super().closeEvent(a0)
