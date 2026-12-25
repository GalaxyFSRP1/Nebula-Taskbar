"""Puts the files of a full folder into folders. You see where everything goes first, and one button takes it all back."""

import os
import re
import time
from typing import Any

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.backup import size
from nebula_apps.look import Ask, Combo, NebulaWindow, Switch, art, button, label, mark, read_json, toast, write_json

KINDS: tuple[tuple[str, str, str], ...] = (
    ("Pictures", "\ue91b", "jpg jpeg png gif webp bmp tif tiff heic heif avif svg ico psd raw cr2 nef arw dng xcf kra"),
    ("Videos", "\ue714", "mp4 mkv avi mov webm wmv m4v mpg mpeg flv ts 3gp srt"),
    ("Music", "\ue8d6", "mp3 wav flac ogg opus m4a aac wma aiff mid midi"),
    ("Documents", "\ue8a5", "pdf doc docx odt rtf txt md xls xlsx ods csv ppt pptx odp epub mobi tex pages numbers key eml msg ics"),
    ("Archives", "\uec05", "zip rar 7z tar gz xz bz2 tgz zst cab"),
    ("Programs", "\ue756", "exe msi msix msixbundle appx appxbundle appimage deb rpm flatpakref jar apk dmg pkg run"),
    ("Discs", "\ue7f8", "iso img vhd vhdx vmdk ova qcow2"),
    ("Fonts", "\ue8d2", "ttf otf woff woff2"),
    ("Code", "\ue943", "py js ts tsx jsx html htm css json xml yaml yml toml c cpp h cs java go rs php rb sh ps1 bat cmd sql ipynb"),
    ("3D and models", "\ue7f8", "stl obj 3mf step stp blend fbx gltf glb gcode"),
)
KIND = {end: name for name, _, ends in reversed(KINDS) for end in ends.split()}  # .ts is a video, as it was there first
# Never touched: half downloads, links and the notes the system keeps for itself
LEAVE = {"crdownload", "part", "partial", "download", "opdownload", "tmp", "temp", "aria2", "!ut", "lnk", "url", "desktop", "ini", "db", "ds_store"}
AGES = (("All of them", 0), ("Older than a day", 1), ("Older than a week", 7), ("Older than a month", 30))
WAYS = (("Folders by kind", "kind"), ("Folders by month", "month"), ("By kind, then by year", "year"))
OLD_AS = 3  # so many times can be taken back
_bad = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def settings() -> dict[str, Any]:
    found = read_json(art("tidy.json"), {})
    found = found if isinstance(found, dict) else {}
    rules = [(str(r[0])[:80], str(r[1])[:80]) for r in found.get("rules") or [] if isinstance(r, list) and len(r) == 2] if isinstance(found.get("rules"), list) else []
    back = [b for b in found.get("back") or [] if isinstance(b, dict) and isinstance(b.get("moves"), list)] if isinstance(found.get("back"), list) else []
    return {
        "folder": str(found.get("folder") or ""),
        "way": found.get("way") if found.get("way") in ("kind", "month", "year") else "kind",
        "age": found.get("age") if found.get("age") in (0, 1, 7, 30) else 0,
        "auto": found.get("auto") is True,
        "last": found.get("last") if isinstance(found.get("last"), (int, float)) else 0,
        "rules": rules,
        "back": back[:OLD_AS],
    }


def keep(**new: Any) -> None:
    write_json(art("tidy.json"), {**settings(), **new})


def folder_of(facts: dict[str, Any]) -> str:
    return facts["folder"] or win.known_folder("Downloads")


def clean(name: str) -> str:
    """A name a folder may have, also "Bills/2026" with a folder inside."""
    parts = [_bad.sub("", p).strip(" .") for p in re.split(r"[/\\]", name)]
    return os.path.join(*[p for p in parts if p]) if any(parts) else ""


