"""Regex lab: try a regular expression on your own text, see every match light up, and replace with groups."""

import os
import re
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QTextCursor, QTextFormat
from PyQt6.QtWidgets import QApplication, QCheckBox, QHBoxLayout, QLineEdit, QPlainTextEdit, QTextEdit, QVBoxLayout

from nebula_apps.look import Combo, NebulaWindow, art, button, label, look, read_json, toast, write_json

DATA = "regex.json"
MOST = 1_500_000  # letters
MAX_HITS = 500
FLAGS = (("i", "Ignore case"), ("m", "^ and $ on every line"), ("s", "Dot matches new lines"), ("x", "Spaces in the pattern are ignored"))
PRESETS: tuple[tuple[str, str, str], ...] = (
    ("Email addresses", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "Write to Sam at sam@example.com or help@nebula.test today."),
    ("Web links", r"https?://[^\s<>\"']+", "Read more at https://example.com/guide and http://test.org/a?b=1."),
    ("Dates (2026-12-25)", r"\b\d{4}-\d{2}-\d{2}\b", "The first draft was 2025-01-09 and the release is 2026-12-25."),
    ("Times (24 hour)", r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b", "Breakfast at 8:15, lunch at 12:30 and the train at 19:05."),
    ("Hex colours", r"#[0-9A-Fa-f]{6}\b", "The bar uses #2eb4ff, #8a5ae0 and #ff2a55, with #fff as white."),
    ("IPv4 addresses", r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "The router is 192.168.1.1 and the server is 10.0.0.24."),
    ("Words with digits", r"\b[A-Za-z]+\d+[A-Za-z0-9]*\b", "Build 42, version v13, MP3, Q4 and plain words."),
)


def flags_of(letters: str) -> int:
    bits = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL, "x": re.VERBOSE}
    value = 0
    for letter in letters:
        value |= bits.get(letter, 0)
    return value


def scan(pattern: str, flags: str, text: str, limit: int = MAX_HITS) -> tuple[list[dict[str, Any]], str]:
    """Every match in text, up to limit. Returns (matches, error text). No pattern is no matches and no error."""
    if not pattern:
        return [], ""
    try:
        made = re.compile(pattern, flags_of(flags))
    except re.error as error:
        place = f" at position {error.pos}" if error.pos is not None else ""
        return [], f"{error.msg}{place}"
    found: list[dict[str, Any]] = []
    try:
        for match in made.finditer(text):
            if len(found) >= limit:
                break
            groups = tuple(value if value is not None else "" for value in match.groups())
            named = {name: (value if value is not None else "") for name, value in match.groupdict().items()}
            found.append({"start": match.start(), "end": match.end(), "text": match.group(0), "groups": groups, "named": named})
    except (re.error, RuntimeError) as error:
        return [], str(error)
    return found, ""


def replace_all(pattern: str, flags: str, text: str, replacement: str) -> tuple[str, int]:
    """Puts replacement in for every match. \\1 and \\g<name> stand for groups. Raises ValueError with a friendly message."""
    if not pattern:
        raise ValueError("Type a pattern first")
    try:
        made = re.compile(pattern, flags_of(flags))
        result, count = made.subn(replacement, text)
    except re.error as error:
        place = f" at position {error.pos}" if error.pos is not None else ""
        raise ValueError(f"{error.msg}{place}") from error
    return result, count


def short(text: str, most: int = 70) -> str:
    one = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n").replace("\t", "\\t")
    return one if len(one) <= most else one[: most - 1] + "…"


def qt_at(text: str, index: int) -> int:
    """Qt counts text in UTF-16 units, Python counts letters. This turns one into the other."""
    return len(text[:index].encode("utf-16-le")) // 2


def describe(hits: list[dict[str, Any]]) -> str:
    if not hits:
        return ""
    lines: list[str] = []
    for number, one in enumerate(hits[:200], 1):
        lines.append(f"{number}. {short(one['text'])!r}   at {one['start']} to {one['end']}")
        bits = [f"group {i + 1} = {short(value, 40)!r}" for i, value in enumerate(one["groups"])]
        bits += [f"{name} = {short(value, 40)!r}" for name, value in one["named"].items()]
        if bits:
            lines.append("    " + "   ".join(bits))
    if len(hits) > 200:
        lines.append(f"… and {len(hits) - 200} more shown in the count above")
    return "\n".join(lines)


