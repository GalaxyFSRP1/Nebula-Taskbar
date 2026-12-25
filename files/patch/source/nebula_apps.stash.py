"""Stash: where your things are, what they cost, their serial numbers and when the warranty ends. Files stay on your PC."""

import csv
import io
import os
import re
import time
from datetime import date
from typing import Any

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLineEdit, QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Ask, NebulaWindow, art, button, fill, label, mark, read_json, toast, write_json

FIELDS = ("name", "place", "category", "serial", "price", "warranty", "note")
LIMITS = {"name": 120, "place": 120, "category": 60, "serial": 120, "price": 40, "warranty": 10, "note": 1000}
HEADERS = {"name": "Name", "place": "Place", "category": "Category", "serial": "Serial", "price": "Price", "warranty": "Warranty until", "note": "Note"}


def read() -> list[dict[str, Any]]:
    found = read_json(art("stash.json"), [])
    if not isinstance(found, list):
        return []
    rows = []
    for one in found:
        if isinstance(one, dict) and isinstance(one.get("id"), int):
            rows.append({"id": one["id"], **{key: str(one.get(key) or "")[:LIMITS[key]] for key in FIELDS}})
    return rows


def write(rows: list[dict[str, Any]]) -> None:
    write_json(art("stash.json"), [one for one in rows if label_of(one)])


def next_id(rows: list[dict[str, Any]]) -> int:
    return max(int(time.time() * 1000), max((r["id"] for r in rows), default=0) + 1)


def label_of(one: dict[str, Any]) -> str:
    return one["name"] or one["serial"] or one["place"]


def day(text: str) -> date | None:
    match = re.match(r"^\s*(\d{4})-(\d{1,2})-(\d{1,2})\s*$", text or "")
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def warranty_text(one: dict[str, Any]) -> str:
    until = day(one["warranty"])
    if not until:
        return ""
    left = (until - date.today()).days
    if left == 0:
        return "Warranty ends today"
    if left > 0:
        return f"Warranty ends in {left} day{'' if left == 1 else 's'}"
    return f"Warranty ended {-left} day{'' if left == -1 else 's'} ago"


def _number(text: str) -> float:
    match = re.search(r"-?\d+(?:[.,]\d+)?", (text or "").replace(" ", ""))
    if not match:
        return 0.0
    try:
        return float(match.group(0).replace(",", "."))
    except ValueError:
        return 0.0


def total_value(rows: list[dict[str, Any]]) -> float:
    return sum(_number(one["price"]) for one in rows)


def parse_csv(text: str) -> list[dict[str, str]]:
    """Things from a CSV file. Looks for the names of the columns, in any order."""
    stream = io.StringIO(text.replace("\r\n", "\n").replace("\r", "\n"))
    reader = csv.DictReader(stream)
    if not reader.fieldnames:
        return []
    keys = {name: re.sub(r"[^a-z0-9]+", "", (name or "").lower()) for name in reader.fieldnames}
    found = []
    for row in reader:
        got: dict[str, str] = {}
        first = last = ""
        phones, emails = [], []
        for name, raw in row.items():
            key = keys.get(name, "")
            value = (raw or "").strip()
            if not value:
                continue
            if key in ("firstname", "givenname", "first"):
                first = value
            elif key in ("lastname", "surname", "familyname", "last"):
                last = value
            elif key in ("name", "thing", "item", "itemname", "title", "product", "description"):
                got.setdefault("name", value)
            elif key in ("place", "location", "where", "room", "storage", "drawer"):
                got.setdefault("place", value)
            elif key in ("category", "kind", "type", "group", "tag", "tags"):
                got.setdefault("category", value)
            elif key in ("serial", "serialnumber", "sn", "code", "model"):
                got.setdefault("serial", value)
            elif key in ("price", "cost", "value", "paid", "amount"):
                got.setdefault("price", value)
            elif key in ("warranty", "warrantyuntil", "warrantyend", "warrantyexpires", "guarantee", "expires", "expiry", "until", "expireson"):
                found_day = day(value)
                if found_day:
                    got.setdefault("warranty", found_day.isoformat())
            elif key in ("note", "notes", "remark", "remarks", "comment", "comments"):
                got.setdefault("note", value)
            elif "phone" in key or "mobile" in key or "tel" in key:
                if "type" not in key:
                    phones.append(value)
            elif "mail" in key:
                if "type" not in key:
                    emails.append(value)
        got["name"] = got.get("name") or " ".join(x for x in (first, last) if x).strip()
        if not got["name"] and not got.get("serial") and not got.get("place"):
            continue
        found.append({key: (got.get(key, "") or "")[:LIMITS[key]] for key in FIELDS})
    return found


def csv_text(rows: list[dict[str, Any]]) -> str:
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\r\n")
    writer.writerow([HEADERS[key] for key in FIELDS])
    for one in rows:
        writer.writerow([one[key] for key in FIELDS])
    return stream.getvalue()


