"""The Settings app. pages.py says what is in it, this file draws it."""

import logging
import os
import threading
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QDateTime, QLocale, QObject, QRectF, Qt, QTimer, QTimeZone, pyqtSignal
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import QApplication, QColorDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QScrollArea, QSlider, QVBoxLayout, QWidget

from nebula_apps import choices, pages, themes, win
from nebula_apps.look import Ask, Combo, NebulaWindow, Switch, button, glyph_icon, label, look, mark, nav_button, toast
from nebula_apps.pages import Row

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
            popup = QRectF(wide / 2 - 150, 16, 300, self.height() - 70)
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


class Settings(NebulaWindow):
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
        self.keep()
        page = next((p for p in self.pages if p.key == key), None)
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
        for _, page, row in ranked[:40]:
            if row.kind not in ("radios",) or row not in shown:
                shown.append(row)
        self._show(f"{len(ranked)} found" if ranked else "Nothing found", shown)

    def _show(self, title: str, rows: list[Row]) -> None:
        self.name.setText(title)
        self.setWindowTitle("Settings")
        inside = QWidget()
        column = QVBoxLayout(inside)
        column.setContentsMargins(0, 2, 14, 16)
        column.setSpacing(6)
        for row in rows:
            for part in self._make(row):
                column.addWidget(part)
        column.addStretch(1)
        self.scroll.setWidget(inside)

    def _make(self, row: Row) -> list[QWidget]:
        if row.kind == "note":
            return [label(row.title, "dim", True)]
        if row.kind == "head":
            title = label(row.title, "h2")
            title.setContentsMargins(4, 12, 0, 2)
            return [title]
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
                safe(row.set, *([None] if row.set and row.set.__code__.co_argcount else []))
                toast(self, "Done")

            return [card(row.title, row.hint, button(row.more, press))]
        try:
            return getattr(self, "_part_" + row.kind)(row)
        except Exception:
            log.warning("Part %s of the settings did not work", row.kind, exc_info=True)
            return [card(row.title, "Windows did not answer. Try again in a moment.")]

    def _check(self, part: Switch, row: Row) -> None:
        try:
            now = bool(safe(row.get, otherwise=part.on))
            if now != part.on:
                part.set(now)
                toast(self, "Windows did not allow that change")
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
            install.setVisible(state in ("ready", "ask", "waiting", "stopped") and version != mine)
            install.setEnabled(not busy)
            if not mine:
                text = "The updater was not found. Run Update.bat once."
            elif busy:
                text = running[0][1]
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
        name = win.reg_get(r"Software\Microsoft\Windows\CurrentVersion\Explorer", "LastLoggedOnDisplayName") or os.environ.get("USERNAME", "You")
        return [card(str(name), os.path.expanduser("~"), button("Lock", lambda: win.user32.LockWorkStation()), "\ue77b")]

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
        Later(top, pages.about, lambda all_: line.setText("\n".join(text for name, text in all_ if name in ("Windows", "Processor", "Graphics", "Memory"))))
        tiles = QWidget()
        grid = QGridLayout(tiles)
        grid.setContentsMargins(0, 6, 0, 0)
        grid.setSpacing(8)
        for index, page in enumerate(self.pages[1:]):
            tile = LinkCard(page.title, "", lambda key=page.key: self.go(key), "\ue76c", page.icon)
            grid.addWidget(tile, index // 2, index % 2)
        return [top, tiles]

    def _part_screens(self, _: Row) -> list[QWidget]:
        parts: list[QWidget] = []
        for index, screen in enumerate(QGuiApplication.screens()):
            device = screen.name() if screen.name().startswith("\\\\") else f"\\\\.\\DISPLAY{index + 1}"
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
            parts.append(card("Refresh rate", "Higher looks smoother.", Pick([(f"{r} Hz", r) for r in rates], now[2], lambda r, change=change, now=now: change(now[0], now[1], r))))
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
                question.hide()
                question.deleteLater()
                self.again()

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

    def _part_drives(self, _: Row) -> list[QWidget]:
        parts: list[QWidget] = []
        for letter, name, total, free in win.drives():
            made = QFrame()
            made.setObjectName("card")
            inside = QVBoxLayout(made)
            inside.setContentsMargins(16, 11, 16, 13)
            inside.setSpacing(7)
            line = QHBoxLayout()
            line.addWidget(label(f"{name or 'Drive'} ({letter})"), 1)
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
        state |= {"follow": look.follow, "icons": self._icon_style() == "nebula", "paint": win.reg_get(win.OWN_KEY, "ThemeColors") == 1}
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

        def follow_it(on: bool) -> None:
            state["follow"] = on
            if on:
                take(themes.from_picture(win.wallpaper()))
            changed()

        follow = Switch(look.follow)
        follow.changed.connect(follow_it)
        line = QHBoxLayout()
        line.addWidget(label("New wallpaper, new colors"), 1)
        line.addWidget(follow)
        inside.addLayout(line)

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

        icons = Switch(bool(state["icons"]))
        icons.changed.connect(lambda on: (state.update(icons=on), changed()))
        line = QHBoxLayout()
        line.addWidget(label("App icons in these colors"), 1)
        line.addWidget(icons)
        inside.addLayout(line)
        windows = Switch(bool(state["paint"]))
        windows.changed.connect(lambda on: (state.update(paint=on), changed()))
        line = QHBoxLayout()
        line.addWidget(label("Also color Windows' own menus and title bars"), 1)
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
            was = win.reg_get(win.OWN_KEY, "ThemeColors") == 1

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
                toast(self, ("Your theme is on" if loud else "Saved") if good else "The theme files are missing. Run Update.bat again.")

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
        inside.addWidget(label("Changes are used and saved by themselves.", "dim"))
        line = QHBoxLayout()
        line.addWidget(button("Undo my changes", undo))
        line.addWidget(button("Back to the first one", reset))
        line.addStretch(1)
        inside.addLayout(line)
        show()
        return [made]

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
        for setup, when in choices.setups():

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
            parts.append(card(setup, QLocale().toString(QDateTime.fromSecsSinceEpoch(int(when)), QLocale.FormatType.ShortFormat), box))
        return parts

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
