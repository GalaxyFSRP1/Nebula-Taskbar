"""A command line under the files. It is always in the folder you look at, and cd takes the window with it."""

import logging
import os
import re
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QEvent, QProcess, QProcessEnvironment, Qt
from PyQt6.QtGui import QFont, QTextCursor
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QPlainTextEdit, QVBoxLayout

from nebula_apps import win
from nebula_apps.look import button, label

log = logging.getLogger("nebula")
FONT = '"Cascadia Mono", "Cascadia Code", "Consolas", "DejaVu Sans Mono", "Nebula UI"'
_COLORS = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")
_OPEN = re.compile(r"\x1b[^\x1b]{0,60}$")
# These want a whole terminal for themselves
FULL = {"vim", "vi", "nvim", "nano", "htop", "top", "btop", "less", "more", "man", "ssh", "python", "python3", "node", "powershell", "pwsh", "cmd", "bash", "wsl", "ftp", "mysql", "psql", "sqlite3", "sudo", "su", "tmux", "claude", "zsh", "fish"}


def where_to(line: str, here: str) -> str | None:
    """The folder a line like cd .. goes to, or None when it is another command."""
    text = line.strip()
    if not win.LINUX and re.fullmatch(r"[a-zA-Z]:", text):
        return text + "\\"
    match = re.fullmatch(r"(?:cd|chdir)(?:\s+/d)?(?:\s+(.*)|(\.\.|\\|/))?", text, re.I)
    if not match or re.search(r"[&|;<>]", text):
        return None
    way = (match[1] or match[2] or "").strip().strip("\"'")
    if not way:
        return os.path.expanduser("~") if win.LINUX else here
    way = os.path.expanduser(os.path.expandvars(way))
    if re.fullmatch(r"[a-zA-Z]:", way) and not win.LINUX:
        way += "\\"
    if win.LINUX:
        way = way.replace("\\ ", " ")
    return os.path.normpath(os.path.join(here, way))


def alone(line: str) -> bool:
    """True for a program that can't work in here, like an editor or ssh."""
    words = line.strip().split()
    if not words:
        return False
    first = re.sub(r"\.(exe|cmd|bat)$", "", os.path.basename(words[0].strip('"')).lower())
    if first in ("python", "python3", "node", "powershell", "pwsh", "cmd", "bash", "wsl", "mysql", "psql", "sqlite3", "zsh", "fish", "claude"):
        return len(words) == 1  # with a file or a command behind it they are fine
    if first == "git" and "commit" in words:  # it opens an editor when there is no message
        return not re.search(r"\s-\w*[mFC]|--(message|no-edit|file|help|dry-run)", line)
    return first in FULL


