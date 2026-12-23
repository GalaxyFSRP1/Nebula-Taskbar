"""The page of the Settings app with all shortcuts."""

import os
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLineEdit, QMenu, QVBoxLayout, QWidget

from nebula_apps import extras, keys, win
from nebula_apps.look import Ask, NebulaWindow, button, dark, label, look, style, toast
from nebula_apps.pages import Row
from nebula_apps.routine_page import _field, _line

if TYPE_CHECKING:
    from nebula_apps.settings import Settings

WHY = {
    "taken": "Another program uses these keys too. They work, but not while a program that runs as administrator is in front.",
    "twice": "Something else has the same keys, so these do nothing. Pick others.",
    "wrong": "These keys can't be used. Pick others.",
    "off": "Switched off.",
}


class KeyAsk(QWidget):
    """Press the keys you want. Nothing else hears them while this is open."""

    came = pyqtSignal(object, int)

    def __init__(self, over: QWidget, title: str, but: tuple[str, str], done: Callable[[str], Any], more: list[tuple[str, Callable[[], Any]]] | None = None):
        super().__init__(over)
        self.setGeometry(over.rect())
        self.but, self.done, self.keys = but, done, ""
        middle = QVBoxLayout(self)
        middle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card = QFrame()
        card.setObjectName("ask")
        card.setFixedWidth(460)
        r, g, b = dark(look.colors[0], 0.075)
        card.setStyleSheet(f"#ask {{ background: rgb({r}, {g}, {b}); border: 1px solid {look.colors[0]}; border-radius: 12px; }}")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(22, 18, 22, 18)
        inside.setSpacing(12)
        inside.addWidget(label(title, "big", True))
        self.shown = label("Press the keys", "h1")
        self.shown.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.shown.setMinimumHeight(64)
        inside.addWidget(self.shown)
        self.note = label("Like Ctrl+Alt+K. Hold them all, then let go.", "dim", True)
        self.note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note.setMinimumHeight(38)
        inside.addWidget(self.note)
        row = QHBoxLayout()
        for name, action in more or []:
            row.addWidget(button(name, lambda action=action: self.leave(action)))
        row.addStretch(1)
        self.use = button("Use these", self.take, "main")
        self.use.setEnabled(False)
        row.addWidget(self.use)
        row.addWidget(button("Cancel", self.leave))
        inside.addLayout(row)
        middle.addWidget(card)
        self.came.connect(self._show, Qt.ConnectionType.QueuedConnection)
        self.catch = win.KeyCatch(int(over.window().winId()), self.pressed)
        self.catch.on()
        # The helper sets its own keyboard hook again now and then, and the last one goes first
        self.renew = QTimer(self)
        self.renew.setInterval(1500)
        self.renew.timeout.connect(self.catch.on)
        self.renew.start()
        self.destroyed.connect(lambda *_, catch=self.catch: catch.off())
        self.show()
        self.raise_()
        self.setFocus()

    def pressed(self, held: set[str], vk: int) -> None:
        # Out of the keyboard hook at once: Windows does not wait long for it
        self.came.emit(set(held), vk)

    def _show(self, held: set[str], vk: int) -> None:
        if not held and vk == 0x1B:
            self.leave()
        elif not held and vk == 0x0D and self.use.isEnabled():
            self.take()
        elif not vk:
            if held and not self.keys:
                self.shown.setText("+".join(keys.said(m) for m in keys.ORDER if m in held) + "+")
            elif not self.keys:
                self.shown.setText("Press the keys")
        else:
            self.propose(keys.combo(held, vk))

    def propose(self, now: str) -> None:
        self.keys = now
        self.shown.setText(keys.said(now) or "?")
        why = keys.refused(now) if now else "This key can't be used."
        other = None if why else keys.used(now, self.but)
        if other and other[0] == "switch":
            why = f"These open {other[1].title}. Switch that off in Settings > Extras first."
        self.use.setEnabled(not why)
        self.use.setText("Use them anyway" if other and not why else "Use these")
        self.note.setText(why or (f"Now used for {other[1].title}. That one {'loses its keys' if other[0] == 'bar' else 'will be removed'}." if other else "These are free."))

    def take(self) -> None:
        now = self.keys
        self.leave(lambda: self.done(now))

    def leave(self, action: Callable[[], Any] | None = None) -> None:
        self.renew.stop()
        self.catch.off()
        self.hide()
        self.deleteLater()
        if action:
            action()

    def keyPressEvent(self, a0: Any) -> None:
        a0.accept()

    def mousePressEvent(self, a0: Any) -> None:
        a0.accept()


