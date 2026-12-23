"""The bigger popups of the bar: lists, weather, calendar, the control center and the state of the computer."""

import os
import time
from datetime import datetime
from typing import Any

import psutil
from PyQt6.QtCore import QDate, QLocale, QRectF, QSize, QTimer, Qt
from PyQt6.QtGui import QColor, QImageReader, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import QApplication, QGridLayout, QLineEdit, QPlainTextEdit, QPushButton, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import TEXT, Combo, button, config_dir, label, look, mark, read_json, write_json
from nebula_bar import net, power
from nebula_bar.facts import amount, facts, speed
from nebula_bar.focus import focus
from nebula_bar.players import players
from nebula_bar.popups import Graph, Popup, card, empty, line, quietly, scroll, short, slider, tool, Pages
from nebula_bar.small import Player, in_thread, row_button
from nebula_bar.sound import sound
from nebula_bar.weather import weather


def _date(text: str) -> str:
    try:
        return datetime.fromisoformat(text).strftime("%b %d, %H:%M")
    except ValueError:
        return ""


# ------------------------------------------------ lists


class Todo(Popup):
    wide, tall = 380, 460
    title = "To do"
    sky = "panel-tall.png"
    KINDS = (("default", "General"), ("today", "Today"), ("soon", "Soon"), ("important", "Important"), ("urgent", "Urgent"))

    def build(self) -> None:
        self.count = label("", "dim")
        self.done = tool("\ue73e", self._flip, "Show what is done")
        self.head("To do", self.count, self.done)
        self.text = QLineEdit()
        self.text.setPlaceholderText("Add something")
        self.text.setMaxLength(100)
        self.text.returnPressed.connect(self._add)
        self.kind = Combo()
        for key, name in self.KINDS:
            self.kind.addItem(name, key)
        self.page.addLayout(line(self.text, self.kind))
        inside = QWidget()
        self.list = QVBoxLayout(inside)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.setSpacing(4)
        self.page.addWidget(scroll(inside), 1)
        self.old = False
        self.file = os.path.join(config_dir(), "todo.json")
        self.fill()
        self.text.setFocus()

    def _all(self) -> list[dict[str, Any]]:
        return [t for t in read_json(self.file, []) if isinstance(t, dict) and t.get("title")]

    def _save(self, tasks: list[dict[str, Any]]) -> None:
        write_json(self.file, tasks)
        self.fill()

    def _flip(self) -> None:
        self.old = not self.old
        mark(self.done, self.old)
        self.fill()

    def _add(self) -> None:
        if title := self.text.text().strip():
            tasks = self._all()
            tasks.insert(0, {"id": int(time.time() * 1000), "title": title, "description": "", "category": self.kind.currentData(), "created_at": datetime.now().isoformat(), "completed": False, "order": max((int(t.get("order") or 0) for t in tasks), default=-1) + 1})
            self.text.clear()
            self._save(tasks)

    def _change(self, one: Any, drop: bool = False) -> None:
        tasks = self._all()
        for task in list(tasks):
            if task.get("id") == one:
                if drop:
                    tasks.remove(task)
                else:
                    task["completed"] = not task.get("completed")
        self._save(tasks)

    def fill(self) -> None:
        empty(self.list)
        tasks = self._all()
        left = [t for t in tasks if not t.get("completed")]
        self.count.setText(f"{len(left)} left" if left else "All done")
        shown = sorted((t for t in tasks if bool(t.get("completed")) == self.old), key=lambda t: -int(t.get("order") or 0))
        names = dict(self.KINDS)
        for task in shown[:80]:
            sign = tool("\ue73e" if self.old else "\ue739", lambda one=task.get("id"): self._change(one), "Not done after all" if self.old else "Done")
            title = label(task["title"], "", True)
            what = names.get(task.get("category", "default"), "")
            row = line(sign, title, None, space=6)
            if what and what != "General":
                row.addWidget(label(what, "warn" if task.get("category") in ("important", "urgent") else "line2"))
            row.addWidget(button("\ue8bb", lambda one=task.get("id"): self._change(one, True), "cross", "Delete"))
            row.setStretch(1, 1)
            self.list.addWidget(card(row))
        if not shown:
            words = label("Nothing done yet" if self.old else "Nothing to do", "dim")
            words.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.list.addSpacing(70)
            self.list.addWidget(words)
        self.list.addStretch(1)


