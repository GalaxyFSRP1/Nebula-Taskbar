"""All fonts on this PC, with your own words in each."""

import os
from typing import Any

from PyQt6.QtCore import QAbstractListModel, QModelIndex, QRect, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QPainter
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLineEdit, QListView, QMenu, QStyle, QStyledItemDelegate, QVBoxLayout

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, NebulaWindow, button, label, look, mark, toast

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
        font = QFont(name)
        font.setPixelSize(self.tall)
        font.setBold(self.bold)
        font.setItalic(self.slant)
        painter.setFont(font)
        painter.setPen(QColor(TEXT))
        painter.drawText(room.adjusted(14, 20, -10, -4), Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine, self.words)
        painter.restore()


class Fonts(NebulaWindow):
    app_name, app_code = "Fonts", "\ue8d2"

    def __init__(self, _: str = ""):
        super().__init__("Fonts", (900, 680), (600, 380))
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
        room.addWidget(self.list, 1)
        foot = QHBoxLayout()
        self.said = label("", "dim")
        foot.addWidget(self.said, 1)
        foot.addWidget(button("Add a font...", self._add, "", "From a .ttf or .otf file"))
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self._show()

    def _show(self) -> None:
        words = self.find.text().lower().split()
        names = [n for n in QFontDatabase.families() if not n.startswith("@") and not QFontDatabase.isPrivateFamily(n) and all(w in n.lower() for w in words)]
        self.model.show(names)
        self.said.setText(f"{len(names)} fonts. A double click copies the name.")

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
            menu = QMenu(self)
            menu.addAction("Copy the name", lambda: self._copy(index.data()))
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
