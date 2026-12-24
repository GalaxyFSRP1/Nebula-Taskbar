"""Copies of your folders on another drive. They are normal files there, and what you change or delete is kept for a while.

In the place you pick there is one folder for each backup:
    Now       everything as it was the last time
    Before    one folder for each time something changed, with what was there before
Your own folders are only ever read. Nothing in them is changed, unless you bring a file back yourself."""

import contextlib
import logging
import os
import shutil
import stat
import threading
import time
from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Any

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLineEdit, QMenu, QProgressBar, QScrollArea, QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Ask, Combo, NebulaWindow, art, button, config_dir, label, read_json, style, toast, when, write_json, write_text

log = logging.getLogger("nebula")
OFTEN = (("Only when I start it", 0), ("Every hour", 3600), ("Every day", 86400), ("Every week", 7 * 86400))
KEEP = (("30 days", 30), ("90 days", 90), ("A year", 365), ("Forever", 0))
MARK = "nebula-backup.txt"
SPARE = 200_000_000  # bytes that always stay free on the drive
SKIP = {"node_modules", "__pycache__", ".cache", "$recycle.bin", "system volume information", ".trash", "lost+found"}
_lock = threading.Lock()  # one at a time
_there = threading.RLock()


def read() -> list[dict[str, Any]]:
    found = read_json(art("backup.json"), [])
    return [j for j in found if isinstance(j, dict) and j.get("id") and j.get("name") and j.get("to") and isinstance(j.get("from"), list) and j["from"]] if isinstance(found, list) else []


def change(work: Callable[[list[dict[str, Any]]], Any]) -> None:
    with _there:
        jobs = read()
        work(jobs)
        write_json(art("backup.json"), jobs)


def _set(key: str, **new: Any) -> None:
    change(lambda jobs: [j.update(new) for j in jobs if j["id"] == key])


