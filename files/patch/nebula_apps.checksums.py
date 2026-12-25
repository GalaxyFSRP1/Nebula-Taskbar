"""Checksums: the MD5, SHA-1, SHA-256 and SHA-512 of a file, and a place to check one you were given."""

import hashlib
import os
import re
from typing import Any

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QVBoxLayout

from nebula_apps import win
from nebula_apps.look import NebulaWindow, button, label, toast
from nebula_apps.twins import said

KINDS = (("MD5", "md5"), ("SHA-1", "sha1"), ("SHA-256", "sha256"), ("SHA-512", "sha512"))


def sums(path: str, stop: Any, told: Any) -> dict[str, str] | None:
    """All four in one read of the file. None when it was stopped."""
    size = os.path.getsize(path)
    made = {key: hashlib.new(key) for _, key in KINDS}
    read = 0
    with open(path, "rb") as file:
        while part := file.read(1 << 20):
            if stop():
                return None
            for one in made.values():
                one.update(part)
            read += len(part)
            told(int(100 * read / size) if size else 100)
    return {key: one.hexdigest() for key, one in made.items()}


class Work(QObject):
    told, done = pyqtSignal(int), pyqtSignal(object)


class Checksums(NebulaWindow):
    app_name, app_code = "Checksums", "\ue9d5"

    def __init__(self, rest: str = ""):
        super().__init__("Checksums", (700, 620), (540, 500))
        self.setAcceptDrops(True)
        self.path, self.hashes, self.busy, self.halt = "", {}, False, False
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("A file to check", "h2"))
        top.addStretch(1)
        self.stop = button("Stop", self._stop)
        self.stop.hide()
        top.addWidget(self.stop)
        self.pick = button("Choose a file...", self._pick)
        top.addWidget(self.pick)
        room.addLayout(top)

        card = QFrame()
        card.setObjectName("card")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(18, 14, 18, 14)
        inside.setSpacing(5)
        self.name = label("Drop a file here, or choose one", "h2", True)
        inside.addWidget(self.name)
        self.facts = label("The file stays on your PC. Nothing is sent anywhere.", "dim", True)
        inside.addWidget(self.facts)
        room.addWidget(card)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.fields: dict[str, QLineEdit] = {}
        self.copies: dict[str, Any] = {}
        for row, (title, key) in enumerate(KINDS):
            grid.addWidget(label(title, "dim"), row, 0)
            field = QLineEdit()
            field.setReadOnly(True)
            field.setPlaceholderText("Choose a file to see it")
            field.setAccessibleName(title)
            field.setCursorPosition(0)
            grid.addWidget(field, row, 1)
            self.fields[key] = field
            copy_button = button("Copy", lambda key=key: self._copy(key))
            copy_button.setEnabled(False)
            grid.addWidget(copy_button, row, 2)
            self.copies[key] = copy_button
        grid.setColumnStretch(1, 1)
        room.addLayout(grid)

        check = QFrame()
        check.setObjectName("card")
        inside = QVBoxLayout(check)
        inside.setContentsMargins(18, 12, 18, 12)
        inside.setSpacing(6)
        inside.addWidget(label("Check a checksum you were given", "h3"))
        self.expected = QLineEdit()
        self.expected.setPlaceholderText("Paste the checksum here, like the one on a download page")
        self.expected.setClearButtonEnabled(True)
        self.expected.setAccessibleName("The checksum to check")
        self.expected.textChanged.connect(self._check)
        inside.addWidget(self.expected)
        self.verdict = label("Paste one above to compare it with this file.", "dim", True)
        inside.addWidget(self.verdict)
        room.addWidget(check)

        foot = QHBoxLayout()
        self.progress = label("", "dim", True)
        foot.addWidget(self.progress, 1)
        room.addLayout(foot)

        self.body.addLayout(room, 1)
        if rest and os.path.isfile(rest):
            QTimer.singleShot(0, lambda: self.take(rest))

    def _pick(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "A file to check", win.known_folder("Downloads"), "All files (*)")
        if path:
            self.take(path)

    def take(self, path: str) -> None:
        if self.busy:
            toast(self, "Still reading the last file")
            return
        if not os.path.isfile(path):
            toast(self, "That is not a file")
            return
        self.path = path
        self.name.setText(os.path.basename(path))
        try:
            self.facts.setText(f"{said(os.path.getsize(path))}  \u00b7  {path}")
        except OSError:
            self.facts.setText(path)
        self.name.setToolTip(path)
        self.facts.setToolTip(path)
        self.hashes = {}
        for key, field in self.fields.items():
            field.clear()
            field.setPlaceholderText("Reading...")
            self.copies[key].setEnabled(False)
        self.verdict.setText("Paste one above to compare it with this file.")
        self.busy, self.halt = True, False
        self.pick.setEnabled(False)
        self.stop.show()
        self.progress.setText("Reading... 0%")
        work = Work(self)
        work.told.connect(lambda percent: self.progress.setText(f"Reading... {percent}%"))
        work.done.connect(self._done)

        def job() -> None:
            try:
                found = sums(path, lambda: self.halt, work.told.emit)
            except OSError as error:
                found = f"Can't read this file: {error.strerror or error}"
            except RuntimeError:
                return  # the window is closed
            work.done.emit(found)

        win.in_background(job)

    def _stop(self) -> None:
        self.halt = True
        self.progress.setText("Stopping...")

    def _done(self, found: Any) -> None:
        self.busy = False
        self.pick.setEnabled(True)
        self.stop.hide()
        if isinstance(found, dict):
            self.hashes = found
            for key, field in self.fields.items():
                field.setText(found[key])
                field.setCursorPosition(0)
                self.copies[key].setEnabled(True)
            self.progress.setText("Done. Copy a line, or check one you were given.")
            self._check()
        elif isinstance(found, str):
            self.progress.setText(found)
            self.facts.setText(found)
        else:
            self.progress.setText("Stopped.")
            for field in self.fields.values():
                field.setPlaceholderText("Choose a file to see it")

    def _copy(self, key: str) -> None:
        value = self.hashes.get(key, "")
        if not value:
            return
        if board := QApplication.clipboard():
            board.setText(value)
            toast(self, f"{dict(KINDS)[key]} copied")

    def _check(self) -> None:
        text = self.expected.text().strip()
        if not text:
            self.verdict.setText("Paste one above to compare it with this file.")
            return
        given = re.sub(r"[\s:-]", "", text).lower()
        if not given or not re.fullmatch(r"[0-9a-f]+", given):
            self.verdict.setText("A checksum only has the letters a to f and the numbers 0 to 9.")
            return
        length = {32: ("MD5", "md5"), 40: ("SHA-1", "sha1"), 64: ("SHA-256", "sha256"), 128: ("SHA-512", "sha512")}.get(len(given))
        if not length:
            self.verdict.setText("That is not the right length for MD5, SHA-1, SHA-256 or SHA-512.")
            return
        title, key = length
        if not self.path:
            self.verdict.setText(f"That looks like a {title}. Choose a file above to compare it.")
            return
        if self.busy:
            self.verdict.setText("Still reading the file...")
            return
        mine = self.hashes.get(key)
        if not mine:
            self.verdict.setText("That file could not be read.")
        elif given == mine:
            self.verdict.setText(f"Matches the {title} of this file.")
        else:
            self.verdict.setText(f"Does not match the {title} of this file.")

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()

    def dropEvent(self, a0: Any) -> None:
        for url in a0.mimeData().urls():
            if url.isLocalFile():
                self.take(url.toLocalFile())
                break

    def closeEvent(self, a0: Any) -> None:
        self.halt = True
        super().closeEvent(a0)
