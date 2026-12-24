"""The Settings app. pages.py says what is in it, this file draws it."""

import logging
import os
import threading
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QDateTime, QLocale, QObject, QRectF, Qt, QTime, QTimer, QTimeZone, pyqtSignal
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import QApplication, QColorDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QScrollArea, QSlider, QVBoxLayout, QWidget

from nebula_apps import choices, extras, pages, themes, win
from nebula_apps.look import Ask, Combo, NebulaWindow, Switch, button, glyph_icon, label, look, mark, nav_button, toast, when
from nebula_apps.keys_page import KeyParts
from nebula_apps.own_page import OwnParts
from nebula_apps.pages import Row
from nebula_apps.routine_page import MoreParts
from nebula_apps.set_more import SetMore

log = logging.getLogger("nebula")


class Later(QObject):
    """Runs slow work in the background and gives the answer back to the window."""

    done = pyqtSignal(object)

    def __init__(self, parent: QObject, work: Callable[[], Any], then: Callable[[Any], None]):
        super().__init__(parent)

        def give(answer: Any) -> None:
            try:
                then(answer)
            except RuntimeError:
                pass  # the page was closed in the meantime

        self.done.connect(give)

        def run() -> None:
            try:
                answer = work()
            except Exception:
                log.warning("A setting could not be read", exc_info=True)
                return
            try:
                self.done.emit(answer)
            except RuntimeError:
                pass  # the page is gone already

        threading.Thread(target=run, daemon=True).start()


def safe(call: Callable[..., Any] | None, *args: Any, otherwise: Any = None) -> Any:
    try:
        return call(*args) if call else otherwise
    except Exception:
        log.warning("A setting did not work", exc_info=True)
        return otherwise


class Wheelless:
    """Scrolling the page must never change a value by accident."""

    def wheelEvent(self, a0: Any) -> None:
        a0.ignore()


class Pick(Combo):
    def __init__(self, choices: list[tuple[str, Any]], now: Any, change: Callable[[Any], Any]):
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.show_now(choices, now)
        self.activated.connect(lambda index: change(self.itemData(index)))

    def show_now(self, choices: list[tuple[str, Any]], now: Any) -> None:
        self.clear()
        for name, data in choices:
            self.addItem(name, data)
        at = next((i for i, (_, data) in enumerate(choices) if data == now), -1)
        if at < 0 and now not in (None, ""):
            self.addItem(str(now), now)
            at = self.count() - 1
        self.setCurrentIndex(at)


class Slide(Wheelless, QWidget):
    def __init__(self, low: int, high: int, unit: str, now: int, change: Callable[[int], Any], width: int = 210):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.bar = type("Bar", (Wheelless, QSlider), {})(Qt.Orientation.Horizontal)
        self.bar.setRange(low, high)
        self.bar.setValue(int(now))
        self.bar.setFixedWidth(width)
        self.said = label(f"{int(now)}{unit}")
        self.said.setMinimumWidth(52)
        row.addWidget(self.bar)
        row.addWidget(self.said)
        # Half a moment after the last move, so that dragging does not change a setting a hundred times
        self._wait = QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.setInterval(120)
        self._wait.timeout.connect(lambda: change(self.bar.value()))
        self.bar.valueChanged.connect(lambda v: (self.said.setText(f"{v}{unit}"), self._wait.start()))

    def set(self, value: int) -> None:
        if not self.bar.isSliderDown() and value != self.bar.value():
            self.bar.blockSignals(True)
            self.bar.setValue(value)
            self.bar.blockSignals(False)
            self.said.setText(f"{value}{self.said.text().lstrip('-0123456789')}")


def card(title: str, hint: str = "", part: QWidget | None = None, icon: str = "") -> QFrame:
    made = QFrame()
    made.setObjectName("card")
    row = QHBoxLayout(made)
    row.setContentsMargins(16, 10, 14, 10)
    row.setSpacing(14)
    if icon:
        row.addWidget(label(icon, "icon"))
    words = QVBoxLayout()
    words.setSpacing(1)
    words.addWidget(label(title, "", True))
    if hint:
        words.addWidget(label(hint, "dim", True))
    row.addLayout(words, 1)
    if part:
        part.setAccessibleName(title)
        row.addWidget(part)
    made.setMinimumHeight(54)
    return made


class LinkCard(QFrame):
    def __init__(self, title: str, hint: str, action: Callable[[], Any], sign: str = "\ue8a7", icon: str = ""):
        super().__init__()
        self.setObjectName("tile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(title)
        self.action = action
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 9, 16, 9)
        row.setSpacing(12)
        if icon:
            picture = QLabel()
            picture.setPixmap(glyph_icon(icon, 20).pixmap(20, 20))
            row.addWidget(picture)
        words = QVBoxLayout()
        words.setSpacing(1)
        words.addWidget(label(title, "", True))
        if hint:
            words.addWidget(label(hint, "dim", True))
        row.addLayout(words, 1)
        row.addWidget(label(sign, "dim"))
        self.setMinimumHeight(48)

    def mouseReleaseEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.LeftButton and self.rect().contains(a0.position().toPoint()):
            self.action()

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.action()
        else:
            super().keyPressEvent(a0)


