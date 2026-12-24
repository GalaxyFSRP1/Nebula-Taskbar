"""Two pages of the Settings app: the cards on the desktop, and routines."""

import os
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QDate, QLocale, Qt
from PyQt6.QtWidgets import QAbstractSpinBox, QDateEdit, QFileDialog, QFrame, QHBoxLayout, QLineEdit, QMenu, QWidget

from nebula_apps import choices, extras, routines, widgets, win
from nebula_apps.look import Ask, NebulaWindow, Switch, button, label, look, mark, style, toast
from nebula_apps.pages import Row

if TYPE_CHECKING:
    from nebula_apps.settings import Settings


def _line(*parts: QWidget, left: bool = False) -> QWidget:
    box = QWidget()
    line = QHBoxLayout(box)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(8)
    for part in parts:
        line.addWidget(part)
    if left:
        line.addStretch(1)
    return box


def _field(text: str, hint: str, wide: int, done: Callable[[str], Any]) -> QLineEdit:
    made = QLineEdit(text)
    made.setPlaceholderText(hint)
    made.setFixedWidth(wide)
    made.textEdited.connect(done)
    return made


class MoreParts(NebulaWindow):
    _routine: dict[str, Any] | None = None  # the one that is being made or changed
    _old = ""  # what it was called before

    again: Callable[[], None]
    now: str

    # ------------------------------------------------ cards on the desktop

    def _part_widgets(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Slide, card

        data = widgets.read()
        on = Switch(data["on"])

        def flip(now: bool) -> None:
            if now and not widgets.read()["items"]:
                widgets.add(*widgets.START)
            else:
                widgets.set_all(on=now)
            self.again()

        on.changed.connect(flip)
        parts: list[QWidget] = [card("Cards on the desktop", "They lie under your windows. Drag them where you like, right-click one for its size.", on)]
        parts.append(self._title("Which ones"))
        there = {item["kind"] for item in data["items"]}
        for kind, (title, hint, sign) in widgets.KINDS.items():
            part = Switch(kind in there and data["on"])

            def choose(now: bool, kind: str = kind) -> None:
                notes = [i for i in widgets.read()["items"] if i["kind"] == kind and i.get("text")]
                if now:
                    if kind in there:
                        widgets.set_all(on=True)
                    else:
                        widgets.add(kind)
                elif notes:
                    Ask(self, "Take the note away?", "What you wrote on it will be gone.", [("Take it away", lambda: (widgets.drop(kind), self.again())), ("Keep it", self.again)])
                    return
                else:
                    widgets.drop(kind)
                self.again()

            part.changed.connect(choose)
            parts.append(card(title, hint, part, sign))
        if not data["on"]:
            return parts
        for item in data["items"]:
            if item["kind"] == "countdown":
                name = _field(str(item.get("name", "")), "What for?", 190, lambda text, one=item["id"]: widgets.change(one, name=text.strip()))
                day = QDateEdit(QDate.fromString(str(item.get("day", "")), Qt.DateFormat.ISODate))
                day.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
                day.setFixedWidth(120)
                day.dateChanged.connect(lambda new, one=item["id"]: widgets.change(one, day=new.toString(Qt.DateFormat.ISODate)))
                parts.append(card("Counts down to", "", _line(name, day)))
            elif item["kind"] == "picture":

                def pick(one: str = item["id"], now: str = str(item.get("folder", ""))) -> None:
                    path = QFileDialog.getExistingDirectory(self, "Folder with pictures", now or extras.slides_folder())
                    if path:
                        widgets.change(one, folder=os.path.normpath(path))
                        self.again()

                parts.append(card("Pictures come from", str(item.get("folder") or extras.slides_folder()), button("Pick a folder", pick)))
        parts.append(self._title("All of them"))
        parts.append(card("See-through", "", Slide(0, 90, "%", round(100 - 100 * float(data["solid"])), lambda v: widgets.set_all(solid=1 - v / 100))))
        locked = Switch(data["locked"])
        locked.changed.connect(lambda now: widgets.set_all(locked=now))
        parts.append(card("Keep them where they are", "So that you can't move one by accident.", locked))
        parts.append(card("Line them all up", "On the right side of your main screen.", button("Line up", lambda: (widgets.tidy(), toast(self, "Done")))))
        return parts

    @staticmethod
    def _title(text: str) -> QWidget:
        made = label(text, "h2")
        made.setContentsMargins(4, 12, 0, 2)
        return made

    # ------------------------------------------------ routines

    def _part_routines(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        if self._routine is not None and self.now == "routines":
            return self._editor()

        def edit(one: dict[str, Any], old: str) -> None:
            self._routine, self._old = one, old
            self.go("routines")

        parts: list[QWidget] = [card("When something happens, your PC does the rest", "Like: when OBS starts, turn on do not disturb.", button("New routine", lambda: edit(routines.blank(), ""), "main"))]
        found = routines.every()
        for one in found:
            on = Switch(one["on"])
            on.changed.connect(lambda now, name=one["name"]: routines.switch(name, now))

            def ask(name: str = one["name"]) -> None:
                Ask(self, "Delete it?", f"{name} will be gone.", [("Delete", lambda: (routines.drop(name), self.again())), ("Cancel", None)])

            tools = [
                button("\ue768", lambda one=one: routines.run(one), "tool", "Do it now"),
                button("\ue70f", lambda one=one: edit(one, one["name"]), "tool", "Change it"),
                button("\ue74d", ask, "tool", "Delete it"),
            ]
            parts.append(card(one["name"], routines.words(one), _line(*tools, *([on] if one["when"] != "never" else []))))
        names = {one["name"] for one in found}
        ideas = [i for i, one in enumerate(routines.IDEAS) if one["name"] not in names]
        if ideas:
            parts.append(self._title("Ideas"))
        for i in ideas:
            one = routines.idea(i)
            parts.append(card(one["name"], routines.words(one), button("Use it...", lambda one=one: edit(one, ""))))
        return parts

    def _editor(self: "Settings") -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        one = self._routine
        assert one is not None

        def redraw() -> None:
            self.again()

        def put(where: Any, key: Any, value: Any, draw: bool = False) -> None:
            where[key] = value
            if draw:
                redraw()

        parts: list[QWidget] = [card("Name", "", _field(one["name"], "Good night", 300, lambda t: put(one, "name", t)))]

        parts.append(self._title("When"))

        def kind(new: str) -> None:
            one["when"], one["value"] = new, ""
            redraw()

        row: list[QWidget] = [Pick([(name, key) for key, (name, _) in routines.WHENS.items()], one["when"], kind)]
        what = routines.WHENS[one["when"]][1]
        row += self._value(what, one["value"], lambda v: put(one, "value", v))
        if what == "time":
            row += self._value("days", one["days"], lambda v: put(one, "days", v))
        parts.append(self._row(row))

        parts.append(self._title("Only if"))
        only = one.setdefault("only", [])
        for i, need in enumerate(only):

            def other(new: str, need: list[str] = need) -> None:
                need[0], need[1] = new, "12345" if new == "days" else ""
                redraw()

            row = [Pick([(name, key) for key, (name, _) in routines.ONLYS.items()], need[0], other)]
            row += self._value(routines.ONLYS[need[0]][1], need[1], lambda v, need=need: put(need, 1, v))
            parts.append(self._row(row, [button("\ue8bb", lambda i=i: (only.pop(i), redraw()), "tool", "Take it out")]))
        parts.append(_line(button("\ue710  A condition", lambda: (only.append(["between", ""]), redraw())), label("Without one, it always runs." if not only else "All of them have to be true.", "dim"), left=True))

        parts.append(self._title("Do this"))
        for i, step in enumerate(one["do"]):

            def change(new: str, step: list[str] = step) -> None:
                step[0], step[1] = new, next((v for _, v in routines.VALUES.get(routines.DOES[new][1], ())), "")
                redraw()

            row = [Pick([(name, key) for key, (name, _) in routines.DOES.items()], step[0], change)]
            row += self._value(routines.DOES[step[0]][1], step[1], lambda v, step=step: put(step, 1, v))

            def up(i: int = i) -> None:
                one["do"].insert(i - 1, one["do"].pop(i))
                redraw()

            away = [button("\ue70e", up, "tool", "Earlier")] if i else []
            if len(one["do"]) > 1:
                away.append(button("\ue8bb", lambda i=i: (one["do"].pop(i), redraw()), "tool", "Take it out"))
            parts.append(self._row(row, away))
        parts.append(_line(button("\ue710  Another thing", lambda: (one["do"].append(["volume", "50"]), redraw())), left=True))

        def leave() -> None:
            self._routine = None
            redraw()

        def finished() -> dict[str, Any] | None:
            """Everything checked, or a word about what is missing."""
            value = routines.tidy(what, one["value"])
            if value is None:
                toast(self, {"time": "Type a time, like 21:30", "program": "Which program?"}.get(what, "How much? Only a number"))
                return None
            needs = []
            for name, given in only:
                good = routines.tidy(routines.ONLYS[name][1], given)
                if good is None:
                    toast(self, "From when to when? Like 9:00 - 18:00" if name == "between" else f"Something is missing at: {routines.ONLYS[name][0]}")
                    return None
                needs.append([name, good])
            does = []
            for name, given in one["do"]:
                good = routines.tidy(routines.DOES[name][1], given)
                if good is None:
                    toast(self, f"Something is missing at: {routines.DOES[name][0]}")
                    return None
                does.append([name, good])
            return one | {"name": one["name"].strip()[:40] or routines.when_words(one | {"value": value}), "value": value, "only": needs, "do": does}

        def save() -> None:
            if new := finished():
                routines.save(new, self._old)
                leave()
                toast(self, f"{new['name']} is saved")

        def test() -> None:
            if new := finished():
                routines.run(new, loud=False)
                toast(self, "Done")

        end = _line(button("Save", save, "main"), button("Try it", test), button("Cancel", leave), left=True)
        end.setContentsMargins(0, 14, 0, 0)
        parts.append(end)
        return parts

    @staticmethod
    def _row(parts: list[QWidget], last: list[QWidget] | None = None) -> QWidget:
        made = QFrame()
        made.setObjectName("card")
        line = QHBoxLayout(made)
        line.setContentsMargins(14, 9, 14, 9)
        line.setSpacing(10)
        for part in parts:
            line.addWidget(part)
        line.addStretch(1)
        for part in last or ():
            line.addWidget(part)
        made.setMinimumHeight(54)
        return made

    def _value(self: "Settings", kind: str, now: str, change: Callable[[str], Any]) -> list[QWidget]:  # type: ignore[misc]
        """What stands behind the choice: a time, a number, a program..."""
        from nebula_apps.settings import Pick

        if kind == "":
            return []
        if kind == "setup":
            names = [name for name, _ in choices.setups()]
            return [Pick([(n, n) for n in names], now, change)] if names else [label("Save one first, under My setups", "dim")]
        if kind in routines.VALUES:
            return [Pick([(t, v) for t, v in routines.VALUES[kind]], now, change)]
        if kind in ("percent", "minutes", "seconds"):
            return [_field(now, "10", 64, change), label("%" if kind == "percent" else kind)]
        if kind == "span":
            return [_field(now.replace("-", " - "), "9:00 - 18:00", 150, change)]
        if kind == "days":
            days = set(now)
            made: list[QWidget] = []

            def flip(day: str) -> None:
                if days != {day}:  # one day at least
                    days.symmetric_difference_update(day)
                change("".join(sorted(days)))
                for number, part in enumerate(made, 1):
                    mark(part, str(number) in days)

            for number in range(1, 8):
                part = button(QLocale.system().dayName(number, QLocale.FormatType.ShortFormat)[:3], lambda day=str(number): flip(day), "", QLocale.system().dayName(number))
                part.setFixedWidth(39)
                part.setStyleSheet(f"QPushButton {{ padding: 5px 0; color: #8d9abb; background: transparent; }} QPushButton[on='yes'] {{ background: {look.colors[1]}; color: #ffffff; }}")
                mark(part, str(number) in days)
                made.append(part)
            box = _line(*made)
            if room := box.layout():
                room.setSpacing(4)
            return [box]
        if kind == "time":
            return [_field(now, "21:30", 90, change)]
        if kind == "words":
            return [_field(now, "What should it say?", 300, change)]
        if kind == "network":
            field = _field(now, "Its name", 200, change)

            def here() -> None:
                if name := win.network_name():
                    field.setText(name)
                    change(name)

            return [field, button("The one I'm in", here)]
        field = _field(now, ("discord" if win.LINUX else "discord.exe") if kind == "program" else "App, file, folder or website", 230 if kind == "program" else 280, change)

        def running() -> None:
            menu = QMenu(self)
            menu.setStyleSheet(style())
            for name in sorted({row[1] for row in win.window_report() if row[1] and row[1].lower() not in ("explorer.exe", "nebula.exe", "yasb.exe")}, key=str.lower)[:24]:
                menu.addAction(name).triggered.connect(lambda _=False, name=name: (field.setText(name), change(name)))  # type: ignore[union-attr]
            menu.exec(ask.mapToGlobal(ask.rect().bottomLeft()))

        def browse() -> None:
            path, _ = QFileDialog.getOpenFileName(self, "What should open?", win.known_folder("Desktop"))
            if path:
                path = os.path.normpath(path)
                field.setText(path)
                change(path)

        ask = button("Running now", running) if kind == "program" else button("Pick a file", browse)
        return [field, ask]

