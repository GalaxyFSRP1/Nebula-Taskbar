"""All programs, the search, all windows at once, and pictures of the windows of one program."""

import logging
import os
import threading
import time
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QPoint, QRect, QRectF, QSize, QTimer, Qt
from PyQt6.QtGui import QColor, QFontMetrics, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QApplication, QGridLayout, QLineEdit, QMenu, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, art, button, glyph_icon, label, look, mark, paint_back, read_json, style, write_json
from nebula_bar import programs
from nebula_bar.desk import desk
from nebula_bar.popups import Popup, line, scroll, unhook

log = logging.getLogger("nebula")

GROUPS = (
    ("Internet", ("Network", "WebBrowser", "Email", "Chat")), ("Games", ("Game",)), ("Office", ("Office",)), ("Pictures", ("Graphics", "Photography")),
    ("Music and video", ("AudioVideo", "Audio", "Video")), ("Coding", ("Development",)), ("Learning", ("Education", "Science")),
    ("System", ("System", "Settings", "PackageManager", "Monitor")), ("Tools", ("Utility", "Accessibility")),
)  # fmt: skip


def group_of(program: Any) -> str:
    if program.id.startswith("nebula-"):
        return "NebulaMapper"
    return next((name for name, kinds in GROUPS if any(k in program.groups for k in kinds)), "Other")


def started(program: Any) -> None:
    """How often, for the order in the search."""
    counts = read_json(art("used.json"), {})
    counts[program.id] = int(counts.get(program.id) or 0) + 1
    write_json(art("used.json"), counts)


