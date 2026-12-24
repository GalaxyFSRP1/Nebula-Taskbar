"""The same file twice, or more often. Looks at what is in the files, not at their names, and deletes only what you chose."""

import hashlib
import os
import threading
import time
from typing import Any

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QHeaderView, QTreeWidget, QTreeWidgetItem, QVBoxLayout

from nebula_apps import win
from nebula_apps.look import Ask, NebulaWindow, button, label, toast, when

SKIP = {"node_modules", "__pycache__", "$recycle.bin", "system volume information", "appdata", "windows", "program files", "program files (x86)", "proc", "sys", "dev"}
PATH = Qt.ItemDataRole.UserRole


def said(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit in ("B", "KB") else f"{size:.1f} {unit}"
        size /= 1024
    return ""


def _sum(path: str, whole: bool, stop: threading.Event) -> bytes | None:
    """What is in a file, as a short number. First only its start, because most differ there already."""
    made = hashlib.blake2b(digest_size=20)
    try:
        with open(path, "rb") as file:
            while part := file.read(1 << 20 if whole else 1 << 15):
                made.update(part)
                if not whole:
                    break
                if stop.is_set():
                    return None
    except OSError:
        return None
    return made.digest()


class Look(QObject):
    told = pyqtSignal(str)
    done = pyqtSignal(object)

    def __init__(self, folder: str, least: int):
        super().__init__()
        self.folder, self.least, self.stop = folder, least, threading.Event()

    def run(self) -> None:
        try:
            self.done.emit(self._run())
        except RuntimeError:
            pass  # the window is closed

    def _run(self) -> list[tuple[int, list[str]]]:
        sizes: dict[int, list[str]] = {}
        seen: set[tuple[int, int]] = set()
        count, last = 0, 0.0
        for here, folders, files in os.walk(self.folder):
            if self.stop.is_set():
                return []
            folders[:] = [f for f in folders if not f.startswith(".") and f.lower() not in SKIP and not os.path.islink(os.path.join(here, f)) and not getattr(os.path, "isjunction", lambda _: False)(os.path.join(here, f))]
            for name in files:
                path = os.path.join(here, name)
                try:
                    facts = os.stat(path, follow_symlinks=False)
                except OSError:
                    continue
                # Not links, nothing that only lies in the cloud, and no second name of the same file
                if facts.st_size < self.least or os.path.islink(path) or getattr(facts, "st_file_attributes", 0) & 0x401000:
                    continue
                if facts.st_nlink > 1:
                    if (facts.st_dev, facts.st_ino) in seen:
                        continue
                    seen.add((facts.st_dev, facts.st_ino))
                sizes.setdefault(facts.st_size, []).append(path)
                count += 1
            if time.monotonic() - last > 0.2:
                last = time.monotonic()
                self.told.emit(f"{count} files so far...")
        found = []
        groups = [(size, paths) for size, paths in sizes.items() if len(paths) > 1]
        for i, (size, paths) in enumerate(groups):
            same: list[list[str]] = []
            for whole in (False, True):
                if whole and size <= 1 << 15:
                    break  # that was all of it
                sums: dict[bytes, list[str]] = {}
                for path in paths:
                    if self.stop.is_set():
                        return []
                    if (made := _sum(path, whole, self.stop)) is not None:
                        # The ones with the same start stay together until the whole is read
                        sums.setdefault(made, []).append(path)
                same = [group for group in sums.values() if len(group) > 1]
                paths = [p for group in same for p in group]
                if not paths:
                    break
            found += [(size, group) for group in same]
            if time.monotonic() - last > 0.2:
                last = time.monotonic()
                self.told.emit(f"Comparing, {i * 100 // len(groups)}%")
        return sorted(found, key=lambda f: -f[0] * (len(f[1]) - 1))


class Twins(NebulaWindow):
    app_name, app_code = "Duplicate files", "\ue8c8"

    def __init__(self, rest: str = ""):
        super().__init__("Duplicate files", (920, 660), (620, 420))
        self.folder, self.job = "", None
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 14, 14)
        room.setSpacing(9)
        top = QHBoxLayout()
        top.setSpacing(6)
        for name in ("Downloads", "Pictures", "Documents"):
            top.addWidget(button(name, lambda name=name: self.go(win.known_folder(name))))
        top.addWidget(button("Another folder...", self._pick))
        top.addStretch(1)
        self.halt = button("Stop", self._stop)
        self.halt.hide()
        top.addWidget(self.halt)
        room.addLayout(top)
        self.said = label("Pick a folder. It looks at everything in it that is bigger than 50 KB.", "dim", True)
        room.addWidget(self.said)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["File", "Folder", "Changed"])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.itemChanged.connect(lambda *_: self._count())
        self.tree.itemDoubleClicked.connect(self._open)
        if head := self.tree.header():
            head.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            head.resizeSection(0, 320)
        room.addWidget(self.tree, 1)
        foot = QHBoxLayout()
        foot.setSpacing(6)
        foot.addWidget(button("Keep the oldest", lambda: self._choose(True), "", "Marks all the others"))
        foot.addWidget(button("Keep the newest", lambda: self._choose(False), "", "Marks all the others"))
        foot.addWidget(button("None", lambda: self._choose(None)))
        foot.addStretch(1)
        self.room_ = label("", "dim")
        foot.addWidget(self.room_)
        self.drop = button("Delete the marked ones", self._ask, "main", f"They go to the {win.BIN.lower()}")
        foot.addWidget(self.drop)
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self._count()
        if rest and os.path.isdir(rest):
            self.go(rest)

    def _pick(self) -> None:
        if path := QFileDialog.getExistingDirectory(self, "Where to look", self.folder or os.path.expanduser("~")):
            self.go(path)

    def go(self, folder: str) -> None:
        if not os.path.isdir(folder):
            return
        self._stop()
        self.folder = folder
        self.tree.clear()
        self.job = Look(folder, 50_000)
        self.job.told.connect(self.said.setText)
        self.job.done.connect(self._found)
        self.halt.show()
        self.said.setText("Looking...")
        win.in_background(self.job.run)

    def _stop(self) -> None:
        if self.job is not None:
            self.job.stop.set()

    def _found(self, groups: list[tuple[int, list[str]]]) -> None:
        if self.sender() is not self.job:
            return
        stopped = self.job.stop.is_set()  # type: ignore[union-attr]
        self.halt.hide()
        self.tree.blockSignals(True)
        for size, paths in groups[:600]:
            top = QTreeWidgetItem([f"{len(paths)} times {said(size)}"])
            top.setFlags(Qt.ItemFlag.ItemIsEnabled)
            font = top.font(0)
            font.setBold(True)
            top.setFont(0, font)
            self.tree.addTopLevelItem(top)
            top.setFirstColumnSpanned(True)
            rows = []
            for path in paths:
                try:
                    rows.append((os.stat(path).st_mtime, path))
                except OSError:
                    continue
            for moment, path in sorted(rows):
                one = QTreeWidgetItem([os.path.basename(path), "" if os.path.dirname(path) == self.folder else os.path.relpath(os.path.dirname(path), self.folder), when(moment)])
                one.setData(0, PATH, (path, size, moment))
                one.setToolTip(1, path)
                one.setCheckState(0, Qt.CheckState.Unchecked)
                top.addChild(one)
            top.setExpanded(True)
        self.tree.blockSignals(False)
        spare = sum(size * (len(paths) - 1) for size, paths in groups)
        self.said.setText("Stopped." if stopped else f"{len(groups)} {'files are' if len(groups) > 1 else 'file is'} there more than once. Without the extra ones you get {said(spare)} back. Double-click one to look at it." if groups else "Nothing twice in there.")
        self._count()

    def _rows(self) -> list[list[QTreeWidgetItem]]:
        groups = []
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            groups.append([c for j in range(top.childCount()) if (c := top.child(j))] if top else [])
        return groups

    def _choose(self, oldest: bool | None) -> None:
        self.tree.blockSignals(True)
        for group in self._rows():
            for i, one in enumerate(group):  # they are in the order of their time
                keep = oldest is None or i == (0 if oldest else len(group) - 1)
                one.setCheckState(0, Qt.CheckState.Unchecked if keep else Qt.CheckState.Checked)
        self.tree.blockSignals(False)
        self._count()

    def _marked(self) -> list[tuple[str, int, float]]:
        return [one.data(0, PATH) for group in self._rows() for one in group if one.checkState(0) == Qt.CheckState.Checked]

    def _count(self) -> None:
        chosen = self._marked()
        self.drop.setEnabled(bool(chosen))
        self.room_.setText(f"{len(chosen)} marked, {said(sum(size for _, size, _ in chosen))}" if chosen else "")

    def _open(self, item: QTreeWidgetItem) -> None:
        if facts := item.data(0, PATH):
            win.open_it(facts[0])

    def _ask(self) -> None:
        chosen = self._marked()
        whole = sum(1 for group in self._rows() if group and all(one.checkState(0) == Qt.CheckState.Checked for one in group))
        if whole:
            Ask(self, "One of each has to stay", f"In {whole} of the groups every copy is marked. Take the mark away from one of them.", [("OK", None)])
            return
        Ask(self, f"Delete {len(chosen)} files?", f"They go to the {win.BIN.lower()}, so you can bring them back.", [("Delete", lambda: self._drop(chosen)), ("Cancel", None)])

    def _drop(self, chosen: list[tuple[str, int, float]]) -> None:
        # Only what is still as it was when we compared it
        good = []
        for path, size, moment in chosen:
            try:
                facts = os.stat(path)
            except OSError:
                continue
            if facts.st_size == size and facts.st_mtime == moment:
                good.append(os.path.normpath(path))
        if good:
            win.file_job("delete", good)
        if len(good) < len(chosen):
            toast(self, f"{len(chosen) - len(good)} had changed, so they stayed")
        QTimer.singleShot(1200, lambda: self.go(self.folder))

    def closeEvent(self, a0: Any) -> None:
        self._stop()
        super().closeEvent(a0)
