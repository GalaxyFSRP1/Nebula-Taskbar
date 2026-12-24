"""How fast the internet is. Uses the servers of Cloudflare, and only when you press Start."""

import http.client
import os
import ssl
import statistics
import threading
import time
from typing import Any

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QConicalGradient, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, NebulaWindow, art, button, label, look, read_json, when, write_json

HOST = "speed.cloudflare.com"
LONG, LINES = 8.0, 5  # seconds for each way, and how many connections at once
MARKS = (0, 5, 10, 50, 100, 250, 500, 1000, 2500)  # on the dial, in Mbit/s


def share(speed: float) -> float:
    """Where on the dial a speed is, 0 to 1. Slow ones get as much room as fast ones."""
    for i, (low, high) in enumerate(zip(MARKS, MARKS[1:])):
        if speed <= high:
            return (i + (speed - low) / (high - low)) / (len(MARKS) - 1)
    return 1.0


def history() -> list[dict[str, Any]]:
    found = read_json(art("speed.json"), [])
    return [f for f in found if isinstance(f, dict) and all(isinstance(f.get(k), (int, float)) for k in ("at", "down", "up", "ping"))] if isinstance(found, list) else []


def words(speed: float) -> str:
    return f"{speed:.0f}" if speed >= 100 else f"{speed:.1f}"


class Test(QObject):
    """Runs in threads of its own and tells how it goes."""

    said = pyqtSignal(str, float)  # what, and Mbit/s or milliseconds
    end = pyqtSignal(str)  # empty when all went well

    def __init__(self) -> None:
        super().__init__()
        self.stop, self.bytes = threading.Event(), 0
        self.lock = threading.Lock()

    def _line(self) -> http.client.HTTPSConnection:
        return http.client.HTTPSConnection(HOST, timeout=8, context=ssl.create_default_context())

    def _count(self, more: int) -> None:
        with self.lock:
            self.bytes += more

    def _down(self, until: float) -> None:
        try:
            line = self._line()
            sizes = [25_000_000, 5_000_000, 1_000_000, 100_000]
            while time.monotonic() < until and not self.stop.is_set():
                line.request("GET", f"/__down?bytes={sizes[0]}", headers={"User-Agent": "NebulaMapper"})
                answer = line.getresponse()
                if answer.status != 200:  # after many tests it only gives small pieces
                    answer.read()
                    if len(sizes) == 1:
                        return
                    sizes.pop(0)
                    continue
                while time.monotonic() < until and not self.stop.is_set() and (part := answer.read(65536)):
                    self._count(len(part))
                if not answer.isclosed():
                    break
            line.close()
        except (OSError, http.client.HTTPException):
            pass

    def _up(self, until: float) -> None:
        junk = os.urandom(65536)
        size = 4_000_000

        def parts() -> Any:
            left = size
            while left > 0 and time.monotonic() < until and not self.stop.is_set():
                part = junk[: min(left, len(junk))]
                left -= len(part)
                yield part
                self._count(len(part))
            if left > 0:
                raise OSError("The time is over")

        try:
            line = self._line()
            while time.monotonic() < until and not self.stop.is_set():
                line.request("POST", "/__up", parts(), {"User-Agent": "NebulaMapper", "Content-Length": str(size), "Content-Type": "application/octet-stream"})
                line.getresponse().read()
        except (OSError, http.client.HTTPException):
            pass

    def _way(self, name: str, work: Any) -> float:
        """The speed of one direction, without the slow start."""
        self.bytes = 0
        start = time.monotonic()
        for _ in range(LINES):
            threading.Thread(target=work, args=(start + LONG,), daemon=True).start()
        marks = [(0.0, 0)]
        while (gone := time.monotonic() - start) < LONG and not self.stop.is_set():
            time.sleep(0.1)
            marks.append((time.monotonic() - start, self.bytes))
            near = [m for m in marks if marks[-1][0] - m[0] <= 1.2]
            if len(near) > 1:
                self.said.emit(name, (near[-1][1] - near[0][1]) * 8 / 1e6 / (near[-1][0] - near[0][0]))
            if gone > 5 and not self.bytes:
                break
        late = [m for m in marks if m[0] >= 2.0]
        return (late[-1][1] - late[0][1]) * 8 / 1e6 / (late[-1][0] - late[0][0]) if len(late) > 1 else 0.0

    def run(self) -> None:
        try:
            times = []
            line = self._line()
            for _ in range(9):
                before = time.monotonic()
                line.request("GET", "/__down?bytes=0", headers={"User-Agent": "NebulaMapper"})
                line.getresponse().read()
                times.append((time.monotonic() - before) * 1000)
                if self.stop.is_set():
                    return
            line.close()
            ping = statistics.median(times[1:])  # the first one also makes the connection
            self.said.emit("ping", ping)
            down = self._way("down", self._down)
            if self.stop.is_set():
                return
            self.said.emit("down done", down)
            up = self._way("up", self._up)
            if self.stop.is_set():
                return
            self.said.emit("up done", up)
            if not down:
                self.end.emit("The server gave nothing. It may want a break after many tests, so try again later.")
                return
            write_json(art("speed.json"), [*history(), {"at": time.time(), "down": round(down, 1), "up": round(up, 1), "ping": round(ping, 1)}][-30:])
            self.end.emit("")
        except (OSError, http.client.HTTPException):
            self.end.emit("The internet does not answer.")
        except RuntimeError:
            pass  # the window is closed


