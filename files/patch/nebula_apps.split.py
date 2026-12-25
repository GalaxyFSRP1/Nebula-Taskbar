"""Split files: cuts a big file into parts that fit, and puts the parts back together."""

import math
import os
import re
from typing import Any

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QVBoxLayout

from nebula_apps import win
from nebula_apps.look import Ask, Combo, NebulaWindow, button, label, toast
from nebula_apps.twins import said

PART = re.compile(r"^(.*)\.part(\d{3,})$", re.I)
PIECES = (
    ("1 MB", 1 << 20), ("5 MB", 5 << 20), ("10 MB", 10 << 20), ("25 MB", 25 << 20),
    ("50 MB", 50 << 20), ("100 MB", 100 << 20), ("200 MB", 200 << 20), ("700 MB, for a CD", 700 << 20), ("1 GB", 1 << 30),
)


def part_path(path: str, number: int) -> str:
    return f"{path}.part{number:03d}"


def pieces_of(path: str) -> tuple[str, list[str], bool]:
    """The file the parts make, all its parts in order, and whether none is missing."""
    match = PART.match(os.path.basename(path))
    if not match:
        return "", [], False
    stem, folder = match.group(1), os.path.dirname(path)
    found: list[tuple[int, str]] = []
    try:
        for entry in os.scandir(folder):
            if not entry.is_file():
                continue
            one = PART.match(entry.name)
            if one and one.group(1) == stem:
                found.append((int(one.group(2)), entry.path))
    except OSError:
        return "", [], False
    found.sort()
    numbers = [number for number, _ in found]
    whole = bool(numbers) and numbers == list(range(1, len(numbers) + 1))
    return os.path.join(folder, stem), [path for _, path in found], whole


def free_name(path: str) -> str:
    if not os.path.exists(path):
        return path
    start, end = os.path.splitext(path)
    number = 2
    made = f"{start} (joined){end}"
    while os.path.exists(made):
        made = f"{start} (joined {number}){end}"
        number += 1
    return made


def split_file(path: str, size: int, stop: Any, told: Any) -> tuple[str, int]:
    """Writes the parts next to the file. Cleans them up again when stopped."""
    total = os.path.getsize(path)
    made: list[str] = []
    read = 0
    try:
        with open(path, "rb") as source:
            number = 0
            while read < total:
                spot = part_path(path, number + 1)
                made.append(spot)
                left = min(size, total - read)
                with open(spot, "wb") as target:
                    while left > 0:
                        if stop():
                            raise InterruptedError
                        block = source.read(min(1 << 20, left))
                        if not block:
                            break
                        target.write(block)
                        left -= len(block)
                        read += len(block)
                        told(int(100 * read / total) if total else 100)
                number += 1
        return (made[0] if made else ""), len(made)
    except BaseException:
        for one in made:
            try:
                os.remove(one)
            except OSError:
                pass
        raise


def join_parts(parts: list[str], target: str, stop: Any, told: Any) -> None:
    total = sum(os.path.getsize(one) for one in parts)
    read = 0
    try:
        with open(target, "wb") as out:
            for one in parts:
                with open(one, "rb") as source:
                    while block := source.read(1 << 20):
                        if stop():
                            raise InterruptedError
                        out.write(block)
                        read += len(block)
                        told(int(100 * read / total) if total else 100)
    except BaseException:
        try:
            os.remove(target)
        except OSError:
            pass
        raise


class Work(QObject):
    told, done = pyqtSignal(int), pyqtSignal(str, str)