def allowed(folder: str) -> str:
    """Why this folder is better left alone, or nothing. Sorting the files of a program would break it."""
    full = os.path.normcase(os.path.realpath(folder))
    if not os.path.isdir(full):
        return "This folder is not there."
    home = os.path.normcase(os.path.realpath(os.path.expanduser("~")))
    if os.path.dirname(full) == full or full == home or home.startswith(full + os.sep):
        return "This folder has your whole PC or your whole home in it. Choose one inside, like Downloads."
    parts = {p.lower() for p in full.split(os.sep)}
    if parts & {"windows", "program files", "program files (x86)", "programdata", "appdata", ".config", ".local", "steamapps"} or full.startswith(("/usr/", "/etc", "/bin", "/lib", "/opt", "/boot", "/var/lib")):
        return "This folder belongs to the system or to a program. Moving its files would break things."
    if any(os.path.exists(os.path.join(full, sign)) for sign in (".git", "package.json", "pyproject.toml", "Cargo.toml", "CMakeLists.txt")):
        return "This folder is a program somebody is writing. Its files have to stay together."
    return ""


def plan(folder: str, way: str = "kind", age: int = 0, rules: Any = ()) -> list[tuple[str, str, int]]:
    """What goes where: (name, folder inside, bytes). Folders stay as they are, and so does what is hidden or still loading."""
    found, now = [], time.time()
    with os.scandir(folder) as entries:
        for entry in entries:
            name = entry.name
            end = name.rpartition(".")[2].lower() if "." in name else ""
            try:
                if name.startswith((".", "~$")) or end in LEAVE or not entry.is_file(follow_symlinks=False):
                    continue
                facts = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            # A file of the last two minutes may still be written
            if win.is_hidden(facts) or now - facts.st_mtime < max(120, age * 86400):
                continue
            if age and now - max(facts.st_mtime, facts.st_ctime) < age * 86400:
                continue  # downloads often keep the old date of the website
            place = next((clean(to) for word, to in rules if word.strip() and word.lower().strip() in name.lower() and clean(to)), "")
            if not place:
                when = time.localtime(facts.st_mtime)
                kind = KIND.get(end, "Other")
                place = time.strftime("%Y-%m", when) if way == "month" else os.path.join(kind, str(when.tm_year)) if way == "year" else kind
            found.append((name, place, facts.st_size))
    return sorted(found, key=lambda f: (f[1].lower(), f[0].lower()))


def _free(path: str) -> str:
    if not os.path.lexists(path):
        return path
    head, tail = os.path.splitext(path)
    return next(p for n in range(2, 100_000) if not os.path.lexists(p := f"{head} ({n}){tail}"))


def move(folder: str, rows: list[tuple[str, str, int]]) -> tuple[int, list[str]]:
    """Moves them and remembers it. Nothing is ever written over."""
    moves, wrong, made = [], [], []
    try:
        for name, place, _ in rows:
            target = os.path.join(folder, place)
            try:
                if not os.path.isdir(target):
                    deep = target
                    while not os.path.isdir(deep):
                        made.append(deep)
                        deep = os.path.dirname(deep)
                    os.makedirs(target, exist_ok=True)
                source, new = os.path.join(folder, name), _free(os.path.join(target, name))
                os.rename(source, new)
                moves.append([os.path.relpath(new, folder), name])
            except OSError:
                wrong.append(name)  # open in a program, or not ours
    finally:
        if moves:
            keep(back=[{"folder": folder, "when": time.time(), "moves": moves, "made": sorted({os.path.relpath(m, folder) for m in made if os.path.isdir(m)}, key=len, reverse=True)}, *settings()["back"]][:OLD_AS])
    return len(moves), wrong


def undo() -> tuple[int, int]:
    """The last time taken back: how many came back, and how many could not."""
    back = settings()["back"]
    if not back:
        return 0, 0
    last, came, lost = back[0], 0, 0
    folder = str(last.get("folder"))
    for row in reversed(last["moves"]):
        try:
            now, old = os.path.join(folder, str(row[0])), _free(os.path.join(folder, str(row[1])))
            os.rename(now, old)
            came += 1
        except (OSError, IndexError):
            lost += 1
    for made in last.get("made") or []:
        try:
            os.rmdir(os.path.join(folder, str(made)))  # only when it is empty
        except OSError:
            pass
    keep(back=back[1:])
    return came, lost


def look() -> str:
    """From the hub, now and then: tidies once a day when you want that. Gives the text for a card."""
    facts = settings()
    if not facts["auto"] or time.time() - facts["last"] < 86400 and facts["last"] <= time.time():
        return ""
    keep(last=time.time())
    folder = folder_of(facts)
    if allowed(folder):
        return ""
    try:
        count, _ = move(folder, plan(folder, facts["way"], facts["age"] or 7, facts["rules"]))
    except OSError:
        return ""
    return f"{count} file{'' if count == 1 else 's'} in {os.path.basename(folder)} went into folders" if count else ""


