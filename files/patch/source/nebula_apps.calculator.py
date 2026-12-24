"""The calculator: normal, scientific, converting, money, graphs, dates and numbers for programmers, with a list of what you worked out before."""

import ast
import math
from collections.abc import Callable
from decimal import Decimal, localcontext
from typing import Any

from PyQt6.QtCore import QDate, QLocale, QObject, Qt, pyqtSignal
from PyQt6.QtWidgets import QApplication, QDateEdit, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Combo, NebulaWindow, art, button, label, mark, read_json, toast, write_json

UNITS: dict[str, dict[str, float]] = {
    "Length": {"Meter": 1, "Kilometer": 1000, "Centimeter": 0.01, "Millimeter": 0.001, "Inch": 0.0254, "Foot": 0.3048, "Yard": 0.9144, "Mile": 1609.344},
    "Weight": {"Kilogram": 1, "Gram": 0.001, "Tonne": 1000, "Pound": 0.45359237, "Ounce": 0.028349523125, "Stone": 6.35029318},
    "Temperature": {"Celsius": 0, "Fahrenheit": 0, "Kelvin": 0},
    "Data": {"Byte": 1, "Kilobyte": 1e3, "Megabyte": 1e6, "Gigabyte": 1e9, "Terabyte": 1e12, "Kibibyte": 1024, "Mebibyte": 1024**2, "Gibibyte": 1024**3, "Bit": 0.125, "Megabit": 125000, "Gigabit": 125000000},
    "Speed": {"Km per hour": 1 / 3.6, "Miles per hour": 0.44704, "Meters per second": 1, "Knot": 0.514444},
    "Time": {"Second": 1, "Minute": 60, "Hour": 3600, "Day": 86400, "Week": 604800, "Year": 31557600},
    "Area": {"Square meter": 1, "Square kilometer": 1e6, "Square foot": 0.09290304, "Acre": 4046.8564224, "Hectare": 10000},
    "Volume": {"Liter": 1, "Milliliter": 0.001, "Cubic meter": 1000, "US gallon": 3.785411784, "US cup": 0.2365882365, "Fluid ounce": 0.0295735295625},
    "Energy": {"Joule": 1, "Kilojoule": 1000, "Calorie": 4.184, "Kilocalorie": 4184, "Watt hour": 3600, "Kilowatt hour": 3.6e6, "BTU": 1055.05585262},
    "Power": {"Watt": 1, "Kilowatt": 1000, "Horsepower": 745.69987158227022, "Metric horsepower": 735.49875},
    "Pressure": {"Bar": 1e5, "Psi": 6894.757293168, "Pascal": 1, "Hectopascal": 100, "Atmosphere": 101325, "Mm of mercury": 133.322387415},
    "Angle": {"Degree": 1, "Radian": 57.29577951308232, "Turn": 360, "Gradian": 0.9},
    "Fuel": {"Liters per 100 km": 0, "Miles per US gallon": 235.214583, "Miles per UK gallon": 282.480936, "Km per liter": 100},
}

CODES = {"USD": "US dollar", "EUR": "Euro", "GBP": "British pound", "JPY": "Japanese yen", "CAD": "Canadian dollar", "AUD": "Australian dollar", "CHF": "Swiss franc", "CNY": "Chinese yuan", "INR": "Indian rupee", "MXN": "Mexican peso", "BRL": "Brazilian real", "KRW": "Korean won", "SEK": "Swedish krona", "NOK": "Norwegian krone", "DKK": "Danish krone", "PLN": "Polish zloty", "CZK": "Czech koruna", "HUF": "Hungarian forint", "RON": "Romanian leu", "TRY": "Turkish lira", "NZD": "New Zealand dollar", "SGD": "Singapore dollar", "HKD": "Hong Kong dollar", "ZAR": "South African rand", "THB": "Thai baht", "PHP": "Philippine peso", "IDR": "Indonesian rupiah", "MYR": "Malaysian ringgit", "ILS": "Israeli shekel", "ISK": "Icelandic krona"}


def _money(saved: Any) -> str:
    """Puts what a currency is worth into the list, and says from which day."""
    rates = saved.get("rates") if isinstance(saved, dict) else None
    if not isinstance(rates, dict):
        return ""
    worth = {"USD": 1.0} | {code: 1 / rate for code, rate in rates.items() if isinstance(rate, (int, float)) and rate > 0}
    UNITS["Money"] = {f"{name} ({code})": worth[code] for code, name in CODES.items() if code in worth}
    return str(saved.get("date") or "")


UNITS["Money"] = {}


class _Rates(QObject):
    came = pyqtSignal(object)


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


