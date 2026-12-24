"""Plans: boards with lists of cards. What has to be done, what you are at, what is ready. Cards are dragged from list to list."""

import contextlib
import json
import time
from collections.abc import Callable
from datetime import date
from typing import Any

from PyQt6.QtCore import QMimeData, QPoint, Qt, QTimer
from PyQt6.QtGui import QDrag
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLineEdit, QMenu, QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import todos
from nebula_apps.look import Ask, Combo, NebulaWindow, Switch, art, button, label, look, read_json, style, toast, write_json

COLORS = ("", "#2ea0ff", "#8a5cff", "#e8447a", "#ff9d3b", "#ffd84d", "#4fd17a")
START = ("To do", "Doing", "Done")
MIME = "application/x-nebula-plan"
_last = 0
_window: "Plans | None" = None  # the open one, so that a card from the search doesn't get lost


def key() -> int:
    """A number no other card or list has."""
    global _last
    _last = max(_last + 1, int(time.time() * 1000))
    return _last


def board(name: str, lists: tuple[str, ...] = START) -> dict[str, Any]:
    return {"id": key(), "name": name, "lists": [{"id": key(), "name": one, "cards": []} for one in lists]}


def read() -> dict[str, Any]:
    """Everything, with what is broken left out."""
    found = read_json(art("plans.json"), {})
    boards = []
    for one in found.get("boards") or [] if isinstance(found, dict) else []:
        if not isinstance(one, dict) or not one.get("id"):
            continue
        lists = []
        for row in one.get("lists") or []:
            if isinstance(row, dict) and row.get("id"):
                cards = [{"text": "", "color": "", "day": "", "ticks": []} | c for c in row.get("cards") or [] if isinstance(c, dict) and c.get("id") and c.get("title")]
                lists.append({"id": row["id"], "name": str(row.get("name") or "List"), "cards": cards})
        boards.append({"id": one["id"], "name": str(one.get("name") or "Plan"), "lists": lists})
    boards = boards or [board("My plan")]
    now = found.get("now") if isinstance(found, dict) else 0
    return {"boards": boards, "now": now if any(b["id"] == now for b in boards) else boards[0]["id"]}


def add(text: str, where: str = "") -> str:
    """A card from the search: into the first list of the board you had open. Gives back its title."""
    title, day, _ = todos.understand(text)
    if not title:
        return ""
    if _window is not None:
        _window.write_now()  # what you just typed there comes first
    data = read()
    one = next(b for b in data["boards"] if b["id"] == data["now"])
    if not one["lists"]:
        one["lists"].append({"id": key(), "name": START[0], "cards": []})
    one["lists"][0]["cards"].append({"id": key(), "title": title[:200], "text": "", "color": "", "day": day, "ticks": []})
    write_json(art("plans.json"), data)
    if _window is not None:
        _window.go("")
    return title


def after(wait: int, work: Callable[[], Any]) -> None:
    """A moment later, if what it is about is still there."""

    def go() -> None:
        with contextlib.suppress(RuntimeError):
            work()

    QTimer.singleShot(wait, go)


