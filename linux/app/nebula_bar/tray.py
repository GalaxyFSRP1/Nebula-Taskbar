"""The icons of running programs, the way every desktop but GNOME shows them: StatusNotifierItem."""

import logging
import os
import threading
from typing import Any

from PyQt6.QtCore import QObject, QPoint, pyqtSignal
from PyQt6.QtGui import QIcon, QImage, QPixmap
from PyQt6.QtWidgets import QMenu

from nebula_bar import bus, programs

log = logging.getLogger("nebula")
WATCHER, SPOT, ITEM = "org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", "org.kde.StatusNotifierItem"
MENU = "com.canonical.dbusmenu"
PROPS = "org.freedesktop.DBus.Properties"


class Item:
    def __init__(self, key: str):
        self.key = key
        self.who, _, path = key.partition("/")
        self.path = "/" + path if path else "/StatusNotifierItem"
        self.facts: dict[str, Any] = {}

    @property
    def title(self) -> str:
        tip = self.facts.get("ToolTip")
        said = tip[2] if isinstance(tip, (tuple, list)) and len(tip) > 2 and tip[2] else ""
        return str(self.facts.get("Title") or said or self.facts.get("Id") or "Program")

    def icon(self) -> QIcon:
        urgent = self.facts.get("Status") == "NeedsAttention"
        for front in ("AttentionIcon", "Icon") if urgent else ("Icon",):
            name = str(self.facts.get(front + "Name") or "")
            if name:
                folder = str(self.facts.get("IconThemePath") or "")
                if folder and not name.startswith("/"):
                    for path, _, files in os.walk(folder):
                        for end in (".svg", ".png"):
                            if name + end in files:
                                return QIcon(os.path.join(path, name + end))
                made = programs.named(name)
                if not made.isNull():
                    return made
            pictures = self.facts.get(front + "Pixmap")
            if isinstance(pictures, list) and pictures:
                wide, high, data = max(pictures, key=lambda p: p[0])
                data = bytes(data)
                if wide > 0 and high > 0 and len(data) >= wide * high * 4:
                    # They come as A, R, G, B, the wrong way round for this processor
                    swapped = bytearray(len(data))
                    swapped[0::4], swapped[1::4], swapped[2::4], swapped[3::4] = data[3::4], data[2::4], data[1::4], data[0::4]
                    return QIcon(QPixmap.fromImage(QImage(bytes(swapped), wide, high, wide * 4, QImage.Format.Format_ARGB32).copy()))
        return programs.icon_for(None, self.title)


