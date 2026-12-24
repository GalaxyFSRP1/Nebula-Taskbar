"""Draws what you type, like x^2 or sin(x). Up to three at once."""

import ast
import math
import re
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from nebula_apps.look import SOFT, TEXT, button, label, look

DO: dict[str, Callable[[float], float]] = {
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan, "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
    "sqrt": math.sqrt, "log": math.log10, "ln": math.log, "exp": math.exp, "abs": abs, "floor": math.floor, "ceil": math.ceil, "round": round, "sign": lambda v: (v > 0) - (v < 0),
}  # fmt: skip


def read(text: str) -> Callable[[float], float]:
    """Only numbers, x and the functions above. Raises ValueError for anything else."""
    text = text.lower().replace("\u00d7", "*").replace("\u00f7", "/").replace("\u2212", "-").replace("\u03c0", " pi ").replace("\u221a", "sqrt").replace(",", ".")
    text = re.sub(r"^\s*(y|f\(x\))\s*=", "", text).replace("**", "^")
    parts = re.findall(r"\d*\.\d+|\d+\.?|[a-z]+|[-+*/^()%]|\S", text)
    if not parts or len(parts) > 120:
        raise ValueError
    line: list[str] = []
    for part in parts:
        before = line[-1] if line else ""
        value = before == ")" or before[-1:].isdigit() or before[-1:] == "." or before in ("x", "pi", "e")
        if value and (part == "(" or part[0].isalnum() or part[0] == "."):
            line.append("*")  # 2x is 2 times x
        line.append("**" if part == "^" else part)
    line += [")"] * max(0, line.count("(") - line.count(")"))
    try:
        tree = ast.parse(" ".join(line), mode="eval").body
    except (SyntaxError, RecursionError) as error:
        raise ValueError from error
    return _make(tree)


def _make(part: ast.AST) -> Callable[[float], float]:
    if isinstance(part, ast.Constant) and isinstance(part.value, (int, float)) and not isinstance(part.value, bool):
        number = float(part.value)
        return lambda x: number
    if isinstance(part, ast.Name):
        if part.id == "x":
            return lambda x: x
        if part.id in ("pi", "e"):
            number = getattr(math, part.id)
            return lambda x: number
    if isinstance(part, ast.UnaryOp) and isinstance(part.op, (ast.USub, ast.UAdd)):
        one = _make(part.operand)
        return (lambda x: -one(x)) if isinstance(part.op, ast.USub) else one
    if isinstance(part, ast.BinOp):
        a, b = _make(part.left), _make(part.right)
        do = {ast.Add: lambda x: a(x) + b(x), ast.Sub: lambda x: a(x) - b(x), ast.Mult: lambda x: a(x) * b(x), ast.Div: lambda x: a(x) / b(x), ast.Mod: lambda x: a(x) % b(x), ast.Pow: lambda x: math.pow(a(x), b(x))}.get(type(part.op))
        if do:
            return do
    if isinstance(part, ast.Call) and isinstance(part.func, ast.Name) and part.func.id in DO and len(part.args) == 1 and not part.keywords:
        inner, do_ = _make(part.args[0]), DO[part.func.id]
        return lambda x: do_(inner(x))
    raise ValueError


def at(work: Callable[[float], float], x: float) -> float:
    try:
        return float(work(x))
    except (ValueError, ArithmeticError, TypeError):
        return math.nan


def nice(number: float) -> str:
    return f"{number:.6g}".replace("-", "\u2212") if abs(number) > 1e-9 else "0"