class Card(QFrame):
    def __init__(self, home: "Plans", card: dict[str, Any]):
        super().__init__()
        self.home, self.card = home, card
        self.setObjectName("tile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.press: QPoint | None = None
        color = card["color"] or "rgba(140, 170, 230, 0.45)"
        chosen = f" border-top-color: {look.colors[0]}; border-right-color: {look.colors[0]}; border-bottom-color: {look.colors[0]};" if home.open == card["id"] else ""
        self.setStyleSheet(f"#tile {{ border-left: 4px solid {color};{chosen} }} #tile:focus {{ border-color: {look.colors[0]}; }}")
        inside = QVBoxLayout(self)
        inside.setContentsMargins(11, 8, 9, 9)
        inside.setSpacing(3)
        title = label(card["title"], "", True)
        inside.addWidget(title)
        facts, late = [], False
        if card["day"]:
            words, late = todos.day_words(card["day"])
            facts.append(words)
        if card["ticks"]:
            facts.append(f"{sum(bool(t[1]) for t in card['ticks'])} of {len(card['ticks'])}")
        if card["text"].strip():
            facts.append("notes")
        if facts:
            inside.addWidget(label(",  ".join(facts), "warn" if late and not home.last_list(card) else "dim"))

    def mousePressEvent(self, a0: Any) -> None:
        self.press = a0.position().toPoint() if a0.button() == Qt.MouseButton.LeftButton else None

    def mouseMoveEvent(self, a0: Any) -> None:
        if self.press is None or (a0.position().toPoint() - self.press).manhattanLength() < QApplication.startDragDistance():
            return
        drag, data, picture = QDrag(self), QMimeData(), self.grab()
        data.setData(MIME, str(self.card["id"]).encode())
        data.setText(self.card["title"])
        drag.setMimeData(data)
        drag.setPixmap(picture)
        drag.setHotSpot(self.press)
        self.press = None
        drag.exec(Qt.DropAction.MoveAction)

    def mouseReleaseEvent(self, a0: Any) -> None:
        if self.press is not None:
            self.press = None
            self.home.show_card(self.card["id"])

    def keyPressEvent(self, a0: Any) -> None:
        way = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}.get(a0.key())
        if a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.home.show_card(self.card["id"])
        elif way and a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.home.push(self.card["id"], *way)
        elif a0.key() == Qt.Key.Key_Delete:
            self.home.drop(self.card["id"])
        else:
            super().keyPressEvent(a0)

    def contextMenuEvent(self, a0: Any) -> None:
        self.home.menu(self.card["id"], a0.globalPos())