class Tray(QObject):
    changed = pyqtSignal()
    _asked = pyqtSignal(object)

    def __init__(self) -> None:
        super().__init__()
        self.items: dict[str, Item] = {}
        self._known: list[str] = []  # when we are the one who keeps the list
        self._asked.connect(lambda call: call())
        threading.Thread(target=self._start, daemon=True).start()

    def shown(self) -> list[Item]:
        return [i for i in self.items.values() if i.facts and i.facts.get("Status") != "Passive"]

    def _start(self) -> None:
        try:
            line = bus.session()
            if not line.has(WATCHER):
                self._watch(line)
            line.hear(self._came, SPOT, WATCHER, "StatusNotifierItemRegistered")
            line.hear(self._went, SPOT, WATCHER, "StatusNotifierItemUnregistered")
            line.hear(self._news, "", ITEM)
            line.hear(self._owner, "", "org.freedesktop.DBus", "NameOwnerChanged")
            me = f"org.kde.StatusNotifierHost-{os.getpid()}"
            line.own(me)
            line.call(WATCHER, SPOT, WATCHER, "RegisterStatusNotifierHost", "s", me)
            for key in line.get(WATCHER, SPOT, WATCHER, "RegisteredStatusNotifierItems", []) or []:
                self._add(str(key))
        except (bus.Gone, OSError):
            log.info("No icons of running programs", exc_info=True)

    # ---- the list, when the desktop has none

    def _watch(self, line: bus.Bus) -> None:
        if not line.own(WATCHER):
            return

        def add(who: str, what: str) -> None:
            key = what if what.startswith(":") else who + (what if what.startswith("/") else "/StatusNotifierItem")
            if key not in self._known:
                self._known.append(key)
                line.tell(SPOT, WATCHER, "StatusNotifierItemRegistered", "s", key)
                self._add(key)

        facts = {"RegisteredStatusNotifierItems": lambda: ("as", list(self._known)), "IsStatusNotifierHostRegistered": lambda: ("b", True), "ProtocolVersion": lambda: ("i", 0)}
        line.serve(SPOT, WATCHER, RegisterStatusNotifierItem=add, RegisterStatusNotifierHost=lambda _w, _n: None)
        line.serve(SPOT, PROPS, Get=lambda _w, _f, name: ("v", (facts[name](),)), GetAll=lambda _w, _f: ("a{sv}", ({k: v() for k, v in facts.items()},)))
        line.tell(SPOT, WATCHER, "StatusNotifierHostRegistered")

    def _came(self, _s: str, _p: str, _n: str, body: Any) -> None:
        self._later(lambda: self._add(str(body[0])))

    def _went(self, _s: str, _p: str, _n: str, body: Any) -> None:
        self._drop(str(body[0]))

    def _owner(self, _s: str, _p: str, _n: str, body: Any) -> None:
        if not body[2]:
            for key in [k for k in list(self.items) if k.split("/")[0] == body[0]]:
                self._drop(key)

    def _drop(self, key: str) -> None:
        if key in self._known:
            self._known.remove(key)
            try:
                bus.session().tell(SPOT, WATCHER, "StatusNotifierItemUnregistered", "s", key)
            except (bus.Gone, OSError):
                pass
        if self.items.pop(key, None):
            self.changed.emit()

    def _news(self, sender: str, _p: str, _n: str, _b: Any) -> None:
        def work() -> None:
            for item in list(self.items.values()):
                if item.who == sender or item.who not in (sender,) and not item.who.startswith(":"):
                    self._read(item)

        self._later(work)

    @staticmethod
    def _later(call: Any) -> None:
        # The thread that reads the bus can't wait for an answer from it
        threading.Thread(target=call, daemon=True).start()

    def _add(self, key: str) -> None:
        if key not in self.items:
            self.items[key] = Item(key)
        self._read(self.items[key])

    def _read(self, item: Item) -> None:
        try:
            item.facts = bus.session().all(item.who, item.path, ITEM)
        except (bus.Gone, OSError):
            item.facts = {}
        self.changed.emit()

    # ---- clicks

    def click(self, item: Item, spot: QPoint, right: bool = False) -> None:
        menu = str(item.facts.get("Menu") or "")
        if menu and menu != "/NO_DBUSMENU" and (right or item.facts.get("ItemIsMenu")):
            self._menu(item, menu, spot)
            return

        def work() -> None:
            line = bus.session()
            try:
                line.call(item.who, item.path, ITEM, "ContextMenu" if right else "Activate", "ii", spot.x(), spot.y())
            except (bus.Gone, OSError):
                if not right and menu:
                    self._menu(item, menu, spot)

        self._later(work)

    def scroll(self, item: Item, by: int) -> None:
        def work() -> None:
            try:
                bus.session().call(item.who, item.path, ITEM, "Scroll", "is", by, "vertical")
            except (bus.Gone, OSError):
                pass

        self._later(work)

    def _menu(self, item: Item, path: str, spot: QPoint) -> None:
        def work() -> None:
            line = bus.session()
            try:
                line.call(item.who, path, MENU, "AboutToShow", "i", 0, timeout=1.5)
            except (bus.Gone, OSError):
                pass
            try:
                _, tree = line.call(item.who, path, MENU, "GetLayout", "iias", 0, -1, [])
            except (bus.Gone, OSError):
                log.info("%s has no menu", item.title)
                return
            self._asked.emit(lambda: self._open(item, path, tree, spot))

        self._later(work)

    def _open(self, item: Item, path: str, tree: Any, spot: QPoint) -> None:
        from nebula_apps.look import style

        menu = QMenu()
        menu.setStyleSheet(style())
        self._fill(menu, item, path, tree)
        if not menu.isEmpty():
            menu.exec(QPoint(spot.x(), spot.y() - menu.sizeHint().height() - 8))

    def _fill(self, menu: QMenu, item: Item, path: str, tree: Any) -> None:
        for child in tree[2]:
            number, facts, below = child[1] if isinstance(child[0], str) else child
            facts = {k: bus.plain(v) for k, v in facts.items()}
            if facts.get("visible") is False:
                continue
            if facts.get("type") == "separator":
                menu.addSeparator()
                continue
            text = str(facts.get("label") or "").replace("__", "\0").replace("_", "").replace("\0", "_")
            if below or facts.get("children-display") == "submenu":
                self._fill(menu.addMenu(text), item, path, (number, facts, below))  # type: ignore[arg-type]
                continue
            action = menu.addAction(text)
            assert action
            action.setEnabled(facts.get("enabled") is not False)
            if facts.get("toggle-type"):
                action.setCheckable(True)
                action.setChecked(facts.get("toggle-state") == 1)
            if name := facts.get("icon-name"):
                action.setIcon(programs.named(str(name)))
            action.triggered.connect(lambda _=False, n=number: self._chosen(item, path, n))

    def _chosen(self, item: Item, path: str, number: int) -> None:
        def work() -> None:
            import time

            try:
                bus.session().call(item.who, path, MENU, "Event", "isvu", number, "clicked", ("s", ""), int(time.time()) & 0xFFFFFFFF)
            except (bus.Gone, OSError):
                log.info("%s did not listen", item.title)

        self._later(work)


_tray: Tray | None = None


def tray() -> Tray:
    global _tray
    if _tray is None:
        _tray = Tray()
    return _tray