class Plane(QWidget):
    """Drag it, and the wheel goes closer or further away."""

    told = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[tuple[int, Callable[[float], float]]] = []
        self.x, self.y, self.size_ = 0.0, 0.0, 46.0  # the middle, and pixels for one
        self.held: QPointF | None = None
        self.mouse: QPointF | None = None
        self.setMouseTracking(True)
        self.setMinimumHeight(260)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def color(self, i: int) -> QColor:
        return QColor(look.colors[i % 3]).lighter(125)

    def _spot(self, x: float, y: float) -> QPointF:
        return QPointF(self.width() / 2 + (x - self.x) * self.size_, self.height() / 2 - (y - self.y) * self.size_)

    def home(self) -> None:
        self.x, self.y, self.size_ = 0.0, 0.0, 46.0
        self.update()

    def wheelEvent(self, a0: Any) -> None:
        spot = a0.position()
        x, y = self.x + (spot.x() - self.width() / 2) / self.size_, self.y - (spot.y() - self.height() / 2) / self.size_
        self.size_ = min(1e6, max(1e-4, self.size_ * 1.18 ** (a0.angleDelta().y() / 120)))
        self.x, self.y = x - (spot.x() - self.width() / 2) / self.size_, y + (spot.y() - self.height() / 2) / self.size_
        a0.accept()
        self.update()

    def mousePressEvent(self, a0: Any) -> None:
        self.held = a0.position()

    def mouseReleaseEvent(self, a0: Any) -> None:
        self.held = None

    def leaveEvent(self, a0: Any) -> None:
        self.mouse = None
        self.update()

    def mouseMoveEvent(self, a0: Any) -> None:
        self.mouse = a0.position()
        if self.held is not None:
            self.x -= (self.mouse.x() - self.held.x()) / self.size_
            self.y += (self.mouse.y() - self.held.y()) / self.size_
            self.held = self.mouse
        self.update()

    def _step(self) -> float:
        """How far the lines are from each other: 1, 2 or 5 of something."""
        rough = 70 / self.size_
        ten = 10 ** math.floor(math.log10(rough))
        return next(ten * n for n in (1, 2, 5, 10) if ten * n >= rough * 0.999)

    def zeros(self) -> list[tuple[int, float]]:
        """Where a line crosses zero, in the part you can see."""
        found = []
        wide = self.width() / self.size_
        for i, work in self.lines:
            xs = [self.x - wide / 2 + wide * n / 400 for n in range(401)]
            ys = [at(work, x) for x in xs]
            here: list[float] = []
            for (a, u), (b, v) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
                if u == 0:
                    here.append(a)
                elif u * v < 0:
                    for _ in range(50):
                        half = (a + b) / 2
                        w = at(work, half)
                        if math.isnan(w):
                            break
                        a, b, u = (half, b, w) if u * w > 0 else (a, half, u)
                    if abs(at(work, (a + b) / 2)) < 1e-4 * max(1.0, abs(u)) + 1e-6:  # and not a jump, like tan(x) has
                        here.append((a + b) / 2)
            found += [(i, x) for x in here[:12]]
        return found

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), 9, 9)
        paint.setClipPath(shape)
        paint.fillRect(self.rect(), QColor(4, 8, 24, 150))
        font = QFont("Nebula UI")
        font.setPixelSize(11)
        paint.setFont(font)
        step, zero = self._step(), self._spot(0, 0)
        wide, high = self.width(), self.height()
        first = math.ceil((self.x - wide / 2 / self.size_) / step)
        for n in range(first, first + round(wide / self.size_ / step) + 2):
            x = self._spot(n * step, 0).x()
            paint.setPen(QPen(QColor(255, 255, 255, 110 if n == 0 else 22), 1.4 if n == 0 else 1))
            paint.drawLine(QPointF(x, 0), QPointF(x, high))
            if n:
                paint.setPen(QColor(SOFT))
                paint.drawText(QRectF(x - 40, min(high - 18.0, max(2.0, zero.y() + 3)), 80, 15), Qt.AlignmentFlag.AlignCenter, nice(n * step))
        first = math.ceil((self.y - high / 2 / self.size_) / step)
        for n in range(first, first + round(high / self.size_ / step) + 2):
            y = self._spot(0, n * step).y()
            paint.setPen(QPen(QColor(255, 255, 255, 110 if n == 0 else 22), 1.4 if n == 0 else 1))
            paint.drawLine(QPointF(0, y), QPointF(wide, y))
            if n:
                paint.setPen(QColor(SOFT))
                left = min(wide - 58.0, max(4.0, zero.x() + 5))
                paint.drawText(QRectF(left, y - 8, 54, 15), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, nice(n * step))
        for i, work in self.lines:
            path, before = QPainterPath(), None
            for pixel in range(-1, wide + 2):
                y = at(work, self.x + (pixel - wide / 2) / self.size_)
                spot = self._spot(0, y).y() if math.isfinite(y) else math.nan
                if math.isnan(spot):
                    before = None
                    continue
                spot = max(-3.0 * high, min(4.0 * high, spot))
                if before is None or abs(spot - before) > 1.6 * high:
                    path.moveTo(pixel, spot)
                else:
                    path.lineTo(pixel, spot)
                before = spot
            paint.setPen(QPen(self.color(i), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            paint.setBrush(Qt.BrushStyle.NoBrush)
            paint.drawPath(path)
        for i, x in self.zeros():
            paint.setPen(QPen(QColor("#ffffff"), 1.6))
            paint.setBrush(self.color(i))
            paint.drawEllipse(self._spot(x, 0), 4, 4)
        if self.mouse is not None and self.lines and self.held is None:
            x = self.x + (self.mouse.x() - wide / 2) / self.size_
            paint.setPen(QPen(QColor(255, 255, 255, 60), 1))
            paint.drawLine(QPointF(self.mouse.x(), 0), QPointF(self.mouse.x(), high))
            rows = [(None, f"x = {nice(round(x, 6))}")]
            for i, work in self.lines:
                y = at(work, x)
                rows.append((i, f"y = {nice(y)}" if math.isfinite(y) else "nothing here"))
                if math.isfinite(y):
                    paint.setPen(QPen(QColor("#ffffff"), 1.6))
                    paint.setBrush(self.color(i))
                    paint.drawEllipse(self._spot(x, y), 4.5, 4.5)
            box = QRectF(self.mouse.x() + 14 if self.mouse.x() < wide - 170 else self.mouse.x() - 164, min(max(6.0, self.mouse.y() - 20), high - 18.0 * len(rows) - 16), 150, 18 * len(rows) + 10)
            paint.setPen(QPen(QColor(look.colors[0]), 1))
            paint.setBrush(QColor(8, 13, 34, 235))
            paint.drawRoundedRect(box, 7, 7)
            for n, (i, text) in enumerate(rows):
                paint.setPen(QColor(TEXT) if i is None else self.color(i))
                paint.drawText(QRectF(box.x() + 10, box.y() + 5 + 18 * n, 134, 18), Qt.AlignmentFlag.AlignVCenter, text)


class Graph(QWidget):
    """The page in the calculator."""

    def __init__(self) -> None:
        super().__init__()
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 6, 0, 0)
        whole.setSpacing(8)
        self.plane = Plane()
        self.lines = []
        top = QHBoxLayout()
        for i, (hint, start) in enumerate((("Try x^2 \u2212 3", "x^2 - 3"), ("sin(x)", "2sin(x)"), ("One more", ""))):
            line = QLineEdit(start)
            line.setPlaceholderText(hint)
            line.setAccessibleName(f"Line {i + 1}")
            line.textChanged.connect(lambda _: self._draw())
            self.lines.append(line)
            top.addWidget(line, 1)
        top.addWidget(button("\ue72c", self.plane.home, "tool", "Back to the middle"))
        whole.addLayout(top)
        whole.addWidget(self.plane, 1)
        self.said = label("", "dim")
        whole.addWidget(self.said)
        self.first = self.lines[0]
        self._draw()

    def _draw(self) -> None:
        self.plane.lines, bad = [], 0
        for i, line in enumerate(self.lines):
            wrong = False
            if line.text().strip():
                try:
                    self.plane.lines.append((i, read(line.text())))
                except (ValueError, RecursionError):
                    wrong = True
            bad += wrong
            line.setStyleSheet(f"border-bottom: 2px solid {'#ff5a6a' if wrong else self.plane.color(i).name()};")
        self.said.setText("The red one is not finished yet. You can use x, pi, sin, cos, tan, sqrt, ln, log, exp and abs." if bad else "Drag to move, the wheel goes closer. The dots show where it is zero. Angles are in radians.")
        self.plane.update()