def whole(text: str) -> int:
    """Whole numbers in any base, and the few things programmers do with them."""
    do: dict[type, Callable[[int, int], int]] = {
        ast.Add: lambda a, b: a + b,
        ast.Sub: lambda a, b: a - b,
        ast.Mult: lambda a, b: a * b,
        ast.FloorDiv: lambda a, b: a // b,
        ast.Div: lambda a, b: a // b,
        ast.Mod: lambda a, b: a % b,
        ast.BitAnd: lambda a, b: a & b,
        ast.BitOr: lambda a, b: a | b,
        ast.BitXor: lambda a, b: a ^ b,
        ast.LShift: lambda a, b: a << b if 0 <= b <= 128 else 1 // 0,
        ast.RShift: lambda a, b: a >> b if 0 <= b <= 128 else 1 // 0,
    }

    def at(part: ast.AST) -> int:
        if isinstance(part, ast.Constant) and type(part.value) is int:
            return part.value
        if isinstance(part, ast.UnaryOp) and isinstance(part.op, (ast.USub, ast.Invert)):
            return -at(part.operand) if isinstance(part.op, ast.USub) else ~at(part.operand)
        if isinstance(part, ast.BinOp) and type(part.op) in do:
            result = do[type(part.op)](at(part.left), at(part.right))
            if abs(result) >= 1 << 128:
                raise OverflowError
            return result
        raise ValueError

    if len(text) > 120:
        raise ValueError
    text = text.strip().replace("#", "0x")
    value = at(ast.parse(text, mode="eval").body)
    if abs(value) >= 1 << 128:
        raise OverflowError
    return value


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
    if kind == "Fuel":  # how much for a way, or how far with it: these are upside down to each other
        liters = value if not UNITS[kind][a] else UNITS[kind][a] / value if value else 0.0
        return liters if not UNITS[kind][b] else UNITS[kind][b] / liters if liters else 0.0
    return value * UNITS[kind][a] / UNITS[kind][b]


def loan(amount: float, percent: float, years: float) -> tuple[float, int]:
    """What you pay each month, the same every time, and how many months."""
    months, rate = max(1, round(years * 12)), percent / 1200
    return (amount * rate / (1 - (1 + rate) ** -months) if rate else amount / months), months


