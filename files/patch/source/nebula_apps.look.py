"""The look all apps share: colors, transparency, the window itself, and its buttons and switches."""

import colorsys
import json
import time
import threading
import contextlib
import logging
import os
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QDate, QDateTime, QEvent, QLocale, QPoint, QPointF, QRect, QRectF, QSize, QTimer, QVariantAnimation, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PyQt6.QtWidgets import QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QTabBar, QVBoxLayout, QWidget

from nebula_apps import win

log = logging.getLogger("nebula")

DEFAULT = ("#2eb4ff", "#8a5ae0", "#ff2a55")
TEXT, SOFT, DIM = "#eef4ff", "#b9c4dc", "#8d9ab8"


def config_dir() -> str:
    return os.environ.get("YASB_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config", "yasb")


def art(name: str) -> str:
    return os.path.join(config_dir(), "nebula", name)


def _patiently(work: Any) -> Any:
    """Windows refuses a file for a moment while another program, like the bar or a virus scanner, has it open."""
    for wait in (0.01, 0.03, 0.08, 0.2, 0.4, 0.8):
        try:
            return work()
        except PermissionError:
            time.sleep(wait)
    return work()


def read_json(path: str, default: Any) -> Any:
    def work() -> Any:
        with open(path, encoding="utf-8-sig") as file:
            return json.load(file)

    try:
        data = _patiently(work)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def when(moment: float) -> str:
    """A day and time the way Windows writes them on this PC. Today and yesterday are called that."""
    then = QDateTime.fromMSecsSinceEpoch(int(moment * 1000))
    clock = QLocale.system().toString(then.time(), QLocale.FormatType.ShortFormat)
    days = then.date().daysTo(QDate.currentDate())
    if days in (0, 1, -1):
        return {0: "Today", 1: "Yesterday", -1: "Tomorrow"}[days] + ", " + clock
    return QLocale.system().toString(then.date(), QLocale.FormatType.ShortFormat) + ", " + clock


