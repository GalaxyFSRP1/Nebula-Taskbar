"""Contacts: a small address book. Imports and exports the .vcf cards and .csv files phones, Google, Outlook and Apple use."""

import csv
import io
import os
import re
import time
from typing import Any

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLineEdit, QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Ask, NebulaWindow, art, button, fill, label, mark, read_json, toast, write_json

FIELDS = ("name", "phone", "email", "org", "group", "note")
LIMITS = {"name": 80, "phone": 120, "email": 160, "org": 80, "group": 40, "note": 1000}


def read() -> list[dict[str, Any]]:
    found = read_json(art("contacts.json"), [])
    if not isinstance(found, list):
        return []
    rows = []
    for one in found:
        if isinstance(one, dict) and isinstance(one.get("id"), int):
            rows.append({"id": one["id"], **{key: str(one.get(key) or "")[:LIMITS[key]] for key in FIELDS}})
    return rows


def write(rows: list[dict[str, Any]]) -> None:
    write_json(art("contacts.json"), [one for one in rows if name(one)])


def name(one: dict[str, Any]) -> str:
    return one["name"] or one["org"] or one["phone"] or one["email"]


def next_id(rows: list[dict[str, Any]]) -> int:
    return max(int(time.time() * 1000), max((r["id"] for r in rows), default=0) + 1)


def _plain(text: str) -> str:
    return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) in "nN" else m.group(1), text)