class List(QFrame):
    """One list. Cards fall into it where you let them go."""

    def __init__(self, home: "Plans", row: dict[str, Any]):
        super().__init__()
        self.home, self.row = home, row
        self.setObjectName("card")
        self.setFixedWidth(268)
        self.setAcceptDrops(True)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(10, 9, 6, 10)
        whole.setSpacing(7)
        top = QHBoxLayout()
        name = QLineEdit(row["name"])
        name.setStyleSheet("QLineEdit { background: transparent; border: 1px solid transparent; font-weight: 700; padding: 3px 4px; } QLineEdit:focus { border-color: rgba(140, 180, 255, 0.5); }")
        name.setToolTip("Click to change the name")
        name.editingFinished.connect(lambda: self._name(name.text()))
        top.addWidget(name, 1)
        top.addWidget(label(str(len(row["cards"])), "dim"))
        top.addWidget(button("\ue712", self._menu, "tool", "This list"))
        whole.addLayout(top)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.room = QVBoxLayout(holder)
        self.room.setContentsMargins(0, 0, 6, 0)
        self.room.setSpacing(7)
        self.cards = [Card(home, c) for c in row["cards"] if home.fits(c)]
        for card in self.cards:
            self.room.addWidget(card)
        self.room.addStretch(1)
        self.area.setWidget(holder)
        whole.addWidget(self.area, 1)
        self.field = QLineEdit()
        self.field.setPlaceholderText("Add a card, like: call Sam friday")
        self.field.returnPressed.connect(self._add)
        whole.addWidget(self.field)
        self.line = QFrame(holder)
        self.line.setStyleSheet(f"background: {look.colors[0]}; border-radius: 2px;")
        self.line.hide()

    def _name(self, text: str) -> None:
        if (text := text.strip()[:60]) and text != self.row["name"]:
            self.home.change(lambda: self.row.update(name=text), show=False)

    def _add(self) -> None:
        title, day, _ = todos.understand(self.field.text())
        if title:
            self.home.change(lambda: self.row["cards"].append({"id": key(), "title": title[:200], "text": "", "color": "", "day": day, "ticks": []}))
            self.home.focus_list(self.row["id"])

    def _menu(self) -> None:
        lists = self.home.now()["lists"]
        at = lists.index(self.row)

        def move(by: int) -> None:
            self.home.change(lambda: lists.insert(at + by, lists.pop(at)))

        menu = QMenu(self)
        menu.setStyleSheet(style())
        if at:
            menu.addAction("Move it left", lambda: move(-1))
        if at < len(lists) - 1:
            menu.addAction("Move it right", lambda: move(1))
        if self.row["cards"]:
            menu.addAction("Sort by day", lambda: self.home.change(lambda: self.row["cards"].sort(key=lambda c: c["day"] or "9999")))
            menu.addAction("Delete its cards", lambda: self.home.change(self.row["cards"].clear, "The cards are gone. Ctrl+Z brings them back"))
        menu.addSeparator()
        menu.addAction("Delete this list", lambda: self.home.change(lambda: lists.remove(self.row), "The list is gone. Ctrl+Z brings it back"))
        menu.exec(self.cursor().pos())

    # ---- dropping

    def _index(self, y: int) -> int:
        """Above which card it would go."""
        return next((i for i, card in enumerate(self.cards) if y < card.y() + card.height() / 2), len(self.cards))

    def _y(self, position: Any) -> int:
        holder = self.area.widget()
        return holder.mapFrom(self, position.toPoint()).y() if holder else 0

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasFormat(MIME) or a0.mimeData().hasText():
            a0.acceptProposedAction()

    def dragMoveEvent(self, a0: Any) -> None:
        at = self._index(self._y(a0.position()))
        y = self.cards[at].y() - 5 if at < len(self.cards) else (self.cards[-1].geometry().bottom() + 3 if self.cards else 2)
        self.line.setGeometry(0, max(0, y), self.area.viewport().width() - 6, 3)  # type: ignore[union-attr]
        self.line.show()
        self.line.raise_()
        a0.acceptProposedAction()

    def dragLeaveEvent(self, a0: Any) -> None:
        self.line.hide()

    def dropEvent(self, a0: Any) -> None:
        self.line.hide()
        shown = self._index(self._y(a0.position()))
        # With a search on, not all cards are there, so the place is looked up in the whole list
        before = self.cards[shown].card["id"] if shown < len(self.cards) else None
        data = a0.mimeData()
        if data.hasFormat(MIME):
            moved = int(bytes(data.data(MIME)).decode() or 0)
            QTimer.singleShot(0, lambda: self.home.move(moved, self.row["id"], before))
        elif text := " ".join(data.text().split())[:200]:  # words from another program become a card
            QTimer.singleShot(0, lambda: self.home.change(lambda: self.row["cards"].insert(shown, {"id": key(), "title": text, "text": "", "color": "", "day": "", "ticks": []})))
        a0.acceptProposedAction()