def write_text(path: str, text: str) -> None:
    """Writes next to the file first, so that a crash halfway never leaves half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = f"{path}.{os.getpid()}-{threading.get_ident()}.new"
    try:
        with open(new, "w", encoding="utf-8", newline="") as file:
            file.write(text)
        _patiently(lambda: os.replace(new, path))
    except OSError:
        with contextlib.suppress(OSError):
            os.remove(new)
        raise


def write_json(path: str, data: Any) -> None:
    write_text(path, json.dumps(data, indent=2, ensure_ascii=False))


class Look:
    """The current theme. apply.py changes it."""

    def __init__(self) -> None:
        self.load()

    def load(self) -> None:
        saved = read_json(art("theme.json"), {})
        colors = saved.get("colors")
        good = isinstance(colors, list) and len(colors) == 3 and all(isinstance(c, str) and QColor(c).isValid() for c in colors)
        self.colors: tuple[str, str, str] = tuple(colors) if good else DEFAULT  # type: ignore[assignment]
        self.windows = self._share(saved.get("windows"))
        self.popups = self._share(saved.get("popups"))
        size = saved.get("size")
        # Of the bar. Until somebody picks one here, the numbers in config.yaml are left alone.
        self.sized = isinstance(size, (int, float))
        self.size = min(1.6, max(0.7, float(size))) if self.sized else 1.0
        self.follow = bool(saved.get("auto", True))  # a new wallpaper brings its own colors
        self.paper = str(saved.get("paper") or "")  # the wallpaper that was there last
        mine = saved.get("mine")
        self.mine: list[list[str]] = [m for m in mine if isinstance(m, list) and len(m) == 3 and all(isinstance(c, str) and QColor(c).isValid() for c in m)] if isinstance(mine, list) else []

    @staticmethod
    def _share(value: Any) -> float:
        return min(1.0, max(0.05, float(value))) if isinstance(value, (int, float)) else 0.25

    def save(self) -> None:
        write_json(art("theme.json"), {"colors": list(self.colors), "windows": self.windows, "popups": self.popups, "auto": self.follow, "paper": self.paper, "mine": self.mine} | ({"size": self.size} if self.sized else {}))

    def gradient(self, x1: float, y1: float, x2: float, y2: float, alpha: int = 255) -> QLinearGradient:
        line = QLinearGradient(x1, y1, x2, y2)
        for at, name in zip((0, 0.5, 1), self.colors):
            color = QColor(name)
            color.setAlpha(alpha)
            line.setColorAt(at, color)
        return line


look = Look()


def rgba(color: str, alpha: float) -> str:
    c = QColor(color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha:.3f})"


def dark(color: str, light: float = 0.09) -> tuple[int, int, int]:
    """A very dark version of a color, for behind text."""
    c = QColor(color)
    hue, _, sat = colorsys.rgb_to_hls(c.redF(), c.greenF(), c.blueF())
    r, g, b = colorsys.hls_to_rgb(hue, light, min(sat, 0.65))
    return round(r * 255), round(g * 255), round(b * 255)


def check_mark() -> str:
    """The style sheet takes pictures only from files, so the check mark is drawn once."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QImage, QPainter, QPen, QPolygonF

    path = art("check.png")
    if not os.path.exists(path):
        image = QImage(48, 48, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        with QPainter(image) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor("#ffffff"), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline(QPolygonF([QPointF(11, 25), QPointF(20, 34), QPointF(37, 14)]))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        image.save(path)
    return path.replace("\\", "/")


def style() -> str:
    a, b, c = look.colors
    line = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {a}, stop:0.5 {b}, stop:1 {c})"
    soft = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {rgba(a, 0.42)}, stop:1 {rgba(b, 0.42)})"
    pale = QColor(a).lighter(160).name() if QColor(a).lightness() < 175 else a
    card = "rgba({}, {}, {}, 0.50)".format(*dark(a, 0.055))
    card2 = "rgba({}, {}, {}, 0.66)".format(*dark(a, 0.10))
    menu = "rgb({}, {}, {})".format(*dark(a, 0.075))
    lit = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba({}, {}, {}, 0.60), stop:1 rgba({}, {}, {}, 0.46))".format(*dark(a, 0.095), *dark(a, 0.05))  # cards catch a little light at the top
    warm = f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {rgba(a, 0.30)}, stop:1 {rgba(b, 0.24)})"
    raised = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {rgba(a, 0.24)}, stop:1 {rgba(a, 0.12)})"
    bright = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {QColor(a).lighter(116).name()}, stop:0.5 {QColor(b).lighter(116).name()}, stop:1 {QColor(c).lighter(116).name()})"
    return f"""
* {{ font-family: "Nebula UI", "Segoe Fluent Icons", "Segoe UI"; font-size: 14px; color: {TEXT}; outline: none; }}
QWidget {{ background: transparent; }}
#title {{ font-size: 13px; font-weight: 700; }}
#dim {{ color: {SOFT}; font-size: 12px; }}
#h1 {{ font-family: "Nebula Display"; font-size: 26px; }}
#h2 {{ font-size: 14px; font-weight: 700; color: {pale}; }}
#foot {{ color: {TEXT}; font-size: 12px; }}
#big {{ font-size: 18px; font-weight: 700; }}
#icon {{ font-size: 18px; color: {a}; }}
#warn {{ color: #ff9db1; font-size: 13px; }}
#card, #tile {{ background: {lit}; border: 1px solid {rgba(a, 0.17)}; border-top-color: {rgba(a, 0.32)}; border-radius: 12px; }}
#tile:hover, #tile:focus {{ background: {warm}; border-color: {rgba(a, 0.60)}; }}
#side {{ background: {card}; border: none; border-right: 1px solid {rgba(a, 0.14)}; border-bottom-left-radius: 8px; }}
#places {{ background: {lit}; border: 1px solid {rgba(a, 0.14)}; border-radius: 12px; }}
QPushButton {{ background: {raised}; border: 1px solid {rgba(a, 0.26)}; border-top-color: {rgba(a, 0.44)}; border-radius: 9px; padding: 6px 14px; font-weight: 700; font-size: 13px; }}
QPushButton:hover {{ background: {rgba(a, 0.34)}; border-color: {rgba(a, 0.70)}; }}
QPushButton:pressed {{ background: {rgba(a, 0.42)}; }}
QPushButton:disabled {{ color: rgba(190, 200, 225, 0.35); }}
QPushButton:focus {{ border-color: {a}; }}
QPushButton#main {{ background: {line}; border: none; color: #ffffff; padding: 7px 16px; }}
QPushButton#main:hover {{ background: {bright}; }}
QPushButton#main:disabled {{ background: rgba(190, 200, 225, 0.10); color: rgba(190, 200, 225, 0.35); }}
QPushButton#nav {{ background: transparent; border: 1px solid transparent; border-left: 3px solid transparent; border-radius: 9px; text-align: left; padding: 8px 9px 8px 7px; font-weight: 400; font-size: 14px; }}
QPushButton#nav:hover {{ background: {rgba(a, 0.16)}; }}
QPushButton#nav[on="yes"] {{ background: {soft}; border-color: {rgba(a, 0.42)}; border-left: 3px solid {a}; font-weight: 700; }}
QPushButton#tool {{ background: transparent; border: none; border-radius: 7px; padding: 0; font-weight: 400; font-size: 17px; min-width: 32px; max-width: 32px; min-height: 32px; max-height: 32px; }}
QPushButton#tool:hover {{ background: {rgba(a, 0.24)}; }}
QPushButton#tool:disabled {{ color: rgba(190, 200, 225, 0.28); }}
QPushButton#tool[on="yes"] {{ background: {soft}; }}
QPushButton#frame, QPushButton#close {{ background: transparent; border: none; border-radius: 6px; padding: 0; font-weight: 400; font-size: 14px; min-width: 38px; max-width: 38px; min-height: 28px; max-height: 28px; }}
QPushButton#frame:hover {{ background: {rgba(a, 0.24)}; }}
QPushButton#close:hover {{ background: {c}; }}
QPushButton#cross {{ background: transparent; border: none; border-radius: 4px; padding: 0; font-size: 10px; font-weight: 400; min-width: 18px; max-width: 18px; min-height: 18px; max-height: 18px; }}
QPushButton#cross:hover {{ background: {c}; }}
QPushButton#calc {{ font-size: 18px; border-radius: 10px; padding: 0; }}
QPushButton#calcop {{ font-size: 19px; border-radius: 10px; padding: 0; background: {soft}; }}
QPushButton#calceq {{ font-size: 21px; border-radius: 10px; padding: 0; background: {line}; border: none; color: #ffffff; }}
QLineEdit, QDateEdit {{ background: {card2}; border: 1px solid {rgba(a, 0.25)}; border-radius: 9px; padding: 8px 12px; selection-background-color: {a}; selection-color: #04101f; }}
QLineEdit:focus, QDateEdit:focus {{ border-color: {a}; }}
QDateEdit, QSpinBox {{ background: {card2}; border: 1px solid {rgba(a, 0.25)}; border-radius: 8px; padding: 7px 11px; min-width: 130px; }}
QDateEdit::up-button, QDateEdit::down-button, QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}
QTextBrowser {{ background: {card}; border: 1px solid {rgba(a, 0.14)}; border-radius: 9px; padding: 14px 18px; }}
QPlainTextEdit {{ background: {lit}; border: 1px solid {rgba(a, 0.16)}; border-radius: 12px; padding: 8px; selection-background-color: {rgba(a, 0.55)}; }}
QComboBox {{ background: {card2}; border: 1px solid {rgba(a, 0.25)}; border-radius: 7px; padding: 6px 26px 6px 12px; min-width: 116px; }}
QComboBox:hover {{ border-color: {a}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: none; }}
QComboBox QAbstractItemView {{ background: {menu}; border: 1px solid {rgba(a, 0.35)}; border-radius: 0; padding: 4px; selection-background-color: {rgba(a, 0.35)}; selection-color: #ffffff; }}
QMenu {{ background: {menu}; border: 1px solid {rgba(a, 0.4)}; padding: 5px; }}
QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: {rgba(a, 0.3)}; }}
QMenu::item:disabled {{ color: rgba(190, 200, 225, 0.4); }}
QMenu::separator {{ height: 1px; background: {rgba(a, 0.2)}; margin: 4px 8px; }}
QToolTip {{ background: {menu}; color: {TEXT}; border: 1px solid {rgba(a, 0.4)}; padding: 4px 8px; }}
QSlider::groove:horizontal {{ height: 6px; border-radius: 3px; background: rgba(150, 175, 230, 0.25); }}
QSlider::sub-page:horizontal {{ height: 6px; border-radius: 3px; background: {line}; }}
QSlider::handle:horizontal {{ width: 10px; height: 10px; margin: -5px 0; border-radius: 8px; background: #ffffff; border: 3px solid {b}; }}
QSlider::handle:horizontal:hover {{ border-color: {a}; }}
QProgressBar {{ background: rgba(150, 175, 230, 0.20); border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {line}; border-radius: 3px; }}
QScrollArea, QAbstractScrollArea {{ border: none; }}
QScrollBar:vertical {{ width: 10px; background: transparent; margin: 2px; }}
QScrollBar:horizontal {{ height: 10px; background: transparent; margin: 2px; }}
QScrollBar::handle {{ background: {rgba(a, 0.38)}; border-radius: 3px; min-height: 36px; min-width: 36px; }}
QScrollBar::handle:hover {{ background: {a}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QTreeView, QListView {{ background: {lit}; border: 1px solid {rgba(a, 0.16)}; border-radius: 12px; padding: 5px; show-decoration-selected: 1; }}
QTreeView::item {{ height: 31px; border: none; }}
QTreeView::item:hover, QListView::item:hover {{ background: {rgba(a, 0.14)}; }}
QTreeView::item:selected, QListView::item:selected {{ background: {rgba(a, 0.34)}; color: #ffffff; }}
QListView::item {{ border-radius: 8px; padding: 4px; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{ background: transparent; border: none; border-bottom: 1px solid {rgba(a, 0.18)}; padding: 7px 8px; color: {SOFT}; font-size: 12px; font-weight: 700; }}
QHeaderView::section:hover {{ color: #ffffff; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{ background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 6px 12px; margin-right: 3px; color: {SOFT}; font-size: 13px; max-width: 200px; }}
QTabBar::tab:hover {{ background: {rgba(a, 0.16)}; }}
QTabBar::tab:selected {{ background: {soft}; border-color: {rgba(a, 0.45)}; color: #ffffff; font-weight: 700; }}
QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {rgba(a, 0.55)}; border-radius: 5px; background: {card2}; }}
QCheckBox::indicator:hover {{ border-color: {a}; }}
QCheckBox::indicator:checked {{ background: {line}; border-color: transparent; image: url("{check_mark()}"); }}
QSplitter::handle {{ background: transparent; width: 8px; }}
"""