class Notes(Popup):
    wide, tall = 380, 480
    title = "Notes"
    sky = "panel-tall.png"

    def build(self) -> None:
        self.head("Notes")
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("Write something. Ctrl+Enter keeps it.")
        self.text.setFixedHeight(92)
        self.page.addWidget(self.text)
        self.go = button("Keep it", self._keep, "main")
        self.stop = button("Cancel", self._cancel)
        self.stop.hide()
        self.page.addLayout(line(self.go, self.stop, None))
        inside = QWidget()
        self.list = QVBoxLayout(inside)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.setSpacing(6)
        self.page.addWidget(scroll(inside), 1)
        self.file = os.path.join(config_dir(), "notes.json")
        self.now: dict[str, Any] | None = None
        self.fill()
        self.text.setFocus()

    def _all(self) -> list[dict[str, Any]]:
        return [n for n in read_json(self.file, []) if isinstance(n, dict) and n.get("title")]

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._keep()
        else:
            super().keyPressEvent(a0)

    def _keep(self) -> None:
        text = self.text.toPlainText().strip()
        if text:
            notes = self._all()
            new = {"title": text, "html": "", "timestamp": datetime.now().isoformat()}
            if self.now in notes:
                notes[notes.index(self.now)] = new
            else:
                notes.insert(0, new)
            write_json(self.file, notes)
        self._cancel()
        self.fill()

    def _cancel(self) -> None:
        self.now = None
        self.text.clear()
        self.stop.hide()
        self.go.setText("Keep it")

    def _edit(self, note: dict[str, Any]) -> None:
        self.now = note
        self.text.setPlainText(note["title"])
        self.text.setFocus()
        self.stop.show()
        self.go.setText("Save")

    def _drop(self, note: dict[str, Any]) -> None:
        write_json(self.file, [n for n in self._all() if n != note])
        self.fill()

    def gone(self) -> None:
        if self.text.toPlainText().strip():  # closed by accident: nothing is lost
            self._keep()

    def fill(self) -> None:
        empty(self.list)
        for note in self._all():
            words = note["title"]
            top = line(label(_date(str(note.get("timestamp", ""))), "line2"), None, tool("\ue8c8", lambda t=words: QApplication.clipboard().setText(t), "Copy"), tool("\ue70f", lambda n=note: self._edit(n), "Change"), button("\ue8bb", lambda n=note: self._drop(n), "cross", "Delete"), space=2)  # type: ignore[union-attr]
            self.list.addWidget(card(label(words[:300] + ("..." if len(words) > 300 else ""), "", True), top, space=2))
        self.list.addStretch(1)


class Focus(Popup):
    wide = 280
    title = "Focus"

    def build(self) -> None:
        self.what = label("", "dim")
        self.what.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ring = _Dial()
        self.page.addWidget(self.what)
        self.page.addWidget(self.ring, 0, Qt.AlignmentFlag.AlignCenter)
        self.go = button("", lambda: focus().toggle(), "main")
        self.page.addLayout(line(None, tool("\ue72c", focus().reset, "Start over"), self.go, tool("\ue893", focus().skip, "Skip this part"), None))
        focus().changed.connect(self.look)
        self.look()

    def gone(self) -> None:
        focus().changed.disconnect(self.look)

    def look(self) -> None:
        now = focus()
        self.what.setText(f"Round {now.round}, " + ("work" if now.kind == "work" else "break"))
        self.go.setText("Pause" if now.running else "Go on" if now.started and now.left < now.all else "Start")
        self.ring.show_it(now.left / max(1, now.all), f"{now.left // 60}:{now.left % 60:02d}")


