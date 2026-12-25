"""Units: changes lengths, weights, temperatures, data, time, area, volume and speed."""

from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

LINEAR: dict[str, dict[str, float]] = {
    "Length": {
        "Millimeter": 0.001,
        "Centimeter": 0.01,
        "Meter": 1.0,
        "Kilometer": 1000.0,
        "Inch": 0.0254,
        "Foot": 0.3048,
        "Yard": 0.9144,
        "Mile": 1609.344,
        "Nautical mile": 1852.0,
    },
    "Weight": {
        "Milligram": 0.000001,
        "Gram": 0.001,
        "Kilogram": 1.0,
        "Tonne": 1000.0,
        "Ounce": 0.028349523125,
        "Pound": 0.45359237,
        "Stone": 6.35029318,
        "US ton": 907.18474,
    },
    "Data": {
        "Bit": 0.125,
        "Byte": 1.0,
        "Kilobyte (1000 B)": 1000.0,
        "Megabyte": 1000000.0,
        "Gigabyte": 1000000000.0,
        "Terabyte": 1000000000000.0,
        "Kibibyte (1024 B)": 1024.0,
        "Mebibyte": 1048576.0,
        "Gibibyte": 1073741824.0,
        "Tebibyte": 1099511627776.0,
    },
    "Time": {
        "Millisecond": 0.001,
        "Second": 1.0,
        "Minute": 60.0,
        "Hour": 3600.0,
        "Day": 86400.0,
        "Week": 604800.0,
        "Month (30 days)": 2592000.0,
        "Year (365 days)": 31536000.0,
    },
    "Area": {
        "Square millimeter": 0.000001,
        "Square centimeter": 0.0001,
        "Square meter": 1.0,
        "Hectare": 10000.0,
        "Square kilometer": 1000000.0,
        "Square inch": 0.00064516,
        "Square foot": 0.09290304,
        "Square yard": 0.83612736,
        "Acre": 4046.8564224,
        "Square mile": 2589988.110336,
    },
    "Volume": {
        "Milliliter": 0.001,
        "Liter": 1.0,
        "Cubic meter": 1000.0,
        "Teaspoon (US)": 0.00492892159375,
        "Tablespoon (US)": 0.01478676478125,
        "Fluid ounce (US)": 0.0295735295625,
        "Cup (US)": 0.2365882365,
        "Pint (US)": 0.473176473,
        "Quart (US)": 0.946352946,
        "Gallon (US)": 3.785411784,
    },
    "Speed": {
        "Meter per second": 1.0,
        "Kilometer per hour": 0.2777777777777778,
        "Mile per hour": 0.44704,
        "Knot": 0.5144444444444445,
        "Foot per second": 0.3048,
    },
}
TEMPERATURE = ("Celsius", "Fahrenheit", "Kelvin")
KINDS = (*LINEAR, "Temperature")
DEFAULTS = {
    "Length": ("Meter", "Foot"),
    "Weight": ("Kilogram", "Pound"),
    "Temperature": ("Celsius", "Fahrenheit"),
    "Data": ("Megabyte", "Mebibyte"),
    "Time": ("Hour", "Minute"),
    "Area": ("Square meter", "Square foot"),
    "Volume": ("Liter", "Gallon (US)"),
    "Speed": ("Kilometer per hour", "Mile per hour"),
}


def convert(kind: str, value: float, source: str, target: str) -> float:
    if kind == "Temperature":
        kelvin = {
            "Celsius": value + 273.15,
            "Fahrenheit": (value - 32.0) * 5.0 / 9.0 + 273.15,
            "Kelvin": value,
        }[source]
        return {
            "Celsius": kelvin - 273.15,
            "Fahrenheit": (kelvin - 273.15) * 9.0 / 5.0 + 32.0,
            "Kelvin": kelvin,
        }[target]
    table = LINEAR[kind]
    return value * table[source] / table[target]