class Dial(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(300, 270)
        self.value, self.aim, self.name = 0.0, 0.0, "Press Start"
        self.beat = QTimer(self)
        self.beat.setInterval(16)
        self.beat.timeout.connect(self._step)

    def show_(self, speed: float, name: str) -> None:
        self.aim, self.name = speed, name
        self.beat.start()

    def _step(self) -> None:
        self.value += (self.aim - self.value) * 0.13
        if abs(self.aim - self.value) < 0.05:
            self.value = self.aim
            self.beat.stop()
        self.update()

    def _font(self, size: float, name: str = "Nebula UI", bold: bool = False) -> QFont:
        font = QFont(name)
        font.setPixelSize(max(1, round(size)))
        font.setBold(bold)
        return font

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height() * 1.12) - 50
        middle = QPointF(self.width() / 2, self.height() / 2 + side * 0.06)
        ring = QRectF(middle.x() - side / 2, middle.y() - side / 2, side, side)
        start, whole, thick = 220.0, 260.0, side * 0.055
        paint.setPen(QPen(QColor(150, 175, 230, 40), thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        paint.drawArc(ring, round(start * 16), round(-whole * 16))
        now = share(self.value)
        if now > 0.002:
            colors = QConicalGradient(middle, 270)
            for at, color in ((0.0, look.colors[2]), (0.14, look.colors[2]), (0.5, look.colors[1]), (0.86, look.colors[0]), (1.0, look.colors[0])):
                colors.setColorAt(at, QColor(color))
            paint.setPen(QPen(colors, thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            paint.drawArc(ring, round(start * 16), round(-whole * now * 16))
        import math

        paint.setFont(self._font(11))
        paint.setPen(QColor(SOFT))
        for i, mark in enumerate(MARKS):
            way = math.radians(start - whole * i / (len(MARKS) - 1))
            far = side / 2 - thick * 1.7 - 9
            spot = QPointF(middle.x() + math.cos(way) * far, middle.y() - math.sin(way) * far)
            paint.drawText(QRectF(spot.x() - 22, spot.y() - 9, 44, 18), Qt.AlignmentFlag.AlignCenter, str(mark))
        paint.setPen(QColor(TEXT))
        paint.setFont(self._font(side * 0.2, "Nebula Display"))
        paint.drawText(QRectF(ring.x(), middle.y() - side * 0.17, side, side * 0.26), Qt.AlignmentFlag.AlignCenter, words(self.value))
        paint.setPen(QColor(SOFT))
        paint.setFont(self._font(14))
        paint.drawText(QRectF(ring.x(), middle.y() + side * 0.09, side, 22), Qt.AlignmentFlag.AlignCenter, "Mbit/s")
        paint.setFont(self._font(14, bold=True))
        paint.setPen(QColor(TEXT))
        paint.drawText(QRectF(ring.x(), middle.y() + side * 0.26, side, 24), Qt.AlignmentFlag.AlignCenter, self.name)


class Past(QWidget):
    """The last tests as two lines."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(86)
        self.list = history()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setFont(QFont("Nebula UI", 9))
        if len(self.list) < 2:
            paint.setPen(QColor(SOFT))
            paint.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "After two tests you see here how it changes.")
            return
        top = max(max(f["down"], f["up"]) for f in self.list) or 1
        for key, color in (("up", look.colors[1]), ("down", look.colors[0])):
            path = QPainterPath()
            for i, one in enumerate(self.list):
                spot = QPointF(6 + (self.width() - 12) * i / (len(self.list) - 1), self.height() - 8 - (self.height() - 20) * one[key] / top)
                path.lineTo(spot) if i else path.moveTo(spot)
            paint.setPen(QPen(QColor(color), 2.2))
            paint.drawPath(path)


class Speed(NebulaWindow):
    app_name, app_code = "Speed test", "\ue9d9"

    def __init__(self, _: str = ""):
        super().__init__("Speed test", (560, 640), (440, 560))
        self.test: Test | None = None
        room = QVBoxLayout()
        room.setContentsMargins(18, 4, 18, 16)
        room.setSpacing(10)
        self.dial = Dial()
        room.addWidget(self.dial, 1)
        line = QHBoxLayout()
        self.numbers = {}
        for key, name in (("ping", "Ping"), ("down", "Download"), ("up", "Upload")):
            part = QVBoxLayout()
            number = label("-", "big")
            number.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            under = label(name, "dim")
            under.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            part.addWidget(number)
            part.addWidget(under)
            line.addLayout(part, 1)
            self.numbers[key] = number
        room.addLayout(line)
        self.past = Past()
        room.addWidget(self.past)
        foot = QHBoxLayout()
        self.said = label("", "dim", True)
        foot.addWidget(self.said, 1)
        self.go_ = button("Start", self._press, "main")
        foot.addWidget(self.go_)
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self._idle()

    def _idle(self) -> None:
        last = history()[-1:]
        self.said.setText(f"Last time, {when(last[0]['at'])}: {words(last[0]['down'])} down, {words(last[0]['up'])} up." if last else "It asks Cloudflare, and can use a few hundred megabytes on a fast line.")

    def _press(self) -> None:
        if self.test is not None:
            self.test.stop.set()
            self._end("Stopped.")
            return
        for number in self.numbers.values():
            number.setText("-")
        self.test = Test()
        self.test.said.connect(self._heard)
        self.test.end.connect(self._end)
        self.go_.setText("Stop")
        self.said.setText("Looking for the nearest server...")
        self.dial.show_(0, "Ping")
        win.in_background(self.test.run)

    def _heard(self, what: str, number: float) -> None:
        if self.sender() is not self.test:
            return
        if what == "ping":
            self.numbers["ping"].setText(f"{number:.0f} ms")
            self.said.setText("What comes in...")
            return
        way = what.split(" ")[0]
        self.numbers[way].setText(words(number))
        self.dial.show_(number, "Download" if way == "down" else "Upload")
        if what == "down done":
            self.said.setText("What goes out...")

    def _end(self, wrong: str) -> None:
        self.test = None
        self.go_.setText("Again")
        self.past.list = history()
        self.past.update()
        if wrong:
            self.said.setText(wrong)
            self.dial.show_(0, "")
            return
        last = history()[-1]
        self.dial.show_(last["down"], "Download")
        films = int(last["down"] // 25)
        self.said.setText(f"Enough for {films} films in 4K at once." if films > 1 else "Enough for a film in 4K." if films else "Enough for a film in HD." if last["down"] >= 5 else "Films may stop now and then.")

    def closeEvent(self, a0: Any) -> None:
        if self.test is not None:
            self.test.stop.set()
        super().closeEvent(a0)
