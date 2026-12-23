"""The calendar: a month to look at, your events in it, and a card when one is near. It stays on this PC."""

import os
import re
import time
from datetime import date, datetime, timedelta
from typing import Any

from PyQt6.QtCore import QLocale, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, Ask, Combo, NebulaWindow, art, button, fill, label, look, read_json, toast, write_json, write_text

REPEATS = (("Once", ""), ("Every day", "day"), ("Every week", "week"), ("Every month", "month"), ("Every year", "year"))
EARLY = (("No card", -1), ("When it starts", 0), ("10 minutes before", 10), ("An hour before", 60), ("A day before", 1440))


def _path() -> str:
    return art("days.json")


def read() -> list[dict[str, Any]]:
    found = read_json(_path(), [])
    return [one for one in found if isinstance(one, dict) and re.fullmatch(r"\d{4}-\d\d-\d\d", str(one.get("day")))] if isinstance(found, list) else []


def on(events: list[dict[str, Any]], day: date) -> list[dict[str, Any]]:
    """What is on a day, those for the whole day first."""
    found = []
    for one in events:
        try:
            first = date.fromisoformat(one["day"])
        except ValueError:
            continue
        kind = one.get("repeat") or ""
        if day == first or day > first and (kind == "day" or kind == "week" and (day - first).days % 7 == 0 or kind == "month" and day.day == first.day or kind == "year" and (day.month, day.day) == (first.month, first.day)):
            found.append(one)
    return sorted(found, key=lambda one: (one.get("time") or "", one.get("title") or ""))


class Bell:
    """Tells the hub which events are near. The file is only read again when it changed."""

    def __init__(self) -> None:
        self.stamp = 0
        self.events: list[dict[str, Any]] = []
        self.next = 0.0
        saved = win.reg_get(win.OWN_KEY, "DaysSeen", 0)
        self.seen = max(float(saved or 0), time.time() - 12 * 3600)  # what was missed while the PC was off comes now
        if not saved:
            self.seen = time.time()

    def ring(self) -> list[tuple[str, str]]:
        now = time.time()
        if now < self.next:
            return []
        self.next = now + 10
        try:
            stamp = os.stat(_path()).st_mtime_ns
        except OSError:
            return []
        if stamp != self.stamp:
            self.stamp, self.events = stamp, read()
        said = []
        for ahead in range(-1, 3):
            day = date.today() + timedelta(days=ahead)
            for one in on(self.events, day):
                early = int(one.get("early", -1))
                if early < 0:
                    continue
                clock = one.get("time") or "09:00"
                try:
                    start = datetime.combine(day, datetime.strptime(clock, "%H:%M").time())
                except ValueError:
                    continue
                if self.seen < (start - timedelta(minutes=early)).timestamp() <= now:
                    when = "Today" if ahead == 0 else "Tomorrow" if ahead == 1 else "Yesterday" if ahead == -1 else day.strftime("%A")
                    said.append((str(one.get("title")), when + (" at " + one["time"] if one.get("time") else "")))
        if said or now - self.seen > 600:
            win.reg_set(win.OWN_KEY, "DaysSeen", int(now))
        self.seen = now
        return said


def read_ics(text: str) -> list[dict[str, Any]]:
    """The events of a calendar file from Google, Outlook, Apple and others."""
    text = re.sub(r"\r?\n[ \t]", "", text)
    found = []
    for part in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        start = re.search(r"^DTSTART[^:\n]*:(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)\d*(Z?))?", part, re.M)
        name = re.search(r"^SUMMARY[^:\n]*:(.*)$", part, re.M)
        if not start:
            continue
        day, clock = f"{start[1]}-{start[2]}-{start[3]}", ""
        if start[4]:
            clock = f"{start[4]}:{start[5]}"
            if start[6]:  # world time
                from datetime import timezone

                here = datetime.fromisoformat(f"{day}T{clock}:00+00:00").astimezone() if clock else datetime.now(timezone.utc)
                day, clock = here.date().isoformat(), here.strftime("%H:%M")
        rule = re.search(r"^RRULE:.*?FREQ=(DAILY|WEEKLY|MONTHLY|YEARLY)", part, re.M)
        title = re.sub(r"\\([,;\\])", r"\1", name[1].strip()).replace("\\n", " ") if name else "Event"
        found.append({"day": day, "time": clock, "title": title[:200], "repeat": {"DAILY": "day", "WEEKLY": "week", "MONTHLY": "month", "YEARLY": "year"}[rule[1]] if rule else "", "early": -1})
    return found