def label(text: str, name: str = "", wrap: bool = False) -> QLabel:
    made = QLabel(text)
    made.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        made.setObjectName(name)
    if wrap:
        made.setWordWrap(True)
    return made


def button(text: str, action: Callable[[], Any], name: str = "", tip: str = "") -> QPushButton:
    made = QPushButton(text.replace("&", "&&"))  # one alone would underline the next letter
    if name:
        made.setObjectName(name)
    if tip:
        made.setToolTip(tip)
        made.setAccessibleName(tip)
    made.setCursor(Qt.CursorShape.PointingHandCursor)
    made.setAutoDefault(False)
    made.clicked.connect(lambda _=False: action())
    return made


_signs: dict[str, QIcon] = {}


def nav_button(code: str, text: str, action: Callable[[], Any]) -> QPushButton:
    """A line in a side list. The icon is a picture, so that all texts start at the same place."""
    made = button(text, action, "nav")
    if code not in _signs:
        _signs[code] = glyph_icon(code, 18, False)
    made.setIcon(_signs[code])
    made.setIconSize(QSize(18, 18))
    return made


class Combo(QComboBox):
    """A drop-down list with an arrow. Scrolling the page must never change it by accident."""

    def wheelEvent(self, e: Any) -> None:
        e.ignore()

    def paintEvent(self, e: Any) -> None:
        super().paintEvent(e)
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(QPen(QColor(look.colors[0]), 1.8, cap=Qt.PenCapStyle.RoundCap))
        x, y = self.width() - 17.0, self.height() / 2 - 2
        paint.drawPolyline([QPointF(x - 4, y), QPointF(x, y + 4), QPointF(x + 4, y)])


