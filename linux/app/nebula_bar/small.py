"""The smaller popups of the bar."""

import os
import time
from typing import Any

import psutil
from PyQt6.QtCore import QPoint, QRectF, QSize, QTimer, Qt
from PyQt6.QtGui import QIcon, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Combo, Switch, button, glyph_icon, label, look, mark, when
from nebula_bar import net, programs
from nebula_bar.desk import desk, later
from nebula_bar.facts import amount, facts, speed
from nebula_bar.notices import notices
from nebula_bar.players import players
from nebula_bar.popups import Graph, Popup, card, empty, line, quietly, scroll, short, slider, tool
from nebula_bar.sound import sound
from nebula_bar.tray import tray


def row_button(sign: str, text: str, call: Any, hint: str = "") -> QPushButton:
    made = button(text, call, "line", hint)
    made.setIcon(glyph_icon(sign, 18, False))
    made.setIconSize(QSize(18, 18))
    return made


def in_thread(read: Any, show: Any) -> None:
    """read works in the background, show gets what it found, unless the popup is gone by then."""

    def work() -> None:
        found = read()

        def give() -> None:
            try:
                show(found)
            except RuntimeError:
                pass

        later(0, give)

    win.in_background(work)


class Home(Popup):
    wide = 268
    title = "Star menu"

    def build(self) -> None:
        import re

        from nebula_apps.hub import open_app
        from nebula_bar import bar

        self.page.setSpacing(1)
        options = ((bar.bars[0].config["widgets"].get("home") or {}).get("options") or {}) if bar.bars else {}
        apps = options.get("menu_list") or []
        columns = 2 if len(apps) > 14 else 1  # or it is higher than the screen
        rows = -(-len(apps) // columns)
        if columns == 2:
            self.setFixedWidth(460)
        sides = QGridLayout()
        sides.setSpacing(1)
        self.page.addLayout(sides)
        for index, one in enumerate(apps):
            title, where = str(one.get("title", "")), str(one.get("uri") or one.get("path") or "")
            sign = title[:1] if title and ord(title[0]) > 0xE000 else "\ue8a7"
            text = re.sub(r"^[\ue000-\uf8ff]\s*", "", title)

            def go(where: str = where) -> None:
                self.leave()
                open_app(where) if where.startswith("nebula:") else win.open_it(where)

            sides.addWidget(row_button(sign, text, go), index % rows, index // rows)
        self.page.addSpacing(8)
        grid = QGridLayout()
        grid.setSpacing(6)
        for i, (sign, text, what, sure) in enumerate((("\ue72e", "Lock", "lock", False), ("\ue708", "Sleep", "sleep", False), ("\ue77b", "Sign out", "out", True), ("\ue72c", "Restart", "restart", True), ("\ue7e8", "Shut down", "off", True))):
            made = button(f"{sign}  {text}", lambda what=what, sure=sure, text=text: self._power(what, sure, text), "tileb")
            grid.addWidget(made, i // 2, i % 2, 1, 2 if i == 4 else 1)
        self.page.addLayout(grid)
        self._asked = ""
        self.grid = grid

    def _power(self, what: str, sure: bool, text: str) -> None:
        """The big ones want a second click, so that nothing is lost by accident."""
        made = self.sender()
        if sure and self._asked != what:
            self._asked = what
            if isinstance(made, QPushButton):
                made.setText("Click again")
                mark(made, True)
                before = {"out": "\ue77b", "restart": "\ue72c", "off": "\ue7e8"}[what] + "  " + text

                def back() -> None:
                    try:
                        made.setText(before)
                        mark(made, False)
                        self._asked = ""
                    except RuntimeError:
                        pass

                QTimer.singleShot(3500, back)
            return
        self.leave()
        win.power(what)


class Tray(Popup):
    wide = 260
    title = "Running in the background"

    def build(self) -> None:
        self.page.addWidget(label(self.title, "dim"))
        self.grid = QGridLayout()
        self.grid.setSpacing(4)
        self.page.addLayout(self.grid)
        tray().changed.connect(self.fill)
        self.fill()

    def gone(self) -> None:
        tray().changed.disconnect(self.fill)

    def fill(self) -> None:
        empty(self.grid)
        for i, item in enumerate(tray().shown()):
            made = QPushButton()
            made.setObjectName("tileb")
            made.setFixedSize(52, 44)
            made.setIcon(item.icon())
            made.setIconSize(QSize(24, 24))
            made.setToolTip(item.title)
            made.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            spot = lambda one=made: one.mapToGlobal(QPoint(0, 0))  # noqa: E731
            made.clicked.connect(lambda _=False, one=item, s=spot: tray().click(one, s()))
            made.customContextMenuRequested.connect(lambda _p, one=item, s=spot: tray().click(one, s(), True))
            self.grid.addWidget(made, i // 4, i % 4)
        self.fresh()


# ------------------------------------------------ the numbers


class _Number(Popup):
    wide = 380
    key, most = "cpu", 100

    def build(self) -> None:
        self.number = label("", "huge")
        self.more = label("", "dim")
        self.more.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.head(self.title, tool("\ue9d9", self._tasks, "Task manager"))
        self.page.addLayout(line(self.number, None, self.more))
        self.graph = Graph(110, lambda: [list(facts().past[self.key])[-60:]])
        self.page.addWidget(self.graph)
        self.list = QVBoxLayout()
        self.list.setSpacing(2)
        self.page.addLayout(self.list)
        facts().fresh.connect(self.look)
        self.look()
        self.top()
        self.again = QTimer(self)
        self.again.timeout.connect(self.top)
        self.again.start(3000)

    def _tasks(self) -> None:
        from nebula_apps.hub import open_app

        self.leave()
        open_app("tasks")

    def gone(self) -> None:
        facts().fresh.disconnect(self.look)

    def look(self) -> None:
        self.graph.update()
        self.numbers()

    def numbers(self) -> None: ...
    def top(self) -> None: ...

    def show_top(self, rows: list[tuple[str, str]]) -> None:
        empty(self.list)
        for name, value in rows:
            words = label("")
            short(words, name, 250)
            self.list.addLayout(line(words, None, label(value, "dim")))
        self.fresh()


_known: dict[int, psutil.Process] = {}


def busiest(by: str) -> list[tuple[str, float]]:
    """Programs with the same name count as one."""
    sums: dict[str, float] = {}
    alive = set()
    for pid in psutil.pids():
        try:
            one = _known.get(pid) or psutil.Process(pid)
            _known[pid] = one
            alive.add(pid)
            with one.oneshot():
                value = one.cpu_percent() / (psutil.cpu_count() or 1) if by == "cpu" else one.memory_info().rss
                name = one.name()
        except (psutil.Error, OSError):
            continue
        sums[name] = sums.get(name, 0) + value
    for pid in set(_known) - alive:
        _known.pop(pid, None)
    return sorted(sums.items(), key=lambda item: -item[1])[:6]


class Cpu(_Number):
    title = "Processor"

    def numbers(self) -> None:
        self.number.setText(f"{facts().cpu:.0f}%")
        try:
            clock = psutil.cpu_freq()
        except Exception:
            clock = None
        from nebula_apps import choices

        heat = facts().heat
        said = [f"{heat:.0f}°C" if choices.metric() else f"{heat * 1.8 + 32:.0f}°F"] if heat else []
        said += [f"{clock.current / 1000:.1f} GHz"] if clock and clock.current else []
        said += [f"{psutil.cpu_count()} threads"]
        self.more.setText("   ".join(said))

    def top(self) -> None:
        in_thread(lambda: busiest("cpu"), lambda rows: self.show_top([(n, f"{v:.1f}%") for n, v in rows]))


class Memory(_Number):
    title, key = "Memory", "memory"

    def numbers(self) -> None:
        self.number.setText(f"{facts().memory:.0f}%")
        swap = psutil.swap_memory()
        self.more.setText(f"{amount(facts().used)} of {amount(facts().total)}" + (f"\nSwap: {amount(swap.used)}" if swap.used > 1 << 20 else ""))

    def top(self) -> None:
        in_thread(lambda: busiest("memory"), lambda rows: self.show_top([(n, amount(v)) for n, v in rows]))


class Gpu(_Number):
    title, key = "Graphics card", "gpu"

    def numbers(self) -> None:
        now = facts().gpu
        if not now:
            return
        self.number.setText(f"{now.utilization}%")
        said = ([f"{now.temp}°C"] if now.temp else []) + ([f"{now.mem_used / 1024:.1f} of {now.mem_total / 1024:.0f} GB"] if now.mem_total else [])
        self.more.setText("   ".join(said) + (f"\n{now.name}" if now.name else ""))


class Drives(Popup):
    wide = 360
    title = "Drives"

    def build(self) -> None:
        self.head("Drives")
        in_thread(win.drives, self._show)

    def _show(self, drives: list[tuple[str, str, int, int]]) -> None:
        from nebula_apps.hub import open_app

        for path, name, total, free in drives:
            if not total:
                continue
            share = QProgressBar()
            share.setTextVisible(False)
            share.setValue(round(100 * (1 - free / total)))
            title = name or ("This computer" if path == "/" else os.path.basename(path.rstrip("/")) or path)
            words = label("", "title")
            short(words, title, 190)

            def go(path: str = path) -> None:
                self.leave()
                open_app("files " + path)

            self.page.addWidget(card(line(words, None, tool("\ue8b7", go, "Open")), share, label(f"{amount(free)} free of {amount(total)}", "dim")))
        self.fresh()


class Traffic(Popup):
    wide = 380
    title = "Internet"

    def build(self) -> None:
        self.head("Internet")
        self.now = label("", "title")
        self.page.addWidget(self.now)
        self.graph = Graph(110, lambda: [list(facts().past["down"])[-90:], list(facts().past["up"])[-90:]], 0, speed)
        self.page.addWidget(self.graph)
        self.today, self.all = label("", "dim"), label("", "dim")
        self.page.addWidget(card(line(label("Today"), None, self.today), line(label("Since you have the bar"), None, self.all)))
        facts().fresh.connect(self.look)
        self.look()

    def gone(self) -> None:
        facts().fresh.disconnect(self.look)

    def look(self) -> None:
        self.now.setText(f"\ue74b {speed(facts().down)}     \ue74a {speed(facts().up)}")
        today, all_ = facts().sums()
        self.today.setText(f"\ue74b {amount(today[0])}   \ue74a {amount(today[1])}")
        self.all.setText(f"\ue74b {amount(all_[0])}   \ue74a {amount(all_[1])}")
        self.graph.update()


# ------------------------------------------------ sound


class Cover(QWidget):
    def __init__(self, size: int):
        super().__init__()
        self.setFixedSize(size, size)
        self.picture = QPixmap()

    def set(self, image: Any) -> None:
        self.picture = QPixmap.fromImage(image) if image is not None and not image.isNull() else QPixmap()
        self.update()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), 9, 9)
        paint.setClipPath(shape)
        if self.picture.isNull():
            paint.fillPath(shape, look.gradient(0, 0, self.width(), self.height(), 120))
            glyph_icon("\ue8d6", 24, False).paint(paint, self.rect().adjusted(self.width() // 3, self.width() // 3, -self.width() // 3, -self.width() // 3))
            return
        side = min(self.picture.width(), self.picture.height())
        paint.drawPixmap(QRectF(self.rect()), self.picture, QRectF((self.picture.width() - side) / 2, (self.picture.height() - side) / 2, side, side))


def _clock(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}" if seconds >= 3600 else f"{seconds // 60}:{seconds % 60:02d}"


class Player(QWidget):
    """Cover, title, buttons and where in the song you are. Also in the control center."""

    def __init__(self, wide: int, cover: int = 96):
        super().__init__()
        self.wide = wide - cover - 14
        self.cover = Cover(cover)
        self.title, self.artist = label("", "big"), label("", "dim")
        self.back = tool("\ue892", lambda: players().do("back"), "The one before")
        self.play = tool("\ue768", lambda: players().do("play"), "Play or pause")
        self.next = tool("\ue893", lambda: players().do("next"), "The next one")
        self.spot = slider(0, lambda _v: None, 0, 1000)
        self.spot.sliderReleased.connect(self._seek)
        self.here, self.end = label("0:00", "line2"), label("0:00", "line2")
        side = QVBoxLayout()
        side.setSpacing(2)
        side.addWidget(self.title)
        side.addWidget(self.artist)
        side.addStretch(1)
        side.addLayout(line(None, self.back, self.play, self.next, None))
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        top.setSpacing(14)
        top.addWidget(self.cover)
        top.addLayout(side, 1)
        whole.addLayout(top)
        self.bottom = QWidget()
        low = QHBoxLayout(self.bottom)
        low.setContentsMargins(0, 0, 0, 0)
        for one in (self.here, self.spot, self.end):
            low.addWidget(one)
        whole.addWidget(self.bottom)
        self.tick = QTimer(self)
        self.tick.timeout.connect(self._move)
        self.tick.start(500)
        players().changed.connect(self.look)
        self.look()

    def look(self) -> None:
        now = players().now
        short(self.title, now.get("title") or "Nothing is playing", self.wide)
        short(self.artist, now.get("artist") or "", self.wide)
        self.cover.set(now.get("cover"))
        self.play.setText("\ue769" if now.get("playing") else "\ue768")
        for one, name in ((self.back, "can_back"), (self.next, "can_next")):
            one.setEnabled(bool(now.get(name)))
        self.play.setEnabled(bool(now))
        self.bottom.setVisible(now.get("long", 0) > 1)
        self.spot.setEnabled(bool(now.get("can_seek")))
        self._move()

    def _move(self) -> None:
        long = players().now.get("long", 0)
        if long > 1:
            spot = min(long, players().spot())
            quietly(self.spot, round(1000 * spot / long))
            self.here.setText(_clock(spot))
            self.end.setText(_clock(long))

    def _seek(self) -> None:
        players().seek(players().now.get("long", 0) * self.spot.value() / 1000)


class Media(Popup):
    wide = 400
    title = "Now playing"
    sky = "panel-wide.png"

    def build(self) -> None:
        self.page.addWidget(Player(self.wide - 32))
        if sound().there:
            self.level = slider(sound().level, sound().set_level)
            self.page.addLayout(line(label("\ue767", "icon"), self.level))
            sound().changed.connect(self.look)
        players().changed.connect(self._still)

    def _still(self) -> None:
        if not players().now:
            self.leave()

    def look(self) -> None:
        quietly(self.level, sound().level)

    def gone(self) -> None:
        players().changed.disconnect(self._still)
        if sound().there:
            sound().changed.disconnect(self.look)


def app_name(app: dict[str, Any]) -> str:
    facts_ = app.get("properties") or {}
    return str(facts_.get("application.name") or facts_.get("media.name") or "A program")


class Volume(Popup):
    wide = 380
    title = "Volume"

    def build(self) -> None:
        self.head("Volume", tool("\ue713", self._more, "All sound settings"))
        self.sign = tool("\ue767", sound().flip_mute, "Mute")
        self.level = slider(sound().level, sound().set_level)
        self.number = label("", "title")
        self.number.setFixedWidth(34)
        self.page.addLayout(line(self.sign, self.level, self.number))
        self.device = Combo()
        self.device.activated.connect(lambda _i: sound().use(self.device.currentData()))
        self.page.addWidget(self.device)
        self.apps = QVBoxLayout()
        self.apps.setSpacing(6)
        self.page.addLayout(self.apps)
        self._drawn: Any = None
        self._apps: dict[int, tuple[Any, Any]] = {}
        sound().changed.connect(self.look)
        self.look()

    def _more(self) -> None:
        from nebula_apps.hub import open_app

        self.leave()
        open_app("settings sound")

    def gone(self) -> None:
        sound().changed.disconnect(self.look)

    def look(self) -> None:
        now = sound()
        self.sign.setText("\ue74f" if now.mute else "\ue767")
        quietly(self.level, now.level)
        self.number.setText(str(now.level))
        names = [(str(s.get("description") or s["name"]), s["name"]) for s in now.sinks]
        if [(self.device.itemText(i), self.device.itemData(i)) for i in range(self.device.count())] != names:
            self.device.clear()
            for name in names:
                self.device.addItem(*name)
        self.device.setCurrentIndex(max(0, self.device.findData(now.out)))
        from nebula_bar.sound import _percent

        shape = [(a.get("index"), app_name(a)) for a in now.apps]
        if shape != self._drawn:
            self._drawn = shape
            empty(self.apps)
            self._apps = {}
            if now.apps:
                self.apps.addWidget(label("Programs", "h2"))
            for app in now.apps:
                number = int(app.get("index", 0))
                facts_ = app.get("properties") or {}
                name = app_name(app)
                program = programs.every().get(programs.by_name(str(facts_.get("application.process.binary") or name)).rsplit("/", 1)[-1].removesuffix(".desktop"))
                sign = QPushButton()
                sign.setObjectName("tool")
                sign.setIcon(programs.icon_for(program, name))
                sign.setIconSize(QSize(22, 22))
                sign.setToolTip(f"Mute {name}")
                level = slider(_percent(app), lambda v, n=number: sound().set_app(n, v))
                sign.clicked.connect(lambda _=False, n=number: self._mute(n))
                words = label("", "line2")
                short(words, name, 270)
                side = QVBoxLayout()
                side.setSpacing(1)
                side.addWidget(words)
                side.addWidget(level)
                self.apps.addLayout(line(sign, side))
                self._apps[number] = (sign, level)
            self.fresh()
        for app in now.apps:
            sign, level = self._apps[int(app.get("index", 0))]
            quietly(level, _percent(app))
            mark(sign, bool(app.get("mute")))

    @staticmethod
    def _mute(number: int) -> None:
        app = next((a for a in sound().apps if a.get("index") == number), None)
        if app:
            sound().mute_app(number, not app.get("mute"))


class Microphone(Popup):
    wide = 340
    title = "Microphone"

    def build(self) -> None:
        self.head("Microphone")
        self.sign = tool("\ue720", sound().flip_mic, "Mute")
        self.level = slider(sound().mic_level, sound().set_mic)
        self.number = label("", "title")
        self.number.setFixedWidth(34)
        self.page.addLayout(line(self.sign, self.level, self.number))
        self.device = Combo()
        self.device.activated.connect(lambda _i: sound().use_mic(self.device.currentData()))
        self.page.addWidget(self.device)
        sound().changed.connect(self.look)
        self.look()

    def gone(self) -> None:
        sound().changed.disconnect(self.look)

    def look(self) -> None:
        now = sound()
        self.sign.setText("\uf12e" if now.mic_mute else "\ue720")
        quietly(self.level, now.mic_level)
        self.number.setText(str(now.mic_level))
        names = [(str(s.get("description") or s["name"]), s["name"]) for s in now.sources]
        if [(self.device.itemText(i), self.device.itemData(i)) for i in range(self.device.count())] != names:
            self.device.clear()
            for name in names:
                self.device.addItem(*name)
        self.device.setCurrentIndex(max(0, self.device.findData(now.into)))


# ------------------------------------------------ the network


class Wifi(Popup):
    wide, tall = 360, 440
    title = "Wi-Fi"

    def build(self) -> None:
        self.on = Switch(False)
        self.on.hide()
        self.on.changed.connect(self._flip)
        self.head("Network", tool("\ue72c", lambda: self.look(True), "Look again"), self.on)
        self.said = label("Looking...", "dim", True)
        self.page.addWidget(self.said)
        inside = QWidget()
        self.list = QVBoxLayout(inside)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.setSpacing(2)
        self.list.addStretch(1)
        self.page.addWidget(scroll(inside), 1)
        self.busy = ""
        self.open = ""
        self.look()

    def _flip(self, on: bool) -> None:
        self.said.setText("One moment...")
        in_thread(lambda: (net.set_wifi(on), time.sleep(1.5 if on else 0.3)), lambda _x: self.look(on))

    def look(self, again: bool = False) -> None:
        def read() -> Any:
            wifi = net.has_wifi()
            on = wifi and net.wifi_on()
            return wifi, on, net.networks(again) if on else [], net.state()

        in_thread(read, self._show)

    def _show(self, found: Any) -> None:
        wifi, on, networks, now = found
        self.on.setVisible(wifi)
        if self.on.on != on:
            self.on.set(on)
        kind = {"cable": "Connected with a cable", "vpn": "Connected through a VPN", "wifi": f"Connected to {now['name']}"}.get(now["kind"], "Not connected")
        self.said.setText(kind if wifi or now["kind"] else "This computer has no Wi-Fi, or NetworkManager is not running.")
        if self.busy or self.open:
            return
        empty(self.list)
        for one in networks[:30]:
            sign = ["\ue871", "\ue872", "\ue873", "\ue874", "\ue701"][min(4, one["strength"] // 20)]
            made = row_button(sign, one["name"], lambda one=one: self._click(one), f"{one['strength']}%" + (", locked" if one["locked"] else ", open to everybody"))
            mark(made, one["on"])
            self.list.addWidget(made)
        self.list.addStretch(1)

    def _click(self, one: dict[str, Any]) -> None:
        name = one["name"]
        self.open = name
        empty(self.list)
        self.list.addWidget(label(name, "big"))
        if one["on"]:
            self.list.addLayout(line(button("Disconnect", lambda: self._do(lambda: net.leave(name) or "", "")), button("Forget it", lambda: self._do(lambda: net.forget(name) or "", "")), None))
        elif one["company"] and not one["known"]:
            from nebula_bar import sets

            who, secret = QLineEdit(), QLineEdit()
            who.setPlaceholderText("Your name there")
            secret.setPlaceholderText("Password")
            secret.setEchoMode(QLineEdit.EchoMode.Password)
            enter = lambda: self._do(lambda: sets.wifi_company(name, who.text().strip(), secret.text()), name) if who.text().strip() and secret.text() else self.said.setText("It needs your name and password.")  # noqa: E731
            secret.returnPressed.connect(enter)
            self.list.addWidget(who)
            self.list.addWidget(secret)
            self.list.addLayout(line(button("Connect", enter, "main"), None))
            who.setFocus()
        elif one["locked"] and not one["known"]:
            field = QLineEdit()
            field.setEchoMode(QLineEdit.EchoMode.Password)
            field.setPlaceholderText("Password")
            go = lambda: self._do(lambda: net.join(name, field.text()), name) if len(field.text()) >= 8 else self.said.setText("A password has 8 letters or more.")  # noqa: E731
            field.returnPressed.connect(go)
            self.list.addWidget(field)
            self.list.addLayout(line(button("Connect", go, "main"), None))
            field.setFocus()
        else:
            self._do(lambda: net.join(name, known=one["known"]), name)
        self.list.addWidget(row_button("\ue72b", "Back to the list", self._back))
        self.list.addStretch(1)

    def _back(self) -> None:
        self.open = self.busy = ""
        self.look()

    def _do(self, call: Any, name: str) -> None:
        self.busy = name or "x"
        self.said.setText(f"Connecting to {name}..." if name else "One moment...")

        def done(wrong: str) -> None:
            self.busy = ""
            if wrong:
                self.said.setText(wrong)
                return
            self.open = ""
            from nebula_bar.watch import network

            network().look()
            self.look()

        in_thread(call, done)


class Bluetooth(Popup):
    wide, tall = 340, 400
    title = "Bluetooth"
    SIGNS = {"audio-headphones": "\ue7f6", "audio-headset": "\ue95b", "audio-card": "\ue7f5", "phone": "\ue8ea", "computer": "\ue977", "input-keyboard": "\ue765", "input-mouse": "\ue962", "input-gaming": "\ue7fc", "camera-photo": "\ue722"}

    def build(self) -> None:
        self.on = Switch(False)
        self.on.changed.connect(self._flip)
        self.head("Bluetooth", tool("\ue72c", self._search, "Look for new ones"), self.on)
        self.said = label("Looking...", "dim", True)
        self.page.addWidget(self.said)
        inside = QWidget()
        self.list = QVBoxLayout(inside)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.setSpacing(2)
        self.page.addWidget(scroll(inside), 1)
        self.busy = False
        self.look()
        self.again = QTimer(self)
        self.again.timeout.connect(self.look)
        self.again.start(3000)

    def _flip(self, on: bool) -> None:
        in_thread(lambda: net.set_blue(on), lambda _x: QTimer.singleShot(800, self.look))

    def _search(self) -> None:
        net.look_for()
        self.said.setText("Looking for new ones. Put the other one in pairing mode.")

    def look(self) -> None:
        if not self.busy and not self.leaving:
            in_thread(lambda: (net.blue_on(), net.blue_devices()), self._show)

    def _show(self, found: Any) -> None:
        on, devices = found
        if on is None:
            self.said.setText("This computer has no Bluetooth, or it is not running.")
            self.on.hide()
            return
        if self.on.on != on:
            self.on.set(on)
        if self.said.text() == "Looking..." or not on:
            self.said.setText("Click one to connect or disconnect it." if on else "It is off.")
        if self.busy:
            return
        empty(self.list)
        for one in devices if on else []:
            text = one["name"] + (f"   {one['battery']}%" if one["battery"] is not None else "")
            made = row_button(self.SIGNS.get(one["kind"], "\ue702"), text, lambda one=one: self._click(one), "Connected" if one["on"] else "" if one["paired"] else "New")
            mark(made, one["on"])
            made.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            if one["paired"]:
                made.customContextMenuRequested.connect(lambda _p, one=one: self._do(one, "Remove", f"{one['name']} is forgotten."))
                made.setToolTip(made.toolTip() + "\nRight-click to forget it")
            self.list.addWidget(made)
        self.list.addStretch(1)

    def _click(self, one: dict[str, Any]) -> None:
        self._do(one, "Disconnect" if one["on"] else "Connect" if one["paired"] else "Pair", "")

    def _do(self, one: dict[str, Any], what: str, after: str) -> None:
        self.busy = True
        self.said.setText(f"One moment, {one['name']}...")

        def done(wrong: str) -> None:
            self.busy = False
            self.said.setText(wrong or after or ("Connected." if what != "Disconnect" else "Disconnected."))
            from nebula_bar.watch import bluetooth

            bluetooth().look()
            self.look()

        in_thread(lambda: net.blue_do(one["path"], what), done)


# ------------------------------------------------ notifications, updates and the trash


class Bell(Popup):
    wide, tall = 380, 480
    title = "Notifications"
    sky = "panel-tall.png"

    def build(self) -> None:
        from nebula_bar import power

        self.quiet = Switch(False)
        self.quiet.setToolTip("Do not disturb")
        self.quiet.changed.connect(lambda on: in_thread(lambda: power.set_quiet(on), self._tell))
        in_thread(power.quiet, lambda on: self.quiet.set(on) if on != self.quiet.on else None)
        self.head("Notifications", label("Quiet", "dim"), self.quiet)
        inside = QWidget()
        self.list = QVBoxLayout(inside)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.setSpacing(8)
        self.page.addWidget(scroll(inside), 1)
        self.clear = button("Clear all", lambda: notices().drop())
        self.page.addWidget(self.clear)
        notices().changed.connect(self.fill)
        self.fill()
        notices().seen()

    def _tell(self, _x: Any) -> None:
        from nebula_bar import bar

        bar.each(lambda one: one.parts["notifications"].ask() if "notifications" in one.parts else None)  # type: ignore[attr-defined]

    def gone(self) -> None:
        notices().changed.disconnect(self.fill)

    def fill(self) -> None:
        empty(self.list)
        all_ = notices().all
        self.clear.setVisible(bool(all_))
        if not all_:
            self.list.addStretch(1)
            words = label("Nothing new", "dim")
            words.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.list.addWidget(words)
        for one in all_[:40]:
            program = programs.every().get(one["entry"]) or next((p for p in programs.every().values() if p.name == one["app"]), None)
            icon = programs.named(one["icon"].removeprefix("file://")) if one["icon"] else QIcon()
            if icon.isNull():
                icon = programs.icon_for(program, one["app"])
            sign = QLabel()
            sign.setPixmap(programs.picture(icon, 20, self.devicePixelRatioF()))
            cross = button("\ue8bb", lambda one=one: notices().drop(one), "cross", "Away with it")
            made = card(line(sign, label(one["app"], "dim"), None, label(when(one["when"]).removeprefix("Today, "), "line2"), cross), label(one["title"], "title", True), *([label(one["text"][:400], "", True)] if one["text"] else []), space=4)
            if program:
                made.setCursor(Qt.CursorShape.PointingHandCursor)
                made.mouseReleaseEvent = lambda _e, p=program, one=one: self._open(p, one)  # type: ignore[method-assign,assignment]
            self.list.addWidget(made)
        self.list.addStretch(1)

    def _open(self, program: Any, one: Any) -> None:
        found = next((w for w in desk().windows if programs.of_window(w) is program), None)
        desk().activate(found.hwnd) if found else programs.launch(program)
        notices().drop(one)
        self.leave()


class Updates(Popup):
    wide = 340
    title = "Updates"

    def build(self) -> None:
        from nebula_bar import bar

        self.head("Updates for your system")
        found: tuple[list[str], str] = ([], "")
        if bar.bars and (part := bar.bars[0].parts.get("updates")):
            found = part.found  # type: ignore[attr-defined]
        names, command = found
        self.page.addWidget(label(", ".join(names[:24]) + (f" and {len(names) - 24} more" if len(names) > 24 else "") or "Everything is up to date.", "dim", True))
        if command:
            self.page.addWidget(label("It opens a terminal and asks for your password.", "line2", True))
            self.page.addWidget(button(f"Install {len(names)}", lambda: (self.leave(), win.terminal("", f"sh -c {_quoted(command + '; echo; echo Done. You can close this.; read x')}")), "main"))


def _quoted(text: str) -> str:
    import shlex

    return shlex.quote(text)


class Bin(Popup):
    wide = 300
    title = "Trash"

    def build(self) -> None:
        self.head("Empty the trash?")
        self.said = label("Counting...", "dim", True)
        self.page.addWidget(self.said)
        self.go = button("Empty it", self._empty, "main")
        self.page.addLayout(line(self.go, button("No", self.leave), None))
        self.go.setEnabled(False)
        in_thread(win.recycle_bin, self._show)

    def _show(self, found: tuple[int, int]) -> None:
        size, count = found
        self.go.setEnabled(bool(count))
        self.said.setText(f"{count} thing{'s' if count != 1 else ''}, {amount(size)}. They can't be brought back." if count else "It is empty already.")
        self.fresh()

    def _empty(self) -> None:
        self.leave()

        def after(_x: Any) -> None:
            from nebula_bar import bar

            bar.each(lambda one: one.parts["bin"].look() if "bin" in one.parts else None)

        in_thread(win.empty_recycle_bin, after)


