"""All fonts on this PC, with your own words in each, your favorites, and every sign a font has."""

import os
from typing import Any

from PyQt6.QtCore import QAbstractListModel, QModelIndex, QRect, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QPainter, QRawFont
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLineEdit, QListView, QMenu, QStackedWidget, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, NebulaWindow, art, button, label, look, mark, read_json, style, toast, write_json

WORDS = "The quick brown fox jumps over the lazy dog 0123456789"


class Names(QAbstractListModel):
    def __init__(self) -> None:
        super().__init__()
        self.names: list[str] = []

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self.names)

    def data(self, index: QModelIndex, role: int = 0) -> Any:
        return self.names[index.row()] if role in (0, Qt.ItemDataRole.AccessibleTextRole) else None

    def show(self, names: list[str]) -> None:
        self.beginResetModel()
        self.names = names
        self.endResetModel()


class Rows(QStyledItemDelegate):
    words, tall, bold, slant = WORDS, 26, False, False
    stars: set[str] = set()

    def sizeHint(self, option: Any, index: Any) -> QSize:
        return QSize(200, self.tall + 46)

    def paint(self, painter: Any, option: Any, index: Any) -> None:
        room = QRect(option.rect).adjusted(4, 3, -4, -3)
        on = option.state & QStyle.StateFlag.State_Selected
        over = option.state & QStyle.StateFlag.State_MouseOver
        ground = QColor(look.colors[0])
        ground.setAlpha(80 if on else 42 if over else 18)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ground)
        painter.drawRoundedRect(room, 9, 9)
        name = index.data()
        small = QFont("Nebula UI")
        small.setPixelSize(12)
        painter.setFont(small)
        painter.setPen(QColor(SOFT))
        painter.drawText(room.adjusted(14, 7, -10, 0), Qt.AlignmentFlag.AlignTop, name)
        if name in self.stars:
            painter.setPen(QColor("#ffd05a"))
            painter.drawText(room.adjusted(14, 7, -14, 0), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight, "\ue734")
        font = QFont(name)
        font.setPixelSize(self.tall)
        font.setBold(self.bold)
        font.setItalic(self.slant)
        painter.setFont(font)
        painter.setPen(QColor(TEXT))
        painter.drawText(room.adjusted(14, 20, -10, -4), Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine, self.words)
        painter.restore()


def stars() -> set[str]:
    found = read_json(art("fonts.json"), [])
    return {str(f) for f in found} if isinstance(found, list) else set()


class Cells(QStyledItemDelegate):
    """One sign in a square."""

    family = ""

    def sizeHint(self, option: Any, index: Any) -> QSize:
        return QSize(54, 54)

    def paint(self, painter: Any, option: Any, index: Any) -> None:
        room = QRect(option.rect).adjusted(2, 2, -2, -2)
        over = option.state & QStyle.StateFlag.State_MouseOver
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        ground = QColor(look.colors[0] if over else "#ffffff")
        ground.setAlpha(110 if over else 12)
        painter.setBrush(ground)
        painter.drawRoundedRect(room, 7, 7)
        font = QFont(self.family)
        font.setPixelSize(26)
        painter.setFont(font)
        painter.setPen(QColor(TEXT))
        painter.drawText(room, Qt.AlignmentFlag.AlignCenter, index.data())
        painter.restore()


def signs(family: str) -> list[str]:
    raw = QRawFont.fromFont(QFont(family))
    found = []
    for first, last in ((0x21, 0x2FFF), (0xA640, 0xABFF), (0xE000, 0xF8FF), (0xFB00, 0xFFFD), (0x1D400, 0x1D7FF), (0x1F300, 0x1FAFF)):
        found += [chr(n) for n in range(first, last + 1) if raw.supportsCharacter(n)]
    return [s for s in found if s.isprintable() or 0xE000 <= ord(s) <= 0xF8FF]