def import_file(rows: list[dict[str, Any]], path: str) -> tuple[int, int]:
    """Adds the things in a .csv file that are not here yet. Returns how many are new, and how many were in it."""
    if os.path.getsize(path) > 200_000_000:
        raise OSError("too big")
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as file:
        found = parse_csv(file.read())
    have = {(one["name"].lower(), one["serial"].lower(), one["place"].lower()) for one in rows}
    new = 0
    for thing in found:
        key = (thing["name"].lower(), thing["serial"].lower(), thing["place"].lower())
        if key in have:
            continue
        have.add(key)
        rows.append({"id": next_id(rows), **thing})
        new += 1
    if new:
        write(rows)
    return new, len(found)


def _copy(text: str) -> bool:
    board = QApplication.clipboard()
    if board and text:
        board.setText(text)
        return True
    return False


class Stash(NebulaWindow):
    app_name, app_code = "Stash", "\ue74e"

    def __init__(self, rest: str = ""):
        super().__init__("Stash", (960, 640), (720, 470))
        self.rows = read()
        self.id = self.rows[0]["id"] if self.rows else 0
        self.filling = False
        self.tools.addWidget(button("New thing", self.new, "", "Ctrl+N"))
        self.tools.addWidget(button("From a .csv...", self.bring, "", "A spreadsheet of your things"))
        self.tools.addWidget(button("Save as .csv...", self.save, "", "For a spreadsheet or a backup"))
        whole = QHBoxLayout()
        whole.setContentsMargins(14, 2, 16, 14)
        whole.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a thing, a place, a serial")
        self.search.textChanged.connect(lambda _: self.show_())
        left.addWidget(self.search)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFixedWidth(258)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 4, 0)
        self.list.setSpacing(4)
        area.setWidget(holder)
        left.addWidget(area, 1)
        self.count = label("", "dim")
        left.addWidget(self.count)
        whole.addLayout(left)
        right = QVBoxLayout()
        right.setSpacing(8)
        self.name = QLineEdit()
        self.name.setPlaceholderText("What is it? Like: Camera, or Bike")
        self.name.setMaxLength(LIMITS["name"])
        right.addWidget(self.name)
        pair = QHBoxLayout()
        pair.setSpacing(8)
        self.place, self.category = QLineEdit(), QLineEdit()
        self.place.setPlaceholderText("Where it is, like: Desk drawer")
        self.category.setPlaceholderText("Kind, like: Electronics")
        self.place.setMaxLength(LIMITS["place"])
        self.category.setMaxLength(LIMITS["category"])
        pair.addWidget(self.place, 1)
        pair.addWidget(self.category, 1)
        right.addLayout(pair)
        pair = QHBoxLayout()
        pair.setSpacing(8)
        self.serial, self.price, self.warranty = QLineEdit(), QLineEdit(), QLineEdit()
        self.serial.setPlaceholderText("Serial or model")
        self.price.setPlaceholderText("Price or value")
        self.warranty.setPlaceholderText("Warranty until: 2027-05-01")
        self.serial.setMaxLength(LIMITS["serial"])
        self.price.setMaxLength(LIMITS["price"])
        self.warranty.setMaxLength(LIMITS["warranty"])
        pair.addWidget(self.serial, 1)
        pair.addWidget(self.price, 1)
        pair.addWidget(self.warranty, 1)
        right.addLayout(pair)
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText("Receipt number, who you bought it from, repairs, anything else")
        right.addWidget(fill(self.note), 1)
        foot = QHBoxLayout()
        self.hint = label("", "dim", True)
        foot.addWidget(self.hint, 1)
        foot.addWidget(button("Copy serial", self.copy))
        foot.addWidget(button("Delete", self.drop))
        right.addLayout(foot)
        whole.addLayout(right, 1)
        self.body.addLayout(whole, 1)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(400)
        self.wait.timeout.connect(self.keep)
        for box in (self.name, self.place, self.category, self.serial, self.price, self.warranty, self.note):
            box.textChanged.connect(self._typed)
        if not self.rows:
            self.new()
        self.pick(self.id)
        if rest:
            self.search.setText(rest)
        QTimer.singleShot(0, self.name.setFocus)

    def go(self, rest: str) -> None:
        if rest:
            self.search.setText(rest)

    def one(self) -> dict[str, Any] | None:
        return next((r for r in self.rows if r["id"] == self.id), None)

    def new(self) -> None:
        self.keep()
        empty = next((r for r in self.rows if not label_of(r)), None)
        if not empty:
            empty = {"id": next_id(self.rows), **{key: "" for key in FIELDS}}
            self.rows.insert(0, empty)
        self.search.clear()
        self.pick(empty["id"])
        self.name.setFocus()

    def pick(self, key: int) -> None:
        if key != self.id:
            self.keep()
        self.id = key
        one = self.one() or {key: "" for key in FIELDS}
        self.filling = True
        self.name.setText(one["name"])
        self.place.setText(one["place"])
        self.category.setText(one["category"])
        self.serial.setText(one["serial"])
        self.price.setText(one["price"])
        self.warranty.setText(one["warranty"])
        self.note.setPlainText(one["note"])
        self.filling = False
        self.show_()

    def _typed(self) -> None:
        if not self.filling:
            self.wait.start()

    def keep(self) -> None:
        self.wait.stop()
        if one := self.one():
            new = {key: (self.warranty.text().strip()[:LIMITS["warranty"]] if key == "warranty" else
                         self.note.toPlainText()[:LIMITS["note"]] if key == "note" else
                         getattr(self, key).text().strip()[:LIMITS[key]]) for key in FIELDS}
            if new["warranty"] and not day(new["warranty"]):
                new["warranty"] = one["warranty"]
                self.filling = True
                self.warranty.setText(new["warranty"])
                self.filling = False
                toast(self, "Use the date like 2027-05-01")
            if any(one[key] != value for key, value in new.items()):
                one.update(new)
                write(self.rows)
                self.show_()

    def show_(self) -> None:
        while item := self.list.takeAt(0):
            if made := item.widget():
                made.deleteLater()
        words = self.search.text().lower().split()
        shown = 0
        for one in self.rows:
            if not label_of(one):
                continue
            if not all(w in f"{one['name']} {one['place']} {one['category']} {one['serial']} {one['price']} {one['warranty']} {one['note']}".lower() for w in words):
                continue
            shown += 1
            second = one["place"] or one["category"] or one["serial"]
            made = button(label_of(one)[:26] + (f"\n{second[:34]}" if second else ""), lambda key=one["id"]: self.pick(key), "nav")
            made.setMinimumHeight(46 if second else 34)
            mark(made, one["id"] == self.id)
            self.list.addWidget(made)
        self.list.addStretch(1)
        real = len([one for one in self.rows if label_of(one)])
        total = total_value([one for one in self.rows if label_of(one)])
        self.count.setText(f"{real} thing{'' if real == 1 else 's'}" + (f" · {total:.2f}" if total else ""))
        one = self.one()
        if one and one["warranty"] and day(one["warranty"]):
            when = warranty_text(one)
            self.hint.setText(f"{when}. Saved by itself" if when else "Saved by itself")
        else:
            self.hint.setText("Saved by itself. Warranty dates look like 2027-05-01" if real else "Nothing here yet. New thing adds the first one")

    def copy(self) -> None:
        self.keep()
        one = self.one()
        toast(self, f"Copied {one['serial']}" if one and one["serial"] and _copy(one["serial"]) else "There is no serial number yet")

    def drop(self) -> None:
        if not (one := self.one()):
            return

        def gone() -> None:
            self.rows = [r for r in self.rows if r["id"] != one["id"]]
            write(self.rows)
            self.id = 0
            if self.rows:
                self.pick(self.rows[0]["id"])
            else:
                self.new()
            toast(self, "Thing deleted")

        Ask(self, f"Delete {label_of(one)}?", "It is gone from your stash.", [("Delete", gone), ("Keep it", None)])

    def bring(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "A spreadsheet of your things", win.known_folder("Downloads"), "CSV (*.csv)")
        if path:
            self.bring_file(path)

    def bring_file(self, path: str) -> None:
        try:
            new, found = import_file(self.rows, path)
        except (OSError, csv.Error):
            toast(self, "This file can't be read")
            return
        self.rows = read()
        if self.rows and not self.one():
            self.pick(self.rows[0]["id"])
        self.show_()
        toast(self, f"{new} new thing{'' if new == 1 else 's'}" if new else "They are all here already" if found else "Nothing in there has a name, serial or place")

    def save(self) -> None:
        self.keep()
        rows = [one for one in self.rows if label_of(one)]
        if not rows:
            toast(self, "There is nothing to save yet")
            return
        start = os.path.join(win.known_folder("Documents"), "stash.csv")
        path, _ = QFileDialog.getSaveFileName(self, "Save your things", start, "CSV (*.csv)")
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as file:
                file.write(csv_text(rows))
        except OSError:
            toast(self, "That folder can't be written to")
            return
        toast(self, f"Saved {len(rows)} thing{'' if len(rows) == 1 else 's'}")

    def keyPressEvent(self, a0: Any) -> None:
        from PyQt6.QtCore import Qt

        if a0.modifiers() & Qt.KeyboardModifier.ControlModifier and a0.key() == Qt.Key.Key_N:
            self.new()
        elif a0.modifiers() & Qt.KeyboardModifier.ControlModifier and a0.key() == Qt.Key.Key_F:
            self.search.setFocus()
            self.search.selectAll()
        else:
            super().keyPressEvent(a0)

    def closeEvent(self, a0: Any) -> None:
        self.keep()
        super().closeEvent(a0)