class Tabs(QTabBar):
    """Tabs in the title bar, each with a small cross."""

    def __init__(self, close: Callable[[int], Any]):
        super().__init__()
        self._close = close
        self.setExpanding(False)
        self.setElideMode(Qt.TextElideMode.ElideRight)
        self.setUsesScrollButtons(False)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def add(self, text: str) -> int:
        index = self.addTab(text)
        cross = button("\ue8bb", lambda: self._close(self._where(cross)), "cross", "Close")
        self.setTabButton(index, QTabBar.ButtonPosition.RightSide, cross)
        return index

    def _where(self, cross: QWidget) -> int:
        return next(i for i in range(self.count()) if self.tabButton(i, QTabBar.ButtonPosition.RightSide) is cross)

    def tabSizeHint(self, index: int) -> QSize:
        size = super().tabSizeHint(index)
        size.setWidth(max(140, min(200, size.width())))
        return size

    def mouseReleaseEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.MiddleButton and (index := self.tabAt(a0.position().toPoint())) >= 0:
            self._close(index)
        else:
            super().mouseReleaseEvent(a0)


def mark(widget: QWidget, on: bool) -> None:
    """The lit-up version of a button."""
    widget.setProperty("on", "yes" if on else "no")
    if style_now := widget.style():
        style_now.unpolish(widget)
        style_now.polish(widget)


def glyph_icon(code: str, size: int = 32, colored: bool = True) -> QIcon:
    """An icon drawn from the icon font, in the theme colors."""
    picture = QPixmap(size * 2, size * 2)
    picture.fill(Qt.GlobalColor.transparent)
    paint = QPainter(picture)
    paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    font = QFont()
    font.setFamilies(["Nebula UI", "Segoe Fluent Icons"])
    font.setPixelSize(round(size * 1.7))
    path = QPainterPath()
    path.addText(0, 0, font, code)
    box = path.boundingRect()
    if box.width() > 0:
        fit = min(size * 1.7 / box.width(), size * 1.7 / box.height())
        paint.translate(size, size)
        paint.scale(fit, fit)
        paint.translate(-box.center().x(), -box.center().y())
        paint.fillPath(path, look.gradient(box.left(), box.top(), box.right(), box.bottom()) if colored else QColor(TEXT))
    paint.end()
    picture.setDevicePixelRatio(2)
    return QIcon(picture)


