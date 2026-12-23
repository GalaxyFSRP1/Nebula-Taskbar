"""What fills the drive: every folder as a block, as big as what is in it. Click one to go in."""

import heapq
import os
import threading
import time
from typing import Any

from PyQt6.QtCore import QObject, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QMenu, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import TEXT, Ask, Combo, NebulaWindow, button, fill, label, look, toast
from nebula_apps.settings import size

BIG = 1_000_000  # smaller files are only counted together
SKIP = {"/proc", "/sys", "/dev", "/run", "/snap"} if win.LINUX else set()


class Scan(QObject):
    """Goes through a folder and everything in it, in the background."""

    news = pyqtSignal(object)

    def __init__(self, top: str):
        super().__init__()
        self.top, self.stop, self.done = top, threading.Event(), False
        self.total: dict[str, int] = {}
        self.parts: dict[str, list[tuple[int, str, bool]]] = {}
        self.biggest: list[tuple[int, str]] = []
        self.files = 0
        self.at = ""
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        try:
            self._walk()
        finally:
            self.done = True
            if not self.stop.is_set():
                self.news.emit(self)

    def _walk(self) -> None:
        drive = os.stat(self.top).st_dev if win.LINUX else 0
        # Folders are finished after what is in them, without Python's own limit for how deep that goes
        todo: list[tuple[str, list[str] | None]] = [(self.top, None)]
        last = 0.0
        while todo and not self.stop.is_set():
            path, inside = todo.pop()
            if inside is not None:
                for one in inside:
                    if much := self.total.get(one, 0):
                        self.parts[path].append((much, one, True))
                        self.total[path] += much
                self.parts[path].sort(reverse=True)
                continue
            here, folders, small = [], [], 0
            total = 0
            try:
                with os.scandir(path) as entries:
                    for entry in entries:
                        try:
                            if entry.is_symlink() or not win.LINUX and entry.is_junction():
                                continue
                            if entry.is_dir(follow_symlinks=False):
                                if entry.path in SKIP or drive and entry.stat(follow_symlinks=False).st_dev != drive:
                                    continue
                                folders.append(entry.path)
                                continue
                            facts = entry.stat(follow_symlinks=False)
                            much = facts.st_blocks * 512 if win.LINUX else facts.st_size
                        except OSError:
                            continue
                        self.files += 1
                        total += much
                        if much >= BIG:
                            here.append((much, entry.path, False))
                            (heapq.heappush if len(self.biggest) < 100 else heapq.heappushpop)(self.biggest, (much, entry.path))
                        else:
                            small += much
            except OSError:
                pass
            if small:
                here.append((small, "", False))
            self.parts[path], self.total[path] = here, total
            todo.append((path, folders))
            todo += [(one, None) for one in folders]
            if time.monotonic() - last > 0.25:
                last, self.at = time.monotonic(), path
                self.news.emit(self)

    def forget(self, path: str, much: int) -> None:
        """After something was deleted."""
        self.biggest = [one for one in self.biggest if one[1] != path and not one[1].startswith(path + os.sep)]
        place = os.path.dirname(path)
        self.parts[place] = [one for one in self.parts.get(place, []) if one[1] != path]
        while place in self.total:
            self.total[place] -= much
            above = os.path.dirname(place)
            if above == place or above not in self.total:
                break
            self.parts[above] = sorted(((self.total[one[1]], one[1], True) if one[1] == place else one for one in self.parts[above]), reverse=True)
            place = above


def blocks(parts: list[tuple[int, Any]], room: QRectF) -> list[tuple[QRectF, Any]]:
    """Blocks as square as possible that fill the room, each as big as its number."""
    todo = [(n, what) for n, what in parts if n > 0]
    whole = sum(n for n, _ in todo)
    made = []
    if not whole:
        return made
    much = room.width() * room.height() / whole
    left = QRectF(room)
    while todo and left.width() > 1 and left.height() > 1:
        side = min(left.width(), left.height())
        row, total, worst = [], 0.0, float("inf")
        for n, what in todo:
            new = total + n * much
            now = max(max(side * side * a / (new * new), new * new / (side * side * a)) for a in [n * much, (row[0][0] if row else n) * much])
            if now > worst:
                break
            row.append((n, what))
            total, worst = new, now
        del todo[: len(row)]
        thick, at = total / side, 0.0
        for n, what in row:
            long = n * much / thick
            made.append((QRectF(left.x(), left.y() + at, thick, long) if left.width() >= left.height() else QRectF(left.x() + at, left.y(), long, thick), what))
            at += long
        if left.width() >= left.height():
            left.setLeft(left.left() + thick)
        else:
            left.setTop(left.top() + thick)
    return made


