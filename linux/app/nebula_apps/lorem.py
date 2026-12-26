"""Lorem lab: placeholder text, lists and UUIDs that never leave your PC."""

import random
import re
import uuid
from html import escape
from typing import Any, Callable

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QCheckBox, QHBoxLayout, QPlainTextEdit, QSpinBox, QVBoxLayout

from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "lorem.json"
MOST = 160
KINDS = ("Paragraphs", "Sentences", "Words", "Bullet list", "Numbered list")
MONO = "QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 13px; }"
WORDS = (
    "lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor incididunt ut labore et dolore "
    "magna aliqua ut enim ad minim veniam quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo "
    "consequat duis aute irure in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla pariatur "
    "excepteur sint occaecat cupidatat non proident sunt in culpa qui officia deserunt mollit anim id est laborum"
).split()


def parse_count(value: Any, kind: str = "Paragraphs") -> int:
    """Reads a whole count and keeps it inside a sensible limit for the chosen kind."""
    text = str(value if value is not None else "").strip()
    if text in ("", "+", "-"):
        raise ValueError("Type a whole number, like 3.")
    try:
        number = int(text)
    except ValueError:
        raise ValueError("Type a whole number, like 3.") from None
    if number < 1:
        raise ValueError("Use at least one.")
    limits = {"Paragraphs": 20, "Sentences": 50, "Words": 300, "Bullet list": 50, "Numbered list": 50}
    limit = limits.get(kind, 50)
    if number > limit:
        raise ValueError(f"Use up to {limit} {kind.lower()} at a time.")
    return number


def _fresh_words(rng: random.Random, count: int, start: bool = False) -> list[str]:
    """Random words with no immediate repeats, optionally opening with lorem ipsum."""
    made: list[str] = []
    for _ in range(max(0, count)):
        word = rng.choice(WORDS)
        if made and word == made[-1]:
            word = WORDS[(WORDS.index(word) + 1) % len(WORDS)]
        made.append(word)
    if start and len(made) >= 2:
        made[0], made[1] = "lorem", "ipsum"
    return made


def make_sentence(rng: random.Random | None = None, start: bool = False) -> str:
    """One sentence of 7 to 14 words, starting with Lorem ipsum when asked."""
    picker = rng or random
    total = picker.randint(7, 14)
    if start:
        words = ["Lorem", "ipsum", "dolor", "sit", "amet"] + _fresh_words(picker, max(0, total - 5))
    else:
        words = _fresh_words(picker, total)
        words[0] = words[0].capitalize()
    return " ".join(words) + "."


def make_paragraph(rng: random.Random | None = None, start: bool = False) -> str:
    """Three to five sentences joined into one paragraph."""
    picker = rng or random
    return " ".join(make_sentence(picker, start and index == 0) for index in range(picker.randint(3, 5)))


def generate(kind: str = "Paragraphs", count: Any = 3, start: bool = True, rng: random.Random | None = None) -> str:
    """Makes placeholder text as paragraphs, sentences, words or a bullet or numbered list."""
    style = kind if kind in KINDS else "Paragraphs"
    number = parse_count(count, style)
    picker = rng or random
    if style == "Paragraphs":
        return "\n\n".join(make_paragraph(picker, start and index == 0) for index in range(number))
    if style == "Sentences":
        return " ".join(make_sentence(picker, start and index == 0) for index in range(number))
    if style == "Words":
        return " ".join(_fresh_words(picker, number, start))
    if style == "Bullet list":
        lines = []
        for index in range(number):
            words = _fresh_words(picker, picker.randint(3, 7), start and index == 0)
            lines.append("- " + " ".join(words))
        return "\n".join(lines)
    lines = []
    for index in range(number):
        words = _fresh_words(picker, picker.randint(3, 7), start and index == 0)
        lines.append(f"{index + 1}. " + " ".join(words))
    return "\n".join(lines)


def html_of(text: str, kind: str = "Paragraphs") -> str:
    """Turns generated placeholder text into simple HTML paragraphs or lists."""
    style = kind if kind in KINDS else "Paragraphs"
    raw = str(text or "").strip()
    if not raw:
        return ""
    if style == "Bullet list":
        items = [re.sub(r"^[-*]\s+", "", line) for line in raw.splitlines() if line.strip()]
        return "<ul>\n" + "\n".join(f"  <li>{escape(item)}</li>" for item in items) + "\n</ul>"
    if style == "Numbered list":
        items = [re.sub(r"^\d+[.)]\s+", "", line) for line in raw.splitlines() if line.strip()]
        return "<ol>\n" + "\n".join(f"  <li>{escape(item)}</li>" for item in items) + "\n</ol>"
    chunks = [chunk.strip() for chunk in re.split(r"\n\s*\n", raw) if chunk.strip()]
    if len(chunks) == 1:
        return f"<p>{escape(chunks[0])}</p>"
    return "\n".join(f"<p>{escape(chunk)}</p>" for chunk in chunks)


