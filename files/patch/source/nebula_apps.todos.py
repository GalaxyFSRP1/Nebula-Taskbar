"""What you still have to do. The same list as on the bar and on the desktop card."""

import os
import re
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from PyQt6.QtCore import QLocale, Qt, QTimer
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QMenu, QScrollArea, QVBoxLayout, QWidget

from nebula_apps.look import SOFT, Ask, NebulaWindow, button, config_dir, label, look, mark, read_json, style, toast, write_json

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
VIEWS = {"all": "Everything", "today": "Today", "star": "Important", "done": "Done"}


def path() -> str:
    return os.path.join(config_dir(), "todo.json")


def read() -> list[dict[str, Any]]:
    found = read_json(path(), [])
    return [t for t in found if isinstance(t, dict) and t.get("title")] if isinstance(found, list) else []


def change(work: Callable[[list[dict[str, Any]]], None]) -> None:
    """Reads the list again first, because the bar or the card may have changed it."""
    tasks = read()
    work(tasks)
    renew(tasks)
    write_json(path(), tasks)


# ------------------------------------------------ what comes again

UNITS = {"day": "day", "week": "week", "month": "month", "year": "year", "workday": "day from Monday to Friday"}


def repeat_of(text: str) -> tuple[str, dict[str, Any] | None, str]:
    """"Water the plants every friday" becomes what to do, how often, and the first day. An empty day means it says nothing about that."""
    plain = text.strip()
    star = "!" if plain.endswith("!") else ""
    found = re.search(r"\s(?:every (?:(\d{1,2}|other|second) )?(day|week|month|year|weekday|workday|" + "|".join(DAYS) + r")s?|(daily|weekly|monthly|yearly))$", plain.rstrip("! "), re.I)
    if not found or not plain[: found.start()].strip():
        return text, None, ""
    word = (found[2] or {"daily": "day", "weekly": "week", "monthly": "month", "yearly": "year"}[found[3].lower()]).lower()
    count = max(1, int(found[1])) if (found[1] or "").isdigit() else 2 if found[1] else 1
    today, first = date.today(), date.today()
    if word in DAYS:
        first, word = today + timedelta((DAYS.index(word) - today.weekday()) % 7), "week"
    elif word in ("weekday", "workday"):
        first, word, count = today + timedelta(7 - today.weekday() if today.weekday() > 4 else 0), "workday", 1
    return plain[: found.start()].strip() + star, {"n": count, "unit": word, "on": first.day}, first.isoformat()


def repeat_words(every: Any) -> str:
    if not isinstance(every, dict) or every.get("unit") not in UNITS:
        return ""
    unit, count = every["unit"], int(every.get("n") or 1)
    return "Monday to Friday" if unit == "workday" else f"Every {unit}" if count == 1 else f"Every {count} {unit}s"