class RegexLab(NebulaWindow):
    app_name, app_code = "Regex lab", "\ue7bc"

    def __init__(self, rest: str = ""):
        super().__init__("Regex lab", (980, 740), (680, 560))
        self.setAcceptDrops(True)
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.quiet = True
        self.hits: list[dict[str, Any]] = []
        self.message = ""
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(9)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Regex lab", "h2"))
        top.addStretch(1)
        top.addWidget(label("Pattern ideas", "dim"))
        self.presets = Combo()
        self.presets.setAccessibleName("Pattern ideas")
        self.presets.addItem("Choose one…")
        for name, _, _ in PRESETS:
            self.presets.addItem(name)
        self.presets.setMinimumWidth(180)
        self.presets.currentIndexChanged.connect(self._preset)
        top.addWidget(self.presets)
        room.addLayout(top)

        pattern_row = QHBoxLayout()
        pattern_row.setSpacing(8)
        pattern_row.addWidget(label("Pattern", "dim"))
        self.pattern = QLineEdit()
        self.pattern.setPlaceholderText(r"Example: \b[A-Z]\w+ or [0-9]{4}-[0-9]{2}-[0-9]{2}")
        self.pattern.setAccessibleName("Regular expression pattern")
        self.pattern.setClearButtonEnabled(True)
        self.pattern.setMinimumHeight(38)
        self.pattern.textChanged.connect(self._soon)
        self.pattern.editingFinished.connect(self._save)
        pattern_row.addWidget(self.pattern, 1)
        room.addLayout(pattern_row)

        flag_row = QHBoxLayout()
        flag_row.setSpacing(12)
        self.flags: dict[str, QCheckBox] = {}
        for letter, title in FLAGS:
            box = QCheckBox(title)
            box.setChecked(letter in str(saved.get("flags") or ""))
            box.setToolTip(f"Flag {letter}: {title}")
            box.setAccessibleName(title)
            box.toggled.connect(self._soon)
            self.flags[letter] = box
            flag_row.addWidget(box)
        flag_row.addStretch(1)
        room.addLayout(flag_row)

        replace_row = QHBoxLayout()
        replace_row.setSpacing(8)
        replace_row.addWidget(label("Replace with", "dim"))
        self.replace = QLineEdit(str(saved.get("replace") or ""))
        self.replace.setPlaceholderText(r"Leave empty to remove matches. Use \1 or \g<name> for groups")
        self.replace.setAccessibleName("Replacement text")
        self.replace.setClearButtonEnabled(True)
        self.replace.setMinimumHeight(36)
        self.replace.editingFinished.connect(self._save)
        replace_row.addWidget(self.replace, 1)
        self.go_replace = button("Replace all", self._replace, "main", "Replace every match in the text above")
        replace_row.addWidget(self.go_replace)
        room.addLayout(replace_row)

        self.box = QPlainTextEdit()
        self.box.setPlaceholderText("Paste or type the text to search here. Matches are marked as you type, and you can drop a text file on the window.")
        self.box.setPlainText(str(saved.get("text") or ""))
        self.box.setMinimumHeight(170)
        self.box.textChanged.connect(self._soon)
        room.addWidget(self.box, 1)

        found_head = QHBoxLayout()
        found_head.addWidget(label("Matches", "dim"))
        found_head.addStretch(1)
        found_head.addWidget(button("Copy matches", self._copy_matches, "", "Copy each match on its own line"))
        found_head.addWidget(button("Copy pattern", self._copy_pattern, "", "Copy the regular expression"))
        found_head.addWidget(button("Clear", self._clear, "", "Clear the pattern, replacement and text"))
        room.addLayout(found_head)

        self.found = QPlainTextEdit()
        self.found.setReadOnly(True)
        self.found.setPlaceholderText("Matches, their positions and their groups appear here.")
        self.found.setMinimumHeight(105)
        self.found.setMaximumHeight(170)
        self.found.setStyleSheet("QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 12px; }")
        room.addWidget(self.found)

        foot = QHBoxLayout()
        self.said = label("Type a pattern and some text. Highlighting and groups update on their own.", "dim", True)
        foot.addWidget(self.said, 1)
        room.addLayout(foot)
        self.body.addLayout(room, 1)

        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(160)
        self.wait.timeout.connect(self._look)

        self.pattern.setText(str(saved.get("pattern") or ""))
        self.quiet = False
        self._look()
        if rest and os.path.isfile(rest.strip()):
            self._load_file(rest.strip())

    def _letters(self) -> str:
        return "".join(letter for letter, box in self.flags.items() if box.isChecked())

    def _preset(self, index: int) -> None:
        if index <= 0 or index > len(PRESETS):
            return
        _, pattern, example = PRESETS[index - 1]
        self.pattern.setText(pattern)
        if not self.box.toPlainText().strip():
            self.box.setPlainText(example)
        self.presets.setCurrentIndex(0)
        self.box.setFocus()

    def _soon(self) -> None:
        if not self.quiet:
            self.wait.start()

    def _look(self) -> None:
        text = self.box.toPlainText()
        letters = self._letters()
        hits, error = scan(self.pattern.text(), letters, text)
        self.hits = hits
        self.message = error
        marks: list[QTextEdit.ExtraSelection] = []
        if hits:
            color = QColor(look.colors[0])
            color.setAlpha(88)
            for one in hits[:1200]:
                start, end = qt_at(text, one["start"]), qt_at(text, one["end"])
                if end <= start:
                    continue
                select = QTextEdit.ExtraSelection()
                select.cursor = QTextCursor(self.box.document())
                select.cursor.setPosition(start)
                select.cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
                select.format.setBackground(color)  # type: ignore[attr-defined]
                marks.append(select)
        self.box.setExtraSelections(marks)
        self.found.setPlainText(describe(hits))
        if error:
            self.said.setText(f"Pattern error: {error}")
            self.said.setStyleSheet("color: #ff8da1;")
        else:
            self.said.setStyleSheet("")
            if not self.pattern.text():
                self.said.setText("Type a pattern and some text, or choose a pattern idea above.")
            elif not text:
                self.said.setText("The pattern is ready. Paste some text above to see matches.")
            elif not hits:
                self.said.setText("No matches in this text.")
            else:
                many = len(hits)
                self.said.setText(f"{many} match{'es' if many != 1 else ''}" + (f" (first {MAX_HITS} shown)" if many >= MAX_HITS else ""))

    def _replace(self) -> None:
        try:
            result, count = replace_all(self.pattern.text(), self._letters(), self.box.toPlainText(), self.replace.text())
        except ValueError as error:
            self.said.setText(f"Cannot replace: {error}")
            self.said.setStyleSheet("color: #ff8da1;")
            toast(self, f"Cannot replace: {error}")
            return
        if not count:
            self.said.setText("Nothing matched, so nothing changed.")
            toast(self, "Nothing matched, so nothing changed.")
            return
        self.box.setPlainText(result)
        self._look()
        self.said.setText(f"Replaced {count} match{'es' if count != 1 else ''}.")
        toast(self, f"Replaced {count} match{'es' if count != 1 else ''}.")
        self._save()

    def _copy_matches(self) -> None:
        if not self.hits:
            toast(self, "There are no matches to copy yet.")
            return
        QApplication.clipboard().setText("\n".join(str(one["text"]) for one in self.hits))
        toast(self, f"Copied {len(self.hits)} match{'es' if len(self.hits) != 1 else ''}.")

    def _copy_pattern(self) -> None:
        pattern = self.pattern.text()
        if not pattern:
            toast(self, "The pattern is empty.")
            return
        QApplication.clipboard().setText(pattern)
        toast(self, "Copied the pattern.")

    def _clear(self) -> None:
        self.quiet = True
        self.pattern.clear()
        self.replace.clear()
        self.box.clear()
        self.quiet = False
        self._look()
        self.pattern.setFocus()

    def _load_file(self, path: str) -> None:
        try:
            with open(path, "rb") as file:
                raw = file.read(MOST + 1)
        except OSError as error:
            toast(self, f"Could not open it: {error.strerror or error}")
            return
        if len(raw) > MOST:
            toast(self, "That file is too big for Regex lab.")
            return
        if b"\0" in raw[:8000]:
            toast(self, "That is not a text file.")
            return
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", "replace")
        self.box.setPlainText(text)
        toast(self, f"Opened {os.path.basename(path)}.")

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()
        else:
            super().dragEnterEvent(a0)

    def dropEvent(self, a0: Any) -> None:
        files = [one.toLocalFile() for one in a0.mimeData().urls() if one.isLocalFile()] if a0.mimeData().hasUrls() else []
        if files:
            a0.acceptProposedAction()
            self._load_file(files[0])
        else:
            super().dropEvent(a0)

    def _save(self) -> None:
        if self.quiet:
            return
        write_json(art(DATA), {
            "pattern": self.pattern.text(),
            "flags": self._letters(),
            "replace": self.replace.text(),
            "text": self.box.toPlainText()[:200_000],
        })

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._save()
        super().closeEvent(a0)
