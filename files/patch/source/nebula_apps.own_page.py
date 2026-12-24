"""Two more pages of the Settings app: the wheel, and your time."""

import os
from datetime import date
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QLocale
from PyQt6.QtWidgets import QFileDialog, QLineEdit, QWidget

from nebula_apps import choices, routines, times, wheel, win
from nebula_apps.look import Ask, NebulaWindow, Switch, button, label, toast
from nebula_apps.pages import Row
from nebula_apps.routine_page import _line

if TYPE_CHECKING:
    from nebula_apps.settings import Settings


class OwnParts(NebulaWindow):
    _spot = 0  # the place of the wheel that is being changed
    _day: date | None = None  # the day you look at

    # ------------------------------------------------ a screenshot program of your own, on Linux

    def _part_shotown(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps import snip
        from nebula_apps.hub import shot
        from nebula_apps.settings import Pick, card

        now, found = snip.command(), snip.there()

        def put(line: str) -> None:
            line = line.strip()
            win.reg_set(win.OWN_KEY, "ShotCommand", line)
            win.reg_set(win.OWN_KEY, "Shots", "own" if line else "ours")
            toast(self, "Your program takes the screenshots now" if line else "Ours takes them again")
            self.again()

        def pick(line: Any) -> None:
            put(str(line)) if line != "?" else write()

        def write() -> None:
            Ask(self, "Your own program", "Type it like in a terminal. Put {file} where the picture has to go, and we show the card, read text and pin it for you. Without {file} the program does everything itself.", [("Use it", put), ("Cancel", self.again)], now or "flameshot gui --raw > {file}")

        pick_ = Pick([*([] if now else [("Pick one", "")]), *found, *([(now[:34], now)] if now and now not in [line for _, line in found] else []), ("Type a command...", "?")], now, pick)
        parts: list[QWidget] = [card("My own program", ("On this PC: " + ", ".join(name for name, _ in found) + ". " if found else "") + "Or any other one, as a command.", pick_)]
        if now and snip.tool() == "own":
            parts.append(card("Try it", now, _line(button("Change", write), button("Take one", lambda: shot(""), "main"))))
        return parts

    # ------------------------------------------------ the wheel

    def _part_wheel(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        places = wheel.read()
        view = wheel.WheelView(places, self._spot)

        def pick(index: int) -> None:
            self._spot = index
            self.again()

        view.picked.connect(pick)
        now = places[self._spot]

        def put(what: str) -> None:
            fresh = wheel.read()
            fresh[self._spot] = what
            wheel.write(fresh)

        def choose(what: str) -> None:
            if what == "open":
                put("open https://www.youtube.com")
            else:
                put(what)
            self.again()

        own = now.startswith("open ")
        every = [(name, key) for key, (name, _) in wheel.THINGS.items()]
        every += [(f"Setup: {name}", f"setup {name}") for name, _ in choices.setups()[:12]]
        every += [(f"Routine: {one['name']}", f"routine {one['name']}") for one in routines.every()]
        every.append(("Something of your own...", "open"))
        parts: list[QWidget] = [view, card("What it does", "Click a place on the wheel to change that one.", Pick(every, "open" if own else now, choose))]
        if own:
            field = QLineEdit(now[5:])
            field.setPlaceholderText("App, file, folder or website")
            field.setFixedWidth(330)

            def typed() -> None:
                if words := field.text().strip().strip('"'):
                    put("open " + words)
                    view.places = wheel.read()
                    view.update()

            def browse() -> None:
                path, _ = QFileDialog.getOpenFileName(self, "What should open?", win.known_folder("Desktop"))
                if path:
                    put("open " + os.path.normpath(path))
                    self.again()

            field.textEdited.connect(lambda _: typed())
            parts.append(card("Which one?", "", _line(field, button("Pick a file", browse))))

        def back() -> None:
            wheel.write([])
            self._spot = 0
            self.again()
            toast(self, "Done")

        parts.append(card("The first eight again", "", button("Put them back", back)))
        return parts

    # ------------------------------------------------ your time

    def _part_screentime(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        on = Switch(times.is_on())

        def flip(now: bool) -> None:
            win.reg_set(win.OWN_KEY, "Time", int(now))
            self.again()

        on.changed.connect(flip)
        parts: list[QWidget] = [card("Count my time", "Which programs you use, and for how long. It stays on this PC, and stops when you are away.", on)]
        values, names, dates = times.week(date.today())
        if not times.is_on() and not any(values):
            return parts
        chosen = self._day if self._day in dates else date.today()
        day = times.day(chosen)
        whole = times.total(day)
        title = "Today" if chosen == date.today() else QLocale.system().toString(chosen, QLocale.FormatType.LongFormat)
        parts.append(self._title(title))
        big = label(times.said(whole), "h1")
        big.setContentsMargins(4, 0, 0, 0)
        counted = [v for v in values if v >= 60]
        parts.append(_line(big, label(f"{times.said(sum(counted) / len(counted))} a day this week" if len(counted) > 1 else "", "dim"), left=True))
        week = times.Bars(values, names, dates.index(chosen), 170, words=True)

        def show(index: int) -> None:
            self._day = dates[index]
            self.again()

        week.picked.connect(show)
        parts.append(week)
        if whole < 60:
            parts.append(label("Nothing yet. Come back in a few minutes." if chosen == date.today() and times.is_on() else "Nothing on this day.", "dim"))
        else:
            parts.append(self._title("Hour by hour"))
            parts.append(times.Bars(day["hours"], times.hour_names(), high=112))
            parts.append(self._title("Programs"))
            limits = times.read()["limits"]
            top = sorted(day["apps"].items(), key=lambda item: -item[1])
            for program, seconds in [t for t in top if t[1] >= 60][:8]:
                limit = Pick(times.LIMITS, limits.get(program, 0), lambda v, program=program: times.set_limit(program, int(v)))
                limit.setToolTip("A card tells you when you reach it")
                parts.append(card(routines._nice(program), times.said(seconds), _line(times.Share(seconds / top[0][1]), limit)))

        def ask() -> None:
            Ask(self, "Forget all of it?", "Every day that was counted will be gone. Your limits stay.", [("Forget it", lambda: (times.forget(), self.again())), ("Cancel", None)])

        parts.append(self._title("All of it"))
        parts.append(card("Forget what was counted", f"The last {times.KEEP} days are kept.", button("Forget", ask)))
        return parts