_badges: dict[tuple[Any, ...], QIcon] = {}


def app_badge(code: str, side: int = 256) -> QIcon:
    """The icon of one of our apps: a white sign on a gradient tile. Drawn once for each set of colors."""
    key = (code, side, *look.colors)
    if key in _badges:
        return _badges[key]
    if len(_badges) > 300:
        _badges.clear()  # after many themes
    picture = QPixmap(side, side)
    picture.fill(Qt.GlobalColor.transparent)
    paint = QPainter(picture)
    paint.scale(side / 256, side / 256)
    paint.setRenderHints(QPainter.RenderHint.Antialiasing)
    paint.setPen(Qt.PenStyle.NoPen)
    paint.setBrush(look.gradient(20, 20, 236, 236))
    paint.drawRoundedRect(QRectF(12, 12, 232, 232), 56, 56)
    font = QFont()
    font.setFamilies(["Nebula UI", "Segoe Fluent Icons"])
    font.setPixelSize(150)
    path = QPainterPath()
    path.addText(0, 0, font, code)
    box = path.boundingRect()
    if box.width() > 0:
        fit = min(142 / box.width(), 142 / box.height())
        paint.translate(128, 128)
        paint.scale(fit, fit)
        paint.translate(-box.center().x(), -box.center().y())
        paint.fillPath(path, QColor("#ffffff"))
    paint.end()
    _badges[key] = QIcon(picture)
    return _badges[key]


class Switch(QWidget):
    changed = pyqtSignal(bool)

    def __init__(self, on: bool = False):
        super().__init__()
        self.on = on
        self._at = 1.0 if on else 0.0
        self.setFixedSize(46, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._move = QVariantAnimation(self)
        self._move.setDuration(140)
        self._move.valueChanged.connect(self._step)

    def _step(self, value: Any) -> None:
        self._at = float(value)
        self.update()

    def set(self, on: bool) -> None:
        self.on = on
        self._move.stop()
        self._move.setStartValue(self._at)
        self._move.setEndValue(1.0 if on else 0.0)
        self._move.start()

    def _flip(self) -> None:
        self.set(not self.on)
        self.changed.emit(self.on)

    def mouseReleaseEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.LeftButton and self.rect().contains(a0.position().toPoint()):
            self._flip()

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._flip()
        else:
            super().keyPressEvent(a0)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        room = QRectF(1, 2, 44, 22)
        paint.setPen(QPen(QColor(look.colors[0]) if self.hasFocus() else QColor(170, 190, 235, 120), 1.3))
        paint.setBrush(QColor(20, 28, 56, 170))
        paint.drawRoundedRect(room, 11, 11)
        if self._at > 0:
            paint.setOpacity(self._at)
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(look.gradient(-10, 0, 80, 0))
            paint.drawRoundedRect(room, 11, 11)
            paint.setOpacity(1)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor("#ffffff"))
        paint.drawEllipse(QPointF(12 + 22 * self._at, 13), 7.5, 7.5)


_backs: dict[tuple[str, int, int], QPixmap] = {}


def look_color(index: int, alpha: int) -> QColor:
    color = QColor(look.colors[index])
    color.setAlpha(alpha)
    return color


