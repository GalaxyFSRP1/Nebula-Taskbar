"""The player for music and films, and the voice recorder."""

import os
import random
from datetime import datetime
from typing import Any

from PyQt6.QtCore import QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QIcon, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMenu, QSlider, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Ask, NebulaWindow, art, button, glyph_icon, label, look, mark, read_json, toast, write_json
from nebula_apps.sounding import FILMS, SOUNDS, Recorder, Screen, facts, make

SPEEDS = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0)


def clock(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 3600}:{whole // 60 % 60:02d}:{whole % 60:02d}" if whole >= 3600 else f"{whole // 60}:{whole % 60:02d}"


def ending(path: str) -> str:
    return path.lower().rsplit(".", 1)[-1]


class Line(QSlider):
    """A click goes right to that place."""

    def __init__(self, moved: Any, most: int = 1000):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(0, most)
        self.moved = moved

    def _to(self, event: Any) -> None:
        self.setValue(round(self.maximum() * min(1.0, max(0.0, (event.position().x() - 8) / max(1, self.width() - 16)))))
        self.moved(self.value())

    def mousePressEvent(self, ev: Any) -> None:
        self.setSliderDown(True)
        self._to(ev)

    def mouseMoveEvent(self, ev: Any) -> None:
        self._to(ev)

    def mouseReleaseEvent(self, ev: Any) -> None:
        self.setSliderDown(False)

    def wheelEvent(self, e: Any) -> None:
        self.setValue(self.value() + (self.maximum() // 25 or 1) * (1 if e.angleDelta().y() > 0 else -1))
        self.moved(self.value())


class Cover(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.picture = QPixmap()
        self.setFixedSize(64, 64)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), 10, 10)
        paint.setClipPath(shape)
        if self.picture.isNull():
            paint.fillPath(shape, look.gradient(0, 0, 64, 64, 150))
            glyph_icon("\ue767", 32, False).paint(paint, self.rect().adjusted(16, 16, -16, -16))
        else:
            side = min(self.picture.width(), self.picture.height())
            paint.drawPixmap(self.rect(), self.picture, self.picture.rect().adjusted((self.picture.width() - side) // 2, (self.picture.height() - side) // 2, -(self.picture.width() - side) // 2, -(self.picture.height() - side) // 2))


class Music(NebulaWindow):
    app_name, app_code = "Music", "\ue767"

    def __init__(self, path: str = ""):
        super().__init__("Music and films", (900, 640), (620, 400))
        self.saved = read_json(art("music.json"), {})
        self.engine: Any = None
        self.screen_ = Screen(self)
        self.destroyed.connect(self.screen_.deleteLater)
        self.songs: list[str] = []
        self.now = ""
        self.played: list[str] = []
        self.setAcceptDrops(True)
        self.tools.addWidget(button("\ue8b7", self.pick_folder, "tool", "A folder"))
        self.tools.addWidget(button("\ue710", self.pick_files, "tool", "Files"))
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 14, 14)
        room.setSpacing(10)
        head = QHBoxLayout()
        self.where = label("", "dim")
        head.addWidget(self.where, 1)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a song")
        self.find.setFixedWidth(250)
        self.find.textChanged.connect(self._show)
        head.addWidget(self.find)
        room.addLayout(head)
        self.list = QListWidget()
        self.list.setIconSize(QSize(18, 18))
        self.list.itemActivated.connect(lambda item: self.play(item.data(Qt.ItemDataRole.UserRole)))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        room.addWidget(self.list, 1)
        foot = QHBoxLayout()
        foot.setSpacing(12)
        self.cover = Cover()
        foot.addWidget(self.cover)
        middle = QVBoxLayout()
        middle.setSpacing(3)
        self.name = label("Nothing is playing", "big")
        self.who = label("Pick a song, or drop files here", "dim")
        self.name.setMinimumWidth(10)
        middle.addWidget(self.name)
        middle.addWidget(self.who)
        line = QHBoxLayout()
        self.at = label("0:00", "dim")
        self.line = Line(self._seek)
        self.end = label("0:00", "dim")
        for part, stretch in ((self.at, 0), (self.line, 1), (self.end, 0)):
            line.addWidget(part, stretch)
        middle.addLayout(line)
        foot.addLayout(middle, 1)
        keys = QHBoxLayout()
        keys.setSpacing(4)
        self.mix = button("Mix", lambda: self._flip("mix"), "nav", "In any order")
        self.again_ = button("Again", self._again, "nav", "What happens after the last song")
        keys.addWidget(self.mix)
        keys.addWidget(button("\ue892", self.back, "tool", "The one before"))
        self.go_ = button("\ue768", self.flip, "main", "Play or pause (Space)")
        self.go_.setFixedSize(46, 40)
        keys.addWidget(self.go_)
        keys.addWidget(button("\ue893", self.next, "tool", "The next one"))
        keys.addWidget(self.again_)
        self.speed = button("1x", self._speed, "nav", "How fast")
        keys.addWidget(self.speed)
        foot.addLayout(keys)
        self.loud = Line(self._loud, 100)
        self.loud.setFixedWidth(96)
        self.loud.setValue(int(self.saved.get("volume", 70)))
        self.loud.setToolTip("How loud")
        foot.addWidget(self.loud)
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        mark(self.mix, bool(self.saved.get("mix")))
        self._again(0)
        self.clock = QTimer(self)
        self.clock.setInterval(400)
        self.clock.timeout.connect(self._tick)
        self.clock.start()
        if path and os.path.exists(path):
            self.go(path)
        else:
            folder = str(self.saved.get("folder") or win.known_folder("Music"))
            self.open_folder(folder if os.path.isdir(folder) else win.known_folder("Music"))

    # ---- the list

    def go(self, path: str) -> None:
        if os.path.isdir(path):
            self.open_folder(path)
        elif os.path.isfile(path):
            self.open_folder(os.path.dirname(path), quiet=True)
            if path not in self.songs:
                self.songs.insert(0, path)
                self._show()
            self.play(path)

    def open_folder(self, folder: str, quiet: bool = False) -> None:
        def work() -> None:
            found = []
            for place, folders, names in os.walk(folder):
                folders[:] = sorted((f for f in folders if not f.startswith(".")), key=str.lower)
                if place[len(folder) :].count(os.sep) >= 5:
                    folders.clear()
                found += [os.path.join(place, n) for n in sorted(names, key=str.lower) if ending(n) in SOUNDS | FILMS]
                if len(found) > 8000:
                    break
            self.fresh = found

        self.where.setText(folder)
        self.saved["folder"] = folder
        if quiet:  # only that one folder, right now
            try:
                self.songs = [os.path.join(folder, n) for n in sorted(os.listdir(folder), key=str.lower) if ending(n) in SOUNDS | FILMS]
            except OSError:
                self.songs = []
            self._show()
        else:
            self.fresh: list[str] | None = None
            win.in_background(work)
            self.songs = []
            self._show()

    def _show(self) -> None:
        self.list.clear()
        words = self.find.text().lower().split()
        song, film = glyph_icon("\ue767", 18), glyph_icon("\ue714", 18)
        for path in self.songs:
            name = os.path.splitext(os.path.basename(path))[0]
            if all(w in path.lower() for w in words):
                item = QListWidgetItem(film if ending(path) in FILMS else song, name)
                item.setData(Qt.ItemDataRole.UserRole, path)
                item.setToolTip(path)
                self.list.addItem(item)
                if path == self.now:
                    self.list.setCurrentItem(item)
        if not self.list.count():
            item = QListWidgetItem("Nothing found here. Choose a folder with music at the top." if not words else "Nothing with that name")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)

    def _menu(self, spot: Any) -> None:
        item = self.list.itemAt(spot)
        path = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not path:
            return
        from nebula_apps.hub import open_app

        menu = QMenu(self)
        menu.addAction("Play", lambda: self.play(path))
        menu.addAction("Show it in its folder", lambda: open_app(f'files "{os.path.dirname(path)}"'))
        menu.addAction("Take it off the list", lambda: (self.songs.remove(path), self._show()))
        menu.exec(self.list.mapToGlobal(spot))

    def pick_folder(self) -> None:
        if folder := QFileDialog.getExistingDirectory(self, "A folder with music", str(self.saved.get("folder") or win.known_folder("Music"))):
            self.open_folder(os.path.normpath(folder))

    def pick_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Music and films", win.known_folder("Music"), "Music and films (" + " ".join("*." + e for e in sorted(SOUNDS | FILMS)) + ")")
        self.add([os.path.normpath(p) for p in paths])

    def add(self, paths: list[str]) -> None:
        new = [p for p in paths if ending(p) in SOUNDS | FILMS and p not in self.songs]
        self.songs = new + self.songs
        self._show()
        if new:
            self.play(new[0])

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()

    def dropEvent(self, a0: Any) -> None:
        paths = [os.path.normpath(u.toLocalFile()) for u in a0.mimeData().urls() if u.toLocalFile()]
        if paths and os.path.isdir(paths[0]):
            self.open_folder(paths[0])
        else:
            self.add(paths)

    # ---- playing

    def play(self, path: str | None) -> None:
        if not path:
            return
        self._quiet()
        self.now = path
        self.played = [*self.played[-200:], path]
        try:
            self.engine = make(path, self.screen_, self.loud.value() / 100)
        except OSError as error:
            toast(self, str(error))
            self.go_.setText("\ue768")
            return
        self.speed.setText("1x")
        about = facts(path)
        self.name.setText(about.get("title") or os.path.splitext(os.path.basename(path))[0])
        self.who.setText("   ".join(p for p in (about.get("artist"), about.get("album")) if p) or os.path.basename(os.path.dirname(path)))
        self.cover.picture = QPixmap()
        if about.get("cover"):
            self.cover.picture.loadFromData(about["cover"])
        self.cover.update()
        self.screen_.setWindowTitle(self.name.text())
        self.screen_.setWindowIcon(self.windowIcon() if self.cover.picture.isNull() else QIcon(self.cover.picture))
        self.film = False
        for row in range(self.list.count()):
            if self.list.item(row).data(Qt.ItemDataRole.UserRole) == path:  # type: ignore[union-attr]
                self.list.setCurrentRow(row)
        self._tick()

    def _quiet(self) -> None:
        engine, self.engine = self.engine, None
        if engine:
            engine.close()

    def stop(self) -> None:
        """The window of the film was closed."""
        if self.film:
            self.film = False
            self._quiet()
            self._still()

    def _still(self) -> None:
        self.go_.setText("\ue768")
        self.line.setValue(0)
        self.at.setText("0:00")

    def flip(self) -> None:
        if not self.engine:
            item = self.list.currentItem()
            self.play(self.now or (item.data(Qt.ItemDataRole.UserRole) if item else None) or (self.songs[0] if self.songs else None))
        elif self.engine.state() == "play":
            self.engine.pause()
        else:
            self.engine.play()
        QTimer.singleShot(60, self._tick)

    def jump(self, by: float) -> None:
        if self.engine:
            self.engine.seek(max(0.0, min(self.engine.length() - 0.5, self.engine.at() + by)))
            self._tick()

    def _seek(self, value: int) -> None:
        if self.engine:
            self.engine.seek(value / 1000 * self.engine.length())

    def _loud(self, value: int) -> None:
        self.saved["volume"] = value
        if self.engine:
            self.engine.volume(value / 100)

    def next(self, by: int = 1) -> None:
        if not self.songs:
            return
        if self.saved.get("mix") and by > 0:
            others = [s for s in self.songs if s not in self.played[-len(self.songs) // 2 :]] or self.songs
            self.play(random.choice(others))
        else:
            place = self.songs.index(self.now) if self.now in self.songs else -1
            self.play(self.songs[(place + by) % len(self.songs)])

    def back(self) -> None:
        if self.engine and self.engine.at() > 4:
            self.engine.seek(0)
        elif self.saved.get("mix") and len(self.played) > 1:
            self.played.pop()
            self.play(self.played.pop())
        else:
            self.next(-1)

    def _flip(self, what: str) -> None:
        self.saved[what] = not self.saved.get(what)
        mark(self.mix, bool(self.saved.get("mix")))

    def _again(self, step: int = 1) -> None:
        now = (int(self.saved.get("again", 1)) + step) % 3
        self.saved["again"] = now
        self.again_.setText(("Stop after", "All again", "One again")[now])
        mark(self.again_, now > 0)

    def _speed(self) -> None:
        now = float(self.speed.text()[:-1])
        new = SPEEDS[(SPEEDS.index(now) + 1) % len(SPEEDS)]
        self.speed.setText(f"{new:g}x")
        if self.engine:
            self.engine.speed(new)

    def _tick(self) -> None:
        if (found := getattr(self, "fresh", None)) is not None:
            self.fresh = None
            self.songs = found
            self._show()
        if not self.engine:
            return
        state = self.engine.state()
        if state == "bad":
            self._quiet()
            self._still()
            toast(self, "This file can't be played")
            return
        if state == "end":
            again = self.saved.get("again", 1)
            if again == 2:
                self.play(self.now)
            elif again == 1 or self.songs and self.now != self.songs[-1]:
                self.next()
            else:
                self._quiet()
                self._still()
            return
        self.go_.setText("\ue769" if state == "play" else "\ue768")
        if state == "play" and not self.film and self.engine.film():
            self.film = True
            self.screen_.show()
        elif self.screen_.isVisible() and not self.film and ending(self.now) not in FILMS:
            self.screen_.hide()
        long, at = self.engine.length(), self.engine.at()
        self.at.setText(clock(at))
        self.end.setText(clock(long))
        if long and not self.line.isSliderDown():
            self.line.setValue(round(1000 * at / long))

    def closeEvent(self, a0: Any) -> None:
        self._quiet()
        self.film = False
        self.screen_.close()
        write_json(art("music.json"), self.saved)
        super().closeEvent(a0)

    def keyPressEvent(self, a0: Any) -> None:
        K = Qt.Key
        jobs = {K.Key_Space: self.flip, K.Key_Left: lambda: self.jump(-10), K.Key_Right: lambda: self.jump(10), K.Key_N: self.next, K.Key_B: self.back}
        if a0.key() in jobs:
            jobs[a0.key()]()


class Red(QWidget):
    """The big round button. It breathes while it records."""

    def __init__(self, action: Any):
        super().__init__()
        self.action, self.on, self.turn = action, False, 0.0
        self.setFixedSize(150, 150)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Record")

    def mouseReleaseEvent(self, a0: Any) -> None:
        self.action()

    def paintEvent(self, a0: Any) -> None:
        import math

        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(Qt.PenStyle.NoPen)
        middle = self.rect().toRectF().center()
        wave = math.sin(self.turn) * 7 if self.on else 0
        for size, alpha in ((70 + wave / 2, 40), (61 + wave / 3, 80), (51, 255)):
            paint.setBrush(look.gradient(20, 20, 130, 130, alpha))
            paint.drawEllipse(middle, size, size)
        if self.on:
            paint.setBrush(Qt.GlobalColor.white)
            paint.drawRoundedRect(QRectF(middle.x() - 15, middle.y() - 15, 30, 30), 6, 6)
        else:
            glyph_icon("\ue720", 40, False).paint(paint, self.rect().adjusted(54, 54, -54, -54))


class Recordings(NebulaWindow):
    app_name, app_code = "Recorder", "\ue720"

    def __init__(self, _: str = ""):
        super().__init__("Voice recorder", (720, 520), (560, 400))
        self.recorder = Recorder()
        self.engine: Any = None
        self.screen_ = Screen(self)
        self.destroyed.connect(self.screen_.deleteLater)
        self.playing = ""
        self.folder = os.path.join(win.known_folder("Music"), "Recordings")
        room = QHBoxLayout()
        room.setContentsMargins(16, 6, 16, 16)
        room.setSpacing(16)
        left = QVBoxLayout()
        left.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.setSpacing(12)
        self.red = Red(self.flip)
        left.addWidget(self.red, 0, Qt.AlignmentFlag.AlignCenter)
        self.time = label("0:00", "h1")
        self.time.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.time.setMinimumWidth(190)
        left.addWidget(self.time)
        self.said = label("Click to record", "dim")
        self.said.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.said)
        self.wait = button("Pause", self.pause)
        self.wait.hide()
        left.addWidget(self.wait, 0, Qt.AlignmentFlag.AlignCenter)
        room.addLayout(left)
        self.list = QListWidget()
        self.list.itemActivated.connect(lambda item: self.play(item.data(Qt.ItemDataRole.UserRole)))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        room.addWidget(self.list, 1)
        self.body.addLayout(room, 1)
        self.clock = QTimer(self)
        self.clock.setInterval(60)
        self.clock.timeout.connect(self._tick)
        self.clock.start()
        self._show()

    def _show(self) -> None:
        self.list.clear()
        try:
            names = sorted((n for n in os.listdir(self.folder) if ending(n) in SOUNDS), key=lambda n: -os.path.getmtime(os.path.join(self.folder, n)))
        except OSError:
            names = []
        for name in names:
            path = os.path.join(self.folder, name)
            item = QListWidgetItem(glyph_icon("\ue769" if path == self.playing else "\ue768", 18), os.path.splitext(name)[0])
            item.setData(Qt.ItemDataRole.UserRole, path)
            self.list.addItem(item)
        if not names:
            item = QListWidgetItem("Your recordings come here")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)

    def flip(self) -> None:
        if self.recorder.job:
            self._stop()
            return
        self._quiet()
        try:
            os.makedirs(self.folder, exist_ok=True)
            self.recorder.start(os.path.join(self.folder, datetime.now().strftime("Recording %Y-%m-%d %H.%M.%S.wav")))
        except OSError as error:
            Ask(self, "It does not record", str(error) + ("" if win.LINUX else "\nIs a microphone connected, and may desktop apps use it? That is in Settings, Privacy."), [("Good", None)])
            return
        self.red.on = True
        self.said.setText("Click to stop")
        self.wait.setText("Pause")
        self.wait.show()

    def pause(self) -> None:
        try:
            self.recorder.pause()
        except OSError as error:
            toast(self, str(error))
        self.red.on = not self.recorder.paused
        self.wait.setText("Go on" if self.recorder.paused else "Pause")
        self.red.update()

    def _stop(self) -> None:
        try:
            self.recorder.stop()
            toast(self, "Saved in Music, Recordings")
        except OSError as error:
            toast(self, f"It could not be saved: {error}")
        self.red.on = False
        self.red.update()
        self.wait.hide()
        self.time.setText("0:00")
        self.said.setText("Click to record")
        self._show()

    def _tick(self) -> None:
        if self.recorder.job:
            if not self.recorder.alive():
                self._stop()
                toast(self, "The recording ended by itself. Is a microphone there?")
                return
            self.time.setText(clock(self.recorder.length()))
            if self.red.on:
                self.red.turn += 0.12
                self.red.update()
        elif self.engine:
            state = self.engine.state()
            self.time.setText(clock(self.engine.at()))
            if state in ("end", "bad"):
                self._quiet()

    def play(self, path: str | None) -> None:
        if not path or self.recorder.job:
            return
        same = path == self.playing
        self._quiet()
        if same:
            return
        try:
            self.engine = make(path, self.screen_, 1.0)
            self.playing = path
        except OSError as error:
            toast(self, str(error))
        self._show()

    def _quiet(self) -> None:
        engine, self.engine, self.playing = self.engine, None, ""
        if engine:
            engine.close()
            self.time.setText("0:00")
            self._show()

    def stop(self) -> None: ...

    def _menu(self, spot: Any) -> None:
        item = self.list.itemAt(spot)
        path = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not path:
            return
        from nebula_apps.hub import open_app

        def rename(name: str) -> None:
            name = "".join(c for c in name if c not in '\\/:*?"<>|').strip()
            if name:
                self._quiet()
                try:
                    if os.path.exists(new := os.path.join(self.folder, name + os.path.splitext(path)[1])):
                        raise OSError("That name is taken")
                    os.rename(path, new)
                except OSError as error:
                    toast(self, str(error))
                self._show()

        def drop() -> None:
            self._quiet()
            win.file_job("delete", [path])
            QTimer.singleShot(300, self._show)

        menu = QMenu(self)
        menu.addAction("Play", lambda: self.play(path))
        menu.addAction("Rename", lambda: Ask(self, "A new name", "", [("Rename", rename), ("Cancel", None)], os.path.splitext(os.path.basename(path))[0]))
        menu.addAction("Show it in its folder", lambda: open_app(f'files "{self.folder}"'))
        menu.addAction("Delete", drop)
        menu.exec(self.list.mapToGlobal(spot))

    def keep(self) -> None:
        if self.recorder.job:
            self._stop()

    def closeEvent(self, a0: Any) -> None:
        self.keep()
        self._quiet()
        self.screen_.close()
        super().closeEvent(a0)
