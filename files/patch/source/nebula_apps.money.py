"""What comes in and what goes out: spending, things you pay every month, goals and the whole year."""

import csv
import io
import math
import os
import re
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from PyQt6.QtCore import QLocale, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLineEdit, QMenu, QProgressBar, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, Ask, NebulaWindow, art, button, label, look, mark, read_json, style, toast, write_json, write_text

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
# What it is for, the words that give it away, and its color
KINDS: dict[str, tuple[str, str]] = {
    "Food": ("food lunch dinner breakfast coffee pizza burger restaurant groceries supermarket walmart aldi lidl kroger costco bakery snack mcdonalds starbucks doordash ubereats beer bar", "#ffb454"),
    "Home": ("rent mortgage electricity power water heating internet wifi phone furniture ikea repair cleaning insurance", "#4aa8ff"),
    "Getting around": ("gas fuel petrol uber lyft taxi bus train ticket parking car bike flight toll", "#8f7bff"),
    "Fun": ("game games steam cinema movie film concert party netflix spotify disney hulu youtube twitch book hobby xbox playstation nintendo", "#ff5aa8"),
    "Things": ("clothes shoes shirt amazon ebay electronics pc mouse keyboard monitor gift present toy headphones", "#39d5c4"),
    "Health": ("doctor pharmacy medicine dentist gym haircut glasses therapy vitamins", "#ff6a6a"),
    "Learning": ("school course university tuition class lesson books training", "#a8d84a"),
    "Other": ("", "#93a4c8"),
}
IN = "Income"
EVERY = {"week": "every week", "month": "every month", "quarter": "every 3 months", "year": "every year"}
PER_YEAR = {"week": 365.25 / 7, "month": 12, "quarter": 4, "year": 1}
SIGNS = {"$": "$", "€": "€", "£": "£", "¥": "¥", "₹": "₹", "kr": "kr", "zł": "zł", "CHF": "CHF", "R$": "R$"}


def path() -> str:
    return art("money.json")


def read() -> dict[str, Any]:
    saved = read_json(path(), {})
    saved = saved if isinstance(saved, dict) else {}

    def rows(name: str, *need: str) -> list[dict[str, Any]]:
        return [r for r in saved.get(name) or [] if isinstance(r, dict) and all(r.get(k) not in (None, "") for k in need)]

    return {
        "rows": [r for r in rows("rows", "id", "day", "what") if isinstance(r.get("cents"), int)],
        "subs": [r for r in rows("subs", "id", "name", "next") if isinstance(r.get("cents"), int) and r.get("every") in EVERY],
        "goals": [r for r in rows("goals", "id", "name") if isinstance(r.get("want"), int) and isinstance(r.get("have"), int)],
        "budget": saved.get("budget") if isinstance(saved.get("budget"), int) else 0,
        "sign": str(saved.get("sign") or QLocale.system().currencySymbol() or "$")[:4],
    }


def change(work: Callable[[dict[str, Any]], None]) -> None:
    saved = read()
    work(saved)
    write_json(path(), saved)


def new_id(rows: list[dict[str, Any]]) -> int:
    return max(int(time.time() * 1000), max((r["id"] for r in rows if isinstance(r.get("id"), int)), default=0) + 1)


def show(cents: int, sign: str | None = None, short: bool = False) -> str:
    sign = read()["sign"] if sign is None else sign
    number = f"{abs(cents) / 100:,.0f}" if short or cents % 100 == 0 and abs(cents) >= 100000 else f"{abs(cents) / 100:,.2f}"
    return ("\u2212" if cents < 0 else "") + (sign + number if len(sign) == 1 else f"{number} {sign}")


def number(text: str) -> int:
    """Cents from 12, 12.50, 12,50, 1,200.50 and 1.200,50. Raises ValueError if it is none of them."""
    text = re.sub(r"[^\d.,]", "", text)
    last = max(text.rfind("."), text.rfind(","))
    if last >= 0 and 1 <= len(text) - last - 1 <= 2:
        whole, rest = re.sub(r"[.,]", "", text[:last]), text[last + 1 :].ljust(2, "0")
    else:
        whole, rest = re.sub(r"[.,]", "", text), "00"
    cents = int(whole or "0") * 100 + int(rest)
    if not (whole or rest.strip("0")) or cents > 10**12:
        raise ValueError
    return cents


