"""Cron lab: read a five-field cron schedule, explain it in plain words and show when it runs next."""

from datetime import date, datetime, time, timedelta
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QPlainTextEdit, QVBoxLayout

from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "cronlab.json"
FIELD_NAMES = ("minute", "hour", "day of month", "month", "day of week")
FIELD_RANGES = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
WEEKDAYS = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
MONTH_NAMES = {name[:3].lower(): index + 1 for index, name in enumerate(MONTHS)}
DOW_NAMES = {name[:3].lower(): index for index, name in enumerate(WEEKDAYS)}
ALIASES = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}
PRESETS: tuple[tuple[str, str], ...] = (
    ("Every 5 minutes", "*/5 * * * *"),
    ("Every hour, on the hour", "0 * * * *"),
    ("Weekdays at 09:00", "0 9 * * 1-5"),
    ("Monday at 08:30", "30 8 * * 1"),
    ("First day of every month", "0 0 1 * *"),
    ("Every 15 minutes, 9 to 5", "*/15 9-17 * * 1-5"),
    ("Every Sunday at noon", "0 12 * * 0"),
    ("New Year's Day", "0 0 1 1 *"),
)


def _name_map(index: int) -> dict[str, int]:
    if index == 3:
        return MONTH_NAMES
    if index == 4:
        return DOW_NAMES
    return {}


def _atom(token: str, index: int) -> int:
    low, high = FIELD_RANGES[index]
    names = _name_map(index)
    clean = token.strip().lower()
    if names and clean in names:
        return names[clean]
    if not clean.isdigit():
        raise ValueError(f"'{token}' is not a number for {FIELD_NAMES[index]}.")
    value = int(clean)
    if value < low or value > high:
        raise ValueError(f"{value} is outside {low} to {high} for {FIELD_NAMES[index]}.")
    return value


def _field(text: str, index: int) -> tuple[set[int], bool]:
    raw = text.strip()
    low, high = FIELD_RANGES[index]
    if raw == "*":
        values = set(range(low, high + 1))
        if index == 4:
            values = {0 if value == 7 else value for value in values}
        return values, True
    if raw == "?":
        if index not in (2, 4):
            raise ValueError(f"? is only for {FIELD_NAMES[2]} and {FIELD_NAMES[4]}.")
        values = set(range(low, high + 1))
        if index == 4:
            values = {0 if value == 7 else value for value in values}
        return values, True
    values: set[int] = set()
    for piece in raw.split(","):
        piece = piece.strip()
        if not piece:
            raise ValueError(f"The {FIELD_NAMES[index]} field has an empty part.")
        step = 1
        had_step = "/" in piece
        if had_step:
            base, _, step_text = piece.partition("/")
            if not step_text.isdigit() or int(step_text) <= 0:
                raise ValueError(f"The step in '{piece}' must be a number above 0.")
            step = int(step_text)
            piece = base.strip()
            if not piece:
                raise ValueError(f"The step in '{piece}/{step_text}' needs a value before the slash.")
        if piece == "*":
            start, end = low, high
        elif "-" in piece:
            left, _, right = piece.partition("-")
            if "-" in right:
                raise ValueError(f"'{piece}' has too many dashes.")
            start, end = _atom(left, index), _atom(right, index)
        else:
            start = _atom(piece, index)
            end = high if had_step else start
        if start > end:
            raise ValueError(f"The range {start}-{end} in {FIELD_NAMES[index]} goes backwards.")
        values.update(range(start, end + 1, step))
    if index == 4:
        values = {0 if value == 7 else value for value in values}
    return values, False


