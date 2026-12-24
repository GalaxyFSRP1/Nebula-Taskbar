"""Your screenshots in one place: look, copy, read, change, throw away."""

import os
from typing import Any

from PyQt6.QtCore import QObject, QSize, Qt, QTimer, QUrl, QMimeData, pyqtSignal
from PyQt6.QtGui import QIcon, QImage, QImageReader, QPixmap
from PyQt6.QtWidgets import QAbstractItemView, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMenu, QVBoxLayout

from nebula_apps import capture, win
from nebula_apps.look import NebulaWindow, button, label, style, toast, when

ENDS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")
MOST = 400


def newest(count: int = MOST) -> list[tuple[str, float]]:
    """The files in the folder for screenshots, the last one first."""
    found = []
    try:
        with os.scandir(capture.folder()) as all_:
            for one in all_:
                if one.name.lower().endswith(ENDS) and one.is_file():
                    found.append((one.path, one.stat().st_mtime))
    except OSError:
        return []
    return sorted(found, key=lambda f: -f[1])[:count]


def small(path: str, wide: int, high: int) -> QImage:
    """Read in the size that is needed, which is much faster for big pictures."""
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and (size.width() > wide or size.height() > high):
        reader.setScaledSize(size.scaled(wide, high, Qt.AspectRatioMode.KeepAspectRatio))
    return reader.read()


class _Reader(QObject):
    made = pyqtSignal(int, str, QImage)


class _List(QListWidget):
    """Pictures can be dragged out of it into other programs."""

    def mimeData(self, items: Any) -> QMimeData:
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(i.data(Qt.ItemDataRole.UserRole)) for i in items])
        return data


class Gallery(NebulaWindow):
    app_name, app_code = "Screenshots", "\ue722"

    def __init__(self, _: str = ""):
        super().__init__("Screenshots", (980, 700), (620, 400))
        self.turn, self.stamp = 0, None
        self.reader = _Reader()
        self.reader.made.connect(self._made)
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 14, 14)
        room.setSpacing(9)
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find one by name or date")
        self.search.textChanged.connect(self._sift)
        top.addWidget(self.search, 1)
        top.addWidget(button("Take one", self._take, "main"))
        top.addWidget(button("Open the folder", lambda: self._open("files " + capture.folder())))
        room.addLayout(top)
        self.list = _List()
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setMovement(QListWidget.Movement.Static)
        self.list.setIconSize(QSize(210, 130))
        self.list.setGridSize(QSize(232, 178))
        self.list.setUniformItemSizes(True)
        self.list.setWordWrap(True)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setDragEnabled(True)
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.itemDoubleClicked.connect(lambda item: self._open("pictures " + item.data(Qt.ItemDataRole.UserRole)))
        self.list.itemSelectionChanged.connect(self._chosen)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        room.addWidget(self.list, 1)
        foot = QHBoxLayout()
        foot.setSpacing(6)
        self.said = label("", "dim")
        foot.addWidget(self.said, 1)
        self.tools = [button(name, action, "", tip) for name, action, tip in self._things()]
        for one in self.tools:
            foot.addWidget(one)
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self.beat = QTimer(self)
        self.beat.setInterval(2500)
        self.beat.timeout.connect(self._look)
        self.beat.start()
        self._look()
        self._chosen()

    def _things(self) -> list[tuple[str, Any, str]]:
        return [
            ("Copy", self._copy, "Ctrl+C"),
            ("Edit", lambda: self._each("paint "), "In Paint"),
            ("Read text", self._read, "Copies the words in it"),
            ("Pin", self._pin, "Keeps it over your windows"),
            ("Delete", self._drop, "Del. It goes to the " + ("trash" if win.LINUX else "recycle bin")),
        ]

    @staticmethod
    def _open(what: str) -> None:
        from nebula_apps.hub import open_app

        open_app(what)

    def _take(self) -> None:
        from nebula_apps.hub import shot

        self.showMinimized()
        QTimer.singleShot(350, shot)

    def _look(self) -> None:
        """Again when something in the folder changed."""
        try:
            stamp = os.stat(capture.folder()).st_mtime_ns
        except OSError:
            stamp = 0
        if stamp == self.stamp:
            return
        self.stamp = stamp
        self.turn += 1
        turn, files = self.turn, newest()
        chosen = set(self._paths())
        self.list.clear()
        blank = QPixmap(210, 130)
        blank.fill(Qt.GlobalColor.transparent)
        for path, moment in files:
            item = QListWidgetItem(QIcon(blank), when(moment))
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(os.path.basename(path))
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.list.addItem(item)
            item.setSelected(path in chosen)
        self._sift()
        self._chosen()

        def work() -> None:
            for index, (path, _) in enumerate(files):
                if turn != self.turn:
                    return
                try:
                    self.reader.made.emit(turn * 10000 + index, path, small(path, 420, 260))
                except RuntimeError:
                    return  # the window is closed

        win.in_background(work)

    def _made(self, number: int, path: str, image: QImage) -> None:
        turn, index = divmod(number, 10000)
        item = self.list.item(index)
        if turn == self.turn and item is not None and not image.isNull():
            item.setIcon(QIcon(QPixmap.fromImage(image)))

    def _sift(self) -> None:
        words = self.search.text().lower().split()
        for index in range(self.list.count()):
            if item := self.list.item(index):
                text = (item.text() + " " + item.toolTip()).lower()
                item.setHidden(not all(w in text for w in words))

    def _paths(self) -> list[str]:
        return [i.data(Qt.ItemDataRole.UserRole) for i in self.list.selectedItems()]

    def _chosen(self) -> None:
        count = len(self._paths())
        for one in self.tools:
            one.setEnabled(bool(count))
        self.said.setText(f"{count} chosen. Drag them into any program." if count else f"{self.list.count()} pictures" if self.list.count() else "Nothing here yet. Take one, and press Save.")

    def _each(self, app: str) -> None:
        if paths := self._paths():
            self._open(app + paths[0])

    def _copy(self) -> None:
        paths = self._paths()
        if len(paths) == 1:
            capture.copy(QImage(paths[0]), paths[0])
        elif paths:
            from PyQt6.QtWidgets import QApplication

            data = QMimeData()
            data.setUrls([QUrl.fromLocalFile(p) for p in paths])
            QApplication.clipboard().setMimeData(data)  # type: ignore[union-attr]
        if paths:
            toast(self, "Copied")

    def _read(self) -> None:
        if paths := self._paths():
            capture.read_words(QImage(paths[0]))

    def _pin(self) -> None:
        for path in self._paths()[:6]:
            image = QImage(path)
            if not image.isNull():
                capture.pin(image)

    def _drop(self) -> None:
        if paths := self._paths():
            win.file_job("delete", [os.path.normpath(p) for p in paths])
            QTimer.singleShot(300, self._look)

    def _menu(self, spot: Any) -> None:
        if not self._paths():
            return
        menu = QMenu(self)
        menu.setStyleSheet(style())
        for name, action, _ in self._things():
            menu.addAction(name, action)
        menu.exec(self.list.mapToGlobal(spot))

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Delete:
            self._drop()
        elif a0.key() == Qt.Key.Key_C and a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._copy()
        else:
            super().keyPressEvent(a0)

    def closeEvent(self, a0: Any) -> None:
        self.turn += 1
        super().closeEvent(a0)
