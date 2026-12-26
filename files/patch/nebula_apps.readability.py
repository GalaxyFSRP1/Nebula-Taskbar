"""Readability lab: counts, reading time and readability scores for any text, with the words that stand out."""

import os
import re
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QPlainTextEdit, QSplitter, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "readability.json"
MOST = 400_000
WORD = re.compile(r"[^\W_]+(?:['-][^\W_]+)*")
SENTENCE_GAP = re.compile(r"[.!?]+(?:\s+|$)")
PARA_GAP = re.compile(r"\n\s*\n")
VOWELS = re.compile(r"[aeiouy]+")
SAMPLE = (
    "Small tools should be quick, private and easy to understand. "
    "When a sentence is short and the words are familiar, most people read it without stopping.\n\n"
    "Longer sentences with several clauses, unusual vocabulary and numbers can make a page harder to read, "
    "especially when someone is tired or in a hurry. A good editor cuts what is not needed and keeps the point clear."
)


def words_of(text: str) -> list[str]:
    return WORD.findall(text or "")


def sentences_of(text: str) -> list[str]:
    return [part.strip() for part in SENTENCE_GAP.split(text or "") if part.strip()]


def paragraphs_of(text: str) -> list[str]:
    return [part.strip() for part in PARA_GAP.split((text or "").strip()) if part.strip()]


def syllables(word: str) -> int:
    """A simple English syllable count that works well for readability scores."""
    clean = re.sub(r"[^a-z]", "", word.lower())
    if not clean:
        return 0
    if len(clean) <= 3:
        return 1
    clean = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", clean)
    clean = re.sub(r"^y", "", clean)
    groups = VOWELS.findall(clean)
    return max(1, len(groups))


def level_of(flesch: float) -> str:
    if flesch >= 90:
        return "Very easy"
    if flesch >= 80:
        return "Easy"
    if flesch >= 70:
        return "Fairly easy"
    if flesch >= 60:
        return "Plain English"
    if flesch >= 50:
        return "Fairly difficult"
    if flesch >= 30:
        return "Difficult"
    return "Very difficult"


def format_time(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} sec"
    minutes, rest = divmod(seconds, 60)
    return f"{minutes} min {rest:02d} sec"


def analyze(text: str) -> dict[str, Any]:
    """Words, sentences, syllables, reading time and six readability scores. Empty text gives zero counts and no scores."""
    raw = text or ""
    word_list = words_of(raw)
    word_count = len(word_list)
    chars = len(raw)
    chars_no_spaces = sum(1 for ch in raw if not ch.isspace())
    if not word_count:
        return {
            "chars": chars,
            "chars_no_spaces": chars_no_spaces,
            "words": 0,
            "unique": 0,
            "sentences": 0,
            "paragraphs": 0,
            "syllables": 0,
            "letters": 0,
            "avg_words_sentence": 0.0,
            "avg_syllables_word": 0.0,
            "avg_word_length": 0.0,
            "reading_sec": 0,
            "speaking_sec": 0,
            "flesch": None,
            "fk_grade": None,
            "fog": None,
            "smog": None,
            "cli": None,
            "ari": None,
            "level": "",
            "top_words": [],
            "longest": [],
        }
    sentence_list = sentences_of(raw)
    sentence_count = max(1, len(sentence_list))
    paragraph_count = max(1, len(paragraphs_of(raw)))
    syllable_total = sum(syllables(word) for word in word_list)
    letters = sum(1 for ch in raw if ch.isalpha())
    alnum = sum(1 for ch in raw if ch.isalnum())
    complex_words = sum(1 for word in word_list if syllables(word) >= 3)
    wps = word_count / sentence_count
    spw = syllable_total / word_count
    flesch = max(0.0, min(100.0, 206.835 - 1.015 * wps - 84.6 * spw))
    fk_grade = max(0.0, 0.39 * wps + 11.8 * spw - 15.59)
    fog = max(0.0, 0.4 * (wps + 100 * complex_words / word_count))
    smog = max(0.0, 1.043 * (complex_words * (30 / sentence_count)) ** 0.5 + 3.1291)
    cli = max(0.0, 0.0588 * (letters / word_count * 100) - 0.296 * (sentence_count / word_count * 100) - 15.8)
    ari = max(0.0, 4.71 * (alnum / word_count) + 0.5 * wps - 21.43)
    counts: dict[str, int] = {}
    for word in word_list:
        key = word.lower().strip("'-")
        if key:
            counts[key] = counts.get(key, 0) + 1
    top_words = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:8]
    longest = sorted({word for word in word_list if len(word) >= 4}, key=lambda word: (-len(word), word.lower()))[:8]
    return {
        "chars": chars,
        "chars_no_spaces": chars_no_spaces,
        "words": word_count,
        "unique": len(counts),
        "sentences": sentence_count,
        "paragraphs": paragraph_count,
        "syllables": syllable_total,
        "letters": letters,
        "avg_words_sentence": round(wps, 1),
        "avg_syllables_word": round(spw, 2),
        "avg_word_length": round(sum(len(word) for word in word_list) / word_count, 1),
        "reading_sec": max(1, round(word_count * 0.3)),
        "speaking_sec": max(1, round(word_count * 60 / 130)),
        "flesch": round(flesch, 1),
        "fk_grade": round(fk_grade, 1),
        "fog": round(fog, 1),
        "smog": round(smog, 1),
        "cli": round(cli, 1),
        "ari": round(ari, 1),
        "level": level_of(flesch),
        "top_words": top_words,
        "longest": longest,
    }


