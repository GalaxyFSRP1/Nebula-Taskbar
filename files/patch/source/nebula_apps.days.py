"""The calendar: a month to look at, your events in it, and a card when one is near. It stays on this PC."""

import os
import re
import time
from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import Any

from PyQt6.QtCore import QLocale, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, Ask, Combo, NebulaWindow, art, button, fill, label, look, read_json, toast, write_json, write_text

REPEATS = (("Once", ""), ("Every day", "day"), ("Monday to Friday", "work"), ("Every week", "week"), ("Every two weeks", "two"), ("Every month", "month"), ("Every year", "year"))
EARLY = (("No card", -1), ("When it starts", 0), ("10 minutes before", 10), ("An hour before", 60), ("A day before", 1440), ("A week before", 10080))
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def _path() -> str:
    return art("days.json")


def read() -> list[dict[str, Any]]:
    found = read_json(_path(), [])
    return [one for one in found if isinstance(one, dict) and re.fullmatch(r"\d{4}-\d\d-\d\d", str(one.get("day")))] if isinstance(found, list) else []


def read_day(text: str) -> tuple[int, int, int] | None:
    """14 May 1990, May 14, 14.5.1990, 1990-05-14 or 5/14/1990 as year, month and day. Without a year it is 0."""
    text = text.strip().lower().rstrip(".")
    year = month = day = 0
    if found := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text):
        year, month, day = map(int, found.groups())
    elif found := re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th|\.)?\s*([a-z]{3,9})\.?,?(?:\s+(\d{4}))?", text):
        day, year = int(found[1]), int(found[3] or 0)
        month = _month(found[2])
    elif found := re.fullmatch(r"([a-z]{3,9})\.?\s*(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", text):
        day, year = int(found[2]), int(found[3] or 0)
        month = _month(found[1])
    elif found := re.fullmatch(r"(\d{1,2})\s*([./-])\s*(\d{1,2})(?:\s*[./-]\s*(\d{4}))?", text):
        first, second, year = int(found[1]), int(found[3]), int(found[4] or 0)
        # With dots the day comes first everywhere. With a line it depends on the country
        swap = found[2] != "." and QLocale.system().dateFormat(QLocale.FormatType.ShortFormat).lstrip("'").startswith("M")
        day, month = (second, first) if swap and first <= 12 or second > 12 else (first, second)
    try:
        date(year or 2000, month, day)
    except ValueError:
        return None
    return year, month, day


def spoken(day: date) -> str:
    return f"{day.strftime('%A')} {day.day} {day.strftime('%B')}"


def _month(word: str) -> int:
    names = [date(2000, i, 1).strftime("%B").lower() for i in range(1, 13)]
    return next((i for i, (short, long) in enumerate(zip(MONTHS, names), 1) if word == short or word == long or word == ENGLISH[i - 1]), 0)


ENGLISH = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")


def understand(text: str, today: date | None = None) -> tuple[str, str, str]:
    """ "Dentist friday at 14:30" becomes the title, the day and the time."""
    from nebula_apps import todos
    from nebula_apps.clock import read_clock

    today = today or date.today()
    text, clock = " ".join(text.split()), ""
    if (found := re.search(r"(?:^|\s)(?:at\s+)?((?:\d{1,2}:\d\d|(?<=at\s)\d{1,2}\.\d\d)\s?(?:am|pm)?|\d{1,2}(?:\.\d\d)?\s?(?:am|pm))(?=\s|$)", text, re.I)) or (found := re.search(r"\sat\s+(\d{1,2})(?=\s|$)", text, re.I)):
        if clock := read_clock(found[1]):
            text = (text[: found.start()] + " " + text[found.end() :]).strip()
    words = text.split()
    for count in (3, 2, 1):
        if len(words) > count and (got := read_day(" ".join(words[-count:]))) and (count > 1 or re.search(r"\d[./-]\d", words[-1])):
            year, month, day = got
            title = " ".join(words[:-count])
            title = re.sub(r"\s(on|the)$", "", title, flags=re.I)
            for ahead in range(9):  # a day in the past means the next year, and 29 February has to exist
                try:
                    when = date(year or today.year + ahead, month, day)
                except ValueError:
                    continue
                if year or when >= today:
                    return title, when.isoformat(), clock
    title, day, _ = todos.understand(text, today)
    return title, day or today.isoformat(), clock