def size(count: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if count < 1000:
            return f"{count:.0f} {unit}" if unit in ("bytes", "KB") else f"{count:.1f} {unit}"
        count /= 1000
    return f"{count:.2f} TB"


def _far(path: str) -> str:
    """Windows can only use paths longer than 260 letters when they are written like this."""
    if win.LINUX or path.startswith("\\\\?\\"):
        return path
    path = os.path.abspath(path)
    return "\\\\?\\UNC\\" + path[2:] if path.startswith("\\\\") else "\\\\?\\" + path


def place(job: dict[str, Any]) -> str:
    name = "".join(c if c not in '<>:"/\\|?*' and ord(c) > 31 else "-" for c in job["name"]).strip(" .") or "Backup"
    return os.path.join(job["to"], "Nebula backup", job.get("folder") or name)


def names(job: dict[str, Any]) -> dict[str, str]:
    """The name each folder has in the backup. Two that are called the same get a number, and it stays theirs."""
    known = job.get("names") if isinstance(job.get("names"), dict) else {}
    made: dict[str, str] = dict(known)  # type: ignore[arg-type]
    for folder in job["from"]:
        if folder in made:
            continue
        name = os.path.basename(folder.rstrip("/\\")) or "Drive " + folder.strip(":/\\")
        first, count = name, 2
        while name.lower() in {n.lower() for n in made.values()}:
            name, count = f"{first} {count}", count + 1
        made[folder] = name
    return {folder: made[folder] for folder in job["from"]}


def wrong(folders: list[str], to: str) -> str:
    """Why this can't be a backup, or nothing."""
    if not folders:
        return "Add a folder first."
    if not to or not os.path.isdir(to):
        return "Pick where the copies should go."

    def real(path: str) -> str:
        return os.path.normcase(os.path.realpath(path)).rstrip("/\\") + os.sep

    target = real(to)
    for folder in folders:
        if target.startswith(real(folder)):
            return f"The copies can't go into {os.path.basename(folder) or folder}, because that is one of the folders you copy."
        if real(folder).startswith(real(os.path.join(to, "Nebula backup"))):
            return "One of the folders is a backup itself."
    return ""


def copy(source: str, target: str) -> None:
    """What is in it and when it was changed. Not who may do what with it: other drives often can't keep that."""
    shutil.copyfile(_far(source), _far(target))
    facts = os.stat(_far(source))
    with contextlib.suppress(OSError):
        os.utime(_far(target), ns=(facts.st_atime_ns, facts.st_mtime_ns))


def _link(entry: "os.DirEntry[str]") -> bool:
    """Links lead somewhere else, or in circles. The folders of OneDrive look like links too, but they are none."""
    return entry.is_symlink() or bool(getattr(entry, "is_junction", lambda: False)())


class Stop(Exception):
    """Told to stop, or it makes no sense to go on."""


class Run:
    """One time through all folders of a backup."""

    def __init__(self, job: dict[str, Any], told: Callable[[str, int], None] | None = None):
        self.job, self.told = job, told or (lambda words, share: None)
        self.halt = threading.Event()
        self.new = self.changed = self.gone = self.bytes = self.seen = self.cloud = 0
        self.bad: list[str] = []
        self.root = place(job)
        self.now, self.before = os.path.join(self.root, "Now"), os.path.join(self.root, "Before", f"{datetime.now():%Y-%m-%d %H-%M-%S}")
        self._last = 0.0

    def _say(self, words: str, share: int = -1) -> None:
        if self.halt.is_set():
            raise Stop("Stopped. What was copied so far stays.")
        if time.monotonic() - self._last > 0.15:
            self._last = time.monotonic()
            self.told(words, share)

    def _list(self, top: str, broken: set[str] | None = None) -> Iterator[tuple[str, os.stat_result]]:
        """All files below a folder, without links, so that nothing runs in circles. Folders that can't be read go into broken."""
        rest = [""]
        while rest:
            inside = rest.pop()
            try:
                with os.scandir(_far(os.path.join(top, inside) if inside else top)) as found:
                    entries = list(found)
            except OSError as error:
                if broken is not None:
                    broken.add(inside)
                    self.bad.append(f"{os.path.join(top, inside)}: {error.strerror}")
                continue
            for entry in entries:
                name = os.path.join(inside, entry.name) if inside else entry.name
                try:
                    facts = entry.stat(follow_symlinks=False)
                    attributes = getattr(facts, "st_file_attributes", 0)
                    if _link(entry):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name.lower() not in SKIP or broken is None:
                            rest.append(name)
                    elif stat.S_ISREG(facts.st_mode):
                        if attributes & 0x400000:  # only in the cloud. Reading it would download everything
                            if broken is not None:
                                broken.add(name)
                                self.cloud += 1
                            continue
                        yield name, facts
                except OSError as error:
                    if broken is not None:
                        broken.add(name)
                        self.bad.append(f"{os.path.join(top, name)}: {error.strerror}")

    def _put_away(self, name: str) -> None:
        """What was in the backup moves to Before. It is never just deleted here."""
        target = _far(os.path.join(self.before, name))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        os.replace(_far(os.path.join(self.now, name)), target)

    def _copy(self, source: str, name: str, facts: os.stat_result, old: bool) -> None:
        target = _far(os.path.join(self.now, name))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        part = target + ".nebula-part"
        try:
            copy(source, part)
            if os.path.getsize(part) != facts.st_size and os.stat(_far(source)).st_size != os.path.getsize(part):
                raise OSError(5, "It changed while it was copied")
            if old or os.path.lexists(target):
                self._put_away(name)
            os.replace(part, target)
        except OSError:
            with contextlib.suppress(OSError):
                os.unlink(part)
            raise

    def _check(self) -> None:
        job = self.job
        if not os.path.isdir(job["to"]):
            raise Stop(f"{job['to']} is not there. Is the drive plugged in?")
        if problem := wrong(job["from"], job["to"]):
            raise Stop(problem)
        mark = os.path.join(self.root, MARK)
        if os.path.isfile(mark):
            with open(mark, encoding="utf-8", errors="replace") as file:
                if job["id"] not in file.read():
                    raise Stop(f"There is another backup with this name in {job['to']}. Give this one a new name.")
        elif job.get("last"):  # another drive has the letter now
            raise Stop(f"The backup is not in {job['to']} any more. Is this the right drive?")
        elif os.path.isdir(self.root) and os.listdir(self.root):
            raise Stop(f"There are other files in {self.root}. Give this backup another name.")
        os.makedirs(self.now, exist_ok=True)
        write_text(mark, f"A backup of NebulaMapper Taskbar. Now has the newest copies, Before has older ones.\nYou can open and copy everything in here. Only leave this file where it is.\n{job['id']}\n")

    def run(self) -> str:
        """Gives back what happened, in one line."""
        job = self.job
        self._check()
        folders = names(job)
        plan: list[tuple[str, str, os.stat_result, bool]] = []
        gone: list[str] = []
        missing = [f for f in job["from"] if not os.path.isdir(f)]
        for folder, name in folders.items():
            if folder in missing:  # not plugged in is not the same as deleted
                continue
            self._say(f"Looking at {name}...")
            broken: set[str] = set()
            have = {n: f for n, f in self._list(os.path.join(self.now, name))} if os.path.isdir(_far(os.path.join(self.now, name))) else {}
            left = dict(have)
            for inside, facts in self._list(folder, broken):
                self.seen += 1
                self._say(f"Looking at {name}: {self.seen:,} files")
                old = left.pop(inside, None)
                # Two seconds, because the drives of cameras and sticks only know even ones
                if old is None or old.st_size != facts.st_size or abs(old.st_mtime - facts.st_mtime) > 2:
                    plan.append((os.path.join(folder, inside), os.path.join(name, inside), facts, old is not None))
            for inside in left:
                if inside.endswith(".nebula-part"):
                    with contextlib.suppress(OSError):
                        os.unlink(_far(os.path.join(self.now, name, inside)))
                elif not any(inside == b or not b or inside.startswith(b + os.sep) for b in broken):
                    gone.append(os.path.join(name, inside))
        if missing and len(missing) == len(job["from"]):
            raise Stop("None of the folders is there right now.")
        need = sum(facts.st_size for _, _, facts, _ in plan)
        free = shutil.disk_usage(job["to"]).free
        if need + SPARE > free:
            raise Stop(f"There is not enough room: it needs {size(need)}, and {size(free)} are free.")
        done = 0
        for source, name, facts, old in plan:
            self._say(f"Copying {os.path.basename(source)}", round(done * 100 / need) if need else 100)
            try:
                self._copy(source, name, facts, old)
            except OSError as error:
                if not os.path.isdir(job["to"]):
                    raise Stop("The drive is gone.") from error
                if error.errno == 28:
                    raise Stop("The drive is full.") from error
                self.bad.append(f"{source}: {error.strerror}")
                continue
            finally:
                done += facts.st_size
            self.changed, self.new, self.bytes = self.changed + old, self.new + (not old), self.bytes + facts.st_size
        for name in gone:
            self._say("Moving what you deleted to Before")
            try:
                self._put_away(name)
                self.gone += 1
            except OSError as error:
                self.bad.append(f"{name}: {error.strerror}")
        self._empty_folders()
        self._forget()
        said = ", ".join(f"{n:,} {w}" for n, w in ((self.new, "new"), (self.changed, "changed"), (self.gone, "deleted")) if n) or "Nothing was different"
        if missing:
            said += f". Not there: {', '.join(os.path.basename(m) or m for m in missing)}"
        if self.cloud:
            said += f". {self.cloud:,} are only in the cloud, not on this PC, so they were left out"
        if self.bad:
            said += f". {len(self.bad)} could not be read"
        return said

    def _empty_folders(self) -> None:
        for top, folders, files in os.walk(_far(self.now), topdown=False):
            if not files and top != _far(self.now):
                with contextlib.suppress(OSError):
                    os.rmdir(top)  # only works when it is empty

    def _forget(self) -> None:
        """Older ones than you want to keep. Only folders with exactly the kind of name we give them."""
        days, top = self.job.get("keep", 90), os.path.join(self.root, "Before")
        if not days or not os.path.isdir(top):
            return
        for name in os.listdir(top):
            try:
                moment = datetime.strptime(name, "%Y-%m-%d %H-%M-%S")
            except ValueError:
                continue
            if (datetime.now() - moment).days > days:
                self._say("Cleaning up")
                shutil.rmtree(_far(os.path.join(top, name)), ignore_errors=True)


running: dict[str, Run] = {}


def start(key: str, told: Callable[[str, int], None] | None = None) -> tuple[bool, str]:
    """Runs one now, in this thread. True when it went through."""
    job = next((j for j in read() if j["id"] == key), None)
    if not job or key in running:
        return False, "It runs already." if job else "There is no such backup."
    run = running[key] = Run(job, told)
    try:
        with _lock:
            said = run.run()
        _set(key, last=time.time(), said=said, good=not run.bad, tried=time.time(), bad=run.bad[:200], folder=os.path.basename(run.root))
        return True, said
    except Stop as error:
        _set(key, said=str(error), good=False, tried=time.time())
        return False, str(error)
    except OSError as error:
        log.warning("The backup stopped", exc_info=True)
        _set(key, said=f"It stopped: {error.strerror}", good=False, tried=time.time())
        return False, f"It stopped: {error.strerror}"
    finally:
        running.pop(key, None)


def due(now: float | None = None) -> list[str]:
    """Those whose time has come, and whose drive is there. A stick that comes back after days gets its copies at once."""
    now = now or time.time()
    return [j["id"] for j in read() if j.get("every") and j["id"] not in running and now - float(j.get("last") or 0) >= j["every"] and now - float(j.get("tried") or 0) >= min(j["every"], 1800) and os.path.isdir(j["to"])]


def late(now: float | None = None) -> list[dict[str, Any]]:
    """Those that should have run a while ago but could not."""
    now = now or time.time()
    return [j for j in read() if j.get("every") and now - float(j.get("last") or j.get("made") or now) > max(3 * j["every"], 3 * 86400)]


_looking = threading.Lock()


def look() -> None:
    """Every minute, in the background, because a drive in the network can take long to answer."""
    from nebula_apps import hub

    if not _looking.acquire(blocking=False):
        return
    try:
        now = time.time()
        for key in due():
            good, said = start(key)
            job = next((j for j in read() if j["id"] == key), None)
            if job and not good and now - float(job.get("warned") or 0) > 86400:  # it tries again soon, but says it once a day
                _set(key, warned=now)
                hub.card.emit(f"{job['name']}: no copies were made", said)
        for job in late():
            if now - float(job.get("warned") or 0) > 3 * 86400 and not os.path.isdir(job["to"]):
                _set(job["id"], warned=now)
                hub.card.emit(f"{job['name']}: the copies are getting old", f"Plug in the drive for {job['to']}, and it copies by itself.")
    finally:
        _looking.release()


def all_now() -> tuple[int, str]:
    """For a routine or the search: every backup, one after the other."""
    good, said = 0, ""
    for job in read():
        fine, words = start(job["id"])
        good += fine
        if not fine:
            said = f"{job['name']}: {words}"
    return good, said


# ------------------------------------------------ bringing something back


def versions(job: dict[str, Any], words: str = "", most: int = 400) -> list[tuple[str, str, str, os.stat_result]]:
    """Files in the backup: when it is from ("" is the newest), the name in it, the path, and its facts."""
    root, asked = place(job), words.lower().split()
    times = [""]
    with contextlib.suppress(OSError):
        times += sorted((n for n in os.listdir(os.path.join(root, "Before"))), reverse=True)
    found = []
    helper = Run(job)
    for moment in times:
        top = os.path.join(root, "Before", moment) if moment else os.path.join(root, "Now")
        if not os.path.isdir(top):
            continue
        for name, facts in helper._list(top):
            if all(word in name.lower() for word in asked) and not name.endswith(".nebula-part"):
                found.append((moment, name, os.path.join(top, name), facts))
                if len(found) >= most:
                    return found
    return found


def bring_back(job: dict[str, Any], name: str, path: str) -> str:
    """Puts a file where it was. What is there now stays next to it. Gives back where it went."""
    first, _, inside = name.partition(os.sep)
    folder = next((f for f, n in names(job).items() if n == first), None)
    if folder is None or not inside:
        raise OSError(2, "It is not known where this file was")
    target = os.path.join(folder, inside)
    os.makedirs(_far(os.path.dirname(target)), exist_ok=True)
    if os.path.exists(_far(target)):
        base, end = os.path.splitext(target)
        target, count = f"{base} (from the backup){end}", 2
        while os.path.exists(_far(target)):
            target, count = f"{base} (from the backup {count}){end}", count + 1
    copy(path, target)
    return target


# ------------------------------------------------ the window


class _Post(QObject):
    told = pyqtSignal(str, str, int)
    done = pyqtSignal(str, bool, str)
    found = pyqtSignal(int, object)


class Backup(NebulaWindow):
    app_name, app_code = "Backup", "\ue74e"

    def __init__(self, rest: str = ""):
        super().__init__("Backup", (820, 640), (620, 460))
        self.post = _Post(self)
        self.post.told.connect(self._told)
        self.post.done.connect(self._done)
        self.post.found.connect(self._found)
        self.bars: dict[str, tuple[QProgressBar, Any]] = {}
        self.round, self.job = 0, {}
        self.stack = QStackedWidget()
        self.body.addWidget(self.stack, 1)
        self.stack.addWidget(self._list_page())
        self.stack.addWidget(self._make_page())
        self.stack.addWidget(self._back_page())
        self.beat = QTimer(self)
        self.beat.setInterval(1500)
        self.beat.timeout.connect(self._look)
        self.beat.start()
        self.stamp: Any = None
        self.show_list()

    def go(self, rest: str) -> None:
        self.show_list()

    # ---- the list

    def _list_page(self) -> QWidget:
        page = QWidget()
        room = QVBoxLayout(page)
        room.setContentsMargins(16, 2, 10, 14)
        room.setSpacing(10)
        top = QHBoxLayout()
        top.addWidget(label("Copies of your folders on another drive. They are normal files there.", "dim"), 1)
        top.addWidget(button("New backup", lambda: self.edit(None), "main"))
        room.addLayout(top)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 8, 0)
        self.list.setSpacing(9)
        area.setWidget(holder)
        room.addWidget(area, 1)
        return page

    def _stamp(self) -> Any:
        try:
            return os.stat(art("backup.json")).st_mtime_ns, tuple(running)
        except OSError:
            return None

    def _look(self) -> None:
        if self.stack.currentIndex() == 0 and self._stamp() != self.stamp and not self.findChildren(Ask):
            self.show_list()

    def show_list(self) -> None:
        self.stamp = self._stamp()
        self.stack.setCurrentIndex(0)
        self.bars = {}
        while item := self.list.takeAt(0):
            if widget := item.widget():
                widget.hide()
                widget.deleteLater()
        jobs = read()
        for job in jobs:
            self.list.addWidget(self._card(job))
        if not jobs:
            self.list.addWidget(label("There is none yet. A drive breaks some day, and a USB drive or a second disk in your PC is enough for this. Click New backup, pick your folders and where they go.", "dim", True))
        self.list.addStretch(1)

    def _card(self, job: dict[str, Any]) -> QFrame:
        card, key = QFrame(), job["id"]
        card.setObjectName("tile")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(16, 12, 12, 13)
        inside.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(label(job["name"], "big"), 1)
        busy = key in running
        top.addWidget(button("Stop" if busy else "Copy now", (lambda: running[key].halt.set() if key in running else None) if busy else lambda: self.begin(key), "" if busy else "main"))
        top.addWidget(button("Bring back", lambda: self.show_back(job), "", "Find a file in the copies"))
        more = button("\ue712", lambda: self._menu(job), "tool", "More")
        top.addWidget(more)
        inside.addLayout(top)
        inside.addWidget(label(", ".join(names(job).values()) + "   to   " + job["to"], "", True))
        last = float(job.get("last") or 0)
        often = next((name for name, every in OFTEN if every == job.get("every")), OFTEN[0][0])
        said = label((f"Last time: {when(last)}. " if last else "It never ran. ") + str(job.get("said") or "") + f"   ({often})", "dim" if job.get("good", True) else "warn", True)
        inside.addWidget(said)
        bar = QProgressBar()
        bar.setTextVisible(False)
        bar.setRange(0, 0)
        bar.setVisible(busy)
        inside.addWidget(bar)
        self.bars[key] = bar, said
        return card

    def begin(self, key: str) -> None:
        def work() -> None:
            def told(words: str, share: int) -> None:
                with contextlib.suppress(RuntimeError):
                    self.post.told.emit(key, words, share)

            good, said = start(key, told)
            with contextlib.suppress(RuntimeError):
                self.post.done.emit(key, good, said)

        win.in_background(work)
        QTimer.singleShot(150, self.show_list)

    def _told(self, key: str, words: str, share: int) -> None:
        if key in self.bars:
            bar, said = self.bars[key]
            bar.setRange(0, 0 if share < 0 else 100)
            bar.setValue(max(0, share))
            bar.show()
            said.setText(words)

    def _done(self, key: str, good: bool, said: str) -> None:
        toast(self, "The copies are done" if good else said)
        if self.stack.currentIndex() == 0:
            self.show_list()

    def _menu(self, job: dict[str, Any]) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(style())
        menu.addAction("Change it...", lambda: self.edit(job))
        menu.addAction("Open the copies", lambda: win.open_it(place(job)) if os.path.isdir(place(job)) else toast(self, "The drive is not there"))
        if job.get("bad"):
            menu.addAction("What could not be read", lambda: Ask(self, "These could not be read", "\n".join(job["bad"][:12]) + (f"\nand {len(job['bad']) - 12} more" if len(job["bad"]) > 12 else ""), [("OK", None)]))
        menu.addSeparator()
        menu.addAction("Forget this backup...", lambda: Ask(self, f"Forget {job['name']}?", "No more copies are made. The ones on the drive stay there.", [("Forget it", lambda: (change(lambda jobs: jobs.__setitem__(slice(None), [j for j in jobs if j["id"] != job["id"]])), self.show_list())), ("Cancel", None)]))
        menu.exec(self.cursor().pos())

    # ---- a new one, or a change

    def _make_page(self) -> QWidget:
        page = QWidget()
        room = QVBoxLayout(page)
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(9)
        self.name = QLineEdit()
        self.name.setPlaceholderText("What is it called? Like: My files")
        self.name.setMaxLength(60)
        room.addWidget(self.name)
        room.addWidget(label("What to copy", "h2"))
        picks = QHBoxLayout()
        picks.setSpacing(5)
        for name in ("Documents", "Pictures", "Music", "Videos", "Desktop"):
            picks.addWidget(button(name, lambda name=name: self._add(win.known_folder(name))))
        picks.addWidget(button("My notes and lists", lambda: self._add(config_dir()), "", "What you keep in this program: notes, to-dos, plans, calendar, habits, and how the bar looks"))
        picks.addWidget(button("Another folder...", self._pick))
        picks.addStretch(1)
        room.addLayout(picks)
        holder = QWidget()
        self.folders = QVBoxLayout(holder)
        self.folders.setContentsMargins(0, 0, 6, 0)
        self.folders.setSpacing(5)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(holder)
        room.addWidget(area, 1)
        room.addWidget(label("Where the copies go", "h2"))
        self.drives = QHBoxLayout()
        self.drives.setSpacing(5)
        room.addLayout(self.drives)
        self.to = label("", "", True)
        room.addWidget(self.to)
        line = QHBoxLayout()
        line.setSpacing(8)
        self.every, self.keep = Combo(), Combo()
        for box, rows in ((self.every, OFTEN), (self.keep, KEEP)):
            for name, value in rows:
                box.addItem(name, value)
        line.addWidget(self.every)
        line.addSpacing(10)
        line.addWidget(label("Keep what I change or delete for", "dim"))
        line.addWidget(self.keep)
        line.addStretch(1)
        room.addLayout(line)
        foot = QHBoxLayout()
        foot.addWidget(label("With a time, it runs by itself as soon as the drive is there.", "dim"), 1)
        foot.addWidget(button("Cancel", self.show_list))
        foot.addWidget(button("Save", self._save, "main"))
        room.addLayout(foot)
        return page

    def edit(self, job: dict[str, Any] | None) -> None:
        self.job = dict(job) if job else {}
        self.chosen: list[str] = list(self.job.get("from") or [])
        self.target = str(self.job.get("to") or "")
        self.name.setText(str(self.job.get("name") or ""))
        self.name.setEnabled(not self.job.get("last"))
        self.every.setCurrentIndex(max(0, self.every.findData(self.job.get("every", 86400))))
        self.keep.setCurrentIndex(max(0, self.keep.findData(self.job.get("keep", 90))))
        while item := self.drives.takeAt(0):
            if widget := item.widget():
                widget.hide()
                widget.deleteLater()
        home = os.path.splitdrive(os.path.expanduser("~"))[0].upper()
        for letter, name, _, free in win.drives()[:4]:
            folder = win.drive_folder(letter)
            if letter.upper() != home and folder != "/":
                self.drives.addWidget(button(f"{win.drive_title(letter, name)}, {size(free)} free", lambda folder=folder: self._goes(folder)))
        self.drives.addWidget(button("Another place...", self._elsewhere))
        self.drives.addStretch(1)
        self._show_folders()
        self._goes(self.target)
        self.stack.setCurrentIndex(1)
        self.name.setFocus()

    def _goes(self, folder: str) -> None:
        self.target = os.path.normpath(folder) if folder else ""
        self.to.setText(os.path.join(self.target, "Nebula backup") if self.target else "Pick another drive. A copy on the same one doesn't help when it breaks.")

    def _elsewhere(self) -> None:
        if path := QFileDialog.getExistingDirectory(self, "Where the copies go", self.target or os.path.expanduser("~")):
            self._goes(path)

    def _pick(self) -> None:
        if path := QFileDialog.getExistingDirectory(self, "A folder to copy", os.path.expanduser("~")):
            self._add(path)

    def _add(self, folder: str) -> None:
        folder = os.path.normpath(folder) if folder else ""
        if not folder or not os.path.isdir(folder):
            toast(self, "That folder is not there")
        elif folder not in self.chosen:
            self.chosen.append(folder)
            self._show_folders()

    def _show_folders(self) -> None:
        while item := self.folders.takeAt(0):
            if widget := item.widget():
                widget.hide()
                widget.deleteLater()
        for folder in self.chosen:
            row = QFrame()
            row.setObjectName("card")
            inside = QHBoxLayout(row)
            inside.setContentsMargins(12, 5, 6, 5)
            inside.addWidget(label(folder), 1)
            inside.addWidget(button("\ue8bb", lambda folder=folder: (self.chosen.remove(folder), self._show_folders()), "cross", "Not this one"))
            self.folders.addWidget(row)
        if not self.chosen:
            self.folders.addWidget(label("Click one of the folders above.", "dim"))
        self.folders.addStretch(1)

    def _save(self) -> None:
        name = self.name.text().strip() or "My files"
        if problem := wrong(self.chosen, self.target):
            toast(self, problem)
            return
        if any(j["name"].lower() == name.lower() and j["id"] != self.job.get("id") for j in read()):
            toast(self, "There is one with this name already")
            return
        new = {"name": name, "from": self.chosen, "to": self.target, "every": self.every.currentData(), "keep": self.keep.currentData()}
        old = dict(self.job.get("names") or {})
        new["names"] = old | names({"from": self.chosen, "names": old})  # also those of folders you took out
        if self.job.get("id"):
            if self.target != self.job.get("to"):
                new |= {"last": 0, "tried": 0}
            _set(self.job["id"], **new)
        else:
            change(lambda jobs: jobs.append({"id": f"{int(time.time() * 1000):x}", "made": time.time(), **new}))
        self.show_list()

    # ---- bring something back

    def _back_page(self) -> QWidget:
        page = QWidget()
        room = QVBoxLayout(page)
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(9)
        top = QHBoxLayout()
        top.addWidget(button("\ue72b", self.show_list, "tool", "Back"))
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a file or folder in the copies")
        self.find.textChanged.connect(lambda: self.wait.start())
        top.addWidget(self.find, 1)
        room.addLayout(top)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["File", "From", "Changed", "Size"])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.tree.itemDoubleClicked.connect(lambda item, _: win.open_it(item.data(0, Qt.ItemDataRole.UserRole)[1]))
        if head := self.tree.header():
            head.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            for index, wide in ((1, 180), (2, 150), (3, 80)):
                head.resizeSection(index, wide)
            head.setStretchLastSection(False)
        room.addWidget(self.tree, 1)
        foot = QHBoxLayout()
        self.told_ = label("", "dim", True)
        foot.addWidget(self.told_, 1)
        foot.addWidget(button("Put them back", self._back, "main", "To where they were. What is there now stays"))
        room.addLayout(foot)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(300)
        self.wait.timeout.connect(self._search)
        return page

    def show_back(self, job: dict[str, Any]) -> None:
        if not os.path.isdir(place(job)):
            toast(self, "There are no copies yet" if not job.get("last") else "The drive is not there")
            return
        self.job = job
        self.stack.setCurrentIndex(2)
        self.find.clear()
        self._search()
        self.find.setFocus()

    def _search(self) -> None:
        self.wait.stop()
        self.round += 1
        turn, words, job = self.round, self.find.text(), self.job
        self.told_.setText("Looking...")

        def work() -> None:
            rows = versions(job, words)
            with contextlib.suppress(RuntimeError):
                self.post.found.emit(turn, rows)

        win.in_background(work)

    def _found(self, turn: int, rows: list[Any]) -> None:
        if turn != self.round:
            return
        self.tree.clear()
        for moment, name, path, facts in rows:
            item = QTreeWidgetItem([name, "The newest copy" if not moment else "Before " + when(datetime.strptime(moment, "%Y-%m-%d %H-%M-%S").timestamp()) if len(moment) == 19 else moment, when(facts.st_mtime), size(facts.st_size)])
            item.setData(0, Qt.ItemDataRole.UserRole, (name, path))
            item.setToolTip(0, name)
            self.tree.addTopLevelItem(item)
        self.told_.setText("Double-click one to look at it." if len(rows) < 400 else "These are the first 400. Type more of the name.") if rows else self.told_.setText("Nothing with that name.")

    def _back(self) -> None:
        chosen = [item.data(0, Qt.ItemDataRole.UserRole) for item in self.tree.selectedItems()]
        if not chosen:
            toast(self, "Click the files first")
            return
        job, good, bad = self.job, [], ""
        for name, path in chosen:
            try:
                good.append(bring_back(job, name, path))
            except OSError as error:
                bad = str(error.strerror)
        self.told_.setText((f"Back in {os.path.dirname(good[-1])}" if len(good) == 1 else f"{len(good)} are back") if good else "")
        if bad:
            toast(self, f"Not all of them came back: {bad}")
