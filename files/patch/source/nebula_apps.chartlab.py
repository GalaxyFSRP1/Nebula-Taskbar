"""Chart lab: turn rows of labels and numbers into bar, line or pie charts and save them as PNG."""  # noqa: E501
from __future__ import annotations

import math
import os
import re
from typing import Any

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Combo, NebulaWindow, art, button, label, look, read_json, toast, write_json
from nebula_apps.palette import mix

DATA = "chartlab.json"
KINDS = ("Bar", "Line", "Pie")
MONO = "QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 13px; }"
SAMPLE = """Apples, 12
Bananas, 7
Cherries, 15
Dates, 4
Elderberries, 9
Figs, 11
"""
FALLBACK = ("#2eb4ff", "#8a5ae0", "#ff2a55")
MAX_POINTS = 24


def _parse_number(raw: str) -> float | None:
    """Plain numbers, 1,234 thousands and 4,5 decimal commas all work."""
    text = str(raw or "").strip().replace("_", "").replace(" ", "")
    if not text:
        return None
    if re.match(r"^[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?$", text):
        text = text.replace(",", "")
    elif re.match(r"^[-+]?\d+,\d+$", text):
        text = text.replace(",", ".")
    if not re.match(r"^[-+]?(?:\d+(?:\.\d+)?|\.\d+)$", text):
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def parse_series(text: str) -> list[tuple[str, float]]:
    """Reads one row per line as label, value. Commas, tabs, semicolons, pipes or spaces work."""
    points: list[tuple[str, float]] = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name = ""
        value: float | None = None
        alone = _parse_number(line)
        if alone is not None:
            name, value = str(len(points) + 1), alone
        else:
            split = re.search(r"[,;\t|]", line)
            if split:
                left, right = line[: split.start()].strip(), line[split.end() :].strip()
                number = _parse_number(right)
                if left and number is not None:
                    name, value = left, number
            if value is None:
                parts = line.rsplit(None, 1)
                if len(parts) == 2:
                    number = _parse_number(parts[1])
                    if parts[0].strip() and number is not None:
                        name, value = parts[0].strip(), number
        if value is None:
            raise ValueError(f"'{line}' does not end with a number, like Apples, 12.")
        if len(points) >= MAX_POINTS:
            raise ValueError(f"Use up to {MAX_POINTS} rows so the chart stays readable.")
        points.append((name, value))
    if not points:
        raise ValueError("Paste at least one row, like Apples, 12.")
    return points