def add(text: str) -> tuple[str, str, str] | None:
    """One more event, from words."""
    title, day, clock = understand(text)
    if not title:
        return None
    write_json(_path(), [*read(), {"day": day, "time": clock, "title": title[:200], "repeat": "", "early": 10 if clock else 0}])
    return title, day, clock


def comes(one: dict[str, Any], first: date, day: date) -> bool:
    """Whether an event is on a day. Months without a 31st, and years without a 29 February, have it on their last day."""
    if day < first or one.get("until") and day.isoformat() > str(one["until"]) or day.isoformat() in (one.get("skip") or ()):
        return False
    kind = one.get("repeat") or ""
    if day == first:
        return kind != "work" or day.weekday() < 5
    if kind in ("month", "year"):
        last = day.day == monthrange(day.year, day.month)[1]
        return (kind == "month" or day.month == first.month) and (day.day == first.day or last and day.day < first.day)
    return kind == "day" or kind == "work" and day.weekday() < 5 or kind == "week" and (day - first).days % 7 == 0 or kind == "two" and (day - first).days % 14 == 0


def next_(one: dict[str, Any], today: date | None = None) -> date | None:
    """The next time from today on, or the last one if there is none."""
    today = today or date.today()
    try:
        first = date.fromisoformat(one["day"])
    except ValueError:
        return None
    if not one.get("repeat"):
        return first
    start = max(first, today)
    return next((day for day in (start + timedelta(i) for i in range(1500)) if comes(one, first, day)), first)


def on(events: list[dict[str, Any]], day: date) -> list[dict[str, Any]]:
    """What is on a day, those for the whole day first."""
    found = []
    for one in events:
        try:
            first = date.fromisoformat(one["day"])
        except ValueError:
            continue
        if comes(one, first, day):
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
        for ahead in range(-1, 9):
            day = date.today() + timedelta(days=ahead)
            for one in on(self.events, day):
                earlies = {int(e) for e in (one.get("early", -1), one.get("also", -1)) if isinstance(e, (int, float)) and e >= 0}
                clock = one.get("time") or "09:00"
                try:
                    start = datetime.combine(day, datetime.strptime(clock, "%H:%M").time())
                except ValueError:
                    continue
                if any(self.seen < (start - timedelta(minutes=early)).timestamp() <= now for early in earlies):
                    when = "Today" if ahead == 0 else "Tomorrow" if ahead == 1 else "Yesterday" if ahead == -1 else day.strftime("%A") if ahead < 7 else f"In a week, on {day.strftime('%A')}"
                    said.append((_title(one, day), when + (" at " + one["time"] if one.get("time") else "")))
        if said or now - self.seen > 600:
            win.reg_set(win.OWN_KEY, "DaysSeen", int(now))
        self.seen = now
        return said


def _title(one: dict[str, Any], day: date) -> str:
    if one.get("born"):
        from nebula_apps import birthdays

        return birthdays.words(one, day)
    return str(one.get("title"))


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
        rule = re.search(r"^RRULE:(.*)$", part, re.M)
        facts = dict(p.split("=", 1) for p in rule[1].strip().upper().split(";") if "=" in p) if rule else {}
        title = re.sub(r"\\([,;\\])", r"\1", name[1].strip()).replace("\\n", " ") if name else "Event"
        repeat = {"DAILY": "day", "WEEKLY": "two" if facts.get("INTERVAL") == "2" else "week", "MONTHLY": "month", "YEARLY": "year"}.get(facts.get("FREQ", ""), "")
        new: dict[str, Any] = {"day": day, "time": clock, "title": title[:200], "repeat": repeat, "early": -1}
        if skip := [f"{a}-{b}-{c}" for a, b, c in re.findall(r"(\d{4})(\d\d)(\d\d)", " ".join(re.findall(r"^EXDATE[^:\n]*:(.*)$", part, re.M)))]:
            new["skip"] = skip
        if until := re.match(r"(\d{4})(\d\d)(\d\d)", facts.get("UNTIL", "")):
            new["until"] = "-".join(until.groups())
        week = [("MO", "TU", "WE", "TH", "FR", "SA", "SU").index(d) for d in facts.get("BYDAY", "").split(",") if d in ("MO", "TU", "WE", "TH", "FR", "SA", "SU")]
        rows = [new]
        if repeat in ("week", "two", "day") and sorted(week) == [0, 1, 2, 3, 4] and repeat != "two":
            new["repeat"] = "work"
        elif repeat in ("week", "two") and len(week) > 1:  # one for each of its days
            first = date.fromisoformat(day)
            rows = [new | {"day": (first + timedelta((d - first.weekday()) % 7)).isoformat()} for d in week]
        if facts.get("COUNT", "").isdigit() and repeat and not until:
            left, at = min(5000, int(facts["COUNT"])), date.fromisoformat(day)
            end = at
            for i in range(366 * 30):
                here = at + timedelta(i)
                if any(comes(row | {"skip": []}, date.fromisoformat(row["day"]), here) for row in rows):
                    end, left = here, left - 1
                    if left <= 0:
                        break
            for row in rows:
                row["until"] = end.isoformat()
        found += rows
    return found


