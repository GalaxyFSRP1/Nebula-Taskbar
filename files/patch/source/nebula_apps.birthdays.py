"""Birthdays and other days that come back every year. They live in the calendar, so it shows and tells them too."""

import os
import re
from calendar import monthrange
from datetime import date
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import days, win
from nebula_apps.look import Ask, Combo, NebulaWindow, art, button, label, look, toast, write_json

KINDS = (("Birthday", "birthday"), ("Anniversary", "since"))
TELL = (("On the day", 0, -1), ("A week before and on the day", 0, 10080), ("The day before and on the day", 0, 1440), ("Don't tell me", -1, -1))


def every() -> list[dict[str, Any]]:
    return [one for one in days.read() if one.get("born")]


def next_day(one: dict[str, Any], today: date | None = None) -> date:
    """The next time, today counts. In years without a 29 February it is the 28th."""
    today = today or date.today()
    _, month, day = map(int, one["day"].split("-"))
    for year in (today.year, today.year + 1):
        when = date(year, month, min(day, monthrange(year, month)[1]))
        if when >= today:
            return when
    return today


def age(one: dict[str, Any], day: date) -> int:
    """How old someone gets on that day, or 0 when nobody said the year."""
    return max(0, day.year - int(one["day"][:4])) if one.get("year") else 0


def words(one: dict[str, Any], day: date) -> str:
    years = age(one, day)
    if one.get("kind") == "since":
        return f"{one['born']}: {years} year{'' if years == 1 else 's'}" if years else str(one["born"])
    return f"{one['born']} turns {years}" if years else f"{one['born']}'s birthday"


def make(name: str, got: tuple[int, int, int], kind: str = "birthday", early: int = 0, also: int = 10080, gift: str = "") -> dict[str, Any]:
    year, month, day = got
    title = f"{name}'s birthday" if kind == "birthday" else name
    return {"day": f"{year or 2000:04d}-{month:02d}-{day:02d}", "time": "", "title": title, "repeat": "year", "early": early, "also": also, "born": name, "kind": kind, "year": bool(year), "gift": gift}


def understand(text: str) -> tuple[str, tuple[int, int, int]] | None:
    """ "Sam 14 May 1990" """
    parts = text.split()
    for count in (3, 2, 1):
        if len(parts) > count and (got := days.read_day(" ".join(parts[-count:]))) and got[0] <= date.today().year:
            return " ".join(parts[:-count])[:80], got
    return None


def add(text: str) -> str:
    if not (got := understand(text)):
        return ""
    new = make(*got)
    keep([*(o for o in every() if o["born"].lower() != got[0].lower() or o.get("kind") != "birthday"), new])
    return words(new, next_day(new))


def keep(mine: list[dict[str, Any]]) -> None:
    """Writes the birthdays and leaves everything else in the calendar as it is."""
    write_json(art("days.json"), [one for one in days.read() if not one.get("born")] + mine)


def read_cards(text: str) -> list[tuple[str, tuple[int, int, int]]]:
    """Who has a birthday in a file with contacts from a phone, Google, Outlook or Apple."""
    text = re.sub(r"\r?\n[ \t]", "", text)
    found = []
    for part in re.findall(r"BEGIN:VCARD(.*?)END:VCARD", text, re.S | re.I):
        born = re.search(r"^(?:item\d+\.)?BDAY[^:\r\n]*:(--|\d{4}-?)(\d\d)-?(\d\d)", part, re.M | re.I)
        name = re.search(r"^FN[^:\r\n]*:(.+)$", part, re.M | re.I)
        if not born or not name:
            continue
        year = 0 if born[1] == "--" else int(born[1][:4])
        if re.search(r"X-APPLE-OMIT-YEAR", part, re.I) and year == 1604:  # how Apple says that it doesn't know
            year = 0
        if got := days.read_day(f"{year or 2000:04d}-{born[2]}-{born[3]}"):
            found.append((re.sub(r"\\(.)", r"\1", name[1].strip())[:80], (year, got[1], got[2])))
    return found