class Console(QFrame):
    def __init__(self, folder: Callable[[], str], go: Callable[[str], Any], outside: Callable[[str], Any], away: Callable[[], Any]):
        super().__init__()
        self.setObjectName("card")
        self.folder, self.go, self.outside = folder, go, outside
        self.before: list[str] = []
        self.at = 0
        self.rest = b""
        self.stopped = False
        self.back_to_start = False
        self.job: QProcess | None = None
        whole = QVBoxLayout(self)
        whole.setContentsMargins(10, 6, 10, 10)
        whole.setSpacing(6)
        top = QHBoxLayout()
        self.where = label("", "dim")
        top.addWidget(self.where, 1)
        self.stop_button = button("Stop", self.stop, tip="Ends what is running (Ctrl+C)")
        top.addWidget(self.stop_button)
        top.addWidget(button("\ue8a7", lambda: self.outside(""), "tool", "In a window of its own (Shift+F4)"))
        top.addWidget(button("\ue74d", self.clear, "tool", "Clear"))
        top.addWidget(button("\ue711", away, "tool", "Close (F4)"))
        whole.addLayout(top)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setMaximumBlockCount(5000)
        self.out.setMinimumHeight(110)
        letters = QFont()
        letters.setFamilies(["Cascadia Mono", "Cascadia Code", "Consolas", "DejaVu Sans Mono", "Nebula UI"])
        letters.setPixelSize(13)
        self.out.setFont(letters)
        self.out.setStyleSheet(f"QPlainTextEdit {{ font-family: {FONT}; font-size: 13px; }}")
        whole.addWidget(self.out, 1)
        self.line = QLineEdit()
        self.line.setStyleSheet(f"QLineEdit {{ font-family: {FONT}; font-size: 13px; }}")
        self.line.setAccessibleName("Command")
        self.line.returnPressed.connect(self._entered)
        self.line.installEventFilter(self)
        whole.addWidget(self.line)
        self.moved()

    def moved(self) -> None:
        """The window shows another folder now."""
        self.where.setText(self.folder())
        busy = self.job is not None
        self.stop_button.setVisible(busy)
        self.line.setPlaceholderText("Type an answer for it, or press Stop" if busy else "Type a command, like dir or git status" if not win.LINUX else "Type a command, like ls or git status")

    def clear(self) -> None:
        self.out.clear()

    def say(self, text: str) -> None:
        """A \\r alone means that the line is written again, like a progress bar does."""
        spot = QTextCursor(self.out.document())
        spot.movePosition(QTextCursor.MoveOperation.End)
        for part in re.split(r"(\r\n|\n|\r)", text):
            if part == "\r":
                self.back_to_start = True
            elif part in ("\n", "\r\n"):
                self.back_to_start = False
                spot.insertText("\n")
            elif part:
                if self.back_to_start:
                    spot.movePosition(QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor)
                    spot.removeSelectedText()
                    self.back_to_start = False
                spot.insertText(part)
        if bar := self.out.verticalScrollBar():
            bar.setValue(bar.maximum())

    def _fresh_line(self) -> None:
        self.back_to_start = False
        if not (end := self.out.document().lastBlock()).text() == "" and end.isValid():  # type: ignore[union-attr]
            self.say("\n")

    # ---- running

    def _entered(self) -> None:
        line = self.line.text()
        self.line.clear()
        if self.job is not None:
            self.say(line + "\n")
            self.job.write((line + ("\n" if win.LINUX else "\r\n")).encode())
            return
        if line.strip():
            self.run(line.strip())

    def run(self, line: str) -> None:
        if self.job is not None:
            self.say("\nSomething is still running. Press Stop first.\n")
            return
        self.before = [b for b in self.before if b != line][-99:] + [line]
        self.at = len(self.before)
        here = self.folder()
        self._fresh_line()
        self.say(f"{here}> {line}\n")
        if line.lower() in ("cls", "clear"):
            self.clear()
            return
        if line.lower() == "exit":
            self.outside("close")
            return
        if (way := where_to(line, here)) is not None:
            if os.path.isdir(way):
                self.go(way)
                self.line.setFocus()
            else:
                self.say("There is no such folder.\n")
            return
        if alone(line):
            self.say("That one needs a window of its own.\n")
            self.outside(line)
            return
        job = QProcess(self)
        job.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        job.setWorkingDirectory(here)
        around = QProcessEnvironment()
        for name, value in win.clean_env().items():
            around.insert(name, value)
        around.insert("PYTHONIOENCODING", "utf-8")
        around.insert("PYTHONUNBUFFERED", "1")
        around.insert("GIT_PAGER", "cat")
        around.insert("GIT_TERMINAL_PROMPT", "0")
        if win.LINUX:
            around.insert("TERM", "dumb")
            around.insert("PAGER", "cat")
        job.setProcessEnvironment(around)
        job.readyRead.connect(self._heard)
        job.finished.connect(lambda code, _how: self._ended(job, code))
        job.errorOccurred.connect(lambda kind: self._ended(job, -1, "It could not start.") if kind == QProcess.ProcessError.FailedToStart else None)
        self.job, self.rest, self.stopped = job, b"", False
        win.run_line(job, line)
        self.moved()

    def _heard(self, last: bool = False) -> None:
        if self.job is None:
            return
        data = self.rest + bytes(self.job.readAll().data())
        self.rest = b""
        if not last:  # half a letter or half a color waits for its other half
            for back in range(1, min(4, len(data)) + 1):
                if data[-back] >= 0xC0:
                    much = 2 if data[-back] < 0xE0 else 3 if data[-back] < 0xF0 else 4
                    if back < much:
                        data, self.rest = data[:-back], data[-back:]
                    break
                if data[-back] < 0x80:
                    break
            if data.endswith(b"\r"):
                data, self.rest = data[:-1], b"\r" + self.rest
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode(win.OLD_LETTERS, "replace")
        if not last and (half := _OPEN.search(text)) and not _COLORS.search(half[0]):
            text, self.rest = text[: half.start()], half[0].encode() + self.rest
        self.say(_COLORS.sub("", text).replace("\0", ""))

    def _ended(self, job: QProcess, code: int, text: str = "") -> None:
        if self.job is not job:
            return
        self._heard(last=True)
        self.job = None
        job.deleteLater()
        self._fresh_line()
        if text or code:
            self.say("(stopped)\n" if self.stopped else text + "\n" if text else f"(ended with code {code})\n")
        self.moved()

    def stop(self) -> None:
        """Ends it together with everything it started."""
        if self.job is None:
            return
        self.stopped = True
        import psutil

        try:
            top = psutil.Process(self.job.processId())
            for one in [*top.children(recursive=True), top]:
                try:
                    one.kill()
                except psutil.Error:
                    continue
        except (psutil.Error, ValueError):
            self.job.kill()

    def end(self) -> None:
        """The window closes."""
        if (job := self.job) is not None:
            self.stop()
            self.job = None
            job.waitForFinished(800)

    # ---- keys

    def _complete(self) -> None:
        """Tab fills in the name of a file or folder."""
        text = self.line.text()[: self.line.cursorPosition()]
        after = self.line.text()[len(text) :]
        match = re.search(r'(?:"([^"]*)|([^\s"]*))$', text)
        if not match:
            return
        part = match[1] if match[1] is not None else match[2] or ""
        slash = max(part.rfind("/"), part.rfind("\\") if not win.LINUX else -1) + 1
        top, start = part[:slash], part[slash:]
        try:
            names = sorted(n for n in os.listdir(os.path.join(self.folder(), os.path.expanduser(top) or ".")) if n.lower().startswith(start.lower()) and (start or not n.startswith(".")))
        except OSError:
            return
        if not names:
            return
        same = names[0] if len(names) == 1 else os.path.commonprefix([n.lower() for n in names])
        same = names[0][: len(same)]
        if len(names) > 1 and len(same) <= len(start):
            self._fresh_line()
            self.say("   ".join(names[:60]) + (" ..." if len(names) > 60 else "") + "\n")
            return
        made = top + same
        full = len(names) == 1
        folder = full and os.path.isdir(os.path.join(self.folder(), os.path.expanduser(top), same))
        if folder:
            made += "/" if win.LINUX else "\\"
        if " " in made or match[1] is not None:
            made = '"' + made + ('"' if full and not folder else "")
        text = text[: match.start()] + made
        self.line.setText(text + after)
        self.line.setCursorPosition(len(text))

    def eventFilter(self, a0: Any, a1: Any) -> bool:
        if a0 is self.line and a1.type() == QEvent.Type.ShortcutOverride and a1.key() == Qt.Key.Key_L and a1.modifiers() & Qt.KeyboardModifier.ControlModifier:
            a1.accept()  # clears here, like in every terminal, and does not go to the path
            return True
        if a0 is self.line and a1.type() == QEvent.Type.KeyPress:
            key, control = a1.key(), bool(a1.modifiers() & Qt.KeyboardModifier.ControlModifier)
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down) and self.before:
                self.at = max(0, min(len(self.before), self.at + (-1 if key == Qt.Key.Key_Up else 1)))
                self.line.setText(self.before[self.at] if self.at < len(self.before) else "")
                return True
            if key == Qt.Key.Key_Tab:
                self._complete()
                return True
            if control and key == Qt.Key.Key_C and not self.line.hasSelectedText():
                if self.job is not None:
                    self.stop()
                else:
                    self.line.clear()
                return True
            if control and key == Qt.Key.Key_L:
                self.clear()
                return True
        return super().eventFilter(a0, a1)