def write_ics(events: list[dict[str, Any]]) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//NebulaMapper//Calendar//EN"]
    for index, one in enumerate(events):
        day, clock = one["day"].replace("-", ""), (one.get("time") or "").replace(":", "")
        lines += ["BEGIN:VEVENT", f"UID:{day}-{index}@nebulamapper", f"DTSTART:{day}T{clock}00" if clock else f"DTSTART;VALUE=DATE:{day}", "SUMMARY:" + re.sub(r"([\\,;])", r"\\\1", str(one.get("title") or ""))]
        if one.get("repeat"):
            rule = {"day": "DAILY", "work": "WEEKLY;BYDAY=MO,TU,WE,TH,FR", "week": "WEEKLY", "two": "WEEKLY;INTERVAL=2", "month": "MONTHLY", "year": "YEARLY"}.get(one["repeat"], "WEEKLY")
            until = str(one.get("until") or "").replace("-", "")
            lines.append(f"RRULE:FREQ={rule}" + (f";UNTIL={until}" + (f"T{clock}00" if clock else "") if until else ""))
            lines += [f"EXDATE:{str(s).replace('-', '')}T{clock}00" if clock else f"EXDATE;VALUE=DATE:{str(s).replace('-', '')}" for s in one.get("skip") or ()]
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
        self.tools.addWidget(button("Birthdays", self._born, "", "Who has one, and how old they get"))
        whole = QHBoxLayout()
        whole.setContentsMargins(16, 6, 16, 16)
        whole.setSpacing(16)
        left = QVBoxLayout()
        self.name = label("", "h1")
        head = QHBoxLayout()
        head.addWidget(self.name, 1)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find an event")
        self.find.setClearButtonEnabled(True)
        self.find.setFixedWidth(190)
        self.find.textChanged.connect(lambda _: self.show_())
        head.addWidget(self.find)
        left.addLayout(head)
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
        self.until = QLineEdit()
        self.until.setPlaceholderText("Until, like 30 June. Empty: for ever")
        self.until.returnPressed.connect(self.add)
        self.until.hide()
        self.repeat.currentIndexChanged.connect(lambda _: self.until.setVisible(bool(self.repeat.currentData())))
        for part in (self.title_, self.time, self.repeat, self.until, self.early):
            inside.addWidget(part)
        self.plus = button("Add it", self.add, "main")
        inside.addWidget(self.plus)
        foot = QHBoxLayout()
        foot.addWidget(button("Bring in...", self.bring, "", "An .ics file from Google, Outlook or Apple"))
        foot.addWidget(button("Save as...", self.give, "", "An .ics file for another calendar"))
        inside.addLayout(foot)
        whole.addWidget(side)
        self.body.addLayout(whole, 1)
        self.stamp = self._stamp()
        self.beat = QTimer(self)
        self.beat.setInterval(2000)
        self.beat.timeout.connect(self._again)
        self.beat.start()
        self.pick(self.day)

    @staticmethod
    def _stamp() -> int:
        try:
            return os.stat(_path()).st_mtime_ns
        except OSError:
            return 0

    def _again(self) -> None:
        """The search and the birthdays write in it too."""
        if self.changing is None and (stamp := self._stamp()) != self.stamp:
            self.stamp, self.events = stamp, read()
            self.show_()

    def _born(self) -> None:
        from nebula_apps.hub import open_app

        open_app("birthdays")

    def turn(self, by: int) -> None:
        month = self.month.month - 1 + by
        self.month = date(min(9998, max(2, self.month.year + month // 12)), month % 12 + 1, 1)
        self.show_()

    def pick(self, day: date) -> None:
        if self.changing:
            self.changing = None
            self.title_.clear()
            self.time.clear()
            self.until.clear()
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
        find = self.find.text().strip().lower()
        if find:
            self._found(find)
            self.grid.update()
            return
        events = on(self.events, self.day)
        for one in events:
            box = QFrame()
            box.setObjectName("tile")
            row = QHBoxLayout(box)
            row.setContentsMargins(11, 7, 5, 7)
            text = QVBoxLayout()
            text.setSpacing(1)
            text.addWidget(label(_title(one, self.day), "title", True))
            kind = next((name for name, value in REPEATS if value and value == one.get("repeat")), "")
            if kind and one.get("until"):
                end = date.fromisoformat(one["until"])
                kind += f" until {end.day} {end.strftime('%b %Y')}"
            text.addWidget(label("   ".join(p for p in (one.get("time") or "The whole day", kind) if p), "dim"))
            row.addLayout(text, 1)
            row.addWidget(button("\ue70f", lambda one=one: self.change(one), "tool", "Change it"))
            row.addWidget(button("\ue74d", lambda one=one: self.drop(one), "tool", "Delete it"))
            self.list.addWidget(box)
        if not events:
            self.list.addWidget(label("Nothing on this day.", "dim"))
        self.list.addStretch(1)
        self.grid.update()

    def _found(self, find: str) -> None:
        """What fits the words, the next ones first and the old ones last."""
        today = date.today()
        rows = [(day < today, abs((day - today).days), day, one) for one in self.events if all(w in str(one.get("title")).lower() for w in find.split()) and (day := next_(one))]
        rows.sort(key=lambda row: row[:2])
        self.that.setText(f"{len(rows)} found" if rows else "Nothing found")
        for old, _, day, one in rows[:60]:
            words = f"{day.strftime('%a')} {day.day} {day.strftime('%b %Y')}" + (f", {one['time']}" if one.get("time") else "")
            made = button(f"{str(one.get('title'))[:34]}\n{words}{'  (over)' if old else ''}", lambda day=day: (self.find.clear(), self.pick(day)), "nav")
            made.setMinimumHeight(46)
            self.list.addWidget(made)
        self.list.addStretch(1)

    def save(self) -> None:
        write_json(_path(), self.events)
        self.stamp = self._stamp()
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
        until = ""
        if self.repeat.currentData() and self.until.text().strip():
            got = read_day(self.until.text())
            if not got:
                toast(self, "Write the last day like 30 June, or 2027-06-30")
                return
            year, month, day = got
            end = date(year or self.day.year, month, min(day, monthrange(year or self.day.year, month)[1]))
            if not year and end < self.day:
                end = date(end.year + 1, month, min(day, monthrange(end.year + 1, month)[1]))
            if end < self.day:
                toast(self, "The last day is before the first one")
                return
            until = end.isoformat()
        new = {"until": until, "day": self.day.isoformat(), "time": clock, "title": title[:200], "repeat": self.repeat.currentData(), "early": self.early.currentData()}
        if self.changing is not None:
            new["day"] = self.changing["day"] if self.changing.get("repeat") else new["day"]
            self.changing.update(new)
            self.changing = None
            self.plus.setText("Add it")
        else:
            self.events.append(new)
        self.title_.clear()
        self.time.clear()
        self.until.clear()
        self.repeat.setCurrentIndex(0)
        self.save()

    def change(self, one: dict[str, Any]) -> None:
        if one.get("born"):
            self._born()
            return
        self.changing = one
        self.title_.setText(str(one.get("title")))
        self.time.setText(one.get("time") or "")
        self.repeat.setCurrentIndex(max(0, self.repeat.findData(one.get("repeat") or "")))
        self.early.setCurrentIndex(max(0, self.early.findData(one.get("early", -1))))
        self.until.setText(one.get("until") or "")
        self.plus.setText("Keep the change")
        self.title_.setFocus()

    def drop(self, one: dict[str, Any]) -> None:
        def go() -> None:
            self.events.remove(one)
            self.save()

        def only() -> None:
            one["skip"] = sorted({*(one.get("skip") or ()), self.day.isoformat()})
            self.save()

        if one.get("repeat"):
            Ask(self, "Only this one, or all?", f"{one['title']} comes again and again.", [("Only this one", only), ("All of them", go), ("Keep it", None)])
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