def make_uuid(upper: bool = False, braces: bool = False, factory: Callable[[], Any] | None = None) -> str:
    """One random UUID v4, optionally shouted or wrapped in braces."""
    value = str((factory or uuid.uuid4)())
    if upper:
        value = value.upper()
    if braces:
        value = "{" + value + "}"
    return value


def make_uuids(count: Any = 5, upper: bool = False, braces: bool = False, factory: Callable[[], Any] | None = None) -> str:
    """A line per UUID, from 1 to 50."""
    number = parse_count(count, "Numbered list")
    return "\n".join(make_uuid(upper, braces, factory) for _ in range(number))


class LoremLab(NebulaWindow):
    app_name, app_code = "Lorem lab", "\ue8e9"

    def __init__(self, _: str = ""):
        super().__init__("Lorem lab", (980, 780), (700, 580))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.quiet = True
        self.valid = True
        self.plain = ""
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Lorem lab", "h2"))
        top.addWidget(label("Placeholder text, lists and UUIDs", "dim"))
        room.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(label("Kind", "dim"))
        self.kind_box = Combo()
        self.kind_box.setAccessibleName("Placeholder kind")
        for name in KINDS:
            self.kind_box.addItem(name)
        self.kind_box.setMinimumWidth(140)
        row.addWidget(self.kind_box)
        row.addWidget(label("Count", "dim"))
        self.count = QSpinBox()
        self.count.setAccessibleName("How many to make")
        self.count.setRange(1, 20)
        self.count.setValue(3)
        self.count.setMinimumHeight(36)
        row.addWidget(self.count)
        self.start = QCheckBox("Start with Lorem ipsum")
        self.start.setChecked(True)
        self.start.setAccessibleName("Start with Lorem ipsum")
        row.addWidget(self.start)
        self.html = QCheckBox("HTML output")
        self.html.setAccessibleName("Show HTML output")
        row.addWidget(self.html)
        row.addStretch(1)
        row.addWidget(button("Generate", self._generate_now, "", "Make new placeholder text"))
        row.addWidget(button("Copy text", self._copy_text, "main", "Copy the plain placeholder text"))
        row.addWidget(button("Copy HTML", self._copy_html, "", "Copy the placeholder as HTML"))
        room.addLayout(row)

        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setStyleSheet(MONO)
        self.output.setAccessibleName("Placeholder text")
        room.addWidget(self.output, 1)

        uuids_head = QHBoxLayout()
        uuids_head.setSpacing(8)
        uuids_head.addWidget(label("UUIDs", "h2"))
        uuids_head.addWidget(label("Random v4 identifiers", "dim"))
        uuids_head.addStretch(1)
        room.addLayout(uuids_head)

        urow = QHBoxLayout()
        urow.setSpacing(8)
        urow.addWidget(label("How many", "dim"))
        self.uuid_count = QSpinBox()
        self.uuid_count.setAccessibleName("How many UUIDs")
        self.uuid_count.setRange(1, 50)
        self.uuid_count.setValue(5)
        self.uuid_count.setMinimumHeight(36)
        urow.addWidget(self.uuid_count)
        self.upper = QCheckBox("Uppercase")
        self.upper.setAccessibleName("Uppercase UUIDs")
        urow.addWidget(self.upper)
        self.braces = QCheckBox("Braces")
        self.braces.setAccessibleName("Wrap UUIDs in braces")
        urow.addWidget(self.braces)
        urow.addStretch(1)
        urow.addWidget(button("New UUIDs", self._new_uuids, "", "Make a fresh set of UUIDs"))
        urow.addWidget(button("Copy UUIDs", self._copy_uuids, "main", "Copy every UUID, one per line"))
        room.addLayout(urow)

        self.uuids = QPlainTextEdit()
        self.uuids.setReadOnly(True)
        self.uuids.setStyleSheet(MONO)
        self.uuids.setAccessibleName("Generated UUIDs")
        self.uuids.setMaximumHeight(150)
        room.addWidget(self.uuids)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.said = label("", "dim", True)
        foot.addWidget(self.said, 1)
        room.addLayout(foot)
        self.body.addLayout(room, 1)

        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(120)
        self.wait.timeout.connect(self._update)
        self.uuid_wait = QTimer(self)
        self.uuid_wait.setSingleShot(True)
        self.uuid_wait.setInterval(120)
        self.uuid_wait.timeout.connect(self._update_uuids)
        self.kind_box.currentIndexChanged.connect(self._kind_changed)
        self.count.valueChanged.connect(self._soon)
        self.start.toggled.connect(self._soon)
        self.html.toggled.connect(self._soon)
        self.uuid_count.valueChanged.connect(self._uuids_soon)
        self.upper.toggled.connect(self._uuids_soon)
        self.braces.toggled.connect(self._uuids_soon)

        kind = str(saved.get("kind") or "Paragraphs")
        self.kind_box.setCurrentIndex(KINDS.index(kind) if kind in KINDS else 0)
        self._kind_changed()
        try:
            self.count.setValue(parse_count(saved.get("count", 3), KINDS[self.kind_box.currentIndex()]))
        except ValueError:
            self.count.setValue(3)
        self.start.setChecked(bool(saved.get("start", True)))
        self.html.setChecked(bool(saved.get("html", False)))
        try:
            self.uuid_count.setValue(parse_count(saved.get("uuid_count", 5), "Numbered list"))
        except ValueError:
            self.uuid_count.setValue(5)
        self.upper.setChecked(bool(saved.get("upper", False)))
        self.braces.setChecked(bool(saved.get("braces", False)))
        self.quiet = False
        self._update()
        self._update_uuids()

    def _kind_changed(self, _: Any = None) -> None:
        limits = {"Paragraphs": 20, "Sentences": 50, "Words": 300, "Bullet list": 50, "Numbered list": 50}
        limit = limits.get(KINDS[self.kind_box.currentIndex()], 50)
        self.count.setMaximum(limit)
        if not self.quiet:
            self._soon()

    def _soon(self, _: Any = None) -> None:
        if not self.quiet:
            self.wait.start()

    def _uuids_soon(self, _: Any = None) -> None:
        if not self.quiet:
            self.uuid_wait.start()

    def _update(self) -> None:
        kind = KINDS[self.kind_box.currentIndex()]
        try:
            self.plain = generate(kind, self.count.value(), self.start.isChecked())
        except ValueError as error:
            self.valid = False
            self.plain = ""
            self.output.setPlainText(str(error))
            self.said.setStyleSheet("color: #ff8da1;")
            self.said.setText(str(error))
            return
        self.valid = True
        shown = html_of(self.plain, kind) if self.html.isChecked() else self.plain
        self.output.setPlainText(shown)
        words = len(re.findall(r"[A-Za-z]+", self.plain))
        self.said.setStyleSheet("")
        self.said.setText(f"{self.count.value()} {kind.lower()} - {words} words. Nothing leaves this PC.")

    def _generate_now(self) -> None:
        self.wait.stop()
        self._update()
        if self.valid:
            toast(self, "New placeholder text.")

    def _update_uuids(self) -> None:
        try:
            text = make_uuids(self.uuid_count.value(), self.upper.isChecked(), self.braces.isChecked())
        except ValueError as error:
            self.uuids.setPlainText(str(error))
            return
        self.uuids.setPlainText(text)

    def _new_uuids(self) -> None:
        self.uuid_wait.stop()
        self._update_uuids()
        toast(self, f"New {self.uuid_count.value()} UUIDs.")

    def _copy_text(self) -> None:
        if not self.valid or not self.plain:
            toast(self, "Fix the placeholder first.")
            return
        QApplication.clipboard().setText(self.plain)
        toast(self, "Copied the placeholder text.")

    def _copy_html(self) -> None:
        kind = KINDS[self.kind_box.currentIndex()]
        if not self.valid or not self.plain:
            toast(self, "Fix the placeholder first.")
            return
        QApplication.clipboard().setText(html_of(self.plain, kind))
        toast(self, "Copied the HTML.")

    def _copy_uuids(self) -> None:
        text = self.uuids.toPlainText()
        if not text.strip():
            toast(self, "Make some UUIDs first.")
            return
        QApplication.clipboard().setText(text)
        toast(self, f"Copied {len(text.splitlines())} UUIDs.")

    def _save(self) -> None:
        if self.quiet:
            return
        write_json(
            art(DATA),
            {
                "kind": KINDS[self.kind_box.currentIndex()],
                "count": int(self.count.value()),
                "start": self.start.isChecked(),
                "html": self.html.isChecked(),
                "uuid_count": int(self.uuid_count.value()),
                "upper": self.upper.isChecked(),
                "braces": self.braces.isChecked(),
            },
        )

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self.uuid_wait.stop()
        self._save()
        super().closeEvent(a0)