class Split(NebulaWindow):
    app_name, app_code = "Split files", "\ue8a9"

    def __init__(self, rest: str = ""):
        super().__init__("Split files", (720, 620), (560, 500))
        self.setAcceptDrops(True)
        self.busy, self.halt, self.mode = False, False, ""
        self.split_path, self.join_path = "", ""
        self.join_base, self.join_parts = "", []
        self.split_folder = self.join_folder = ""
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(12)

        # ---- split
        split = QFrame()
        split.setObjectName("card")
        inside = QVBoxLayout(split)
        inside.setContentsMargins(18, 14, 18, 14)
        inside.setSpacing(7)
        inside.addWidget(label("Cut a big file into parts", "h2"))
        self.split_name = label("Drop a file here, or choose one", "dim", True)
        inside.addWidget(self.split_name)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.split_pick = button("Choose a file...", self._pick_split)
        row.addWidget(self.split_pick)
        row.addWidget(label("Each part", "dim"))
        self.part_size = Combo()
        self.part_size.setAccessibleName("How big each part is")
        for title, value in PIECES:
            self.part_size.addItem(title, value)
        self.part_size.setCurrentIndex(2)
        self.part_size.currentIndexChanged.connect(lambda _: self._look_split())
        row.addWidget(self.part_size)
        row.addStretch(1)
        self.split_go = button("Split it", self._start_split, "main")
        self.split_go.setEnabled(False)
        row.addWidget(self.split_go)
        self.split_stop = button("Stop", self._stop)
        self.split_stop.hide()
        row.addWidget(self.split_stop)
        inside.addLayout(row)
        self.split_said = label("", "dim", True)
        inside.addWidget(self.split_said)
        self.split_progress = label("", "dim", True)
        inside.addWidget(self.split_progress)
        self.split_open = button("Open the folder", lambda: win.open_it(self.split_folder))
        self.split_open.hide()
        inside.addWidget(self.split_open, 0, Qt.AlignmentFlag.AlignRight)
        room.addWidget(split)

        # ---- join
        join = QFrame()
        join.setObjectName("card")
        inside = QVBoxLayout(join)
        inside.setContentsMargins(18, 14, 18, 14)
        inside.setSpacing(7)
        inside.addWidget(label("Put the parts back together", "h2"))
        self.join_name = label("Choose the first part (.part001), or drop any part", "dim", True)
        inside.addWidget(self.join_name)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.join_pick = button("Choose a part...", self._pick_join)
        row.addWidget(self.join_pick)
        row.addStretch(1)
        self.join_go = button("Join them", self._start_join, "main")
        self.join_go.setEnabled(False)
        row.addWidget(self.join_go)
        self.join_stop = button("Stop", self._stop)
        self.join_stop.hide()
        row.addWidget(self.join_stop)
        inside.addLayout(row)
        self.join_said = label("", "dim", True)
        inside.addWidget(self.join_said)
        self.join_progress = label("", "dim", True)
        inside.addWidget(self.join_progress)
        self.join_open = button("Open the folder", lambda: win.open_it(self.join_folder))
        self.join_open.hide()
        inside.addWidget(self.join_open, 0, Qt.AlignmentFlag.AlignRight)
        room.addWidget(join)
        room.addStretch(1)

        self.body.addLayout(room, 1)
        if rest and os.path.isfile(rest):
            if PART.match(os.path.basename(rest)):
                self._set_join(rest)
            else:
                self._set_split(rest)

    # ---- split side

    def _set_split(self, path: str) -> None:
        self.split_path = path
        self.split_name.setText(path)
        self.split_name.setToolTip(path)
        self.split_open.hide()
        self.split_progress.setText("")
        self._look_split()

    def _look_split(self) -> None:
        if not self.split_path:
            return
        try:
            whole = os.path.getsize(self.split_path)
        except OSError:
            self.split_go.setEnabled(False)
            self.split_name.setText("That file is gone")
            return
        size = int(self.part_size.currentData())
        many = max(1, math.ceil(whole / size))
        first = part_path(os.path.basename(self.split_path), 1)
        self.split_said.setText(f"{said(whole)} will become {many} part{'' if many == 1 else 's'}, named {first} and so on, next to the file." if whole else "That file is empty, so there is nothing to cut.")
        self.split_go.setEnabled(not self.busy and whole > 0)

    def _pick_split(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "A file to split", win.known_folder("Documents"), "All files (*)")
        if path:
            self._set_split(path)

    def _start_split(self) -> None:
        if self.busy or not self.split_path:
            return
        if not os.path.isfile(self.split_path):
            toast(self, "That file is gone")
            return
        path, size = self.split_path, int(self.part_size.currentData())
        if os.path.getsize(path) == 0:
            toast(self, "That file is empty")
            return
        if os.path.exists(part_path(path, 1)):
            Ask(self, "Replace the old parts?", "There are already parts of this file next to it. The new ones replace them.", [("Replace", lambda: self._go_split(path, size)), ("Cancel", None)])
            return
        self._go_split(path, size)

    def _go_split(self, path: str, size: int) -> None:
        self.busy, self.halt, self.mode = True, False, "split"
        self.split_folder = os.path.dirname(path)
        self._buttons()
        self.split_progress.setText("Splitting... 0%")
        work = Work(self)
        work.told.connect(lambda percent: self.split_progress.setText(f"Splitting... {percent}%"))
        work.done.connect(lambda text, folder: self._done("split", text, folder))

        def job() -> None:
            try:
                made, count = split_file(path, size, lambda: self.halt, work.told.emit)
                text = f"Done. {count} part{'' if count == 1 else 's'}, saved next to the file as {os.path.basename(made)}" + (" and so on." if count > 1 else ".") if made else "Nothing to split."
            except InterruptedError:
                text = "Stopped. The parts that were made are cleaned up."
            except OSError as error:
                text = f"Could not split it: {error.strerror or error}"
            except RuntimeError:
                return
            work.done.emit(text, self.split_folder)

        win.in_background(job)

    # ---- join side

    def take(self, path: str, join: bool = False) -> None:
        if join:
            self._set_join(path)
        else:
            self._set_split(path)

    def _set_join(self, path: str) -> None:
        base, parts, whole = pieces_of(path)
        self.join_open.hide()
        self.join_progress.setText("")
        if not parts:
            self.join_path, self.join_base, self.join_parts = "", "", []
            self.join_name.setText("That is not a part. Parts end with .part001, .part002 and so on.")
            self.join_said.setText("")
            self.join_go.setEnabled(False)
            return
        self.join_path, self.join_base, self.join_parts = path, base, parts
        total = sum(os.path.getsize(one) for one in parts if os.path.exists(one))
        target = free_name(base)
        self.join_name.setText(f"{os.path.basename(base)}  \u00b7  {len(parts)} part{'' if len(parts) == 1 else 's'}, {said(total)}")
        if whole:
            self.join_said.setText(f"Will be saved as {os.path.basename(target)} in the same folder.")
            self.join_go.setEnabled(not self.busy)
        else:
            numbers = {int(one.group(2)) for p in parts if (one := PART.match(os.path.basename(p)))}
            need = next((n for n in range(1, max(numbers) + 1) if n not in numbers), 1) if numbers else 1
            self.join_said.setText(f"Part {need:03d} is missing. Parts have to be numbered from 001 without a gap.")
            self.join_go.setEnabled(False)

    def _pick_join(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "One of the parts", win.known_folder("Documents"), "Parts (*.part*);;All files (*)")
        if path:
            self._set_join(path)

    def _start_join(self) -> None:
        if self.busy or not self.join_parts:
            return
        path, parts, target = self.join_base, list(self.join_parts), free_name(self.join_base)
        for one in parts:
            if not os.path.isfile(one):
                toast(self, "One of the parts is gone")
                return
        self.busy, self.halt, self.mode = True, False, "join"
        self.join_folder = os.path.dirname(path)
        self._buttons()
        self.join_progress.setText("Joining... 0%")
        work = Work(self)
        work.told.connect(lambda percent: self.join_progress.setText(f"Joining... {percent}%"))
        work.done.connect(lambda text, folder: self._done("join", text, folder))

        def job() -> None:
            try:
                join_parts(parts, target, lambda: self.halt, work.told.emit)
                text = f"Done. {os.path.basename(target)}, {said(os.path.getsize(target))}, is in the same folder."
            except InterruptedError:
                text = "Stopped. Nothing was joined."
            except OSError as error:
                text = f"Could not join them: {error.strerror or error}"
            except RuntimeError:
                return
            work.done.emit(text, self.join_folder)

        win.in_background(job)

    # ---- both

    def _buttons(self) -> None:
        for widget in (self.split_pick, self.split_go, self.join_pick, self.join_go, self.part_size):
            widget.setEnabled(not self.busy)
        self.split_stop.setVisible(self.busy and self.mode == "split")
        self.join_stop.setVisible(self.busy and self.mode == "join")
        if not self.busy:
            self._look_split()
            if self.join_parts:
                self.join_go.setEnabled(True)

    def _stop(self) -> None:
        self.halt = True
        if self.mode == "split" and self.split_stop.isVisible():
            self.split_progress.setText("Stopping...")
        elif self.mode == "join" and self.join_stop.isVisible():
            self.join_progress.setText("Stopping...")

    def _done(self, which: str, text: str, folder: str) -> None:
        self.busy = False
        self.mode = ""
        self._buttons()
        if which == "split":
            self.split_progress.setText(text)
            if text.startswith("Done."):
                self.split_open.show()
        else:
            self.join_progress.setText(text)
            if text.startswith("Done."):
                self.join_open.show()
                self.join_go.setEnabled(False)

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()

    def dropEvent(self, a0: Any) -> None:
        for url in a0.mimeData().urls():
            if url.isLocalFile():
                path = url.toLocalFile()
                if PART.match(os.path.basename(path)):
                    self._set_join(path)
                else:
                    self._set_split(path)
                break

    def closeEvent(self, a0: Any) -> None:
        self.halt = True
        super().closeEvent(a0)