def parse_cron(expression: str) -> dict[str, Any]:
    """A five-field cron schedule as sets of allowed values. Raises ValueError with a readable reason."""
    text = (expression or "").strip()
    if not text:
        raise ValueError("Type a cron expression, like */5 * * * *.")
    lower = text.lower()
    if lower in ALIASES:
        text = ALIASES[lower]
    elif lower == "@reboot":
        raise ValueError("@reboot runs when the computer starts, not at a time.")
    elif lower.startswith("@"):
        raise ValueError(f"Unknown shortcut {text}. Try @hourly, @daily, @weekly, @monthly or @yearly.")
    parts = text.split()
    if len(parts) != 5:
        raise ValueError(f"A cron schedule has 5 fields (minute, hour, day of month, month, day of week); this one has {len(parts)}.")
    parsed: dict[str, Any] = {"expression": text}
    for index, part in enumerate(parts):
        try:
            values, star = _field(part, index)
        except ValueError as error:
            raise ValueError(f"{FIELD_NAMES[index].capitalize()}: {error}") from None
        key = ("minute", "hour", "dom", "month", "dow")[index]
        parsed[key] = values
        parsed[key + "_star"] = star
    return parsed


def _join(parts: list[str]) -> str:
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return parts[0] + " and " + parts[1]
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _runs(values: set[int]) -> list[tuple[int, int]]:
    runs: list[tuple[int, int]] = []
    for value in sorted(values):
        if runs and value == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], value)
        else:
            runs.append((value, value))
    return runs


def _ordinal(value: int) -> str:
    if 10 <= value % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
    return f"{value}{suffix}"


def _describe_months(values: set[int]) -> str:
    pieces: list[str] = []
    for start, end in _runs(values):
        if end - start >= 2:
            pieces.append(f"{MONTHS[start - 1]} to {MONTHS[end - 1]}")
        else:
            pieces.extend(MONTHS[value - 1] for value in range(start, end + 1))
    return _join(pieces)


def _describe_weekdays(values: set[int]) -> str:
    if values == {1, 2, 3, 4, 5}:
        return "weekdays"
    if values == {0, 6}:
        return "weekends"
    pieces: list[str] = []
    for start, end in _runs(values):
        if end - start >= 2:
            pieces.append(f"{WEEKDAYS[start]} to {WEEKDAYS[end]}")
        else:
            pieces.extend(WEEKDAYS[value] for value in range(start, end + 1))
    return _join(pieces)


def _describe_days(values: set[int]) -> str:
    pieces: list[str] = []
    for start, end in _runs(values):
        if end - start >= 3:
            pieces.append(f"{_ordinal(start)} to {_ordinal(end)}")
        else:
            pieces.extend(_ordinal(value) for value in range(start, end + 1))
    return _join(pieces)


def _hours_text(hours: list[int]) -> str:
    pieces: list[str] = []
    for start, end in _runs(set(hours)):
        if end - start >= 2:
            pieces.append(f"{start:02d}:00 to {end:02d}:00")
        else:
            pieces.extend(f"{value:02d}:00" for value in range(start, end + 1))
    if len(pieces) > 6:
        return f"{len(hours)} hours"
    return _join(pieces)


def _hours_when(hours: list[int]) -> str:
    runs = _runs(set(hours))
    if len(runs) == 1 and runs[0][1] - runs[0][0] >= 1:
        return f"from {runs[0][0]:02d}:00 to {runs[0][1]:02d}:00"
    return "during " + _hours_text(hours)


def _is_step(values: list[int]) -> int:
    if len(values) < 2:
        return 0
    step = values[1] - values[0]
    if step > 0 and 60 % step == 0 and values == list(range(0, 60, step)):
        return step
    return 0