class Fonts(NebulaWindow):
    app_name, app_code = "Fonts", "\ue8d2"

    def __init__(self, _: str = ""):
        super().__init__("Fonts", (900, 680), (600, 380))
        self.stars_only = False
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 14, 14)
        room.setSpacing(9)
        top = QHBoxLayout()
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a font")
        self.find.setFixedWidth(210)
        self.find.textChanged.connect(self._show)
        self.words = QLineEdit()
        self.words.setPlaceholderText("Type your own words")
        self.words.textChanged.connect(self._words)
        top.addWidget(self.find)
        top.addWidget(self.words, 1)
        self.only = button("\ue734", self._only, "", "Only your favorites")
        top.addWidget(self.only)
        self.bold = button("Bold", lambda: self._flip("bold", self.bold))
        self.slant = button("Italic", lambda: self._flip("slant", self.slant))
        top.addWidget(self.bold)
        top.addWidget(self.slant)
        from nebula_apps.settings import Slide

        top.addWidget(Slide(14, 72, " px", 26, self._size, 110))
        room.addLayout(top)
        self.model, self.rows = Names(), Rows()
        self.list = QListView()
        self.list.setModel(self.model)
        self.list.setItemDelegate(self.rows)
        self.list.setMouseTracking(True)
        self.list.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.list.setUniformItemSizes(True)
        self.list.doubleClicked.connect(lambda index: self._copy(index.data()))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.list)
        self.pages.addWidget(self._signs_page())
        room.addWidget(self.pages, 1)
        foot = QHBoxLayout()
        self.said = label("", "dim")
        foot.addWidget(self.said, 1)
        foot.addWidget(button("Add a font...", self._add, "", "From a .ttf or .otf file"))
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self._show()

    def _signs_page(self) -> QWidget:
        page = QWidget()
        whole = QVBoxLayout(page)
        whole.setContentsMargins(0, 0, 0, 0)
        head = QHBoxLayout()
        head.addWidget(button("\ue72b", lambda: self._leave_signs(), "tool", "Back"))
        self.which = label("", "h2")
        head.addWidget(self.which, 1)
        whole.addLayout(head)
        self.cells, self.cell = Names(), Cells()
        self.sheet = QListView()
        self.sheet.setViewMode(QListView.ViewMode.IconMode)
        self.sheet.setResizeMode(QListView.ResizeMode.Adjust)
        self.sheet.setMovement(QListView.Movement.Static)
        self.sheet.setUniformItemSizes(True)
        self.sheet.setMouseTracking(True)
        self.sheet.setModel(self.cells)
        self.sheet.setItemDelegate(self.cell)
        self.sheet.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.sheet.clicked.connect(lambda index: self._copy(index.data()))
        self.sheet.entered.connect(lambda index: self.said.setText(self._about(index.data())))
        whole.addWidget(self.sheet, 1)
        return page

    @staticmethod
    def _about(sign: str) -> str:
        try:
            import unicodedata

            name = unicodedata.name(sign, "").capitalize()
        except ImportError:
            name = ""
        return f"U+{ord(sign):04X}   {name}   Click it to copy it."

    def signs(self, name: str) -> None:
        """Everything a font can write."""
        found = signs(name)
        self.cell.family = name
        self.cells.show(found)
        self.which.setText(name)
        self.pages.setCurrentIndex(1)
        self.sheet.scrollToTop()
        self.said.setText(f"{len(found)} signs. Click one to copy it.")

    def _leave_signs(self) -> None:
        self.pages.setCurrentIndex(0)
        self._show()

    def _only(self) -> None:
        self.stars_only = not self.stars_only
        mark(self.only, self.stars_only)
        self._leave_signs()

    def _star(self, name: str) -> None:
        now = stars()
        write_json(art("fonts.json"), sorted(now ^ {name}))
        self._show()

    def _show(self) -> None:
        words = self.find.text().lower().split()
        mine = stars()
        self.rows.stars = mine
        self.pages.setCurrentIndex(0)
        names = [n for n in QFontDatabase.families() if not n.startswith("@") and not QFontDatabase.isPrivateFamily(n) and all(w in n.lower() for w in words)]
        if self.stars_only:
            names = [n for n in names if n in mine]
        self.model.show(names)
        self.said.setText(f"{len(names)} fonts. A double click copies the name, a right click does more." if names or not self.stars_only else "No favorites yet. Right-click a font to make it one.")

    def _words(self, text: str) -> None:
        self.rows.words = text or WORDS
        self.list.viewport().update()  # type: ignore[union-attr]

    def _flip(self, what: str, made: Any) -> None:
        setattr(self.rows, what, not getattr(self.rows, what))
        mark(made, getattr(self.rows, what))
        self.list.viewport().update()  # type: ignore[union-attr]

    def _size(self, value: int) -> None:
        self.rows.tall = value
        self.list.doItemsLayout()

    def _copy(self, name: str) -> None:
        QApplication.clipboard().setText(name)  # type: ignore[union-attr]
        toast(self, f"Copied: {name}")

    def _menu(self, spot: Any) -> None:
        index = self.list.indexAt(spot)
        if index.isValid():
            name = index.data()
            menu = QMenu(self)
            menu.setStyleSheet(style())
            menu.addAction("All its signs", lambda: self.signs(name))
            menu.addAction("Not a favorite any more" if name in stars() else "Make it a favorite", lambda: self._star(name))
            menu.addAction("Copy the name", lambda: self._copy(name))
            menu.exec(self.list.mapToGlobal(spot))

    def _add(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Fonts", win.known_folder("Downloads"), "Fonts (*.ttf *.otf *.ttc)")
        good = 0
        for path in paths:
            if QFontDatabase.addApplicationFont(path) < 0:
                continue
            good += self._keep(os.path.normpath(path))
        if paths:
            self._show()
            toast(self, f"{good} added, only for you" if good else "That is not a font we can add")

    @staticmethod
    def _keep(path: str) -> bool:
        """Only for this user, so that nobody has to be an administrator."""
        import shutil

        name = os.path.basename(path)
        try:
            if win.LINUX:
                place = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "fonts")
                os.makedirs(place, exist_ok=True)
                shutil.copy2(path, place)
                win.in_background(lambda: win.quiet("fc-cache", place) and None)
                return True
            place = os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "Windows", "Fonts")
            os.makedirs(place, exist_ok=True)
            target = os.path.join(place, name)
            shutil.copy2(path, target)
            win.reg_set(r"Software\Microsoft\Windows NT\CurrentVersion\Fonts", f"{os.path.splitext(name)[0]} (TrueType)", target)
            import ctypes

            ctypes.windll.gdi32.AddFontResourceW(ctypes.c_wchar_p(target))
            ctypes.windll.user32.PostMessageW(0xFFFF, 0x1D, 0, 0)  # tells open programs that there is a new font
            return True
        except (OSError, KeyError):
            return False