def next_day(due: str, every: dict[str, Any], today: date | None = None) -> str:
    """The next time after today, in the same step. Being late once doesn't move it."""
    today = today or date.today()
    try:
        first = date.fromisoformat(due)
    except ValueError:
        first = today
    unit, count = every.get("unit"), max(1, int(every.get("n") or 1))
    then, step = first, 0
    while then <= max(today, first):
        step += 1
        if unit in ("month", "year"):
            number = first.year * 12 + first.month - 1 + step * count * (12 if unit == "year" else 1)
            year, month = number // 12, number % 12 + 1
            last = (date(year + month // 12, month % 12 + 1, 1) - timedelta(1)).day
            then = date(year, month, min(last, int(every.get("on") or first.day)))  # the 31st is the last day in a short month
        else:
            then = first + timedelta(step * count * (7 if unit == "week" else 1))
            if unit == "workday" and then.weekday() > 4:
                continue
        if step > 40000:
            break
    if unit == "workday":
        while then.weekday() > 4:
            then += timedelta(1)
    return then.isoformat()


def renew(tasks: list[dict[str, Any]]) -> bool:
    """What is done and comes again gets a new line with the next day. Not done after all takes that line away again."""
    changed = False
    for task in list(tasks):
        if task.get("completed") and repeat_words(task.get("every")):
            key = max(int(time.time() * 1000), max((t["id"] for t in tasks if isinstance(t.get("id"), int)), default=0)) + 1
            tasks.insert(0, {**task, "id": key, "completed": False, "due": next_day(str(task.get("due") or ""), task["every"]), "created_at": datetime.now().isoformat()})
            task["again"], task["next"] = task.pop("every"), key
            changed = True
        elif not task.get("completed") and task.get("next"):
            tasks[:] = [t for t in tasks if t.get("id") != task["next"] or t.get("completed")]
            task["every"] = task.pop("again", None)
            del task["next"]
            changed = True
    return changed


def sweep() -> None:
    """For what was ticked off on the bar of Windows, which knows nothing about that."""
    tasks = read()
    if renew(tasks):
        write_json(path(), tasks)


def understand(text: str, today: date | None = None) -> tuple[str, str, bool]:
    """"Call Sam tomorrow !" becomes what to do, the day, and whether it is important."""
    today = today or date.today()
    text, _, first = repeat_of(text)
    text = text.strip()
    star = text.endswith("!")
    text = text.rstrip("! ")
    due = None
    if found := re.search(r"(?:^|\s)(?:on |by |next )?(today|tomorrow|" + "|".join(DAYS) + r")$", text, re.I):
        word = found[1].lower()
        due = today if word == "today" else today + timedelta(1) if word == "tomorrow" else today + timedelta((DAYS.index(word) - today.weekday() - 1) % 7 + 1)
    elif found := re.search(r"\s(?:in )(\d{1,3}) (day|week)s?$", text, re.I):
        due = today + timedelta(int(found[1]) * (7 if found[2].lower() == "week" else 1))
    if found and due and text[: found.start()].strip():
        text = text[: found.start()].strip()
    else:
        due = None  # "Buy the friday" alone is only a name
    if first and not due:
        due = date.fromisoformat(first)
    return text, due.isoformat() if due else "", star


def add(text: str) -> bool:
    title, due, star = understand(text)
    if not title:
        return False
    every = repeat_of(text)[1]

    def work(tasks: list[dict[str, Any]]) -> None:
        # The way the to-do list on the bar writes them. It keeps what it doesn't know, like the day
        tasks.insert(0, {"id": max(int(time.time() * 1000), max((t["id"] for t in tasks if isinstance(t.get("id"), int)), default=0) + 1), "title": title[:100], "description": "", "category": "default", "created_at": datetime.now().isoformat(), "completed": False, "order": max((int(t.get("order") or 0) for t in tasks), default=-1) + 1, "due": due, "star": star, **({"every": every} if every else {})})

    change(work)
    return True


def set_one(key: Any, **new: Any) -> None:
    def work(tasks: list[dict[str, Any]]) -> None:
        for task in tasks:
            if task.get("id") == key:
                task.update(new)

    change(work)


def day_words(due: str) -> tuple[str, bool]:
    """How people say it, and whether it is late."""
    try:
        far = (date.fromisoformat(due) - date.today()).days
    except (ValueError, TypeError):
        return "", False
    if far < 0:
        return "Yesterday" if far == -1 else f"{-far} days late", True
    if far < 7:
        return "Today" if not far else "Tomorrow" if far == 1 else QLocale.system().dayName(date.fromisoformat(due).isoweekday()).capitalize(), False
    then = date.fromisoformat(due)
    return f"{then.day} {QLocale.system().monthName(then.month, QLocale.FormatType.ShortFormat)}", False


def order(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Important first, then what is due first, then the newest."""
    return sorted(tasks, key=lambda t: (bool(t.get("completed")), not t.get("star"), str(t.get("due") or "9999"), -int(t.get("order") or 0)))


class Todos(NebulaWindow):
    app_name, app_code = "To-do", "\ue9d5"

    def __init__(self, rest: str = ""):
        super().__init__("To-do", (720, 680), (520, 400))
        self.view, self.stamp = "all", None
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 8, 12)
        room.setSpacing(9)
        top = QHBoxLayout()
        self.line = QLineEdit()
        self.line.setPlaceholderText("Add something. Try: call Sam tomorrow !   or   water the plants every friday")
        self.line.setStyleSheet("font-size: 16px; padding: 9px 12px;")
        self.line.setMaxLength(140)
        self.line.returnPressed.connect(self._add)
        top.addWidget(self.line, 1)
        top.addWidget(button("Add", self._add, "main"))
        room.addLayout(top)
        views = QHBoxLayout()
        views.setSpacing(3)
        self.views = {}
        for key, name in VIEWS.items():
            self.views[key] = button(name, lambda key=key: self.show_view(key), "nav")
            views.addWidget(self.views[key])
        views.addStretch(1)
        self.said = label("", "dim")
        views.addWidget(self.said)
        room.addLayout(views)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 8, 0)
        self.list.setSpacing(6)
        area.setWidget(holder)
        room.addWidget(area, 1)
        foot = QHBoxLayout()
        foot.addWidget(label("Right-click one for its day, a note, a reminder, or to make it come again", "dim"), 1)
        self.clean = button("Throw away what is done", self._clean)
        foot.addWidget(self.clean)
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self.beat = QTimer(self)
        self.beat.setInterval(1500)
        self.beat.timeout.connect(self._look)
        self.beat.start()
        self.show_view(rest if rest in VIEWS else "all")
        self.line.setFocus()

    def go(self, rest: str) -> None:
        self.show_view(rest if rest in VIEWS else "all")

    def _now(self) -> Any:
        try:
            facts = os.stat(path())
            return facts.st_mtime_ns, facts.st_size
        except OSError:
            return None

    def _look(self) -> None:
        if self._now() != self.stamp:
            self.show_view(self.view)

    def show_view(self, view: str) -> None:
        self.view, self.stamp = view, self._now()
        for key, part in self.views.items():
            mark(part, key == view)
        tasks, today = order(read()), date.today().isoformat()
        left = [t for t in tasks if not t.get("completed")]
        done = [t for t in tasks if t.get("completed")]
        shown = {"all": left, "today": [t for t in left if t.get("due") and t["due"] <= today], "star": [t for t in left if t.get("star")], "done": done}[view]
        while item := self.list.takeAt(0):
            if widget := item.widget():
                widget.hide()
                widget.deleteLater()
        for task in shown[:200]:
            self.list.addWidget(self._row(task))
        if not shown:
            self.list.addWidget(label({"all": "Nothing left to do. Nice.", "today": "Nothing for today.", "star": "Nothing important. A ! at the end makes it important.", "done": "Nothing is done yet."}[view], "dim"))
        self.list.addStretch(1)
        self.said.setText(f"{len(left)} to do, {len(done)} done")
        self.clean.setVisible(bool(done))

    def _row(self, task: dict[str, Any]) -> QFrame:
        row = QFrame()
        row.setObjectName("tile")
        inside = QHBoxLayout(row)
        inside.setContentsMargins(10, 7, 10, 7)
        inside.setSpacing(10)
        done = bool(task.get("completed"))
        tick = button("\ue73e" if done else "", lambda: self._tick(task), "tool", "Not done yet" if done else "Done")
        tick.setFixedSize(26, 26)
        tick.setStyleSheet(f"border: 2px solid {look.colors[0]}; border-radius: 13px; padding: 0; font-size: 12px;" + (f" background: {look.colors[0]}; color: #ffffff;" if done else ""))
        inside.addWidget(tick)
        words = QVBoxLayout()
        words.setSpacing(0)
        name = label("", "title", True)
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setText(str(task["title"]))
        name.setStyleSheet("font-size: 15px; font-weight: 600;" + (f" color: {SOFT}; text-decoration: line-through;" if done else ""))
        words.addWidget(name)
        if task.get("description"):
            more = label("", "dim", True)
            more.setTextFormat(Qt.TextFormat.PlainText)
            more.setText(str(task["description"]))
            words.addWidget(more)
        inside.addLayout(words, 1)
        day, late = day_words(str(task.get("due") or ""))
        if day and not done:
            due = label(day, "dim")
            due.setStyleSheet(f"color: {'#ff7a8a' if late else look.colors[0]}; font-weight: 700;")
            inside.addWidget(due)
        if (often := repeat_words(task.get("every"))) and not done:
            again = label("\ue72c", "dim")
            again.setToolTip(often)
            inside.addWidget(again)
        if not done:
            star = button("\ue734", lambda: self._set(task, star=not task.get("star")), "tool", "Important")
            star.setStyleSheet(f"color: {'#ffd05a' if task.get('star') else 'rgba(255, 255, 255, 60)'}; font-size: 16px;")
            inside.addWidget(star)
        row.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        row.customContextMenuRequested.connect(lambda _: self._menu(task))
        return row

    def _set(self, task: dict[str, Any], **new: Any) -> None:
        set_one(task.get("id"), **new)
        self.show_view(self.view)

    def _often(self, task: dict[str, Any], unit: str) -> None:
        due = str(task.get("due") or date.today().isoformat())
        self._set(task, due=due, every={"n": 1, "unit": unit, "on": date.fromisoformat(due).day})

    def _tick(self, task: dict[str, Any]) -> None:
        self._set(task, completed=not task.get("completed"))

    def _add(self) -> None:
        if add(self.line.text()):
            self.line.clear()
            self.show_view("all" if self.view == "done" else self.view)
            if self.view != "all" and self.list.count() < 3:
                self.show_view("all")

    def _menu(self, task: dict[str, Any]) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(style())
        today = date.today()
        for name, days in (("Today", 0), ("Tomorrow", 1), ("In a week", 7)):
            menu.addAction(name, lambda days=days: self._set(task, due=(today + timedelta(days)).isoformat()))
        if task.get("due"):
            menu.addAction("No day", lambda: self._set(task, due=""))
        if not task.get("completed"):
            often = menu.addMenu("Comes again" + (f":  {repeat_words(task['every']).lower()}" if repeat_words(task.get("every")) else ""))
            for unit in ("day", "workday", "week", "month", "year"):
                often.addAction(repeat_words({"n": 1, "unit": unit}), lambda unit=unit: self._often(task, unit))
            if repeat_words(task.get("every")):
                often.addAction("Not again", lambda: self._set(task, every=None))
        menu.addSeparator()
        menu.addAction("Remind me in an hour", lambda: self._remind(task, time.time() + 3600))
        morning = datetime.combine(today + timedelta(1), datetime.min.time()).replace(hour=9)
        menu.addAction("Remind me tomorrow at 9", lambda: self._remind(task, morning.timestamp()))
        menu.addSeparator()
        menu.addAction("Change the words...", lambda: Ask(self, "Change it", "", [("Save", lambda text: text.strip() and self._set(task, title=text.strip()[:100])), ("Cancel", None)], str(task["title"])))
        menu.addAction("Add a note...", lambda: Ask(self, "A note for it", str(task["title"]), [("Save", lambda text: self._set(task, description=text.strip()[:500])), ("Cancel", None)], str(task.get("description") or "")))
        menu.addAction("Remove it", lambda: self._drop(lambda t: t.get("id") == task.get("id")))
        menu.exec(self.cursor().pos())

    def _remind(self, task: dict[str, Any], moment: float) -> None:
        from nebula_apps import extras

        extras.add_reminder(moment, str(task["title"]))
        toast(self, "I will remind you")

    def _clean(self) -> None:
        self._drop(lambda t: bool(t.get("completed")))

    def _drop(self, which: Callable[[dict[str, Any]], bool]) -> None:
        def work(tasks: list[dict[str, Any]]) -> None:
            tasks[:] = [t for t in tasks if not which(t)]

        change(work)
        self.show_view(self.view)
