"""Rename files: changes many names at once, with a live preview and an undo."""

import os
import re
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QIntValidator
from PyQt6.QtWidgets import QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Combo, NebulaWindow, Switch, button, label, toast

STYLES = ("Keep as it is", "lowercase", "UPPERCASE", "Capitalize words")
DIGITS = (("01, 02... (2 digits)", 2), ("001, 002... (3 digits)", 3), ("0001, 0002... (4 digits)", 4), ("1, 2... (no padding)", 0))
BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED = re.compile(r"^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?$", re.I)


def new_name(name: str, rule: dict[str, Any], number: int | None) -> str:
    """One new name from one old name and the rule."""
    stem, old_ext = os.path.splitext(name)
    find = str(rule.get("find", ""))
    if find:
        replace = str(rule.get("replace", ""))
        if rule.get("match_case"):
            stem = stem.replace(find, replace)
        else:
            stem = re.sub(re.escape(find), lambda _: replace, stem, flags=re.I)
    style = str(rule.get("style", STYLES[0]))
    if style == "lowercase":
        stem = stem.lower()
    elif style == "UPPERCASE":
        stem = stem.upper()
    elif style == "Capitalize words":
        stem = " ".join(part[:1].upper() + part[1:].lower() for part in stem.split(" "))
    stem = f"{rule.get('prefix', '')}{stem}{rule.get('suffix', '')}"
    if number is not None:
        digits = int(rule.get("digits", 0) or 0)
        stem += f"{number:0{digits}d}" if digits > 0 else str(number)
    extension = str(rule.get("extension", "")).strip()
    if extension:
        ext = "." + extension.lstrip(".")
    else:
        ext = old_ext
    return stem + ext


def check(pairs: list[tuple[str, str]], existing: set[str] | list[str] | tuple[str, ...] = ()) -> str:
    """Empty when every changed name is safe, otherwise what is wrong."""
    known = list(existing)
    changed = [(old, new) for old, new in pairs if old != new]
    seen: dict[str, str] = {}
    for old, new in changed:
        if not new or new in (".", ".."):
            return "A new name would be empty. Check the find and replace."
        if BAD.search(new):
            return 'A name cannot contain any of: < > : " / \\ | ? *'
        if new.endswith((" ", ".")):
            return "A name cannot end with a space or a dot."
        if RESERVED.match(new):
            return f'"{new}" is a reserved name on Windows. Choose another.'
        if len(new.encode("utf-8")) > 255:
            return f'"{new}" is too long for a filename.'
        key = new.casefold()
        if key in seen:
            return f'Two files would both be called "{new}". Change the rule.'
        seen[key] = old
        if any(other != old and other.casefold() == key for other in known):
            return f'"{new}" already exists in this folder. Change the rule or move that file.'
    return ""


def plan(names: list[str], rule: dict[str, Any]) -> tuple[list[tuple[str, str]], str]:
    ordered = sorted(names, key=str.casefold)
    start = int(rule.get("start", 1) or 1)
    numbered = bool(rule.get("number"))
    pairs = [(name, new_name(name, rule, start + i if numbered else None)) for i, name in enumerate(ordered)]
    return pairs, check(pairs, ordered)


def move(folder: str, old: str, new: str) -> None:
    source = os.path.join(folder, old)
    target = os.path.join(folder, new)
    if old != new and old.casefold() == new.casefold():
        os.replace(source, target)
    else:
        os.rename(source, target)


def toggled(switch: Switch, text: str) -> QWidget:
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(8)
    row.addWidget(switch)
    row.addWidget(label(text))
    row.addStretch(1)
    return box