def paint_back(widget: QWidget, share: float, radius: float = 8, sky: str = "panel-status.png") -> None:
    """The see-through nebula behind every window. share is how solid it is, so 0.25 is 75% transparent."""
    if win.LINUX:
        share = win.solid(share)
    paint = QPainter(widget)
    paint.setRenderHint(QPainter.RenderHint.Antialiasing)
    room = QRectF(widget.rect())
    shape = QPainterPath()
    shape.addRoundedRect(room, radius, radius)
    paint.fillPath(shape, QColor(5, 8, 22, round(255 * share)))
    if veil := getattr(widget, "veil", 0.0):  # it is over something bright
        paint.fillPath(shape, QColor(5, 8, 22, round(255 * veil)))
    key = (sky + look.colors[0] + look.colors[2], widget.width() // 40, widget.height() // 40)
    back = _backs.get(key)
    if back is None:
        whole = QPixmap(art("back-" + sky))  # in the colors of the theme
        if whole.isNull():
            whole = QPixmap(art("base/" + sky))
        if whole.isNull():
            whole = QPixmap(art(sky))
        back = QPixmap()
        if not whole.isNull():
            inner = whole.copy(12, 12, whole.width() - 24, whole.height() - 24)
            back = inner.scaled(widget.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        if len(_backs) > 12:
            _backs.clear()
        _backs[key] = back
    if not back.isNull():
        paint.save()
        paint.setClipPath(shape)
        paint.setOpacity(min(1.0, share * 1.15))
        paint.drawPixmap(widget.rect(), back)
        paint.restore()
    glow = QRadialGradient(room.width() * 0.18, 0, max(260.0, room.width() * 0.55))  # light that comes from the top
    glow.setColorAt(0, look_color(0, 46))
    glow.setColorAt(1, look_color(1, 0))
    paint.fillPath(shape, glow)
    paint.setPen(QPen(look.gradient(0, 0, room.width(), room.height(), 190), 1.4))
    paint.setBrush(Qt.BrushStyle.NoBrush)
    paint.drawRoundedRect(room.adjusted(0.7, 0.7, -0.7, -0.7), radius, radius)


class NebulaWindow(QWidget):
    """A window with our own see-through frame. Drag the top to move it, to the top edge to maximize it, and to the
    left or right edge for half the screen."""

    EDGE = 7
    app_name = "Nebula"
    app_code = "\ue734"

    def __init__(self, title: str, size: tuple[int, int], smallest: tuple[int, int] = (520, 380)):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowMinMaxButtonsHint | Qt.WindowType.WindowCloseButtonHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(title)
        self.setWindowIcon(app_badge(self.app_code))
        self.setMouseTracking(True)
        self.setMinimumSize(*smallest)
        self._normal: QRect | None = None
        self._grab: QPoint | None = None
        self._edges = Qt.Edge(0)
        self._start = QRect()
        self._ready = False
        self._clean: Callable[[], None] | None = None
        self.veil = 0.0  # more dark behind it, while it is over something bright

        whole = QVBoxLayout(self)
        whole.setContentsMargins(2, 2, 2, 2)
        whole.setSpacing(0)
        self.top = QFrame()
        self.top.setFixedHeight(42)
        bar = QHBoxLayout(self.top)
        bar.setContentsMargins(12, 5, 6, 3)
        bar.setSpacing(4)
        sign = QLabel()
        sign.setPixmap(self.windowIcon().pixmap(QSize(20, 20)))
        bar.addWidget(sign)
        bar.addSpacing(5)
        self.title = label(title, "title")
        self.title.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        bar.addWidget(self.title)
        self.tools = QHBoxLayout()
        self.tools.setSpacing(4)
        bar.addSpacing(8)
        bar.addLayout(self.tools)
        bar.addStretch(1)
        bar.addWidget(button("\ue921", self.showMinimized, "frame", "Minimize"))
        self._max = button("\ue922", self.toggle_max, "frame", "Maximize")
        bar.addWidget(self._max)
        bar.addWidget(button("\ue8bb", self.close, "close", "Close"))
        whole.addWidget(self.top)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(0)
        whole.addLayout(self.body, 1)
        self.top.installEventFilter(self)
        self.setStyleSheet(style())
        self._place(size)

    def _place(self, size: tuple[int, int]) -> None:
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        room = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1040)
        width, height = min(size[0], room.width() - 40), min(size[1], room.height() - 40)
        shift = 26 * (sum(1 for w in QApplication.topLevelWidgets() if isinstance(w, NebulaWindow) and w.isVisible()) % 6)
        self.setGeometry(room.x() + (room.width() - width) // 2 + shift, room.y() + (room.height() - height) // 2 + shift, width, height)

    def rename(self, title: str) -> None:
        self.setWindowTitle(title)
        self.title.setText(title)

    def restyle(self) -> None:
        self.setStyleSheet(style())
        self.setWindowIcon(app_badge(self.app_code))
        self.update()

    def come(self) -> None:
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
        win.to_front(int(self.winId()))

    def showEvent(self, a0: Any) -> None:
        super().showEvent(a0)
        if not self._ready:
            self._ready = True
            win.glass(int(self.winId()))
            win.set_app_id(int(self.winId()), "NebulaMapper." + self.app_name.replace(" ", ""))

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, look.windows, 0 if self._normal else 8)

    # ---- moving, sizing and snapping

    def toggle_max(self) -> None:
        if self._normal:
            self.setGeometry(self._normal)
            self._normal = None
        else:
            self._fill("all")
        self._max.setText("\ue923" if self._normal else "\ue922")
        self.update()

    def _fill(self, side: str) -> None:
        screen = self.screen()
        if not screen:
            return
        if not self._normal:
            self._normal = self._start if self._grab and not self._start.isNull() else self.geometry()
        room = screen.availableGeometry()
        half = room.width() // 2
        if side == "left":
            room.setWidth(half)
        elif side == "right":
            room.setLeft(room.left() + half)
        self.setGeometry(room)
        self._max.setText("\ue923")
        self.update()

    def _edge_at(self, spot: QPoint) -> Qt.Edge:
        edges = Qt.Edge(0)
        if self._normal:
            return edges
        if spot.x() < self.EDGE:
            edges |= Qt.Edge.LeftEdge
        if spot.x() >= self.width() - self.EDGE:
            edges |= Qt.Edge.RightEdge
        if spot.y() < self.EDGE:
            edges |= Qt.Edge.TopEdge
        if spot.y() >= self.height() - self.EDGE:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _show_edge(self, edges: Qt.Edge) -> None:
        sides = edges.value
        shape = {
            0: None,
            Qt.Edge.LeftEdge.value: Qt.CursorShape.SizeHorCursor,
            Qt.Edge.RightEdge.value: Qt.CursorShape.SizeHorCursor,
            Qt.Edge.TopEdge.value: Qt.CursorShape.SizeVerCursor,
            Qt.Edge.BottomEdge.value: Qt.CursorShape.SizeVerCursor,
            (Qt.Edge.LeftEdge | Qt.Edge.TopEdge).value: Qt.CursorShape.SizeFDiagCursor,
            (Qt.Edge.RightEdge | Qt.Edge.BottomEdge).value: Qt.CursorShape.SizeFDiagCursor,
        }.get(sides, Qt.CursorShape.SizeBDiagCursor)
        if shape is None:
            self.unsetCursor()
        else:
            self.setCursor(shape)

    def eventFilter(self, a0: Any, a1: Any) -> bool:
        if a0 is self.top:
            kind = a1.type()
            if kind == QEvent.Type.MouseButtonDblClick and a1.button() == Qt.MouseButton.LeftButton:
                self._grab = None
                self.toggle_max()
                return True
            if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease):
                spot = self.top.mapTo(self, a1.position().toPoint())
                if kind == QEvent.Type.MouseButtonPress and a1.button() == Qt.MouseButton.LeftButton:
                    self._press(spot, a1.globalPosition().toPoint(), True)
                elif kind == QEvent.Type.MouseMove and a1.buttons() & Qt.MouseButton.LeftButton:
                    self._drag(a1.globalPosition().toPoint())
                elif kind == QEvent.Type.MouseButtonRelease:
                    self._drop(a1.globalPosition().toPoint())
                return True
        return super().eventFilter(a0, a1)

    def _press(self, spot: QPoint, glob: QPoint, move: bool) -> None:
        self._edges = self._edge_at(spot)
        self._start = self.geometry()
        self._grab = glob if move or self._edges.value else None

    def _drag(self, glob: QPoint) -> None:
        if self._grab is None:
            return
        by = glob - self._grab
        if not self._edges.value:
            if self._normal:
                if by.manhattanLength() < 8:
                    return
                # Pulled loose from the full screen: the window gets its own size back under the mouse
                share = (glob.x() - self.x()) / max(1, self.width())
                old = self._normal
                self._normal = None
                self._max.setText("\ue922")
                self.setGeometry(round(glob.x() - old.width() * share), glob.y() - 20, old.width(), old.height())
                self._start, self._grab = self.geometry(), glob
                return
            self.move(self._start.topLeft() + by)
            return
        room = QRect(self._start)
        if self._edges & Qt.Edge.LeftEdge:
            room.setLeft(min(room.left() + by.x(), room.right() - self.minimumWidth()))
        if self._edges & Qt.Edge.RightEdge:
            room.setRight(max(room.right() + by.x(), room.left() + self.minimumWidth()))
        if self._edges & Qt.Edge.TopEdge:
            room.setTop(min(room.top() + by.y(), room.bottom() - self.minimumHeight()))
        if self._edges & Qt.Edge.BottomEdge:
            room.setBottom(max(room.bottom() + by.y(), room.top() + self.minimumHeight()))
        self.setGeometry(room)

    def _drop(self, glob: QPoint) -> None:
        moved = self._grab is not None and (glob - self._grab).manhattanLength() > 8
        if moved and not self._edges.value and not self._normal:
            screen = QApplication.screenAt(glob) or self.screen()
            if screen:
                room = screen.geometry()
                if glob.y() <= room.top() + 3:
                    self._fill("all")
                elif glob.x() <= room.left() + 3:
                    self._fill("left")
                elif glob.x() >= room.right() - 3:
                    self._fill("right")
        self._grab = None
        self._edges = Qt.Edge(0)

    def mousePressEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.LeftButton:
            self._press(a0.position().toPoint(), a0.globalPosition().toPoint(), False)

    def mouseMoveEvent(self, a0: Any) -> None:
        if a0.buttons() & Qt.MouseButton.LeftButton:
            self._drag(a0.globalPosition().toPoint())
        else:
            self._show_edge(self._edge_at(a0.position().toPoint()))

    def mouseReleaseEvent(self, a0: Any) -> None:
        self._drop(a0.globalPosition().toPoint())


