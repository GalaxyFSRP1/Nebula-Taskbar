"""Shred files: overwrites a file's contents with random bytes, then removes it."""

import os
import secrets
from typing import Any, Callable

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QPlainTextEdit, QVBoxLayout

from nebula_apps import win
from nebula_apps.look import Ask, Combo, NebulaWindow, button, label, toast

PASSES = (
    ("1 pass - quick", 1),
    ("3 passes - thorough", 3),
    ("7 passes - very thorough", 7),
)


def human(size: int) -> str:
    value = float(max(0, size))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{int(value)} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def pick_files(paths: list[str]) -> list[str]:
    """Files to shred. A folder means every file inside it, but never a whole drive or your home folder."""
    home = os.path.abspath(os.path.expanduser("~"))
    found: list[str] = []
    for path in paths:
        if not path:
            continue
        path = os.path.abspath(path)
        if os.path.islink(path):
            continue
        if os.path.isfile(path):
            found.append(path)
        elif os.path.isdir(path):
            if os.path.dirname(path) == path or path == home:
                continue
            for base, folders, names in os.walk(path, followlinks=False):
                folders[:] = [name for name in folders if not os.path.islink(os.path.join(base, name))]
                for name in names:
                    one = os.path.join(base, name)
                    if not os.path.islink(one):
                        found.append(one)
    return list(dict.fromkeys(found))


def shred_file(path: str, passes: int = 1, halt: Callable[[], bool] = lambda: False, told: Callable[[int], None] = lambda n: None) -> None:
    """Overwrites the file from start to end, empties it, gives it a random name, and deletes it."""
    passes = max(1, int(passes))
    try:
        size = os.path.getsize(path)
    except OSError:
        size = 0
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    written = 0
    with open(path, "r+b") as file:
        for _ in range(passes):
            file.seek(0)
            left = size
            while left > 0:
                if halt():
                    raise InterruptedError
                chunk = min(left, 1 << 20)
                file.write(os.urandom(chunk))
                left -= chunk
                written += chunk
                told(written)
            file.flush()
            try:
                os.fsync(file.fileno())
            except OSError:
                pass
        if halt():
            raise InterruptedError
        file.truncate(0)
        file.flush()
        try:
            os.fsync(file.fileno())
        except OSError:
            pass
    folder = os.path.dirname(path) or "."
    temp = os.path.join(folder, "." + secrets.token_hex(8))
    try:
        os.replace(path, temp)
        os.remove(temp)
    except OSError:
        try:
            os.remove(path)
        except OSError:
            pass


def shred_all(files: list[str], passes: int = 1, halt: Callable[[], bool] = lambda: False, told: Callable[[int], None] = lambda n: None) -> tuple[int, list[tuple[str, str]], bool]:
    """Returns how many files were shredded, what could not be, and whether Stop was pressed."""
    passes = max(1, int(passes))
    sizes: list[int] = []
    for path in files:
        try:
            sizes.append(max(1, os.path.getsize(path)))
        except OSError:
            sizes.append(1)
    total = sum(size * passes for size in sizes)
    done = 0
    gone = 0
    errors: list[tuple[str, str]] = []
    stopped = False
    for index, path in enumerate(files):
        if halt():
            stopped = True
            break
        if not os.path.exists(path):
            errors.append((path, "That file is gone"))
            continue
        base = done
        size = sizes[index]

        def step(amount: int, base: int = base, size: int = size) -> None:
            told(min(100, int(100 * (base + min(amount, size * passes)) / max(1, total))))

        try:
            shred_file(path, passes, halt, step)
            done = base + size * passes
            gone += 1
            told(min(100, int(100 * done / max(1, total))))
        except InterruptedError:
            stopped = True
            break
        except OSError as error:
            errors.append((path, error.strerror or str(error)))
            done = base + size * passes
            told(min(100, int(100 * done / max(1, total))))
    return gone, errors, stopped


class Work(QObject):
    told, done = pyqtSignal(int), pyqtSignal(str)


