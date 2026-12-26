"""Data lab: tidy JSON, turn JSON into CSV and back, encode Base64 or links, and read a JWT's header and payload."""

import base64
import binascii
import csv
import io
import json
import os
import urllib.parse
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QPlainTextEdit, QSplitter, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "data.json"
MOST = 2_000_000  # letters


def _json_error(error: json.JSONDecodeError) -> ValueError:
    return ValueError(f"Not valid JSON: {error.msg} at line {error.lineno}, column {error.colno}")


def tidy_json(text: str, compact: bool = False) -> str:
    if not text.strip():
        raise ValueError("There is no JSON to tidy yet")
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise _json_error(error) from error
    if compact:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return json.dumps(value, ensure_ascii=False, indent=2)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (str, int, float, bool)):
        return str(value)
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def json_to_csv(text: str) -> str:
    if not text.strip():
        raise ValueError("There is no JSON to turn into CSV yet")
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise _json_error(error) from error
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, list) or not value:
        raise ValueError("JSON to CSV needs a list of objects, like [{\"name\": \"Sam\"}]")
    rows: list[list[Any]] = []
    if all(isinstance(one, dict) for one in value):
        fields: list[str] = []
        for one in value:
            for key in one:
                if str(key) not in fields:
                    fields.append(str(key))
        if not fields:
            raise ValueError("Those JSON objects have no fields to put in columns")
        rows.append(fields)
        for one in value:
            rows.append([_cell(one.get(name)) for name in fields])
    elif all(isinstance(one, list) for one in value):
        for one in value:
            rows.append([_cell(cell) for cell in one])
    else:
        raise ValueError("JSON to CSV works on a list of objects or a list of lists")
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerows(rows)
    return out.getvalue().rstrip("\n")


def sniff_delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:30])
    if not sample.strip():
        return ","
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        first = sample.splitlines()[0]
        counts = {one: first.count(one) for one in ",;\t|"}
        best = max(counts, key=lambda one: counts[one])
        return best if counts[best] > 0 else ","


def csv_to_json(text: str) -> str:
    clean = text.lstrip("\ufeff")
    if not clean.strip():
        raise ValueError("There is no CSV to turn into JSON yet")
    delim = sniff_delimiter(clean)
    try:
        rows = [row for row in csv.reader(io.StringIO(clean), delimiter=delim) if any(cell.strip() for cell in row)]
    except csv.Error as error:
        raise ValueError(f"Not valid CSV: {error}") from error
    if not rows:
        raise ValueError("There are no rows in that CSV")
    width = max(len(row) for row in rows)
    header = [str(cell).strip() for cell in rows[0]]
    while len(header) < width:
        header.append(f"column{len(header) + 1}")
    names: list[str] = []
    seen: dict[str, int] = {}
    for index, name in enumerate(header):
        key = name or f"column{index + 1}"
        if key in seen:
            seen[key] += 1
            key = f"{key}_{seen[key]}"
        else:
            seen[key] = 1
        names.append(key)
    items = []
    for row in rows[1:]:
        padded = row + [""] * (width - len(row))
        items.append({names[i]: padded[i] for i in range(width)})
    return json.dumps(items, ensure_ascii=False, indent=2)


