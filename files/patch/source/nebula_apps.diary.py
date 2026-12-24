"""One page for each day, and how it was. Every page is a text file in your Documents, so it is yours without this app too."""

import os
from datetime import date, datetime, timedelta
from typing import Any

from PyQt6.QtCore import QLocale, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, NebulaWindow, button, label, look, toast, write_text

MOODS = (("Awful", "#ff5b78"), ("Bad", "#ff9f5a"), ("Okay", "#ffd05a"), ("Good", "#5fd98a"), ("Great", "#3ecfff"))
NAMES = [name for name, _ in MOODS]
Page = tuple[str, int]  # the words, and the mood from 1 to 5, or 0

_open: list["Diary"] = []
_known: dict[str, tuple[Any, Page]] = {}


def folder() -> str:
    return os.path.join(win.known_folder("Documents"), "Diary")


def path(day: str) -> str:
    return os.path.join(folder(), day + ".txt")


def read(day: str) -> Page:
    """What you wrote. A page that didn't change is not read again."""
    try:
        facts = os.stat(path(day))
        stamp = (facts.st_mtime_ns, facts.st_size)
        if (old := _known.get(day)) and old[0] == stamp:
            return old[1]
        with open(path(day), encoding="utf-8-sig", errors="replace") as file:
            text = file.read()
    except OSError:
        return "", 0
    first, _, rest = text.partition("\n")
    mood = 0
    if first.startswith("Mood: ") and first[6:].strip() in NAMES:
        mood, text = NAMES.index(first[6:].strip()) + 1, rest.removeprefix("\n")
    _known[day] = stamp, (text, mood)
    return text, mood


def write(day: str, text: str, mood: int) -> None:
    if not text.strip() and not mood:
        try:
            os.unlink(path(day))  # an empty day needs no page
        except OSError:
            pass
        return
    os.makedirs(folder(), exist_ok=True)
    write_text(path(day), (f"Mood: {NAMES[mood - 1]}\n\n" if mood else "") + text)


def days() -> list[str]:
    """All days with a page, the newest first."""
    found = []
    try:
        for name in os.listdir(folder()):
            day, end = os.path.splitext(name)
            if end == ".txt" and len(day) == 10:
                try:
                    found.append(date.fromisoformat(day).isoformat())
                except ValueError:
                    pass
    except OSError:
        pass
    return sorted(found, reverse=True)


def _settle() -> None:
    """What is on the screen comes first, or a change from somewhere else would be lost."""
    for one in _open:
        one.keep()


def _tell() -> None:
    for one in _open:
        one.again()


def add(text: str) -> bool:
    """One line with the time, from the search or a shortcut."""
    if not text.strip():
        return False
    _settle()
    day = date.today().isoformat()
    old, mood = read(day)
    write(day, (old.rstrip() + "\n" if old.strip() else "") + f"{datetime.now():%H:%M}  {text.strip()}\n", mood)
    _tell()
    return True


def set_mood(day: str, mood: int) -> None:
    _settle()
    write(day, read(day)[0], mood)
    _tell()


def streak() -> int:
    """Days in a row. Today doesn't end it before it is over."""
    have, day, count = set(days()), date.today(), 0
    if day.isoformat() not in have:
        day -= timedelta(1)
    while day.isoformat() in have:
        count += 1
        day -= timedelta(1)
    return count


def asks(now: datetime | None = None) -> bool:
    """Once in the evening, when you wanted that and today has no page yet."""
    hour = win.reg_get(win.OWN_KEY, "DiaryAt", 0)
    now = now or datetime.now()
    if not isinstance(hour, int) or not hour or now.hour < hour or win.reg_get(win.OWN_KEY, "DiaryTold", "") == now.date().isoformat():
        return False
    win.reg_set(win.OWN_KEY, "DiaryTold", now.date().isoformat())
    return not os.path.exists(path(now.date().isoformat()))


def long(day: date) -> str:
    local = QLocale.system()
    return f"{local.dayName(day.isoweekday()).capitalize()}, {day.day} {local.monthName(day.month)} {day.year}"