class Birthdays(NebulaWindow):
    app_name, app_code = "Birthdays", "\ue77b"

    def __init__(self, rest: str = ""):
        super().__init__("Birthdays", (820, 620), (680, 460))
        self.changing: dict[str, Any] | None = None
        self.tools.addWidget(button("From my contacts...", self.bring, "", "A .vcf file from your phone, Google, Outlook or Apple"))
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 12, 14)
        room.setSpacing(9)
        top = QHBoxLayout()
        self.who, self.when = QLineEdit(), QLineEdit()
        self.who.setPlaceholderText("Who?")
        self.when.setPlaceholderText("14 May 1990, or 14 May")
        self.kind, self.tell = Combo(), Combo()
        for name, key in KINDS:
            self.kind.addItem(name, key)
        for name, early, also in TELL:
            self.tell.addItem(name, (early, also))
        self.tell.setCurrentIndex(1)
        for box in (self.who, self.when):
            box.returnPressed.connect(self.add)
        top.addWidget(self.who, 3)
        top.addWidget(self.when, 3)
        top.addWidget(self.kind)
        room.addLayout(top)
        second = QHBoxLayout()
        self.gift = QLineEdit()
        self.gift.setPlaceholderText("Ideas for a gift")
        self.gift.returnPressed.connect(self.add)
        second.addWidget(self.gift, 1)
        second.addWidget(self.tell)
        self.plus = button("Add", self.add, "main")
        second.addWidget(self.plus)
        room.addLayout(second)
        area = QScrollArea()
        area.setWidgetResizable(True)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.setSpacing(8)
        area.setWidget(holder)
        room.addWidget(area, 1)
        self.body.addLayout(room, 1)
        self.seen: Any = None
        self.beat = QTimer(self)
        self.beat.setInterval(2000)
        self.beat.timeout.connect(self.look_)
        self.beat.start()
        self.look_()

    def go(self, rest: str) -> None: ...

    def look_(self) -> None:
        now = (every(), date.today())
        if now != self.seen:
            self.seen = now
            self.show_(now[0])

    def show_(self, mine: list[dict[str, Any]]) -> None:
        while item := self.list.takeAt(0):
            if made := item.widget():
                made.deleteLater()
        today = date.today()
        for one in sorted(mine, key=lambda o: (next_day(o), o["born"].lower())):
            day = next_day(one)
            far = (day - today).days
            card = QFrame()
            card.setObjectName("card")
            row = QHBoxLayout(card)
            row.setContentsMargins(14, 9, 10, 9)
            row.setSpacing(14)
            big = label("Today" if not far else str(far))
            big.setFixedWidth(70)
            big.setAlignment(Qt.AlignmentFlag.AlignCenter)
            big.setStyleSheet(f"font-size: {19 if not far else 26}px; font-weight: 800; color: {look.colors[2] if far < 8 else look.colors[0]};")
            row.addWidget(big)
            text = QVBoxLayout()
            text.setSpacing(1)
            text.addWidget(label(words(one, day), "title", True))
            when = f"{day.strftime('%A')} {day.day} {day.strftime('%B')}" + ("" if not far else ", tomorrow" if far == 1 else f", in {far} days")
            text.addWidget(label(when + (f"\nGift: {one['gift']}" if one.get("gift") else ""), "dim", True))
            row.addLayout(text, 1)
            row.addWidget(button("\ue70f", lambda one=one: self.change(one), "tool", "Change it"))
            row.addWidget(button("\ue74d", lambda one=one: self.drop(one), "tool", "Delete it"))
            self.list.addWidget(card)
        if not mine:
            self.list.addWidget(label("Nobody here yet. Write a name and a day above, or take them from the contacts of your phone.\nYou can also type this into the search: birthday Sam 14 May 1990", "dim", True))
        self.list.addStretch(1)

    def add(self) -> None:
        name = self.who.text().strip()[:80]
        if not name:
            self.who.setFocus()
            return
        got = days.read_day(self.when.text())
        if not got or got[0] and not 1000 < got[0] <= date.today().year:
            toast(self, "Write the day like 14 May 1990, or without the year")
            self.when.setFocus()
            return
        early, also = self.tell.currentData()
        new = make(name, got, self.kind.currentData(), early, also, self.gift.text().strip()[:200])
        mine = every()
        if self.changing in mine:
            mine[mine.index(self.changing)] = new | ({"skip": self.changing["skip"]} if self.changing and self.changing.get("skip") else {})
        else:
            mine.append(new)
        keep(mine)
        self._empty()
        self.look_()
        self.who.setFocus()

    def _empty(self) -> None:
        self.changing = None
        for box in (self.who, self.when, self.gift):
            box.clear()
        self.plus.setText("Add")

    def change(self, one: dict[str, Any]) -> None:
        self.changing = one
        year, month, day = map(int, one["day"].split("-"))
        self.who.setText(one["born"])
        self.when.setText(f"{day} {days.ENGLISH[month - 1].capitalize()}" + (f" {year}" if one.get("year") else ""))
        self.gift.setText(str(one.get("gift") or ""))
        self.kind.setCurrentIndex(max(0, self.kind.findData(one.get("kind"))))
        self.tell.setCurrentIndex(next((i for i, (_, early, also) in enumerate(TELL) if (early, also) == (one.get("early", -1), one.get("also", -1))), 0))
        self.plus.setText("Keep the change")
        self.who.setFocus()

    def drop(self, one: dict[str, Any]) -> None:
        def go() -> None:
            keep([o for o in every() if o != one])
            self._empty()
            self.look_()

        Ask(self, f"Delete {one['born']}?", "It is gone from the calendar too.", [("Delete", go), ("Keep it", None)])

    def bring(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "A file with contacts", win.known_folder("Downloads"), "Contacts (*.vcf)")
        if path:
            self.bring_file(path)

    def bring_file(self, path: str) -> None:
        try:
            if os.path.getsize(path) > 200_000_000:
                raise OSError("too big")
            with open(path, encoding="utf-8-sig", errors="replace") as file:
                found = read_cards(file.read())
        except OSError:
            toast(self, "This file can't be read")
            return
        mine = every()
        have = {o["born"].lower() for o in mine}
        new = [make(name, got) for name, got in dict(found).items() if name.lower() not in have]
        keep(mine + new)
        self.look_()
        toast(self, f"{len(new)} new birthday{'' if len(new) == 1 else 's'}" if new else "No new birthdays in there" if found else "Nobody in there has a birthday written down")