def guess(what: str, rows: list[dict[str, Any]]) -> str:
    """The same as last time, or by the words in it."""
    low = what.lower()
    for one in rows:
        if one["what"].lower() == low and one.get("kind") in KINDS:
            return str(one["kind"])
    words = set(re.findall(r"\w+", low))
    return next((kind for kind, (known, _) in KINDS.items() if words & set(known.split())), "Other")


def understand(text: str, today: date | None = None) -> tuple[int, str, str] | None:
    """"12.50 lunch yesterday" becomes how much, what for and the day. A + in front is money that came in."""
    today = today or date.today()
    text, day = text.strip(), today
    if found := re.search(r"\s(?:on |last )?(today|yesterday|" + "|".join(DAYS) + r")$", text, re.I):
        word = found[1].lower()
        day = today if word == "today" else today - timedelta(1) if word == "yesterday" else today - timedelta((today.weekday() - DAYS.index(word) - 1) % 7 + 1)
        text = text[: found.start()].strip()
    money = r"([+-]?)\s*(?:[^\w\s+.,-]|kr|zł|chf)?\s*(\d[\d.,]*)\s*(?:[^\w\s+.,-]|kr|zł|chf|usd|eur|gbp)?"
    if found := re.match(money + r"\s+(\S.*)$", text, re.I):
        plus, amount, what = found.groups()
    elif found := re.match(r"(.*\S)\s+" + money + "$", text, re.I):
        what, plus, amount = found.groups()
    else:
        return None
    try:
        cents = number(amount)
    except ValueError:
        return None
    if not cents:
        return None
    if what.lower().startswith(("for ", "on ")):
        what = what.split(" ", 1)[1]
    return (cents if plus == "+" else -cents), what.strip()[:80], day.isoformat()


def add_row(cents: int, what: str, day: str = "", kind: str = "") -> None:
    def work(saved: dict[str, Any]) -> None:
        saved["rows"].insert(0, {"id": new_id(saved["rows"]), "day": day or date.today().isoformat(), "what": what[:80], "cents": cents, "kind": kind or (IN if cents > 0 else guess(what, saved["rows"]))})

    change(work)


def add(text: str) -> bool:
    if found := understand(text):
        add_row(*found)
        return True
    return False