def describe_cron(expression: str) -> str:
    """The schedule in plain English, for example 'Every 15 minutes, from 09:00 to 17:00 on weekdays'."""
    parsed = parse_cron(expression)
    minutes = sorted(parsed["minute"])
    hours = sorted(parsed["hour"])
    all_minutes = len(minutes) == 60
    all_hours = len(hours) == 24
    if all_minutes:
        time_text = "Every minute" if all_hours else "Every minute during " + _hours_text(hours)
    elif len(minutes) == 1:
        minute = minutes[0]
        if all_hours:
            time_text = "Every hour, on the hour" if minute == 0 else f"Every hour at minute {minute}"
        elif len(hours) == 1:
            time_text = f"At {hours[0]:02d}:{minute:02d}"
        elif minute == 0 and len(hours) >= 2 and _runs(set(hours)) == [(hours[0], hours[-1])]:
            time_text = f"Every hour from {hours[0]:02d}:00 to {hours[-1]:02d}:00"
        elif len(hours) <= 8:
            time_text = "At " + _join([f"{hour:02d}:{minute:02d}" for hour in hours])
        else:
            time_text = f"At minute {minute} past {_hours_text(hours)}"
    else:
        step = _is_step(minutes)
        if step:
            time_text = f"Every {step} minutes" if all_hours else f"Every {step} minutes, {_hours_when(hours)}"
        elif len(minutes) * len(hours) <= 8:
            time_text = "At " + _join([f"{hour:02d}:{minute:02d}" for hour in hours for minute in minutes])
        elif all_hours:
            time_text = "At minutes " + _join([str(minute) for minute in minutes]) + " past every hour"
        else:
            time_text = "At minutes " + _join([str(minute) for minute in minutes]) + " past " + _hours_text(hours)
    dom_star, dow_star = parsed["dom_star"], parsed["dow_star"]
    if not dom_star and not dow_star:
        date_text = f"on the {_describe_days(parsed['dom'])} of the month or on {_describe_weekdays(parsed['dow'])}"
    elif not dom_star:
        date_text = f"on the {_describe_days(parsed['dom'])} of the month"
    elif not dow_star:
        date_text = "on " + _describe_weekdays(parsed["dow"])
    else:
        date_text = ""
    month_text = "" if parsed["month_star"] else "in " + _describe_months(parsed["month"])
    text = time_text
    if date_text:
        text += " " + date_text
    if month_text:
        text += " " + month_text
    return text


def _day_matches(parsed: dict[str, Any], day: date) -> bool:
    dom = day.day in parsed["dom"]
    dow = ((day.weekday() + 1) % 7) in parsed["dow"]
    if parsed["dom_star"] and parsed["dow_star"]:
        return True
    if not parsed["dom_star"] and not parsed["dow_star"]:
        return dom or dow
    if not parsed["dom_star"]:
        return dom
    return dow


def next_runs(expression: str, after: datetime | None = None, count: int = 5) -> list[datetime]:
    """The next runs after 'after' (or now), minute by minute. Looks up to 12 years ahead."""
    parsed = parse_cron(expression)
    start = (after or datetime.now()).replace(second=0, microsecond=0) + timedelta(minutes=1)
    want = max(1, min(20, count))
    hours = sorted(parsed["hour"])
    minutes = sorted(parsed["minute"])
    found: list[datetime] = []
    day = start.date()
    limit = day + timedelta(days=366 * 12)
    while day <= limit and len(found) < want:
        if day.month in parsed["month"] and _day_matches(parsed, day):
            for hour in hours:
                for minute in minutes:
                    moment = datetime.combine(day, time(hour, minute))
                    if moment < start:
                        continue
                    found.append(moment)
                    if len(found) >= want:
                        break
                if len(found) >= want:
                    break
        day += timedelta(days=1)
    return found


def when_text(moment: datetime, now: datetime | None = None) -> str:
    """A run time with a friendly day: Today, Tomorrow, a weekday or a full date."""
    today = (now or datetime.now()).date()
    days = (moment.date() - today).days
    clock = moment.strftime("%H:%M")
    if days == 0:
        return f"Today, {clock}"
    if days == 1:
        return f"Tomorrow, {clock}"
    if 1 < days < 7:
        return f"{moment.strftime('%A')}, {clock}"
    return moment.strftime("%a %d %b %Y, %H:%M")


def format_runs(runs: list[datetime], now: datetime | None = None) -> str:
    return "\n".join(when_text(moment, now) for moment in runs)