class KeyParts(NebulaWindow):
    _key: keys.Key | None = None  # the one of yours that is being made or changed
    _keys_seen: Any = None

    def _part_keys(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        if self._key:
            return self._edit_key(self._key)
        self._keys_seen = keys.stamp()
        bar, own = keys.bar(), keys.own()
        parts: list[QWidget] = []

        def new() -> None:
            self._key = keys.Key("", "", "", what="nebula:shot")
            self.again()

        parts.append(card("A new shortcut", "For an app, a website, or anything the taskbar can do.", button("Add one", new, "main")))
        if own and not any(k.state for k in own):
            parts.append(card("The helper is not running", "Without it, your own shortcuts do nothing.", button("Start it", lambda: (extras.repair("helper"), toast(self, "Starting it...")))))
        silent = [k for k in (*bar, *own) if k.state in ("twice", "wrong")]
        if silent:
            parts.append(label("One of them can't work now. It is marked below." if len(silent) == 1 else f"{len(silent)} of them can't work now. They are marked below.", "dim", True))
        for title, kind, every in (("Your PC", "own", own), ("The bar", "bar", bar)):
            parts.append(self._title(title))
            for one in every:
                chip = button(keys.said(one.keys) or "None", lambda one=one, kind=kind: self._ask_keys(kind, one), tip="Click to pick other keys")
                chip.setMinimumWidth(150)
                more: QWidget = chip
                if kind == "own":
                    dots = button("\ue712", lambda one=one: self._key_menu(one), "tool", "More")
                    more = _line(chip, dots)
                parts.append(card(one.title, WHY.get(one.state, ""), more, "\ue7ba" if one.state in ("twice", "wrong") else ""))

        def back() -> None:
            def do() -> None:
                keys.reset_bar()
                self.again()

            Ask(self, "The first keys again?", "For everything under The bar. Your own shortcuts stay.", [("Put them back", do), ("Cancel", None)])

        parts.append(self._title("All of them"))
        parts.append(card("The bar's first keys again", "", button("Put them back", back)))
        parts.append(card("As a text file", "The ones under Your PC, for when you like typing better.", button("Open", lambda: win.open_it("notepad.exe", '"' + keys._file() + '"'))))
        self._watch_keys()
        return parts

    def _watch_keys(self: "Settings") -> None:  # type: ignore[misc]
        """The bar and the helper need a moment to say whether new keys work."""

        def look_again() -> None:
            if self.now != "shortcuts" or self._key or self.find.text() or self.findChildren(KeyAsk) or self.findChildren(Ask) or not self.isVisible():
                return
            if keys.stamp() != self._keys_seen:
                self.again()

        timer = getattr(self, "_keys_timer", None)
        if timer is None:
            timer = self._keys_timer = QTimer(self)
            timer.setInterval(1000)
            timer.timeout.connect(look_again)
        timer.start()

    def _ask_keys(self: "Settings", kind: str, one: keys.Key) -> None:  # type: ignore[misc]
        def done(now: str) -> None:
            keys.give(now, kind, one)
            self.again()
            toast(self, f"{keys.said(now)}: {one.title}")

        more: list[tuple[str, Callable[[], Any]]] = []
        if kind == "bar" and one.keys:
            more.append(("Switch it off", lambda: (keys.set_bar(one.name, ""), self.again())))
        elif kind == "bar":
            start = keys._config().get(one.name, ("", ""))[0]
            more.append((f"Back to {keys.said(start)}", lambda: (keys.give(start, kind, one), self.again())))
        KeyAsk(self, one.title, (kind, one.name), done, more)

    def _key_menu(self: "Settings", one: keys.Key) -> None:  # type: ignore[misc]
        menu = QMenu(self)
        menu.setStyleSheet(style())

        def change() -> None:
            self._key = one
            self.again()

        def drop() -> None:
            Ask(self, f"Remove \u201c{one.title}\u201d?", f"{keys.said(one.keys)} will do nothing anymore.", [("Remove it", lambda: (keys.drop_own(one.name), self.again())), ("Cancel", None)])

        menu.addAction("Change what it does", change)
        menu.addAction("Remove", drop)
        spot = self.sender()
        menu.popup(spot.mapToGlobal(spot.rect().bottomLeft()) if isinstance(spot, QWidget) else self.cursor().pos())

    # ------------------------------------------------ making one

    def _edit_key(self: "Settings", one: keys.Key) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        every = [*keys.things(), ("Something of your own...", "open"), ("Type words for me", "type")]
        known = {what for _, what in every}
        way = one.what if one.what in known else "type" if one.what.startswith("@type") else "open"

        def pick(what: str) -> None:
            if one.title in ("", keys.describe(one.what)):
                one.title = ""
            one.what = "" if what == "open" else "@type " if what == "type" else what
            self.again()

        parts: list[QWidget] = [self._title("Change this shortcut" if one.name else "A new shortcut"), card("What it does", "", Pick(every, way, pick))]
        if way == "open":

            def typed(text: str) -> None:
                text = text.strip().strip('"')
                one.what = f'"{text}"' if " " in text and os.path.exists(os.path.expandvars(text)) else text
                ready()

            def browse() -> None:
                path, _ = QFileDialog.getOpenFileName(self, "What should open?", win.known_folder("Desktop"))
                if path:
                    typed(os.path.normpath(path))
                    self.again()

            parts.append(card("Which one?", "", _line(_field(one.what.strip('"'), "App, file, folder or website", 330, typed), button("Pick a file", browse))))
        elif way == "type":

            def words(text: str) -> None:
                one.what = "@type " + text
                ready()

            parts.append(card("Which words?", "Like an address or an answer you use a lot. Not for passwords: they are in a normal text file.", _field(one.what[6:], "Thanks, talk to you later!", 330, words)))

        def name(text: str) -> None:
            one.title = text

        title = QLineEdit(one.title if one.title != keys.describe(one.what) else "")
        title.setPlaceholderText(keys.describe(one.what) if one.what.strip() not in ("", "@type") else "Name")
        title.setFixedWidth(250)
        title.textEdited.connect(name)
        parts.append(card("What it is called", "", title))

        def ask() -> None:
            def done(now: str) -> None:
                one.keys = now
                self.again()

            KeyAsk(self, one.title or keys.describe(one.what) or "A new shortcut", ("own", one.name), done)

        chip = button(keys.said(one.keys) or "Pick the keys", ask)
        chip.setMinimumWidth(150)
        parts.append(card("Keys", "", chip))

        def leave() -> None:
            self._key = None
            self.again()

        def save() -> None:
            self._key = None
            keys.give(one.keys, "own", one)
            self.again()
            toast(self, f"{keys.said(one.keys)} works in a moment")

        keep = button("Save", save, "main")

        def ready() -> None:
            keep.setEnabled(bool(one.keys and one.what.strip() not in ("", "@type")))

        ready()
        parts.append(_line(keep, button("Cancel", leave), left=True))
        return parts