class Got(QObject):
    done = pyqtSignal(int, list, str)


class Tidy(NebulaWindow):
    app_name, app_code = "Tidy", "\uec05"

    def __init__(self, rest: str = ""):
        super().__init__("Tidy", (900, 660), (640, 440))
        self.facts = settings()
        self.rows: list[tuple[str, str, int]] = []
        self.off: set[str] = set()
        self.run_ = 0
        self.got = Got(self)
        self.got.done.connect(self._found)
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(10)
        line = QHBoxLayout()
        line.setSpacing(6)
        self.places = [(button(name, lambda n=name: self.choose(win.known_folder(n)), "nav"), win.known_folder(name)) for name in ("Downloads", "Desktop", "Documents")]
        for made, _ in self.places:
            line.addWidget(made)
        line.addWidget(button("Another folder...", self.ask_folder))
        line.addStretch(1)
        room.addLayout(line)
        line = QHBoxLayout()
        line.setSpacing(6)
        self.said = label("", "dim", True)
        line.addWidget(self.said, 1)
        self.way, self.age = Combo(), Combo()
        for box, rows, key in ((self.way, WAYS, "way"), (self.age, AGES, "age")):
            for name, value in rows:
                box.addItem(name, value)
            box.setCurrentIndex(max(0, box.findData(self.facts[key])))
            box.currentIndexChanged.connect(lambda _, box=box, key=key: self.set(key, box.currentData()))
            line.addWidget(box)
        room.addLayout(line)
        area = QScrollArea()
        area.setWidgetResizable(True)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 8, 0)
        self.list.setSpacing(8)
        area.setWidget(holder)
        room.addWidget(area, 1)
        self.rules = QVBoxLayout()
        self.rules.setSpacing(4)
        room.addLayout(self.rules)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.auto = Switch(self.facts["auto"])
        self.auto.changed.connect(self._auto)
        foot.addWidget(self.auto)
        foot.addWidget(label("Do this once a day by itself, with files older than a week", "dim", True), 1)
        self.back = button("Take it back", self.undo, "", "The last time you tidied")
        self.start = button("Tidy up", self.tidy, "main")
        foot.addWidget(self.back)
        foot.addWidget(self.start)
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self.go(rest)

    def go(self, rest: str) -> None:
        rest = rest.strip().strip('"')
        if os.path.isdir(rest):
            self.choose(rest)
        else:
            self.fresh()

    def set(self, key: str, value: Any) -> None:
        keep(**{key: value})
        self.fresh()

    def choose(self, folder: str) -> None:
        self.off = set()
        self.set("folder", folder)

    def ask_folder(self) -> None:
        if folder := QFileDialog.getExistingDirectory(self, "Which folder?", folder_of(self.facts)):
            self.choose(os.path.normpath(folder))

    def _auto(self, on: bool) -> None:
        keep(auto=on, last=time.time() if on else 0)  # not at once: the first time is tomorrow
        if on:
            toast(self, f"{os.path.basename(folder_of(settings()))} stays tidy from tomorrow on")

    # ---- what goes where

    def fresh(self) -> None:
        self.facts = settings()
        folder = folder_of(self.facts)
        for made, place in self.places:
            mark(made, os.path.normcase(place) == os.path.normcase(folder))
        self.back.setEnabled(bool(self.facts["back"]))
        self._show_rules()
        self.run_ += 1
        self.said.setText("Looking...")
        mine, facts = self.run_, self.facts

        def run() -> None:
            wrong, rows = allowed(folder), []
            try:
                rows = [] if wrong else plan(folder, facts["way"], facts["age"], facts["rules"])
            except OSError:
                wrong = "This folder cannot be read."
            try:
                self.got.done.emit(mine, rows, wrong)
            except RuntimeError:
                pass  # the window is closed

        win.in_background(run)

    def _found(self, mine: int, rows: list[tuple[str, str, int]], wrong: str) -> None:
        if mine != self.run_:
            return
        self.rows = rows
        while item := self.list.takeAt(0):
            if made := item.widget():
                made.hide()
                made.deleteLater()
        groups: dict[str, list[tuple[str, str, int]]] = {}
        for row in rows:
            groups.setdefault(row[1], []).append(row)
        signs = {name: code for name, code, _ in KINDS}
        for place, inside in groups.items():
            card = QFrame()
            card.setObjectName("card")
            line = QHBoxLayout(card)
            line.setContentsMargins(14, 10, 14, 10)
            line.setSpacing(12)
            box = QCheckBox()
            box.setChecked(place not in self.off)
            box.setAccessibleName(place)
            box.toggled.connect(lambda on, place=place: self._turn(place, on))
            line.addWidget(box)
            line.addWidget(label(signs.get(place.split(os.sep)[0], "\ue8b7"), "icon"))
            words = QVBoxLayout()
            words.setSpacing(1)
            words.addWidget(label(place.replace(os.sep, " / "), "title"))
            names = label("", "dim")
            text = ", ".join(r[0] for r in inside[:12])
            names.setText(text[:88] + ("..." if len(text) > 88 or len(inside) > 12 else ""))
            names.setToolTip("\n".join(r[0] for r in inside[:40]) + (f"\nand {len(inside) - 40} more" if len(inside) > 40 else ""))
            words.addWidget(names)
            line.addLayout(words, 1)
            line.addWidget(label(f"{len(inside)} file{'' if len(inside) == 1 else 's'}\n{size(sum(r[2] for r in inside))}", "dim"))
            self.list.addWidget(card)
        if wrong or not rows:
            self.list.addSpacing(40)
            for text, kind in ((wrong or "This folder is tidy", "h2"), ("" if wrong else "There is no single file in it that has to go anywhere.", "dim")):
                line_ = label(text, kind, True)
                line_.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.list.addWidget(line_)
        self.list.addStretch(1)
        self._count()

    def _turn(self, place: str, on: bool) -> None:
        (self.off.discard if on else self.off.add)(place)
        self._count()

    def _count(self) -> None:
        go = [r for r in self.rows if r[1] not in self.off]
        into = len({r[1] for r in go})
        said = f"{len(go)} {'file goes' if len(go) == 1 else 'files go'} into {into} {'folder' if into == 1 else 'folders'} inside it. Nothing is deleted."
        self.said.setText(folder_of(self.facts) + (f"\n{said}" if go else ""))
        self.start.setEnabled(bool(go))

    # ---- your own rules

    def _show_rules(self) -> None:
        while item := self.rules.takeAt(0):
            if made := item.widget():
                made.hide()
                made.deleteLater()
        for index, (word, to) in enumerate(self.facts["rules"]):
            box = QWidget()
            line = QHBoxLayout(box)
            line.setContentsMargins(4, 0, 0, 0)
            line.addWidget(label(f"Names with \u201c{word}\u201d go to {to}", "", True), 1)
            line.addWidget(button("\ue74d", lambda index=index: self.set("rules", [r for n, r in enumerate(self.facts["rules"]) if n != index]), "tool", "Remove this rule"))
            self.rules.addWidget(box)
        box = QWidget()
        line = QHBoxLayout(box)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(6)
        self.word, self.to = QLineEdit(), QLineEdit()
        self.word.setPlaceholderText("Your rule: names with, like invoice")
        self.to.setPlaceholderText("go to the folder, like Bills")
        self.to.returnPressed.connect(self.add_rule)
        line.addWidget(self.word, 1)
        line.addWidget(self.to, 1)
        line.addWidget(button("Add", self.add_rule))
        self.rules.addWidget(box)

    def add_rule(self) -> None:
        word, to = self.word.text().strip(), clean(self.to.text())
        if word and to:
            self.set("rules", [*self.facts["rules"], (word, to)])
        else:
            toast(self, "A rule needs a word and a folder")

    # ---- doing it

    def tidy(self) -> None:
        folder = folder_of(self.facts)
        count, wrong = move(folder, [r for r in self.rows if r[1] not in self.off])
        self.fresh()
        if wrong:
            Ask(self, f"{count} files moved, {len(wrong)} stayed", "They are open in a program, or not yours:\n" + "\n".join(wrong[:8]), [("OK", None)])
        else:
            toast(self, f"{count} files are in their folders now")

    def undo(self) -> None:
        came, lost = undo()
        self.fresh()
        toast(self, f"{came} files are back" + (f", {lost} were moved or deleted since" if lost else ""))