class Preview(QWidget):
    """A small desktop that shows the theme before it is used."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(170)
        self.colors = look.colors
        self.bar, self.popups, self.size_ = 0.25, look.popups, look.size
        self.wall = QPixmap(win.wallpaper())

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        room = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(room, 10, 10)
        paint.setClipPath(shape)
        paint.fillRect(room, QColor("#0a1024"))
        if not self.wall.isNull():
            if self.wall.width() > 1400:
                self.wall = self.wall.scaledToWidth(1400, Qt.TransformationMode.SmoothTransformation)
            back = self.wall.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            paint.drawPixmap((self.width() - back.width()) // 2, (self.height() - back.height()) // 2, back)
        kept, look.colors = look.colors, self.colors
        try:
            wide = self.width()
            popup = QRectF(18, 14, min(210.0, wide / 3), self.height() - 68)  # on the left, so that it does not cover a logo
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor(5, 8, 22, round(255 * self.popups)))
            paint.drawRoundedRect(popup, 9, 9)
            paint.setBrush(look.gradient(popup.left(), popup.top(), popup.right(), popup.bottom(), round(90 * self.popups + 14)))
            paint.drawRoundedRect(popup, 9, 9)
            for line, long in enumerate((0.85, 0.6, 0.72)):
                paint.setBrush(QColor(238, 244, 255, 200 if line == 0 else 120))
                paint.drawRoundedRect(QRectF(popup.left() + 16, popup.top() + 16 + 17 * line, (popup.width() - 32) * long, 7), 3, 3)
            paint.setBrush(look.gradient(popup.left() + 16, 0, popup.right() - 16, 0))
            paint.drawRoundedRect(QRectF(popup.left() + 16, popup.bottom() - 24, popup.width() - 32, 8), 4, 4)
            at = 12.0
            total = wide - 24.0
            for share in (0.24, 0.34, 0.42):
                high = 32 * self.size_
                island = QRectF(at, self.height() - 10 - high, total * share - 8, high)
                paint.setBrush(QColor(8, 14, 38, round(255 * self.bar)))
                paint.drawRoundedRect(island, 9, 9)
                paint.setBrush(look.gradient(12, 0, wide - 12, 0, round(130 * self.bar)))
                paint.drawRoundedRect(island, 9, 9)
                paint.setBrush(look.gradient(12, 0, wide - 12, 0))
                step, side = 34 * self.size_, 16 * self.size_
                for dot in range(int((island.width() - 11) // step)):
                    paint.drawRoundedRect(QRectF(island.left() + 11 + step * dot, island.top() + side / 2, side, side), 5, 5)
                at += total * share
        finally:
            look.colors = kept
        paint.end()


class Settings(MoreParts, OwnParts, KeyParts, SetMore):
    app_name, app_code = "Settings", "\ue713"

    def __init__(self, page: str = "home"):
        super().__init__("Settings", (1120, 760), (760, 480))
        self.pages = pages.pages()
        self.now = ""
        self._unsaved: Callable[[], None] | None = None  # changes in the theme maker that are not on yet

        whole = QHBoxLayout()
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(248)
        column = QVBoxLayout(side)
        column.setContentsMargins(10, 6, 10, 10)
        column.setSpacing(2)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a setting")
        self.find.setClearButtonEnabled(True)
        self._typed = QTimer(self)
        self._typed.setSingleShot(True)
        self._typed.setInterval(180)
        self._typed.timeout.connect(self._search)
        self.find.textChanged.connect(lambda _: self._typed.start())
        column.addWidget(self.find)
        column.addSpacing(6)
        self.navs: dict[str, QWidget] = {}
        inner = QWidget()
        list_ = QVBoxLayout(inner)
        list_.setContentsMargins(0, 0, 4, 0)
        list_.setSpacing(2)
        for item in self.pages:
            nav = nav_button(item.icon, item.title, lambda key=item.key: self.go(key))
            self.navs[item.key] = nav
            list_.addWidget(nav)
        list_.addStretch(1)
        navs = QScrollArea()
        navs.setWidgetResizable(True)
        navs.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        navs.setWidget(inner)
        column.addWidget(navs, 1)
        whole.addWidget(side)

        right = QVBoxLayout()
        right.setContentsMargins(24, 8, 8, 8)
        right.setSpacing(8)
        self.name = label("", "h1")
        right.addWidget(self.name)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right.addWidget(self.scroll, 1)
        whole.addLayout(right, 1)
        self.body.addLayout(whole, 1)
        self.go(page)

    # ---- pages and search

    def go(self, key: str) -> None:
        """A page, or a page and one part of it, as in "screen night"."""
        self.keep()
        name, _, spot = key.partition(" ")
        page = next((p for p in self.pages if p.key == name), None)
        if page is None:
            # Not a page, so look for it, as in "nebula.exe settings sound"
            self.go("home")
            self.find.setText(key)
            return
        self.now = page.key
        for name, nav in self.navs.items():
            mark(nav, name == page.key)
        if self.find.text():
            self.find.blockSignals(True)
            self.find.clear()
            self.find.blockSignals(False)
        self._show(page.title, page.rows)
        if spot and spot in self.spots:
            self._jump(spot)

    def _jump(self, spot: str) -> None:
        """Rolls to a part of the page. Twice, because the parts above it may still grow."""

        def roll() -> None:
            try:
                bar = self.scroll.verticalScrollBar()
                if bar and (part := self.spots.get(spot)):
                    bar.setValue(max(0, part.y() - 12))
            except RuntimeError:
                pass  # another page by now

        for wait in (30, 700, 1800):
            QTimer.singleShot(wait, roll)

    def keep(self) -> None:
        """Puts on what was changed in the theme maker, so that leaving the page never loses it."""
        if self._unsaved:
            save, self._unsaved = self._unsaved, None
            save()

    def closeEvent(self, a0: Any) -> None:
        self.keep()
        super().closeEvent(a0)

    def again(self) -> None:
        """Draws the same page once more, for example after a setting that changes others."""
        spot = self.scroll.verticalScrollBar().value()
        self.go(self.now)
        QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(spot))

    def _search(self) -> None:
        words = self.find.text().lower().split()
        if not words:
            self.go(self.now)
            return
        ranked = []
        for page in self.pages:
            for row in page.rows:
                if row.kind in ("head", "home", "note"):
                    continue
                title = row.title.lower()
                text = f"{title} {row.hint} {row.words} {page.title}".lower()
                if all(word in text for word in words):
                    ranked.append((0 if title.startswith(words[0]) else 1 if words[0] in title else 2, page, row))
        ranked.sort(key=lambda item: item[0])
        for nav in self.navs.values():
            mark(nav, False)
        shown: list[Row] = []
        seen: set[tuple[str, str]] = set()
        for _, page, row in ranked:
            if len(shown) >= 40:
                break
            if (row.title, row.kind) in seen:
                continue
            seen.add((row.title, row.kind))
            if hasattr(SetMore, "_part_" + row.kind):  # these ask the system, so not all of them at once
                shown.append(Row(row.title, f"In {page.title}", "go", more=f"{page.key} {row.kind}"))
            else:
                shown.append(row)
        self._show(f"{len(ranked)} found" if ranked else "Nothing found", shown)

    def _show(self, title: str, rows: list[Row]) -> None:
        self.name.setText(title)
        self.setWindowTitle("Settings")
        inside = QWidget()
        column = QVBoxLayout(inside)
        column.setContentsMargins(0, 2, 14, 16)
        column.setSpacing(6)
        self.spots: dict[str, QWidget] = {}
        for row in rows:
            for part in self._make(row):
                column.addWidget(part)
                self.spots.setdefault(row.kind, part)
        column.addStretch(1)
        self.scroll.setWidget(inside)

    def _make(self, row: Row) -> list[QWidget]:
        if row.kind == "note":
            return [label(row.title, "dim", True)]
        if row.kind == "head":
            title = label(row.title, "h2")
            title.setContentsMargins(4, 12, 0, 2)
            return [title]
        if row.kind == "go":
            return [LinkCard(row.title, row.hint, lambda: self.go(row.more), "\ue76c")]
        if row.kind == "link":
            if isinstance(row.more, tuple):
                return [LinkCard(row.title, row.hint, lambda: win.open_it(*row.more))]
            return [LinkCard(row.title, row.hint, lambda: win.open_it(row.more))]
        if row.kind == "switch":
            part = Switch(bool(safe(row.get, otherwise=False)))

            def flip(on: bool) -> None:
                safe(row.set, on)
                # Show what Windows really did with it, not what was asked for
                QTimer.singleShot(250, lambda: self._check(part, row))

            part.changed.connect(flip)
            return [card(row.title, row.hint, part)]
        if row.kind == "slider":
            low, high, unit = row.more
            return [card(row.title, row.hint, Slide(low, high, unit, safe(row.get, otherwise=low) or low, lambda v: safe(row.set, v)))]
        if row.kind == "choice":
            choices = safe(row.more, otherwise=[]) if callable(row.more) else row.more
            if not choices:
                return []
            return [card(row.title, row.hint, Pick(choices, safe(row.get), lambda v: safe(row.set, v)))]
        if row.kind == "slow choice":
            pick = Pick([("...", None)], None, lambda v: safe(row.set, v))
            Later(pick, row.get, lambda now: pick.show_now(row.more, now))  # type: ignore[arg-type]
            return [card(row.title, row.hint, pick)]
        if row.kind == "button":

            def press() -> None:
                if safe(row.set, *([None] if row.set and row.set.__code__.co_argcount else [])) != "quiet":
                    toast(self, "Done")

            return [card(row.title, row.hint, button(row.more, press))]
        try:
            return getattr(self, "_part_" + row.kind)(row)
        except Exception:
            log.warning("Part %s of the settings did not work", row.kind, exc_info=True)
            return [card(row.title, f"{win.SYSTEM} did not answer. Try again in a moment.")]

    def _check(self, part: Switch, row: Row) -> None:
        try:
            now = bool(safe(row.get, otherwise=part.on))
            if now != part.on:
                part.set(now)
                toast(self, f"{win.SYSTEM} did not allow that change")
        except RuntimeError:
            pass  # the page is gone already

    # ---- the special parts

    def _pairs(self, pairs: list[tuple[str, str]], copy: bool = False) -> QWidget:
        made = QFrame()
        made.setObjectName("card")
        grid = QGridLayout(made)
        grid.setContentsMargins(16, 12, 16, 12)
        grid.setHorizontalSpacing(22)
        grid.setVerticalSpacing(7)
        for line, (name, text) in enumerate(pairs):
            grid.addWidget(label(name, "dim"), line, 0, Qt.AlignmentFlag.AlignTop)
            value = label(text, "", True)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            grid.addWidget(value, line, 1)
        grid.setColumnStretch(1, 1)
        if copy:

            def take() -> None:
                if board := QApplication.clipboard():
                    board.setText("\n".join(f"{name}: {text}" for name, text in pairs))
                toast(self, "Copied")

            grid.addWidget(button("Copy", take), 0, 2, Qt.AlignmentFlag.AlignTop)
        return made

    def _later_pairs(self, work: Callable[[], list[tuple[str, str]]], copy: bool = False) -> list[QWidget]:
        box = QWidget()
        inside = QVBoxLayout(box)
        inside.setContentsMargins(0, 0, 0, 0)
        waiting = card("One moment...")
        inside.addWidget(waiting)

        def fill(pairs: list[tuple[str, str]]) -> None:
            waiting.deleteLater()
            inside.addWidget(self._pairs(pairs, copy))

        Later(box, work, fill)
        return [box]

    def _part_about(self, _: Row) -> list[QWidget]:
        return self._later_pairs(pages.about, True)

    def _part_osupdates(self, _: Row) -> list[QWidget]:
        """Linux only: what the package managers have ready."""
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        waiting = card("Looking...")
        column.addWidget(waiting)

        def look() -> tuple[list[str], str]:
            from nebula_bar import power

            return power.updates()

        def fill(found: tuple[list[str], str]) -> None:
            names, command = found
            waiting.deleteLater()
            if not names:
                column.addWidget(card("Everything is up to date", "Checked just now.", None, "\ue73e"))
                return
            install = button("Install all", lambda: win.terminal("", command))
            column.addWidget(card(f"{len(names)} updates are ready", "A terminal opens and asks for your password.", install, "\ue895"))
            column.addWidget(label(", ".join(names[:120]) + ("..." if len(names) > 120 else ""), "dim", True))

        Later(box, look, fill)
        return [box]

    def _part_updates(self, _: Row) -> list[QWidget]:
        said = label("", "dim", True)
        check = button("Check now", lambda: start("-Auto", "check"))
        install = button("Install now", lambda: start("-Auto", "install", "-Ask"))
        made = card("NebulaMapper Taskbar")
        words = made.layout().itemAt(0).layout()  # type: ignore[union-attr]
        words.addWidget(said)  # type: ignore[union-attr]
        for part in (check, install):
            made.layout().addWidget(part)  # type: ignore[union-attr]
        running: list[Any] = []
        watch = QTimer(made)

        def show() -> None:
            now = win.update_state()
            state, version, mine = now.get("state", ""), now.get("version", ""), now["mine"]
            busy = bool(running)
            check.setVisible(bool(mine))
            check.setEnabled(not busy)
            install.setVisible(state in ("ready", "ask", "waiting", "stopped") and (version != mine or state in ("ready", "ask")))
            install.setEnabled(not busy)
            if not mine:
                text = f"The updater was not found. Run {win.UPDATER} once."
            elif busy:
                text = running[0][1]
            elif state in ("ready", "ask") and version == mine:
                text = f"You have {mine}. {now.get('text', '')}"
            elif state in ("ready", "ask"):
                text = f"You have {mine}. Version {version} is ready. The bar goes away for a moment while it installs."
            elif state in ("failed", "waiting", "stopped"):
                text = f"You have {mine}. " + now.get("text", "The last check did not work.")
            elif state:
                text = f"You have {mine}, the newest version. Checked {now.get('checked', '')}"
            else:
                text = f"You have {mine}. Not checked yet."
            said.setText(text)

        def start(*what: str) -> None:
            if running:
                return
            try:
                running.append((win.start_updater(*what), "Looking for a new version..." if what[1] == "check" else "Installing. The bar and this window close in a moment."))
            except OSError:
                log.warning("The updater did not start", exc_info=True)
                toast(self, "The updater did not start")
                return
            watch.start(500)
            show()

        def look() -> None:
            if running and running[0][0].poll() is not None:
                running.clear()
                watch.stop()
                show()

        watch.timeout.connect(look)
        show()
        return [made]

    def _part_addresses(self, _: Row) -> list[QWidget]:
        return self._later_pairs(pages.addresses)

    def _part_you(self, _: Row) -> list[QWidget]:
        name = win.user_name()
        return [card(str(name), os.path.expanduser("~"), button("Lock", win.lock), "\ue77b")]

    def _part_clock(self, _: Row) -> list[QWidget]:
        big = label("", "h1")
        small = label("", "dim")

        def tick() -> None:
            now = QDateTime.currentDateTime()
            place = QLocale.system()
            half = any(ch.isalpha() for ch in place.toString(now.time(), QLocale.FormatType.ShortFormat))
            big.setText(now.toString("h:mm:ss AP" if half else "HH:mm:ss"))
            zone = QTimeZone.systemTimeZone().displayName(now, QTimeZone.NameType.LongName, place)
            small.setText(place.toString(now.date(), QLocale.FormatType.LongFormat) + "   " + zone)

        made = QFrame()
        made.setObjectName("card")
        inside = QVBoxLayout(made)
        inside.setContentsMargins(18, 14, 18, 14)
        inside.addWidget(big)
        inside.addWidget(small)
        timer = QTimer(made)
        timer.timeout.connect(tick)
        timer.start(1000)
        tick()
        return [made]

    def _part_home(self, _: Row) -> list[QWidget]:
        top = QFrame()
        top.setObjectName("card")
        row = QHBoxLayout(top)
        row.setContentsMargins(18, 16, 18, 16)
        row.setSpacing(18)
        picture = QPixmap(win.wallpaper())
        if not picture.isNull():
            small = QLabel()
            small.setPixmap(picture.scaled(224, 126, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation).copy(0, 0, 224, 126))
            row.addWidget(small)
        words = QVBoxLayout()
        words.addStretch(1)
        words.addWidget(label(os.environ.get("COMPUTERNAME", "Your PC"), "big"))
        line = label("", "dim", True)
        words.addWidget(line)
        words.addStretch(1)
        row.addLayout(words, 1)
        Later(top, pages.about, lambda all_: line.setText("\n".join(text for name, text in all_ if name in ("Windows", "System", "Processor", "Graphics", "Memory"))))
        tiles = QWidget()
        grid = QGridLayout(tiles)
        grid.setContentsMargins(0, 6, 0, 0)
        grid.setSpacing(8)
        # The rest is in the list on the left, so only what is ours is here again
        hints = {
            "theme": "Colors and see-through",
            "bar": "What is on it",
            "windows": "Which ones you see",
            "setups": "Save everything, go back to it",
            "widgets": "Clock, weather, music and more",
            "routines": "Your PC does things by itself",
            "wheel": "Eight things around your mouse",
            "shortcuts": "Which keys, and what they do",
            "screentime": "Which programs, and how long",
            "care": "Updates, a check, and clean-up",
        }
        for index, page in enumerate(page for page in self.pages if page.key in hints):
            tile = LinkCard(page.title, hints[page.key], lambda key=page.key: self.go(key), "\ue76c", page.icon)
            grid.addWidget(tile, index // 2, index % 2)
        title = label("Quick switches", "h2")
        title.setContentsMargins(4, 12, 0, 2)
        quick = [part for key, names in (("extras", ("Game mode", "Keep the PC awake")), ("look", ("Dark mode in apps",))) for page in self.pages if page.key == key for row in page.rows if row.title in names for part in self._make(row)]
        if site := win.site():
            quick.append(LinkCard("Website and guide", "What every button does, all versions, and the download for a friend.", lambda: win.open_it(site), "\ue76c", "\ue774"))
        if link := win.support():
            quick.append(LinkCard("Support NebulaMapper", "It is free and made in spare time. This opens in your browser.", lambda: win.open_it(link), "\ue76c", "\ue734"))
        return [top, tiles, title, *quick]

    def _part_screens(self, _: Row) -> list[QWidget]:
        parts: list[QWidget] = []
        for index, screen in enumerate(QGuiApplication.screens()):
            device = screen.name() if win.LINUX or screen.name().startswith("\\\\") else f"\\\\.\\DISPLAY{index + 1}"
            now = win.screen_mode(device)
            modes = win.screen_modes(device) or [now]
            sizes = list(dict.fromkeys((w, h) for w, h, _ in modes))
            title = screen.model() or f"Screen {index + 1}"

            def change(width: int, height: int, rate: int, device: str = device, now: tuple[int, int, int] = now) -> None:
                if not win.set_screen_mode(device, width, height, rate):
                    toast(self, "Your screen does not support that")
                    self.again()
                    return
                self._keep_screen(device, now)

            def pick_size(size: tuple[int, int], change: Any = change, modes: Any = modes) -> None:
                change(*size, max(r for w, h, r in modes if (w, h) == tuple(size)))

            parts.append(card(f"{title}: resolution", f"{now[0]} x {now[1]} now", Pick([(f"{w} x {h}", (w, h)) for w, h in sizes], now[:2], pick_size), "\ue7f4"))
            rates = [r for w, h, r in modes if (w, h) == now[:2]]
            parts.append(card("Refresh rate", "Higher looks smoother.", Pick([(f"{r} Hz" if r else "Automatic", r) for r in rates], now[2], lambda r, change=change, now=now: change(now[0], now[1], r))))
        try:
            from core.widgets.services.brightness.service import BrightnessService

            service = BrightnessService.instance()
            holder = QWidget()
            column = QVBoxLayout(holder)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(6)
            bars: dict[int, Slide] = {}

            def show(hmonitor: int, bright: int | None) -> None:
                if bright is None:
                    return
                if hmonitor in bars:
                    bars[hmonitor].set(bright)
                    return
                bars[hmonitor] = Slide(0, 100, "%", bright, lambda v: service.set_brightness(hmonitor, v))
                names = dict(service.get_monitors())
                column.addWidget(card("Brightness", names.get(hmonitor, ""), bars[hmonitor], "\ue706"))

            for monitor, _name in service.get_monitors():
                show(monitor, service.get_brightness(monitor))
            service.brightness_changed.connect(show)
            def stop() -> None:
                try:
                    service.brightness_changed.disconnect(show)
                except (TypeError, RuntimeError):
                    pass  # everything is closing

            holder.destroyed.connect(stop)
            parts.append(holder)
        except Exception:
            log.warning("No brightness", exc_info=True)
        return parts

    def _keep_screen(self, device: str, before: tuple[int, int, int]) -> None:
        """Goes back by itself after 12 seconds, in case the picture is gone."""
        done = []

        def back() -> None:
            if not done:
                done.append(1)
                win.set_screen_mode(device, *before)
                try:
                    question.hide()
                    question.deleteLater()
                    self.again()
                except RuntimeError:
                    pass  # the window was closed in the meantime

        def keep() -> None:
            done.append(1)
            self.again()

        question = Ask(self, "Keep this?", "It goes back by itself in 12 seconds.", [("Keep it", keep), ("Go back", back)])
        QTimer.singleShot(12000, back)

    def _part_sound(self, _: Row) -> list[QWidget]:
        from core.widgets.services.volume.service import AudioOutputService

        service = AudioOutputService()
        sound = service.get_volume_interface()
        if sound is None:
            return [card("Sound", "No speaker or headphones found.")]
        now = round(sound.GetMasterVolumeLevelScalar() * 100)
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)

        def set_volume(value: int) -> None:
            if (current := service.get_volume_interface()) is not None:
                current.SetMasterVolumeLevelScalar(value / 100, None)

        row.addWidget(Slide(0, 100, "%", now, lambda v: safe(set_volume, v)))
        mute = button("", lambda: None, "tool", "Mute")

        def show_mute() -> None:
            current = service.get_volume_interface()
            mute.setText("\ue74f" if current is not None and current.GetMute() else "\ue767")

        def flip() -> None:
            if (current := service.get_volume_interface()) is not None:
                current.SetMute(not current.GetMute(), None)
            show_mute()

        mute.clicked.connect(lambda: safe(flip))
        safe(show_mute)
        row.addWidget(mute)
        parts: list[QWidget] = [card("Volume", "", box, "\ue767")]
        outputs = [(name or "Speaker", key) for key, name in service.get_all_devices()]
        if outputs:

            def choose(key: str) -> None:
                service.set_default_device(key)
                service._invalidate_cache()
                service._volume_interface = None
                QTimer.singleShot(500, self.again)

            parts.append(card("Play sound through", "", Pick(outputs, service.get_default_device_id(), lambda key: safe(choose, key))))
        return parts

    def _part_mixer(self, _: Row) -> list[QWidget]:
        """How loud each program is."""
        parts: list[QWidget] = []
        if win.LINUX:
            from nebula_bar.sound import sound

            here = sound()
            for one in here.apps:
                facts, index = one.get("properties", {}), int(one.get("index", 0))
                levels = [int(str(v.get("value_percent", "0")).strip("% ") or 0) for v in (one.get("volume") or {}).values() if isinstance(v, dict)]
                name = str(facts.get("application.name") or facts.get("media.name") or "Program")
                parts.append(self._loud(name, max(levels, default=100), bool(one.get("mute")), lambda v, i=index: here.set_app(i, v), lambda on, i=index: here.mute_app(i, on)))
        else:
            from core.widgets.services.volume.service import AudioOutputService

            seen: dict[str, list[Any]] = {}
            for session in AudioOutputService().get_all_sessions():
                try:
                    if session.Process and (name := session.Process.name()):
                        seen.setdefault(name, []).append(session.SimpleAudioVolume)
                except Exception:
                    continue  # it ended a moment ago
            for name, them in sorted(seen.items(), key=lambda pair: pair[0].lower()):

                def louder(value: int, them: list[Any] = them) -> None:
                    for one in them:
                        one.SetMasterVolume(value / 100, None)

                def quiet(on: bool, them: list[Any] = them) -> None:
                    for one in them:
                        one.SetMute(int(on), None)

                title = name.rsplit(".", 1)[0]
                parts.append(self._loud(title[:1].upper() + title[1:], round(them[0].GetMasterVolume() * 100), bool(them[0].GetMute()), louder, quiet))
        return parts or [card("Nothing is playing", "Programs show up here as soon as they make a sound.")]

    def _loud(self, name: str, now: int, off: bool, change: Callable[[int], Any], mute: Callable[[bool], Any]) -> QFrame:
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        row.addWidget(Slide(0, 100, "%", min(100, now), lambda v: safe(change, v)))
        state = [off]

        def flip() -> None:
            state[0] = not state[0]
            safe(mute, state[0])
            made.setText("\ue74f" if state[0] else "\ue767")

        made = button("\ue74f" if off else "\ue767", flip, "tool", f"Mute {name}")
        row.addWidget(made)
        return card(name, "", box)

    def _part_drives(self, _: Row) -> list[QWidget]:
        parts: list[QWidget] = []
        for letter, name, total, free in win.drives():
            made = QFrame()
            made.setObjectName("card")
            inside = QVBoxLayout(made)
            inside.setContentsMargins(16, 11, 16, 13)
            inside.setSpacing(7)
            line = QHBoxLayout()
            line.addWidget(label(win.drive_title(letter, name)), 1)
            line.addWidget(label(f"{size(free)} free of {size(total)}", "dim"))
            inside.addLayout(line)
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setRange(0, 1000)
            bar.setValue(round(1000 * (total - free) / max(1, total)))
            inside.addWidget(bar)
            parts.append(made)
        return parts

    def _part_radios(self, row: Row) -> list[QWidget]:
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)

        def fill(found: list[tuple[str, bool]]) -> None:
            for name, on in found:
                blue = "blue" in name.lower()
                if blue != (row.more == "blue"):
                    continue
                part = Switch(on)
                part.changed.connect(lambda now, name=name: win.in_background(lambda: win.set_radio(name, now)))
                column.addWidget(card(name, "On or off", part, "\ue702" if blue else "\ue701"))

        Later(box, win.radios, fill)
        return [box]

    def _part_wallpaper(self, _: Row) -> list[QWidget]:
        def choose() -> None:
            path, _kind = QFileDialog.getOpenFileName(self, "Pick a wallpaper", win.known_folder("Pictures"), "Pictures (*.png *.jpg *.jpeg *.bmp *.webp)")
            if path:
                win.set_wallpaper(os.path.normpath(path))
                self.again()

        made = QFrame()
        made.setObjectName("card")
        row = QHBoxLayout(made)
        row.setContentsMargins(14, 14, 16, 14)
        row.setSpacing(18)
        picture = QPixmap(win.wallpaper())
        if not picture.isNull():
            small = QLabel()
            small.setPixmap(picture.scaled(300, 168, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation).copy(0, 0, 300, 168))
            row.addWidget(small)
        words = QVBoxLayout()
        words.addStretch(1)
        words.addWidget(label("Your wallpaper", "big"))
        words.addWidget(label(os.path.basename(win.wallpaper()) or "None", "dim", True))
        words.addSpacing(6)
        words.addWidget(button("Pick a picture", choose, "main"), 0, Qt.AlignmentFlag.AlignLeft)
        words.addStretch(1)
        row.addLayout(words, 1)
        return [made]

    def _part_startup(self, _: Row) -> list[QWidget]:
        parts: list[QWidget] = []
        for name, command, on, yours in win.startup_apps():
            if yours:
                part = Switch(on)
                part.changed.connect(lambda now, name=name: safe(win.set_startup, name, now))
                parts.append(card(name, command, part))
            else:
                parts.append(card(name, command, label(("On" if on else "Off") + ", for all users", "dim")))
        return parts or [card("No apps start by themselves", "")]

    def _part_installed(self, _: Row) -> list[QWidget]:
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        field = QLineEdit()
        field.setPlaceholderText("Find an app")
        column.addWidget(field)
        waiting = card("Looking for your apps...")
        column.addWidget(waiting)
        made: list[tuple[str, QWidget]] = []

        def fill(apps: list[dict[str, str]]) -> None:
            waiting.deleteLater()
            for app in apps:

                def ask(app: dict[str, str] = app) -> None:
                    Ask(self, f"Uninstall {app['name']}?", "This opens the app's own uninstaller.", [("Uninstall", lambda: win.run_uninstaller(app["remove"])), ("Cancel", None)])

                hint = "   ".join(part for part in (app["maker"], app["version"], app["size"]) if part)
                part = card(app["name"], hint, button("Uninstall", ask))
                made.append((app["name"].lower() + " " + app["maker"].lower(), part))
                column.addWidget(part)
            field.setPlaceholderText(f"Find one of {len(apps)} apps")

        field.textChanged.connect(lambda text: [part.setVisible(text.lower() in name) for name, part in made])
        Later(box, win.installed_apps, fill)
        return [box]

    # ---- theme maker

    def _part_theme(self, _: Row) -> list[QWidget]:
        preview = Preview()
        preview.bar = themes.bar_share()
        state = {"colors": list(look.colors), "bar": preview.bar, "popups": look.popups, "windows": look.windows, "size": look.size}
        state |= {"follow": look.follow, "icons": self._icon_style() == "nebula", "paint": win.reg_get(win.OWN_KEY, "ThemeColors") != 2}
        first = dict(state)

        made = QFrame()
        made.setObjectName("card")
        inside = QVBoxLayout(made)
        inside.setContentsMargins(16, 14, 16, 16)
        inside.setSpacing(12)
        inside.addWidget(preview)

        wells = []

        def show() -> None:
            preview.colors = tuple(state["colors"])
            preview.bar, preview.popups, preview.size_ = state["bar"], state["popups"], float(state["size"])
            preview.update()
            for well, color in zip(wells, state["colors"]):
                well.setText(color.upper())
                dark = QColor(color).lightness() < 128
                well.setStyleSheet(f"background: {color}; color: {'#ffffff' if dark else '#04101f'}; border: 2px solid rgba(255,255,255,0.35); padding: 9px 0;")

        def changed() -> None:
            self._unsaved = lambda: use(False)
            wait.start()

        def leave_wallpaper() -> None:
            follow.set(False)
            state["follow"] = False

        def choose(index: int) -> None:
            box = QColorDialog(QColor(state["colors"][index]), self)
            box.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog)
            box.setWindowTitle("Pick a color")
            box.setStyleSheet("QDialog { background: #0b1024; } QLabel { color: #eef4ff; }")
            if box.exec():
                leave_wallpaper()
                state["colors"][index] = box.selectedColor().name()
                show()
                changed()

        row = QHBoxLayout()
        row.setSpacing(10)
        for index, name in enumerate(("Start", "Middle", "End")):
            column = QVBoxLayout()
            column.setSpacing(4)
            column.addWidget(label(name, "dim"))
            well = button("", lambda index=index: choose(index), "", f"{name} color")
            wells.append(well)
            column.addWidget(well)
            row.addLayout(column, 1)
        inside.addLayout(row)

        def pick(colors: list[str]) -> None:
            leave_wallpaper()
            state["colors"] = list(colors)
            show()
            changed()

        ready = QGridLayout()
        ready.setSpacing(8)
        for index, (name, *colors) in enumerate(themes.THEMES):
            tile = button(name, lambda colors=colors: pick(colors))
            tile.setStyleSheet(
                f"background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {colors[0]}, stop:0.5 {colors[1]}, stop:1 {colors[2]}); color: {words_on(colors[1])}; border: 1px solid rgba(255,255,255,0.25); padding: 9px 0;"
            )
            ready.addWidget(tile, index // 4, index % 4)
        for index, colors in enumerate(look.mine, len(themes.THEMES)):

            def forget(_: Any, colors: list[str] = colors) -> None:
                look.mine = [m for m in look.mine if m != colors]
                look.save()
                self.again()

            tile = button("Mine", lambda colors=colors: pick(colors), "", "Right-click to remove it")
            tile.setStyleSheet(
                f"background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {colors[0]}, stop:0.5 {colors[1]}, stop:1 {colors[2]}); color: {words_on(colors[1])}; border: 1px solid rgba(255,255,255,0.6); padding: 9px 0;"
            )
            tile.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            tile.customContextMenuRequested.connect(forget)
            ready.addWidget(tile, index // 4, index % 4)
        inside.addLayout(ready)

        def take(colors: tuple[str, str, str] | None) -> None:
            if colors:
                state["colors"] = list(colors)
                show()
                changed()
            else:
                toast(self, "That picture has no colors to use")

        def from_file() -> None:
            path, _ = QFileDialog.getOpenFileName(self, "Colors from a picture", win.known_folder("Pictures"), "Pictures (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
            if path:
                leave_wallpaper()
                take(themes.from_picture(path))

        def keep_mine() -> None:
            self.keep()
            if state["colors"] not in look.mine:
                look.mine = [*look.mine, list(state["colors"])][-12:]
                look.save()
            self.again()
            toast(self, "Kept. It is with the other themes now.")

        row = QHBoxLayout()
        row.setSpacing(8)
        for name, action in (
            ("From my wallpaper", lambda: take(themes.from_picture(win.wallpaper()))),
            ("From a picture...", from_file),
            ("Surprise me", lambda: pick(list(themes.surprise()))),
            ("Keep these colors", keep_mine),
        ):
            row.addWidget(button(name, action), 1)
        inside.addLayout(row)

        def copy_code() -> None:
            if board := QApplication.clipboard():
                board.setText(extras.theme_code(state["colors"], float(state["bar"]), float(state["popups"]), float(state["windows"])))  # type: ignore[arg-type]
            toast(self, "Copied. Send it to a friend who has this taskbar too.")

        def paste_code() -> None:
            board = QApplication.clipboard()
            there = board.text() if board else ""

            def do(text: str) -> None:
                found = extras.read_code(text)
                if not found:
                    toast(self, "That is not a theme code")
                    return
                state.update(colors=found[0], bar=found[1][0], popups=found[1][1], windows=found[1][2], follow=False)
                use()

            Ask(self, "Use a theme code", "It starts with Nebula:", [("Use it", do), ("Cancel", None)], there if extras.read_code(there) else "")

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(button("Copy as a code", copy_code), 1)
        row.addWidget(button("Use a code...", paste_code), 1)
        inside.addLayout(row)
        parts: list[QWidget] = [made]

        def next_card(title: str) -> QVBoxLayout:
            name = label(title, "h2")
            name.setContentsMargins(4, 12, 0, 2)
            box = QFrame()
            box.setObjectName("card")
            room = QVBoxLayout(box)
            room.setContentsMargins(16, 12, 16, 12)
            room.setSpacing(12)
            parts.extend((name, box))
            return room

        inside = next_card("What gets these colors")

        def follow_it(on: bool) -> None:
            state["follow"] = on
            if on:
                take(themes.from_picture(win.wallpaper()))
            changed()

        follow = Switch(look.follow)
        follow.changed.connect(follow_it)
        line = QHBoxLayout()
        line.addWidget(label("A new wallpaper changes the colors of everything"), 1)
        line.addWidget(follow)
        inside.addLayout(line)

        later = inside
        inside = next_card("Size and see-through")
        line = QHBoxLayout()
        line.addWidget(label("Size of the bar"), 1)
        sizes = [part[1] for part in themes.SIZES]
        chosen = Pick(list(themes.SIZES), min(sizes, key=lambda s: abs(s - look.size)), lambda value: (state.update(size=value), show(), changed()))
        line.addWidget(chosen)
        inside.addLayout(line)

        for key, name in (("bar", "Bar"), ("popups", "Popups and Alt+Tab"), ("windows", "Our app windows")):
            line = QHBoxLayout()
            line.addWidget(label(f"{name}: see-through"), 1)

            def slide(value: int, key: str = key) -> None:
                state[key] = max(0.05, 1 - value / 100)
                show()
                changed()

            line.addWidget(Slide(0, 95, "%", round(100 - 100 * float(state[key])), slide, 260))
            inside.addLayout(line)

        inside = later
        icons = Switch(bool(state["icons"]))
        icons.changed.connect(lambda on: (state.update(icons=on), changed()))
        line = QHBoxLayout()
        line.addWidget(label("App icons in these colors"), 1)
        line.addWidget(icons)
        inside.addLayout(line)
        windows = Switch(bool(state["paint"]))
        windows.changed.connect(lambda on: (state.update(paint=on), changed()))
        line = QHBoxLayout()
        line.addWidget(label("Also color the desktop itself" if win.LINUX else "Also color Windows' own menus and title bars"), 1)
        line.addWidget(windows)
        inside.addLayout(line)

        def use(loud: bool = True) -> None:
            self._unsaved = None
            wait.stop()
            look.colors = tuple(state["colors"])  # type: ignore[assignment]
            look.popups, look.windows = float(state["popups"]), float(state["windows"])  # type: ignore[arg-type]
            look.sized = look.sized or state["size"] != look.size
            look.size, look.follow = float(state["size"]), bool(state["follow"])  # type: ignore[arg-type]
            look.save()
            bar, paint = float(state["bar"]), bool(state["paint"])  # type: ignore[arg-type]
            style = "nebula" if state["icons"] else "original"
            was = win.reg_get(win.OWN_KEY, "ThemeColors") != 2

            def work() -> bool:
                self._set_icon_style(style)
                if paint or was:
                    themes.windows_colors(paint)
                return themes.apply(bar)

            def finished(good: bool) -> None:
                for window in QApplication.topLevelWidgets():
                    if isinstance(window, NebulaWindow):
                        window.restyle()
                if loud and self.now == "theme":
                    self.again()
                toast(self, ("Your theme is on" if loud else "Saved") if good else f"The theme files are missing. Run {win.UPDATER} again.")

            Later(self, work, finished)

        def reset() -> None:
            state.update(colors=list(themes.DEFAULT), bar=0.25, popups=0.25, windows=0.25, size=1.0, follow=False)
            use()

        def undo() -> None:
            state.clear()
            state.update(first)
            state["colors"] = list(first["colors"])  # type: ignore[call-overload]
            use()

        wait = QTimer(made)
        wait.setSingleShot(True)
        wait.setInterval(1400)
        wait.timeout.connect(self.keep)
        first["colors"] = list(look.colors)
        line = QHBoxLayout()
        line.setContentsMargins(4, 10, 0, 0)
        line.addWidget(button("Undo my changes", undo))
        line.addWidget(button("Back to the first one", reset))
        line.addWidget(label("Changes are used and saved by themselves.", "dim"))
        line.addStretch(1)
        last = QWidget()
        last.setLayout(line)
        show()
        return [*parts, last]

    def _part_openwindows(self, _: Row) -> list[QWidget]:
        """Every open window, and why it is on the bar or not."""
        found = win.window_report()
        parts: list[QWidget] = [
            label("The bar and Alt+Tab follow the same rules. Is something missing, like a game? Start it, come back here and set it to Always.", "dim", True)
        ]
        line = QHBoxLayout()
        line.addWidget(button("Look again", self.again))

        def copy() -> None:
            text = "\n".join(f"{'shown' if shown else 'NOT SHOWN'} | {process or 'program unknown'} | {title} | {why}" for title, process, shown, why, _ in found)
            if board := QApplication.clipboard():
                board.setText(text)
            toast(self, "Copied")

        line.addWidget(button("Copy this list", copy))
        line.addStretch(1)
        row = QWidget()
        row.setLayout(line)
        line.setContentsMargins(0, 2, 0, 6)
        parts.append(row)
        ways = [("By itself", "auto"), ("Always", "show"), ("Never", "hide")]
        for title, wanted in (("Shown", True), ("Not shown", False)):
            here = [w for w in found if w[2] == wanted]
            if here:
                name = label(title, "h2")
                name.setContentsMargins(4, 12, 0, 2)
                parts.append(name)
            for text, process, _, why, chosen in here:

                def choose(what: str, process: str = process) -> None:
                    win.choose_window(process, what)
                    QTimer.singleShot(0, self.again)

                parts.append(card(text[:120], f"{process or 'A protected program'}  \u00b7  {why}", Pick(ways, chosen, choose) if process else None))
        open_now = {w[1].lower() for w in found}
        for process, what in sorted(win.window_choices().items()):
            if process not in open_now:

                def later(new: str, process: str = process) -> None:
                    win.choose_window(process, new)
                    QTimer.singleShot(0, self.again)

                parts.append(card(process, "Not open now", Pick(ways, what, later)))
        return parts

    def _part_setups(self, _: Row) -> list[QWidget]:
        """Everything you chose, saved under a name."""
        parts: list[QWidget] = [
            label("A setup has your theme, the parts of the bar, your switches, shortcuts and own style. One is made by itself before each update.", "dim", True)
        ]
        name = QLineEdit()
        name.setPlaceholderText("Name, like Streaming or Gaming")
        name.setMaxLength(40)
        name.setFixedWidth(260)

        def save() -> None:
            self.keep()
            wanted = choices.clean(name.text())

            def write() -> None:
                made = choices.save_setup(wanted)
                self.again()
                toast(self, f"{made} is saved")

            if wanted.lower() in {n.lower() for n, _ in choices.setups()}:
                Ask(self, "Replace it?", f"There is a setup with the name {wanted} already.", [("Replace", write), ("Cancel", None)])
            else:
                write()

        name.returnPressed.connect(save)
        box = QWidget()
        line = QHBoxLayout(box)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(name)
        line.addWidget(button("Save", save, "main"))
        parts.append(card("Save how it is now", "", box))

        def everywhere(good: bool, words: str) -> None:
            for window in QApplication.topLevelWidgets():
                if isinstance(window, NebulaWindow):
                    window.restyle()
            self.again()
            toast(self, words if good else "This file can't be read")

        def pack() -> None:
            self.keep()
            path, _ = QFileDialog.getSaveFileName(self, "For another PC", os.path.join(os.path.expanduser("~"), "My taskbar.nebula"), "Taskbar setup (*.nebula)")
            if path:
                path += "" if path.lower().endswith(".nebula") else ".nebula"
                try:
                    choices.pack(path)
                    toast(self, "Saved. Open it on the other PC, in this same place")
                except OSError:
                    toast(self, "It could not be saved there")

        def unpack() -> None:
            path, _ = QFileDialog.getOpenFileName(self, "From another PC", os.path.expanduser("~"), "Taskbar setup (*.nebula)")
            if path:
                Ask(self, "Use this file?", "It replaces your theme, bar, shortcuts, routines and wheel. How it is now is saved as a setup first. Only use files that you made: shortcuts and routines can start programs.", [("Use it", lambda: Later(self, lambda: choices.unpack(path), lambda good: everywhere(good, "Everything is as on the other PC"))), ("Cancel", None)])

        box = QWidget()
        line = QHBoxLayout(box)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(button("Save as a file", pack))
        line.addWidget(button("Open a file", unpack))
        parts.append(card("Take it to another PC", "Works between Windows and Linux.", box))
        for setup, made_at in choices.setups():

            def use(setup: str = setup) -> None:
                def finished(good: bool) -> None:
                    for window in QApplication.topLevelWidgets():
                        if isinstance(window, NebulaWindow):
                            window.restyle()
                    toast(self, f"{setup} is on" if good else "This setup can't be read")

                Later(self, lambda: choices.use_setup(setup), finished)

            def forget(setup: str = setup) -> None:
                Ask(self, "Delete it?", f"{setup} will be gone.", [("Delete", lambda: (choices.forget_setup(setup), self.again())), ("Cancel", None)])

            box = QWidget()
            line = QHBoxLayout(box)
            line.setContentsMargins(0, 0, 0, 0)
            line.addWidget(button("Use", use))
            line.addWidget(button("Delete", forget))
            parts.append(card(setup, when(made_at), box))
        return parts

    # ---- extras

    def _part_game(self, _: Row) -> list[QWidget]:
        part = Switch(extras.game_on())

        def flip(on: bool) -> None:
            Later(part, lambda: (extras.set_game(on), extras.game_on())[1], lambda now: part.set(now) if now != part.on else None)

        part.changed.connect(flip)
        return [card("Game mode", "Do not disturb, best performance, no sleep and no glowing borders. Off brings back what you had.", part)]

    def _part_reminders(self, _: Row) -> list[QWidget]:
        field = QLineEdit()
        field.setPlaceholderText("10 min tea, or every monday at 9 trash")
        field.setFixedWidth(300)

        def add() -> None:
            found = extras.parse_reminder("remind " + field.text())
            if not found:
                toast(self, "Say when first, like 10 min tea")
                return
            extras.add_reminder(*found)
            self.again()

        field.returnPressed.connect(add)
        box = QWidget()
        line = QHBoxLayout(box)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(field)
        line.addWidget(button("Add", add, "main"))
        parts: list[QWidget] = [card("Remind me", "Once: 10 min tea, or at 17:30 call Sam. Again and again: every day at 8 pills, every 2 hours drink. In the search it works with remind in front.", box)]
        for one in extras.reminders():

            def drop(one: dict[str, Any] = one) -> None:
                extras.drop_reminder(one["when"], one.get("text", ""))
                self.again()

            often = extras.again_words(one.get("again", ""))
            parts.append(card(str(one.get("text")), when(one["when"]) + (f",   {often}" if often else ""), button("Delete", drop)))
        return parts

    def _part_daynight(self, _: Row) -> list[QWidget]:
        names = [name for name, _when in choices.setups()]
        if not names:
            return [label("Save a setup first. Then one can go on by itself in the morning, and another one in the evening.", "dim", True)]
        plan = extras.day_plan()
        hours = [(QLocale.system().toString(QTime(h, 0), QLocale.FormatType.ShortFormat), h) for h in range(24)]
        on = Switch(bool(plan["on"]))

        def flip(now: bool) -> None:
            plan_now = extras.day_plan()
            if now and not (plan_now["day"] in names and plan_now["night"] in names):
                on.set(False)
                toast(self, "Pick a setup for the day and one for the night first")
                return
            extras.set_day_plan(on=now)

        on.changed.connect(flip)
        parts: list[QWidget] = [card("Change setups by the time of day", "What you change by hand stays until the next change, so save it in the setup to keep it.", on)]
        for key, start, title in (("day", "from", "During the day"), ("night", "to", "In the evening and at night")):
            box = QWidget()
            line = QHBoxLayout(box)
            line.setContentsMargins(0, 0, 0, 0)
            line.addWidget(Pick([(n, n) for n in names], plan[key], lambda v, key=key: extras.set_day_plan(**{key: v})))
            line.addWidget(label("from", "dim"))
            line.addWidget(Pick(hours, plan[start], lambda v, start=start: extras.set_day_plan(**{start: v})))
            parts.append(card(title, "", box))
        return parts

    def _part_slides(self, _: Row) -> list[QWidget]:
        def pick() -> None:
            path = QFileDialog.getExistingDirectory(self, "Folder with wallpapers", extras.slides_folder())
            if path:
                win.reg_set(win.OWN_KEY, "SlidesFolder", os.path.normpath(path))
                self.again()

        def now() -> None:
            Later(self, extras.change_wallpaper, lambda good: (self.again(), toast(self, "A new wallpaper is on" if good else "There is no other picture in that folder")))

        box = QWidget()
        line = QHBoxLayout(box)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(button("Next one now", now))
        line.addWidget(button("Pick a folder", pick))
        return [card("Folder with wallpapers", extras.slides_folder(), box)]

    # ---- care

    def _part_check(self, _: Row) -> list[QWidget]:
        box = QFrame()
        box.setObjectName("card")
        column = QVBoxLayout(box)
        column.setContentsMargins(16, 12, 14, 12)
        column.setSpacing(8)
        said = label("One moment...", "dim")
        column.addWidget(said)

        def show(found: list[tuple[str, bool, str, str]]) -> None:
            bad = sum(not good for _t, good, _w, _r in found)
            said.setText("Everything is all right." if not bad else "One thing needs a look." if bad == 1 else f"{bad} things need a look.")
            for title, good, wrong, repair in found:
                line = QHBoxLayout()
                line.setSpacing(12)
                sign = label("\ue73e" if good else "\ue7ba", "icon")
                sign.setFixedWidth(22)
                if not good:
                    sign.setStyleSheet("color: #ffb45e;")
                line.addWidget(sign, 0, Qt.AlignmentFlag.AlignTop)
                words = QVBoxLayout()
                words.setSpacing(1)
                words.addWidget(label(title, "", True))
                if wrong:
                    words.addWidget(label(wrong, "dim", True))
                line.addLayout(words, 1)
                if repair and repair != "update":
                    line.addWidget(button({"config": "Open it"}.get(repair, "Fix it"), lambda repair=repair: mend(repair)))
                column.addLayout(line)

        def mend(what: str) -> None:
            toast(self, "One moment...")
            Later(self, lambda: extras.repair(what), lambda good: toast(self, "Done" if good else f"That did not work. Run {win.UPDATER} again.") if what == "config" or not good else QTimer.singleShot(2500, lambda: self.now == "care" and self.again()))

        def copy() -> None:
            def give(text: str) -> None:
                if board := QApplication.clipboard():
                    board.setText(text)
                toast(self, "Copied. Your name is not in it.")

            Later(self, extras.report, give)

        Later(box, extras.check_all, show)
        both = QWidget()
        line = QHBoxLayout(both)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(button("Restart the bar", lambda: (toast(self, "The bar is back in a moment"), Later(self, extras.restart_bar, lambda _a: None))))
        line.addWidget(button("Copy a report", copy))
        return [box, card("Something looks wrong?", "Restarting the bar helps most of the time.", both)]

    def _part_clean(self, _: Row) -> list[QWidget]:
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        rows: dict[str, tuple[QLabel, Any]] = {}
        for kind, (title, hint) in extras.KINDS.items():
            total = label("...")
            total.setMinimumWidth(80)
            total.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            clean = button("Clean", lambda kind=kind: go(kind))
            clean.setEnabled(False)
            both = QWidget()
            line = QHBoxLayout(both)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(12)
            line.addWidget(total)
            line.addWidget(clean)
            column.addWidget(card(title, hint, both))
            rows[kind] = (total, clean)

        def show(found: dict[str, tuple[int, int]]) -> None:
            for kind, (total, clean) in rows.items():
                total.setText(size(found[kind][0]) if found[kind][1] else "Empty")
                clean.setEnabled(bool(found[kind][1]))

        def work(kind: str) -> None:
            rows[kind][0].setText("...")
            rows[kind][1].setEnabled(False)

            def finished(freed: int) -> None:
                toast(self, f"{size(freed)} free again" if freed else "Nothing could be removed. It is still in use.")
                Later(box, extras.rubbish, show)

            Later(box, lambda: extras.clean_up(kind), finished)

        def go(kind: str) -> None:
            if kind == "bin":
                Ask(self, "Empty the recycle bin?", "What is in it can't be brought back.", [("Empty it", lambda: work(kind)), ("Cancel", None)])
            else:
                work(kind)

        def big() -> None:
            finder.setEnabled(False)
            finder.setText("Looking...")

            def show_big(found: list[tuple[str, int]]) -> None:
                finder.setText("Look again")
                finder.setEnabled(True)
                while column.count() > len(rows) + 1:
                    if old := column.takeAt(len(rows) + 1).widget():  # type: ignore[union-attr]
                        old.deleteLater()
                for path, total in found:
                    where = os.path.dirname(path).replace(os.path.expanduser("~"), "").strip("\\/") or "Your folder"
                    column.addWidget(LinkCard(f"{os.path.basename(path)}   {size(total)}", where, lambda path=path: _open_folder(path), "\ue76c"))
                if not found:
                    column.addWidget(label("Nothing over 50 MB in your folders.", "dim"))

            Later(box, extras.biggest, show_big)

        finder = button("Find them", big)
        column.addWidget(card("Biggest files", "In your own folders. Nothing is deleted, you only see where they are.", finder))
        Later(box, extras.rubbish, show)
        return [box]

    @staticmethod
    def _icon_style() -> str:
        from nebula_apps.look import art, read_json

        return str(read_json(art("icons.json"), {}).get("style", "nebula"))

    @staticmethod
    def _set_icon_style(style: str) -> None:
        from nebula_apps.look import art, read_json, write_json

        icons = read_json(art("icons.json"), {})
        if icons.get("style") != style:
            icons["style"] = style
            write_json(art("icons.json"), icons)

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_F and a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.find.setFocus()
        elif a0.key() == Qt.Key.Key_Escape and self.find.text():
            self.go(self.now)
        else:
            super().keyPressEvent(a0)


def _open_folder(path: str) -> None:
    from nebula_apps.hub import open_app

    open_app("files " + os.path.dirname(path))


def words_on(color: str) -> str:
    """White or dark words, whichever can be read better on this color."""
    paint = QColor(color)
    return "#04101f" if 0.3 * paint.red() + 0.59 * paint.green() + 0.11 * paint.blue() > 165 else "#ffffff"


def size(number: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if number < 1024:
            return f"{number:.0f} {unit}" if unit in ("B", "KB") or number >= 100 else f"{number:.1f} {unit}"
        number /= 1024
    return f"{number:.2f} TB"