class _Dial(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(170, 170)
        self.share, self.text = 1.0, ""

    def show_it(self, share: float, text: str) -> None:
        self.share, self.text = share, text
        self.update()

    def paintEvent(self, a0: Any) -> None:
        from PyQt6.QtGui import QPen

        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        room = QRectF(self.rect()).adjusted(9, 9, -9, -9)
        paint.setPen(QPen(QColor(150, 175, 230, 46), 9))
        paint.drawEllipse(room)
        pen = QPen(look.gradient(0, 0, 170, 170), 9)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        paint.setPen(pen)
        paint.drawArc(room, 90 * 16, -round(self.share * 360 * 16))
        face = self.font()
        face.setFamilies(["Nebula Display", "Nebula UI"])
        face.setPixelSize(36)
        paint.setFont(face)
        paint.setPen(QColor(TEXT))
        paint.drawText(room, Qt.AlignmentFlag.AlignCenter, self.text)


# ------------------------------------------------ wallpapers


class Wallpapers(Popup):
    wide, tall = 720, 440
    title = "Wallpapers"
    sky = "panel-wide.png"
    KINDS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".jxl", ".avif")

    def build(self) -> None:
        from nebula_apps.extras import slides_folder

        self.places = [p for p in dict.fromkeys((slides_folder(), os.path.join(win.known_folder("Pictures"), "Wallpapers"), win.known_folder("Pictures"), "/usr/share/backgrounds", "/usr/share/wallpapers")) if os.path.isdir(p)]
        self.said = label("", "dim")
        self.head("Wallpapers", self.said, tool("\ue8b1", self._any, "Any of them"))
        inside = QWidget()
        self.grid = QGridLayout(inside)
        self.grid.setContentsMargins(0, 0, 6, 0)
        self.grid.setSpacing(10)
        self.page.addWidget(scroll(inside), 1)
        self.files: list[str] = []
        self.shown = 0
        in_thread(self._find, self._show)

    def _find(self) -> list[str]:
        found: list[str] = []
        for place in self.places:
            for folder, inside, names in os.walk(place):
                inside[:] = [i for i in inside if not i.startswith(".") and i not in ("Screenshots", "node_modules")][:60]
                if folder[len(place) :].count("/") > 5:
                    inside.clear()
                found += [os.path.join(folder, n) for n in sorted(names) if n.lower().endswith(self.KINDS) and os.path.join(folder, n) not in found]
                if len(found) > 400:
                    return found
        return found

    def _show(self, files: list[str]) -> None:
        self.files = files
        self.said.setText(f"{len(files)} pictures" if files else "Put pictures in your Pictures folder, and they are here.")
        self._more()

    def _more(self) -> None:
        """Small pictures one after the other, so that the panel stays quick."""
        if self.leaving or self.shown >= min(len(self.files), 150):
            return
        path = self.files[self.shown]
        place = self.shown
        self.shown += 1
        spot = QPushButton()
        spot.setObjectName("tileb")
        spot.setFixedSize(212, 124)
        spot.setIconSize(QSize(204, 116))
        spot.setToolTip(os.path.basename(path))
        spot.setCursor(Qt.CursorShape.PointingHandCursor)
        spot.clicked.connect(lambda _=False: self._use(path))
        self.grid.addWidget(spot, place // 3, place % 3)

        def read() -> Any:
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid():
                reader.setScaledSize(size.scaled(QSize(408, 232), Qt.AspectRatioMode.KeepAspectRatioByExpanding))
            return reader.read()

        def give(image: Any) -> None:
            if image.isNull():
                spot.hide()
            else:
                from PyQt6.QtGui import QIcon

                made = QPixmap(408, 232)
                made.fill(Qt.GlobalColor.transparent)
                paint = QPainter(made)
                paint.setRenderHint(QPainter.RenderHint.Antialiasing)
                shape = QPainterPath()
                shape.addRoundedRect(0, 0, 408, 232, 14, 14)
                paint.setClipPath(shape)
                paint.drawImage((408 - image.width()) // 2, (232 - image.height()) // 2, image)
                paint.end()
                spot.setIcon(QIcon(made))
            self._more()

        in_thread(read, give)

    def _use(self, path: str) -> None:
        self.stay = True
        in_thread(lambda: win.set_wallpaper(path), lambda _x: setattr(self, "stay", False))
        self.said.setText(os.path.basename(path))

    def _any(self) -> None:
        import random

        if self.files:
            self._use(random.choice(self.files))


# ------------------------------------------------ weather and calendar


class Weather(Popup):
    wide = 460
    title = "Weather"
    sky = "panel-wide.png"

    def build(self) -> None:
        self.inside = QVBoxLayout()
        self.inside.setSpacing(10)
        self.page.addLayout(self.inside)
        self.asking = not weather().place
        weather().changed.connect(self.look)
        weather().found.connect(self._places)
        self.look()

    def gone(self) -> None:
        weather().changed.disconnect(self.look)
        weather().found.disconnect(self._places)

    def _ask(self) -> None:
        self.asking = True
        self.look()

    def look(self) -> None:
        from core.widgets.services.open_meteo.icons import get_weather_icon

        empty(self.inside)
        here = weather()
        if self.asking:
            self.text = QLineEdit()
            self.text.setPlaceholderText("Your city")
            self.text.returnPressed.connect(lambda: here.look_for(self.text.text().strip()))
            self.inside.addWidget(label("Where are you?", "big"))
            self.inside.addLayout(line(self.text, button("Look", lambda: here.look_for(self.text.text().strip()), "main")))
            self.places = QVBoxLayout()
            self.places.setSpacing(2)
            self.inside.addLayout(self.places)
            self.text.setFocus()
            self.fresh()
            return
        now, day = here.now(), here.data.get("daily") or {}
        self.inside.addLayout(line(label(here.place, "big"), None, tool("\ue72c", here.fetch, "Look again"), tool("\ue707", self._ask, "Another place")))
        if not now:
            self.inside.addWidget(label("One moment. This needs the internet.", "dim"))
            self.fresh()
            return
        sign, _key, words = get_weather_icon(int(now.get("weather_code") or 0), bool(now.get("is_day", 1)))
        big = label(sign, "huge")
        self.inside.addLayout(line(big, label(f"{round(now.get('temperature_2m') or 0)}°", "huge"), label(str(words), "title"), None, space=14))
        units = here.data.get("current_units") or {}
        self.inside.addWidget(label(f"Feels like {round(now.get('apparent_temperature') or 0)}°     Humidity {now.get('relative_humidity_2m', '?')}%     Wind {round(now.get('wind_speed_10m') or 0)} {units.get('wind_speed_10m', '')}", "dim"))
        hours = here.data.get("hourly") or {}
        start = next((i for i, t in enumerate(hours.get("time") or []) if str(t) >= str(now.get("time", ""))[:13]), 0)
        temps = [float(t or 0) for t in (hours.get("temperature_2m") or [])[start : start + 24]]
        if len(temps) > 3:
            low = min(temps)
            graph = Graph(76, lambda: [[t - low + 1 for t in temps]], max(temps) - low + 2, lambda v: f"{v + low - 1:.0f}°")
            self.inside.addWidget(card(label("The next 24 hours", "dim"), graph))
        days = QGridLayout()
        days.setSpacing(6)
        locale = QLocale.system()
        rain = day.get("precipitation_probability_max") or []
        for i, date in enumerate((day.get("time") or [])[:7]):
            when = QDate.fromString(str(date), Qt.DateFormat.ISODate)
            sign, _key, words = get_weather_icon(int((day.get("weather_code") or [0] * 9)[i] or 0), True)
            name = "Today" if i == 0 else locale.standaloneDayName(when.dayOfWeek(), QLocale.FormatType.ShortFormat)
            parts = [label(name, "dim"), label(sign, "icon"), label(f"{round((day.get('temperature_2m_max') or [0] * 9)[i] or 0)}°", "title"), label(f"{round((day.get('temperature_2m_min') or [0] * 9)[i] or 0)}°", "line2")]
            if i < len(rain) and rain[i] is not None:
                parts.append(label(f"{rain[i]}%", "line2"))
                parts[-1].setToolTip("Chance of rain")
            for one in parts:
                one.setAlignment(Qt.AlignmentFlag.AlignCenter)
            box = card(*parts, space=3)
            box.setToolTip(str(words))
            box.layout().setContentsMargins(4, 8, 4, 8)  # type: ignore[union-attr]
            days.addWidget(box, 0, i)
        self.inside.addLayout(days)
        self.fresh()

    def _places(self, found: list[dict[str, Any]]) -> None:
        if not self.asking:
            return
        empty(self.places)
        if not found:
            self.places.addWidget(label("Nothing with that name", "dim"))
        for one in found[:7]:
            where = ", ".join(str(one[k]) for k in ("admin1", "country") if one.get(k))

            def use(one: dict[str, Any] = one) -> None:
                self.asking = False
                weather().choose(one)

            self.places.addWidget(row_button("\ue707", f"{one.get('name')}   {where}", use))
        self.fresh()


class Calendar(Popup):
    wide = 340
    title = "Calendar"
    sky = "panel-small.png"

    def build(self) -> None:
        self.day = QDate.currentDate()
        self.month = QDate(self.day.year(), self.day.month(), 1)
        self.heading = button("", lambda: self._to(QDate.currentDate()), "line", "Back to today")
        self.heading.setStyleSheet("font-size: 17px; font-weight: 700;")
        self.page.addLayout(line(self.heading, None, tool("\ue76b", lambda: self._turn(-1), "The month before"), tool("\ue76c", lambda: self._turn(1), "The next month")))
        self.grid = QGridLayout()
        self.grid.setSpacing(2)
        self.page.addLayout(self.grid)
        self.below = label("", "dim", True)
        self.remind = QLineEdit()
        self.remind.setPlaceholderText("Remind me at 17:30 to call Sam")
        self.remind.returnPressed.connect(self._remind)
        self.page.addWidget(card(self.below, self.remind))
        self.look()

    def wheelEvent(self, a0: Any) -> None:
        self._turn(-1 if a0.angleDelta().y() > 0 else 1)

    def _turn(self, by: int) -> None:
        self.month = self.month.addMonths(by)
        self.look()

    def _to(self, day: QDate) -> None:
        self.day, self.month = day, QDate(day.year(), day.month(), 1)
        self.look()

    def _remind(self) -> None:
        from nebula_apps import extras

        text = self.remind.text().strip()
        found = extras.parse_reminder(text if text.lower().startswith("remind") else "remind " + text)
        if not found:
            self.below.setText("When? Try: 10 min tea, or: at 17:30 call Sam")
            return
        extras.add_reminder(*found)
        self.remind.clear()
        self.look()

    def look(self) -> None:
        from nebula_apps import extras

        empty(self.grid)
        locale, today = QLocale.system(), QDate.currentDate()
        name = locale.standaloneMonthName(self.month.month(), QLocale.FormatType.LongFormat)
        self.heading.setText(f"{name[:1].upper()}{name[1:]} {self.month.year()}")
        start = locale.firstDayOfWeek().value
        for i in range(7):
            word = label(locale.standaloneDayName((start - 1 + i) % 7 + 1, QLocale.FormatType.ShortFormat)[:3], "line2")
            word.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.grid.addWidget(word, 0, i + 1)
        coming = {datetime.fromtimestamp(r["when"]).strftime("%Y-%m-%d"): r for r in extras.reminders()}
        day = self.month.addDays(-((self.month.dayOfWeek() - start) % 7))
        for i in range(42):
            if i % 7 == 0:
                week = label(str(day.addDays(3).weekNumber()[0]), "line2")
                week.setAlignment(Qt.AlignmentFlag.AlignCenter)
                week.setToolTip("Week")
                week.setFixedWidth(24)
                self.grid.addWidget(week, i // 7 + 1, 0)
            made = button(str(day.day()), lambda d=day: self._to(d), "tileb")
            made.setFixedHeight(32)
            here = day.month() == self.month.month()
            if day == today:
                a, _b, c = look.colors
                made.setStyleSheet(f"background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {a}, stop:1 {c}); color: #ffffff; font-weight: 700; padding: 0;")
            else:
                color = TEXT if here else "#5d6886"
                border = look.colors[0] if day == self.day else look.colors[2] if day.toString(Qt.DateFormat.ISODate) in coming else "transparent"
                made.setStyleSheet(f"QPushButton {{ background: transparent; color: {color}; border: 1px solid {border}; padding: 0; }} QPushButton:hover {{ background: rgba(140, 180, 255, 0.2); }}")
            self.grid.addWidget(made, i // 7 + 1, i % 7 + 1)
            day = day.addDays(1)
        away = today.daysTo(self.day)
        said = locale.toString(self.day, QLocale.FormatType.LongFormat)
        if away:
            said += f"\nIn {away} day{'s' if away != 1 else ''}" if away > 0 else f"\n{-away} day{'s' if away != -1 else ''} ago"
        for one in extras.reminders():
            if datetime.fromtimestamp(one["when"]).date() == self.day.toPyDate():
                said += f"\n{datetime.fromtimestamp(one['when']).strftime('%H:%M')}  {one['text']}"
        self.below.setText(said)
        self.fresh()


# ------------------------------------------------ the control center


class Center(Popup):
    wide = 390
    title = "Control center"
    sky = "panel-tall.png"

    def build(self) -> None:
        import getpass

        from nebula_apps.hub import open_app

        def go(what: str) -> None:
            self.leave()
            open_app(what)

        self.go = go
        self.head(getpass.getuser(), tool("\ue713", lambda: go("settings"), "Settings"), tool("\ue72e", lambda: (self.leave(), win.lock()), "Lock"), tool("\ue7e8", self._power, "Sleep or shut down"))
        self.power = QWidget()
        grid = QGridLayout(self.power)
        grid.setContentsMargins(0, 0, 0, 0)
        for i, (sign, text, what) in enumerate((("\ue708", "Sleep", "sleep"), ("\ue77b", "Sign out", "out"), ("\ue72c", "Restart", "restart"), ("\ue7e8", "Shut down", "off"))):
            grid.addWidget(button(f"{sign}\n{text}", lambda w=what: (self.leave(), win.power(w)), "tileb"), 0, i)
        self.power.hide()
        self.page.addWidget(self.power)
        self.tiles: dict[str, QPushButton] = {}
        tiles = QGridLayout()
        tiles.setSpacing(8)
        wanted = (
            ("wifi", "\ue701", "Wi-Fi", self._wifi), ("blue", "\ue702", "Bluetooth", self._blue), ("quiet", "\ue7ed", "Do not disturb", self._quiet),
            ("dark", "\ue708", "Dark mode", self._dark), ("night", "\ue793", "Night light", self._night), ("awake", "\uec32", "Stay awake", self._awake),
            ("game", "\ue7fc", "Game mode", self._game), ("shot", "\ue722", "Screenshot", lambda: (self.leave(), QTimer.singleShot(250, lambda: open_app("shot")))), ("calc", "\ue8ef", "Calculator", lambda: go("calculator")),
        )  # fmt: skip
        for i, (key, sign, text, call) in enumerate(wanted):
            made = button(f"{sign}\n{text}", call, "tileb")
            made.setFixedHeight(62)
            self.tiles[key] = made
            tiles.addWidget(made, i // 3, i % 3)
        self.page.addLayout(tiles)
        self.levels = QVBoxLayout()
        self.page.addLayout(self.levels)
        self.volume = self.mic = None
        if sound().there:
            self.volume = slider(sound().level, sound().set_level)
            self.levels.addLayout(line(tool("\ue767", sound().flip_mute, "Mute"), self.volume))
            if sound().mic:
                self.mic = slider(sound().mic_level, sound().set_mic)
                self.levels.addLayout(line(tool("\ue720", sound().flip_mic, "Mute the microphone"), self.mic))
            sound().changed.connect(self.look)
        if players().now:
            self.page.addWidget(card(Player(self.wide - 60, 64)))
        in_thread(self._read, self._show)

    def gone(self) -> None:
        if sound().there:
            sound().changed.disconnect(self.look)

    def look(self) -> None:
        if self.volume:
            quietly(self.volume, sound().level)
        if self.mic:
            quietly(self.mic, sound().mic_level)

    def _read(self) -> dict[str, Any]:
        from nebula_apps import extras

        found = {"wifi": net.wifi_on() if net.has_wifi() else None, "blue": net.blue_on(), "quiet": power.quiet(), "dark": win.dark_mode(), "night": night(), "awake": bool(win.reg_get(win.OWN_KEY, "Awake", 0)), "game": extras.game_on()}
        found["modes"], found["mode"] = power.modes(), power.mode()
        found["screens"] = [(key, name, power.bright(key)) for key, name in power.screens()]
        return found

    def _show(self, found: dict[str, Any]) -> None:
        for key, value in found.items():
            if key in self.tiles:
                self.tiles[key].setEnabled(value is not None)
                mark(self.tiles[key], bool(value))
                self.tiles[key].setProperty("now", bool(value))
        for key, name, value in found["screens"]:
            if value is None:
                continue
            made = slider(value, lambda v, k=key: self._bright(k, v), 1)
            sign = label("\ue706", "icon")
            sign.setToolTip(name)
            self.levels.addLayout(line(sign, made))
        if found["modes"]:
            tabs = Pages()
            for title, _key in found["modes"]:
                tabs.addTab({"Best power efficiency": "Save power", "Balanced": "Balanced", "Best performance": "Fast"}[title])
            tabs.setCurrentIndex(next((i for i, m in enumerate(found["modes"]) if m[0] == found["mode"]), 0))
            tabs.currentChanged.connect(lambda i: in_thread(lambda: power.set_mode(found["modes"][i][0]), lambda _x: None))
            self.page.addWidget(tabs, 0, Qt.AlignmentFlag.AlignCenter)
        self.fresh()

    _wait: Any = None

    def _bright(self, key: str, value: int) -> None:
        if self._wait is None:
            self._wait = QTimer(self)
            self._wait.setSingleShot(True)
            self._wait.setInterval(60)
            self._wait.timeout.connect(lambda: in_thread(lambda: power.set_bright(*self._want), lambda _x: None))
        self._want = (key, value)
        if not self._wait.isActive():
            self._wait.start()

    def _power(self) -> None:
        self.power.setVisible(not self.power.isVisible())
        self.fresh()

    def _flip(self, key: str, call: Any) -> None:
        on = not self.tiles[key].property("now")
        self.tiles[key].setProperty("now", on)
        mark(self.tiles[key], on)
        in_thread(lambda: call(on), lambda _x: self._told(key))

    def _told(self, key: str) -> None:
        from nebula_bar import bar

        if key == "quiet":
            bar.each(lambda one: one.parts["notifications"].ask() if "notifications" in one.parts else None)

    def _wifi(self) -> None:
        self._flip("wifi", net.set_wifi)

    def _blue(self) -> None:
        self._flip("blue", net.set_blue)

    def _quiet(self) -> None:
        self._flip("quiet", power.set_quiet)

    def _dark(self) -> None:
        self._flip("dark", win.set_dark_mode)

    def _night(self) -> None:
        self._flip("night", set_night)

    def _awake(self) -> None:
        self._flip("awake", lambda on: win.reg_set(win.OWN_KEY, "Awake", int(on)))

    def _game(self) -> None:
        from nebula_apps import extras

        self._flip("game", extras.set_game)


_COLOR = "org.gnome.settings-daemon.plugins.color"


def night() -> bool | None:
    """Warm colors in the evening. None where the desktop has no such thing."""
    where = win._desktop()
    if where == "kde":
        return win.quiet("kreadconfig6", "--file", "kwinrc", "--group", "NightColor", "--key", "Active").strip() == "true"
    found = win.setting(_COLOR, "night-light-enabled")
    return None if found is None else bool(found)


def set_night(on: bool) -> None:
    if win._desktop() == "kde":
        win.works("kwriteconfig6", "--notify", "--file", "kwinrc", "--group", "NightColor", "--key", "Active", "true" if on else "false")
        win.works("dbus-send", "--session", "--type=method_call", "--dest=org.kde.KWin", "/KWin", "org.kde.KWin.reconfigure")
        return
    win.set_setting(_COLOR, "night-light-enabled", on)


# ------------------------------------------------ the state of the computer


class Status(Popup):
    wide, tall = 470, 600
    title = "Status"
    sky = "panel-status.png"
    PAGES = ("Status", "History", "This PC", "Shortcuts", "What's new")
    first = 0

    def build(self) -> None:
        self.tabs = Pages()
        for name in self.PAGES:
            self.tabs.addTab(name)
        self.pin = tool("\ue718", self._pin, "Keep it open")
        self.page.addLayout(line(self.tabs, None, self.pin))
        self.stack = QStackedWidget()
        self.page.addWidget(self.stack, 1)
        self.made: dict[int, QWidget] = {}
        self.tabs.currentChanged.connect(self.turn)
        facts().fresh.connect(self.look)
        self.tabs.setCurrentIndex(self.first)
        self.turn(self.first)

    def gone(self) -> None:
        facts().fresh.disconnect(self.look)

    def _pin(self) -> None:
        self.stay = not self.stay
        mark(self.pin, self.stay)

    def turn(self, number: int) -> None:
        if number not in self.made:
            made = (self._now, self._history, self._pc, self._keys, self._news)[number]()
            self.made[number] = made
            self.stack.addWidget(made)
        self.stack.setCurrentWidget(self.made[number])
        self.look()

    @staticmethod
    def _page() -> tuple[QWidget, QVBoxLayout]:
        inside = QWidget()
        column = QVBoxLayout(inside)
        column.setContentsMargins(0, 0, 6, 0)
        column.setSpacing(8)
        return scroll(inside), column

    def _now(self) -> QWidget:
        whole, column = self._page()
        self.good = label("", "title", True)
        column.addWidget(self.good)
        gauges = QGridLayout()
        gauges.setSpacing(8)
        self.gauges: dict[str, tuple[Any, Any]] = {}
        for i, (key, name) in enumerate((("cpu", "Processor"), ("gpu", "Graphics"), ("memory", "Memory"))):
            dial = _Dial()
            dial.setFixedSize(108, 108)
            dial.paintEvent = lambda _e, d=dial: _gauge(d)  # type: ignore[method-assign,assignment]
            small = label("", "line2")
            small.setAlignment(Qt.AlignmentFlag.AlignCenter)
            title = label(name, "dim")
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            box = card(title, line(None, dial, None), small, space=2)
            gauges.addWidget(box, 0, i)
            self.gauges[key] = (dial, small)
            if key == "gpu":
                box.setVisible(bool(facts().gpu))
        column.addLayout(gauges)
        self.lines: dict[str, Any] = {}
        rows = []
        for key, name in (("net", "Internet"), ("disk", "Main drive"), ("sound", "Sound"), ("battery", "Battery"), ("up", "Running for"), ("busy", "Busiest")):
            value = label("", "dim")
            self.lines[key] = value
            rows.append(line(label(name), None, value))
        column.addWidget(card(*rows, space=7))
        self.test = button("Test my internet speed", self._speed)
        column.addWidget(self.test)
        column.addWidget(label("How see-through everything is", "dim"))
        share = slider(round(100 * (1 - look.popups)), lambda v: self._clear(v), 0, 95)
        column.addWidget(share)
        column.addStretch(1)
        self._slow = QTimer(self)
        self._slow.timeout.connect(self._rare)
        self._slow.start(4000)
        self._rare()
        return whole

    _share: Any = None

    def _clear(self, value: int) -> None:
        if self._share is None:
            self._share = QTimer(self)
            self._share.setSingleShot(True)
            self._share.setInterval(250)

            def go() -> None:
                from nebula_apps import hub

                hub.set_look(str(1 - self._to / 100))

            self._share.timeout.connect(go)
        self._to = value
        look.popups = 1 - value / 100
        self.update()
        self._share.start()

    def _rare(self) -> None:
        from nebula_bar.small import busiest

        def read() -> Any:
            return net.state(), busiest("cpu")[:1], next((d for d in win.drives() if d[0] == "/"), None) or ("/", "", *psutil.disk_usage("/")[:3:2]), win.battery()

        in_thread(read, self._told)

    def _told(self, found: Any) -> None:
        now, busy, disk, battery = found
        up = int(time.time() - psutil.boot_time())
        self.lines["net"].setText({"cable": "Cable", "wifi": now["name"], "vpn": "VPN"}.get(now["kind"], "Not connected") + f"    \ue74b {speed(facts().down)}  \ue74a {speed(facts().up)}")
        self.lines["disk"].setText(f"{amount(disk[3])} free of {amount(disk[2])}" if disk else "?")
        self.lines["battery"].setText(f"{battery[0]}%" + (", charging" if battery[1] else "") if battery else "None")
        self.lines["up"].setText((f"{up // 86400} days, " if up >= 172800 else "1 day, " if up >= 86400 else "") + f"{up % 86400 // 3600} h {up % 3600 // 60} min")
        self.lines["busy"].setText(f"{busy[0][0]}, {busy[0][1]:.0f}%" if busy else "")
        self.lines["sound"].setText(("Muted" if sound().mute else f"{sound().level}%") if sound().there else "None")
        wrong = []
        if facts().memory > 90:
            wrong.append("The memory is almost full.")
        if disk and disk[3] < 5 << 30:
            wrong.append("The main drive is almost full.")
        if (facts().heat or 0) > 92:
            wrong.append("The processor is very hot.")
        if battery and battery[0] < 15 and not battery[1]:
            wrong.append("The battery is almost empty.")
        self.good.setText(" ".join(wrong) or "Everything is fine.")

    def _speed(self) -> None:
        import urllib.request

        self.test.setText("Testing, 8 seconds...")
        self.test.setEnabled(False)

        def read() -> float | None:
            begin, count = time.monotonic(), 0
            try:
                while time.monotonic() - begin < 8:
                    ask = urllib.request.Request("https://speed.cloudflare.com/__down?bytes=50000000", headers={"User-Agent": "NebulaMapper"})
                    with urllib.request.urlopen(ask, timeout=6) as answer:
                        while (part := answer.read(1 << 17)) and time.monotonic() - begin < 8:
                            count += len(part)
            except OSError:
                pass
            return count * 8 / (time.monotonic() - begin) / 1e6 if count else None

        def show(found: float | None) -> None:
            self.test.setText(f"{found:.0f} Mbit/s. Test again" if found else "No answer. Test again")
            self.test.setEnabled(True)

        in_thread(read, show)

    def _history(self) -> QWidget:
        whole, column = self._page()
        self.graphs = []
        for title, keys, most, text in (("Processor", ("cpu",), 100, None), ("Graphics card", ("gpu",), 100, None), ("Memory", ("memory",), 100, None), ("Internet", ("down", "up"), 0, speed)):
            if title == "Graphics card" and not facts().gpu:
                continue
            graph = Graph(82, lambda keys=keys: [list(facts().past[k]) for k in keys], most, *([text] if text else []))
            self.graphs.append(graph)
            column.addWidget(card(label(title, "dim"), graph))
        column.addWidget(label("The last half hour", "line2"))
        column.addStretch(1)
        return whole

    def _pc(self) -> QWidget:
        whole, column = self._page()
        self.about = QVBoxLayout()
        column.addLayout(self.about)
        self.copy = button("Copy all of it", self._copy)
        column.addWidget(self.copy)
        column.addStretch(1)
        in_thread(details, self._details)
        return whole

    def _details(self, found: list[tuple[str, str]]) -> None:
        self.known = found
        rows = []
        for name, value in found:
            words = label("", "dim")
            short(words, value, 300)
            rows.append(line(label(name), None, words))
        self.about.addWidget(card(*rows, space=8))

    def _copy(self) -> None:
        QApplication.clipboard().setText("\n".join(f"{a}: {b}" for a, b in getattr(self, "known", [])))  # type: ignore[union-attr]
        self.copy.setText("Copied")

    def _keys(self) -> QWidget:
        from nebula_apps import keys
        from nebula_apps.hub import open_app

        whole, column = self._page()
        field = QLineEdit()
        field.setPlaceholderText("Find a shortcut")
        column.addWidget(field)
        rows: list[tuple[str, QWidget]] = []
        for title, all_ in (("The bar", keys.bar()), ("Your own", keys.own())):
            column.addWidget(label(title, "h2"))
            for one in all_:
                if not one.keys:
                    continue
                keys_ = label(keys.said(one.keys), "title")
                row = QWidget()
                inside = line(label(one.title), None, keys_)
                inside.setContentsMargins(4, 0, 4, 0)
                row.setLayout(inside)
                column.addWidget(row)
                rows.append(((one.title + " " + keys.said(one.keys)).lower(), row))
        column.addWidget(button("Change them", lambda: (self.leave(), open_app("settings shortcuts"))))
        column.addStretch(1)
        field.textChanged.connect(lambda text: [row.setVisible(text.lower().strip() in words) for words, row in rows])
        return whole

    def _news(self) -> QWidget:
        made = QTextBrowser()
        made.setFrameShape(made.Shape.NoFrame)
        text = "The list is not here."
        for path in (os.path.join(win.HOME, "app", "CHANGELOG.txt"), os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "CHANGELOG.txt")):
            try:
                with open(path, encoding="utf-8-sig") as file:
                    text = file.read()
                break
            except OSError:
                continue
        made.setPlainText(text[:20000])
        return made

    def look(self) -> None:
        now = facts()
        if self.stack.currentWidget() is self.made.get(1):
            for one in self.graphs:
                one.update()
        if 0 not in self.made:
            return
        for key, value, small in (("cpu", now.cpu, f"{now.heat:.0f}°C" if now.heat else ""), ("gpu", now.gpu.utilization if now.gpu else 0, f"{now.gpu.temp}°C" if now.gpu and now.gpu.temp else ""), ("memory", now.memory, f"{amount(now.used)} of {amount(now.total)}")):
            dial, words = self.gauges[key]
            dial.show_it(value / 100, f"{value:.0f}%")
            words.setText(small)


def _gauge(dial: Any) -> None:
    from PyQt6.QtGui import QPen

    paint = QPainter(dial)
    paint.setRenderHint(QPainter.RenderHint.Antialiasing)
    room = QRectF(dial.rect()).adjusted(8, 8, -8, -8)
    pen = QPen(QColor(150, 175, 230, 46), 7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    paint.setPen(pen)
    paint.drawArc(room, 225 * 16, -270 * 16)
    pen = QPen(look.gradient(0, dial.height(), dial.width(), 0), 7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    paint.setPen(pen)
    paint.drawArc(room, 225 * 16, -round(min(1.0, max(0.0, dial.share)) * 270 * 16))
    face = dial.font()
    face.setFamilies(["Nebula Display", "Nebula UI"])
    face.setPixelSize(22)
    paint.setFont(face)
    paint.setPen(QColor(TEXT))
    paint.drawText(room, Qt.AlignmentFlag.AlignCenter, dial.text)


class Shortcuts(Status):
    first = 3


class History(Status):
    first = 1


def details() -> list[tuple[str, str]]:
    """What is in this computer."""
    import platform

    def read(path: str) -> str:
        try:
            with open(path, encoding="utf-8", errors="replace") as file:
                return file.read().strip().replace("\0", "")
        except OSError:
            return ""

    system = dict(row.split("=", 1) for row in read("/etc/os-release").splitlines() if "=" in row)
    cpu = next((r.partition(":")[2].strip() for r in read("/proc/cpuinfo").splitlines() if r.lower().startswith(("model name", "hardware"))), platform.machine())
    from nebula_bar.desk import session_name

    found = [
        ("System", system.get("PRETTY_NAME", "Linux").strip('"')),
        ("Kernel", platform.release()),
        ("Desktop", session_name()),
        ("Model", " ".join(dict.fromkeys(filter(None, (read("/sys/class/dmi/id/sys_vendor"), read("/sys/class/dmi/id/product_name")))))),
        ("Main board", read("/sys/class/dmi/id/board_name")),
        ("Processor", cpu),
        ("Cores", f"{psutil.cpu_count(logical=False) or '?'} cores, {psutil.cpu_count()} threads"),
        ("Memory", amount(psutil.virtual_memory().total)),
        ("Graphics card", facts().gpu.name if facts().gpu else ""),
        ("Name", platform.node()),
        ("Address", next((a.address for name, all_ in psutil.net_if_addrs().items() if name != "lo" for a in all_ if a.family.name == "AF_INET"), "")),
        ("Taskbar", read(os.path.join(win.HOME, "app", "version.txt"))),
    ]
    from PyQt6.QtGui import QGuiApplication

    for i, one in enumerate(QGuiApplication.screens()):
        size, much = one.size(), one.devicePixelRatio()
        found.append((f"Screen {i + 1}" if len(QGuiApplication.screens()) > 1 else "Screen", f"{round(size.width() * much)} x {round(size.height() * much)}, {one.refreshRate():.0f} Hz"))
    return [(a, b) for a, b in found if b]