class CronLab(NebulaWindow):
    app_name, app_code = "Cron lab", "\ue823"

    def __init__(self, _: str = ""):
        super().__init__("Cron lab", (820, 570), (600, 430))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.quiet = True
        self.runs: list[datetime] = []
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(9)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Cron lab", "h2"))
        top.addStretch(1)
        top.addWidget(label("Examples", "dim"))
        self.presets = Combo()
        self.presets.setAccessibleName("Cron examples")
        self.presets.addItem("Choose one...")
        for name, _ in PRESETS:
            self.presets.addItem(name)
        self.presets.setMinimumWidth(190)
        self.presets.currentIndexChanged.connect(self._preset)
        top.addWidget(self.presets)
        room.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(label("Schedule", "dim"))
        self.pattern = QLineEdit()
        self.pattern.setPlaceholderText("*/5 * * * *")
        self.pattern.setAccessibleName("Cron expression")
        self.pattern.setClearButtonEnabled(True)
        self.pattern.setMinimumHeight(38)
        self.pattern.textChanged.connect(self._show)
        self.pattern.editingFinished.connect(self._save)
        row.addWidget(self.pattern, 1)
        room.addLayout(row)

        self.fields = label("minute   hour   day of month   month   day of week", "dim")
        self.fields.setContentsMargins(2, 0, 0, 0)
        room.addWidget(self.fields)

        self.desc = label("", "h2", True)
        self.desc.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        room.addWidget(self.desc)

        room.addWidget(label("Next runs", "dim"))
        self.next = QPlainTextEdit()
        self.next.setReadOnly(True)
        self.next.setPlaceholderText("The next run times appear here.")
        self.next.setMinimumHeight(140)
        self.next.setStyleSheet("QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 13px; }")
        room.addWidget(self.next, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.said = label("Type a schedule like */5 * * * * or 0 9 * * 1-5.", "dim", True)
        foot.addWidget(self.said, 1)
        foot.addWidget(button("Copy expression", self._copy_expression, "", "Copy the cron expression"))
        foot.addWidget(button("Copy next runs", self._copy_runs, "main", "Copy the next run times"))
        room.addLayout(foot)
        self.body.addLayout(room, 1)

        self.pattern.setText(str(saved.get("expression") or "*/5 * * * *"))
        self.quiet = False
        self._show()

    def _preset(self, index: int) -> None:
        if index <= 0 or index > len(PRESETS):
            return
        _, expression = PRESETS[index - 1]
        self.pattern.setText(expression)
        self.presets.blockSignals(True)
        self.presets.setCurrentIndex(0)
        self.presets.blockSignals(False)
        self.pattern.setFocus()

    def _show(self) -> None:
        expression = self.pattern.text()
        self.runs = []
        try:
            description = describe_cron(expression)
            now = datetime.now()
            runs = next_runs(expression, now, 5)
        except ValueError as error:
            self.desc.setText("Check the schedule")
            self.next.setPlainText("")
            self.said.setText(str(error))
            self.said.setStyleSheet("color: #ff8da1;")
            return
        self.desc.setText(description)
        self.runs = runs
        self.next.setPlainText(format_runs(runs, now) if runs else "No run in the next 12 years.")
        self.said.setStyleSheet("")
        if not runs:
            self.said.setText("This schedule never runs on a real calendar date.")
        else:
            self.said.setText("The next five runs are listed above. Nothing leaves this PC.")

    def _copy_expression(self) -> None:
        expression = self.pattern.text().strip()
        if not expression:
            toast(self, "The schedule is empty.")
            return
        QApplication.clipboard().setText(expression)
        toast(self, "Copied the cron expression.")

    def _copy_runs(self) -> None:
        if not self.runs:
            toast(self, "There are no runs to copy yet.")
            return
        QApplication.clipboard().setText(format_runs(self.runs))
        toast(self, f"Copied {len(self.runs)} run times.")

    def _save(self) -> None:
        if self.quiet:
            return
        write_json(art(DATA), {"expression": self.pattern.text().strip()})

    def closeEvent(self, a0: Any) -> None:
        self._save()
        super().closeEvent(a0)