def format_number(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return f"{int(round(value)):,}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def series_summary(points: list[tuple[str, float]], kind: str = "Bar") -> str:
    if not points:
        return ""
    total = sum(value for _, value in points)
    biggest = max(points, key=lambda pair: pair[1])
    smallest = min(points, key=lambda pair: pair[1])
    average = total / len(points)
    return (
        f"{kind} chart · {len(points)} point{'s' if len(points) != 1 else ''} · "
        f"total {format_number(total)} · average {format_number(average)} · "
        f"largest {biggest[0]} ({format_number(biggest[1])}) · smallest {smallest[0]} ({format_number(smallest[1])})"
    )


def shares(points: list[tuple[str, float]]) -> list[tuple[str, float, float, float, float]]:
    """For a pie chart: label, value, share of 1, start turn and end turn (clockwise from the top)."""
    if not points:
        raise ValueError("Paste at least one row, like Apples, 12.")
    for name, value in points:
        if value <= 0:
            raise ValueError(f"Pie charts need numbers above zero, and {name} is {format_number(value)}.")
    total = sum(value for _, value in points)
    if total <= 0:
        raise ValueError("Pie charts need numbers above zero.")
    out = []
    at = 0.0
    for name, value in points:
        share = value / total
        out.append((name, value, share, at, at + share))
        at += share
    return out


def chart_colors(count: int, base: tuple[str, str, str] | list[str] | None = None) -> list[str]:
    """Plenty of colors from the three theme colors, so slices and bars stay distinct."""
    colors = list(base or FALLBACK)
    while len(colors) < 3:
        colors.append(colors[-1] if colors else "#2eb4ff")
    made: list[str] = []
    recipe = [colors[0], colors[1], colors[2]]
    for first, second in ((0, 1), (1, 2), (2, 0)):
        for amount in (0.25, 0.5, 0.75):
            recipe.append(mix(colors[first], colors[second], amount))
    while len(made) < max(1, count):
        made.extend(recipe)
    return made[: max(1, count)]


def nice_max(value: float) -> float:
    if value <= 0:
        return 1.0
    step = 10 ** math.floor(math.log10(value))
    for size in (1, 2, 2.5, 5, 10):
        if size * step >= value:
            return size * step
    return 10 * step


def _elide(painter: QPainter, text: str, width: float) -> str:
    metrics = QFontMetrics(painter.font())
    return metrics.elidedText(text, Qt.TextElideMode.ElideRight, max(10, int(width)))


def paint_chart(painter: QPainter, rect: QRectF, points: list[tuple[str, float]], kind: str = "Bar", title: str = "", base: tuple[str, str, str] | list[str] | None = None) -> None:
    """Draws the chart inside rect. Used for the window, the saved PNG and tests."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    box = QRectF(rect)
    shape = QPainterPath()
    shape.addRoundedRect(box, 14, 14)
    painter.fillPath(shape, QColor(6, 10, 26, 238))
    painter.setPen(QPen(QColor(255, 255, 255, 36), 1.2))
    painter.drawPath(shape)
    painter.setClipPath(shape)
    style = kind if kind in KINDS else "Bar"
    colors = chart_colors(len(points), base)
    left, top, right, bottom = box.left() + 22, box.top() + 18, box.right() - 22, box.bottom() - 18
    if title.strip():
        font = QFont("Segoe UI", 12)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#f2f6ff"))
        painter.drawText(QRectF(left, top, right - left, 26), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, _elide(painter, title.strip(), right - left))
        top += 34
    if not points:
        painter.setPen(QColor(180, 195, 230))
        painter.setFont(QFont("Segoe UI", 11))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, "Paste rows like Apples, 12 to see a chart.")
        painter.restore()
        return
    small = QFont("Segoe UI", 8)
    if style == "Pie":
        _paint_pie(painter, QRectF(left, top, right - left, bottom - top), points, colors, small)
    else:
        _paint_axes(painter, QRectF(left, top, right - left, bottom - top), points, style, colors, small)
    painter.restore()


def _paint_pie(painter: QPainter, area: QRectF, points: list[tuple[str, float]], colors: list[str], small: QFont) -> None:
    legend_w = min(230.0, area.width() * 0.42)
    pie_area = QRectF(area.left(), area.top(), area.width() - legend_w - 18, area.height())
    side = max(80.0, min(pie_area.width(), pie_area.height()))
    circle = QRectF(pie_area.left() + (pie_area.width() - side) / 2, pie_area.top() + (pie_area.height() - side) / 2, side, side)
    parts = shares(points)
    start = 90.0
    for index, (_, _, share, _, _) in enumerate(parts):
        span = -share * 360.0
        painter.setPen(QPen(QColor(6, 10, 26, 200), 1.5))
        painter.setBrush(QColor(colors[index % len(colors)]))
        painter.drawPie(circle, int(round(start * 16)), int(round(span * 16)))
        start += span
    hole = side * 0.42
    painter.setBrush(QColor(6, 10, 26, 255))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(circle.center(), hole / 2, hole / 2)
    painter.setFont(small)
    x = area.right() - legend_w
    y = area.top() + 4
    row_h = min(24.0, max(16.0, area.height() / max(1, len(parts))))
    for index, (name, value, share, _, _) in enumerate(parts[:10]):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors[index % len(colors)]))
        painter.drawRoundedRect(QRectF(x, y + 4, 10, 10), 2, 2)
        painter.setPen(QColor("#dce6ff"))
        painter.setFont(small)
        text = f"{_elide(painter, name, legend_w - 88)}  {share * 100:.1f}%"
        painter.drawText(QRectF(x + 16, y, legend_w - 16, row_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        y += row_h
    if len(parts) > 10:
        painter.setPen(QColor(155, 172, 210))
        painter.drawText(QRectF(x + 16, y, legend_w - 16, row_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f"+ {len(parts) - 10} more")


def _paint_axes(painter: QPainter, area: QRectF, points: list[tuple[str, float]], style: str, colors: list[str], small: QFont) -> None:
    values = [value for _, value in points]
    highest = max(0.0, max(values))
    lowest = min(0.0, min(values))
    if highest == lowest:
        highest = lowest + 1.0
    if highest > 0:
        highest = nice_max(highest)
    if lowest < 0:
        lowest = -nice_max(-lowest)
    plot = QRectF(area.left() + 58, area.top() + 8, area.width() - 64, area.height() - 42)

    def y_of(value: float) -> float:
        return plot.bottom() - (value - lowest) / (highest - lowest) * plot.height()

    painter.setFont(small)
    grid = QColor(255, 255, 255, 26)
    for index in range(5):
        value = lowest + (highest - lowest) * index / 4
        y = y_of(value)
        painter.setPen(QPen(grid, 1))
        painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
        painter.setPen(QColor(165, 180, 215))
        painter.drawText(QRectF(area.left(), y - 8, 50, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, format_number(value))
    zero = y_of(0)
    painter.setPen(QPen(QColor(255, 255, 255, 70), 1.2))
    painter.drawLine(QPointF(plot.left(), zero), QPointF(plot.right(), zero))

    count = len(points)
    slot = plot.width() / count
    label_y = plot.bottom() + 8
    show_values = count <= 12
    if style == "Bar":
        bar_w = max(6.0, min(72.0, slot * 0.62))
        for index, (name, value) in enumerate(points):
            center = plot.left() + slot * (index + 0.5)
            x = center - bar_w / 2
            top = min(y_of(value), zero)
            height = abs(y_of(value) - zero)
            rect = QRectF(x, top, bar_w, max(2.0, height))
            color = QColor(colors[index % len(colors)])
            gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            gradient.setColorAt(0, color.lighter(120))
            gradient.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 165))
            path = QPainterPath()
            path.addRoundedRect(rect, min(7.0, bar_w / 3), min(7.0, bar_w / 3))
            painter.fillPath(path, gradient)
            painter.setFont(small)
            painter.setPen(QColor(150, 166, 204))
            painter.drawText(QRectF(center - slot / 2, label_y, slot, 22), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, _elide(painter, name, slot - 4))
            if show_values:
                painter.setPen(QColor("#dce6ff"))
                vy = top - 16 if value >= 0 else top + height + 2
                painter.drawText(QRectF(center - slot / 2, vy, slot, 16), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, format_number(value))
    else:
        centers = [QPointF(plot.left() + slot * (index + 0.5), y_of(value)) for index, (_, value) in enumerate(points)]
        base = y_of(0)
        if len(centers) > 1:
            fill = QPainterPath()
            fill.moveTo(centers[0].x(), base)
            for point in centers:
                fill.lineTo(point)
            fill.lineTo(centers[-1].x(), base)
            fill.closeSubpath()
            color = QColor(colors[0])
            grad = QLinearGradient(0, plot.top(), 0, plot.bottom())
            grad.setColorAt(0, QColor(color.red(), color.green(), color.blue(), 85))
            grad.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 8))
            painter.fillPath(fill, grad)
            painter.setPen(QPen(QColor(colors[0]), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPolyline([centers[0], *centers[1:]])  # type: ignore[arg-type]
        for index, point in enumerate(centers):
            color = QColor(colors[0])
            painter.setPen(QPen(QColor(6, 10, 26), 2))
            painter.setBrush(color)
            painter.drawEllipse(point, 4.6, 4.6)
        painter.setFont(small)
        for index, (name, value) in enumerate(points):
            center_x = centers[index].x()
            painter.setPen(QColor(150, 166, 204))
            painter.drawText(QRectF(center_x - slot / 2, label_y, slot, 22), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, _elide(painter, name, slot - 4))
            if show_values:
                painter.setPen(QColor("#dce6ff"))
                painter.drawText(QRectF(center_x - slot / 2, centers[index].y() - 22, slot, 16), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, format_number(value))


def render_chart_image(points: list[tuple[str, float]], kind: str = "Bar", title: str = "", width: int = 1000, height: int = 620, base: tuple[str, str, str] | list[str] | None = None) -> QImage:
    image = QImage(max(200, int(width)), max(160, int(height)), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(6, 10, 26))
    painter = QPainter(image)
    try:
        paint_chart(painter, QRectF(0, 0, image.width(), image.height()), points, kind, title, base)
    finally:
        painter.end()
    return image


class ChartPreview(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.points: list[tuple[str, float]] = []
        self.kind = "Bar"
        self.title = ""
        self.setMinimumHeight(300)
        self.setAccessibleName("Chart preview")

    def set_chart(self, points: list[tuple[str, float]], kind: str, title: str) -> None:
        self.points, self.kind, self.title = list(points), kind, title
        self.update()

    def paintEvent(self, _: Any) -> None:
        painter = QPainter(self)
        try:
            base = tuple(getattr(look, "colors", FALLBACK))
            paint_chart(painter, QRectF(self.rect()).adjusted(1, 1, -1, -1), self.points, self.kind, self.title, base)
        finally:
            painter.end()


class ChartLab(NebulaWindow):
    app_name, app_code = "Chart lab", "\ue9d2"

    def __init__(self, _: str = ""):
        super().__init__("Chart lab", (1040, 780), (760, 580))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.ready = False
        self.points: list[tuple[str, float]] = []
        self.summary_text = ""
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Chart lab", "h2"))
        top.addWidget(label("Paste labels and numbers, pick a chart, save it as PNG", "dim"))
        room.addLayout(top)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(button("Open file", self._open, "", "Open a CSV or text file of rows"))
        actions.addWidget(button("Use sample", self._sample, "", "Put a small fruit table in the box"))
        actions.addWidget(button("Copy summary", self._copy, "", "Copy the numbers behind the chart"))
        actions.addWidget(button("Save PNG", self._save_png, "", "Save the chart as a PNG picture"))
        actions.addStretch(1)
        room.addLayout(actions)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        controls.addWidget(label("Chart", "dim"))
        self.kind = Combo()
        self.kind.setAccessibleName("Chart type")
        self.kind.addItems(KINDS)
        controls.addWidget(self.kind)
        controls.addWidget(label("Title", "dim"))
        self.title = QLineEdit()
        self.title.setAccessibleName("Chart title")
        self.title.setPlaceholderText("Chart title (optional)")
        self.title.setMinimumHeight(36)
        controls.addWidget(self.title, 1)
        room.addLayout(controls)

        room.addWidget(label("Rows, one label and number per line", "dim"))
        self.source = QPlainTextEdit()
        self.source.setStyleSheet(MONO)
        self.source.setAccessibleName("Chart rows")
        self.source.setPlaceholderText("Apples, 12\nBananas, 7\nCherries, 15")
        self.source.setMaximumHeight(118)
        room.addWidget(self.source)

        self.view = ChartPreview()
        room.addWidget(self.view, 1)

        self.said = label("Nothing leaves this PC.", "dim", True)
        room.addWidget(self.said)
        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setAccessibleName("Chart summary")
        self.summary.setMaximumHeight(58)
        self.summary.setStyleSheet(MONO)
        room.addWidget(self.summary)
        self.body.addLayout(room, 1)

        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(220)
        self.wait.timeout.connect(self._refresh)

        if isinstance(saved.get("kind"), str) and saved["kind"] in KINDS:
            self.kind.setCurrentText(saved["kind"])
        if isinstance(saved.get("title"), str):
            self.title.setText(saved["title"])
        stored = saved.get("source")
        self.source.setPlainText(stored if isinstance(stored, str) and stored.strip() else SAMPLE)
        self.ready = True
        self._refresh()

        self.source.textChanged.connect(self._later)
        self.kind.currentIndexChanged.connect(self._refresh)
        self.title.textChanged.connect(self._refresh)

    def _later(self, _: Any = None) -> None:
        if self.ready:
            self.wait.start()

    def _sample(self) -> None:
        self.kind.setCurrentText("Bar")
        self.title.setText("Fruit basket")
        self.source.setPlainText(SAMPLE)
        self._refresh()

    def _open(self) -> None:
        file, _ = QFileDialog.getOpenFileName(self, "Open chart rows", win.known_folder("Documents"), "Text tables (*.csv *.tsv *.txt);;All files (*)")
        if not file:
            return
        try:
            raw = open(file, "rb").read()
        except OSError as error:
            toast(self, f"Could not open it: {error.strerror or error}")
            return
        for encoding in ("utf-8-sig", "utf-16", "latin-1"):
            try:
                self.source.setPlainText(raw.decode(encoding))
                break
            except UnicodeError:
                continue
        toast(self, f"Opened {os.path.basename(file)}.")
        self._refresh()

    def _refresh(self, _: Any = None) -> None:
        if not self.ready:
            return
        self.wait.stop()
        style = self.kind.currentText()
        if style not in KINDS:
            style = "Bar"
        try:
            points = parse_series(self.source.toPlainText())
            if style == "Pie":
                shares(points)
        except ValueError as error:
            self.points, self.summary_text = [], ""
            self.view.set_chart([], style, self.title.text())
            self.summary.setPlainText("")
            self.said.setStyleSheet("color: #ff8a9a;")
            self.said.setText(str(error))
            return
        self.points = points
        self.summary_text = series_summary(points, style)
        if self.title.text().strip():
            self.summary_text = f"{self.title.text().strip()} - {self.summary_text}"
        self.view.set_chart(points, style, self.title.text())
        self.summary.setPlainText(self.summary_text)
        self.said.setStyleSheet("")
        self.said.setText(f"{len(points)} rows ready. Nothing leaves this PC.")
        if self.ready:
            self._remember()

    def _copy(self) -> None:
        if not self.summary_text:
            toast(self, "There is no chart to describe yet.")
            return
        QApplication.clipboard().setText(self.summary_text)
        toast(self, "Copied the chart summary.")
        self.said.setStyleSheet("")
        self.said.setText("Copied the labels, totals and chart summary.")

    def _save_png(self) -> None:
        if not self.points:
            toast(self, "There is no chart to save yet.")
            return
        file, _ = QFileDialog.getSaveFileName(self, "Save the chart", os.path.join(win.known_folder("Documents"), "chart.png"), "PNG images (*.png);;All files (*)")
        if not file:
            return
        if not file.lower().endswith(".png"):
            file += ".png"
        title = self.title.text().strip()
        image = render_chart_image(self.points, self.kind.currentText(), title, base=tuple(getattr(look, "colors", FALLBACK)))
        if not image.save(file, "PNG"):
            toast(self, "Could not save that PNG. Try another folder.")
            return
        toast(self, f"Saved {os.path.basename(file)}.")
        self.said.setText(f"Saved {os.path.basename(file)} as a PNG chart.")

    def _remember(self) -> None:
        if not self.ready:
            return
        write_json(
            art(DATA),
            {
                "kind": self.kind.currentText(),
                "title": self.title.text()[:200],
                "source": self.source.toPlainText()[:20000],
            },
        )

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._remember()
        super().closeEvent(a0)