class Rename(NebulaWindow):
    app_name, app_code = "Rename files", "\ue8ac"

    def __init__(self, rest: str = ""):
        super().__init__("Rename files", (820, 730), (620, 580))
        self.setAcceptDrops(True)
        self.folder, self.mode = "", "folder"
        self.names: list[str] = []
        self.pairs: list[tuple[str, str]] = []
        self.problem = ""
        self.last: list[tuple[str, str]] = []
        self.last_folder = ""
        self.quiet = False
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.choose = button("Choose a folder...", self._pick_folder)
        top.addWidget(self.choose)
        self.open_folder = button("Open folder", self._open_folder)
        self.open_folder.setEnabled(False)
        top.addWidget(self.open_folder)
        top.addStretch(1)
        room.addLayout(top)

        folder_card = QFrame()
        folder_card.setObjectName("card")
        inside = QVBoxLayout(folder_card)
        inside.setContentsMargins(18, 12, 18, 12)
        inside.setSpacing(4)
        self.folder_label = label("Drop a folder here, or choose one", "h2", True)
        inside.addWidget(self.folder_label)
        self.folder_info = label("Files in one folder can be renamed together. Nothing is changed until you press Rename them.", "dim", True)
        inside.addWidget(self.folder_info)
        room.addWidget(folder_card)

        form = QFrame()
        form.setObjectName("card")
        grid = QGridLayout(form)
        grid.setContentsMargins(18, 12, 18, 12)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Text to find")
        self.find.setAccessibleName("Text to find")
        self.replace = QLineEdit()
        self.replace.setPlaceholderText("Replace it with")
        self.replace.setAccessibleName("Replace with")
        self.prefix = QLineEdit()
        self.prefix.setPlaceholderText("Add at the start")
        self.prefix.setAccessibleName("Add before the name")
        self.suffix = QLineEdit()
        self.suffix.setPlaceholderText("Add at the end")
        self.suffix.setAccessibleName("Add after the name")
        self.extension = QLineEdit()
        self.extension.setPlaceholderText("Leave empty to keep it")
        self.extension.setAccessibleName("New extension")
        self.case_style = Combo()
        self.case_style.setAccessibleName("Letter case")
        for name in STYLES:
            self.case_style.addItem(name)
        grid.addWidget(label("Find", "dim"), 0, 0)
        grid.addWidget(self.find, 0, 1)
        grid.addWidget(label("Replace with", "dim"), 0, 2)
        grid.addWidget(self.replace, 0, 3)
        grid.addWidget(label("Add before", "dim"), 1, 0)
        grid.addWidget(self.prefix, 1, 1)
        grid.addWidget(label("Add after", "dim"), 1, 2)
        grid.addWidget(self.suffix, 1, 3)
        grid.addWidget(label("New extension", "dim"), 2, 0)
        grid.addWidget(self.extension, 2, 1)
        grid.addWidget(label("Letter case", "dim"), 2, 2)
        grid.addWidget(self.case_style, 2, 3)

        self.match_case = Switch(False)
        self.match_case.setAccessibleName("Match capitals exactly")
        grid.addWidget(toggled(self.match_case, "Match capitals exactly"), 3, 0, 1, 2)
        self.number = Switch(False)
        self.number.setAccessibleName("Number them")
        grid.addWidget(toggled(self.number, "Number them"), 3, 2, 1, 2)
        grid.addWidget(label("Start at", "dim"), 4, 0)
        self.start = QLineEdit("1")
        self.start.setValidator(QIntValidator(0, 999999, self))
        self.start.setAccessibleName("Start number")
        self.start.setMaximumWidth(110)
        grid.addWidget(self.start, 4, 1)
        grid.addWidget(label("Digits", "dim"), 4, 2)
        self.digits = Combo()
        self.digits.setAccessibleName("Number of digits")
        for title, value in DIGITS:
            self.digits.addItem(title, value)
        grid.addWidget(self.digits, 4, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        room.addWidget(form)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(label("Preview", "h3"))
        head.addStretch(1)
        self.summary = label("", "dim")
        head.addWidget(self.summary)
        room.addLayout(head)

        area = QScrollArea()
        area.setWidgetResizable(True)
        holder = QWidget()
        self.preview_layout = QVBoxLayout(holder)
        self.preview_layout.setContentsMargins(4, 2, 8, 2)
        self.preview_layout.setSpacing(4)
        area.setWidget(holder)
        area.setMinimumHeight(150)
        room.addWidget(area, 1)

        self.problem_label = label("", "warn", True)
        self.problem_label.hide()
        room.addWidget(self.problem_label)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.said = label("", "dim", True)
        foot.addWidget(self.said, 1)
        self.undo = button("Undo last rename", self._undo)
        self.undo.hide()
        foot.addWidget(self.undo)
        self.rename_go = button("Rename them", self._rename, "main")
        self.rename_go.setEnabled(False)
        foot.addWidget(self.rename_go)
        room.addLayout(foot)

        self.body.addLayout(room, 1)
        self.find.textChanged.connect(self._changed)
        self.replace.textChanged.connect(self._changed)
        self.prefix.textChanged.connect(self._changed)
        self.suffix.textChanged.connect(self._changed)
        self.extension.textChanged.connect(self._changed)
        self.case_style.currentIndexChanged.connect(self._changed)
        self.match_case.changed.connect(self._changed)
        self.number.changed.connect(self._number_changed)
        self.start.textChanged.connect(self._changed)
        self.digits.currentIndexChanged.connect(self._changed)
        self.start.setEnabled(False)
        self.digits.setEnabled(False)
        self._refresh()
        if rest:
            QTimer.singleShot(0, lambda: self._take_rest(rest))

    def go(self, rest: str) -> None:
        self._take_rest(rest)

    def _take_rest(self, rest: str) -> None:
        if os.path.isdir(rest):
            self.take_folder(rest)
        elif os.path.isfile(rest):
            self.take_files([rest])

    def _pick_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "A folder of files to rename", win.known_folder("Documents"))
        if path:
            self.take_folder(path)

    def _open_folder(self) -> None:
        if self.folder and os.path.isdir(self.folder):
            win.open_it(self.folder)

    def _scan(self, folder: str) -> list[str]:
        try:
            names = [entry.name for entry in os.scandir(folder) if entry.is_file()]
        except OSError:
            return []
        return sorted(names, key=str.casefold)

    def take_folder(self, path: str) -> None:
        if not os.path.isdir(path):
            toast(self, "That is not a folder")
            return
        names = self._scan(path)
        self._set_folder(path, names, "folder")

    def take_files(self, paths: list[str]) -> None:
        paths = [one for one in paths if os.path.isfile(one)]
        if not paths:
            toast(self, "No files to rename")
            return
        folder = os.path.dirname(os.path.abspath(paths[0]))
        if any(os.path.dirname(os.path.abspath(one)) != folder for one in paths[1:]):
            toast(self, "Drop files from one folder at a time")
            return
        self._set_folder(folder, [os.path.basename(one) for one in paths], "files")

    def _set_folder(self, folder: str, names: list[str], mode: str) -> None:
        self.folder, self.mode = folder, mode
        self.names = sorted(set(names), key=str.casefold)
        self.last, self.last_folder = [], ""
        self.undo.hide()
        self.open_folder.setEnabled(True)
        self.folder_label.setText(os.path.basename(folder) or folder)
        self.folder_label.setToolTip(folder)
        self.folder_info.setText(f"{len(self.names)} {'file' if len(self.names) == 1 else 'files'}  \u00b7  {folder}")
        self.folder_info.setToolTip(folder)
        self.said.setText("")
        self._refresh()

    def _number_changed(self, _: Any = False) -> None:
        on = self.number.on
        self.start.setEnabled(on)
        self.digits.setEnabled(on)
        self._changed()

    def _rule(self) -> dict[str, Any]:
        start_text = self.start.text().strip()
        try:
            start = int(start_text)
        except ValueError:
            start = 1
        return {
            "find": self.find.text(),
            "replace": self.replace.text(),
            "match_case": self.match_case.on,
            "prefix": self.prefix.text(),
            "suffix": self.suffix.text(),
            "style": self.case_style.currentText(),
            "extension": self.extension.text(),
            "number": self.number.on,
            "start": max(0, start),
            "digits": int(self.digits.currentData() or 0),
        }

    def _changed(self, *_: Any) -> None:
        if self.quiet:
            return
        self.said.setText("")
        self._refresh()

    def _clear_preview(self) -> None:
        while self.preview_layout.count():
            item = self.preview_layout.takeAt(0)
            if widget := item.widget():
                widget.deleteLater()

    def _refresh(self) -> None:
        if not self.folder:
            self._clear_preview()
            self.summary.setText("")
            self.problem_label.hide()
            self.rename_go.setEnabled(False)
            return
        rule = self._rule()
        pairs, problem = plan(self.names, rule)
        if rule["number"] and not self.start.text().strip().isdigit():
            problem = "Type a whole number to start from, like 1."
        self.pairs, self.problem = pairs, problem
        changed = [(old, new) for old, new in pairs if old != new]
        if not self.names:
            self.summary.setText("No files here to rename")
        elif not changed:
            self.summary.setText(f"{len(self.names)} {'file' if len(self.names) == 1 else 'files'}. Nothing will change yet.")
        else:
            self.summary.setText(f"{len(self.names)} {'file' if len(self.names) == 1 else 'files'}: {len(changed)} will be renamed.")
        self.rename_go.setEnabled(bool(changed) and not problem)
        self.problem_label.setText(problem)
        self.problem_label.setVisible(bool(problem))

        self._clear_preview()
        if not pairs:
            self.preview_layout.addWidget(label("Choose a folder to see a preview of the new names.", "dim", True))
        else:
            for old, new in pairs[:150]:
                row = QWidget()
                line = QHBoxLayout(row)
                line.setContentsMargins(0, 0, 0, 0)
                line.setSpacing(8)
                before = label(old, "dim")
                before.setToolTip(old)
                arrow = label("→", "dim")
                after = label(new, "" if old != new else "dim")
                after.setToolTip(new)
                line.addWidget(before, 1)
                line.addWidget(arrow)
                line.addWidget(after, 1)
                self.preview_layout.addWidget(row)
            if len(pairs) > 150:
                self.preview_layout.addWidget(label(f"... and {len(pairs) - 150} more files", "dim"))
            self.preview_layout.addStretch(1)

    def _rename(self) -> None:
        if not self.folder or not self.pairs or self.problem:
            return
        changed = [(old, new) for old, new in self.pairs if old != new]
        if not changed:
            toast(self, "Nothing to rename")
            return
        for old, new in changed:
            if not os.path.isfile(os.path.join(self.folder, old)):
                self.said.setText(f'"{old}" is no longer there. The preview was refreshed.')
                self._rescan()
                return
            if old.casefold() != new.casefold() and os.path.exists(os.path.join(self.folder, new)):
                self.said.setText(f'"{new}" already exists now. Nothing was renamed.')
                self._rescan()
                return
        done: list[tuple[str, str]] = []
        error = ""
        for old, new in changed:
            try:
                move(self.folder, old, new)
            except OSError as problem:
                error = f'Could not rename "{old}": {problem.strerror or problem}'
                break
            done.append((old, new))
        if done:
            self.last, self.last_folder = done, self.folder
            self.undo.show()
            mapping = dict(done)
            if self.mode == "folder":
                self._rescan()
            else:
                self.names = sorted((mapping.get(name, name) for name in self.names), key=str.casefold)
                self._refresh()
        if error:
            suffix = f" The first {len(done)} were renamed; Undo puts them back." if done else ""
            self.said.setText(error + suffix)
        else:
            how = "file" if len(done) == 1 else "files"
            self.said.setText(f"Renamed {len(done)} {how}. Undo is there if you change your mind.")

    def _rescan(self) -> None:
        if not self.folder:
            return
        if not os.path.isdir(self.folder):
            self.said.setText("That folder is no longer there.")
            return
        if self.mode == "folder":
            self.names = self._scan(self.folder)
        else:
            self.names = sorted((name for name in self.names if os.path.isfile(os.path.join(self.folder, name))), key=str.casefold)
        self._refresh()

    def _undo(self) -> None:
        if not self.last:
            return
        folder = self.last_folder or self.folder
        for old, new in self.last:
            if os.path.exists(os.path.join(folder, old)):
                self.said.setText(f'Can\'t undo: "{old}" is already there. Nothing was changed.')
                return
        restored: list[tuple[str, str]] = []
        error = ""
        for old, new in reversed(self.last):
            try:
                move(folder, new, old)
            except OSError as problem:
                error = f'Could not put "{new}" back: {problem.strerror or problem}'
                break
            restored.append((old, new))
        put_back = set(restored)
        self.last = [pair for pair in self.last if pair not in put_back]
        if not self.last:
            self.undo.hide()
        if folder == self.folder:
            mapping = {new: old for old, new in restored}
            if not error and self.mode == "folder":
                self._rescan()
            else:
                self.names = sorted((mapping.get(name, name) for name in self.names), key=str.casefold)
                self._refresh()
        if error:
            suffix = f" The first {len(restored)} were put back." if restored else ""
            self.said.setText(error + suffix)
        else:
            how = "name" if len(restored) == 1 else "names"
            self.said.setText(f"Put {len(restored)} {how} back.")

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()

    def dropEvent(self, a0: Any) -> None:
        local = [url.toLocalFile() for url in a0.mimeData().urls() if url.isLocalFile()]
        if not local:
            return
        if len(local) == 1 and os.path.isdir(local[0]):
            self.take_folder(local[0])
            return
        files = [one for one in local if os.path.isfile(one)]
        if files:
            self.take_files(files)
        elif local and os.path.isdir(local[0]):
            self.take_folder(local[0])