def write_ics(events: list[dict[str, Any]]) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//NebulaMapper//Calendar//EN"]
    for index, one in enumerate(events):
        day, clock = one["day"].replace("-", ""), (one.get("time") or "").replace(":", "")
        lines += ["BEGIN:VEVENT", f"UID:{day}-{index}@nebulamapper", f"DTSTART:{day}T{clock}00" if clock else f"DTSTART;VALUE=DATE:{day}", "SUMMARY:" + re.sub(r"([\\,;])", r"\\\1", str(one.get("title") or ""))]
        if one.get("repeat"):
            lines.append("RRULE:FREQ=" + {"day": "DAILY", "week": "WEEKLY", "month": "MONTHLY", "year": "YEARLY"}[one["repeat"]])
        lines.append("END:VEVENT")
    return "\r\n".join([*lines, "END:VCALENDAR", ""])


class Month(QWidget):
    def __init__(self, window: "Days"):
        super().__init__()
        self.window_ = window
        self.over: date | None = None
        self.setMouseTracking(True)
        self.setMinimumSize(420, 330)

    def first(self) -> date:
        """The day in the upper left corner."""
        start = self.window_.month
        back = (start.isoweekday() - QLocale().firstDayOfWeek().value) % 7
        return start - timedelta(days=back)

    def cell(self, index: int) -> QRectF:
        wide, tall = self.width() / 7, (self.height() - 28) / 6
        return QRectF(index % 7 * wide, 28 + index // 7 * tall, wide, tall).adjusted(2, 2, -2, -2)

    def at(self, spot: Any) -> date | None:
        return next((self.first() + timedelta(days=i) for i in range(42) if self.cell(i).contains(spot)), None)

    def mouseMoveEvent(self, a0: Any) -> None:
        if (now := self.at(a0.position())) != self.over:
            self.over = now
            self.update()

    def leaveEvent(self, a0: Any) -> None:
        self.over = None
        self.update()

    def mousePressEvent(self, a0: Any) -> None:
        if day := self.at(a0.position()):
            self.window_.pick(day)

    def mouseDoubleClickEvent(self, a0: Any) -> None:
        self.window_.title_.setFocus()

    def wheelEvent(self, a0: Any) -> None:
        self.window_.turn(-1 if a0.angleDelta().y() > 0 else 1)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        a, b, _ = look.colors
        small, big = QFont("Nebula UI"), QFont("Nebula UI")
        small.setPixelSize(12)
        big.setPixelSize(15)
        big.setBold(True)
        paint.setFont(small)
        paint.setPen(QColor(SOFT))
        first = self.first()
        for i in range(7):
            room = self.cell(i)
            paint.drawText(QRectF(room.x(), 0, room.width(), 24), Qt.AlignmentFlag.AlignCenter, (first + timedelta(days=i)).strftime("%a"))
        today = date.today()
        for i in range(42):
            day, room = first + timedelta(days=i), self.cell(i)
            here = day.month == self.window_.month.month
            ground = QColor(a)
            ground.setAlpha(70 if day == self.window_.day else 38 if day == self.over else 16 if here else 6)
            paint.setPen(QPen(QColor(a), 1.4) if day == self.window_.day else Qt.PenStyle.NoPen)
            paint.setBrush(ground)
            paint.drawRoundedRect(room, 9, 9)
            paint.setFont(big)
            number = QRectF(room.x() + 6, room.y() + 5, 26, 24)
            if day == today:
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(look.gradient(number.left(), number.top(), number.right(), number.bottom()))
                paint.drawEllipse(number.center(), 13, 13)
            paint.setPen(QColor(TEXT) if here or day == today else QColor(150, 165, 200, 110))
            paint.drawText(number, Qt.AlignmentFlag.AlignCenter, str(day.day))
            paint.setFont(small)
            events, y = on(self.window_.events, day), room.y() + 32
            fits = max(0, int((room.bottom() - y) // 17))
            for index, one in enumerate(events):
                if index == fits - 1 and len(events) > fits:
                    paint.setPen(QColor(SOFT))
                    paint.drawText(QRectF(room.x() + 8, y, room.width() - 12, 16), Qt.AlignmentFlag.AlignVCenter, f"{len(events) - index} more")
                    break
                if index >= fits:
                    break
                line = QColor(b)
                line.setAlpha(120 if here else 60)
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(line)
                paint.drawRoundedRect(QRectF(room.x() + 4, y, room.width() - 8, 15.5), 4, 4)
                paint.setPen(QColor("#ffffff"))
                text = QFontMetricsF(small).elidedText(str(one.get("title")), Qt.TextElideMode.ElideRight, room.width() - 18)
                paint.drawText(QRectF(room.x() + 9, y, room.width() - 14, 15.5), Qt.AlignmentFlag.AlignVCenter, text)
                y += 17


class Days(NebulaWindow):
    app_name, app_code = "Calendar", "\ue787"

    def __init__(self, rest: str = ""):
        super().__init__("Calendar", (1080, 680), (820, 520))
        self.events = read()
        self.day = date.today()
        self.month = self.day.replace(day=1)
        self.changing: dict[str, Any] | None = None
        self.tools.addWidget(button("\ue76b", lambda: self.turn(-1), "tool", "The month before"))
        self.tools.addWidget(button("\ue76c", lambda: self.turn(1), "tool", "The next month"))
        self.tools.addWidget(button("Today", lambda: self.pick(date.today()), "", "Home"))
        whole = QHBoxLayout()
        whole.setContentsMargins(16, 6, 16, 16)
        whole.setSpacing(16)
        left = QVBoxLayout()
        self.name = label("", "h1")
        left.addWidget(self.name)
        self.grid = Month(self)
        left.addWidget(fill(self.grid), 1)
        whole.addLayout(left, 1)
        side = QFrame()
        side.setObjectName("card")
        side.setFixedWidth(306)
        inside = QVBoxLayout(side)
        inside.setContentsMargins(16, 14, 16, 16)
        inside.setSpacing(9)
        self.that = label("", "big", True)
        inside.addWidget(self.that)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 4, 0)
        self.list.setSpacing(6)
        area.setWidget(holder)
        inside.addWidget(area, 1)
        self.title_ = QLineEdit()
        self.title_.setPlaceholderText("What is it?")
        self.title_.returnPressed.connect(self.add)
        self.time = QLineEdit()
        self.time.setPlaceholderText("Time, like 14:30. Empty: the whole day")
        self.time.returnPressed.connect(self.add)
        self.repeat, self.early = Combo(), Combo()
        for box, words in ((self.repeat, REPEATS), (self.early, EARLY)):
            for text, value in words:
                box.addItem(text, value)
        self.early.setCurrentIndex(2)
        for part in (self.title_, self.time, self.repeat, self.early):
            inside.addWidget(part)
        self.plus = button("Add it", self.add, "main")
        inside.addWidget(self.plus)
        foot = QHBoxLayout()
        foot.addWidget(button("Bring in...", self.bring, "", "An .ics file from Google, Outlook or Apple"))
        foot.addWidget(button("Save as...", self.give, "", "An .ics file for another calendar"))
        inside.addLayout(foot)
        whole.addWidget(side)
        self.body.addLayout(whole, 1)
        self.pick(self.day)

    def turn(self, by: int) -> None:
        month = self.month.month - 1 + by
        self.month = date(min(9998, max(2, self.month.year + month // 12)), month % 12 + 1, 1)
        self.show_()

    def pick(self, day: date) -> None:
        if self.changing:
            self.changing = None
            self.title_.clear()
            self.time.clear()
            self.plus.setText("Add it")
        self.day, self.month = day, day.replace(day=1)
        self.show_()

    def show_(self) -> None:
        self.name.setText(self.month.strftime("%B %Y"))
        far = (self.day - date.today()).days
        words = {0: "Today", 1: "Tomorrow", -1: "Yesterday"}.get(far, f"In {far} days" if far > 0 else f"{-far} days ago")
        self.that.setText(f"{self.day.strftime('%A')} {self.day.day} {self.day.strftime('%B')}\n{words}, week {self.day.isocalendar()[1]}")
        while self.list.count():
            if made := self.list.takeAt(0).widget():  # type: ignore[union-attr]
                made.deleteLater()
        events = on(self.events, self.day)
        for one in events:
            box = QFrame()
            box.setObjectName("tile")
            row = QHBoxLayout(box)
            row.setContentsMargins(11, 7, 5, 7)
            text = QVBoxLayout()
            text.setSpacing(1)
            text.addWidget(label(str(one.get("title")), "title", True))
            kind = next((name for name, value in REPEATS if value and value == one.get("repeat")), "")
            text.addWidget(label("   ".join(p for p in (one.get("time") or "The whole day", kind) if p), "dim"))
            row.addLayout(text, 1)
            row.addWidget(button("\ue70f", lambda one=one: self.change(one), "tool", "Change it"))
            row.addWidget(button("\ue74d", lambda one=one: self.drop(one), "tool", "Delete it"))
            self.list.addWidget(box)
        if not events:
            self.list.addWidget(label("Nothing on this day.", "dim"))
        self.list.addStretch(1)
        self.grid.update()

    def save(self) -> None:
        write_json(_path(), self.events)
        self.show_()

    def add(self) -> None:
        from nebula_apps.clock import read_clock

        title, clock = self.title_.text().strip(), self.time.text().strip()
        if not title:
            self.title_.setFocus()
            return
        if clock:
            try:
                clock = read_clock(clock)
            except ValueError:
                clock = ""
            if not clock:
                toast(self, "Write the time like 14:30")
                return
        new = {"day": self.day.isoformat(), "time": clock, "title": title[:200], "repeat": self.repeat.currentData(), "early": self.early.currentData()}
        if self.changing is not None:
            new["day"] = self.changing["day"] if self.changing.get("repeat") else new["day"]
            self.changing.update(new)
            self.changing = None
            self.plus.setText("Add it")
        else:
            self.events.append(new)
        self.title_.clear()
        self.time.clear()
        self.save()

    def change(self, one: dict[str, Any]) -> None:
        self.changing = one
        self.title_.setText(str(one.get("title")))
        self.time.setText(one.get("time") or "")
        self.repeat.setCurrentIndex(max(0, self.repeat.findData(one.get("repeat") or "")))
        self.early.setCurrentIndex(max(0, self.early.findData(one.get("early", -1))))
        self.plus.setText("Keep the change")
        self.title_.setFocus()

    def drop(self, one: dict[str, Any]) -> None:
        def go() -> None:
            self.events.remove(one)
            self.save()

        if one.get("repeat"):
            Ask(self, "Delete all of them?", f"{one['title']} comes again and again. This deletes it from every day.", [("Delete", go), ("Keep it", None)])
        else:
            go()

    def bring(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "A calendar file", win.known_folder("Downloads"), "Calendar (*.ics)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as file:
                found = read_ics(file.read())
        except (OSError, ValueError):
            toast(self, "This file can't be read")
            return
        new = [one for one in found if not any(all(one[k] == old.get(k) for k in ("day", "time", "title")) for old in self.events)]
        self.events += new
        self.save()
        toast(self, f"{len(new)} new event{'' if len(new) == 1 else 's'}")

    def give(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save the calendar", os.path.join(win.known_folder("Documents"), "Calendar.ics"), "Calendar (*.ics)")
        if path:
            write_text(path, write_ics(self.events))
            toast(self, "Saved")

    def keyPressEvent(self, a0: Any) -> None:
        by = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: -7, Qt.Key.Key_Down: 7}.get(a0.key())
        if by:
            self.pick(self.day + timedelta(days=by))
        elif a0.key() in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
            self.turn(-1 if a0.key() == Qt.Key.Key_PageUp else 1)
        elif a0.key() == Qt.Key.Key_Home:
            self.pick(date.today())
