"""The bar itself: one on every screen, with the islands from config.yaml."""

import logging
import os
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QEvent, QFileSystemWatcher, QPoint, QRect, QSize, QTimer, Qt
from PyQt6.QtGui import QGuiApplication, QImage, QImageReader, QScreen
from PyQt6.QtWidgets import QApplication, QMenu, QWidget

from nebula_apps import win
from nebula_apps.look import config_dir, look, style as app_style
from nebula_bar import desk as desks, parts, style
from nebula_bar.desk import desk
from nebula_bar.facts import facts

log = logging.getLogger("nebula")
high = 0  # how much of the screen the bar takes, for whoever has to stay above it
bars: list["Bar"] = []
all_bars: Any = None  # the one Bars there is
# The order in which parts leave when the screen is too narrow
LEAVE = ("drives", "traffic", "wallpapers", "bin", "visualizer", "weather", "todo", "notes", "focus", "gpu", "windows", "media", "updates", "snip", "microphone", "bluetooth", "memory", "cpu")


def read_config() -> dict[str, Any]:
    import yaml

    with open(os.path.join(config_dir(), "config.yaml"), encoding="utf-8-sig") as file:
        found = yaml.safe_load(file)
    if not isinstance(found, dict) or not isinstance(found.get("widgets"), dict):
        raise ValueError("there are no widgets in it")
    return found


def each(call: Callable[["Bar"], Any]) -> None:
    for one in list(bars):
        try:
            call(one)
        except RuntimeError:
            pass


def away() -> bool:
    """Waybar is the bar here, and only our apps, popups and shortcuts are used."""
    from nebula_bar import waybar

    return waybar.alone()


_paper: dict[str, Any] = {}


def forget_paper() -> None:
    _paper.clear()