def report_text(info: dict[str, Any]) -> str:
    """A plain report of everything analyze() found."""
    if not info.get("words"):
        return "Type or paste some text and the counts, readability scores and word lists appear here."
    lines = [
        f"Words          {info['words']:,} ({info['unique']:,} different)",
        f"Characters     {info['chars']:,} ({info['chars_no_spaces']:,} without spaces)",
        f"Sentences      {info['sentences']:,}",
        f"Paragraphs     {info['paragraphs']:,}",
        f"Reading time   {format_time(info['reading_sec'])}",
        f"Speaking time  {format_time(info['speaking_sec'])}",
        "",
        "Readability",
        f"Flesch reading ease   {info['flesch']:.1f}  ({info['level']})",
        f"Flesch-Kincaid grade  {info['fk_grade']:.1f}",
        f"Gunning fog           {info['fog']:.1f}",
        f"SMOG                  {info['smog']:.1f}",
        f"Coleman-Liau          {info['cli']:.1f}",
        f"Automated readability {info['ari']:.1f}",
        "",
        f"Average sentence  {info['avg_words_sentence']:.1f} words",
        f"Average word      {info['avg_word_length']:.1f} characters, {info['avg_syllables_word']:.2f} syllables",
    ]
    if info["top_words"]:
        lines += ["", "Most used words", "  " + ", ".join(f"{word} ({count})" for word, count in info["top_words"])]
    if info["longest"]:
        lines += ["", "Longest words", "  " + ", ".join(info["longest"])]
    return "\n".join(lines)