class Calculator(NebulaWindow):
    app_name, app_code = "Calculator", "\ue8ef"

    def __init__(self, rest: str = ""):
        super().__init__("Calculator", (720, 620), (560, 480))
        self.math = Math()
        self.fresh = False
        whole = QVBoxLayout()
        whole.setContentsMargins(14, 0, 14, 14)
        whole.setSpacing(10)
        modes = QHBoxLayout()
        modes.setSpacing(4)
        self.modes = {}
        for name in ("Normal", "Scientific", "Convert", "Graph", "Pay", "Dates", "Code"):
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
        self.from_ = label("", "dim", True)
        form.addWidget(self.from_)
        form.addStretch(1)
        self.pages.addWidget(self.units)
        self.pages.addWidget(self._dates())
        self.pages.addWidget(self._code())
        self.pages.addWidget(self._pay())
        self.graph: Any = None  # only made when you want it
        self.rates = _Rates()
        self.rates.came.connect(self._rates_came)
        self.body.addLayout(whole, 1)
        self._new_kind("Length")
        self.go(rest)

    def mode(self, name: str) -> None:
        for key, part in self.modes.items():
            mark(part, key == name)
        if name == "Graph" and self.graph is None:
            from nebula_apps.graph import Graph

            self.graph = Graph()
            self.pages.addWidget(self.graph)
        self.pages.setCurrentIndex({"Convert": 1, "Dates": 2, "Code": 3, "Pay": 4, "Graph": 5}.get(name, 0))
        self.science.setVisible(name == "Scientific")
        self.turn.setVisible(name == "Scientific")
        {"Convert": self.amount, "Dates": self.first, "Code": self.number, "Pay": self.bill, "Graph": self.graph.first if self.graph else self.line}.get(name, self.line).setFocus()

    def _dates(self) -> QWidget:
        """How long between two days, and which day is so many days later."""
        page = QWidget()
        form = QVBoxLayout(page)
        form.setContentsMargins(0, 6, 0, 0)
        form.setSpacing(10)
        self.first, self.second = QDateEdit(QDate.currentDate()), QDateEdit(QDate(QDate.currentDate().year() + 1, 1, 1))
        self.later = QSpinBox()
        self.later.setRange(-99999, 99999)
        self.later.setValue(30)
        self.later.setSuffix(" days")
        for name, part in (("From", self.first), ("To", self.second)):
            part.setDisplayFormat(QLocale.system().dateFormat(QLocale.FormatType.ShortFormat).replace("yyyy", "yy").replace("yy", "yyyy"))
            part.dateChanged.connect(lambda _: self._count_days())
            line = QHBoxLayout()
            line.addWidget(label(name, "dim"))
            line.addStretch(1)
            line.addWidget(part)
            form.addLayout(line)
        self.between = label("", "h1", True)
        self.between_small = label("", "dim", True)
        form.addWidget(self.between)
        form.addWidget(self.between_small)
        form.addSpacing(16)
        line = QHBoxLayout()
        line.addWidget(label("The first day and", "dim"))
        line.addStretch(1)
        line.addWidget(self.later)
        self.later.valueChanged.connect(lambda _: self._count_days())
        form.addLayout(line)
        self.after = label("", "big", True)
        form.addWidget(self.after)
        form.addStretch(1)
        self._count_days()
        return page

    def _pay(self) -> QWidget:
        """Sharing a bill, and what a loan costs in the end."""
        page = QWidget()
        form = QVBoxLayout(page)
        form.setContentsMargins(0, 6, 0, 0)
        form.setSpacing(9)

        def number(value: float, most: float, places: int, end: str = "", step: float = 1) -> QDoubleSpinBox:
            part = QDoubleSpinBox()
            part.setRange(0, most)
            part.setDecimals(places)
            part.setValue(value)
            part.setSuffix(end)
            part.setSingleStep(step)
            part.valueChanged.connect(lambda _: self._pays())
            return part

        def row(*parts: tuple[str, QDoubleSpinBox]) -> None:
            line = QHBoxLayout()
            line.setSpacing(12)
            for name, part in parts:
                one = QVBoxLayout()
                one.setSpacing(3)
                one.addWidget(label(name, "dim"))
                one.addWidget(part)
                part.setAccessibleName(name)
                line.addLayout(one, 1)
            form.addLayout(line)

        self.bill, self.tip, self.heads = number(60, 1e9, 2), number(18, 100, 1, " %"), number(2, 500, 0)
        self.heads.setMinimum(1)
        form.addWidget(label("Share a bill", "h2"))
        row(("The bill", self.bill), ("Tip", self.tip), ("People", self.heads))
        self.each, self.each_small = label("", "h1", True), label("", "dim", True)
        form.addWidget(self.each)
        form.addWidget(self.each_small)
        form.addSpacing(14)
        self.loan, self.rate, self.years = number(10000, 1e12, 2, step=100), number(6, 200, 2, " % a year", 0.25), number(5, 60, 1, " years", 0.5)
        form.addWidget(label("Pay back a loan", "h2"))
        row(("How much", self.loan), ("Interest", self.rate), ("For", self.years))
        self.monthly, self.monthly_small = label("", "h1", True), label("", "dim", True)
        form.addWidget(self.monthly)
        form.addWidget(self.monthly_small)
        form.addStretch(1)
        self._pays()
        return page

    def _pays(self) -> None:
        if not hasattr(self, "monthly_small"):
            return
        tip = self.bill.value() * self.tip.value() / 100
        whole, heads = self.bill.value() + tip, int(self.heads.value())
        self.each.setText(f"{whole / heads:,.2f} each" if heads > 1 else f"{whole:,.2f}")
        self.each_small.setText(f"{whole:,.2f} together, and {tip:,.2f} of it is the tip")
        monthly, months = loan(self.loan.value(), self.rate.value(), self.years.value())
        self.monthly.setText(f"{monthly:,.2f} a month")
        self.monthly_small.setText(f"{monthly * months:,.2f} in {months} months, and {max(0.0, monthly * months - self.loan.value()):,.2f} of it is interest" if months else "")

    def _count_days(self) -> None:
        one, two = self.first.date(), self.second.date()
        days = one.daysTo(two)
        self.between.setText(f"{abs(days)} day" + ("" if abs(days) == 1 else "s"))
        work = sum(1 for d in range(min(abs(days), 40000)) if (one if days > 0 else two).addDays(d).dayOfWeek() < 6)
        weeks, rest = divmod(abs(days), 7)
        self.between_small.setText(f"{weeks} week{'' if weeks == 1 else 's'} and {rest} day{'' if rest == 1 else 's'}. {work} of them are Monday to Friday.")
        self.after.setText(QLocale.system().toString(one.addDays(self.later.value()), QLocale.FormatType.LongFormat))

    def _code(self) -> QWidget:
        """One number, written the four ways a programmer needs."""
        page = QWidget()
        form = QVBoxLayout(page)
        form.setContentsMargins(0, 6, 0, 0)
        form.setSpacing(8)
        self.number = QLineEdit("255")
        self.number.setStyleSheet("font-size: 24px; font-weight: 700;")
        self.number.setAccessibleName("Number")
        self.number.setToolTip("255, 0xff, 0b1010 or 0o17. Also with + - * // % & | ^ << >>")
        self.number.textChanged.connect(lambda _: self._bases())
        form.addWidget(self.number)
        form.addWidget(label("Also 0xff, 0b1010 and sums like 1 << 8 or 0xf0 | 3", "dim"))
        self.bases = {}
        for name in ("Decimal", "Hex", "Binary", "Octal"):
            made = button("", lambda name=name: self._take(name), "", "Click to copy")
            made.setStyleSheet("text-align: left; padding: 9px 12px; font-weight: 400;")
            self.bases[name] = made
            form.addWidget(made)
        form.addStretch(1)
        self._bases()
        return page

    def _take(self, name: str) -> None:
        if board := QApplication.clipboard():
            board.setText(self.bases[name].text().split("   ", 1)[-1].replace(" ", ""))
        toast(self, "Copied")

    def _bases(self) -> None:
        try:
            value = whole(self.number.text())
        except Exception:
            for name, part in self.bases.items():
                part.setText(name)
            return
        sign = "-" if value < 0 else ""
        bits = f"{abs(value):b}"
        bits = " ".join(bits.zfill(-(-len(bits) // 4) * 4)[i : i + 4] for i in range(0, -(-len(bits) // 4) * 4, 4))
        for name, text in (("Decimal", str(value)), ("Hex", f"{sign}0x{abs(value):X}"), ("Binary", sign + bits), ("Octal", f"{sign}0o{abs(value):o}")):
            self.bases[name].setText(f"{name}   {text}")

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

    def go(self, rest: str) -> None:
        names = {name.lower(): name for name in self.modes}
        if rest.lower() == "money":
            self.what.setCurrentText("Money")
        self.mode("Convert" if rest.lower() == "money" else names.get(rest.lower(), "Normal"))

    def _load_rates(self) -> None:
        """What the European Central Bank says, once a day."""
        import time

        saved = read_json(art("rates.json"), {})
        day = _money(saved)
        self.from_.setText(f"From {day}, by the European Central Bank. Your bank takes a bit more." if day else "One moment...")
        if day and time.time() - float(saved.get("at") or 0) < 43200:
            return

        def work() -> None:
            import json
            import urllib.request

            found = None
            try:
                ask = urllib.request.Request("https://api.frankfurter.dev/v1/latest?base=USD", headers={"User-Agent": "NebulaMapper"})
                with urllib.request.urlopen(ask, timeout=10) as answer:
                    found = json.loads(answer.read(200_000)) | {"at": time.time()}
            except (OSError, ValueError, TypeError):
                pass
            try:
                self.rates.came.emit(found)
            except RuntimeError:
                pass  # the window is closed

        win.in_background(work)

    def _rates_came(self, found: Any) -> None:
        if isinstance(found, dict) and isinstance(found.get("rates"), dict):
            write_json(art("rates.json"), found)
            old = self.a.currentText(), self.b.currentText()
            day = _money(found)
            if self.what.currentText() == "Money":
                self._fill("Money", *old)
                self.from_.setText(f"From {day}, by the European Central Bank. Your bank takes a bit more.")
        elif not UNITS["Money"]:
            self.from_.setText("The internet does not answer, and we need it to know what money is worth.")

    def _new_kind(self, kind: str) -> None:
        self.from_.setText("")
        if kind == "Money":
            self._load_rates()
        self._fill(kind)

    def _fill(self, kind: str, *old: str) -> None:
        for box, at in ((self.a, 0), (self.b, 1)):
            box.blockSignals(True)
            box.clear()
            box.addItems(list(UNITS[kind]))
            box.setCurrentIndex(max(0, box.findText(old[at])) if old and old[at] else at)
            box.blockSignals(False)
        self._convert()

    def _swap(self) -> None:
        a, b = self.a.currentIndex(), self.b.currentIndex()
        self.a.setCurrentIndex(b)
        self.b.setCurrentIndex(a)

    def _convert(self) -> None:
        try:
            value = convert(self.what.currentText(), float(self.math.work(self.amount.text())), self.a.currentText(), self.b.currentText())
            if self.what.currentText() == "Money":
                self.turned.setText(f"{QLocale.system().toString(value, 'f', 2)} {self.b.currentText()}")
                return
            self.turned.setText(f"{show(float(f'{value:.12g}'))} {self.b.currentText().lower()}")
        except Exception:
            self.turned.setText("")

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Escape:
            self.clear()
        elif a0.key() == Qt.Key.Key_C and a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if board := QApplication.clipboard():
                board.setText({1: self.turned.text(), 2: self.between.text(), 3: self.number.text()}.get(self.pages.currentIndex(), self.line.text()))
            toast(self, "Copied")
        else:
            super().keyPressEvent(a0)