def paper_strip(screen: QScreen) -> QImage:
    """The lowest part of the wallpaper, small. It is only read again when there is another wallpaper."""
    from nebula_apps.look import look

    path = look.paper.split("|")[0]  # the hub looks for a new one every few seconds
    if path != _paper.get("path"):
        _paper["path"], _paper["strip"] = path, None
    if _paper.get("strip") is None:
        reader = QImageReader(path) if path else None
        image = QImage()
        if reader and reader.size().isValid():
            reader.setScaledSize(QSize(480, max(1, round(480 * reader.size().height() / reader.size().width()))))
            image = reader.read()
        room = screen.geometry()
        if not image.isNull():  # it fills the screen, and what is too much is cut off on both sides
            tall = min(image.height(), round(image.width() * room.height() / max(1, room.width())))
            wide = min(image.width(), round(image.height() * room.width() / max(1, room.height())))
            low = (image.height() + tall) // 2
            part = max(1, round(tall * 0.05))
            image = image.copy((image.width() - wide) // 2, low - part, wide, part)
        _paper["strip"] = image
    return _paper["strip"]


class Bar(QWidget):
    def __init__(self, screen: QScreen, config: dict[str, Any]):
        flags = Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus
        super().__init__(None, flags | Qt.WindowType.BypassWindowManagerHint if desk().loose else flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_X11NetWmWindowTypeDock)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.setWindowTitle("NebulaMapper Taskbar")
        self.setScreen(screen)
        self.on = screen
        self.menu_open = False
        self._preview: Any = None
        self._whole = False
        self._native = bool(getattr(desk(), "native_bar", False))
        if self._native:
            # Rendered into our own Wayland layer surface; never a normal window on screen
            self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        back = QWidget(self)
        back.setProperty("class", "nebula-bar")
        back.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.back = back
        self.sides: dict[str, list[QWidget]] = {"left": [], "center": [], "right": []}
        self.parts: dict[str, parts.Part] = {}
        self._fit_wait = QTimer(self)
        self._fit_wait.setSingleShot(True)
        self._fit_wait.setInterval(0)
        self._fit_wait.timeout.connect(self.fit)
        self.setStyleSheet(style.sheet() + tips())
        self.fill(config)
        from nebula_bar.shade import Shade

        self.shade = Shade(self, back, self._behind)
        desk().changed.connect(self._look)

    # ---- what is on it

    def fill(self, config: dict[str, Any]) -> None:
        self.config = config
        mine = next(iter((config.get("bars") or {}).values()), {}) or {}
        for one in self.parts.values():
            one.close_part()
        for side in self.sides.values():
            for widget in side:
                widget.hide()
                widget.deleteLater()
            side.clear()
        self.parts = {}
        pad = mine.get("padding") or {}
        self.pad = {k: int(pad.get(k, v)) for k, v in (("top", 4), ("left", 10), ("bottom", 8), ("right", 10))}
        self.tall = int((mine.get("dimensions") or {}).get("height", 58))
        for side in self.sides:
            for name in (mine.get("widgets") or {}).get(side) or []:
                if made := parts.make(self, name, config["widgets"]):
                    made.setParent(self.back)
                    made.show()
                    self.sides[side].append(made)
        for part in self.back.findChildren(parts.Part):
            self.parts[part.name] = part
        self.place()

    def place(self) -> None:
        """At the bottom of its screen, above the desktop's own panel if that stays."""
        global high
        room = self.on.geometry()
        much = self.on.devicePixelRatio()
        whole = desks.far(room)
        gap = self.gap()
        self.setGeometry(room.x(), room.bottom() + 1 - self.tall - gap, room.width(), self.tall)
        self.back.setGeometry(0, 0, room.width(), self.tall)
        high = 0 if away() else max(b.tall + b.gap() for b in [*bars, self]) if desk().loose else max(b.tall for b in [*bars, self])
        # Counted from the bottom of all screens together
        lowest = max(desks.far(s.geometry())[1] + desks.far(s.geometry())[3] for s in QGuiApplication.screens())
        edge = lowest - (whole[1] + whole[3]) + round((self.tall + gap) * much)
        self._dock = (edge, whole[0], whole[0] + whole[2] - 1)
        if self.isVisible() and not self._native:
            desk().dock(int(self.winId()), *self._dock)
        self.fit()
        if self._native and (host := getattr(desk(), "host", None)) is not None:
            host.bar_changed(self)

    def gap(self) -> int:
        """How far from the edge of the screen it sits: above other panels, and as much higher as you want."""
        lift = int(win.reg_get(win.OWN_KEY, "BarUp", 0) or 0)
        here = desk()
        if getattr(here, "native_bar", False):
            return lift + round(here.below(self.on.name()))
        if here.loose:
            return lift + round(here.below(self.on.name()) / self.on.devicePixelRatio())
        whole = desks.far(self.on.geometry())
        return lift + round(here.others_below({int(b.winId()) for b in bars}, whole[0], whole[0] + whole[2] - 1) / self.on.devicePixelRatio())

    def showEvent(self, a0: Any) -> None:
        if desk().loose and (side := getattr(desk(), "x", None)):
            # So that rules of the desktop can be about the bar and nothing else
            QGuiApplication.sync()
            side.name_it(int(self.winId()), desks.OURS + "-bar")
        super().showEvent(a0)
        if not self._native:
            QTimer.singleShot(0, lambda: desk().dock(int(self.winId()), *self._dock))
        self.fit_soon()

    def _behind(self, spans: list[tuple[int, int]]) -> list[float] | None:
        """How bright it is behind the bar, from 0 to 1."""
        from nebula_bar.shade import bright

        if desk().name == "x11":
            whole = self.geometry()
            rows = [self.on.grabWindow(0, whole.x() - self.on.geometry().x(), y - self.on.geometry().y(), whole.width(), 1).toImage() for y in (whole.y() + 1, whole.bottom() - 2)]
        else:  # there it can't be seen, but the wallpaper is known
            room = self.geometry()
            over = [box for box in win.window_boxes() if box[1] + box[3] > room.y() + 6 and box[1] < room.bottom() and box[0] < room.right() and box[0] + box[2] > room.x()]
            if over:  # a window is behind it, and nobody says which color it has
                return [1.0 if any(box[0] < room.x() + b and box[0] + box[2] > room.x() + a for box in over) else 0.0 for a, b in spans]
            rows = [paper_strip(self.on)]
        found = []
        for image in rows:
            image = image.convertToFormat(QImage.Format.Format_RGB32)
            if image.isNull():
                continue
            bits = image.constBits()
            wide = image.bytesPerLine() // 4
            much = image.width() / max(1, self.width())
            data = bits.asstring(image.sizeInBytes()) if bits else b""
            found.append([bright(data, wide, round(a * much), round(b * much)) for a, b in spans])
        return [max(both) for both in zip(*found)] if found else None

    # ---- where everything goes

    def fit_soon(self) -> None:
        self._fit_wait.start()

    def fit(self) -> None:
        """Left and right get their room, the apps the middle. What does not fit leaves, the least needed first."""
        if not self.sides["left"] and not self.sides["right"]:
            return
        wide = self.width() - self.pad["left"] - self.pad["right"]
        out: set[str] = set()
        rest = [n for n in LEAVE if n in self.parts and self.parts[n].wants]
        apps = self.parts.get("apps")
        while True:
            self._show(out)
            left, right = self._wide("left"), self._wide("right")
            middle = sum(w.sizeHint().width() for w in self.sides["center"] if w.isVisibleTo(self) and w is not apps)
            need = (apps.ideal() if isinstance(apps, parts.Apps) and apps.wants else 0) + middle
            least = min(need, 16 + 42 * 5) + 20
            if left + right + (need + 20 if len(out) < 5 else least) <= wide or not rest:
                break
            out.add(rest.pop(0))
        top, tall = self.pad["top"], self.tall - self.pad["top"] - self.pad["bottom"]
        x = self.pad["left"]
        for widget in self.sides["left"]:
            if widget.isVisibleTo(self):
                size = widget.sizeHint().width()
                widget.setGeometry(x, top, size, tall)
                x += size
        end = self.width() - self.pad["right"] - right
        spot = end
        for widget in self.sides["right"]:
            if widget.isVisibleTo(self):
                size = widget.sizeHint().width()
                widget.setGeometry(spot, top, size, tall)
                spot += size
        room = max(0, end - x - 20)
        if isinstance(apps, parts.Apps):
            apps.fit(room - middle)
        need = sum(w.sizeHint().width() for w in self.sides["center"] if w.isVisibleTo(self))
        start = max(x + 10, min((self.width() - need) // 2, end - 10 - need))
        for widget in self.sides["center"]:
            if widget.isVisibleTo(self):
                size = min(widget.sizeHint().width(), max(0, end - 6 - start))
                widget.setGeometry(start, top, size, tall)
                start += size

    def _show(self, out: set[str]) -> None:
        for name, part in self.parts.items():
            part.setVisible(part.wants and name not in out and not self._stays_out(name))
        for side in self.sides.values():
            for widget in side:
                if isinstance(widget, parts.Island):
                    widget.setVisible(any(not p.isHidden() for p in widget.parts))
                    if line := widget.layout():
                        line.activate()

    @staticmethod
    def _stays_out(name: str) -> bool:
        from nebula_apps import choices

        return name in choices.HIDDEN and not _on(name)

    def _wide(self, side: str) -> int:
        return sum(w.sizeHint().width() for w in self.sides[side] if w.isVisibleTo(self))

    # ---- games and videos

    def _look(self) -> None:
        front = desk().front()
        named = front is not None and front.out in {b.on.name() for b in bars}
        whole = bool(front and front.whole and (front.out == self.on.name() if named else desks.near(front.box).intersects(self.on.geometry()) or not front.box[2]))
        if whole != self._whole:
            self._whole = whole
            if desk().loose or getattr(desk(), "native_bar", False):  # nobody would put it behind the game
                self.setVisible(not whole and not away())
                if getattr(desk(), "native_bar", False) and (host := getattr(desk(), "host", None)) is not None:
                    host.bar_changed(self)
            elif whole:
                self.lower()
            else:
                self.raise_()
        facts().rest = any(b._whole for b in bars) and bool(win.reg_get(win.OWN_KEY, "Rest", 1))

    # ---- pictures of windows

    def preview_open(self) -> bool:
        return self._preview is not None and self._preview.isVisible()

    def preview(self, app: Any) -> None:
        from nebula_bar import popups

        if popups.shown() or self.menu_open:
            return
        if self._preview is None:
            from nebula_bar.finder import Preview

            self._preview = Preview(self)
        self._preview.of(app)

    def preview_away(self) -> None:
        if self._preview:
            self._preview.away()

    def preview_close(self) -> None:
        if self._preview:
            self._preview.hide()

    def refresh_apps(self) -> None:
        if isinstance(apps := self.parts.get("apps"), parts.Apps):
            apps.look()
            self.fit_soon()

    def restyle(self) -> None:
        self.setStyleSheet(style.sheet() + tips())
        for one in self.findChildren(QWidget):
            one.update()
        self.fit_soon()

    def spot(self, part: QWidget | None) -> QRect:
        """Where a part is on the screen."""
        if part is not None and part.isVisible():
            return QRect(part.mapToGlobal(QPoint(0, 0)), part.size())
        room = self.geometry()
        if away():  # Waybar is the bar, and the click was on it
            from nebula_bar import popups

            spot = desk().pointer()
            x = spot.x() if spot is not None else {"left": room.left() + 40, "right": room.right() - 40}.get(popups.side, room.center().x())
            return QRect(x, room.y(), 2, room.height())
        return QRect(room.center().x() - 1, room.y(), 2, room.height())

    def mouseReleaseEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.RightButton:
            self._menu(a0.globalPosition().toPoint())
        else:
            from nebula_bar import popups

            popups.close()

    def _menu(self, spot: QPoint) -> None:
        from nebula_apps.hub import open_app

        menu = QMenu(self)
        menu.setStyleSheet(app_style())
        for sign, call in (
            ("Settings", lambda: open_app("settings")),
            ("What is on the bar", lambda: open_app("settings bar")),
            ("Theme maker", lambda: open_app("theme")),
            ("Task manager", lambda: open_app("tasks")),
            ("", None),
            ("Show the desktop", desk().show_desktop),
            ("Start the bar again", restart),
        ):
            if call:
                menu.addAction(sign).triggered.connect(lambda _=False, c=call: c())  # type: ignore[union-attr]
            else:
                menu.addSeparator()
        menu.exec(QPoint(spot.x(), self.y() - menu.sizeHint().height() - 6))
        menu.deleteLater()

    def closeEvent(self, a0: Any) -> None:
        for one in self.parts.values():
            one.close_part()
        super().closeEvent(a0)

    def event(self, a0: Any) -> bool:
        if a0.type() == QEvent.Type.ToolTip and self.preview_open():
            return True
        return super().event(a0)


_wish: tuple[float, dict[str, bool]] = (0.0, {})


def _on(name: str) -> bool:
    import time

    from nebula_apps import choices

    global _wish
    if time.monotonic() - _wish[0] > 2:
        _wish = (time.monotonic(), choices._saved()["parts"])
    return _wish[1].get(name, True)


def tips() -> str:
    from nebula_apps.look import dark

    r, g, b = dark(look.colors[0], 0.075)
    return f'\nQToolTip {{ font-family: "Nebula UI"; font-size: 13px; background: rgb({r}, {g}, {b}); color: #eef4ff; border: 1px solid {look.colors[0]}; padding: 4px 8px; }}'


def restart() -> None:
    from nebula_apps import extras

    extras.restart_bar()


class Bars:
    """Keeps a bar on every screen, and follows the files with the settings and colors."""

    def __init__(self) -> None:
        self.config = self._config({})
        self.stamp = style.stamp()
        app = QApplication.instance()
        assert isinstance(app, QApplication)
        app.screenAdded.connect(lambda _s: self._soon())
        app.screenRemoved.connect(lambda _s: self._soon())
        self.wait = QTimer()
        self.wait.setSingleShot(True)
        self.wait.setInterval(600)
        self.wait.timeout.connect(self.make)
        self._screens: list[tuple[Any, ...]] = []
        # The settings and colors only change when those files change: no polling timer at all.
        self.files = QFileSystemWatcher()
        self.files.fileChanged.connect(self._file_changed)
        self.files.directoryChanged.connect(self._file_changed)
        self._watch_files()
        self.make()

    def _watch_files(self) -> None:
        folder = config_dir()
        paths = [*[os.path.join(folder, name) for name in ("styles.css", "my-style.css", "config.yaml")], folder]
        if not os.path.isdir(folder):
            paths = [os.path.dirname(folder)]  # wait for the folder itself to be made
        for path in paths:
            if os.path.exists(path) and path not in self.files.files() and path not in self.files.directories():
                self.files.addPath(path)

    def _file_changed(self, *_: Any) -> None:
        self._watch_files()  # editors often replace a file, which drops it from the watcher
        QTimer.singleShot(120, self.look)  # a save often comes as several changes

    def _config(self, last: dict[str, Any]) -> dict[str, Any]:
        """With a mistake in the file the bar keeps the last good one."""
        try:
            found = read_config()
            facts_file = os.path.join(config_dir(), "nebula", "config-good.yaml")
            with open(os.path.join(config_dir(), "config.yaml"), encoding="utf-8-sig") as file:
                text = file.read()
            with open(facts_file, "w", encoding="utf-8") as file:
                file.write(text)
            return found
        except Exception as error:
            log.error("config.yaml can't be used: %s", error)
            if last:
                return last
            import yaml

            for path in (os.path.join(config_dir(), "nebula", "config-good.yaml"), os.path.join(win.HOME, "app", "config", "config.yaml")):
                try:
                    with open(path, encoding="utf-8-sig") as file:
                        found = yaml.safe_load(file)
                    if isinstance(found, dict) and found.get("widgets"):
                        return found
                except Exception:
                    continue
            raise

    def _soon(self) -> None:
        self.wait.start()

    @staticmethod
    def _wanted() -> list[QScreen]:
        return [s for s in QGuiApplication.screens() if s.geometry().width() > 300]

    def make(self) -> None:
        screens = self._wanted()
        now = [(s.name(), s.geometry().getRect(), s.devicePixelRatio()) for s in screens]
        if now == self._screens and bars:
            self._room()
            return
        for old in getattr(self, "_watched", []):
            try:
                old.geometryChanged.disconnect(self._soon)
            except (TypeError, RuntimeError):
                pass
        self._watched = list(screens)
        for screen in screens:
            screen.geometryChanged.connect(self._soon)
        self._screens = now
        host = getattr(desk(), "host", None) if getattr(desk(), "native_bar", False) else None
        if bars:
            from nebula_bar import popups

            popups.close()
        while bars:
            old = bars.pop()
            try:
                desk().changed.disconnect(old._look)
            except (TypeError, RuntimeError):
                pass
            if host is not None:
                host.remove(old)
            old.close()
            old.deleteLater()
        for screen in screens:
            one = Bar(screen, self.config)
            bars.append(one)
            if host is not None:
                host.add(one)
            if not away():
                one.show()
            if host is not None:
                host.bar_changed(one)
        self.keep_room()

    def keep_room(self) -> None:
        """Where the desktop does not know that our bar is one, it hears it in another way."""
        here = desk()
        if getattr(here, "native_bar", False):
            # The bar's own layer surface has the exclusive zone now; no invisible strip is needed.
            # _room stays for when Waybar starts or stops underneath it.
            QTimer.singleShot(500, self._room)
            return
        if here.loose:
            lift = int(win.reg_get(win.OWN_KEY, "BarUp", 0) or 0)
            here.room({} if away() else {b.on.name(): round((b.tall + lift) * b.on.devicePixelRatio()) for b in bars})
            QTimer.singleShot(500, self._room)

    def again(self) -> None:
        """After you chose another place for it, or Waybar instead of it."""
        self._screens = []
        self.make()

    def _room(self) -> None:
        """The screen has another size, or the panel of the desktop came or went."""
        now = [(s.name(), s.geometry().getRect(), s.devicePixelRatio()) for s in self._wanted()]
        if now != self._screens:
            self.make()
            return
        for one in bars:
            before = one.geometry()
            if before.y() != one.on.geometry().bottom() + 1 - one.tall - one.gap():
                one.place()

    def look(self) -> None:
        now = style.stamp()
        if now == self.stamp:
            return
        old, self.stamp = self.stamp, now
        look.load()
        if now[-2:] != old[-2:]:  # config.yaml
            config = self._config(self.config)
            if config != self.config:
                self.config = config
                from nebula_bar import popups

                popups.close()
                each(lambda one: one.setStyleSheet(style.sheet() + tips()))
                each(lambda one: one.fill(config))
                each(lambda one: one.fit_soon())
                return
        each(lambda one: one.restyle())


def here() -> Bar | None:
    """The bar on the screen you are looking at."""
    from PyQt6.QtGui import QCursor

    if not bars:
        return None
    if name := desk().out:
        if found := next((b for b in bars if b.on.name() == name), None):
            return found
    screen = QGuiApplication.screenAt(QCursor.pos())
    return next((b for b in bars if b.on is screen), bars[0])
