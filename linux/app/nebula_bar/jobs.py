"""Copying, moving and deleting files, with a small window when it takes longer than a moment. Deleting uses the trash."""

import logging
import os
import shutil
import threading
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any
from urllib.parse import quote

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QProgressBar, QVBoxLayout, QWidget

from nebula_apps import win

log = logging.getLogger("nebula")


class Stopped(Exception):
    pass


def free_name(path: str) -> str:
    """A name that isn't there yet: "song (2).mp3"."""
    if not os.path.lexists(path):
        return path
    folder, name = os.path.split(path)
    front, end = os.path.splitext(name) if not os.path.isdir(path) else (name, "")
    if front.endswith(".tar"):
        front, end = front[:-4], ".tar" + end
    number = 2
    while os.path.lexists(made := os.path.join(folder, f"{front} ({number}){end}")):
        number += 1
    return made


# ------------------------------------------------ the trash, the way all desktops keep it


def trash_home() -> str:
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "Trash")


def _top(path: str) -> str:
    """Where the drive of a file begins."""
    path = os.path.dirname(os.path.realpath(path)) or "/"
    device = os.lstat(path).st_dev
    while path != "/" and os.lstat(os.path.dirname(path)).st_dev == device:
        path = os.path.dirname(path)
    return path


def _bins() -> list[str]:
    """Your own trash, and the one on every other drive."""
    from nebula_apps import win

    found = [trash_home()]
    for place, *_ in win.drives():
        path = os.path.join(place, f".Trash-{os.getuid()}")
        if place != "/" and os.path.isdir(path):
            found.append(path)
    return found


