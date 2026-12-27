"""Table lab: open or paste CSV and TSV tables, sort, filter and see column totals."""

import csv
import io
import json
import os
from typing import Any

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QCheckBox, QFileDialog, QHBoxLayout, QLineEdit, QPlainTextEdit, QVBoxLayout

from nebula_apps import win
from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "tablelab.json"
MONO = "QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 13px; }"
SEPS = ((",", "Comma"), ("\t", "Tab"), (";", "Semicolon"), ("|", "Pipe"))
SAMPLE = """name,city,team,sales,joined
Ada Lovelace,London,Alpha,12800,2021-04-12
Grace Hopper,New York,Alpha,9450,2019-09-30
Alan Turing,London,Beta,15120,2020-01-15
Katherine Johnson,Hampton,Beta,7625,2018-06-01
Linus Torvalds,Helsinki,Gamma,11200,2022-11-03
Margaret Hamilton,Boston,Gamma,13850,2017-03-20
"""


def detect_sep(text: str) -> str:
    """Picks the separator the first few lines use most: tab, comma, semicolon or pipe."""
    sample = [line for line in str(text or "").splitlines() if line.strip()][:5]
    if not sample:
        return ","
    counts = {sep: sum(line.count(sep) for line in sample) for sep, _ in SEPS}
    best = max(SEPS, key=lambda item: counts[item[0]])[0]
    return best if counts[best] else ","


def sep_name(sep: str) -> str:
    for value, name in SEPS:
        if value == sep:
            return name
    return "Comma"


def parse_table(text: str, sep: str | None = None, header: bool = True) -> tuple[list[str], list[list[str]]]:
    """Reads CSV or TSV text into headers and rows. Missing cells become empty strings."""
    if not str(text or "").strip():
        raise ValueError("Paste a table first, or open a CSV or TSV file.")
    use = sep if sep in {value for value, _ in SEPS} else detect_sep(text)
    try:
        lines = [row for row in csv.reader(io.StringIO(text), delimiter=use) if any(cell.strip() for cell in row)]
    except csv.Error as error:
        raise ValueError(f"Could not read that table: {error}") from None
    if not lines:
        raise ValueError("Paste a table first, or open a CSV or TSV file.")
    width = max(len(row) for row in lines)
    lines = [row + [""] * (width - len(row)) for row in lines]
    if header:
        headers = [cell.strip() or f"Column {index + 1}" for index, cell in enumerate(lines[0])]
        rows = [[cell.strip() for cell in row] for row in lines[1:]]
    else:
        headers = [f"Column {index + 1}" for index in range(width)]
        rows = [[cell.strip() for cell in row] for row in lines]
    if not rows:
        raise ValueError("That table has a header but no rows yet.")
    return headers, rows


def number_or_none(value: Any) -> float | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    for symbol in (",", "$", "€", "£", "%", " "):
        raw = raw.replace(symbol, "")
    try:
        number = float(raw)
    except ValueError:
        return None
    return number if number == number else None


def sort_key(value: Any) -> tuple[int, float, str]:
    number = number_or_none(value)
    if number is not None:
        return (0, number, "")
    return (1, 0.0, str(value or "").strip().lower())


def sort_table(headers: list[str], rows: list[list[str]], column: int, descending: bool = False) -> list[list[str]]:
    if column < 0 or column >= len(headers):
        return [list(row) for row in rows]
    return sorted((list(row) for row in rows), key=lambda row: sort_key(row[column]), reverse=descending)


def filter_rows(rows: list[list[str]], query: str) -> list[list[str]]:
    words = str(query or "").lower().split()
    if not words:
        return [list(row) for row in rows]
    return [list(row) for row in rows if all(any(word in cell.lower() for cell in row) for word in words)]


def column_stats(headers: list[str], rows: list[list[str]], index: int) -> dict[str, Any]:
    values = [row[index].strip() for row in rows if index < len(row)]
    filled = [value for value in values if value]
    numbers = [number for value in filled if (number := number_or_none(value)) is not None]
    info: dict[str, Any] = {"filled": len(filled), "unique": len(set(filled))}
    if filled and len(numbers) == len(filled):
        info.update(sum=sum(numbers), avg=sum(numbers) / len(numbers), min=min(numbers), max=max(numbers))
    return info


def format_number(number: float) -> str:
    if abs(number - round(number)) < 1e-9:
        return f"{int(round(number)):,}"
    return f"{number:,.2f}".rstrip("0").rstrip(".")


