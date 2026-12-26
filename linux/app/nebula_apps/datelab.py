"""Date lab: differences, date maths, weekday facts and Unix timestamps."""

import calendar
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QPlainTextEdit, QVBoxLayout

from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "datelab.json"
MOST = 60
UNITS = ("Days", "Weeks", "Months", "Business days")
MONO = "QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 13px; }"
FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d %Y",
    "%b %d, %Y",
    "%B %d %Y",
    "%B %d, %Y",
)
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def parse_date(text: str, today: date | None = None) -> date:
    """Reads a date written as 2026-12-26, 26/12/2026, 26 Dec 2026 or today."""
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("Type a date like 2026-12-26.")
    base = today or date.today()
    low = raw.lower()
    if low in ("today", "now"):
        return base
    if low == "tomorrow":
        return base + timedelta(days=1)
    if low == "yesterday":
        return base - timedelta(days=1)
    clean = re.sub(r"\s+", " ", raw)
    for fmt in FORMATS:
        try:
            return datetime.strptime(clean, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Could not read '{raw}'. Try 2026-12-26, 26/12/2026 or 26 Dec 2026.")


def to_iso(day: date | datetime) -> str:
    return day.strftime("%Y-%m-%d")


def format_long(day: date) -> str:
    return f"{WEEKDAYS[day.weekday()]}, {day.day} {MONTHS[day.month - 1]} {day.year}"


def days_in_month(day: date) -> int:
    return calendar.monthrange(day.year, day.month)[1]


def add_months(day: date, months: int) -> date:
    """Adds calendar months and clamps the day to the end of a shorter month."""
    total = day.year * 12 + (day.month - 1) + int(months)
    year, month0 = divmod(total, 12)
    month = month0 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def add_business_days(day: date, count: int) -> date:
    """Moves forward or back over weekdays only; Saturday and Sunday are skipped."""
    steps = int(count)
    if steps == 0:
        return day
    direction = 1 if steps > 0 else -1
    remaining = abs(steps)
    current = day
    while remaining:
        current += timedelta(days=direction)
        if current.weekday() < 5:
            remaining -= 1
    return current


def add_unit(day: date, amount: int, unit: str = "Days") -> date:
    if unit == "Days":
        return day + timedelta(days=int(amount))
    if unit == "Weeks":
        return day + timedelta(days=int(amount) * 7)
    if unit == "Months":
        return add_months(day, int(amount))
    if unit == "Business days":
        return add_business_days(day, int(amount))
    raise ValueError(f"Unknown unit '{unit}'.")


def weekday_count(first: date, second: date) -> int:
    """Signed count of Monday to Friday days after the first date up to the second."""
    if first == second:
        return 0
    direction = 1 if second > first else -1
    start, end = (first, second) if direction > 0 else (second, first)
    total_days = (end - start).days
    full_weeks, extra = divmod(total_days, 7)
    count = full_weeks * 5
    for offset in range(1, extra + 1):
        if (start + timedelta(days=full_weeks * 7 + offset)).weekday() < 5:
            count += 1
    return count * direction


def difference(first: date, second: date) -> dict[str, Any]:
    """Everything between two dates, in either order. The calendar part reads later minus earlier."""
    signed = (second - first).days
    early, late = (first, second) if first <= second else (second, first)
    days = (late - early).days
    total_months = (late.year - early.year) * 12 + (late.month - early.month)
    if late.day < early.day:
        total_months -= 1
    total_months = max(0, total_months)
    anchor = add_months(early, total_months)
    leftover = (late - anchor).days
    years, months = divmod(total_months, 12)
    weekdays = weekday_count(early, late)
    return {
        "signed_days": signed,
        "days": days,
        "weeks": days // 7,
        "week_rest": days % 7,
        "weekdays": weekdays,
        "weekend_days": days - weekdays,
        "years": years,
        "months": months,
        "month_days": leftover,
        "calendar": f"{years} year{'s' if years != 1 else ''}, {months} month{'s' if months != 1 else ''}, {leftover} day{'s' if leftover != 1 else ''}",
        "hours": days * 24,
        "minutes": days * 1440,
        "early": early,
        "late": late,
        "reversed": first > second,
    }


def date_facts(day: date) -> dict[str, Any]:
    start = date(day.year, 1, 1)
    day_of_year = (day - start).days + 1
    iso = day.isocalendar()
    leap = calendar.isleap(day.year)
    midnight = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    return {
        "iso": to_iso(day),
        "long": format_long(day),
        "weekday": WEEKDAYS[day.weekday()],
        "weekday_number": day.weekday() + 1,
        "weekend": day.weekday() >= 5,
        "iso_week": iso.week,
        "iso_year": iso.year,
        "quarter": (day.month - 1) // 3 + 1,
        "day_of_year": day_of_year,
        "days_left": (365 + (1 if leap else 0)) - day_of_year,
        "month_days": days_in_month(day),
        "year_days": 366 if leap else 365,
        "leap": leap,
        "unix_start": int(midnight.timestamp()),
        "unix_end": int(midnight.timestamp()) + 86399,
    }


def from_timestamp(value: str | int | float) -> date:
    """Reads Unix seconds, milliseconds or an ISO date-time and returns the UTC date."""
    text = str(value).strip()
    if not text:
        raise ValueError("Type a Unix timestamp or an ISO date.")
    try:
        number = float(text)
    except ValueError:
        number = None
    if number is not None:
        if abs(number) >= 1e11:
            number /= 1000.0
        return datetime.fromtimestamp(number, tz=timezone.utc).date()
    clean = text.replace("Z", "+00:00")
    try:
        seen = datetime.fromisoformat(clean)
    except ValueError:
        return parse_date(text)
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    return seen.astimezone(timezone.utc).date()


def report_text(first: date, second: date, amount: int = 30, unit: str = "Days") -> str:
    """The full readable answer for a pair of dates and an optional amount."""
    a = date_facts(first)
    b = date_facts(second)
    diff = difference(first, second)
    moved = add_unit(first, amount, unit)
    sign = "+" if amount >= 0 else ""
    lines = [
        f"START  {a['long']}  ({a['iso']})",
        f"  ISO week {a['iso_week']:02d} of {a['iso_year']}, quarter {a['quarter']}, day {a['day_of_year']} of {a['year_days']}",
        f"  {'Leap year' if a['leap'] else 'Common year'}, {a['month_days']} days this month, {a['days_left']} days left in the year",
        f"  Unix: {a['unix_start']} at 00:00 UTC to {a['unix_end']} at 23:59:59 UTC",
        "",
        f"END    {b['long']}  ({b['iso']})",
        f"  ISO week {b['iso_week']:02d} of {b['iso_year']}, quarter {b['quarter']}, day {b['day_of_year']} of {b['year_days']}",
        f"  {'Leap year' if b['leap'] else 'Common year'}, {b['month_days']} days this month, {b['days_left']} days left in the year",
        f"  Unix: {b['unix_start']} at 00:00 UTC to {b['unix_end']} at 23:59:59 UTC",
        "",
        "BETWEEN",
        f"  {diff['days']} day{'s' if diff['days'] != 1 else ''} ({diff['weeks']} weeks and {diff['week_rest']} days), {diff['weekdays']} weekdays and {diff['weekend_days']} weekend days",
        f"  Calendar: {diff['calendar']}",
        f"  Hours: {diff['hours']:,}   Minutes: {diff['minutes']:,}",
    ]
    if diff["reversed"]:
        lines.append("  (The end date is earlier than the start date.)")
    lines += [
        "",
        f"START {sign}{amount} {unit.lower() if unit != 'Business days' else 'business days'}",
        f"  {format_long(moved)}  ({to_iso(moved)})  -  ISO week {moved.isocalendar().week:02d}",
    ]
    return "\n".join(lines)


class DateLab(NebulaWindow):
    app_name, app_code = "Date lab", "\ue787"

    def __init__(self, _: str = ""):
        super().__init__("Date lab", (980, 740), (700, 560))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.quiet = True
        self.valid = False
        self.first = date.today()
        self.second = self.first + timedelta(days=30)
        self.moved = self.first
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Date lab", "h2"))
        top.addStretch(1)
        top.addWidget(label("Differences, date maths and timestamps", "dim"))
        room.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(label("Start", "dim"))
        self.start_entry = QLineEdit()
        self.start_entry.setAccessibleName("Start date")
        self.start_entry.setPlaceholderText("2026-12-26")
        self.start_entry.setMaximumWidth(150)
        self.start_entry.setMinimumHeight(38)
        self.start_entry.setStyleSheet("QLineEdit { font-family: Consolas, 'Courier New', monospace; font-size: 15px; }")
        row.addWidget(self.start_entry)
        row.addWidget(button("Today", self._start_today, "", "Put today's date in the start box"))
        row.addSpacing(8)
        row.addWidget(label("End", "dim"))
        self.end_entry = QLineEdit()
        self.end_entry.setAccessibleName("End date")
        self.end_entry.setPlaceholderText("2027-01-25")
        self.end_entry.setMaximumWidth(150)
        self.end_entry.setMinimumHeight(38)
        self.end_entry.setStyleSheet("QLineEdit { font-family: Consolas, 'Courier New', monospace; font-size: 15px; }")
        row.addWidget(self.end_entry)
        row.addWidget(button("Today", self._end_today, "", "Put today's date in the end box"))
        row.addWidget(button("Swap", self._swap, "", "Swap the start and end dates"))
        row.addStretch(1)
        room.addLayout(row)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        row2.addWidget(label("Move start by", "dim"))
        self.amount = QLineEdit()
        self.amount.setAccessibleName("Amount to add or subtract")
        self.amount.setPlaceholderText("30")
        self.amount.setMaximumWidth(90)
        self.amount.setMinimumHeight(38)
        self.amount.setStyleSheet("QLineEdit { font-family: Consolas, 'Courier New', monospace; font-size: 15px; }")
        row2.addWidget(self.amount)
        self.unit = Combo()
        self.unit.setAccessibleName("Date unit")
        for name in UNITS:
            self.unit.addItem(name)
        self.unit.setMinimumWidth(160)
        row2.addWidget(self.unit)
        row2.addWidget(button("Use as end", self._use_as_end, "main", "Put the moved date in the end box"))
        row2.addSpacing(10)
        self.said = label("", "dim", True)
        row2.addWidget(self.said, 1)
        room.addLayout(row2)

        self.result = QPlainTextEdit()
        self.result.setReadOnly(True)
        self.result.setStyleSheet(MONO)
        self.result.setAccessibleName("Date lab results")
        room.addWidget(self.result, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        foot.addWidget(button("Copy results", self._copy_results, "main", "Copy everything in the results box"))
        foot.addWidget(button("Copy dates", self._copy_dates, "", "Copy the start and end dates together"))
        foot.addWidget(button("Copy moved date", self._copy_moved, "", "Copy the moved date in ISO form"))
        foot.addStretch(1)
        room.addLayout(foot)
        self.body.addLayout(room, 1)

        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(120)
        self.wait.timeout.connect(self._update)
        self.start_entry.textChanged.connect(self._soon)
        self.end_entry.textChanged.connect(self._soon)
        self.amount.textChanged.connect(self._soon)
        self.unit.currentIndexChanged.connect(self._changed)
        first = str(saved.get("start") or to_iso(self.first))
        second = str(saved.get("end") or to_iso(self.second))
        amount = str(saved.get("amount") if saved.get("amount") is not None else "30")
        self.start_entry.setText(first[:MOST])
        self.end_entry.setText(second[:MOST])
        self.amount.setText(amount[:MOST])
        unit = str(saved.get("unit") or "Days")
        self.unit.setCurrentIndex(UNITS.index(unit) if unit in UNITS else 0)
        self.quiet = False
        self._update()

    def _changed(self, _: Any = None) -> None:
        self._soon()

    def _soon(self) -> None:
        self.wait.start()

    def _update(self) -> None:
        try:
            first = parse_date(self.start_entry.text())
            second = parse_date(self.end_entry.text())
        except ValueError as error:
            self.valid = False
            self.result.setPlainText(f"Check the dates: {error}")
            self.said.setStyleSheet("color: #ff8da1;")
            self.said.setText(str(error))
            return
        raw_amount = self.amount.text().strip() or "0"
        try:
            amount = int(raw_amount)
        except ValueError:
            self.valid = False
            self.result.setPlainText("Check the amount: type a whole number of days, weeks or months, like 30 or -7.")
            self.said.setStyleSheet("color: #ff8da1;")
            self.said.setText("The amount must be a whole number.")
            return
        unit = UNITS[self.unit.currentIndex()]
        try:
            self.moved = add_unit(first, amount, unit)
        except (ValueError, OverflowError) as error:
            self.valid = False
            self.result.setPlainText(f"That date is out of range: {error}")
            self.said.setStyleSheet("color: #ff8da1;")
            self.said.setText("That date is out of range.")
            return
        self.valid = True
        self.first, self.second = first, second
        self.result.setPlainText(report_text(first, second, amount, unit))
        self.said.setStyleSheet("")
        diff = difference(first, second)
        self.said.setText(f"{diff['days']} days apart. Nothing leaves this PC.")

    def _start_today(self) -> None:
        self.wait.stop()
        self.start_entry.setText(to_iso(date.today()))
        self._update()

    def _end_today(self) -> None:
        self.wait.stop()
        self.end_entry.setText(to_iso(date.today()))
        self._update()

    def _swap(self) -> None:
        self.wait.stop()
        first, second = self.start_entry.text(), self.end_entry.text()
        self.start_entry.setText(second)
        self.end_entry.setText(first)
        self._update()

    def _use_as_end(self) -> None:
        self.wait.stop()
        self._update()
        if self.valid:
            self.end_entry.setText(to_iso(self.moved))
            self._update()
            toast(self, f"End date is now {to_iso(self.moved)}.")

    def _copy_results(self) -> None:
        text = self.result.toPlainText()
        if not self.valid or not text:
            toast(self, "Fix the dates first.")
            return
        QApplication.clipboard().setText(text)
        toast(self, "Copied the date results.")

    def _copy_dates(self) -> None:
        if not self.valid:
            toast(self, "Fix the dates first.")
            return
        text = f"{to_iso(self.first)} to {to_iso(self.second)}"
        QApplication.clipboard().setText(text)
        toast(self, f"Copied {text}.")

    def _copy_moved(self) -> None:
        if not self.valid:
            toast(self, "Fix the dates first.")
            return
        text = to_iso(self.moved)
        QApplication.clipboard().setText(text)
        toast(self, f"Copied {text}.")

    def _save(self) -> None:
        if self.quiet:
            return
        write_json(
            art(DATA),
            {
                "start": self.start_entry.text()[:MOST],
                "end": self.end_entry.text()[:MOST],
                "amount": self.amount.text()[:MOST],
                "unit": UNITS[self.unit.currentIndex()],
            },
        )

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._save()
        super().closeEvent(a0)