def to_trash(path: str) -> str:
    """Gives back where it went."""
    path = os.path.abspath(path)
    home = trash_home()
    os.makedirs(home, mode=0o700, exist_ok=True)
    place, said = home, path
    if os.lstat(path).st_dev != os.lstat(home).st_dev:
        top = _top(path)
        place = os.path.join(top, f".Trash-{os.getuid()}")
        try:
            os.makedirs(place, mode=0o700, exist_ok=True)
            said = os.path.relpath(path, top)
        except OSError:
            place, said = home, path  # that drive has no room for one, so it goes to yours
    files, facts = os.path.join(place, "files"), os.path.join(place, "info")
    os.makedirs(files, mode=0o700, exist_ok=True)
    os.makedirs(facts, mode=0o700, exist_ok=True)
    name = os.path.basename(path)
    front, end = os.path.splitext(name)
    number = 1
    while True:
        new = name if number == 1 else f"{front}.{number}{end}"
        note = os.path.join(facts, new + ".trashinfo")
        try:
            handle = os.open(note, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            number += 1
            continue
        if os.path.lexists(os.path.join(files, new)):
            os.close(handle)
            os.unlink(note)
            number += 1
            continue
        break
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        file.write(f"[Trash Info]\nPath={quote(said)}\nDeletionDate={datetime.now():%Y-%m-%dT%H:%M:%S}\n")
    try:
        shutil.move(path, os.path.join(files, new))
    except BaseException:
        os.unlink(note)
        raise
    return os.path.join(files, new)


def _weigh(path: str) -> int:
    try:
        if os.path.islink(path) or not os.path.isdir(path):
            return os.lstat(path).st_size
    except OSError:
        return 0
    total = 0
    for folder, _, names in os.walk(path):
        for name in names:
            try:
                total += os.lstat(os.path.join(folder, name)).st_size
            except OSError:
                continue
    return total


def trash_size() -> tuple[int, int]:
    total = count = 0
    for place in _bins():
        try:
            names = os.listdir(os.path.join(place, "files"))
        except OSError:
            continue
        count += len(names)
        total += sum(_weigh(os.path.join(place, "files", n)) for n in names)
    return total, count


def trash_count() -> int:
    """Fast, for the bar."""
    try:
        return len(os.listdir(os.path.join(trash_home(), "files")))
    except OSError:
        return 0


def _remove(path: str) -> None:
    if os.path.isdir(path) and not os.path.islink(path):

        def again(work: Any, what: str, _error: Any) -> None:
            os.chmod(os.path.dirname(what), 0o700)
            work(what)

        shutil.rmtree(path, onerror=again)
    else:
        os.unlink(path)


def empty_trash() -> None:
    for place in _bins():
        for part in ("files", "info"):
            folder = os.path.join(place, part)
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            for name in names:
                try:
                    _remove(os.path.join(folder, name))
                except OSError:
                    log.warning("%s stays in the trash", name, exc_info=True)
        try:
            os.unlink(os.path.join(place, "directorysizes"))
        except OSError:
            pass


# ------------------------------------------------ the work


class Job(QObject):
    """Runs in the thread that asks for it. The window is made in the main thread."""

    show = pyqtSignal(object)
    going: list["Job"] = []

    def __init__(self, title: str):
        super().__init__()
        self.title, self.now = title, ""
        self.total, self.done = 0, 0
        self.stop = threading.Event()
        self.over = False
        self.ask: tuple[str, threading.Event, dict[str, str]] | None = None

    def step(self, much: int) -> None:
        self.done += much
        if self.stop.is_set():
            raise Stopped

    def copy_file(self, source: str, target: str) -> None:
        if os.path.islink(source):
            os.symlink(os.readlink(source), target)
            return
        self.now = os.path.basename(source)
        half = target + ".part"
        try:
            with open(source, "rb") as old, open(half, "wb") as new:
                while part := old.read(4 << 20):
                    new.write(part)
                    self.step(len(part))
            shutil.copystat(source, half)
            os.replace(half, target)
        except BaseException:
            if os.path.lexists(half):
                os.unlink(half)
            raise

    def copy(self, source: str, target: str) -> None:
        if os.path.isdir(source) and not os.path.islink(source):
            os.makedirs(target, exist_ok=True)
            for name in os.listdir(source):
                self.copy(os.path.join(source, name), os.path.join(target, name))
            shutil.copystat(source, target)
        elif not os.path.lexists(target) or self.over_it(target):
            self.copy_file(source, target)
        else:
            self.step(_weigh(source))

    def over_it(self, target: str) -> bool:
        """What to do with a name that is there already: both, over or leave. The answer counts for all of them."""
        return self.answer(target) == "over"

    def answer(self, target: str) -> str:
        if not self.ask:
            said, facts = threading.Event(), {"what": "leave"}
            self.ask = (os.path.basename(target), said, facts)
            self.show.emit(self)
            said.wait()
        return self.ask[2]["what"]


class Window(QWidget):
    """Copying 3 of 10, with a cross."""

    def __init__(self, job: Job):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | win.TOOL)
        from nebula_apps.look import button, label, style

        self.job = job
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setStyleSheet(style())
        self.setWindowTitle(job.title)
        self.setFixedWidth(400)
        inside = QVBoxLayout(self)
        inside.setContentsMargins(20, 16, 20, 16)
        inside.setSpacing(9)
        inside.addWidget(label(job.title, "big", True))
        self.text = label("", "dim", True)
        inside.addWidget(self.text)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 1000)
        inside.addWidget(self.bar)
        self.row = QHBoxLayout()
        self.row.addStretch(1)
        inside.addLayout(self.row)
        self.asking = False
        if job.ask and not job.ask[1].is_set():
            self.asking = True
            self.bar.hide()
            self.text.setText(f"{job.ask[0]} is there already. What about this one, and any others like it?")
            for name, what in (("Keep both", "both"), ("Replace", "over"), ("Skip", "leave")):
                self.row.addWidget(button(name, lambda w=what: self._said(w), "main" if what == "both" else ""))
        else:
            self.row.addWidget(button("Cancel", self._stop))
        self.tick = QTimer(self)
        self.tick.setInterval(200)
        self.tick.timeout.connect(self._look)
        self.tick.start()
        self._look()

    def _said(self, what: str) -> None:
        assert self.job.ask
        self.job.ask[2]["what"] = what
        self.job.ask[1].set()
        self.close()

    def _stop(self) -> None:
        self.job.stop.set()
        self.close()

    def _look(self) -> None:
        if self.job.over:
            self.close()
        elif not self.asking:
            from nebula_apps.settings import size

            self.bar.setValue(round(1000 * self.job.done / max(1, self.job.total)))
            self.text.setText(f"{self.job.now}\n{size(self.job.done)} of {size(self.job.total)}")

    def closeEvent(self, a0: Any) -> None:
        if self.asking and self.job.ask and not self.job.ask[1].is_set():
            self.job.ask[1].set()
        super().closeEvent(a0)

    def paintEvent(self, a0: Any) -> None:
        from nebula_apps.look import paint_back

        paint_back(self, 0.92, 12)