class Grid(QWidget):
    """Painted instead of made of buttons, so that three hundred programs open at once."""

    CELL = (104, 100)

    def __init__(self, open_it: Callable[[Any], None], menu: Callable[[Any, QPoint], None]):
        super().__init__()
        self.open_it, self.menu = open_it, menu
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.items: list[tuple[str, list[Any]]] = []
        self.spots: list[tuple[QRect, Any]] = []
        self.heads: list[tuple[int, str]] = []
        self.over = -1
        self._pictures: dict[str, QPixmap] = {}

    def show_these(self, items: list[tuple[str, list[Any]]]) -> None:
        self.items = items
        self.over = 0 if len(items) == 1 and not items[0][0] and items[0][1] else -1
        self.place()

    def place(self) -> None:
        wide, tall = self.CELL
        count = max(1, self.width() // wide)
        gap = (self.width() - count * wide) // 2
        y = 0
        self.spots, self.heads = [], []
        for name, all_ in self.items:
            if not all_:
                continue
            if name:
                self.heads.append((y, name))
                y += 30
            for i, one in enumerate(all_):
                self.spots.append((QRect(gap + i % count * wide, y + i // count * tall, wide, tall), one))
            y += (len(all_) + count - 1) // count * tall + 6
        self.setMinimumHeight(y)
        self.update()

    def resizeEvent(self, a0: Any) -> None:
        self.place()

    def step(self, by: int, down: int = 0) -> None:
        if not self.spots:
            return
        if self.over < 0:
            self.over = 0
        elif down:
            here = self.spots[self.over][0]
            rest = [(abs(r.center().y() - here.center().y()) * 10 + abs(r.center().x() - here.center().x()), i) for i, (r, _) in enumerate(self.spots) if (r.y() > here.y() if down > 0 else r.y() < here.y())]
            if rest:
                self.over = min(rest)[1]
        else:
            self.over = max(0, min(len(self.spots) - 1, self.over + by))
        self.update()

    def _at(self, spot: QPoint) -> int:
        return next((i for i, (room, _) in enumerate(self.spots) if room.contains(spot)), -1)

    def mouseMoveEvent(self, a0: Any) -> None:
        now = self._at(a0.position().toPoint())
        if now != self.over:
            self.over = now
            self.setCursor(Qt.CursorShape.PointingHandCursor if now >= 0 else Qt.CursorShape.ArrowCursor)
            self.setToolTip(self.spots[now][1].about if now >= 0 else "")
            self.update()

    def leaveEvent(self, a0: Any) -> None:
        self.over = -1
        self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        if (i := self._at(a0.position().toPoint())) >= 0:
            if a0.button() == Qt.MouseButton.RightButton:
                self.menu(self.spots[i][1], a0.globalPosition().toPoint())
            else:
                self.open_it(self.spots[i][1])

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        see = a0.rect()
        small, bold = self.font(), self.font()
        small.setPixelSize(12)
        bold.setPixelSize(13)
        bold.setBold(True)
        paint.setFont(bold)
        paint.setPen(QColor(SOFT))
        for y, name in self.heads:
            paint.drawText(QRect(8, y, self.width(), 26), Qt.AlignmentFlag.AlignVCenter, name)
        paint.setFont(small)
        measure = QFontMetrics(small)
        for i, (room, one) in enumerate(self.spots):
            if not room.intersects(see):
                continue
            if i == self.over:
                back = QColor(look.colors[0])
                back.setAlpha(56)
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(back)
                paint.drawRoundedRect(room.adjusted(3, 2, -3, -2), 11, 11)
            if one.id not in self._pictures:
                self._pictures[one.id] = programs.picture(programs.icon_for(one), 46, self.devicePixelRatioF())
            paint.drawPixmap(room.center().x() - 23, room.y() + 12, self._pictures[one.id])
            paint.setPen(QColor(TEXT))
            paint.drawText(QRect(room.x() + 6, room.y() + 64, room.width() - 12, 30), int(Qt.AlignmentFlag.AlignHCenter), measure.elidedText(one.name, Qt.TextElideMode.ElideRight, room.width() - 12))


class Drawer(Popup):
    wide, tall = 860, 600
    title = "All programs"
    sky = "panel-wide.png"
    middle = True

    def build(self) -> None:
        self.text = QLineEdit()
        self.text.setPlaceholderText("Find a program")
        self.text.setFixedWidth(280)
        self.groups = button("Groups", self._flip, "chip", "In groups, or from A to Z")
        self.head("All programs", self.groups, self.text)
        self.grid = Grid(self.start, self._menu)
        self.area = scroll(self.grid)
        self.page.addWidget(self.area, 1)
        self.grouped = bool(win.reg_get(win.OWN_KEY, "DrawerGroups", 1))
        self.text.textChanged.connect(self.fill)
        self.text.returnPressed.connect(self._first)
        self.fill()
        self.text.setFocus()

    def _flip(self) -> None:
        self.grouped = not self.grouped
        win.reg_set(win.OWN_KEY, "DrawerGroups", int(self.grouped))
        self.fill()

    def fill(self) -> None:
        mark(self.groups, self.grouped)
        text = self.text.text().strip()
        all_ = programs.shown()
        hidden = read_json(art("hidden.json"), {}).get("hidden") or []
        if text:
            self.grid.show_these([("", [p for _, p in found_programs(text)])])
            return
        all_ = [p for p in all_ if p.id not in hidden]
        if not self.grouped:
            self.grid.show_these([("A to Z", all_)])
            return
        counts = read_json(art("used.json"), {})
        often = sorted((p for p in all_ if counts.get(p.id)), key=lambda p: -counts[p.id])[:8]
        rows = [("Used often", often)] if len(often) > 2 else []
        for name in ("NebulaMapper", *(g for g, _ in GROUPS), "Other"):
            rows.append((name, [p for p in all_ if group_of(p) == name]))
        self.grid.show_these(rows)

    def _first(self) -> None:
        if self.grid.spots:
            self.start(self.grid.spots[max(0, self.grid.over)][1])

    def start(self, program: Any) -> None:
        self.leave()
        started(program)
        programs.launch(program)

    def _menu(self, program: Any, spot: QPoint) -> None:
        from nebula_bar import parts

        menu = QMenu(self)
        menu.setStyleSheet(style())
        for name, command in program.actions[:8]:
            menu.addAction(name).triggered.connect(lambda _=False, c=command: (self.leave(), programs.launch(program, c)))  # type: ignore[union-attr]
        if program.actions:
            menu.addSeparator()
        pinned = program.id in parts.pins()
        menu.addAction("Take off the bar" if pinned else "Keep on the bar").triggered.connect(lambda: parts.set_pins([p for p in parts.pins() if p != program.id] if pinned else [*parts.pins(), program.id]))  # type: ignore[union-attr]
        hidden = read_json(art("hidden.json"), {}).get("hidden") or []

        def hide() -> None:
            write_json(art("hidden.json"), {"hidden": [h for h in hidden if h != program.id] if program.id in hidden else [*hidden, program.id]})
            self.fill()

        menu.addAction("Show it here again" if program.id in hidden else "Hide it here").triggered.connect(hide)  # type: ignore[union-attr]
        menu.addAction("Show the file").triggered.connect(lambda: (self.leave(), win.open_it(os.path.dirname(program.file))))  # type: ignore[union-attr]
        menu.exec(spot)
        menu.deleteLater()

    def keyPressEvent(self, a0: Any) -> None:
        key = a0.key()
        if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            self.grid.step(0, 1 if key == Qt.Key.Key_Down else -1)
        elif key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.grid.step(1 if key == Qt.Key.Key_Tab else -1)
        else:
            super().keyPressEvent(a0)
            return
        if self.grid.over >= 0:
            room = self.grid.spots[self.grid.over][0]
            self.area.ensureVisible(room.center().x(), room.center().y(), 0, 70)

    def focusNextPrevChild(self, next: bool) -> bool:
        return False


# ------------------------------------------------ search


def found_programs(text: str) -> list[tuple[int, Any]]:
    words = text.lower().split()
    counts = read_json(art("used.json"), {})
    found = []
    for program in programs.shown():
        name = program.name.lower()
        here, more = name.replace("-", " ").split(), (program.words + " " + program.about).lower().replace(";", " ").split()
        score = 0
        for word in words:
            if name.startswith(word):
                score += 12
            elif any(h.startswith(word) for h in here):
                score += 8
            elif len(word) > 2 and word in name:
                score += 5
            elif len(word) > 2 and any(m.startswith(word) for m in more):
                score += 2
            else:
                break
        else:
            found.append((score * 100 - len(name) + min(60, int(counts.get(program.id) or 0) * 4), program))
    # The way people shorten names: vsc for Visual Studio Code
    if len(words) == 1 and 2 <= len(words[0]) <= 5:
        there = {p.id for _, p in found}
        found += [(300, p) for p in programs.shown() if p.id not in there and "".join(w[0] for w in p.name.lower().split() if w).startswith(words[0])]
    return sorted(found, key=lambda item: -item[0])


class _Files:
    """The names of your files, looked up in the background and kept for a few minutes."""

    def __init__(self) -> None:
        self.names: list[tuple[str, str]] = []
        self.when = 0.0
        self.busy = False

    def look(self) -> None:
        if self.busy or time.monotonic() - self.when < 300 and self.when:
            return
        self.busy = True
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self) -> None:
        found: list[tuple[str, str]] = []
        home = os.path.expanduser("~")
        skip = {"node_modules", "__pycache__", "venv", "target", "build", "snap", "steamapps", "go"}
        try:
            for folder, inside, names in os.walk(home):
                inside[:] = [i for i in inside if not i.startswith(".") and i not in skip]
                if folder[len(home) :].count("/") >= 7:
                    inside.clear()
                found += [(n.lower(), os.path.join(folder, n)) for n in inside + names if not n.startswith(".")]
                if len(found) > 120_000:
                    break
                time.sleep(0)
        except OSError:
            pass
        self.names, self.when, self.busy = found, time.monotonic(), False

    def find(self, text: str) -> list[str]:
        words = text.lower().split()
        found = []
        for name, path in self.names:
            if all(w in name for w in words):
                found.append(((0 if name.startswith(words[0]) else 1, path.count("/"), len(name)), path))
                if len(found) > 3000:
                    break
        return [p for _, p in sorted(found)[:5]]


_files = _Files()


class Search(Popup):
    wide = 640
    title = "Search"
    sky = "panel-search.png"
    middle = True
    ROW = 52

    def build(self) -> None:
        self.text = QLineEdit()
        self.text.setPlaceholderText("Programs, files, settings, sums, or > for a command")
        self.text.setStyleSheet("font-size: 18px; padding: 10px 14px;")
        self.page.addWidget(self.text)
        self.rows = _Rows(self.go)
        self.page.addWidget(self.rows)
        self.hint = label("remind 10 min tea      12 * 4,5      ? for the web", "line2")
        self.page.addWidget(self.hint)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(40)
        self.wait.timeout.connect(self.fill)
        self.text.textChanged.connect(lambda _t: self.wait.start())
        self.text.returnPressed.connect(self._enter)
        self.text.setFocus()
        _files.look()
        self.fill()

    def sit(self) -> None:
        """In the upper middle, where it doesn't jump when the list grows."""
        bar = self._anchor[0]
        if bar is None:
            return
        self.rows.setVisible(bool(self.rows.items))
        if under := self.layout():
            under.activate()
            self.setFixedHeight(under.sizeHint().height())
        room = bar.on.geometry()
        x = room.center().x() - self.width() // 2
        y = room.y() + max(40, round(room.height() * 0.2))
        if self._native:
            self.setGeometry(x, y, self.width(), self.height())
            host = self._native_host or getattr(desk(), "host", None)
            if host is not None and hasattr(host, "move_popup"):
                host.move_popup(self)
        else:
            self.move(x, y)

    def _enter(self) -> None:
        if self.wait.isActive():
            self.wait.stop()
            self.fill()
        self.go(self.rows.at)

    def go(self, number: int) -> None:
        if 0 <= number < len(self.rows.items):
            call = self.rows.items[number][3]
            if call is None:
                return
            stays = call()
            if stays == "stay":
                self.fill()
            else:
                self.leave()

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.rows.step(1 if a0.key() in (Qt.Key.Key_Down, Qt.Key.Key_Tab) else -1)
        else:
            super().keyPressEvent(a0)

    def focusNextPrevChild(self, next: bool) -> bool:
        return False

    def fill(self) -> None:
        text = self.text.text().strip()
        try:
            found = self._find(text) if text else self._start()
        except Exception:
            log.exception("The search did not work")
            found = []
        self.rows.show_these(found[:8])
        self.fresh()

    @staticmethod
    def _start() -> list[tuple[Any, str, str, Any]]:
        counts = read_json(art("used.json"), {})
        every = programs.every()
        often = [every[k] for k in sorted(counts, key=lambda k: -counts[k]) if k in every][:5]
        return [(programs.icon_for(p), p.name, p.about, lambda p=p: (started(p), programs.launch(p))) for p in often]

    def _find(self, text: str) -> list[tuple[Any, str, str, Any]]:
        from urllib.parse import quote_plus

        web = lambda words: win.open_it("https://duckduckgo.com/?q=" + quote_plus(words))  # noqa: E731
        if text.startswith(">"):
            command = text[1:].strip()
            return [(glyph_icon("\ue756"), command or "Type a command", "Runs it in a terminal", (lambda: win.terminal(os.path.expanduser("~"), command)) if command else None)]
        if text.startswith("?"):
            words = text[1:].strip()
            return [(glyph_icon("\ue774"), words or "Type what you look for", "On the web", (lambda: web(words)) if words else None)]
        found: list[tuple[int, tuple[Any, str, str, Any]]] = []
        if sum_ := _sum(text):
            found.append((3000, (glyph_icon("\ue8ef"), sum_, "Enter copies it", lambda: QApplication.clipboard().setText(sum_))))  # type: ignore[union-attr]
        for score, p in found_programs(text)[:6]:
            found.append((score, (programs.icon_for(p), p.name, p.about, lambda p=p: (started(p), programs.launch(p)))))
        words = text.lower().split()
        for window in desk().windows:
            if all(w in window.title.lower() for w in words):
                found.append((620, (programs.icon_of(window), window.title, "Open window", lambda w=window: desk().activate(w.hwnd))))
        ours = _ours()
        if ours is not None:
            for place, one in enumerate(ours.get_results(text)[:5]):
                sign = one.icon_char if isinstance(one.icon_char, str) else ""

                def do(one: Any = one) -> Any:
                    answer = ours.execute(one)
                    return "stay" if answer is False else None

                found.append(((2000 if "add" in one.action_data or "drop" in one.action_data else 760) - place * 60, (_svg(sign), one.title, one.description, do if one.action_data else None)))
        if len(text) > 2:
            for place, path in enumerate(_files.find(text)):
                sign = "\ue8b7" if os.path.isdir(path) else "\ue8a5"
                found.append((420 - place * 20, (glyph_icon(sign), os.path.basename(path), os.path.dirname(path).replace(os.path.expanduser("~"), "~"), lambda p=path: win.open_it(p))))
        if text.startswith(("/", "~")) and os.path.exists(path := os.path.expanduser(text)):
            found.append((2500, (glyph_icon("\ue8b7"), path, "Open it", lambda: win.open_it(path))))
        found.sort(key=lambda item: -item[0])
        rows = [row for _, row in found[:7]]
        rows.append((glyph_icon("\ue774"), text, "Look for it on the web", lambda: web(text)))
        return rows


_provider: Any = None
_icons: dict[str, QIcon] = {}


def forget_caches() -> None:
    _icons.clear()


def _ours() -> Any:
    """Our commands, settings, reminders and routines: the same as on Windows."""
    global _provider
    if _provider is None:
        try:
            from core.utils import nebula_search
            from nebula_apps.hub import open_app

            nebula_search.start = open_app
            _provider = nebula_search.NebulaProvider({})
        except Exception:
            log.exception("Our own things are not in the search")
            _provider = False
    return _provider or None


def _svg(sign: str) -> QIcon:
    if not sign.startswith("<svg"):
        return glyph_icon(sign or "\ue734")
    if sign not in _icons:
        import re

        found = re.search(r">([^<]+)</text>", sign)
        from nebula_apps.look import app_badge

        if len(_icons) > 120:
            _icons.clear()
        _icons[sign] = app_badge(found[1] if found else "\ue734")
    return _icons[sign]


def _sum(text: str) -> str:
    if not any(c.isdigit() for c in text) or not any(c in text for c in "+-*/^%x()"):
        return ""
    from nebula_apps.calculator import Math, show

    try:
        found = show(Math().work(text))
    except Exception:
        return ""
    return "" if found == text else f"{found}"


class _Rows(QWidget):
    def __init__(self, go: Callable[[int], None]):
        super().__init__()
        self.go = go
        self.items: list[tuple[Any, str, str, Any]] = []
        self.at = 0
        self.setMouseTracking(True)
        self._mouse: QPoint | None = None

    def show_these(self, items: list[tuple[Any, str, str, Any]]) -> None:
        self.items, self.at = items, 0
        self.setFixedHeight(max(1, len(items)) * Search.ROW if items else 8)
        self.update()

    def step(self, by: int) -> None:
        if self.items:
            self.at = (self.at + by) % len(self.items)
            self.update()

    def mouseMoveEvent(self, a0: Any) -> None:
        spot = a0.globalPosition().toPoint()
        if self._mouse is not None and spot != self._mouse:
            now = int(a0.position().y() // Search.ROW)
            if 0 <= now < len(self.items) and now != self.at:
                self.at = now
                self.update()
        self._mouse = spot

    def mouseReleaseEvent(self, a0: Any) -> None:
        self.go(int(a0.position().y() // Search.ROW))

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        big, small = self.font(), self.font()
        big.setPixelSize(15)
        small.setPixelSize(12)
        for i, (icon, title, more, _call) in enumerate(self.items):
            room = QRect(0, i * Search.ROW, self.width(), Search.ROW)
            if i == self.at:
                paint.setPen(Qt.PenStyle.NoPen)
                back = QColor(look.colors[0])
                back.setAlpha(60)
                paint.setBrush(back)
                paint.drawRoundedRect(room.adjusted(0, 2, 0, -2), 10, 10)
                paint.setBrush(look.gradient(0, room.top(), 0, room.bottom()))
                paint.drawRoundedRect(QRect(0, room.y() + 14, 3, room.height() - 28), 1.5, 1.5)
            paint.drawPixmap(14, room.y() + 11, programs.picture(icon, 30, self.devicePixelRatioF()))
            wide = room.width() - 72
            paint.setFont(big)
            paint.setPen(QColor(TEXT))
            top = room.adjusted(58, 7, -14, -23) if more else room.adjusted(58, 0, -14, 0)
            paint.drawText(top, Qt.AlignmentFlag.AlignVCenter, QFontMetrics(big).elidedText(title, Qt.TextElideMode.ElideRight, wide))
            if more:
                paint.setFont(small)
                paint.setPen(QColor(SOFT))
                paint.drawText(room.adjusted(58, 27, -14, -6), Qt.AlignmentFlag.AlignVCenter, QFontMetrics(small).elidedText(more, Qt.TextElideMode.ElideRight, wide))


# ------------------------------------------------ all windows


class Thumb(QWidget):
    """One window as a picture, with its name and a cross."""

    def __init__(self, window: Any, size: QSize, go: Callable[[Any], None], close: Callable[[Any], None]):
        super().__init__()
        self.window_, self.go, self.close_it = window, go, close
        self.setFixedSize(size)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.picture: QImage | None = None
        self.icon = programs.icon_of(window)
        self.chosen = self.on_cross = False
        self.look()

    def look(self) -> None:
        room = self._room()
        much = self.devicePixelRatioF()
        self.picture = desk().picture(self.window_.hwnd, round(room.width() * much), round(room.height() * much)) or self.picture
        self.update()

    def _room(self) -> QRect:
        return self.rect().adjusted(8, 34, -8, -8)

    def _cross(self) -> QRect:
        return QRect(self.width() - 32, 5, 26, 26)

    def enterEvent(self, event: Any) -> None:
        self.chosen = True
        self.update()

    def leaveEvent(self, a0: Any) -> None:
        self.chosen = self.on_cross = False
        self.update()

    def mouseMoveEvent(self, a0: Any) -> None:
        on = self._cross().contains(a0.position().toPoint())
        if on != self.on_cross:
            self.on_cross = on
            self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.MiddleButton or self._cross().contains(a0.position().toPoint()):
            self.close_it(self.window_)
        elif a0.button() == Qt.MouseButton.LeftButton:
            self.go(self.window_)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        back = QColor(look.colors[0])
        back.setAlpha(62 if self.chosen else 22)
        paint.setPen(QPen(QColor(look.colors[0]), 1.5) if self.chosen or self.window_.front else Qt.PenStyle.NoPen)
        paint.setBrush(back)
        paint.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)
        paint.drawPixmap(10, 9, programs.picture(self.icon, 18, self.devicePixelRatioF()))
        face = self.font()
        face.setPixelSize(13)
        paint.setFont(face)
        paint.setPen(QColor(TEXT))
        paint.drawText(QRect(35, 4, self.width() - 70, 28), Qt.AlignmentFlag.AlignVCenter, QFontMetrics(face).elidedText(self.window_.title, Qt.TextElideMode.ElideRight, self.width() - 72))
        if self.chosen:
            if self.on_cross:
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(QColor(look.colors[2]))
                paint.drawRoundedRect(self._cross(), 6, 6)
                paint.setPen(QColor("#ffffff"))
            face.setFamilies(["Nebula UI"])
            face.setPixelSize(10)
            paint.setFont(face)
            paint.drawText(self._cross(), Qt.AlignmentFlag.AlignCenter, "\ue8bb")
        room = self._room()
        if self.picture and not self.picture.isNull():
            size = self.picture.size().scaled(room.size(), Qt.AspectRatioMode.KeepAspectRatio)
            spot = QRectF(room.center().x() - size.width() / 2, room.center().y() - size.height() / 2, size.width(), size.height())
            shape = QPainterPath()
            shape.addRoundedRect(spot, 6, 6)
            paint.setClipPath(shape)
            paint.drawImage(spot, self.picture)
        else:
            paint.drawPixmap(room.center().x() - 24, room.center().y() - 24, programs.picture(self.icon, 48, self.devicePixelRatioF()))


class TaskView(Popup):
    """Every window of every desktop, with the desktops above them."""

    wide, tall = 1000, 640
    title = "All windows"
    sky = "panel-wide.png"
    middle = True

    def build(self) -> None:
        self.text = QLineEdit()
        self.text.setPlaceholderText("Find a window")
        self.text.setFixedWidth(240)
        self.head("All windows", self.text)
        self.desks = line()
        self.page.addLayout(self.desks)
        inside = QWidget()
        self.grid = QGridLayout(inside)
        self.grid.setSpacing(12)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.page.addWidget(scroll(inside), 1)
        self.space = 0  # all of them
        self.thumbs: list[Thumb] = []
        self.at = -1
        self._shape: Any = None
        self.text.textChanged.connect(lambda _t: self.fill(True))
        self.text.returnPressed.connect(lambda: self.thumbs and self.go(self.thumbs[max(0, self.at)].window_))
        desk().changed.connect(self.fill)
        self.fill()
        self.text.setFocus()

    def gone(self) -> None:
        unhook(desk().changed, self.fill)

    def come(self, bar: Any, part: Any) -> None:
        room = bar.on.geometry()
        self.setFixedWidth(min(self.wide, room.width() - 40))
        super().come(bar, part)

    def _show_only(self, number: int) -> None:
        self.space = number
        self.fill(True)

    def fill(self, again: bool = False) -> None:
        here = desk()
        words = self.text.text().lower().split()
        shown = [w for w in here.windows if (not self.space or w.desktop in (0, self.space)) and all(p in (w.title + " " + w.kind).lower() for p in words)]
        shown.sort(key=lambda w: (w.desktop != here.space and w.desktop != 0, w.desktop))
        shape = [(w.hwnd, w.title, w.front) for w in shown], here.spaces, here.space, self.space
        if shape == self._shape and not again:
            return
        self._shape = shape
        empty_line(self.desks)
        if here.spaces > 1:
            names = [(0, "All")] + [(n, f"Desktop {n}") for n in range(1, here.spaces + 1)]
            for number, name in names:
                made = button(name, lambda n=number: self._show_only(n), "chip", "" if not number else "Right-click to go there")
                mark(made, number == self.space)
                if number:
                    made.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                    made.customContextMenuRequested.connect(lambda _p, n=number: (self.leave(), here.go(n)))
                self.desks.addWidget(made)
            self.desks.addStretch(1)
        for one in self.thumbs:
            self.grid.removeWidget(one)
            one.hide()
            one.deleteLater()
        count = 3 if len(shown) > 4 or self.width() > 980 else 2
        wide = (self.width() - 32 - 14 - (count - 1) * 12) // count
        self.thumbs = [Thumb(w, QSize(wide, round(wide * 0.62)), self.go, lambda w: here.close(w.hwnd)) for w in shown]
        for i, one in enumerate(self.thumbs):
            self.grid.addWidget(one, i // count, i % count)
        self.at = -1

    def go(self, window: Any) -> None:
        self.leave()
        desk().activate(window.hwnd)

    def keyPressEvent(self, a0: Any) -> None:
        by = {Qt.Key.Key_Tab: 1, Qt.Key.Key_Backtab: -1, Qt.Key.Key_Down: 3, Qt.Key.Key_Up: -3}.get(a0.key())
        if by and self.thumbs:
            self.at = (self.at + by) % len(self.thumbs) if self.at >= 0 else 0
            for i, one in enumerate(self.thumbs):
                one.chosen = i == self.at
                one.update()
        else:
            super().keyPressEvent(a0)

    def focusNextPrevChild(self, next: bool) -> bool:
        return False


def empty_line(layout: Any) -> None:
    from nebula_bar.popups import empty

    empty(layout)


# ------------------------------------------------ over an icon on the bar


class Preview(QWidget):
    wants_keyboard = False  # a hover preview must never steal keyboard focus from a text field or app

    def __init__(self, bar: Any):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.bar = bar
        self.app: Any = None
        self._native = False
        self._native_host: Any = None
        try:
            here = desk()
            host = getattr(here, "host", None) if getattr(here, "native_bar", False) else None
            self._native = host is not None and hasattr(host, "add_popup")
        except Exception:
            self._native = False
        if self._native:
            self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.setStyleSheet(style())
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(10, 10, 10, 10)
        self.row = line()
        self.column.addLayout(self.row)
        self.thumbs: list[Thumb] = []
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(220)
        self.wait.timeout.connect(self._maybe)
        self.live = QTimer(self)
        self.live.setInterval(700)
        self.live.timeout.connect(self._look)

    def of(self, app: Any) -> None:
        self.wait.stop()
        self.app = app
        windows = app.windows[:6]
        self.thumbs = []
        empty_line(self.row)
        if not windows:
            name = label(app.title(), "title")
            self.row.addWidget(name)
        else:
            most = self.bar.on.geometry().width() - 60
            wide = min(230, max(120, most // len(windows) - 10))
            for window in windows:
                one = Thumb(window, QSize(wide, round(wide * 0.68) + 20), self._go, self._close)
                self.thumbs.append(one)
                self.row.addWidget(one)
        self.column.activate()
        self.adjustSize()
        spot, room = self.bar.spot(app), self.bar.on.geometry()
        x = max(room.x() + 8, min(spot.center().x() - self.width() // 2, room.right() - self.width() - 8))
        if self._native:
            host = None
            try:
                here = desk()
                host = getattr(here, "host", None) if getattr(here, "native_bar", False) else None
            except Exception:
                host = None
            if host is not None and hasattr(host, "add_popup"):
                if self._native_host is not None and self._native_host is not host:
                    try:
                        self._native_host.remove_popup(self)
                    except Exception:
                        pass
                self._native_host = host
                self.setGeometry(x, self.bar.y() - self.height() - 6, self.width(), self.height())
                self.show()
                host.add_popup(self, self.bar)
                host.move_popup(self)
                self.live.start()
                return
            self._native = False
            self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
        self.move(x, self.bar.y() - self.height() - 6)
        self.show()
        self.raise_()
        self.live.start()

    def _look(self) -> None:
        if not self.isVisible():
            self.live.stop()
            return
        for one in self.thumbs:
            one.look()

    def _go(self, window: Any) -> None:
        self.hide()
        desk().activate(window.hwnd)

    def _close(self, window: Any) -> None:
        desk().close(window.hwnd)
        QTimer.singleShot(400, lambda: self.of(self.app) if self.isVisible() and self.app.windows else self.hide())

    def enterEvent(self, event: Any) -> None:
        self.wait.stop()

    def leaveEvent(self, a0: Any) -> None:
        self.away()

    def away(self) -> None:
        self.wait.start()

    def _maybe(self) -> None:
        if self._native:
            host = self._native_host
            try:
                if host is not None and (host.hovered(self) or (self.app is not None and host.hovered(self.app))):
                    return
            except Exception:
                pass
            self.hide()
            return
        try:
            if self.underMouse() or self.app is not None and self.app.underMouse():
                return
        except RuntimeError:
            pass
        self.hide()

    def hideEvent(self, a0: Any) -> None:
        self.live.stop()
        if self._native and self._native_host is not None:
            host, self._native_host = self._native_host, None
            try:
                host.remove_popup(self)
            except Exception:
                pass

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, max(look.popups, 0.05), 12, "panel-small.png")
