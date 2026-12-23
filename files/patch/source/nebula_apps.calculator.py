"""The calculator: normal, scientific and converting, with a list of what you worked out before."""

import ast
import math
from collections.abc import Callable
from decimal import Decimal, localcontext
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from nebula_apps.look import Combo, NebulaWindow, button, label, mark, toast

UNITS: dict[str, dict[str, float]] = {
    "Length": {"Meter": 1, "Kilometer": 1000, "Centimeter": 0.01, "Millimeter": 0.001, "Inch": 0.0254, "Foot": 0.3048, "Yard": 0.9144, "Mile": 1609.344},
    "Weight": {"Kilogram": 1, "Gram": 0.001, "Tonne": 1000, "Pound": 0.45359237, "Ounce": 0.028349523125, "Stone": 6.35029318},
    "Temperature": {"Celsius": 0, "Fahrenheit": 0, "Kelvin": 0},
    "Data": {"Byte": 1, "Kilobyte": 1e3, "Megabyte": 1e6, "Gigabyte": 1e9, "Terabyte": 1e12, "Kibibyte": 1024, "Mebibyte": 1024**2, "Gibibyte": 1024**3, "Bit": 0.125, "Megabit": 125000, "Gigabit": 125000000},
    "Speed": {"Km per hour": 1 / 3.6, "Miles per hour": 0.44704, "Meters per second": 1, "Knot": 0.514444},
    "Time": {"Second": 1, "Minute": 60, "Hour": 3600, "Day": 86400, "Week": 604800, "Year": 31557600},
    "Area": {"Square meter": 1, "Square kilometer": 1e6, "Square foot": 0.09290304, "Acre": 4046.8564224, "Hectare": 10000},
    "Volume": {"Liter": 1, "Milliliter": 0.001, "Cubic meter": 1000, "US gallon": 3.785411784, "US cup": 0.2365882365, "Fluid ounce": 0.0295735295625},
}


class Math:
    """Works out what is typed. Only numbers and the functions in here, nothing else can run."""

    def __init__(self) -> None:
        self.degrees = True

    def work(self, text: str) -> float | Decimal:
        text = text.replace("\u00d7", "*").replace("\u00f7", "/").replace("\u2212", "-").replace("^", "**").replace("\u03c0", "pi").replace("\u221a", "sqrt").replace(",", ".")
        text = self._close(self._percent(text))
        if not text.strip() or len(text) > 300:
            raise ValueError
        return self._at(ast.parse(text, mode="eval").body)

    @staticmethod
    def _close(text: str) -> str:
        return text + ")" * max(0, text.count("(") - text.count(")"))

    @staticmethod
    def _percent(text: str) -> str:
        """200+10% is 220, like people expect."""
        import re

        text = re.sub(r"^(.*[\d.)])\s*([+-])\s*([\d.]+)%$", r"(\1)*(1\g<2>\3/100)", text)
        return re.sub(r"([\d.]+)%", r"(\1/100)", text)

    def _at(self, part: ast.AST) -> Any:
        if isinstance(part, ast.Constant) and isinstance(part.value, (int, float)) and not isinstance(part.value, bool):
            return Decimal(repr(part.value))
        if isinstance(part, ast.Name) and part.id in ("pi", "e"):
            return Decimal(repr(getattr(math, part.id)))
        if isinstance(part, ast.UnaryOp) and isinstance(part.op, (ast.USub, ast.UAdd)):
            number = self._at(part.operand)
            return -number if isinstance(part.op, ast.USub) else number
        if isinstance(part, ast.BinOp):
            a, b = self._at(part.left), self._at(part.right)
            if isinstance(part.op, ast.Pow):
                return self._power(a, b)
            for kind, do in ((ast.Add, a.__add__), (ast.Sub, a.__sub__), (ast.Mult, a.__mul__), (ast.Div, a.__truediv__), (ast.Mod, a.__mod__)):
                if isinstance(part.op, kind):
                    return do(b)
        if isinstance(part, ast.Call) and isinstance(part.func, ast.Name) and len(part.args) == 1 and not part.keywords:
            return self._function(part.func.id, self._at(part.args[0]))
        raise ValueError

    @staticmethod
    def _power(a: Decimal, b: Decimal) -> Decimal:
        if abs(b) > 5000:
            raise OverflowError
        return a**b

    def _function(self, name: str, x: Decimal) -> Decimal:
        turn: Callable[[float], float] = math.radians if self.degrees else float
        back: Callable[[float], float] = math.degrees if self.degrees else float
        if name == "sqrt":
            return x.sqrt()
        if name == "fact":
            if x != int(x) or not 0 <= x <= 500:
                raise ValueError
            return Decimal(math.factorial(int(x)))
        if name == "tan" and self.degrees and x % 180 == 90:
            raise ZeroDivisionError
        do: dict[str, Callable[[float], float]] = {
            "sin": lambda v: math.sin(turn(v)),
            "cos": lambda v: math.cos(turn(v)),
            "tan": lambda v: math.tan(turn(v)),
            "asin": lambda v: back(math.asin(v)),
            "acos": lambda v: back(math.acos(v)),
            "atan": lambda v: back(math.atan(v)),
            "log": math.log10,
            "ln": math.log,
            "abs": abs,
        }
        if name not in do:
            raise ValueError
        return Decimal(repr(round(do[name](float(x)), 14)))