class _Post(QObject):
    made = pyqtSignal(object)


_post: _Post | None = None
_windows: list[Window] = []


def ready() -> None:
    """Called once in the main thread."""
    global _post
    _post = _Post()

    def open_window(job: Job) -> None:
        if not job.over:
            window = Window(job)
            _windows.append(window)
            window.destroyed.connect(lambda *_: _windows.remove(window) if window in _windows else None)
            window.adjustSize()
            window.show()

    _post.made.connect(open_window)


def run(kind: str, sources: list[str], target: str | None, recycle: bool) -> None:
    """Called in the background. Comes back when everything is done."""
    from nebula_apps import hub

    count = len(sources)
    what = os.path.basename(sources[0].rstrip("/")) if count == 1 else f"{count} things"
    job = Job({"copy": "Copying ", "move": "Moving ", "delete": "Deleting "}[kind] + what)
    if _post:
        job.show.connect(_post.made.emit, Qt.ConnectionType.DirectConnection)
    slow = threading.Timer(0.9, lambda: _post and not job.over and _post.made.emit(job))
    slow.daemon = True
    bad: list[str] = []
    try:
        if kind == "delete":
            slow.start()
            for path in sources:
                job.now = os.path.basename(path)
                try:
                    to_trash(path) if recycle else _remove(path)
                except OSError as error:
                    bad.append(f"{os.path.basename(path)}: {error.strerror}")
                job.step(1)
            return
        assert target
        same = os.lstat(target).st_dev
        far = [s for s in sources if kind == "copy" or os.lstat(s).st_dev != same]
        job.total = sum(_weigh(s) for s in far)
        slow.start()
        for path in sources:
            path = os.path.abspath(path)
            name = os.path.join(target, os.path.basename(path))
            try:
                if os.path.realpath(target) == os.path.realpath(path) or os.path.realpath(target).startswith(os.path.realpath(path) + os.sep):
                    bad.append(f"{os.path.basename(path)}: a folder can't go into itself")
                    continue
                if os.path.realpath(name) == os.path.realpath(path):
                    if kind == "move":
                        continue
                    name = free_name(name)
                elif os.path.lexists(name) and not (os.path.isdir(name) and os.path.isdir(path)):
                    answer = job.answer(name)
                    if answer == "leave":
                        job.step(_weigh(path))
                        continue
                    if answer == "both":
                        name = free_name(name)
                    else:
                        to_trash(name)
                if kind == "move" and not os.path.lexists(name) and os.lstat(path).st_dev == same:
                    os.rename(path, name)
                    continue
                before = len(bad)
                job.copy(path, name)
                if kind == "move" and len(bad) == before:
                    _gone(path, name)
            except OSError as error:
                bad.append(f"{os.path.basename(path)}: {error.strerror or error}")
    except Stopped:
        pass
    finally:
        job.over = True
        slow.cancel()
        if bad:
            hub.card.emit("Not everything worked", "\n".join(bad[:4]))


def _gone(path: str, copy: str) -> None:
    """After a move to another drive. Something that was skipped stays where it was."""
    if os.path.isdir(path) and not os.path.islink(path):
        for name in os.listdir(path):
            _gone(os.path.join(path, name), os.path.join(copy, name))
        if not os.listdir(path):
            os.rmdir(path)
    elif os.path.lexists(copy) and (os.path.islink(path) or os.path.getsize(copy) == os.path.getsize(path)):
        os.unlink(path)


def wait_for(call: Callable[[], bool], seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if call():
            return True
        time.sleep(0.05)
    return False