class Shred(NebulaWindow):
    app_name, app_code = "Shred files", "\ue74d"

    def __init__(self, rest: str = ""):
        super().__init__("Shred files", (700, 620), (540, 500))
        self.setAcceptDrops(True)
        self.files: list[str] = []
        self.busy = False
        self.halt = False
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(10)

        top = QHBoxLayout()
        top.addWidget(label("Shred files", "h2"))
        top.addStretch(1)
        self.count = label("", "dim")
        top.addWidget(self.count)
        room.addLayout(top)

        card = QFrame()
        card.setObjectName("card")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(18, 14, 18, 14)
        inside.setSpacing(8)
        inside.addWidget(label("Drop files or a folder here", "dim", True))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.pick_files = button("Choose files...", self._pick_files)
        row.addWidget(self.pick_files)
        self.pick_folder = button("Choose a folder...", self._pick_folder)
        row.addWidget(self.pick_folder)
        self.clear_button = button("Clear", self._clear)
        row.addWidget(self.clear_button)
        row.addStretch(1)
        row.addWidget(label("How many times", "dim"))
        self.passes = Combo()
        self.passes.setAccessibleName("How many times each file is overwritten")
        for title, value in PASSES:
            self.passes.addItem(title, value)
        row.addWidget(self.passes)
        inside.addLayout(row)
        self.list_box = QPlainTextEdit()
        self.list_box.setReadOnly(True)
        self.list_box.setMaximumHeight(170)
        self.list_box.setPlaceholderText("Nothing chosen yet.")
        self.list_box.setAccessibleName("Files that will be shredded")
        inside.addWidget(self.list_box)
        self.amount_label = label("", "dim", True)
        inside.addWidget(self.amount_label)
        inside.addWidget(label("Overwriting works on a hard drive. On an SSD or a flash drive old data can stay behind because of how the drive spreads writes; full-disk encryption protects those.", "dim", True))
        room.addWidget(card)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.go_button = button("Shred them", self._confirm, "main", "Overwrite and delete the files")
        self.go_button.setEnabled(False)
        row.addWidget(self.go_button)
        self.stop_button = button("Stop", self._stop)
        self.stop_button.hide()
        row.addWidget(self.stop_button)
        row.addStretch(1)
        room.addLayout(row)

        self.progress = label("", "dim", True)
        room.addWidget(self.progress)
        self.said = label("Files are overwritten before they are deleted. This cannot be undone.", "dim", True)
        room.addWidget(self.said)
        room.addStretch(1)
        self.body.addLayout(room, 1)
        if rest and os.path.exists(rest.strip()):
            self.add_paths([rest.strip()])

    def add_paths(self, paths: list[str]) -> None:
        if self.busy:
            return
        new = pick_files(paths)
        for path in new:
            if path not in self.files:
                self.files.append(path)
        self._show()

    def _show(self) -> None:
        total = 0
        for path in self.files:
            try:
                total += os.path.getsize(path)
            except OSError:
                pass
        self.count.setText(f"{len(self.files)} file{'' if len(self.files) == 1 else 's'}, {human(total)}" if self.files else "No files")
        shown = self.files[:120]
        text = "\n".join(shown)
        if len(self.files) > len(shown):
            text += f"\n... and {len(self.files) - len(shown)} more"
        self.list_box.setPlainText(text)
        self.go_button.setEnabled(bool(self.files) and not self.busy)
        self.clear_button.setEnabled(bool(self.files) and not self.busy)
        self.amount_label.setText(f"{human(total)} will be overwritten and removed." if self.files else "")

    def _pick_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Files to shred", win.known_folder("Documents"), "All files (*)")
        if paths:
            self.add_paths(paths)

    def _pick_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "A folder to shred", win.known_folder("Documents"))
        if not path:
            return
        paths = pick_files([path])
        if not paths:
            toast(self, "That folder is empty, or it is a whole drive")
            return
        self.add_paths(paths)

    def _clear(self) -> None:
        if self.busy:
            return
        self.files = []
        self.progress.setText("")
        self._show()

    def _confirm(self) -> None:
        if self.busy or not self.files:
            return
        count = len(self.files)
        passes = int(self.passes.currentData())
        try:
            total = sum(os.path.getsize(path) for path in self.files if os.path.exists(path))
        except OSError:
            total = 0
        Ask(
            self,
            f"Shred {count} file{'' if count == 1 else 's'}?",
            f"{human(total)} will be overwritten {passes} time{'' if passes == 1 else 's'}, then removed. This cannot be undone.",
            [("Shred them", self._begin), ("Cancel", None)],
        )

    def _begin(self) -> None:
        if self.busy or not self.files:
            return
        self.busy, self.halt = True, False
        files = list(self.files)
        passes = int(self.passes.currentData())
        self._buttons()
        self.progress.setText("Shredding... 0%")
        self.said.setText("Do not close the window until it is done.")
        work = Work(self)
        work.told.connect(lambda percent: self.progress.setText(f"Shredding... {percent}%"))
        work.done.connect(self._done)

        def job() -> None:
            try:
                gone, errors, stopped = shred_all(files, passes, lambda: self.halt, work.told.emit)
                if stopped:
                    text = f"Stopped. {gone} of {len(files)} files were shredded."
                elif errors:
                    text = f"Done with {gone} of {len(files)} files. {len(errors)} could not be removed: {errors[0][1]}"
                else:
                    text = f"Done. {gone} file{'' if gone == 1 else 's'} shredded."
            except Exception as error:
                text = f"Could not shred the files: {error}"
            work.done.emit(text)

        win.in_background(job)

    def _stop(self) -> None:
        self.halt = True
        self.progress.setText("Stopping after this part...")

    def _buttons(self) -> None:
        for widget in (self.pick_files, self.pick_folder, self.passes):
            widget.setEnabled(not self.busy)
        self.clear_button.setEnabled(not self.busy and bool(self.files))
        self.go_button.setEnabled(not self.busy and bool(self.files))
        self.stop_button.setVisible(self.busy)

    def _done(self, text: str) -> None:
        self.busy = False
        self.files = [path for path in self.files if os.path.exists(path)]
        self._buttons()
        self._show()
        self.progress.setText(text)
        self.said.setText("Files are overwritten before they are deleted. This cannot be undone.")
        if text.startswith("Done."):
            self.progress.setText(text + " The bytes are gone from the drive.")
            self.said.setText("Shredded. The list is empty again.")
        else:
            self.said.setText("The files still in the list can be tried again.")

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()

    def dropEvent(self, a0: Any) -> None:
        local = [url.toLocalFile() for url in a0.mimeData().urls() if url.isLocalFile()]
        if local:
            self.add_paths(local)

    def go(self, rest: str) -> None:
        rest = (rest or "").strip()
        if rest and os.path.exists(rest):
            self.add_paths([rest])

    def closeEvent(self, a0: Any) -> None:
        self.halt = True
        super().closeEvent(a0)