class Month(QWidget):
    """The month, with a dot in the color of the mood, and the whole year under it."""

    picked = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(280, 322)
        self.setMouseTracking(True)
        self.month = date.today().replace(day=1)
        self.day = date.today().isoformat()
        self.have: dict[str, int] = {}
        self.spots: list[tuple[QRectF, str]] = []
        self.over = QPointF(-1, -1)

    def show_day(self, day: str) -> None:
        self.day, self.month = day, date.fromisoformat(day).replace(day=1)
        self.update()

    def turn(self, way: int) -> None:
        number = self.month.year * 12 + self.month.month - 1 + way
        if 1900 * 12 < number < 9000 * 12:
            self.month = date(number // 12, number % 12 + 1, 1)
            self.update()

    def _text(self, paint: QPainter, room: QRectF, words: str, size: int, color: str, bold: bool = False) -> None:
        font = QFont("Nebula UI")
        font.setPixelSize(size)
        font.setBold(bold)
        paint.setFont(font)
        paint.setPen(QColor(color))
        paint.drawText(room, Qt.AlignmentFlag.AlignCenter, words)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.spots = []
        local, today = QLocale.system(), date.today()
        for x, sign, way in ((0, "\ue76b", "-"), (248, "\ue76c", "+")):
            room = QRectF(x, 0, 32, 30)
            if room.contains(self.over):
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(QColor(255, 255, 255, 30))
                paint.drawRoundedRect(room, 8, 8)
            self._text(paint, room, sign, 12, TEXT)
            self.spots.append((room, way))
        self._text(paint, QRectF(32, 0, 216, 30), f"{local.standaloneMonthName(self.month.month).capitalize()} {self.month.year}", 15, TEXT, True)
        start = local.firstDayOfWeek().value
        for i in range(7):
            self._text(paint, QRectF(i * 40, 34, 40, 18), local.standaloneDayName((start - 1 + i) % 7 + 1, QLocale.FormatType.ShortFormat)[:3], 11, SOFT)
        day = self.month - timedelta((self.month.isoweekday() - start) % 7)
        for i in range(42):
            if i % 7 == 0 and i >= 28 and day.month != self.month.month:
                break
            key = day.isoformat()
            room = QRectF(i % 7 * 40, 54 + i // 7 * 32, 40, 32)
            if key == self.day:
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(look.gradient(room.left(), room.top(), room.right(), room.bottom()))
                paint.drawRoundedRect(room.adjusted(3, 1, -3, -1), 9, 9)
            elif room.contains(self.over) and day <= today:
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(QColor(255, 255, 255, 26))
                paint.drawRoundedRect(room.adjusted(3, 1, -3, -1), 9, 9)
            here = day.month == self.month.month and day <= today
            self._text(paint, room.adjusted(0, -3, 0, -3), str(day.day), 13, "#ffffff" if key == self.day else TEXT if here else "#56607f", day == today)
            if key in self.have:
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(QColor(MOODS[self.have[key] - 1][1] if self.have[key] else "#aab4d6"))
                paint.drawEllipse(QPointF(room.center().x(), room.bottom() - 7), 3, 3)
            if day <= today:
                self.spots.append((room, key))
            day += timedelta(1)
        # The year: a column for each week
        first = date(self.month.year, 1, 1)
        self._text(paint, QRectF(0, 250, 280, 18), f"{first.year}: {sum(d.startswith(str(first.year)) for d in self.have)} days written", 11, SOFT)
        day, shift = first, (first.isoweekday() - start) % 7
        while day.year == first.year:
            place = shift + (day - first).days
            room = QRectF(place // 7 * 5.2 + 1, 272 + place % 7 * 6.6, 4.2, 5.4)
            key = day.isoformat()
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor(MOODS[self.have[key] - 1][1] if self.have.get(key) else "#aab4d6" if key in self.have else QColor(255, 255, 255, 24)))
            paint.drawRoundedRect(room, 1.4, 1.4)
            if key == self.day:
                paint.setBrush(Qt.BrushStyle.NoBrush)
                paint.setPen(QPen(QColor("#ffffff"), 1.2))
                paint.drawRoundedRect(room.adjusted(-0.6, -0.6, 0.6, 0.6), 1.6, 1.6)
            if day <= today:
                self.spots.append((room.adjusted(-0.5, -0.6, 0.5, 0.6), key))
            day += timedelta(1)

    def mouseMoveEvent(self, a0: Any) -> None:
        self.over = a0.position()
        self.update()

    def leaveEvent(self, a0: Any) -> None:
        self.over = QPointF(-1, -1)
        self.update()

    def mousePressEvent(self, a0: Any) -> None:
        for room, what in self.spots:
            if room.contains(a0.position()):
                self.turn(-1 if what == "-" else 1) if what in "+-" else self.picked.emit(what)
                return


class Diary(NebulaWindow):
    app_name, app_code = "Diary", "\ue70b"

    def __init__(self, rest: str = ""):
        super().__init__("Diary", (940, 700), (760, 600))
        self.day, self.text, self.mood = date.today().isoformat(), "", 0
        self.stamp: Any = None
        self.last = date.today()
        self.ready = False
        left = QVBoxLayout()
        left.setSpacing(8)
        self.month = Month()
        self.month.picked.connect(self.show_day)
        left.addWidget(self.month)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Search everything you wrote")
        self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(lambda: self.wait.start())
        self.find.setFixedWidth(280)
        left.addWidget(self.find)
        self.list = QListWidget()
        self.list.setFixedWidth(280)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemClicked.connect(lambda item: self.show_day(item.data(Qt.ItemDataRole.UserRole)))
        left.addWidget(self.list, 1)
        right = QVBoxLayout()
        right.setSpacing(9)
        top = QHBoxLayout()
        self.head = label("", "big")
        top.addWidget(self.head, 1)
        self.now = button("Today", lambda: self.show_day(date.today().isoformat()))
        top.addWidget(self.now)
        right.addLayout(top)
        moods = QHBoxLayout()
        moods.setSpacing(5)
        moods.addWidget(label("How was it?", "dim"))
        self.moods = []
        for i, (name, _) in enumerate(MOODS, 1):
            self.moods.append(button(name, lambda i=i: self._mood(i)))
            moods.addWidget(self.moods[-1])
        moods.addStretch(1)
        right.addLayout(moods)
        self.words = QPlainTextEdit()
        self.words.setPlaceholderText("What happened, what was nice, what you think about...")
        self.words.setStyleSheet("font-size: 16px; padding: 10px;")
        self.words.textChanged.connect(self._typed)
        right.addWidget(self.words, 1)
        self.before = button("", lambda: None, "nav")
        right.addWidget(self.before)
        foot = QHBoxLayout()
        self.said = label("", "dim")
        foot.addWidget(self.said, 1)
        foot.addWidget(button("One big file", self._one_file, "", "For printing, or to keep a copy"))
        foot.addWidget(button("Open the folder", self._folder, "", "Every day is a text file"))
        right.addLayout(foot)
        both = QHBoxLayout()
        both.setContentsMargins(16, 4, 14, 12)
        both.setSpacing(16)
        both.addLayout(left)
        both.addLayout(right, 1)
        self.body.addLayout(both, 1)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(250)
        self.wait.timeout.connect(self._fill)
        self.save = QTimer(self)
        self.save.setSingleShot(True)
        self.save.setInterval(800)
        self.save.timeout.connect(self.keep)
        self.beat = QTimer(self)
        self.beat.setInterval(2000)
        self.beat.timeout.connect(self._look)
        self.beat.start()
        _open.append(self)
        self.ready = True
        self.go(rest)

    def go(self, rest: str) -> None:
        try:
            day = date.fromisoformat(rest.strip())
        except ValueError:
            day = date.today()
        self.show_day(min(day, date.today()).isoformat())
        self.words.setFocus()

    # ---- one page

    def _stamp(self) -> Any:
        try:
            facts = os.stat(path(self.day))
            return facts.st_mtime_ns, facts.st_size
        except OSError:
            return None

    def show_day(self, day: str) -> None:
        self.keep()
        self.day = day
        self.month.show_day(day)
        self.again()
        self.words.moveCursor(self.words.textCursor().MoveOperation.End)

    def again(self) -> None:
        """The page as it is in the file now."""
        self.text, self.mood = read(self.day)
        self.stamp = self._stamp()
        if self.words.toPlainText() != self.text:
            self.ready = False
            self.words.setPlainText(self.text)
            self.words.moveCursor(self.words.textCursor().MoveOperation.End)
            self.ready = True
        self.head.setText(long(date.fromisoformat(self.day)))
        self.now.setVisible(self.day != date.today().isoformat())
        self._fill()
        self._show()

    def _show(self) -> None:
        for i, ((_, color), one) in enumerate(zip(MOODS, self.moods), 1):
            one.setStyleSheet(f"border: 1px solid {color}; background: {color}; color: #10142a; font-weight: 700;" if i == self.mood else f"border: 1px solid {color}; color: {color};")
        count, row = len(self.words.toPlainText().split()), streak()
        self.said.setText(f"{count} word{'' if count == 1 else 's'}" + (f",  {row} days in a row" if row > 1 else ""))
        day = date.fromisoformat(self.day)
        for years in (1, 2, 3, 4, 5):
            try:
                then = day.replace(year=day.year - years)
            except ValueError:
                break  # 29 February
            if self._back(then.isoformat(), "A year ago" if years == 1 else f"{years} years ago"):
                return
        for ago, words in ((30, "30 days ago"), (7, "A week ago")):
            if self._back((day - timedelta(ago)).isoformat(), words):
                return
        self.before.hide()

    def _back(self, day: str, words: str) -> bool:
        text = " ".join(read(day)[0].split())
        if not text:
            return False
        self.before.setText(f"{words}:  {text[:70]}{'...' if len(text) > 70 else ''}".replace("&", "&&"))
        self.before.clicked.disconnect()
        self.before.clicked.connect(lambda: self.show_day(day))
        self.before.show()
        return True

    def _typed(self) -> None:
        if self.ready:
            self.save.start()

    def keep(self) -> None:
        self.save.stop()
        text = self.words.toPlainText()
        if self.ready and text != self.text:
            try:
                write(self.day, text, self.mood)
            except OSError as error:
                toast(self, f"Not saved: {error.strerror}")
                return
            self.text, self.stamp = text, self._stamp()
            self._fill()
            self._show()

    def _mood(self, mood: int) -> None:
        self.keep()
        try:
            set_mood(self.day, 0 if mood == self.mood else mood)
        except OSError as error:
            toast(self, f"Not saved: {error.strerror}")

    def _look(self) -> None:
        """A page that another program changed is shown, but never over what you are typing."""
        if date.today() != self.last:
            if self.day == self.last.isoformat() and not self.save.isActive():
                self.show_day(date.today().isoformat())
            self.last = date.today()
            self.month.update()
        if self._stamp() != self.stamp and not self.save.isActive() and self.words.toPlainText() == self.text:
            self.again()

    # ---- all of them

    def _fill(self) -> None:
        every = days()
        self.month.have = {day: read(day)[1] for day in every}
        self.month.update()
        asked = self.find.text().lower().split()
        self.list.clear()
        shown = 0
        for day in every:
            text = " ".join(read(day)[0].split())
            low = text.lower()
            if asked and not all(word in low or word in long(date.fromisoformat(day)).lower() for word in asked):
                continue
            at = max(0, low.find(asked[0]) - 12) if asked else 0
            then = date.fromisoformat(day)
            item = QListWidgetItem(f"{then.day} {QLocale.system().monthName(then.month, QLocale.FormatType.ShortFormat)} {then.year}\n{('...' if at else '') + text[at : at + 60] or (NAMES[read(day)[1] - 1] if read(day)[1] else 'Empty')}")
            item.setData(Qt.ItemDataRole.UserRole, day)
            self.list.addItem(item)
            item.setSelected(day == self.day)
            shown += 1
            if shown >= 200:
                break
        if asked and not shown:
            item = QListWidgetItem("Nothing found")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)

    def _one_file(self) -> None:
        self.keep()
        parts = []
        for day in reversed(days()):
            text, mood = read(day)
            head = long(date.fromisoformat(day)) + (f"   ({NAMES[mood - 1]})" if mood else "")
            parts.append(f"{head}\n{'-' * len(head)}\n{text.strip()}\n")
        if not parts:
            toast(self, "There is nothing in it yet")
            return
        whole = os.path.join(folder(), "Everything.txt")
        try:
            write_text(whole, "\n\n".join(parts))
        except OSError as error:
            toast(self, f"Not saved: {error.strerror}")
            return
        toast(self, "Saved as Everything.txt")
        win.open_it(folder())

    def _folder(self) -> None:
        self.keep()
        os.makedirs(folder(), exist_ok=True)
        win.open_it(folder())

    def closeEvent(self, a0: Any) -> None:
        self.keep()
        if self in _open:
            _open.remove(self)
        super().closeEvent(a0)