def base64_encode(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def base64_decode(text: str) -> str:
    clean = "".join(text.split()).replace("-", "+").replace("_", "/")
    if not clean:
        raise ValueError("There is no Base64 to decode yet")
    padded = clean + "=" * ((4 - len(clean) % 4) % 4)
    try:
        raw = base64.b64decode(padded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError("That is not valid Base64") from error
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError("That Base64 does not hold plain UTF-8 text") from error


def url_encode(text: str) -> str:
    return urllib.parse.quote(text, safe="")


def url_decode(text: str) -> str:
    try:
        return urllib.parse.unquote(text, errors="strict")
    except UnicodeDecodeError as error:
        raise ValueError("That link encoding does not make valid text") from error


def _b64json(part: str, what: str) -> Any:
    clean = part.strip().replace("-", "+").replace("_", "/")
    if not clean:
        raise ValueError(f"The {what} of that token is empty")
    padded = clean + "=" * ((4 - len(clean) % 4) % 4)
    try:
        raw = base64.b64decode(padded, validate=True)
        return json.loads(raw.decode("utf-8"))
    except (binascii.Error, ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"The {what} of that token is not Base64 JSON") from error


def jwt_decode(text: str) -> str:
    token = text.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    parts = token.split(".")
    if len(parts) < 2:
        raise ValueError("A JWT has three parts separated by dots, like header.payload.signature")
    header = _b64json(parts[0], "header")
    payload = _b64json(parts[1], "payload")
    shown = {"header": header, "payload": payload, "signature": "present, not checked" if len(parts) > 2 and parts[2] else "missing, not checked"}
    return json.dumps(shown, ensure_ascii=False, indent=2)


class Pane(QPlainTextEdit):
    """One side of Data lab. A text file can be dropped on it."""

    def __init__(self, placeholder: str, read_only: bool = False) -> None:
        super().__init__()
        self.setPlaceholderText(placeholder)
        self.setReadOnly(read_only)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setStyleSheet("QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 13px; } QAbstractScrollArea::corner { background: transparent; border: none; }")


class DataLab(NebulaWindow):
    app_name, app_code = "Data lab", "\ue943"

    def __init__(self, rest: str = ""):
        super().__init__("Data lab", (1000, 720), (680, 500))
        self.setAcceptDrops(True)
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(9)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Data lab", "h2"))
        top.addStretch(1)
        top.addWidget(label("Input on the left, result on the right", "dim"))
        room.addLayout(top)

        format_row = QHBoxLayout()
        format_row.setSpacing(8)
        format_row.addWidget(label("Format", "dim"))
        for title, tip, work in (
            ("Tidy JSON", "Indent JSON so it is easy to read", self._tidy),
            ("One-line JSON", "Remove the spaces and newlines from JSON", lambda text: (tidy_json(text, True), "Made the JSON one line.")),
            ("JSON to CSV", "Turn a list of JSON objects into a CSV table", self._to_csv),
            ("CSV to JSON", "Turn a CSV table into a list of JSON objects", self._to_json),
        ):
            format_row.addWidget(button(title, lambda work=work: self._run(work), "", tip))
        format_row.addStretch(1)
        room.addLayout(format_row)

        encode_row = QHBoxLayout()
        encode_row.setSpacing(8)
        encode_row.addWidget(label("Encode", "dim"))
        for title, tip, work in (
            ("Base64 encode", "Encode the text as Base64", lambda text: (base64_encode(text), "Encoded as Base64.")),
            ("Base64 decode", "Decode Base64 back to text", lambda text: (base64_decode(text), "Decoded from Base64.")),
            ("URL encode", "Make text safe to put in a link", lambda text: (url_encode(text), "Encoded for a link.")),
            ("URL decode", "Decode text from a link", lambda text: (url_decode(text), "Decoded from a link.")),
            ("Decode JWT", "Show the header and payload without checking the signature", self._jwt),
        ):
            encode_row.addWidget(button(title, lambda work=work: self._run(work), "", tip))
        encode_row.addStretch(1)
        room.addLayout(encode_row)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        left = QWidget()
        left_box = QVBoxLayout(left)
        left_box.setContentsMargins(0, 0, 0, 0)
        left_box.setSpacing(6)
        left_box.addWidget(label("Input", "dim"))
        self.source = Pane("Paste JSON or CSV here, or drop a text file on the window.")
        self.source.setPlainText(str(saved.get("input") or ""))
        left_box.addWidget(self.source, 1)
        split.addWidget(left)
        right = QWidget()
        right_box = QVBoxLayout(right)
        right_box.setContentsMargins(0, 0, 0, 0)
        right_box.setSpacing(6)
        right_box.addWidget(label("Result", "dim"))
        self.output = Pane("The result appears here.", True)
        right_box.addWidget(self.output, 1)
        split.addWidget(right)
        split.setSizes([500, 500])
        room.addWidget(split, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(button("Open file", self._open, "", "Open a text file into the input"))
        actions.addWidget(button("Save result", self._save_file, "", "Save the result as a text file"))
        actions.addWidget(button("Copy result", self._copy, "main", "Copy the result to the clipboard"))
        actions.addWidget(button("Use result as input", self._swap, "", "Put the result into the input box"))
        actions.addWidget(button("Clear", self._clear, "", "Clear the input and result"))
        actions.addStretch(1)
        self.said = label("Pick what to do above. Nothing is uploaded.", "dim", True)
        actions.addWidget(self.said, 1)
        room.addLayout(actions)
        self.body.addLayout(room, 1)
        if rest and os.path.isfile(rest.strip()):
            self._load_file(rest.strip())

    def _tidy(self, text: str) -> tuple[str, str]:
        result = tidy_json(text)
        return result, f"Tidied JSON, {len(result)} characters."

    def _to_csv(self, text: str) -> tuple[str, str]:
        result = json_to_csv(text)
        rows = max(0, len(result.splitlines()) - 1)
        return result, f"Converted to CSV, {rows} row{'s' if rows != 1 else ''}."

    def _to_json(self, text: str) -> tuple[str, str]:
        result = csv_to_json(text)
        rows = len(json.loads(result))
        return result, f"Converted to JSON, {rows} row{'s' if rows != 1 else ''}."

    def _jwt(self, text: str) -> tuple[str, str]:
        result = jwt_decode(text)
        return result, "Read the header and payload. The signature was not checked."

    def _run(self, work: Any) -> None:
        try:
            result, message = work(self.source.toPlainText())
        except (ValueError, TypeError) as error:
            message = str(error) or "That text is not the right shape"
            self.said.setText(f"Could not do that: {message}")
            self.said.setStyleSheet("color: #ff8da1;")
            toast(self, f"Could not do that: {message}")
            return
        self.output.setPlainText(result)
        self.said.setText(message)
        self.said.setStyleSheet("")
        self._remember()

    def _copy(self) -> None:
        result = self.output.toPlainText()
        if not result:
            toast(self, "There is no result to copy yet.")
            return
        QApplication.clipboard().setText(result)
        toast(self, "Copied the result.")

    def _swap(self) -> None:
        result = self.output.toPlainText()
        if not result:
            toast(self, "There is no result to use yet.")
            return
        self.source.setPlainText(result)
        self.output.clear()
        self.said.setText("Put the result into the input.")
        self.said.setStyleSheet("")
        self._remember()

    def _clear(self) -> None:
        self.source.clear()
        self.output.clear()
        self.said.setText("Cleared. Paste something new above.")
        self.said.setStyleSheet("")
        self._remember()

    def _open(self) -> None:
        file, _ = QFileDialog.getOpenFileName(self, "A text file", win.known_folder("Documents"))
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
            toast(self, "That file is too big for Data lab.")
            return
        if b"\0" in raw[:8000]:
            toast(self, "That is not a text file.")
            return
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", "replace")
        self.source.setPlainText(text)
        self.said.setText(f"Opened {os.path.basename(path)}.")
        self.said.setStyleSheet("")
        self._remember()

    def _save_file(self) -> None:
        result = self.output.toPlainText()
        if not result:
            toast(self, "There is no result to save yet.")
            return
        file, _ = QFileDialog.getSaveFileName(self, "Save the result", os.path.join(win.known_folder("Documents"), "result.txt"), "Text files (*.txt *.json *.csv);;All files (*)")
        if not file:
            return
        try:
            with open(file, "w", encoding="utf-8", newline="") as opened:
                opened.write(result)
        except OSError as error:
            toast(self, f"Could not save it: {error.strerror or error}")
            return
        toast(self, f"Saved {os.path.basename(file)}.")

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

    def _remember(self) -> None:
        write_json(art(DATA), {"input": self.source.toPlainText()[:200_000]})

    def closeEvent(self, a0: Any) -> None:
        self._remember()
        super().closeEvent(a0)
