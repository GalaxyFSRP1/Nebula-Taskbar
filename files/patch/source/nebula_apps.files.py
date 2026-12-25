"""The file explorer: tabs, a grid or a list, a preview, search in all folders below, zip and unzip."""

import logging
import os
import shutil
import threading
import time
import zipfile
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QByteArray, QDir, QEvent, QFileInfo, QItemSelectionModel, QMimeData, QModelIndex, QObject, QPoint, QRect, QSize, QSortFilterProxyModel, QStringListModel, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QFileSystemModel, QFontMetrics, QIcon, QImageReader, QKeySequence, QPixmap, QShortcut, QTextLayout, QTextOption
from PyQt6.QtWidgets import (
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QAbstractItemView,
    QApplication,
    QCompleter,
    QFileIconProvider,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListView,
    QMenu,
    QProgressBar,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from nebula_apps import win
from nebula_apps.files_more import SMALL, QuickLook, Thumbs, change_picture
from nebula_apps.look import Ask, NebulaWindow, Tabs, button, fill, glyph_icon, label, mark, nav_button, read_json, toast, when, write_json, art
from nebula_apps.settings import LinkCard, size

log = logging.getLogger("nebula")

KINDS = {
    "\ue8b9": "png jpg jpeg gif bmp webp svg ico tif tiff heic avif psd",
    "\ue714": "mp4 mkv mov avi webm wmv m4v",
    "\ue8d6": "mp3 wav flac ogg m4a aac opus wma",
    "\uf012": "zip rar 7z tar gz bz2 xz cab iso",
    "\ue8a5": "txt md doc docx rtf odt pdf log csv xls xlsx ppt pptx epub",
    "\ue943": "py js ts tsx jsx css html htm json yaml yml xml c cpp h cs java go rs lua sh ps1 bat cmd ini toml sql php vue",
    "\ue8d2": "ttf otf woff woff2",
}
PICTURES = set("png jpg jpeg gif bmp webp svg ico".split())
MUSIC = set("mp3 m4a aac wav wma flac ogg opus".split())
VIDEO = set("mp4 mkv mov avi webm wmv m4v".split())
WORDS = set((KINDS["\ue943"] + " txt md log csv").split())
RUNS = {"exe", "lnk", "url", "msi", "scr", "appref-ms"}
PLACES = (("Desktop", "\ue7f9"), ("Downloads", "\ue896"), ("Documents", "\ue8a5"), ("Pictures", "\ue8b9"), ("Music", "\ue8d6"), ("Videos", "\ue714"))
HOME = ""
SHELLS = {"cmd": "cmd", "cmd.exe": "cmd", "powershell": "powershell", "powershell.exe": "powershell", "pwsh": "powershell", "wt": "wt", "wt.exe": "wt", "terminal": "", "bash": ""}
SIZES = (56, 88, 128, 176)
SKIP = ("$Recycle.Bin", "System Volume Information", ".git", "node_modules", "__pycache__")
SORTS = (("Name", 0), ("Date", 3), ("Size", 1), ("Kind", 2))


class Icons(QFileIconProvider):
    """Folders and files in the theme colors. Programs keep their own icon. All made beforehand, because the file
    list asks for them from another thread."""

    def __init__(self) -> None:
        super().__init__()
        self.folder = glyph_icon("\ue8b7", 90)
        self.plain = glyph_icon("\ue7c3", 90, False)
        self.by_end = {end: icon for code, ends in KINDS.items() for icon in [glyph_icon(code, 90)] for end in ends.split()}

    def icon(self, kind: Any) -> QIcon:  # type: ignore[override]
        if not isinstance(kind, QFileInfo):
            return self.folder if kind == QFileIconProvider.IconType.Folder else self.plain
        if kind.isDir():
            return self.folder if len(kind.filePath()) > 3 else super().icon(kind)
        end = kind.suffix().lower()
        return super().icon(kind) if end in RUNS else self.by_end.get(end, self.plain)


class Names(QSortFilterProxyModel):
    """Folders first, and file10 after file9."""

    def __init__(self, model: QFileSystemModel, parent: QObject):
        super().__init__(parent)
        self.setSourceModel(model)
        self.model_ = model
        self.setDynamicSortFilter(True)

    def lessThan(self, left: QModelIndex, right: QModelIndex) -> bool:
        a, b = self.model_.fileInfo(left), self.model_.fileInfo(right)
        up = self.sortOrder() == Qt.SortOrder.AscendingOrder
        if a.isDir() != b.isDir():
            return a.isDir() == up
        column = left.column()
        if column == 1 and not a.isDir():
            return a.size() < b.size()
        if column == 3:
            return a.lastModified() < b.lastModified()
        if column == 2 and a.suffix().lower() != b.suffix().lower():
            return a.suffix().lower() < b.suffix().lower()
        return natural(a.fileName()) < natural(b.fileName())


def natural(name: str) -> list[tuple[int, int, str]]:
    import re

    return [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.split(r"(\d+)", name.lower()) if part]


class Work(QObject):
    """Something slow in the background, like searching or zipping."""

    found = pyqtSignal(object)
    done = pyqtSignal(str)

    def __init__(self, parent: QObject):
        super().__init__(parent)
        self.stop = threading.Event()

    def start(self, job: Callable[["Work"], str]) -> None:
        def run() -> None:
            try:
                answer = job(self)
            except Exception as error:
                log.warning("File work did not finish", exc_info=True)
                answer = f"That did not work: {error}"
            try:
                self.done.emit(answer)
            except RuntimeError:
                pass

        threading.Thread(target=run, daemon=True).start()


def free_name(path: str) -> str:
    """The same name with a number behind it, if it is taken."""
    base, end = os.path.splitext(path)
    if os.path.isdir(path):
        base, end = path, ""
    count, name = 2, path
    while os.path.exists(name):
        name = f"{base} ({count}){end}"
        count += 1
    return name


def zip_up(paths: list[str], target: str) -> str:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as made:
        for path in paths:
            top = os.path.dirname(path)
            if os.path.isdir(path):
                for folder, _, names in os.walk(path):
                    made.write(folder, os.path.relpath(folder, top))
                    for name in names:
                        file = os.path.join(folder, name)
                        if os.path.normcase(file) != os.path.normcase(target):
                            made.write(file, os.path.relpath(file, top))
            else:
                made.write(path, os.path.relpath(path, top))
    return f"Made {os.path.basename(target)}"


def unzip(path: str) -> str:
    target = free_name(os.path.splitext(path)[0])
    root = os.path.realpath(target)
    with zipfile.ZipFile(path) as opened:
        for item in opened.infolist():
            # A zip must never write outside its own folder
            if os.path.commonpath([root, os.path.realpath(os.path.join(target, item.filename))]) != root:
                return "This zip is not safe, so it was not unpacked"
        opened.extractall(target)
    return f"Unpacked to {os.path.basename(target)}"


PACKED = (".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")


def unpack(path: str) -> str:
    """A zip or a tar. Nothing in it can get out of its own folder."""
    if path.lower().endswith(".zip"):
        return unzip(path)
    import tarfile

    name = os.path.basename(path)
    end = next(e for e in sorted(PACKED, key=len, reverse=True) if name.lower().endswith(e))
    target = free_name(os.path.join(os.path.dirname(path), name[: -len(end)]))
    root = os.path.realpath(target)
    with tarfile.open(path) as opened:
        parts = [m for m in opened.getmembers() if m.isfile() or m.isdir()]  # no links and no devices
        for one in parts:
            if os.path.commonpath([root, os.path.realpath(os.path.join(target, one.name))]) != root:
                return "This archive is not safe, so it was not unpacked"
            one.mode = 0o755 if one.isdir() or one.mode & 0o100 else 0o644
        os.makedirs(target, exist_ok=True)
        opened.extractall(target, parts)
    return f"Unpacked to {os.path.basename(target)}"


def many_names(paths: list[str], pattern: str) -> list[str]:
    """New names from one pattern: # is a number, * is the old name. The end of each file stays."""
    import re

    made = []
    wide = len(str(len(paths)))
    if "#" not in pattern and "*" not in pattern:
        pattern += " #"
    for number, path in enumerate(paths, 1):
        name = os.path.basename(path)
        root, end = (name, "") if os.path.isdir(path) else os.path.splitext(name)
        made.append(re.sub(r"#+", lambda m: str(number).zfill(max(wide, len(m[0]))), pattern).replace("*", root).strip() + end)
    return made


def rename_many(paths: list[str], names: list[str]) -> str:
    """All or nothing. First to names nobody has, so that a and b can also change places."""
    targets = [os.path.join(os.path.dirname(p), n) for p, n in zip(paths, names)]
    low = [os.path.normcase(t) for t in targets]
    if any(not n or set(n) & set("/" if win.LINUX else '<>:"/\\|?*') or n in (".", "..") or (n[-1] in " ." and not win.LINUX) for n in names):
        return "A name can't have a / in it" if win.LINUX else "A name can't have any of these: < > : \" / \\ | ? *"
    if len(set(low)) != len(low):
        return "Two of them would get the same name"
    own = {os.path.normcase(p) for p in paths}
    if any(os.path.exists(t) and os.path.normcase(t) not in own for t in targets):
        return "One of these names is taken"
    done: list[tuple[str, str]] = []
    try:
        for step in (lambda i: (paths[i], f"{paths[i]}.nebula-{i}"), lambda i: (f"{paths[i]}.nebula-{i}", targets[i])):
            for index in range(len(paths)):
                was, now = step(index)
                os.rename(was, now)
                done.append((was, now))
    except OSError as error:
        for was, now in reversed(done):
            try:
                os.rename(now, was)
            except OSError:
                log.warning("%s could not get its old name back", now)
        return f"Nothing was renamed: {error.strerror}"
    return f"{len(paths)} renamed"


def print_of(path: str, stop: threading.Event | None = None) -> str:
    """The SHA-256 of a file."""
    import hashlib

    made = hashlib.sha256()
    with open(path, "rb") as file:
        while part := file.read(1 << 20):
            if stop and stop.is_set():
                return ""
            made.update(part)
    return made.hexdigest()


def branch_of(folder: str) -> str:
    """The git branch of a folder, or nothing."""
    for _ in range(40):
        spot = os.path.join(folder, ".git")
        try:
            if os.path.isfile(spot):  # a second working folder says where the real one is
                with open(spot, encoding="utf-8") as file:
                    spot = os.path.join(folder, file.read(2000).partition("gitdir:")[2].strip())
            with open(os.path.join(spot, "HEAD"), encoding="utf-8") as file:
                text = file.read(500).strip()
            return text.removeprefix("ref: refs/heads/") if text.startswith("ref:") else text[:7]
        except (OSError, ValueError):
            above = os.path.dirname(folder)
            if above == folder:
                break
            folder = above
    return ""


class Preview(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("card")
        self.setFixedWidth(270)
        inside = QVBoxLayout(self)
        inside.setContentsMargins(14, 14, 14, 14)
        inside.setSpacing(8)
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setMinimumHeight(170)
        self.name = label("", "", True)
        self.facts = label("", "dim", True)
        self.words = label("", "dim", True)
        self.words.setAlignment(Qt.AlignmentFlag.AlignTop)
        for part in (self.picture, self.name, self.facts):
            inside.addWidget(part)
        inside.addWidget(self.words, 1)

    def _folder(self, path: str) -> tuple[str, str]:
        """How much is in a folder, and what changed last. Stops counting at 2000, so a huge folder is no wait."""
        folders, files = 0, []
        try:
            with os.scandir(path) as here:
                for one in here:
                    if one.is_dir():
                        folders += 1
                    elif not one.name.startswith(("desktop.ini", ".")):
                        files.append((one.stat().st_mtime, one.name))
                    if folders + len(files) >= 2000:
                        return "More than 2000 things inside", ""
        except OSError:
            return "Can't look inside", ""
        said = [f"{n} {word if n == 1 else word + 's'}" for n, word in ((folders, "folder"), (len(files), "file")) if n]
        last = [name for _, name in sorted(files, reverse=True)[:6]]
        return ", ".join(said) or "Empty", "Changed last:\n" + "\n".join(last) if last else ""

    def show_file(self, path: str, icon: QIcon) -> None:
        info = QFileInfo(path)
        end = info.suffix().lower()
        self.words.clear()
        self.name.setText(info.fileName() or path)
        facts = [when(info.lastModified().toMSecsSinceEpoch() / 1000)]
        if not info.isDir():
            facts.insert(0, size(info.size()))
        else:
            inside, newest = self._folder(path)
            facts.insert(0, inside)
            self.words.setText(newest)
        picture = QPixmap()
        if end in PICTURES and info.size() < 80_000_000:
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            whole = reader.size()
            if whole.isValid():
                facts.append(f"{whole.width()} x {whole.height()}")
                if whole.width() > 484 or whole.height() > 400:
                    reader.setScaledSize(whole.scaled(484, 400, Qt.AspectRatioMode.KeepAspectRatio))
                picture = QPixmap.fromImageReader(reader)
                picture.setDevicePixelRatio(2 if picture.width() > 242 else 1)
        elif end in WORDS and info.size() < 5_000_000:
            try:
                with open(path, encoding="utf-8", errors="replace") as file:
                    self.words.setText(file.read(900))
            except OSError:
                pass
        self.picture.setPixmap(picture if not picture.isNull() else icon.pixmap(QSize(96, 96)))
        self.facts.setText("\n".join(facts))


class Tiles(QStyledItemDelegate):
    """Every big icon gets the same room, so that a long name can use two lines."""

    def __init__(self, view: QListView, thumbs: Thumbs):
        super().__init__(view)
        self.view, self.thumbs = view, thumbs

    def sizeHint(self, option: Any, index: Any) -> QSize:
        return self.view.gridSize() - QSize(6, 6)

    def paint(self, painter: Any, option: Any, index: Any) -> None:
        full = QStyleOptionViewItem(option)
        self.initStyleOption(full, index)
        name, icon, room = full.text, QIcon(full.icon), full.rect.adjusted(5, 7, -5, -3)
        full.text, full.icon = "", QIcon()
        full.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, full, painter, full.widget)
        high = full.decorationSize.height()
        if small := self.thumbs.of(index.data(QFileSystemModel.Roles.FilePathRole) or ""):
            sharp = self.view.devicePixelRatioF()
            wide = small.size().scaled(room.width(), high, Qt.AspectRatioMode.KeepAspectRatio) if max(small.width(), small.height()) > high else small.size()
            shown = small.scaled(wide * sharp, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            painter.drawImage(QRect(room.center().x() - wide.width() // 2 + 1, room.top() + (high - wide.height()) // 2, wide.width(), wide.height()), shown)
        else:
            icon.paint(painter, QRect(room.left(), room.top(), room.width(), high))
        painter.save()
        painter.setFont(full.font)
        painter.setPen(QColor("#ffffff"))
        words = QTextLayout(name, full.font)
        wrap = QTextOption(Qt.AlignmentFlag.AlignHCenter)
        wrap.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        words.setTextOption(wrap)
        words.beginLayout()
        line = words.createLine()
        line.setLineWidth(room.width())
        first = line.textLength()
        words.endLayout()
        fits = QFontMetrics(full.font)
        y = room.top() + high + 5
        for text in (name[:first].rstrip(), fits.elidedText(name[first:].strip(), Qt.TextElideMode.ElideMiddle, room.width())):
            painter.drawText(QRect(room.left(), y, room.width(), fits.height()), Qt.AlignmentFlag.AlignCenter, text)
            y += fits.height()
        painter.restore()


def _same_drive(one: str, other: str) -> bool:
    if win.LINUX:
        try:
            return os.stat(one).st_dev == os.stat(other).st_dev
        except OSError:
            return False
    return os.path.splitdrive(one)[0].lower() == os.path.splitdrive(other)[0].lower()


class Files(NebulaWindow):
    app_name, app_code = "Files", "\ue8b7"

    def __init__(self, path: str = HOME):
        super().__init__("Files", (1180, 740), (720, 440))
        self.saved = read_json(art("files.json"), {})
        self.icons = Icons()
        self.model = QFileSystemModel(self)
        self.model.setIconProvider(self.icons)
        self.model.setReadOnly(False)
        self.model.setNameFilterDisables(False)
        self.model.setRootPath("")
        self._hidden(bool(self.saved.get("hidden", False)))
        self.model.fileRenamed.connect(lambda *_: self._count())
        self.sorted = Names(self.model, self)
        self.sorted.sort(0, Qt.SortOrder.AscendingOrder)
        self.tabs_: list[dict[str, Any]] = []
        self.search: Work | None = None
        self.results: list[str] = []
        self.undos: list[tuple[str, list[tuple[str, str]]]] = []
        self.shut: list[str] = []
        self.console: Any = None
        self.thumbs = Thumbs(self)

        self.tabs = Tabs(self.close_tab)
        self.tabs.setMovable(True)
        self.tabs.currentChanged.connect(lambda _: self._show())
        self.tabs.tabMoved.connect(lambda a, b: self.tabs_.insert(b, self.tabs_.pop(a)))
        self.tools.addWidget(self.tabs)
        self.tools.addWidget(button("\ue710", lambda: self.new_tab(HOME), "tool", "New tab (Ctrl+T)"))
        self.tools.addStretch(1)

        bar = QHBoxLayout()
        bar.setContentsMargins(10, 2, 10, 6)
        bar.setSpacing(4)
        self.back = button("\ue72b", lambda: self.step(-1), "tool", "Back (Alt+Left)")
        self.ahead = button("\ue72a", lambda: self.step(1), "tool", "Forward (Alt+Right)")
        self.up = button("\ue74a", self.go_up, "tool", "Up (Alt+Up)")
        for part in (self.back, self.ahead, self.up, button("\ue72c", self.refresh, "tool", "Refresh (F5)")):
            bar.addWidget(part)
        self.path = QLineEdit()
        self.path.returnPressed.connect(self._typed_path)
        self.path.setAccessibleName("Folder")
        self.path.setToolTip("A folder, or a command: cmd, powershell, git status...")
        self.below = QStringListModel(self)
        ending = QCompleter(self.below, self)
        ending.setCompletionMode(QCompleter.CompletionMode.InlineCompletion)
        ending.setCaseSensitivity(Qt.CaseSensitivity.CaseSensitive if win.LINUX else Qt.CaseSensitivity.CaseInsensitive)
        self.path.setCompleter(ending)
        self.path.textEdited.connect(self._folders_below)
        bar.addWidget(self.path, 3)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Search here (Ctrl+F)")
        self.find.setClearButtonEnabled(True)
        self._wait = QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.setInterval(260)
        self._wait.timeout.connect(self._search)
        self.find.textChanged.connect(lambda _: self._wait.start())
        bar.addWidget(self.find, 1)
        self.grid_button = button("\ue8a9", lambda: self.set_view(True), "tool", "Big icons")
        self.list_button = button("\ue8fd", lambda: self.set_view(False), "tool", "Details")
        self.side_button = button("\ue946", self.toggle_preview, "tool", "Preview")
        self.shell = button("\ue756", lambda: self.terminal(self.here()), "tool", "Terminal here (Shift+F4)" if win.LINUX else "Command Prompt here (Shift+F4). Right-click for more")
        self.shell.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.shell.customContextMenuRequested.connect(lambda spot: self._shell_menu(self, self.here()).exec(self.shell.mapToGlobal(spot)))
        self.more = button("\ue712", self._more, "tool", "More")
        for part in (self.grid_button, self.list_button, self.side_button, self.shell, self.more):
            bar.addWidget(part)
        self.body.addLayout(bar)

        upper = QWidget()
        middle = QHBoxLayout(upper)
        middle.setContentsMargins(10, 0, 10, 0)
        middle.setSpacing(10)
        side = QScrollArea()
        side.setObjectName("places")
        side.setFixedWidth(208)
        side.setWidgetResizable(True)
        side.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.places = QWidget()
        self.places_list = QVBoxLayout(self.places)
        self.places_list.setContentsMargins(6, 6, 6, 6)
        self.places_list.setSpacing(2)
        side.setWidget(self.places)
        middle.addWidget(side)

        self.stack = QStackedWidget()
        self.home = QScrollArea()
        self.home.setWidgetResizable(True)
        self.details = QTreeView()
        self.details.setRootIsDecorated(False)
        self.details.setItemsExpandable(False)
        self.details.setUniformRowHeights(True)
        self.details.setModel(self.sorted)
        self.details.setIconSize(QSize(20, 20))
        self.details.setSortingEnabled(True)
        column, up = self.saved.get("sort") or (0, True)
        self.details.sortByColumn(column, Qt.SortOrder.AscendingOrder if up else Qt.SortOrder.DescendingOrder)
        head = self.details.header()
        head.sortIndicatorChanged.connect(lambda column, order: self._save(sort=[column, order == Qt.SortOrder.AscendingOrder]))
        head.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        head.setStretchLastSection(False)
        for column, wide in ((1, 90), (2, 110), (3, 150)):
            head.resizeSection(column, wide)
        self.big = QListView()
        self.big.setViewMode(QListView.ViewMode.IconMode)
        self.big.setResizeMode(QListView.ResizeMode.Adjust)
        self.big.setMovement(QListView.Movement.Snap)
        self.big.setWordWrap(True)
        self.big.setItemDelegate(Tiles(self.big, self.thumbs))
        self.thumbs.ready.connect(lambda: self.big.viewport().update())
        self._size_icons(self.saved.get("size", SIZES[0]))
        self.big.setModel(self.sorted)
        self.big.setSelectionModel(self.details.selectionModel())
        for view in (self.details, self.big):
            view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            view.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)
            view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            view.customContextMenuRequested.connect(lambda spot, view=view: self._menu(view, spot))
            view.doubleClicked.connect(self._open_index)
            view.viewport().installEventFilter(self)
            view.viewport().setAcceptDrops(True)
        self.details.selectionModel().selectionChanged.connect(lambda *_: self._count())
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(150)
        self._soon.timeout.connect(self._amount)
        for change in (self.sorted.rowsInserted, self.sorted.rowsRemoved, self.model.directoryLoaded):
            change.connect(lambda *_: self._soon.start())
        self.hits = QTreeView()
        self.hits.setRootIsDecorated(False)
        self.hits.setUniformRowHeights(True)
        self.hits.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.hits.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.hits.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.hits.customContextMenuRequested.connect(lambda spot: self._menu(self.hits, spot))
        self.hits.doubleClicked.connect(lambda index: self.open_path(index.siblingAtColumn(0).data(Qt.ItemDataRole.UserRole)))
        for part in (self.home, self.details, self.big, self.hits):
            self.stack.addWidget(part)
        middle.addWidget(fill(self.stack), 1)
        self.preview = Preview()
        self.preview.hide()
        middle.addWidget(self.preview)
        self.halves = QSplitter(Qt.Orientation.Vertical)
        self.halves.setChildrenCollapsible(False)
        self.halves.setHandleWidth(8)
        self.halves.setStyleSheet("QSplitter::handle { background: transparent; }")
        self.halves.addWidget(upper)
        self.body.addWidget(self.halves, 1)

        foot = QHBoxLayout()
        foot.setContentsMargins(16, 5, 16, 7)
        self.said = label("", "foot")
        self.space = label("", "foot")
        foot.addWidget(self.said, 1)
        foot.addWidget(self.space)
        self.body.addLayout(foot)

        for keys, action in {
            "Ctrl+T": lambda: self.new_tab(self.here()),
            "Ctrl+W": lambda: self.close_tab(self.tabs.currentIndex()),
            "Ctrl+Tab": lambda: self.tabs.setCurrentIndex((self.tabs.currentIndex() + 1) % self.tabs.count()),
            "Alt+Left": lambda: self.step(-1),
            "Alt+Right": lambda: self.step(1),
            "Alt+Up": self.go_up,
            "F5": self.refresh,
            "Ctrl+F": self.find.setFocus,
            "Ctrl+L": lambda: (self.path.setFocus(), self.path.selectAll()),
            "Ctrl+Shift+N": self.new_folder,
            "Ctrl+H": self.toggle_hidden,
            "Ctrl+P": self.toggle_preview,
            "Ctrl+Shift+T": self.tab_again,
            "Ctrl+Shift+F": self.search_inside,
            "F4": self.toggle_console,
            "Shift+F4": lambda: self.terminal(self.here()),
        }.items():
            QShortcut(QKeySequence(keys), self, action)
        for view in (self.details, self.big, self.hits):
            view.installEventFilter(self)
        mark(self.side_button, bool(self.saved.get("preview", True)))
        self.set_view(bool(self.saved.get("grid", True)))
        kept = [p for p in self.saved.get("tabs", []) if os.path.isdir(p)] if self.saved.get("keep") and path == HOME else []
        for one in kept[:12] or [path]:
            self.new_tab(one)

    # ---- tabs and places

    def here(self) -> str:
        index = self.tabs.currentIndex()
        if not 0 <= index < len(self.tabs_):
            return HOME
        tab = self.tabs_[index]
        return tab["way"][tab["at"]]

    def new_tab(self, path: str) -> None:
        self.tabs_.append({"way": [path], "at": 0})
        self.tabs.setCurrentIndex(self.tabs.add(""))
        self._show()

    def close_tab(self, index: int) -> None:
        if len(self.tabs_) < 2:
            self.close()
            return
        gone = self.tabs_.pop(index)
        self.shut = [*self.shut[-19:], gone["way"][gone["at"]]]
        self.tabs.removeTab(index)
        self._show()

    def tab_again(self) -> None:
        """The tab you closed last."""
        if self.shut:
            self.new_tab(self.shut.pop())

    def go(self, path: str) -> None:
        if path and not os.path.isdir(path):
            toast(self, "That folder is not there")
            return
        tab = self.tabs_[self.tabs.currentIndex()]
        if path != self.here():
            tab["way"] = [*tab["way"][: tab["at"] + 1], path]
            tab["at"] += 1
        self._show()

    def step(self, by: int) -> None:
        tab = self.tabs_[self.tabs.currentIndex()]
        if 0 <= tab["at"] + by < len(tab["way"]):
            tab["at"] += by
            self._show()

    def go_up(self) -> None:
        here = self.here()
        if here:
            above = os.path.dirname(here.rstrip("\\/"))
            self.go(above if above and above != here and len(here) > 3 else HOME)

    def refresh(self) -> None:
        here = self.here()
        self._places()
        if not here:
            self._home()
        elif self.find.text():
            self._search()
        else:
            # Asking the list to filter again is what makes it read the folder once more
            self.model.setRootPath("")
            self._show()

    def _typed_path(self) -> None:
        """A folder, a file, or a command that runs in this folder."""
        line, here = self.path.text().strip(), self.here()
        text = os.path.expanduser(os.path.expandvars(line.strip('"')))
        if line.lower() in SHELLS:
            self.path.setText(here or "Home")
            self.terminal(here, SHELLS[line.lower()])
            return
        if line.startswith(">"):
            self.command(line[1:].strip())
            return
        if len(text) == 2 and text[1] == ":":
            text += "\\"
        path = os.path.normpath(os.path.join(here, text))
        if not text or text.lower() == "home":
            self.go(HOME)
        elif os.path.isfile(path):
            self.open_path(path)
        elif not os.path.isdir(path) and not os.path.isabs(text) and shutil.which(line.split()[0].strip('"')):
            self.command(line)
            return
        else:
            self.go(path)
        self.stack.currentWidget().setFocus()

    def _folders_below(self, text: str) -> None:
        """Ends the name of a folder for you while you type a path."""
        top = os.path.dirname(text)
        if not os.path.isabs(text) or text.startswith("\\\\"):  # another PC may take long to answer
            self.below.setStringList([])
            return
        try:
            with os.scandir(top) as inside:
                self.below.setStringList(sorted((os.path.join(top, e.name) for e in inside if e.is_dir()), key=str.lower)[:5000])
        except OSError:
            self.below.setStringList([])

    # ---- the command line

    def toggle_console(self) -> None:
        if self.console is None:
            from nebula_apps.console import Console

            self.console = Console(lambda: self.here() or os.path.expanduser("~"), self.go, self._out_of_console, self.toggle_console)
            holder = QWidget()
            around = QVBoxLayout(holder)
            around.setContentsMargins(10, 0, 10, 0)
            around.addWidget(self.console)
            self.console_box = holder
            self.halves.addWidget(holder)
            self.halves.setSizes([460, 230])
            self.halves.setStretchFactor(0, 1)
            self.halves.setStretchFactor(1, 0)
        elif self.console_box.isVisible():
            self.console_box.hide()
            self.stack.currentWidget().setFocus()
            return
        self.console_box.show()
        self.console.moved()
        self.console.line.setFocus()

    def command(self, line: str) -> None:
        """Runs it in the command line under the files."""
        self.path.setText(self.here() or "Home")
        if self.console is None or not self.console_box.isVisible():
            self.toggle_console()
        self.console.line.setFocus()
        if line:
            self.console.run(line)

    def _out_of_console(self, line: str) -> None:
        if line == "close":
            self.toggle_console()
        else:
            self.terminal(self.here(), "", line)

    def run_file(self, path: str) -> None:
        """A script, in the command line."""
        end, name = path.lower().rsplit(".", 1)[-1], os.path.basename(path)
        if win.LINUX:
            import shlex

            self.command({"py": "python3 ", "js": "node "}.get(end, "bash ") + shlex.quote("./" + name))
            return
        starts = {"py": "py " if shutil.which("py") else "python ", "js": "node ", "ps1": "powershell -NoProfile -ExecutionPolicy Bypass -File "}
        self.command(starts.get(end, "") + f'".\\{name}"')

    def _show(self) -> None:
        index = self.tabs.currentIndex()
        if not 0 <= index < len(self.tabs_):
            return
        self._stop_search()
        for big in self.findChildren(QuickLook):
            big.leave()
        if self.find.text():
            self.find.blockSignals(True)
            self.find.clear()
            self.find.blockSignals(False)
        here = self.here()
        name = (os.path.basename(here) or here) if here else "Home"
        self.tabs.setTabText(index, name)
        self.setWindowTitle(name)
        self.title.hide()
        self.path.setText(here or "Home")
        tab = self.tabs_[index]
        self.back.setEnabled(tab["at"] > 0)
        self.ahead.setEnabled(tab["at"] < len(tab["way"]) - 1)
        self.up.setEnabled(bool(here))
        self._places()
        if here:
            self.details.selectionModel().clear()
            root = self.sorted.mapFromSource(self.model.setRootPath(here))
            self.details.setRootIndex(root)
            self.big.setRootIndex(root)
            self.stack.setCurrentWidget(self.big if self.grid else self.details)
            self.stack.currentWidget().setFocus()
        else:
            self._home()
            self.stack.setCurrentWidget(self.home)
        self._count()
        if self.console:
            self.console.moved()

    def _places(self) -> None:
        while (item := self.places_list.takeAt(0)) is not None:
            if part := item.widget():
                part.deleteLater()
        here = os.path.normcase(self.here())

        def add(name: str, icon: str, path: str) -> None:
            place = nav_button(icon, name, lambda: self.go(path))
            place.setToolTip(path or "Home")
            mark(place, os.path.normcase(path) == here)
            self.places_list.addWidget(place)

        add("Home", "\ue80f", HOME)
        for name, icon in PLACES:
            path = win.known_folder(name)
            if os.path.isdir(path):
                add(name, icon, path)
        pinned = [p for p in self.saved.get("pinned", []) if os.path.isdir(p)]
        if pinned:
            self._heading("Pinned")
            for path in pinned:
                add(os.path.basename(path) or path, "\ue718", path)
        self._heading("Drives")
        for letter, name, _, _ in win.drives():
            add(win.drive_title(letter, name), "\ueda2", win.drive_folder(letter))
        self.places_list.addWidget(nav_button("\ue74d", win.BIN, lambda: win.open_it("shell:RecycleBinFolder")))
        self.places_list.addStretch(1)

    def _heading(self, text: str) -> None:
        heading = label(text, "h2")
        heading.setContentsMargins(12, 10, 0, 2)  # in line with the signs under it
        self.places_list.addWidget(heading)

    def _home(self) -> None:
        inside = QWidget()
        column = QVBoxLayout(inside)
        column.setContentsMargins(2, 0, 12, 12)
        column.setSpacing(8)
        column.addWidget(label("Your folders", "h2"))
        grid = QGridLayout()
        grid.setSpacing(8)
        for index, (name, icon) in enumerate(PLACES):
            path = win.known_folder(name)
            grid.addWidget(LinkCard(name, "", lambda path=path: self.go(path), "\ue76c", icon), index // 3, index % 3)
        column.addLayout(grid)
        column.addWidget(label("Drives", "h2"))
        for letter, name, total, free in win.drives():
            tile = LinkCard(win.drive_title(letter, name), f"{size(free)} free of {size(total)}", lambda letter=letter: self.go(win.drive_folder(letter)), "\ue76c", "\ueda2")
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setRange(0, 1000)
            bar.setValue(round(1000 * (total - free) / max(1, total)))
            bar.setFixedWidth(220)
            tile.layout().insertWidget(2, bar)  # type: ignore[union-attr]
            column.addWidget(tile)
        recent = [p for p in self.saved.get("recent", []) if os.path.exists(p)][:12]
        if recent:
            column.addWidget(label("Opened before", "h2"))
            for path in recent:
                column.addWidget(LinkCard(os.path.basename(path), os.path.dirname(path), lambda path=path: self.open_path(path)))
        column.addStretch(1)
        self.home.setWidget(inside)

    # ---- views

    def set_view(self, grid: bool) -> None:
        self.grid = grid
        mark(self.grid_button, grid)
        mark(self.list_button, not grid)
        self._save(grid=grid)
        if self.stack.currentWidget() in (self.details, self.big):
            self.stack.setCurrentWidget(self.big if grid else self.details)

    def toggle_preview(self) -> None:
        self._save(preview=not self.saved.get("preview", True))
        mark(self.side_button, self.saved["preview"])
        self._count()

    def _hidden(self, on: bool) -> None:
        kinds = QDir.Filter.AllEntries | QDir.Filter.NoDotAndDotDot
        self.model.setFilter(kinds | QDir.Filter.Hidden | QDir.Filter.System if on else kinds)

    def toggle_hidden(self) -> None:
        now = not self.saved.get("hidden", False)
        self._save(hidden=now)
        self._hidden(now)
        toast(self, "Hidden files are shown" if now else "Hidden files are hidden")

    def _save(self, **changes: Any) -> None:
        self.saved.update(changes)
        try:
            write_json(art("files.json"), self.saved)
        except OSError:
            log.debug("Could not save the view", exc_info=True)

    def _count(self) -> None:
        here = self.here()
        chosen = self.chosen()
        if self.stack.currentWidget() is self.home:
            self.said.setText("")
        elif chosen:
            total = sum(os.path.getsize(p) for p in chosen if os.path.isfile(p))
            self.said.setText(f"{len(chosen)} selected" + (f", {size(total)}" if total else ""))
        else:
            self._amount()
        if here:
            try:
                branch = branch_of(here)
                self.space.setText((f"git: {branch}     " if branch else "") + f"{size(shutil.disk_usage(here).free)} free")
            except OSError:
                self.space.setText("")
        else:
            self.space.setText("")
        path = chosen[-1] if chosen else here
        self.preview.setVisible(bool(path) and self.saved.get("preview", True))
        if path and self.saved.get("preview", True):
            if path:
                self.preview.show_file(path, self.icons.icon(QFileInfo(path)))

    def _amount(self) -> None:
        """How many are in here, while none is chosen."""
        if self.stack.currentWidget() in (self.details, self.big) and self.here() and not self.chosen():
            count = self.sorted.rowCount(self.details.rootIndex())
            self.said.setText("Empty" if not count else "1 item" if count == 1 else f"{count} items")

    def _size_icons(self, wide: int) -> None:
        wide = wide if wide in SIZES else SIZES[0]
        self.big.setIconSize(QSize(wide, wide))
        self.big.setGridSize(QSize(max(118, wide + 34), wide + 66))

    def _bigger(self, by: int) -> None:
        at = max(0, min(len(SIZES) - 1, SIZES.index(self.big.iconSize().width()) + by))
        self._size_icons(SIZES[at])
        self._save(size=SIZES[at])

    def _sort(self, column: int) -> None:
        head = self.details.header()
        up = column in (0, 2)  # the newest and the biggest first
        if head.sortIndicatorSection() == column:
            up = head.sortIndicatorOrder() != Qt.SortOrder.AscendingOrder
        self.details.sortByColumn(column, Qt.SortOrder.AscendingOrder if up else Qt.SortOrder.DescendingOrder)

    def quick_look(self) -> None:
        if paths := self.chosen():
            QuickLook(self, paths[-1], self._next_file, WORDS)

    def _next_file(self, by: int) -> str:
        view = self.stack.currentWidget()
        now = view.currentIndex()
        after = now.sibling(now.row() + by, 0)
        if not after.isValid():
            return ""
        picks = view.selectionModel()
        picks.setCurrentIndex(after, QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows)
        view.scrollTo(after)
        return next(iter(self.chosen()), "")

    def chosen(self) -> list[str]:
        if self.stack.currentWidget() is self.hits:
            picks = self.hits.selectionModel()
            return [i.data(Qt.ItemDataRole.UserRole) for i in picks.selectedRows(0)] if picks else []
        picks = self.details.selectionModel()
        if not picks or self.stack.currentWidget() is self.home:
            return []
        paths = dict.fromkeys(self.model.filePath(self.sorted.mapToSource(i.siblingAtColumn(0))) for i in picks.selectedIndexes())
        return [os.path.normpath(p) for p in paths]

    # ---- opening

    def _open_index(self, index: QModelIndex) -> None:
        self.open_path(os.path.normpath(self.model.filePath(self.sorted.mapToSource(index))))

    def open_path(self, path: str) -> None:
        if os.path.isdir(path):
            self.go(path)
            return
        recent = [path, *(p for p in self.saved.get("recent", []) if p != path)][:20]
        self._save(recent=recent)
        if self.saved.get("ours", True) and path.lower().rsplit(".", 1)[-1] in PICTURES:
            from nebula_apps.hub import open_app

            open_app(f'pictures "{path}"')
            return
        if self.saved.get("ours", True) and path.lower().rsplit(".", 1)[-1] in MUSIC:
            self.with_ours("music", path)
            return
        win.open_it(path, folder=os.path.dirname(path))

    # ---- search

    def _stop_search(self) -> None:
        if self.search:
            self.search.stop.set()
            self.search = None

    def _search(self) -> None:
        self._stop_search()
        words = self.find.text().lower().split()
        here = self.here() or os.path.expanduser("~")
        if not words:
            if self.stack.currentWidget() is self.hits:
                self._show()
            return
        def job(work: Work) -> str:
            batch: list[str] = []
            count, sent = 0, time.monotonic()
            for folder, folders, names in os.walk(here):
                if work.stop.is_set():
                    return ""
                folders[:] = [f for f in folders if f not in ("$Recycle.Bin", "System Volume Information")]
                for name in folders + names:
                    if all(word in name.lower() for word in words):
                        batch.append(os.path.join(folder, name))
                        count += 1
                if batch and (len(batch) > 100 or time.monotonic() - sent > 0.25):
                    work.found.emit(batch)
                    batch, sent = [], time.monotonic()
                if count >= 3000:
                    break
            if batch:
                work.found.emit(batch)
            return f"{count} found" if count < 3000 else "The first 3000 are shown"

        self._hunt("Searching...", job)

    def search_inside(self) -> None:
        """Finds text files by what is written in them."""
        start = self.here() or os.path.expanduser("~")

        def look_for(text: str) -> None:
            words = text.strip().lower()
            if not words:
                return
            self._stop_search()

            def job(work: Work) -> str:
                count = 0
                for folder, folders, names in os.walk(start):
                    folders[:] = [f for f in folders if f not in SKIP]
                    for name in names:
                        if work.stop.is_set():
                            return ""
                        path = os.path.join(folder, name)
                        if name.lower().rsplit(".", 1)[-1] not in WORDS:
                            continue
                        try:
                            if not os.path.isfile(path) or os.path.getsize(path) > 8_000_000:
                                continue
                            with open(path, encoding="utf-8", errors="replace") as file:
                                hit = words in file.read().lower()
                        except OSError:
                            continue
                        if hit:
                            work.found.emit([path])
                            count += 1
                            if count >= 2000:
                                return "The first 2000 are shown"
                return f"{count} with that text"

            self._hunt("Reading files...", job)

        Ask(self, "Search inside files", "Text and code, here and in all folders below.", [("Search", look_for), ("Cancel", lambda *_: None)], "")

    def _hunt(self, start: str, job: Callable[[Work], str]) -> None:
        """Runs a job that finds files, and lists them while it is still looking."""
        from PyQt6.QtGui import QStandardItem, QStandardItemModel

        model = QStandardItemModel(self.hits)
        model.setHorizontalHeaderLabels(["Name", "Folder"])
        self.hits.setModel(model)
        self.hits.setColumnWidth(0, 330)
        self.hits.selectionModel().selectionChanged.connect(lambda *_: self._count())
        self.stack.setCurrentWidget(self.hits)
        self.said.setText(start)
        work = Work(self)
        self.search = work

        def add(paths: list[str]) -> None:
            if work is not self.search:
                return
            for path in paths:
                name = QStandardItem(self.icons.icon(QFileInfo(path)), os.path.basename(path))
                name.setData(path, Qt.ItemDataRole.UserRole)
                model.appendRow([name, QStandardItem(os.path.dirname(path))])
            self.said.setText(f"{model.rowCount()} found so far")

        work.found.connect(add)
        work.done.connect(lambda text: self.said.setText(text) if work is self.search else None)
        work.start(job)

    def find_twins(self, folder: str) -> None:
        """Files with exactly the same content. The ones that belong together are listed one after the other."""
        self._stop_search()

        def job(work: Work) -> str:
            sizes: dict[int, list[str]] = {}
            for here, folders, names in os.walk(folder):
                if work.stop.is_set():
                    return ""
                folders[:] = [f for f in folders if f not in ("$Recycle.Bin", "System Volume Information", ".git", "node_modules")]
                for name in names:
                    path = os.path.join(here, name)
                    try:
                        total = os.path.getsize(path)
                    except OSError:
                        continue
                    if total and not os.path.islink(path):
                        sizes.setdefault(total, []).append(path)
            count = spare = 0
            for total, paths in sorted(((t, p) for t, p in sizes.items() if len(p) > 1), reverse=True):
                same: dict[str, list[str]] = {}
                for path in paths:
                    try:
                        mark_ = print_of(path, work.stop)
                    except OSError:
                        continue
                    if work.stop.is_set():
                        return ""
                    same.setdefault(mark_, []).append(path)
                for twins in same.values():
                    if len(twins) > 1:
                        work.found.emit(twins)
                        count += len(twins) - 1
                        spare += total * (len(twins) - 1)
            return f"{count} files are there more than once. Without them you have {size(spare)} more" if count else "No file is there twice"

        self._hunt("Comparing files...", job)

    def _check_file(self, path: str) -> None:
        def give(text: str) -> None:
            if len(text) != 64:
                toast(self, text)
                return

            def compare(other: str) -> None:
                toast(self, "The same. The file is fine." if other.strip().lower() == text else "Not the same")

            Ask(self, "SHA-256 of this file", text + "\n\nPaste the one from the website to compare them.", [("Compare", compare), ("Copy it", lambda _: QApplication.clipboard().setText(text)), ("Close", lambda *_: None)], "")  # type: ignore[union-attr]

        toast(self, "Reading the file...")
        work = Work(self)
        work.done.connect(give)
        work.start(lambda _: print_of(path))

    def _how_big(self, folder: str) -> None:
        def job() -> str:
            total = count = 0
            for here, _, names in os.walk(folder):
                for name in names:
                    try:
                        total += os.lstat(os.path.join(here, name)).st_size
                        count += 1
                    except OSError:
                        continue
            return f"{size(total)} in {count} files"

        self._long("Counting...", job)

    # ---- changing files

    def _after(self, job: Callable[[], Any]) -> None:
        """Windows' own copy window needs a thread of its own, so that this window keeps working."""
        win.in_background(job)

    def copy(self, cut: bool = False) -> None:
        paths = self.chosen()
        if not paths:
            return
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(p) for p in paths])
        data.setData('application/x-qt-windows-mime;value="Preferred DropEffect"', QByteArray(bytes([2 if cut else 5, 0, 0, 0])))
        if win.LINUX:  # what the file managers of GNOME, Xfce and KDE look at
            links = "\n".join(bytes(QUrl.fromLocalFile(p).toEncoded().data()).decode() for p in paths)
            data.setData("x-special/gnome-copied-files", QByteArray(f"{'cut' if cut else 'copy'}\n{links}".encode()))
            data.setData("application/x-kde-cutselection", QByteArray(b"1" if cut else b"0"))
        if board := QApplication.clipboard():
            board.setMimeData(data)
        toast(self, f"{len(paths)} {'cut' if cut else 'copied'}")

    def paste(self) -> None:
        board = QApplication.clipboard()
        data = board.mimeData() if board else None
        here = self.here()
        if not data or not here or not data.hasUrls():
            return
        paths = [os.path.normpath(u.toLocalFile()) for u in data.urls() if u.isLocalFile()]
        effect = data.data('application/x-qt-windows-mime;value="Preferred DropEffect"')
        cut = bool(effect.size() and effect.at(0) == b"\x02")
        if win.LINUX:
            cut = bytes(data.data("x-special/gnome-copied-files").data()).startswith(b"cut") or bytes(data.data("application/x-kde-cutselection").data())[:1] == b"1"
        self._after(lambda: self._move(paths, here) if cut else win.file_job("copy", paths, here))
        if cut and board:
            board.clear()

    def delete(self, forever: bool = False) -> None:
        paths = self.chosen()
        if paths:
            self.undos.append(("That can't be undone" if forever else f"It is in the {win.BIN}. Get it back there", []))
            self._after(lambda: win.file_job("delete", paths, recycle=not forever))

    def _move(self, paths: list[str], target: str) -> None:
        """In the background. Remembers what it moved, for Ctrl+Z."""
        ways = [(os.path.join(target, os.path.basename(p)), p) for p in paths]
        ways = [(now, was) for now, was in ways if not os.path.lexists(now)]
        win.file_job("move", paths, target)
        if ways := [(now, was) for now, was in ways if os.path.lexists(now) and not os.path.lexists(was)]:
            self.undos.append(("Moved back", ways))

    def undo(self) -> None:
        """The last rename, move or new file. Never writes over something."""
        if not self.undos:
            toast(self, "Nothing to undo")
            return
        text, ways = self.undos.pop()
        if not ways:
            toast(self, text)
            return

        def job() -> str:
            if not ways[0][1]:
                win.file_job("delete", [now for now, _ in ways], recycle=True)
                return text
            if all(os.path.dirname(now) == os.path.dirname(was) for now, was in ways):
                answer = rename_many([now for now, _ in ways], [os.path.basename(was) for _, was in ways])
                return text if answer.endswith(" renamed") else answer
            left = 0
            for now, was in ways:
                if os.path.lexists(was) or not os.path.lexists(now):
                    left += 1
                else:
                    win.file_job("move", [now], os.path.dirname(was))
            return f"{left} could not go back" if left else text

        self._long("Undoing...", job)

    def _rename_all(self, paths: list[str], names: list[str]) -> None:
        answer = rename_many(paths, names)
        if answer.endswith(" renamed"):
            self.undos.append(("The old names are back", [(os.path.join(os.path.dirname(p), n), p) for p, n in zip(paths, names)]))
        toast(self, answer)

    def rename(self) -> None:
        paths = self.chosen()
        if not paths:
            return
        if len(paths) > 1:
            Ask(
                self,
                f"Rename {len(paths)} at once",
                "# becomes a number, * becomes the old name. Like: Holiday ##",
                [("Rename", lambda text: text.strip() and self._rename_all(paths, many_names(paths, text.strip()))), ("Cancel", lambda *_: None)],
                "* #",
            )
            return
        path = paths[0]
        name = os.path.basename(path)

        def do(new: str) -> None:
            new = new.strip()
            if not new or new == name:
                return
            try:
                if os.path.exists(os.path.join(os.path.dirname(path), new)) and new.lower() != name.lower():
                    toast(self, "That name is taken")
                    return
                os.rename(path, os.path.join(os.path.dirname(path), new))
                self.undos.append(("The old name is back", [(os.path.join(os.path.dirname(path), new), path)]))
            except OSError as error:
                toast(self, f"Could not rename it: {error.strerror}")

        question = Ask(self, "Rename", "", [("Rename", do), ("Cancel", lambda *_: None)], name)
        if question.field and os.path.isfile(path):
            question.field.setSelection(0, len(os.path.splitext(name)[0]))

    def _make_new(self, name: str, make: Callable[[str], Any]) -> None:
        here = self.here()
        if not here:
            return

        def do(text: str) -> None:
            if not text.strip():
                return
            try:
                made = free_name(os.path.join(here, text.strip()))
                make(made)
                self.undos.append((f"It is in the {win.BIN}", [(made, "")]))
            except OSError as error:
                toast(self, f"Could not make it: {error.strerror}")

        Ask(self, name, "", [("Make it", do), ("Cancel", lambda *_: None)], name + ("" if "folder" in name else ".txt"))

    def new_folder(self) -> None:
        self._make_new("New folder", os.mkdir)

    def new_file(self) -> None:
        self._make_new("New file", lambda path: open(path, "x", encoding="utf-8").close())

    def _long(self, start: str, job: Callable[[], str]) -> None:
        toast(self, start)
        work = Work(self)
        work.done.connect(lambda text: toast(self, text))
        work.start(lambda _: job())

    # ---- menus

    def _more(self) -> None:
        menu = QMenu(self)
        here = self.here()
        for name, action, on in (
            ("New folder\tCtrl+Shift+N", self.new_folder, bool(here)),
            ("New text file", self.new_file, bool(here)),
            ("Paste\tCtrl+V", self.paste, bool(here)),
            ("Undo\tCtrl+Z", self.undo, bool(self.undos)),
            ("", None, True),
            ("Hide hidden files\tCtrl+H" if self.saved.get("hidden") else "Show hidden files\tCtrl+H", self.toggle_hidden, True),
            ("Find files that are there twice", lambda: self.find_twins(here), bool(here)),
            ("Search inside files\tCtrl+Shift+F", self.search_inside, True),
            ("Start empty next time" if self.saved.get("keep") else "Open with these tabs next time", lambda: self._save(keep=not self.saved.get("keep")), True),
            ("", None, True),
            ("Command line under the files\tF4", self.toggle_console, True),
            ("Open in the other file manager" if win.LINUX else "Open in Windows' own Explorer", lambda: win.open_it("explorer.exe", f'"{here}"' if here else ""), True),
        ):
            self._add(menu, name, action, on)
        if here:
            menu.insertMenu(menu.actions()[-1], self._shell_menu(menu, here))
            menu.insertMenu(menu.actions()[6], self._sort_menu(menu))
        spot = self.more.mapToGlobal(self.more.rect().bottomRight())
        menu.exec(QPoint(spot.x() - menu.sizeHint().width(), spot.y() + 4))

    def _add(self, menu: QMenu, name: str, action: Callable[[], Any] | None, on: bool = True) -> None:
        if not name:
            menu.addSeparator()
            return
        item = QAction(name, menu)
        item.setEnabled(on)
        if action:
            item.triggered.connect(lambda _=False: action())
        menu.addAction(item)

    def terminal(self, folder: str, kind: str = "", line: str = "", admin: bool = False) -> None:
        """A window with a command line that is already in the folder."""
        if not win.open_shell(folder or os.path.expanduser("~"), kind, line, admin):
            toast(self, "No terminal program was found")

    @staticmethod
    def with_ours(app: str, path: str) -> None:
        from nebula_apps.hub import open_app

        open_app(f'{app} "{path}"')

    def _shell_menu(self, over: QWidget, folder: str) -> QMenu:
        menu = QMenu("Terminal here" if win.LINUX else "Command line here", over)
        for name, kind in win.shells():
            self._add(menu, name, lambda kind=kind: self.terminal(folder, kind))
        if not win.LINUX:
            menu.addSeparator()
            for name, kind in win.shells():
                self._add(menu, f"{name} as administrator", lambda kind=kind: self.terminal(folder, kind, admin=True))
        return menu

    def _sort_menu(self, over: QWidget) -> QMenu:
        menu = QMenu("Sort by", over)
        head = self.details.header()
        for name, column in SORTS:
            self._add(menu, name, lambda column=column: self._sort(column))
            item = menu.actions()[-1]
            item.setCheckable(True)
            item.setChecked(head.sortIndicatorSection() == column)
        return menu

    def _picture_menu(self, over: QWidget, path: str) -> QMenu:
        """All of these make a new file. The picture itself stays as it is."""
        menu = QMenu("Change the picture", over)
        end = path.lower().rsplit(".", 1)[-1]
        for name, what in (("Turn right", "right"), ("Turn left", "left"), ("Half as big", "half"), ("1920 wide", "1920"), ("As PNG", "png"), ("As JPG", "jpg"), ("As WEBP", "webp")):
            if what != end and not (what == "jpg" and end == "jpeg"):
                self._add(menu, name, lambda what=what: self._long("One moment...", lambda: change_picture(path, what, free_name)))
        return menu

    def _same(self, one: str, other: str) -> None:
        def job() -> str:
            same = os.path.getsize(one) == os.path.getsize(other) and print_of(one) == print_of(other)
            return "Exactly the same" if same else "Not the same"

        self._long("Comparing...", job)

    @staticmethod
    def _shelve(paths: list[str]) -> None:
        from nebula_apps import shelf

        shelf.put(paths)

    @staticmethod
    def _compare(paths: list[str]) -> None:
        from nebula_apps import hub

        older = sorted(paths, key=os.path.getmtime)
        hub.open_app("compare")
        if window := hub._open.get("compare"):
            window.take(window.pages[0], older)  # type: ignore[attr-defined]

    @staticmethod
    def _convert(paths: list[str]) -> None:
        from nebula_apps import hub

        hub.open_app("convert")
        if window := hub._open.get("convert"):
            window.take(paths)  # type: ignore[attr-defined]

    @staticmethod
    def _to_phone(paths: list[str]) -> None:
        from nebula_apps import hub

        hub.open_app("phone")
        if window := hub._open.get("phone"):
            window.give([p for p in paths if os.path.isfile(p)])  # type: ignore[attr-defined]

    def _menu(self, view: QAbstractItemView, spot: Any) -> None:
        index = view.indexAt(spot)
        if not index.isValid():
            if picks := view.selectionModel():
                picks.clearSelection()
        elif (picks := view.selectionModel()) and not picks.isSelected(index):
            picks.select(index, QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows)
        paths = self.chosen()
        menu = QMenu(self)
        if not paths:
            self._add(menu, "New folder", self.new_folder)
            self._add(menu, "New text file", self.new_file)
            self._add(menu, "Paste\tCtrl+V", self.paste)
            menu.addSeparator()
            if self.undos:
                self._add(menu, "Undo\tCtrl+Z", self.undo)
            menu.addMenu(self._sort_menu(menu))
            menu.addMenu(self._shell_menu(menu, self.here()))
            if self.here():
                self._add(menu, "Tidy this folder...", lambda: self.with_ours("tidy", self.here()))
            self._add(menu, "Properties", lambda: win.properties(self.here()))
        else:
            one = paths[0]
            folder = os.path.isdir(one)
            single = len(paths) == 1
            self._add(menu, "Open\tEnter", lambda: [self.open_path(p) for p in paths[:10]])
            if folder and single:
                self._add(menu, "Open in a new tab", lambda: self.new_tab(one))
                pinned = list(self.saved.get("pinned", []))
                if one in pinned:
                    self._add(menu, "Take out of the side", lambda: (self._save(pinned=[p for p in pinned if p != one]), self._places()))
                else:
                    self._add(menu, "Keep in the side", lambda: (self._save(pinned=[*pinned, one]), self._places()))
                menu.addMenu(self._shell_menu(menu, one))
                self._add(menu, "What fills this folder", lambda: self.with_ours("space", one))
                self._add(menu, "Tidy this folder...", lambda: self.with_ours("tidy", one))
            elif single:
                if one.lower().rsplit(".", 1)[-1] in VIDEO:
                    self._add(menu, "Play it in our player", lambda: self.with_ours("music", one))
                if one.lower().rsplit(".", 1)[-1] in PICTURES | MUSIC:
                    ours = bool(self.saved.get("ours", True))
                    self._add(menu, "Open with the other app" if win.LINUX else "Open with Windows' own app", lambda: win.open_it(one))
                    self._add(menu, ("Always use the other app" if win.LINUX else "Always use Windows' own app") if ours else "Always use our own apps", lambda: self._save(ours=not ours))
                self._add(menu, "Open with...", lambda: win.open_with(one))
                self._add(menu, "Quick look\tSpace", self.quick_look)
                if one.lower().endswith((".py", ".js", ".sh") if win.LINUX else (".py", ".js", ".ps1", ".bat", ".cmd")) and self.stack.currentWidget() is not self.hits:
                    self._add(menu, "Run it in the command line", lambda: self.run_file(one))
                if one.lower().endswith((".exe", ".bat", ".cmd", ".msi")):
                    self._add(menu, "Run as administrator", lambda: win.open_it(one, verb="runas"))
                if self.stack.currentWidget() is self.hits:
                    self._add(menu, "Go to its folder", lambda: self.go(os.path.dirname(one)))
                if one.lower().rsplit(".", 1)[-1] in PICTURES:
                    self._add(menu, "Change it in Paint", lambda: self.with_ours("paint", one))
                    self._add(menu, "Use as wallpaper", lambda: win.set_wallpaper(one))
                if one.lower().rsplit(".", 1)[-1] in SMALL - {"gif"}:
                    menu.addMenu(self._picture_menu(menu, one))
            if len(paths) > 1 and all(p.lower().rsplit(".", 1)[-1] in PICTURES for p in paths):
                self._add(menu, "Change these pictures...", lambda: self._convert(paths))
            if any(p.lower().endswith(".pdf") for p in paths) and all(p.lower().rsplit(".", 1)[-1] in PICTURES | {"pdf"} for p in paths):
                self._add(menu, "Pages of this PDF..." if single else "Put these into one PDF...", lambda: self.with_ours("pdf", "|".join(paths)))
            menu.addSeparator()
            self._add(menu, "Cut\tCtrl+X", lambda: self.copy(True))
            self._add(menu, "Copy\tCtrl+C", self.copy)
            self._add(menu, "Put on the shelf", lambda: self._shelve(paths))
            if any(os.path.isfile(p) for p in paths):
                self._add(menu, "Send to my phone", lambda: self._to_phone(paths))
            self._add(menu, "Copy path", lambda: QApplication.clipboard().setText("\n".join(paths)))  # type: ignore[union-attr]
            self._add(menu, "Rename\tF2" if single else "Rename all...\tF2", self.rename)
            self._add(menu, "Delete\tDel", self.delete)
            menu.addSeparator()
            if single and one.lower().endswith(PACKED):
                self._add(menu, "Unpack here", lambda: self._long("Unpacking...", lambda: unpack(one)))
            if len(paths) == 2 and all(os.path.isfile(p) for p in paths):
                self._add(menu, "Compare the two", lambda: self._compare(paths))
            target = free_name(os.path.join(os.path.dirname(one), (os.path.splitext(os.path.basename(one))[0] if single else "Files") + ".zip"))
            self._add(menu, "Pack into a zip", lambda: self._long("Packing...", lambda: zip_up(paths, target)))
            more = QMenu("More", menu)
            self._add(more, "Make a copy here", lambda: self._after(lambda: win.file_job("copy", paths, os.path.dirname(one))))
            self._add(more, "Copy the name", lambda: QApplication.clipboard().setText("\n".join(os.path.basename(p) for p in paths)))  # type: ignore[union-attr]
            if folder and single:
                self._add(more, "Change the pictures in it...", lambda: self._convert(paths))
                self._add(more, "Find files that are there twice", lambda: self.find_twins(one))
                self._add(more, "How big is it?", lambda: self._how_big(one))
            elif single:
                self._add(more, "Check it (SHA-256)", lambda: self._check_file(one))
            elif len(paths) == 2 and all(os.path.isfile(p) for p in paths):
                self._add(more, "Are these two the same?", lambda: self._same(*paths))
            menu.addMenu(more)
            self._add(menu, "Properties", lambda: win.properties(one), single)
        menu.exec(view.viewport().mapToGlobal(spot))

    # ---- keys, the back button of the mouse, and dragging files in and out

    def eventFilter(self, a0: Any, a1: Any) -> bool:
        kind = a1.type()
        if not hasattr(self, "hits"):
            return super().eventFilter(a0, a1)  # still being built
        if a0 in (self.details, self.big, self.hits) and kind == QEvent.Type.KeyPress:
            key, control = a1.key(), bool(a1.modifiers() & Qt.KeyboardModifier.ControlModifier)
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                for path in self.chosen()[:10]:
                    self.open_path(path)
            elif key == Qt.Key.Key_Backspace:
                self.go_up()
            elif key == Qt.Key.Key_Delete:
                self.delete(bool(a1.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            elif key == Qt.Key.Key_F2:
                self.rename()
            elif key == Qt.Key.Key_Space and not control and self.chosen():
                self.quick_look()
            elif control and key == Qt.Key.Key_Z:
                self.undo()
            elif control and key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus) and a0 is self.big:
                self._bigger(-1 if key == Qt.Key.Key_Minus else 1)
            elif control and key == Qt.Key.Key_C:
                self.copy()
            elif control and key == Qt.Key.Key_X:
                self.copy(True)
            elif control and key == Qt.Key.Key_V:
                self.paste()
            else:
                return False
            return True
        if a0 is self.big.viewport() and kind == QEvent.Type.Wheel and a1.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if by := a1.angleDelta().y():
                self._bigger(1 if by > 0 else -1)
            return True
        if a0 in (self.details.viewport(), self.big.viewport()):
            if kind == QEvent.Type.MouseButtonPress:
                if a1.button() == Qt.MouseButton.BackButton:
                    self.step(-1)
                    return True
                if a1.button() == Qt.MouseButton.ForwardButton:
                    self.step(1)
                    return True
                if a1.button() == Qt.MouseButton.MiddleButton:
                    index = (self.details if a0 is self.details.viewport() else self.big).indexAt(a1.position().toPoint())
                    path = os.path.normpath(self.model.filePath(self.sorted.mapToSource(index))) if index.isValid() else ""
                    if os.path.isdir(path):
                        self.new_tab(path)
                    return True
                self._from = a1.position().toPoint() if a1.button() == Qt.MouseButton.LeftButton else None
                view = self.details if a0 is self.details.viewport() else self.big
                self._on_file = view.indexAt(a1.position().toPoint()).isValid()
            elif kind == QEvent.Type.MouseMove and a1.buttons() & Qt.MouseButton.LeftButton and getattr(self, "_on_file", False) and self._from is not None:
                if (a1.position().toPoint() - self._from).manhattanLength() > QApplication.startDragDistance():
                    self._from = None
                    self._drag_out()
                return True
            elif kind in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
                if a1.mimeData().hasUrls() and a1.source() is not self:
                    a1.acceptProposedAction()
                    return True
            elif kind == QEvent.Type.Drop:
                paths = [os.path.normpath(u.toLocalFile()) for u in a1.mimeData().urls() if u.isLocalFile()]
                view = self.details if a0 is self.details.viewport() else self.big
                index = view.indexAt(a1.position().toPoint())
                target = os.path.normpath(self.model.filePath(self.sorted.mapToSource(index))) if index.isValid() else self.here()
                if not os.path.isdir(target):
                    target = self.here()
                paths = [p for p in paths if os.path.normcase(p) != os.path.normcase(target) and os.path.normcase(os.path.dirname(p)) != os.path.normcase(target)]
                if paths and target:
                    move = _same_drive(paths[0], target) and not a1.modifiers() & Qt.KeyboardModifier.ControlModifier
                    self._after(lambda: self._move(paths, target) if move else win.file_job("copy", paths, target))
                a1.acceptProposedAction()
                return True
        return super().eventFilter(a0, a1)

    def _drag_out(self) -> None:
        from PyQt6.QtGui import QDrag

        paths = self.chosen()
        if not paths:
            return
        drag = QDrag(self.stack.currentWidget())
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(p) for p in paths])
        drag.setMimeData(data)
        drag.setPixmap(self.icons.icon(QFileInfo(paths[0])).pixmap(QSize(40, 40)))
        drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, Qt.DropAction.CopyAction)

    def closeEvent(self, a0: Any) -> None:
        self._stop_search()
        self.thumbs.end()
        if self.console:
            self.console.end()
        if self.saved.get("keep"):
            self._save(tabs=[p for tab in self.tabs_ if (p := tab["way"][tab["at"]])])
        super().closeEvent(a0)