def after(day: str, every: str, start: int = 0) -> str:
    """The next time. The 31st stays the last day in short months, and is the 31st again after them."""
    now = date.fromisoformat(day)
    if every == "week":
        return (now + timedelta(7)).isoformat()
    months = now.year * 12 + now.month - 1 + {"month": 1, "quarter": 3, "year": 12}[every]
    year, month = months // 12, months % 12 + 1
    last = (date(year + month // 12, month % 12 + 1, 1) - timedelta(1)).day
    return date(year, month, min(start or now.day, last)).isoformat()


def settle() -> list[str]:
    """Writes down what was paid by itself, and gives back what is paid tomorrow. Each only once."""
    saved, today, told, changed = read(), date.today(), [], False
    for one in saved["subs"]:
        try:
            date.fromisoformat(one["next"])
        except (ValueError, TypeError):
            continue
        for _ in range(60):
            if one["next"] > today.isoformat():
                break
            saved["rows"].insert(0, {"id": new_id(saved["rows"]), "day": one["next"], "what": one["name"], "cents": -one["cents"], "kind": one.get("kind") or guess(one["name"], saved["rows"])})
            one["next"], changed = after(one["next"], one["every"], int(one.get("start") or 0)), True
        if one["next"] == (today + timedelta(1)).isoformat() and one.get("told") != one["next"]:
            one["told"], changed = one["next"], True
            told.append(f"{one['name']} costs {show(one['cents'], saved['sign'])} tomorrow")
    if changed:
        write_json(path(), saved)
    return told


def month_of(saved: dict[str, Any], month: str) -> tuple[int, int, dict[str, int]]:
    """What came in, what went out, and what for."""
    rows = [r for r in saved["rows"] if str(r["day"]).startswith(month)]
    kinds: dict[str, int] = {}
    for one in rows:
        if one["cents"] < 0:
            kind = one.get("kind") if one.get("kind") in KINDS else "Other"
            kinds[str(kind)] = kinds.get(str(kind), 0) - one["cents"]
    return sum(r["cents"] for r in rows if r["cents"] > 0), sum(kinds.values()), dict(sorted(kinds.items(), key=lambda k: -k[1]))


def a_month(subs: list[dict[str, Any]]) -> int:
    return round(sum(s["cents"] * PER_YEAR[s["every"]] / 12 for s in subs))


def bank(text: str, american: bool = True) -> list[tuple[int, str, str]]:
    """Rows from the file a bank gives you. Every bank calls the columns something else."""
    try:
        kind: Any = csv.Sniffer().sniff(text[:4000], ",;\t")
    except csv.Error:
        kind = csv.excel
    lines = [row for row in csv.reader(io.StringIO(text), kind) if any(c.strip() for c in row)]
    names = {"day": ("date", "datum", "fecha", "booking"), "what": ("description", "payee", "merchant", "name", "memo", "details", "text", "concept"), "sum": ("amount", "betrag", "value", "importe", "sum"), "out": ("debit", "withdraw", "paid out", "money out"), "in": ("credit", "deposit", "paid in", "money in")}
    for at, row in enumerate(lines[:15]):
        low = [c.strip().lower() for c in row]
        where = {key: next((i for w in words for i, c in enumerate(low) if w in c), -1) for key, words in names.items()}
        if where["day"] >= 0 and where["what"] >= 0 and max(where["sum"], where["out"], where["in"]) >= 0:
            break
    else:
        return []

    def cell(row: list[str], key: str) -> str:
        return row[where[key]].strip() if 0 <= where[key] < len(row) else ""

    def money(raw: str) -> int:
        try:
            return number(raw) * (-1 if re.match(r"^\s*[^\d]*[-\u2212(]", raw) or raw.endswith("-") else 1)
        except ValueError:
            return 0

    forms = ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y", *(("%m/%d/%Y", "%m/%d/%y", "%d/%m/%Y") if american else ("%d/%m/%Y", "%d/%m/%y", "%m/%d/%Y")), "%Y/%m/%d", "%d-%m-%Y", "%d %b %Y", "%b %d, %Y")
    found = []
    for row in lines[at + 1 :]:
        day = ""
        for form in forms:
            try:
                day = datetime.strptime(cell(row, "day").split("T")[0], form).date().isoformat()
                break
            except ValueError:
                pass
        cents = money(cell(row, "sum")) if where["sum"] >= 0 else abs(money(cell(row, "in"))) - abs(money(cell(row, "out")))
        if day and cents and cell(row, "what"):
            found.append((cents, re.sub(r"\s+", " ", cell(row, "what"))[:80], day))
    return found


def letters(size: float, bold: bool = False, display: bool = False) -> QFont:
    made = QFont("Nebula Display" if display else "Nebula UI")
    made.setPixelSize(round(size))
    made.setBold(bold)
    return made


class Ring(QWidget):
    """What the month went for."""

    def __init__(self) -> None:
        super().__init__()
        self.kinds: dict[str, int] = {}
        self.sign, self.budget = "$", 0
        self.setFixedHeight(200)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        total = sum(self.kinds.values())
        room = QRectF(16, 14, 172, 172)
        paint.setPen(QPen(QColor(255, 255, 255, 22), 20))
        paint.drawArc(room, 0, 5760)
        turn = 90.0
        for kind, cents in self.kinds.items():
            part = 360 * cents / total
            paint.setPen(QPen(QColor(KINDS[kind][1]), 20, cap=Qt.PenCapStyle.FlatCap))
            paint.drawArc(room, round(turn * 16), -round(max(0.5, part - 1.5) * 16))
            turn -= part
        paint.setPen(QColor(TEXT))
        words = show(total, self.sign, total >= 1000000)
        paint.setFont(letters(24 if len(words) < 9 else 18, True, True))
        paint.drawText(room.adjusted(0, -12, 0, -12), Qt.AlignmentFlag.AlignCenter, words)
        paint.setFont(letters(12))
        paint.setPen(QColor(SOFT))
        paint.drawText(room.adjusted(0, 26, 0, 26), Qt.AlignmentFlag.AlignCenter, "went out")
        for i, (kind, cents) in enumerate(list(self.kinds.items())[:7]):
            y = 16 + i * 25
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor(KINDS[kind][1]))
            paint.drawEllipse(QPointF(222, y + 10), 5, 5)
            paint.setPen(QColor(TEXT))
            paint.setFont(letters(13))
            paint.drawText(QRectF(236, y, 130, 20), Qt.AlignmentFlag.AlignVCenter, kind)
            paint.setFont(letters(13, True))
            paint.drawText(QRectF(360, y, 100, 20), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, show(cents, self.sign))
            paint.setPen(QColor(SOFT))
            paint.setFont(letters(12))
            paint.drawText(QRectF(466, y, 46, 20), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, f"{cents / total:.0%}")
        if not self.kinds:
            paint.setPen(QColor(SOFT))
            paint.setFont(letters(13))
            paint.drawText(QRectF(222, 14, max(100, self.width() - 240), 172), Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, "Nothing went out this month.")


class Year(QWidget):
    """Twelve months, two bars each."""

    def __init__(self) -> None:
        super().__init__()
        self.months: list[tuple[str, int, int]] = []
        self.sign = "$"
        self.setMinimumHeight(280)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        most = max([max(m[1], m[2]) for m in self.months] or [0]) or 1
        step = 10 ** math.floor(math.log10(most))
        step = next(step * k for k in (0.25, 0.5, 1, 2.5) if most / (step * k) <= 5)
        low, high, left = self.height() - 28, 12, 62
        paint.setFont(letters(11))
        for i in range(math.ceil(most / step) + 1):
            y = low - (low - high) * i * step / (math.ceil(most / step) * step)
            paint.setPen(QColor(255, 255, 255, 20))
            paint.drawLine(QPointF(left, y), QPointF(self.width() - 6, y))
            paint.setPen(QColor(SOFT))
            paint.drawText(QRectF(0, y - 9, left - 8, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, show(round(i * step), self.sign, True))
        top = math.ceil(most / step) * step
        wide = (self.width() - left - 6) / 12
        for i, (name, came, went) in enumerate(self.months):
            for k, (cents, color) in enumerate(((came, "#39d58a"), (went, look.colors[2]))):
                tall = (low - high) * cents / top
                if cents:
                    paint.setPen(Qt.PenStyle.NoPen)
                    paint.setBrush(QColor(color))
                    paint.drawRoundedRect(QRectF(left + i * wide + wide * (0.18 + 0.33 * k), low - max(3, tall), wide * 0.29, max(3, tall)), 3, 3)
            paint.setPen(QColor(SOFT))
            paint.drawText(QRectF(left + i * wide, low + 6, wide, 18), Qt.AlignmentFlag.AlignCenter, name)


class Money(NebulaWindow):
    app_name, app_code = "Money", "\ue94c"
    VIEWS = {"month": "This month", "subs": "Every month", "goals": "Goals", "year": "The year"}

    def __init__(self, rest: str = ""):
        super().__init__("Money", (860, 740), (680, 480))
        self.view, self.stamp, self.at = "month", None, date.today().replace(day=1)
        settle()
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 8, 12)
        room.setSpacing(9)
        top = QHBoxLayout()
        self.line = QLineEdit()
        self.line.setStyleSheet("font-size: 16px; padding: 9px 12px;")
        self.line.setMaxLength(140)
        self.line.returnPressed.connect(self._add)
        top.addWidget(self.line, 1)
        top.addWidget(button("Add", self._add, "main"))
        room.addLayout(top)
        views = QHBoxLayout()
        views.setSpacing(3)
        self.views = {}
        for key, name in self.VIEWS.items():
            self.views[key] = button(name, lambda key=key: self.show_view(key), "nav")
            views.addWidget(self.views[key])
        views.addStretch(1)
        views.addWidget(button("\ue712", self._more, "tool", "Budget, currency, files"))
        room.addLayout(views)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        room.addWidget(self.area, 1)
        self.body.addLayout(room, 1)
        self.beat = QTimer(self)
        self.beat.setInterval(1500)
        self.beat.timeout.connect(self._look)
        self.beat.start()
        self.go(rest)
        self.line.setFocus()

    def go(self, rest: str) -> None:
        self.show_view(rest if rest in self.VIEWS else "month")

    def _now(self) -> Any:
        try:
            facts = os.stat(path())
            return facts.st_mtime_ns, facts.st_size, date.today()
        except OSError:
            return date.today()

    def _look(self) -> None:
        if self._now() != self.stamp:
            self.show_view(self.view)

    # ---- the four views

    def show_view(self, view: str) -> None:
        where = self.area.verticalScrollBar().value() if view == self.view else 0
        self.view, self.stamp, self.saved = view, self._now(), read()
        self.sign = self.saved["sign"]
        for key, part in self.views.items():
            mark(part, key == view)
        self.line.setPlaceholderText({"month": "12.50 lunch          +800 salary          45 shoes yesterday", "subs": "Netflix 15.49          Car insurance 240 every year          Rent 900 on the 1st", "goals": "New PC 1500", "year": "12.50 lunch"}[view])
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 8, 0)
        self.list.setSpacing(6)
        {"month": self._month, "subs": self._subs, "goals": self._goals, "year": self._year}[view]()
        self.list.addStretch(1)
        self.area.setWidget(holder)  # Qt throws the old one away
        QTimer.singleShot(0, lambda: self.area.verticalScrollBar().setValue(where))

    def _box(self) -> tuple[QFrame, QVBoxLayout]:
        box = QFrame()
        box.setObjectName("card")
        inside = QVBoxLayout(box)
        inside.setContentsMargins(14, 10, 14, 10)
        inside.setSpacing(4)
        self.list.addWidget(box)
        return box, inside

    def _three(self, *facts: tuple[str, str, str]) -> None:
        line = QHBoxLayout()
        line.setSpacing(8)
        for name, words, color in facts:
            box = QFrame()
            box.setObjectName("card")
            inside = QVBoxLayout(box)
            inside.setContentsMargins(14, 9, 14, 9)
            inside.setSpacing(0)
            inside.addWidget(label(name, "dim"))
            big = label(words, "big")
            big.setStyleSheet(f"font-size: 22px; font-weight: 800; color: {color};")
            inside.addWidget(big)
            line.addWidget(box, 1)
        self.list.addLayout(line)

    def _row(self, sign: str, color: str, name: str, more: str, amount: str, tint: str, menu: Callable[[], None]) -> QFrame:
        row = QFrame()
        row.setObjectName("tile")
        inside = QHBoxLayout(row)
        inside.setContentsMargins(12, 7, 8, 7)
        inside.setSpacing(10)
        dot = label(sign)
        dot.setStyleSheet(f"color: {color}; font-size: {30 if sign == chr(8226) else 15}px;")
        dot.setFixedWidth(17)
        inside.addWidget(dot)
        words = QVBoxLayout()
        words.setSpacing(0)
        title = label(name, "title", True)
        title.setStyleSheet("font-size: 14px; font-weight: 600;")
        words.addWidget(title)
        if more:
            words.addWidget(label(more, "dim"))
        inside.addLayout(words, 1)
        much = label(amount, "title")
        much.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {tint};")
        inside.addWidget(much)
        inside.addWidget(button("\ue712", menu, "tool", "More"))
        row.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        row.customContextMenuRequested.connect(lambda _: menu())
        return row

    def _month(self) -> None:
        saved, key = self.saved, self.at.isoformat()[:7]
        came, went, kinds = month_of(saved, key)
        line = QHBoxLayout()
        locale = QLocale.system()
        line.addWidget(button("\ue76b", lambda: self._go_month(-1), "tool", "The month before"))
        line.addWidget(label(f"{locale.standaloneMonthName(self.at.month).capitalize()} {self.at.year}", "big"))
        after = button("\ue76c", lambda: self._go_month(1), "tool", "The next month")
        after.setEnabled(self.at < date.today().replace(day=1))
        line.addWidget(after)
        line.addStretch(1)
        self.list.addLayout(line)
        left = came - went
        self._three(("Came in", show(came, self.sign), "#39d58a"), ("Went out", show(went, self.sign), TEXT), ("Left over", show(left, self.sign), "#39d58a" if left >= 0 else "#ff7a8a"))
        if saved["budget"]:
            _, inside = self._box()
            rest = saved["budget"] - went
            now = date.today()
            days = ((self.at + timedelta(32)).replace(day=1) - now).days if key == now.isoformat()[:7] else 0
            inside.addWidget(label((f"{show(rest, self.sign)} of {show(saved['budget'], self.sign)} left" + (f", that is {show(rest // days, self.sign)} a day" if days > 0 else "")) if rest >= 0 else f"{show(-rest, self.sign)} over your budget of {show(saved['budget'], self.sign)}", "title"))
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setRange(0, 1000)
            bar.setValue(min(1000, went * 1000 // saved["budget"]))
            if rest < 0:
                bar.setStyleSheet("QProgressBar::chunk { background: #ff5b78; }")
            inside.addWidget(bar)
        _, inside = self._box()
        ring = Ring()
        ring.kinds, ring.sign = kinds, self.sign
        inside.addWidget(ring)
        rows = sorted((r for r in saved["rows"] if str(r["day"]).startswith(key)), key=lambda r: (r["day"], r["id"]), reverse=True)
        day = ""
        for one in rows[:400]:
            if one["day"] != day:
                day = one["day"]
                self.list.addWidget(label(self._day(day), "dim"))
            kind = one.get("kind") or "Other"
            self.list.addWidget(self._row("\ue73e" if one["cents"] > 0 else "\u2022", "#39d58a" if one["cents"] > 0 else KINDS.get(kind, KINDS["Other"])[1], one["what"], kind, ("+" if one["cents"] > 0 else "") + show(one["cents"], self.sign).lstrip("\u2212"), "#39d58a" if one["cents"] > 0 else TEXT, lambda one=one: self._change(one)))
        if not rows:
            self.list.addWidget(label("Nothing here yet. Type an amount and what it was for, and press Enter. A + in front is money you got.", "dim", True))

    @staticmethod
    def _day(day: str) -> str:
        try:
            then = date.fromisoformat(day)
        except ValueError:
            return day
        far = (date.today() - then).days
        locale = QLocale.system()
        return "Today" if far == 0 else "Yesterday" if far == 1 else f"{locale.dayName(then.isoweekday()).capitalize()}, {then.day} {locale.monthName(then.month)}"

    def _go_month(self, way: int) -> None:
        self.at = ((self.at - timedelta(1)) if way < 0 else (self.at + timedelta(32))).replace(day=1)
        self.show_view("month")

    def _subs(self) -> None:
        subs = sorted(self.saved["subs"], key=lambda s: s["next"])
        each = a_month(subs)
        self._three(("A month", show(each, self.sign), TEXT), ("A year", show(each * 12, self.sign), "#ffb454"), ("How many", str(len(subs)), TEXT))
        for one in subs:
            far = (date.fromisoformat(one["next"]) - date.today()).days if re.fullmatch(r"\d{4}-\d\d-\d\d", str(one["next"])) else 0
            soon = "tomorrow" if far == 1 else f"in {far} days" if far else "today"
            self.list.addWidget(self._row("\ue72c", KINDS.get(one.get("kind") or guess(one["name"], []), KINDS["Other"])[1], one["name"], f"{EVERY[one['every']].capitalize()}, next {soon}", show(one["cents"], self.sign), "#ffb454" if far <= 3 else TEXT, lambda one=one: self._change_sub(one)))
        self.list.addWidget(label("Each one is written down by itself on its day, and you hear about it the day before." if subs else "What do you pay every month? Type it with its price, and see what it costs in a year.", "dim", True))

    def _goals(self) -> None:
        for one in self.saved["goals"]:
            _, inside = self._box()
            line = QHBoxLayout()
            line.addWidget(label(one["name"], "big"))
            line.addStretch(1)
            line.addWidget(label(f"{show(one['have'], self.sign)} of {show(one['want'], self.sign)}", "title"))
            line.addWidget(button("Put in", lambda one=one: self._put(one, 1), "main"))
            line.addWidget(button("Take out", lambda one=one: self._put(one, -1)))
            line.addWidget(button("\ue74d", lambda one=one: self._drop("goals", one, one["name"]), "tool", "Remove it"))
            inside.addLayout(line)
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setRange(0, 1000)
            bar.setValue(max(0, min(1000, one["have"] * 1000 // max(1, one["want"]))))
            inside.addWidget(bar)
            left = one["want"] - one["have"]
            inside.addWidget(label("You did it." if left <= 0 else f"{show(left, self.sign)} to go. With {show(math.ceil(left / 12), self.sign)} a month you have it in a year.", "dim"))
        if not self.saved["goals"]:
            self.list.addWidget(label("What are you saving for? Type its name and what it costs.", "dim"))

    def _year(self) -> None:
        now = date.today()
        locale = QLocale.system()
        months = []
        for back in range(11, -1, -1):
            total = now.year * 12 + now.month - 1 - back
            came, went, _ = month_of(self.saved, f"{total // 12:04d}-{total % 12 + 1:02d}")
            months.append((locale.standaloneMonthName(total % 12 + 1, QLocale.FormatType.ShortFormat), came, went))
        came, went = sum(m[1] for m in months), sum(m[2] for m in months)
        used = max(1, sum(bool(m[1] or m[2]) for m in months))
        self._three(("Came in, 12 months", show(came, self.sign), "#39d58a"), ("Went out", show(went, self.sign), TEXT), ("Out in a normal month", show(went // used, self.sign), "#ffb454"))
        _, inside = self._box()
        chart = Year()
        chart.months, chart.sign = months, self.sign
        inside.addWidget(chart)
        spent: dict[str, int] = {}
        names: dict[str, str] = {}  # Rent and rent are the same
        for one in self.saved["rows"]:
            if one["cents"] < 0 and str(one["day"]) > (now - timedelta(365)).isoformat():
                name = names.setdefault(one["what"].lower(), one["what"])
                spent[name] = spent.get(name, 0) - one["cents"]
        if spent:
            self.list.addWidget(label("Most of it went to", "dim"))
            for name, cents in sorted(spent.items(), key=lambda s: -s[1])[:6]:
                line = QHBoxLayout()
                line.setContentsMargins(6, 0, 6, 0)
                line.addWidget(label(name), 1)
                line.addWidget(label(show(cents, self.sign), "title"))
                self.list.addLayout(line)

    # ---- changing something

    def _add(self) -> None:
        text = self.line.text().strip()
        if not text:
            return
        good = self._add_sub(text) if self.view == "subs" else self._add_goal(text) if self.view == "goals" else add(text)
        if not good:
            toast(self, "Type an amount too, like: 12.50 lunch")
            return
        self.line.clear()
        self.at = self.at if self.view in ("subs", "goals") else date.fromisoformat(read()["rows"][0]["day"]).replace(day=1)
        self.show_view("month" if self.view == "year" else self.view)

    def _add_sub(self, text: str) -> bool:
        every, today, start = "month", date.today(), 0
        for word, found in (("year", r"(?:every|a|per) ?year|yearly"), ("week", r"(?:every|a|per) ?week|weekly"), ("quarter", r"every (?:3|three) months|quarterly"), ("month", r"(?:every|a|per) ?month|monthly")):
            if re.search(rf"\b(?:{found})\b", text, re.I):
                every, text = word, re.sub(rf"\s*\b(?:{found})\b", "", text, flags=re.I)
                break
        if found := re.search(r"\s+on the (\d{1,2})(?:st|nd|rd|th)?\b", text, re.I):
            start = min(31, max(1, int(found[1])))
            text = text[: found.start()] + text[found.end() :]
        got = understand(text)
        if not got:
            return False
        day = after(today.isoformat(), every)
        if start:
            last = ((today.replace(day=1) + timedelta(32)).replace(day=1) - timedelta(1)).day
            day = today.replace(day=min(start, last)).isoformat()
            day = after(day, "month", start) if day <= today.isoformat() else day
        change(lambda s: s["subs"].append({"id": new_id(s["subs"]), "name": got[1], "cents": abs(got[0]), "every": every, "next": day, "start": start or today.day, "kind": guess(got[1], s["rows"])}))
        return True

    def _add_goal(self, text: str) -> bool:
        if got := understand(text):
            change(lambda s: s["goals"].append({"id": new_id(s["goals"]), "name": got[1], "want": abs(got[0]), "have": 0}))
        return bool(got)

    def _set(self, where: str, one: dict[str, Any], **new: Any) -> None:
        change(lambda s: [r.update(new) for r in s[where] if r["id"] == one["id"]])  # type: ignore[func-returns-value]
        self.show_view(self.view)

    def _drop(self, where: str, one: dict[str, Any], name: str) -> None:
        def drop() -> None:
            change(lambda s: s.update({where: [r for r in s[where] if r["id"] != one["id"]]}))
            self.show_view(self.view)

        Ask(self, f"Remove {name}?", "", [("Remove", drop), ("Cancel", None)])

    def _amount(self, title: str, done: Callable[[int], None], now: int = 0) -> None:
        def answer(text: str) -> None:
            try:
                done(number(text))
            except ValueError:
                toast(self, "That is not an amount")

        Ask(self, title, "", [("Save", answer), ("Cancel", None)], f"{now / 100:.2f}" if now else "")

    def _change(self, one: dict[str, Any]) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(style())
        if one["cents"] < 0:
            kinds = menu.addMenu("What for")
            for kind in KINDS:
                kinds.addAction(kind, lambda kind=kind: self._set("rows", one, kind=kind))
        menu.addAction("Another amount...", lambda: self._amount("How much was it?", lambda cents: self._set("rows", one, cents=cents if one["cents"] > 0 else -cents), abs(one["cents"])))
        menu.addAction("Another name...", lambda: Ask(self, "What was it?", "", [("Save", lambda text: text.strip() and self._set("rows", one, what=text.strip()[:80])), ("Cancel", None)], one["what"]))
        menu.addAction("A day earlier", lambda: self._set("rows", one, day=(date.fromisoformat(one["day"]) - timedelta(1)).isoformat()))
        if one["cents"] < 0:
            menu.addAction("I pay this every month", lambda: (change(lambda s: s["subs"].append({"id": new_id(s["subs"]), "name": one["what"], "cents": -one["cents"], "every": "month", "next": after(max(one["day"], (date.today() - timedelta(27)).isoformat()), "month", int(one["day"][8:])), "start": int(one["day"][8:]), "kind": one.get("kind")})), self.show_view("subs")))
        menu.addSeparator()
        menu.addAction("Remove it", lambda: self._drop("rows", one, one["what"]))
        menu.exec(self.cursor().pos())

    def _change_sub(self, one: dict[str, Any]) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(style())
        for key, name in EVERY.items():
            if key != one["every"]:
                menu.addAction(name.capitalize(), lambda key=key: self._set("subs", one, every=key))
        menu.addAction("Another price...", lambda: self._amount("What does it cost now?", lambda cents: self._set("subs", one, cents=cents), one["cents"]))
        menu.addAction("Skip the next one", lambda: self._set("subs", one, next=after(one["next"], one["every"], int(one.get("start") or 0))))
        menu.addSeparator()
        menu.addAction("I stopped it", lambda: self._drop("subs", one, one["name"]))
        menu.exec(self.cursor().pos())

    def _put(self, one: dict[str, Any], way: int) -> None:
        self._amount(f"{'Put in' if way > 0 else 'Take out'}: how much?", lambda cents: self._set("goals", one, have=max(0, one["have"] + way * cents)))

    def _more(self) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(style())
        menu.addAction("Budget for a month...", lambda: self._amount("How much may go out in a month?", self._budget, self.saved["budget"]))
        if self.saved["budget"]:
            menu.addAction("No budget", lambda: self._budget(0))
        signs = menu.addMenu(f"Currency: {self.sign}")
        for sign in SIGNS:
            signs.addAction(sign, lambda sign=sign: (change(lambda s: s.update(sign=sign)), self.show_view(self.view)))
        menu.addSeparator()
        menu.addAction("Read a file from my bank...", self._bank)
        menu.addAction("Save everything for Excel...", self._save)
        menu.exec(self.cursor().pos())

    def _budget(self, cents: int) -> None:
        change(lambda s: s.update(budget=cents))
        self.show_view(self.view)

    def _bank(self) -> None:
        file, _ = QFileDialog.getOpenFileName(self, "The file from your bank", win.known_folder("Downloads"), "Tables (*.csv *.txt)")
        if not file:
            return
        try:
            with open(file, "rb") as opened:
                raw = opened.read(8_000_000)
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("cp1252", "replace")
            found = bank(text, QLocale.system().dateFormat(QLocale.FormatType.ShortFormat).lower().startswith("m"))
        except OSError:
            found = []
        if not found:
            Ask(self, "Nothing was found in it", "The file needs a line with names above its columns: a date, a description and an amount.", [("All right", None)])
            return

        def work(saved: dict[str, Any]) -> None:
            have = {(r["day"], r["what"], r["cents"]) for r in saved["rows"]}
            fresh = [f for f in found if (f[2], f[1], f[0]) not in have]
            first = new_id(saved["rows"])
            for i, (cents, what, day) in enumerate(fresh):
                saved["rows"].insert(0, {"id": first + i, "day": day, "what": what, "cents": cents, "kind": IN if cents > 0 else guess(what, saved["rows"][:3000])})
            toast(self, f"{len(fresh)} new, {len(found) - len(fresh)} were there already")

        change(work)
        self.show_view(self.view)

    def _save(self) -> None:
        file, _ = QFileDialog.getSaveFileName(self, "Save it", os.path.join(win.known_folder("Documents"), f"Money {date.today()}.csv"), "Tables (*.csv)")
        if file:
            made = io.StringIO()
            out = csv.writer(made, lineterminator="\n")
            out.writerow(["Date", "Description", "Category", "Amount"])
            for one in sorted(self.saved["rows"], key=lambda r: r["day"]):
                what = one["what"]
                out.writerow([one["day"], "'" + what if what[:1] in "=+-@" else what, one.get("kind") or "", f"{one['cents'] / 100:.2f}"])  # a name can't become a formula
            try:
                write_text(file, "\ufeff" + made.getvalue())
                toast(self, "Saved")
            except OSError:
                toast(self, "It could not be saved there")