def number(text: str) -> float | None:
    text = text.strip().replace(",", "").replace("_", "").replace(" ", "")
    if not text:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    if value != value or value in (float("inf"), float("-inf")):
        return None
    return value


def pretty(value: float) -> str:
    if value != value or value in (float("inf"), float("-inf")):
        return "Not a number"
    if value == 0:
        return "0"
    size = abs(value)
    if size >= 1e15 or size < 0.000001:
        return f"{value:.8g}"
    text = f"{value:,.8f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def raw(value: float) -> str:
    return f"{value:.10g}"


class Units(NebulaWindow):
    app_name, app_code = "Units", "\ue70f"

    def __init__(self, rest: str = ""):
        super().__init__("Units", (780, 660), (580, 520))
        found = read_json(art("units.json"), {})
        self.saved = found if isinstance(found, dict) else {}
        self.rows = []
        self.answer = ""
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("What to convert", "h2"))
        self.kind = Combo()
        self.kind.setAccessibleName("What kind of measure")
        for name in KINDS:
            self.kind.addItem(name)
        top.addWidget(self.kind)
        top.addStretch(1)
        self.swap = button("Swap units", self._swap, "", "Swap the two units")
        top.addWidget(self.swap)
        room.addLayout(top)

        amount_card = QFrame()
        amount_card.setObjectName("card")
        inside = QVBoxLayout(amount_card)
        inside.setContentsMargins(18, 12, 18, 14)
        inside.setSpacing(6)
        inside.addWidget(label("Amount", "dim"))
        row = QHBoxLayout()
        row.setSpacing(10)
        self.amount = QLineEdit("1")
        self.amount.setPlaceholderText("Type an amount, like 12.5")
        self.amount.setAccessibleName("Amount")
        self.amount.setMinimumHeight(40)
        self.amount.textChanged.connect(self._refresh)
        row.addWidget(self.amount, 1)
        self.source = Combo()
        self.source.setAccessibleName("From unit")
        self.source.setMinimumWidth(170)
        row.addWidget(self.source)
        inside.addLayout(row)
        room.addWidget(amount_card)

        result_card = QFrame()
        result_card.setObjectName("card")
        inside = QVBoxLayout(result_card)
        inside.setContentsMargins(18, 12, 18, 14)
        inside.setSpacing(6)
        inside.addWidget(label("Result", "dim"))
        row = QHBoxLayout()
        row.setSpacing(10)
        self.result = label("1", "h1", True)
        self.result.setMinimumHeight(40)
        self.result.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        row.addWidget(self.result, 1)
        self.target = Combo()
        self.target.setAccessibleName("To unit")
        self.target.setMinimumWidth(170)
        row.addWidget(self.target)
        inside.addLayout(row)
        room.addWidget(result_card)

        tools = QHBoxLayout()
        tools.setSpacing(8)
        self.note = label("", "dim", True)
        tools.addWidget(self.note, 1)
        self.copy_button = button("Copy result", self._copy)
        tools.addWidget(self.copy_button)
        room.addLayout(tools)

        room.addWidget(label("The same amount in other units", "h3"))
        area = QScrollArea()
        area.setWidgetResizable(True)
        holder = QWidget()
        self.others = QGridLayout(holder)
        self.others.setContentsMargins(2, 2, 8, 2)
        self.others.setHorizontalSpacing(12)
        self.others.setVerticalSpacing(5)
        area.setWidget(holder)
        area.setMinimumHeight(150)
        room.addWidget(area, 1)

        self.body.addLayout(room, 1)

        # Restore what was last chosen
        kind = str(self.saved.get("kind", ""))
        self.kind.setCurrentText(kind if kind in KINDS else "Length")
        self.kind.currentTextChanged.connect(self._kind_changed)
        self.source.currentTextChanged.connect(self._unit_changed)
        self.target.currentTextChanged.connect(self._unit_changed)
        self._fill_units()
        if rest.strip() and number(rest) is not None:
            self.amount.setText(rest.strip())
        self._refresh()

    def go(self, rest: str) -> None:
        if rest.strip() and number(rest) is not None:
            self.amount.setText(rest.strip())
            self.amount.setFocus()
            self.amount.selectAll()

    def _units(self) -> tuple[str, ...]:
        kind = self.kind.currentText()
        return TEMPERATURE if kind == "Temperature" else tuple(LINEAR[kind])

    def _fill_units(self) -> None:
        units = self._units()
        source = str(self.saved.get("source", ""))
        target = str(self.saved.get("target", ""))
        defaults = DEFAULTS.get(self.kind.currentText(), ())
        pick_source = source if source in units else (defaults[0] if defaults and defaults[0] in units else units[0])
        if target in units and target != pick_source:
            pick_target = target
        elif defaults and len(defaults) > 1 and defaults[1] in units and defaults[1] != pick_source:
            pick_target = defaults[1]
        else:
            pick_target = next((name for name in units if name != pick_source), units[0])
        self.source.blockSignals(True)
        self.target.blockSignals(True)
        self.source.clear()
        self.target.clear()
        for name in units:
            self.source.addItem(name)
            self.target.addItem(name)
        self.source.setCurrentText(pick_source)
        self.target.setCurrentText(pick_target)
        self.source.blockSignals(False)
        self.target.blockSignals(False)
        self._fill_others()

    def _fill_others(self) -> None:
        while self.others.count():
            item = self.others.takeAt(0)
            if widget := item.widget():
                widget.deleteLater()
        self.rows = []
        for row, name in enumerate(self._units()):
            self.others.addWidget(label(name, "dim"), row, 0)
            value = label("", "title")
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.others.addWidget(value, row, 1)
            self.rows.append((name, value))
        self.others.setColumnStretch(0, 1)

    def _kind_changed(self, _: str = "") -> None:
        self._fill_units()
        self._remember()
        self._refresh()

    def _unit_changed(self, _: str = "") -> None:
        self._remember()
        self._refresh()

    def _remember(self) -> None:
        self.saved = {
            "kind": self.kind.currentText(),
            "source": self.source.currentText(),
            "target": self.target.currentText(),
        }
        write_json(art("units.json"), self.saved)

    def _swap(self) -> None:
        source, target = self.source.currentText(), self.target.currentText()
        if not source or not target:
            return
        self.source.blockSignals(True)
        self.target.blockSignals(True)
        self.source.setCurrentText(target)
        self.target.setCurrentText(source)
        self.source.blockSignals(False)
        self.target.blockSignals(False)
        self._remember()
        self._refresh()

    def _copy(self) -> None:
        if not self.answer:
            toast(self, "Nothing to copy yet")
            return
        if board := QApplication.clipboard():
            board.setText(self.answer)
            toast(self, "Copied")

    def _refresh(self) -> None:
        kind = self.kind.currentText()
        source, target = self.source.currentText(), self.target.currentText()
        if not kind or not source or not target:
            return
        value = number(self.amount.text())
        if value is None:
            if self.amount.text().strip():
                self.result.setText("Type a number")
                self.note.setText("Only numbers, like 12 or 3.5, can be changed.")
            else:
                self.result.setText("—")
                self.note.setText("Type an amount above.")
            self.answer = ""
            for _, shown in self.rows:
                shown.setText("—")
            return
        try:
            answer = convert(kind, value, source, target)
        except (KeyError, ZeroDivisionError):
            self.result.setText("—")
            self.note.setText("Those two units could not be changed.")
            self.answer = ""
            return
        shown = pretty(answer)
        self.result.setText(f"{shown} {target}")
        self.answer = raw(answer)
        self.copy_button.setEnabled(True)
        self.note.setText(f"{pretty(value)} {source} = {shown} {target}")
        for name, field in self.rows:
            try:
                field.setText(pretty(convert(kind, value, source, name)))
            except (KeyError, ZeroDivisionError):
                field.setText("—")