class Ask(QWidget):
    """A question on top of a window, in its own look. Answers through the given functions."""

    def __init__(self, over: QWidget, title: str, text: str, choices: list[tuple[str, Callable[[], Any] | None]], field: str | None = None):
        super().__init__(over)
        self.setGeometry(over.rect())
        self.field = None
        middle = QVBoxLayout(self)
        middle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card = QFrame()
        card.setObjectName("ask")
        card.setMinimumWidth(380)
        card.setMaximumWidth(520)
        r, g, b = dark(look.colors[0], 0.075)
        card.setStyleSheet(f"#ask {{ background: rgb({r}, {g}, {b}); border: 1px solid {look.colors[0]}; border-radius: 12px; }}")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(22, 18, 22, 18)
        inside.setSpacing(12)
        inside.addWidget(label(title, "big", True))
        if text:
            inside.addWidget(label(text, "", True))
        if field is not None:
            from PyQt6.QtWidgets import QLineEdit

            self.field = QLineEdit(field)
            self.field.selectAll()
            self.field.returnPressed.connect(lambda: self._answer(choices[0][1]))
            inside.addWidget(self.field)
        row = QHBoxLayout()
        row.addStretch(1)
        for index, (name, action) in enumerate(choices):
            row.addWidget(button(name, lambda a=action: self._answer(a), "main" if index == 0 else ""))
        inside.addLayout(row)
        middle.addWidget(card)
        self.show()
        self.raise_()
        (self.field or self).setFocus()

    def _answer(self, action: Callable[..., Any] | None) -> None:
        text = self.field.text() if self.field else None
        self.hide()
        self.deleteLater()
        if action:
            action(text) if text is not None else action()

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Escape:
            self._answer(None)

    def mousePressEvent(self, a0: Any) -> None:
        a0.accept()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(2, 4, 14, 150))
        paint.drawRoundedRect(self.rect(), 8, 8)