def show(number: float | Decimal) -> str:
    with localcontext() as here:
        here.prec = 15
        value = +Decimal(number)
    if value == 0:
        return "0"
    if value.is_nan() or value.is_infinite():
        raise OverflowError
    if abs(value) >= Decimal("1e16") or abs(value) < Decimal("1e-9"):
        return f"{value.normalize():.10g}".replace("e+", "e")
    text = f"{value:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def convert(kind: str, value: float, a: str, b: str) -> float:
    if kind == "Temperature":
        celsius = {"Celsius": value, "Fahrenheit": (value - 32) * 5 / 9, "Kelvin": value - 273.15}[a]
        return {"Celsius": celsius, "Fahrenheit": celsius * 9 / 5 + 32, "Kelvin": celsius + 273.15}[b]
    return value * UNITS[kind][a] / UNITS[kind][b]


class Calculator(NebulaWindow):
    app_name, app_code = "Calculator", "\ue8ef"

    def __init__(self, _: str = ""):
        super().__init__("Calculator", (640, 600), (380, 480))
        self.math = Math()
        self.fresh = False
        whole = QVBoxLayout()
        whole.setContentsMargins(14, 0, 14, 14)
        whole.setSpacing(10)
        modes = QHBoxLayout()
        modes.setSpacing(4)
        self.modes = {}
        for name in ("Normal", "Scientific", "Convert"):
            self.modes[name] = button(name, lambda name=name: self.mode(name), "nav")
            modes.addWidget(self.modes[name])
        modes.addStretch(1)
        self.turn = button("Degrees", self._turn, "", "Degrees or radians")
        modes.addWidget(self.turn)
        whole.addLayout(modes)
        self.pages = QStackedWidget()
        whole.addWidget(self.pages, 1)

        sums = QWidget()
        both = QHBoxLayout(sums)
        both.setContentsMargins(0, 0, 0, 0)
        both.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(8)
        screen = QFrame()
        screen.setObjectName("card")
        lines = QVBoxLayout(screen)
        lines.setContentsMargins(16, 10, 16, 10)
        self.line = QLineEdit()
        self.line.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.line.setStyleSheet("background: transparent; border: none; font-size: 28px; font-weight: 700; padding: 2px 0;")
        self.line.setAccessibleName("Sum")
        self.line.textEdited.connect(self._typed)
        self.line.returnPressed.connect(self.equals)
        self.answer = label("", "dim")
        self.answer.setStyleSheet("font-size: 17px;")
        self.answer.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.answer.setMinimumHeight(24)
        lines.addWidget(self.line)
        lines.addWidget(self.answer)
        left.addWidget(screen)
        self.science = QWidget()
        grid = QGridLayout(self.science)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        extras = ("sin(", "cos(", "tan(", "log(", "ln(", "asin(", "acos(", "atan(", "fact(", "abs(", "\u03c0", "e", "^", "^2", "\u221a(")
        names = {"^": "x\u02b8", "^2": "x\u00b2", "fact(": "n!"}
        for index, text in enumerate(extras):
            grid.addWidget(button(names.get(text, text.rstrip("(")), lambda text=text: self.put(text)), index // 5, index % 5)
        left.addWidget(self.science)
        pad = QGridLayout()
        pad.setSpacing(6)
        keys = ("C", "(", ")", "\u00f7", "7", "8", "9", "\u00d7", "4", "5", "6", "\u2212", "1", "2", "3", "+", "%", "0", ".", "=")
        for index, text in enumerate(keys):
            action = {"C": self.clear, "=": self.equals}.get(text, lambda text=text: self.put(text))
            key = button(text, action, "calceq" if text == "=" else "calcop" if text in "C()\u00f7\u00d7\u2212+%" else "calc")
            key.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            key.setMinimumHeight(40)
            key.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pad.addWidget(key, index // 4, index % 4)
        left.addLayout(pad, 1)
        both.addLayout(left, 3)
        self.past = QScrollArea()
        self.past.setWidgetResizable(True)
        self.past.setMinimumWidth(170)
        inside = QWidget()
        self.past_list = QVBoxLayout(inside)
        self.past_list.setContentsMargins(0, 0, 6, 0)
        self.past_list.setSpacing(4)
        self.past_list.addWidget(label("Your sums show up here", "dim", True))
        self.past_list.addStretch(1)
        self.past.setWidget(inside)
        both.addWidget(self.past, 2)
        self.pages.addWidget(sums)

        self.units = QWidget()
        form = QVBoxLayout(self.units)
        form.setContentsMargins(0, 6, 0, 0)
        form.setSpacing(10)
        self.what = Combo()
        self.what.addItems(list(UNITS))
        self.what.currentTextChanged.connect(self._new_kind)
        form.addWidget(self.what)
        self.amount = QLineEdit("1")
        self.amount.setStyleSheet("font-size: 24px; font-weight: 700;")
        self.amount.setAccessibleName("Amount")
        self.amount.textChanged.connect(lambda _: self._convert())
        self.a, self.b = Combo(), Combo()
        for box in (self.a, self.b):
            box.currentTextChanged.connect(lambda _: self._convert())
        form.addWidget(self.amount)
        row = QHBoxLayout()
        row.addWidget(self.a, 1)
        row.addWidget(button("\ue8ab", self._swap, "tool", "Swap"))
        row.addWidget(self.b, 1)
        form.addLayout(row)
        self.turned = label("", "h1", True)
        self.turned.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addWidget(self.turned)
        form.addStretch(1)
        self.pages.addWidget(self.units)
        self.body.addLayout(whole, 1)
        self._new_kind("Length")
        self.mode("Normal")

    def mode(self, name: str) -> None:
        for key, part in self.modes.items():
            mark(part, key == name)
        self.pages.setCurrentIndex(1 if name == "Convert" else 0)
        self.science.setVisible(name == "Scientific")
        self.turn.setVisible(name == "Scientific")
        (self.amount if name == "Convert" else self.line).setFocus()

    def _turn(self) -> None:
        self.math.degrees = not self.math.degrees
        self.turn.setText("Degrees" if self.math.degrees else "Radians")
        self._typed()

    def put(self, text: str) -> None:
        if self.fresh and text[0] not in "+\u2212\u00d7\u00f7%^":
            self.line.clear()
        self.fresh = False
        self.line.insert(text)
        self.line.setFocus()
        self._typed()

    def clear(self) -> None:
        self.line.clear()
        self.answer.clear()

    def _typed(self, _: str = "") -> None:
        self.fresh = False
        try:
            self.answer.setText("= " + show(self.math.work(self.line.text())))
        except Exception:
            self.answer.clear()  # not finished typing yet

    def equals(self) -> None:
        text = self.line.text()
        if not text.strip():
            return
        try:
            result = show(self.math.work(text))
        except ZeroDivisionError:
            self.answer.setText("Cannot divide by zero")
            return
        except ArithmeticError as error:
            self.answer.setText("Cannot divide by zero" if "Zero" in type(error).__name__ else "That number is too big")
            return
        except Exception:
            self.answer.setText("Something is missing in this sum")
            return
        self.line.setText(result)
        self.answer.setText(text + " =")
        self.fresh = True
        if self.past_list.count() == 2 and (first := self.past_list.itemAt(0)) and not first.widget().objectName() == "past":  # type: ignore[union-attr]
            first.widget().hide()  # type: ignore[union-attr]
        old = button(f"{text}\n= {result}", lambda: self.put(result))
        old.setStyleSheet("text-align: right; padding: 7px 10px; font-weight: 400;")
        self.past_list.insertWidget(0, old)
        if self.past_list.count() > 42 and (last := self.past_list.takeAt(40)) and last.widget():
            last.widget().deleteLater()  # type: ignore[union-attr]

    def _new_kind(self, kind: str) -> None:
        for box, at in ((self.a, 0), (self.b, 1)):
            box.blockSignals(True)
            box.clear()
            box.addItems(list(UNITS[kind]))
            box.setCurrentIndex(at)
            box.blockSignals(False)
        self._convert()

    def _swap(self) -> None:
        a, b = self.a.currentIndex(), self.b.currentIndex()
        self.a.setCurrentIndex(b)
        self.b.setCurrentIndex(a)

    def _convert(self) -> None:
        try:
            value = convert(self.what.currentText(), float(self.math.work(self.amount.text())), self.a.currentText(), self.b.currentText())
            self.turned.setText(f"{show(float(f'{value:.12g}'))} {self.b.currentText().lower()}")
        except Exception:
            self.turned.setText("")

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Escape:
            self.clear()
        elif a0.key() == Qt.Key.Key_C and a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if board := QApplication.clipboard():
                board.setText(self.turned.text() if self.pages.currentIndex() else self.line.text())
            toast(self, "Copied")
        else:
            super().keyPressEvent(a0)