def parse_cards(text: str) -> list[dict[str, str]]:
    """The people in a .vcf file, from a phone, Google, Outlook or Apple."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n[ \t]", "", text)  # long lines are folded
    found = []
    for part in re.findall(r"BEGIN:VCARD(.*?)END:VCARD", text, re.S | re.I):
        got: dict[str, str] = {}
        phones: list[str] = []
        emails: list[str] = []
        for line in part.split("\n"):
            if ":" not in line:
                continue
            head, value = line.split(":", 1)
            field = re.split(r"[;.]", head)[-1].strip().upper()
            value = value.strip()
            if field == "FN":
                got["name"] = _plain(value)
            elif field == "N" and "name" not in got:
                bits = [_plain(x) for x in value.split(";")]
                if len(bits) >= 2:
                    got["fallback"] = " ".join(x for x in (bits[1], bits[0]) if x).strip()
            elif field == "TEL":
                if decoded := _plain(value):
                    phones.append(decoded)
            elif field == "EMAIL":
                if decoded := _plain(value):
                    emails.append(decoded)
            elif field == "ORG":
                got["org"] = _plain(value).replace(";", " ").strip()
            elif field == "NOTE":
                got["note"] = _plain(value).strip()
            elif field == "CATEGORIES":
                got["group"] = _plain(value).replace(",", ", ").strip()
        who = got.get("name") or got.get("fallback") or ""
        if not who and not phones and not emails:
            continue
        found.append({
            "name": who[:LIMITS["name"]],
            "phone": " / ".join(phones)[:LIMITS["phone"]],
            "email": " / ".join(emails)[:LIMITS["email"]],
            "org": got.get("org", "")[:LIMITS["org"]],
            "group": got.get("group", "")[:LIMITS["group"]],
            "note": got.get("note", "")[:LIMITS["note"]],
        })
    return found


def _tidy(text: str) -> str:
    return text.replace("\\", "\\\\").replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")


def card(one: dict[str, Any]) -> str:
    lines = ["BEGIN:VCARD", "VERSION:3.0", f"FN:{_tidy(name(one))}"]
    for number in one["phone"].split(" / "):
        if number.strip():
            lines.append(f"TEL:{_tidy(number.strip())}")
    for address in one["email"].split(" / "):
        if address.strip():
            lines.append(f"EMAIL:{_tidy(address.strip())}")
    if one["org"]:
        lines.append(f"ORG:{_tidy(one['org'])}")
    if one["group"]:
        lines.append(f"CATEGORIES:{_tidy(one['group'])}")
    if one["note"]:
        lines.append(f"NOTE:{_tidy(one['note'])}")
    lines.append("END:VCARD")
    return "\r\n".join(lines)


def cards(rows: list[dict[str, Any]]) -> str:
    return "\r\n".join(card(one) for one in rows) + ("\r\n" if rows else "")


def _unique(values: list[str]) -> list[str]:
    seen: list[str] = []
    for value in values:
        value = value.strip()
        if value and value not in seen:
            seen.append(value)
    return seen


def parse_csv(text: str) -> list[dict[str, str]]:
    """The people in a CSV file, from Google Contacts, Outlook, a phone or one saved here."""
    stream = io.StringIO(text.replace("\r\n", "\n").replace("\r", "\n"))
    reader = csv.DictReader(stream)
    if not reader.fieldnames:
        return []
    keys = {name: re.sub(r"[^a-z0-9]+", "", (name or "").lower()) for name in reader.fieldnames}
    found = []
    for row in reader:
        name = first = middle = last = ""
        phones: list[str] = []
        emails: list[str] = []
        org = group = note = ""
        for column, raw in row.items():
            key = keys.get(column, "")
            value = (raw or "").strip()
            if not value:
                continue
            if key in ("name", "fullname", "displayname"):
                name = name or value
            elif key in ("firstname", "givenname", "first"):
                first = first or value
            elif key in ("middlename", "additionalname", "middle"):
                middle = middle or value
            elif key in ("lastname", "surname", "familyname", "last"):
                last = last or value
            elif "phone" in key or "mobile" in key or "tel" in key:
                if "type" not in key:
                    phones.append(value)
            elif "mail" in key:
                if "type" not in key:
                    emails.append(value)
            elif "organization" in key or "company" in key or key in ("org", "employer"):
                if "type" not in key and "title" not in key:
                    org = org or value
            elif "group" in key or key in ("categories", "category", "label", "labels"):
                if "type" not in key:
                    group = group or re.sub(r"^\*\s*", "", value).replace(":::", ", ").strip()
            elif key in ("note", "notes", "comment", "comments"):
                note = note or value
        who = name or " ".join(x for x in (first, middle, last) if x).strip()
        phones, emails = _unique(phones), _unique(emails)
        if not who and not phones and not emails:
            continue
        found.append({
            "name": who[:LIMITS["name"]],
            "phone": " / ".join(phones)[:LIMITS["phone"]],
            "email": " / ".join(emails)[:LIMITS["email"]],
            "org": org[:LIMITS["org"]],
            "group": group[:LIMITS["group"]],
            "note": note[:LIMITS["note"]],
        })
    return found


def csv_text(rows: list[dict[str, Any]]) -> str:
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\r\n")
    writer.writerow(["Name", "Phone", "Email", "Company", "Group", "Note"])
    for one in rows:
        writer.writerow([name(one), one["phone"], one["email"], one["org"], one["group"], one["note"]])
    return stream.getvalue()


def import_file(rows: list[dict[str, Any]], path: str) -> tuple[int, int]:
    """Adds the people in a .vcf or .csv file that are not there yet. Returns how many are new, and how many were in it."""
    if os.path.getsize(path) > 200_000_000:
        raise OSError("too big")
    with open(path, encoding="utf-8-sig", errors="replace") as file:
        text = file.read()
    found = parse_csv(text) if path.lower().endswith(".csv") else parse_cards(text)
    have = {(one["name"].lower(), one["phone"].lower(), one["email"].lower()) for one in rows}
    new = 0
    for person in found:
        key = (person["name"].lower(), person["phone"].lower(), person["email"].lower())
        if key in have:
            continue
        have.add(key)
        rows.append({"id": next_id(rows), **person})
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


class Contacts(NebulaWindow):
    app_name, app_code = "Contacts", "\ue8d4"

    def __init__(self, rest: str = ""):
        super().__init__("Contacts", (940, 620), (720, 460))
        self.rows = read()
        self.id = self.rows[0]["id"] if self.rows else 0
        self.filling = False
        self.tools.addWidget(button("New contact", self.new, "", "Ctrl+N"))
        self.tools.addWidget(button("From a file...", self.bring, "", "A .vcf or .csv file from your phone, Google, Outlook or Apple"))
        self.tools.addWidget(button("Save as a file...", self.save, "", "A .vcf card file or a .csv spreadsheet"))
        whole = QHBoxLayout()
        whole.setContentsMargins(14, 2, 16, 14)
        whole.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a name, a number or a group")
        self.search.textChanged.connect(lambda _: self.show_())
        left.addWidget(self.search)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFixedWidth(246)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 4, 0)
        self.list.setSpacing(4)
        area.setWidget(holder)
        left.addWidget(area, 1)
        who = label(f"{len(self.rows)} people" if len(self.rows) != 1 else "1 person", "dim")
        self.count = who
        left.addWidget(who)
        whole.addLayout(left)
        right = QVBoxLayout()
        right.setSpacing(8)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Name")
        self.name.setMaxLength(LIMITS["name"])
        right.addWidget(self.name)
        pair = QHBoxLayout()
        pair.setSpacing(8)
        self.phone, self.email = QLineEdit(), QLineEdit()
        self.phone.setPlaceholderText("Phone")
        self.email.setPlaceholderText("Email")
        self.phone.setMaxLength(LIMITS["phone"])
        self.email.setMaxLength(LIMITS["email"])
        pair.addWidget(self.phone, 1)
        pair.addWidget(self.email, 1)
        right.addLayout(pair)
        more = QHBoxLayout()
        more.setSpacing(8)
        self.org, self.group = QLineEdit(), QLineEdit()
        self.org.setPlaceholderText("Company")
        self.group.setPlaceholderText("Group, like Family")
        self.org.setMaxLength(LIMITS["org"])
        self.group.setMaxLength(LIMITS["group"])
        more.addWidget(self.org, 1)
        more.addWidget(self.group, 1)
        right.addLayout(more)
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText("Notes")
        right.addWidget(fill(self.note), 1)
        foot = QHBoxLayout()
        self.hint = label("", "dim", True)
        foot.addWidget(self.hint, 1)
        foot.addWidget(button("Copy phone", self.copy_phone))
        foot.addWidget(button("Copy email", self.copy_email))
        foot.addWidget(button("Delete", self.drop))
        right.addLayout(foot)
        whole.addLayout(right, 1)
        self.body.addLayout(whole, 1)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(400)
        self.wait.timeout.connect(self.keep)
        for box in (self.name, self.phone, self.email, self.org, self.group, self.note):
            box.textChanged.connect(self._typed)
        if not self.rows:
            self.new()
        self.pick(self.id)
        if rest:
            self.search.setText(rest)
        QTimer.singleShot(0, self.search.setFocus)

    def go(self, rest: str) -> None:
        if rest:
            self.search.setText(rest)

    def one(self) -> dict[str, Any] | None:
        return next((r for r in self.rows if r["id"] == self.id), None)

    def new(self) -> None:
        self.keep()
        empty = next((r for r in self.rows if not any(r[key] for key in FIELDS)), None)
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
        self.phone.setText(one["phone"])
        self.email.setText(one["email"])
        self.org.setText(one["org"])
        self.group.setText(one["group"])
        self.note.setPlainText(one["note"])
        self.filling = False
        self.show_()

    def _typed(self) -> None:
        if not self.filling:
            self.wait.start()

    def keep(self) -> None:
        self.wait.stop()
        if one := self.one():
            new = {"name": self.name.text().strip(), "phone": self.phone.text().strip(), "email": self.email.text().strip(),
                   "org": self.org.text().strip(), "group": self.group.text().strip(), "note": self.note.toPlainText()[:LIMITS["note"]]}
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
            if not all(w in f"{one['name']} {one['phone']} {one['email']} {one['org']} {one['group']} {one['note']}".lower() for w in words):
                continue
            if not name(one):
                continue
            shown += 1
            second = one["org"] or one["phone"] or one["email"]
            made = button(name(one)[:26] + (f"\n{second[:30]}" if second else ""), lambda key=one["id"]: self.pick(key), "nav")
            made.setMinimumHeight(46 if second else 34)
            mark(made, one["id"] == self.id)
            self.list.addWidget(made)
        self.list.addStretch(1)
        real = len([one for one in self.rows if name(one)])
        self.count.setText(f"{real} people" if real != 1 else "1 person")
        one = self.one()
        if one and name(one) and not any(one[key] for key in ("phone", "email")):
            self.hint.setText("Add a phone number or an email, so you can copy it here")
        else:
            self.hint.setText("Saved by itself. Find a person in the search on the left" if real else "No one here yet. New contact adds the first one")

    def copy_phone(self) -> None:
        self.keep()
        one = self.one()
        toast(self, f"Copied {one['phone']}" if one and one["phone"] and _copy(one["phone"]) else "There is no phone number yet")

    def copy_email(self) -> None:
        self.keep()
        one = self.one()
        toast(self, f"Copied {one['email']}" if one and one["email"] and _copy(one["email"]) else "There is no email yet")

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
            toast(self, "Contact deleted")

        Ask(self, f"Delete {name(one)}?", "They are gone from your contacts.", [("Delete", gone), ("Keep them", None)])

    def bring(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "A file with contacts", win.known_folder("Downloads"), "Contacts (*.vcf *.csv);;vCard (*.vcf);;CSV (*.csv)")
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
        toast(self, f"{new} new contact{'' if new == 1 else 's'}" if new else "They are all here already" if found else "Nobody in there has a name or number")

    def save(self) -> None:
        self.keep()
        rows = [one for one in self.rows if name(one)]
        if not rows:
            toast(self, "There is no one to save yet")
            return
        start = os.path.join(win.known_folder("Documents"), "contacts.vcf")
        path, chosen = QFileDialog.getSaveFileName(self, "Save your contacts", start, "Contacts (*.vcf *.csv);;vCard (*.vcf);;CSV (*.csv)")
        if not path:
            return
        if not path.lower().endswith((".vcf", ".csv")):
            path += ".csv" if "CSV" in chosen.upper() else ".vcf"
        as_csv = path.lower().endswith(".csv")
        try:
            with open(path, "w", encoding="utf-8-sig" if as_csv else "utf-8", newline="") as file:
                file.write(csv_text(rows) if as_csv else cards(rows))
        except OSError:
            toast(self, "That folder can't be written to")
            return
        toast(self, f"Saved {len(rows)} contact{'' if len(rows) == 1 else 's'}")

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