class Note(QWidget):
    """A card in the corner of the screen, over everything, that never takes the keyboard."""

    showing: list["Note"] = []

    def __init__(self, title: str, text: str = "", kind: str = ""):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | win.TOOL | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setStyleSheet(style())
        self.setFixedWidth(360)
        self.kind = kind
        row = QHBoxLayout(self)
        row.setContentsMargins(18, 14, 14, 14)
        row.setSpacing(14)
        if kind == "remind":
            row.addWidget(label("\ue823", "icon"), 0, Qt.AlignmentFlag.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(3)
        words.addWidget(label(title, "title", True))
        if text:
            words.addWidget(label(text, "dim", True))
        row.addLayout(words, 1)
        if kind == "remind":
            words.addSpacing(6)
            line = QHBoxLayout()
            line.addWidget(button("5 more minutes", lambda: self._later(title)))
            line.addWidget(button("Done", self.close, "main"))
            line.addStretch(1)
            words.addLayout(line)
        else:
            QTimer.singleShot(4200, self.close)

    def _later(self, title: str) -> None:
        import time

        from nebula_apps import extras

        extras.add_reminder(time.time() + 300, title)
        self.close()

    def come(self) -> None:
        if self.kind != "remind":  # only the last one of these is worth reading
            for other in [n for n in Note.showing if n.kind != "remind"]:
                other.close()
        Note.showing.append(self)
        self.adjustSize()
        self.show()
        Note.place()

    @staticmethod
    def place() -> None:
        screen = QApplication.primaryScreen()
        if not screen:
            return
        room = screen.availableGeometry()
        bottom = room.bottom() - 14
        for note in Note.showing:
            note.move(room.right() - note.width() - 14, bottom - note.height())
            bottom -= note.height() + 8

    def closeEvent(self, a0: Any) -> None:
        if self in Note.showing:
            Note.showing.remove(self)
        Note.place()
        super().closeEvent(a0)

    def mousePressEvent(self, a0: Any) -> None:
        if self.kind != "remind":
            self.close()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(QColor(look.colors[0]))
        paint.setBrush(QColor(*dark(look.colors[0], 0.075)))
        paint.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 11, 11)
        paint.end()


def toast(over: QWidget, text: str) -> None:
    """A short message at the bottom of a window."""
    for old in over.findChildren(QLabel, "toast", Qt.FindChildOption.FindDirectChildrenOnly):
        old.hide()  # one after the other, never on top of each other
    note = QLabel(text, over)
    note.setObjectName("toast")
    r, g, b = dark(look.colors[1], 0.12)
    note.setStyleSheet(f"background: rgb({r}, {g}, {b}); border: 1px solid {look.colors[1]}; border-radius: 9px; padding: 9px 18px; font-weight: 700;")
    note.adjustSize()
    note.move((over.width() - note.width()) // 2, over.height() - note.height() - 22)
    note.show()
    QTimer.singleShot(2600, note.deleteLater)


def fill(widget: QWidget) -> QWidget:
    widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    return widget