def stats_text(headers: list[str], rows: list[list[str]]) -> str:
    lines = []
    for index, name in enumerate(headers):
        info = column_stats(headers, rows, index)
        line = f"{name}: {info['filled']} filled, {info['unique']} unique"
        if "sum" in info:
            line += f" · sum {format_number(info['sum'])} · avg {format_number(info['avg'])} · min {format_number(info['min'])} · max {format_number(info['max'])}"
        lines.append(line)
    return "\n".join(lines)


def render_table(headers: list[str], rows: list[list[str]]) -> str:
    """A neat table for reading on screen, with every column lined up."""
    widths = [max([len(name), *(len(row[index]) for row in rows)]) for index, name in enumerate(headers)]
    out = ["  ".join(name.ljust(widths[index]) for index, name in enumerate(headers))]
    out.append("  ".join("-" * width for width in widths))
    out += ["  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row)) for row in rows]
    return "\n".join(out)


def to_csv(headers: list[str], rows: list[list[str]]) -> str:
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return out.getvalue().rstrip("\n")


class TableLab(NebulaWindow):
    app_name, app_code = "Table lab", "\ue80a"

    def __init__(self, _: str = ""):
        super().__init__("Table lab", (980, 760), (700, 560))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.ready = False
        self.headers: list[str] = []
        self.rows: list[list[str]] = []
        self.visible: list[list[str]] = []
        self.csv_text = ""

        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Table lab", "h2"))
        top.addWidget(label("Paste or open CSV and TSV, then sort, filter and sum columns", "dim"))
        room.addLayout(top)

        files = QHBoxLayout()
        files.setSpacing(8)
        files.addWidget(button("Open file", self._open, "", "Open a CSV, TSV or text table"))
        files.addWidget(button("Use sample", self._sample, "", "Put a small sales table in the box"))
        files.addWidget(button("Copy CSV", self._copy, "", "Copy the rows you see as CSV"))
        files.addWidget(button("Save CSV", self._save_file, "", "Save the rows you see as a CSV file"))
        files.addStretch(1)
        self.sep_note = label("", "dim")
        files.addWidget(self.sep_note)
        room.addLayout(files)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        controls.addWidget(label("Sort by", "dim"))
        self.sort_by = Combo()
        self.sort_by.setAccessibleName("Sort by column")
        self.sort_by.setMinimumWidth(150)
        controls.addWidget(self.sort_by)
        self.order = Combo()
        self.order.setAccessibleName("Sort order")
        self.order.addItem("A to Z, small first")
        self.order.addItem("Z to A, big first")
        controls.addWidget(self.order)
        controls.addWidget(label("Keep only", "dim"))
        self.keep = QLineEdit()
        self.keep.setAccessibleName("Keep only rows containing")
        self.keep.setPlaceholderText("Words to keep, like London or Alpha")
        self.keep.setMinimumHeight(36)
        controls.addWidget(self.keep, 1)
        self.header = QCheckBox("First row is headers")
        self.header.setChecked(True)
        controls.addWidget(self.header)
        room.addLayout(controls)

        room.addWidget(label("Your table", "dim"))
        self.source = QPlainTextEdit()
        self.source.setStyleSheet(MONO)
        self.source.setAccessibleName("Paste a table here")
        self.source.setPlaceholderText("Paste CSV or TSV here, or open a file. Commas, tabs, semicolons and pipes all work.")
        self.source.setMaximumHeight(170)
        room.addWidget(self.source)

        self.said = label("Nothing leaves this PC.", "dim", True)
        room.addWidget(self.said)

        room.addWidget(label("Table", "dim"))
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setStyleSheet(MONO)
        self.output.setAccessibleName("Table rows")
        self.output.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        room.addWidget(self.output, 2)

        room.addWidget(label("Column totals", "dim"))
        self.stats = QPlainTextEdit()
        self.stats.setReadOnly(True)
        self.stats.setStyleSheet(MONO)
        self.stats.setAccessibleName("Column totals")
        self.stats.setFixedHeight(104)
        self.stats.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        room.addWidget(self.stats)
        self.body.addLayout(room, 1)

        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(220)
        self.wait.timeout.connect(self._refresh)

        self._fill_sort(["Nothing"])
        self.sort_by.setCurrentText("Nothing")
        if saved.get("order") in (0, 1):
            self.order.setCurrentIndex(int(saved["order"]))
        if isinstance(saved.get("header"), bool):
            self.header.setChecked(saved["header"])
        stored = saved.get("source")
        self.source.setPlainText(stored if isinstance(stored, str) and stored.strip() else SAMPLE)
        self.ready = True
        self._refresh()
        if isinstance(saved.get("sort"), str):
            found = self.sort_by.findText(saved["sort"])
            if found >= 0:
                self.sort_by.setCurrentIndex(found)
                self._refresh()

        self.source.textChanged.connect(self._later)
        self.keep.textChanged.connect(self._refresh)
        self.header.stateChanged.connect(self._refresh)
        self.sort_by.currentIndexChanged.connect(self._refresh)
        self.order.currentIndexChanged.connect(self._refresh)

    def _fill_sort(self, names: list[str], keep_name: str = "") -> None:
        was = keep_name or self.sort_by.currentText()
        blocked = self.sort_by.blockSignals(True)
        self.sort_by.clear()
        self.sort_by.addItems(names)
        found = self.sort_by.findText(was)
        self.sort_by.setCurrentIndex(found if found >= 0 else 0)
        self.sort_by.blockSignals(blocked)

    def _later(self, _: Any = None) -> None:
        if self.ready:
            self.wait.start()

    def _sample(self) -> None:
        self.source.setPlainText(SAMPLE)
        self.keep.clear()
        self._refresh()

    def _open(self) -> None:
        file, _ = QFileDialog.getOpenFileName(self, "Open a table", win.known_folder("Documents"), "Tables (*.csv *.tsv *.txt);;All files (*)")
        if not file:
            return
        try:
            raw = open(file, "rb").read()
        except OSError as error:
            toast(self, f"Could not open it: {error.strerror or error}")
            return
        for encoding in ("utf-8-sig", "utf-16", "latin-1"):
            try:
                self.source.setPlainText(raw.decode(encoding))
                break
            except UnicodeError:
                continue
        toast(self, f"Opened {os.path.basename(file)}.")
        self._refresh()

    def _refresh(self, _: Any = None) -> None:
        if not self.ready:
            return
        self.wait.stop()
        try:
            headers, rows = parse_table(self.source.toPlainText(), None, self.header.isChecked())
        except ValueError as error:
            self.headers, self.rows, self.visible, self.csv_text = [], [], [], ""
            self.output.setPlainText("")
            self.stats.setPlainText("")
            self.sep_note.setText("")
            self._fill_sort(["Nothing"])
            self.said.setStyleSheet("color: #ff8a9a;")
            self.said.setText(str(error))
            return
        self.headers, self.rows = headers, rows
        sep = detect_sep(self.source.toPlainText())
        self.sep_note.setText(f"{sep_name(sep)} separated")
        self._fill_sort(["Nothing", *headers])
        picked = self.sort_by.currentText()
        if picked in headers:
            rows = sort_table(headers, rows, headers.index(picked), self.order.currentIndex() == 1)
        rows = filter_rows(rows, self.keep.text())
        self.visible = rows
        self.csv_text = to_csv(headers, rows)
        self.output.setPlainText(render_table(headers, rows))
        self.stats.setPlainText(stats_text(headers, rows))
        self.said.setStyleSheet("")
        extra = f" Showing {len(rows)} after Keep only." if self.keep.text().strip() else ""
        self.said.setText(f"{len(rows)} rows, {len(headers)} columns.{extra} Nothing leaves this PC.")
        if self.ready:
            self._remember()

    def _copy(self) -> None:
        if not self.csv_text:
            toast(self, "There is no table to copy yet.")
            return
        QApplication.clipboard().setText(self.csv_text)
        toast(self, "Copied the table as CSV.")
        self.said.setStyleSheet("")
        self.said.setText("Copied the rows you see as CSV.")

    def _save_file(self) -> None:
        if not self.csv_text:
            toast(self, "There is no table to save yet.")
            return
        file, _ = QFileDialog.getSaveFileName(self, "Save the table", os.path.join(win.known_folder("Documents"), "table.csv"), "CSV files (*.csv);;All files (*)")
        if not file:
            return
        try:
            with open(file, "w", encoding="utf-8", newline="") as opened:
                opened.write(self.csv_text + "\n")
        except OSError as error:
            toast(self, f"Could not save it: {error.strerror or error}")
            return
        toast(self, f"Saved {os.path.basename(file)}.")

    def _remember(self) -> None:
        if not self.ready or not self.headers:
            return
        write_json(
            art(DATA),
            {
                "header": self.header.isChecked(),
                "sort": self.sort_by.currentText(),
                "order": self.order.currentIndex(),
                "source": self.source.toPlainText()[:50000],
            },
        )

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._remember()
        super().closeEvent(a0)