class Plans(NebulaWindow):
    app_name, app_code = "Plans", "\ue8a9"

    def __init__(self, rest: str = ""):
        super().__init__("Plans", (980, 640), (620, 420))
        self.data = read()
        self.undo: list[str] = []
        self.open = 0  # the card that is shown on the right
        self.setAcceptDrops(False)
        top = QHBoxLayout()
        top.setContentsMargins(14, 0, 14, 8)
        top.setSpacing(7)
        self.pick = Combo()
        self.pick.setMinimumWidth(190)
        self.pick.activated.connect(lambda index: self._board(self.pick.itemData(index)))
        top.addWidget(self.pick)
        top.addWidget(button("\ue712", self._menu, "tool", "Boards"))
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a card")
        self.find.setMaximumWidth(260)
        self.find.textChanged.connect(self.show_board)
        top.addStretch(1)
        top.addWidget(self.find)
        top.addWidget(button("New list", self._list, "main"))
        self.body.addLayout(top)
        middle = QHBoxLayout()
        middle.setContentsMargins(14, 0, 14, 14)
        middle.setSpacing(12)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        middle.addWidget(self.area, 1)
        self.side = QFrame()
        self.side.setObjectName("card")
        self.side.setFixedWidth(300)
        self.side_room = QVBoxLayout(self.side)
        self.side_room.setContentsMargins(0, 0, 0, 0)
        self.side.hide()
        middle.addWidget(self.side)
        self.body.addLayout(middle, 1)
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.setInterval(500)
        self.later.timeout.connect(self.write)
        self.lists: list[List] = []
        self.show_board()
        global _window
        _window = self

    def go(self, rest: str) -> None:
        self.write_now()
        self.data = read()  # the search may have put a card in
        self.show_board()

    # ---- what is saved

    def write(self) -> None:
        self.later.stop()
        write_json(art("plans.json"), self.data)

    def write_now(self) -> None:
        if self.later.isActive():
            self.write()

    def now(self) -> dict[str, Any]:
        return next((b for b in self.data["boards"] if b["id"] == self.data["now"]), self.data["boards"][0])

    def _keep(self) -> None:
        self.undo = [*self.undo[-39:], json.dumps(self.data)]

    def change(self, work: Callable[[], Any], said: str = "", show: bool = True) -> None:
        self._keep()
        work()
        self.write()
        if show:
            self.show_board()
        if said:
            toast(self, said)

    def back(self) -> None:
        if not self.undo:
            toast(self, "There is nothing to take back")
            return
        self.data = json.loads(self.undo.pop())
        self.write()
        self.show_board()
        self.show_card(self.open)

    def find_card(self, one: int) -> tuple[dict[str, Any], dict[str, Any]] | None:
        return next(((row, card) for row in self.now()["lists"] for card in row["cards"] if card["id"] == one), None)

    def last_list(self, card: dict[str, Any]) -> bool:
        """What is in the last list is ready, so it is never late."""
        lists = self.now()["lists"]
        return len(lists) > 1 and card in lists[-1]["cards"]

    def fits(self, card: dict[str, Any]) -> bool:
        whole = (card["title"] + " " + card["text"] + " " + " ".join(t[0] for t in card["ticks"])).lower()
        return all(word in whole for word in self.find.text().lower().split())

    # ---- moving

    def move(self, one: int, to: int, before: int | None) -> None:
        found, row = self.find_card(one), next((r for r in self.now()["lists"] if r["id"] == to), None)
        if not found or row is None or before == one:
            return

        def work() -> None:
            found[0]["cards"].remove(found[1])
            at = next((i for i, c in enumerate(row["cards"]) if c["id"] == before), len(row["cards"]))
            row["cards"].insert(at, found[1])

        self.change(work)

    def push(self, one: int, side: int, down: int) -> None:
        """With the keyboard: Ctrl and an arrow."""
        if not (found := self.find_card(one)):
            return
        lists, (row, card) = self.now()["lists"], found
        to = lists.index(row) + side
        at = row["cards"].index(card) + down
        if not 0 <= to < len(lists) or (down and not 0 <= at < len(row["cards"])):
            return
        self.change(lambda: (row["cards"].remove(card), lists[to]["cards"].insert(at if down else 0, card)))
        for made in self.lists:
            for shown in made.cards:
                if shown.card["id"] == one:
                    shown.setFocus()

    def drop(self, one: int) -> None:
        if found := self.find_card(one):
            self.change(lambda: found[0]["cards"].remove(found[1]), "The card is gone. Ctrl+Z brings it back")
            if self.open == one:
                self.show_card(0)

    def menu(self, one: int, where: QPoint) -> None:
        if not (found := self.find_card(one)):
            return
        menu = QMenu(self)
        menu.setStyleSheet(style())
        for row in self.now()["lists"]:
            if row is not found[0]:
                menu.addAction(f"Move to {row['name']}", lambda row=row: self.move(one, row["id"], None))
        menu.addSeparator()
        menu.addAction("Put it on my to-do list", lambda: self._todo(found[1]))
        menu.addAction("Delete it", lambda: self.drop(one))
        menu.exec(where)

    def _todo(self, card: dict[str, Any]) -> None:
        todos.add(card["title"])
        if card["day"] and (new := next((t for t in todos.read() if t["title"] == card["title"][:100]), None)):
            todos.set_one(new["id"], due=card["day"])
        toast(self, "It is on your to-do list")

    # ---- boards

    def _board(self, one: int) -> None:
        self.data["now"] = one
        self.write()
        self.show_card(0)
        self.show_board()

    def _menu(self) -> None:
        def new(name: str) -> None:
            made = board(name.strip()[:60] or "Plan")
            self.change(lambda: (self.data["boards"].append(made), self.data.update(now=made["id"])))
            self.show_card(0)

        def gone() -> None:
            left = [b for b in self.data["boards"] if b is not self.now()] or [board("My plan")]
            self.change(lambda: self.data.update(boards=left, now=left[0]["id"]), "The board is gone. Ctrl+Z brings it back")
            self.show_card(0)

        menu = QMenu(self)
        menu.setStyleSheet(style())
        menu.addAction("New board...", lambda: Ask(self, "A new board", "What is it for?", [("Make it", new), ("Cancel", lambda _: None)], ""))
        menu.addAction("Change its name...", lambda: Ask(self, "The name of this board", "", [("Save", lambda name: self.change(lambda: self.now().update(name=name.strip()[:60] or "Plan"))), ("Cancel", lambda _: None)], self.now()["name"]))
        menu.addAction("Copy it as text", self._copy)
        menu.addSeparator()
        menu.addAction("Delete this board...", lambda: Ask(self, f"Delete {self.now()['name']}?", "All its lists and cards go too.", [("Delete", gone), ("Keep it", None)]))
        menu.exec(self.cursor().pos())

    def _copy(self) -> None:
        lines = [f"# {self.now()['name']}"]
        for row in self.now()["lists"]:
            lines += ["", f"## {row['name']}"]
            for card in row["cards"]:
                lines.append(f"- {card['title']}" + (f" ({card['day']})" if card["day"] else ""))
                lines += [f"  - [{'x' if done else ' '}] {text}" for text, done in card["ticks"]]
        if clip := QApplication.clipboard():
            clip.setText("\n".join(lines))
        toast(self, "Copied")

    def _list(self) -> None:
        made = {"id": key(), "name": "New list", "cards": []}
        self.change(lambda: self.now()["lists"].append(made))
        if (bar := self.area.horizontalScrollBar()) is not None:
            after(30, lambda: bar.setValue(bar.maximum()))
        if self.lists and (name := self.lists[-1].findChild(QLineEdit)):
            name.setFocus()
            name.selectAll()

    def show_board(self) -> None:
        bar = self.area.horizontalScrollBar()
        at = bar.value() if bar else 0
        down = {one.row["id"]: one.area.verticalScrollBar().value() for one in self.lists}  # type: ignore[union-attr]
        self.pick.clear()
        for one in self.data["boards"]:
            self.pick.addItem(one["name"], one["id"])
        self.pick.setCurrentIndex(self.pick.findData(self.now()["id"]))
        holder = QWidget()
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 0, 0, 8)
        line.setSpacing(10)
        self.lists = [List(self, row) for row in self.now()["lists"]]
        for made in self.lists:
            line.addWidget(made)
        if not self.lists:
            line.addWidget(label("No lists yet. Click New list.", "dim"))
        line.addStretch(1)
        self.area.setWidget(holder)

        def same_place() -> None:
            if bar:
                bar.setValue(at)
            for made in self.lists:
                made.area.verticalScrollBar().setValue(down.get(made.row["id"], 0))  # type: ignore[union-attr]

        after(0, same_place)

    def focus_list(self, one: int) -> None:
        for made in self.lists:
            if made.row["id"] == one:
                made.field.setFocus()
                after(20, lambda made=made: made.area.verticalScrollBar().setValue(99999))  # type: ignore[union-attr]

    # ---- one card, on the right

    def show_card(self, one: int) -> None:
        while item := self.side_room.takeAt(0):
            if widget := item.widget():
                widget.hide()
                widget.deleteLater()
        found = self.find_card(one)
        self.open = one if found else 0
        self.side.setVisible(bool(found))
        if found:
            self._keep()  # everything typed in here is one step back
            self.side_room.addWidget(self._editor(found[1]))
        self.show_board()

    def _editor(self, card: dict[str, Any]) -> QWidget:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page = QWidget()
        room = QVBoxLayout(page)
        room.setContentsMargins(13, 10, 11, 12)
        room.setSpacing(8)

        def put(**new: Any) -> None:
            card.update(new)
            self.later.start()
            self._soon()

        top = QHBoxLayout()
        top.addWidget(label("Card", "h2"), 1)
        top.addWidget(button("\ue74d", lambda: self.drop(card["id"]), "tool", "Delete it"))
        top.addWidget(button("\ue8bb", lambda: self.show_card(0), "tool", "Close (Esc)"))
        room.addLayout(top)
        title = QLineEdit(card["title"])
        title.setMaxLength(200)
        title.textEdited.connect(lambda text: put(title=text.strip()) if text.strip() else None)
        room.addWidget(title)
        colors = QHBoxLayout()
        colors.setSpacing(6)
        for color in COLORS:
            dot = button("", lambda color=color: (put(color=color), self.show_card(card["id"])), "", "This color" if color else "No color")
            dot.setFixedSize(24, 24)
            dot.setStyleSheet(f"background: {color or 'rgba(140, 170, 230, 0.25)'}; border: {'2px solid #ffffff' if card['color'] == color else '1px solid rgba(255,255,255,0.3)'}; border-radius: 12px; padding: 0;")
            colors.addWidget(dot)
        colors.addStretch(1)
        room.addLayout(colors)
        day = QLineEdit(card["day"])
        day.setPlaceholderText("Until when? friday, in 2 weeks, 2027-01-31")
        told = label(todos.day_words(card["day"])[0] if card["day"] else "", "dim")

        def dated() -> None:
            text = day.text().strip()
            try:
                found = date.fromisoformat(text).isoformat() if text else ""
            except ValueError:
                found = todos.understand("x " + text)[1]
                if not found:
                    told.setText("Try: tomorrow, friday, in 3 days, 2027-01-31")
                    return
            day.setText(found)
            told.setText(todos.day_words(found)[0] if found else "")
            if found != card["day"]:
                put(day=found)

        day.editingFinished.connect(dated)
        room.addWidget(day)
        room.addWidget(told)
        text = QPlainTextEdit(card["text"])
        text.setPlaceholderText("Notes")
        text.setMinimumHeight(110)
        text.textChanged.connect(lambda: put(text=text.toPlainText()))
        room.addWidget(text, 1)
        room.addWidget(label("Steps", "h2"))
        for i, (words, done) in enumerate(card["ticks"]):
            line = QHBoxLayout()
            on = Switch(bool(done))
            on.changed.connect(lambda now, i=i: put(ticks=[[t, now if n == i else d] for n, (t, d) in enumerate(card["ticks"])]))
            line.addWidget(on)
            line.addWidget(label(words, "", True), 1)
            line.addWidget(button("\ue8bb", lambda i=i: (put(ticks=[t for n, t in enumerate(card["ticks"]) if n != i]), self.show_card(card["id"])), "cross", "Take it out"))
            room.addLayout(line)
        step = QLineEdit()
        step.setObjectName("step")
        step.setPlaceholderText("Add a step")

        def more() -> None:
            if words := step.text().strip()[:200]:
                put(ticks=[*card["ticks"], [words, False]])
                self.show_card(card["id"])
                if (again := self.side.findChild(QLineEdit, "step")) is not None:
                    again.setFocus()

        step.returnPressed.connect(more)
        room.addWidget(step)
        area.setWidget(page)
        return area

    def _soon(self) -> None:
        """The board follows what you type, but not with every letter."""
        if not hasattr(self, "_paint"):
            self._paint = QTimer(self)
            self._paint.setSingleShot(True)
            self._paint.setInterval(250)
            self._paint.timeout.connect(self.show_board)
        self._paint.start()

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Escape and self.open:
            self.show_card(0)
        elif a0.key() == Qt.Key.Key_Z and a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.back()
        elif a0.key() == Qt.Key.Key_F and a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.find.setFocus()
        else:
            super().keyPressEvent(a0)

    def closeEvent(self, a0: Any) -> None:
        global _window
        _window = None
        self.write_now()
        super().closeEvent(a0)