class ReadabilityLab(NebulaWindow):
    app_name, app_code = "Readability lab", "\ue8c8"

    def __init__(self, rest: str = ""):
        super().__init__("Readability lab", (1040, 720), (700, 480))
        self.setAcceptDrops(True)
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        saved_text = str(saved.get("text") or "")
        self.quiet = True
        self.info = analyze("")
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(9)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Readability lab", "h2"))
        top.addStretch(1)
        top.addWidget(label("Counts, reading time and readability scores", "dim"))
        room.addLayout(top)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(button("Open file", self._open, "", "Open a text file"))
        actions.addWidget(button("Sample", self._sample, "", "Fill the page with a sample text"))
        actions.addWidget(button("Copy report", self._copy_report, "main", "Copy the whole report"))
        actions.addWidget(button("Clear", self._clear, "", "Clear the text"))
        actions.addStretch(1)
        room.addLayout(actions)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        left = QWidget()
        left_box = QVBoxLayout(left)
        left_box.setContentsMargins(0, 0, 0, 0)
        left_box.setSpacing(6)
        left_box.addWidget(label("Your text", "dim"))
        self.box = QPlainTextEdit()
        self.box.setPlaceholderText("Paste or write something to read...")
        self.box.setPlainText(saved_text if saved_text else SAMPLE)
        left_box.addWidget(self.box, 1)
        split.addWidget(left)

        right = QWidget()
        right_box = QVBoxLayout(right)
        right_box.setContentsMargins(0, 0, 0, 0)
        right_box.setSpacing(6)
        right_box.addWidget(label("Report", "dim"))
        self.level = label("", "h2", True)
        right_box.addWidget(self.level)
        stats = QHBoxLayout()
        stats.setSpacing(18)
        self.stat_words = self._stat(stats, "words")
        self.stat_sentences = self._stat(stats, "sentences")
        self.stat_flesch = self._stat(stats, "Flesch ease")
        self.stat_grade = self._stat(stats, "grade")
        right_box.addLayout(stats)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        self.report.setPlaceholderText("Counts and readability scores appear here.")
        self.report.setStyleSheet("QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 12px; }")
        right_box.addWidget(self.report, 1)
        split.addWidget(right)
        split.setSizes([500, 520])
        room.addWidget(split, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.said = label("", "dim", True)
        foot.addWidget(self.said, 1)
        room.addLayout(foot)
        self.body.addLayout(room, 1)

        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(180)
        self.wait.timeout.connect(self._update)
        self.box.textChanged.connect(self._soon)
        self.quiet = False
        self._update()
        if rest and os.path.isfile(rest.strip()):
            self._load_file(rest.strip())

    @staticmethod
    def _stat(row: QHBoxLayout, name: str) -> Any:
        box = QVBoxLayout()
        box.setSpacing(0)
        value = label("0", "big")
        box.addWidget(value)
        box.addWidget(label(name, "dim"))
        row.addLayout(box)
        return value

    def _soon(self) -> None:
        self.wait.start()

    def _update(self) -> None:
        text = self.box.toPlainText()
        info = analyze(text)
        self.info = info
        if not info["words"]:
            self.level.setText("Type or paste some text to see how it reads.")
            for value in (self.stat_words, self.stat_sentences, self.stat_flesch, self.stat_grade):
                value.setText("0")
            self.report.setPlainText(report_text(info))
            self.said.setText("Nothing leaves this PC. Open a text file or drop one on the window.")
            return
        self.level.setText(f"{info['level']} - grade {info['fk_grade']:.1f}")
        self.stat_words.setText(f"{info['words']:,}")
        self.stat_sentences.setText(f"{info['sentences']:,}")
        self.stat_flesch.setText(f"{info['flesch']:.1f}")
        self.stat_grade.setText(f"{info['fk_grade']:.1f}")
        self.report.setPlainText(report_text(info))
        self.said.setText(
            f"{info['words']:,} words - about {format_time(info['reading_sec'])} to read - "
            f"{info['sentences']} sentence{'s' if info['sentences'] != 1 else ''} - nothing leaves this PC."
        )

    def _sample(self) -> None:
        self.box.setPlainText(SAMPLE)
        self._update()
        toast(self, "Filled the page with a sample text.")

    def _clear(self) -> None:
        self.box.clear()
        self._update()
        self.box.setFocus()
        toast(self, "Cleared.")

    def _copy_report(self) -> None:
        if not self.info.get("words"):
            toast(self, "There is nothing to copy yet.")
            return
        QApplication.clipboard().setText(report_text(self.info))
        toast(self, "Copied the readability report.")

    def _open(self) -> None:
        file, _ = QFileDialog.getOpenFileName(self, "A text file", win.known_folder("Documents"), "Text and Markdown (*.txt *.md *.markdown *.csv *.log);;All files (*)")
        if file:
            self._load_file(file)

    def _load_file(self, path: str) -> None:
        try:
            with open(path, "rb") as opened:
                raw = opened.read(MOST + 1)
        except OSError as error:
            toast(self, f"Could not open it: {error.strerror or error}")
            return
        if len(raw) > MOST:
            toast(self, "That file is too big for Readability lab.")
            return
        if b"\0" in raw[:8000]:
            toast(self, "That is not a text file.")
            return
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", "replace")
        self.box.setPlainText(text)
        self._update()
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
        write_json(art(DATA), {"text": self.box.toPlainText()[:MOST]})

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._save()
        super().closeEvent(a0)