class Map(QWidget):
    def __init__(self, window: "Space"):
        super().__init__()
        self.window_ = window
        self.made: list[tuple[QRectF, Any]] = []
        self.over: Any = None
        self.setMouseTracking(True)

    def show_(self, parts: list[tuple[int, str, bool]]) -> None:
        self.parts = parts
        rest = sum(p[0] for p in parts[80:])
        use = [(p[0], p) for p in parts[:80]] + ([(rest, (rest, "", False))] if rest else [])
        self.made = blocks(use, self.rect().toRectF())
        self.update()

    def resizeEvent(self, a0: Any) -> None:
        self.show_(getattr(self, "parts", []))

    def _at(self, event: Any) -> Any:
        return next((what for room, what in self.made if room.contains(event.position())), None)

    def mouseMoveEvent(self, a0: Any) -> None:
        now = self._at(a0)
        if now is not self.over:
            self.over = now
            self.setCursor(Qt.CursorShape.PointingHandCursor if now and now[2] else Qt.CursorShape.ArrowCursor)
            self.window_.tell(now)
            self.update()

    def leaveEvent(self, a0: Any) -> None:
        self.over = None
        self.window_.tell(None)
        self.update()

    def mousePressEvent(self, a0: Any) -> None:
        what = self._at(a0)
        if a0.button() == Qt.MouseButton.RightButton:
            if what and what[1]:
                self.window_.menu(what, a0.globalPosition().toPoint())
        elif a0.button() == Qt.MouseButton.BackButton:
            self.window_.up()
        elif what and what[2]:
            self.window_.enter(what[1])

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        font, small = QFont("Nebula UI"), QFont("Nebula UI")
        font.setPixelSize(13)
        font.setBold(True)
        small.setPixelSize(12)
        tones = [QColor(c) for c in look.colors]
        for index, (room, what) in enumerate(self.made):
            box = room.adjusted(1.5, 1.5, -1.5, -1.5)
            if box.width() < 2 or box.height() < 2:
                continue
            tone = QColor(tones[index % 3]) if what[2] else QColor(130, 145, 180)
            tone = tone.darker(165 if what[2] else 250)
            tone.setAlpha(245 if what is self.over else 200)
            paint.setPen(QPen(QColor(255, 255, 255, 200 if what is self.over else 34), 1.2))
            paint.setBrush(tone)
            paint.drawRoundedRect(box, 6, 6)
            if box.width() < 46 or box.height() < 22:
                continue
            name = os.path.basename(what[1].rstrip("\\/")) or what[1] or "Small files"
            paint.setPen(QColor(TEXT))
            paint.setFont(font)
            paint.drawText(box.adjusted(8, 4, -6, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, QFontMetricsF(font).elidedText(name, Qt.TextElideMode.ElideRight, box.width() - 14))
            if box.height() > 42:
                paint.setFont(small)
                paint.drawText(box.adjusted(8, 22, -6, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, size(what[0]))


class Space(NebulaWindow):
    app_name, app_code = "Space", "\ue9d2"

    def __init__(self, folder: str = ""):
        super().__init__("What fills the drive", (1100, 700), (700, 420))
        self.scan: Scan | None = None
        self.here = ""
        self.tools.addWidget(button("\ue74a", self.up, "tool", "One folder up (Backspace)"))
        self.tools.addWidget(button("\ue72c", self.again, "tool", "Count again (F5)"))
        self.where = label("", "dim")
        self.tools.addWidget(self.where)
        room = QHBoxLayout()
        room.setContentsMargins(14, 4, 14, 12)
        room.setSpacing(12)
        left = QVBoxLayout()
        self.map = Map(self)
        left.addWidget(fill(self.map), 1)
        self.said = label("", "dim")
        left.addWidget(self.said)
        room.addLayout(left, 1)
        right = QVBoxLayout()
        right.setSpacing(8)
        self.places = Combo()
        for letter, name, total, free in win.drives():
            self.places.addItem(f"{win.drive_title(letter, name)}   {size(free)} free", win.drive_folder(letter))
        self.places.addItem("My folder", os.path.expanduser("~"))
        self.places.setCurrentIndex(self.places.count() - 1)
        self.places.activated.connect(lambda _: self.look_at(self.places.currentData()))
        right.addWidget(self.places)
        right.addWidget(label("The biggest files", "h2"))
        self.list = QListWidget()
        self.list.setFixedWidth(280)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._list_menu)
        self.list.itemActivated.connect(lambda item: self._show_file(item.data(Qt.ItemDataRole.UserRole)[1]))
        right.addWidget(self.list, 1)
        right.addWidget(button("\ue74d  Clean up", self._clean, "", "Temporary files, crash reports and the bin, in the settings"))
        room.addLayout(right)
        self.body.addLayout(room, 1)
        QTimer.singleShot(0, lambda: self.look_at(folder if folder and os.path.isdir(folder) else os.path.expanduser("~")))

    def go(self, folder: str) -> None:
        if os.path.isdir(folder):
            self.look_at(folder)

    def look_at(self, folder: str) -> None:
        if self.scan:
            self.scan.stop.set()
        self.scan = Scan(folder)
        self.scan.news.connect(self._news)
        self.here = folder
        self._show()

    def _news(self, scan: Scan) -> None:
        if scan is self.scan:
            self._show()

    def _show(self) -> None:
        scan = self.scan
        if not scan:
            return
        self.where.setText(self.here)
        if scan.done:
            self.map.show_(scan.parts.get(self.here, []))
            self.tell(None)
        else:
            self.said.setText(f"{scan.files:,} files so far   {scan.at}"[:150])
            # Until everything is counted: the folders that are, below this one
            self.map.show_([])
        most = sorted(scan.biggest, reverse=True)
        if scan.done or len(most) != self.list.count():
            self.list.clear()
            for much, path in most:
                item = QListWidgetItem(f"{size(much)}   {os.path.basename(path)}")
                item.setData(Qt.ItemDataRole.UserRole, (much, path, False))
                item.setToolTip(path)
                self.list.addItem(item)

    def tell(self, what: Any) -> None:
        scan = self.scan
        if not scan or not scan.done:
            return
        if what:
            whole = max(1, scan.total.get(self.here, 1))
            self.said.setText(f"{what[1] or 'Files too small to show'}   {size(what[0])}, {100 * what[0] / whole:.0f}%")
        else:
            self.said.setText(f"{size(scan.total.get(self.here, 0))} in {self.here}   Click a folder to go in, right-click for more")

    def enter(self, folder: str) -> None:
        if self.scan and self.scan.done:
            self.here = folder
            self._show()

    def up(self) -> None:
        above = os.path.dirname(self.here.rstrip("\\/")) or self.here
        if self.scan and above in self.scan.total:
            self.enter(above)
        elif os.path.isdir(above) and above != self.here.rstrip("\\/"):
            self.look_at(above)

    def again(self) -> None:
        self.look_at(self.here)

    def _clean(self) -> None:
        from nebula_apps.hub import open_app

        open_app("settings care")

    def _show_file(self, path: str) -> None:
        from nebula_apps.hub import open_app

        open_app(f'files "{path if os.path.isdir(path) else os.path.dirname(path)}"')

    def _list_menu(self, spot: Any) -> None:
        if (item := self.list.itemAt(spot)) and (what := item.data(Qt.ItemDataRole.UserRole)):
            self.menu(what, self.list.mapToGlobal(spot))

    def menu(self, what: tuple[int, str, bool], spot: Any) -> None:
        much, path, folder = what
        menu = QMenu(self)
        if folder:
            menu.addAction("Go in", lambda: self.enter(path))
        menu.addAction("Show it in our files", lambda: self._show_file(path))
        menu.addAction("Move it to the bin", lambda: Ask(self, "Move this to the bin?", f"{path}\n{size(much)}", [("To the bin", lambda: self.drop(what)), ("Keep it", None)]))
        menu.exec(spot)

    def drop(self, what: tuple[int, str, bool]) -> None:
        win.file_job("delete", [what[1]])

        def look_again(left: int = 20) -> None:
            if not self.scan:
                return
            if not os.path.lexists(what[1]):
                self.scan.forget(what[1], what[0])
                self._show()
                toast(self, f"{size(what[0])} more room once the bin is empty")
            elif left:
                QTimer.singleShot(400, lambda: look_again(left - 1))

        look_again()

    def closeEvent(self, a0: Any) -> None:
        if self.scan:
            self.scan.stop.set()
            self.scan = None
        super().closeEvent(a0)

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Backspace:
            self.up()
        elif a0.key() == Qt.Key.Key_F5:
            self.again()
