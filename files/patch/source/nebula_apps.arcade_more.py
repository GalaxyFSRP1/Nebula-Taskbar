"""Two more games: Checkers against the PC, and Tower."""

import math
import random
import time
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen

from nebula_apps import win
from nebula_apps.arcade import Game, _Said, between, rainbow
from nebula_apps.look import SOFT, art, look, read_json, write_json

Spot = tuple[int, int]
Path = tuple[Spot, ...]  # where it starts, and every field it lands on


# ------------------------------------------------ the rules of checkers


class Rules:
    """The usual rules: one step forward, jump over the others, and you have to jump when you can. 1 and 2 are blue and
    its king, -1 and -2 red."""

    def __init__(self) -> None:
        self.cells: dict[Spot, int] = {(x, y): -1 if y < 3 else 1 for y in range(8) for x in range(8) if (x + y) % 2 and y not in (3, 4)}
        self.side = 1
        self.quiet = 0  # moves of kings since the last jump

    def copy(self) -> "Rules":
        new = Rules.__new__(Rules)
        new.cells, new.side, new.quiet = dict(self.cells), self.side, self.quiet
        return new

    def _ways(self, piece: int) -> tuple[Spot, ...]:
        return ((-1, -1), (1, -1), (-1, 1), (1, 1)) if abs(piece) == 2 else ((-1, -1), (1, -1)) if piece > 0 else ((-1, 1), (1, 1))

    def _jumps(self, path: Path, piece: int, gone: frozenset[Spot]) -> list[Path]:
        x, y = path[-1]
        found: list[Path] = []
        for a, b in self._ways(piece):
            over, to = (x + a, y + b), (x + 2 * a, y + 2 * b)
            other = self.cells.get(over, 0)
            if other * piece < 0 and over not in gone and 0 <= to[0] < 8 and 0 <= to[1] < 8 and (to not in self.cells or to == path[0]):
                more = (*path, to)
                # A piece that becomes a king stops there
                crowned = abs(piece) == 1 and to[1] == (0 if piece > 0 else 7)
                found += ([] if crowned else self._jumps(more, piece, gone | {over})) or [more]
        return found

    def moves(self) -> list[Path]:
        mine = [(spot, piece) for spot, piece in self.cells.items() if piece * self.side > 0]
        if jumps := [path for spot, piece in mine for path in self._jumps((spot,), piece, frozenset())]:
            return jumps
        return [(spot, to) for spot, piece in mine for a, b in self._ways(piece) if (to := (spot[0] + a, spot[1] + b)) not in self.cells and 0 <= to[0] < 8 and 0 <= to[1] < 8]

    def play(self, path: Path) -> list[Spot]:
        """Gives back what was caught."""
        piece, gone = self.cells.pop(path[0]), []
        for (x, y), (to, down) in zip(path, path[1:]):
            if abs(to - x) == 2:
                over = ((x + to) // 2, (y + down) // 2)
                self.cells.pop(over, None)
                gone.append(over)
        end = path[-1]
        self.quiet = 0 if gone or abs(piece) == 1 else self.quiet + 1
        self.cells[end] = 2 * self.side if end[1] == (0 if self.side > 0 else 7) else piece
        self.side = -self.side
        return gone

    def worth(self) -> float:
        """How good it is for the one whose turn it is."""
        total = 0.0
        for (x, y), piece in self.cells.items():
            value = 300 if abs(piece) == 2 else 100 + 3 * (7 - y if piece > 0 else y)
            if abs(piece) == 1 and y == (7 if piece > 0 else 0):
                value += 12  # who keeps the last row lets no king in
            if abs(piece) == 2:
                value += 6 * (3 - max(abs(x - 3.5), abs(y - 3.5)))
            total += value if piece > 0 else -value
        return total * self.side


class Brain:
    """The PC as a player. It looks a few moves ahead, always through to the end of a row of jumps."""

    def __init__(self, level: int):
        self.level, self.halt = level, False
        self.until = 0.0

    def _look(self, game: Rules, deep: int, low: float, high: float) -> float:
        if self.halt or time.monotonic() > self.until:
            raise TimeoutError
        moves = game.moves()
        if not moves:
            return -10000 - deep
        jumps = abs(moves[0][1][0] - moves[0][0][0]) == 2
        if deep <= 0 and not jumps:
            return game.worth()
        for path in sorted(moves, key=len, reverse=True):
            after = game.copy()
            after.play(path)
            low = max(low, -self._look(after, deep - 1, -high, -low))
            if low >= high:
                break
        return low

    def answer(self, game: Rules) -> Path | None:
        moves = game.moves()
        if len(moves) < 2:
            return moves[0] if moves else None
        random.shuffle(moves)
        if self.level == 1 and random.random() < 0.3:  # easy means it doesn't always look
            return moves[0]
        self.until = time.monotonic() + (0.5, 0.5, 0.8, 1.6)[self.level]
        best = moves[0]
        for deep in range(1, (0, 2, 5, 11)[self.level] + 1):
            rows = []
            try:
                low = -1e9
                for path in [best, *(m for m in moves if m != best)]:
                    after = game.copy()
                    after.play(path)
                    worth = -self._look(after, deep - 1, -1e9, -low)
                    rows.append((worth, path))
                    low = max(low, worth)
            except TimeoutError:
                break
            best = max(rows, key=lambda row: row[0])[1]
        return best


class Checkers(Game):
    name, hint = "Checkers", "Click a blue one and where it goes. U takes back"
    wide, high = 11, 8
    LEVELS = ((1, "Easy"), (2, "Medium"), (3, "Hard"), (0, "Two people"))

    def __init__(self, told: Callable[[], None]):
        saved = read_json(art("checkers.json"), {})
        self.level = saved.get("level", 1) if isinstance(saved, dict) and saved.get("level") in (0, 1, 2, 3) else 1
        self.round, self.brain = 0, None
        super().__init__(told)
        self.voice = _Said(self)
        self.voice.done.connect(self._answered)
        self.setMouseTracking(True)

    def fresh(self) -> None:
        self.round += 1
        if self.brain:
            self.brain.halt = True
        self.game, self.before = Rules(), []
        self.free = self.game.moves()
        self.path: Path = ()
        self.at, self.last, self.thinking = (0, 5), (), False
        self.wins: int = getattr(self, "wins", 0)

    @property
    def said(self) -> str:
        if self.over:
            return ""
        if self.thinking:
            return "One moment..."
        whose = "Your turn" if self.level else "Blue's turn" if self.game.side == 1 else "Red's turn"
        return whose + (", and you have to jump" if self.free and abs(self.free[0][1][0] - self.free[0][0][0]) == 2 else "")

    def set_level(self, level: int) -> None:
        self.level = level
        write_json(art("checkers.json"), {"level": level})
        self.new()

    def take_back(self) -> None:
        if self.thinking or not self.before:
            return
        for _ in range(2 if self.level and self.game.side == 1 and len(self.before) > 1 else 1):
            self.game = self.before.pop()
        self.free, self.path, self.last = self.game.moves(), (), ()
        self.over = False
        self.told()
        self.update()

    # ---- playing

    def _try(self, spot: Spot) -> None:
        if self.over:
            self.new()
            return
        if self.thinking:
            return
        more = (*self.path, spot)
        fits = [m for m in self.free if m[: len(more)] == more]
        # One click on the last field is enough when there is only one way there
        ends = [m for m in self.free if self.path and m[: len(self.path)] == self.path and m[-1] == spot]
        if self.path and len(ends) == 1:
            self._play(ends[0])
        elif self.path and fits:
            self.path = more
            if len(fits) == 1 and len(fits[0]) == len(more):
                self._play(fits[0])
        else:
            self.path = (spot,) if any(m[0] == spot for m in self.free) else ()
        self.told()
        self.update()

    def _play(self, path: Path) -> None:
        self.before.append(self.game.copy())
        self.game.play(path)
        self.path, self.last, self.free = (), path, self.game.moves()
        if not self.free or self.game.quiet >= 80:
            blue = not self.free and self.game.side == -1
            self.ending = "" if not self.free else "Nobody wins. "
            self.cheer = "" if self.level else "Blue wins" if blue else "Red wins"
            self.score = sum(p > 0 for p in self.game.cells.values()) if blue and self.level else 0
            self.end(blue or (not self.free and not self.level))
        elif self.level and self.game.side == -1:
            self._ask()

    def _ask(self) -> None:
        self.thinking = True
        turn, brain, game = self.round, Brain(self.level), self.game.copy()
        self.brain = brain

        def work() -> None:
            start = time.monotonic()
            answer = brain.answer(game)
            time.sleep(max(0.0, 0.5 - (time.monotonic() - start)))
            try:
                self.voice.done.emit(turn, answer)
            except RuntimeError:
                pass  # the window is closed

        win.in_background(work)

    def _answered(self, turn: int, path: Any) -> None:
        if turn == self.round and path:
            self.thinking = False
            self._play(path)
            self.told()
            self.update()

    # ---- the mouse and the keys

    def _buttons(self) -> list[tuple[QRectF, str, Callable[[], None], bool]]:
        rows: list[tuple[QRectF, str, Callable[[], None], bool]] = [(QRectF(8.3, 0.12 + i * 0.68, 2.6, 0.58), name, lambda level=level: self.set_level(level), level == self.level) for i, (level, name) in enumerate(self.LEVELS)]
        return [*rows, (QRectF(8.3, 7.3, 2.6, 0.58), "Take back", self.take_back, False)]

    def _point(self, a0: Any) -> QPointF:
        room, size = self.board()
        return QPointF((a0.position().x() - room.x()) / size, (a0.position().y() - room.y()) / size)

    def mousePressEvent(self, a0: Any) -> None:
        self.setFocus()
        point = self._point(a0)
        for place, _, action, _on in self._buttons():
            if place.contains(point):
                action()
                return
        if 0 <= point.x() < 8 and 0 <= point.y() < 8:
            self._try((int(point.x()), int(point.y())))

    def mouseMoveEvent(self, a0: Any) -> None:
        point = self._point(a0)
        spot = (math.floor(point.x()), math.floor(point.y()))
        if spot != self.at and 0 <= spot[0] < 8 and 0 <= spot[1] < 8:
            self.at = spot
            self.update()

    def keyPressEvent(self, a0: Any) -> None:
        way = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}.get(a0.key())
        if way and not self.over:
            self.at = ((self.at[0] + way[0]) % 8, (self.at[1] + way[1]) % 8)
            self.update()
        elif a0.key() == Qt.Key.Key_U:
            self.take_back()
        elif a0.key() == Qt.Key.Key_Space or a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not self.over:
            self._try(self.at)
        else:
            super().keyPressEvent(a0)

    # ---- how it looks

    def _piece(self, paint: QPainter, x: float, y: float, piece: int, size: float) -> None:
        color = QColor("#2ea8ff" if piece > 0 else "#ff3a5e")
        middle = QPointF(x * size, y * size)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(color.darker(190))
        paint.drawEllipse(middle + QPointF(0, size * 0.05), size * 0.38, size * 0.38)
        paint.setBrush(color)
        paint.drawEllipse(middle, size * 0.38, size * 0.38)
        paint.setBrush(Qt.BrushStyle.NoBrush)
        paint.setPen(QPen(color.lighter(150), size * 0.03))
        paint.drawEllipse(middle, size * 0.27, size * 0.27)
        if abs(piece) == 2:
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor("#ffe27a"))
            from PyQt6.QtGui import QPolygonF

            paint.drawPolygon(QPolygonF([QPointF((x + a) * size, (y + b) * size) for a, b in ((-0.19, 0.13), (-0.21, -0.12), (-0.09, 0.0), (0, -0.18), (0.09, 0.0), (0.21, -0.12), (0.19, 0.13))]))

    def draw(self, paint: QPainter, size: float) -> None:
        light, dark = between(look.colors[0], "#dfe7ff", 0.55), between(look.colors[1], "#141a38", 0.68)
        starts = {m[0] for m in self.free} if not self.thinking and not self.over else set()
        targets = {m[len(self.path)] for m in self.free if self.path and m[: len(self.path)] == self.path and len(m) > len(self.path)}
        for y in range(8):
            for x in range(8):
                room = QRectF(x * size, y * size, size, size)
                paint.fillRect(room.adjusted(0, 0, 0.5, 0.5), dark if (x + y) % 2 else light)
                if (x, y) in self.last:
                    paint.fillRect(room, QColor(255, 214, 64, 70))
                if (x, y) in self.path:
                    paint.fillRect(room, QColor(60, 220, 140, 120))
                if (x, y) == self.at:
                    paint.setBrush(Qt.BrushStyle.NoBrush)
                    paint.setPen(QPen(QColor(255, 255, 255, 150), size * 0.04))
                    paint.drawRect(room.adjusted(size * 0.03, size * 0.03, -size * 0.03, -size * 0.03))
        must = bool(self.free) and abs(self.free[0][1][0] - self.free[0][0][0]) == 2
        for (x, y), piece in self.game.cells.items():
            self._piece(paint, x + 0.5, y + 0.5, piece, size)
            if must and (x, y) in starts and not self.path:
                paint.setBrush(Qt.BrushStyle.NoBrush)
                paint.setPen(QPen(QColor(60, 220, 140, 220), size * 0.05))
                paint.drawEllipse(QPointF((x + 0.5) * size, (y + 0.5) * size), size * 0.43, size * 0.43)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(60, 220, 140, 225))
        for x, y in targets:
            paint.drawEllipse(QPointF((x + 0.5) * size, (y + 0.5) * size), size * 0.13, size * 0.13)
        for place, text, _, on in self._buttons():
            room = QRectF(place.x() * size, place.y() * size, place.width() * size, place.height() * size)
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(look.gradient(room.left(), room.top(), room.right(), room.bottom()) if on else QColor(255, 255, 255, 22))
            paint.drawRoundedRect(room, size * 0.12, size * 0.12)
            self.words(paint, room, text, size * 0.26)
        for sign, top in ((-1, 3.4), (1, 5.3)):  # what was caught
            for i in range(12 - sum(p * sign > 0 for p in self.game.cells.values())):
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(QColor("#ff3a5e" if sign < 0 else "#2ea8ff"))
                paint.drawEllipse(QPointF((8.52 + i % 6 * 0.43) * size, (top + i // 6 * 0.5) * size), size * 0.17, size * 0.17)


# ------------------------------------------------ the tower


class Tower(Game):
    name, hint = "Tower", "Space or a click lets the block go. Hit the middle, and nothing is cut off"
    wide, high, tick = 14, 18, 16

    def fresh(self) -> None:
        # left side and width of every floor, the lowest first
        self.floors: list[tuple[float, float]] = [(4.0, 6.0)]
        self.x, self.way, self.view, self.row = 0.0, 1, 0.0, 0
        self.parts: list[list[float]] = []  # what was cut off and falls: left, width, height, speed, color
        self.shine = 0.0
        self.then = 0.0

    def go(self) -> None:
        self.then = time.monotonic()
        super().go()

    def step(self) -> None:
        now = time.monotonic()
        gone = min(0.05, now - self.then)
        self.then = now
        wide = self.floors[-1][1]
        self.x += self.way * gone * (6.0 + min(9.0, self.score * 0.17))
        if self.x < 0 or self.x > self.wide - wide:
            self.x, self.way = min(max(0.0, self.x), self.wide - wide), 1 if self.x < 0 else -1
        self.view += (max(0.0, len(self.floors) - 9) - self.view) * min(1.0, gone * 7)
        self.shine = max(0.0, self.shine - gone * 2.4)
        for part in self.parts:
            part[3] += 34 * gone
            part[2] -= part[3] * gone
        self.parts = [p for p in self.parts if p[2] > self.view - 3]

    def key(self, way: str) -> None:
        if way in ("space", "down") and self.going:
            self._drop()

    def mousePressEvent(self, a0: Any) -> None:
        self.setFocus()
        if self.over:
            self.new()
        elif self.going:
            self._drop()
        else:
            self.go()
        self.told()
        self.update()

    def _drop(self) -> None:
        left, wide = self.floors[-1]
        off, high = self.x - left, len(self.floors)
        if abs(off) >= wide:
            self.parts.append([self.x, wide, high, 0.0, high])
            self.end()
            return
        if abs(off) < 0.22:  # near enough. Five in a row make it wider again
            self.x, self.shine = left, 1.0
            self.row += 1
            if self.row >= 5:
                self.row = 0
                more = min(6.0, wide + 0.8)
                left, wide = max(0.0, min(self.wide - more, left - (more - wide) / 2)), more
            self.floors.append((left, wide))
        else:
            self.row = 0
            keep = wide - abs(off)
            self.parts.append([self.x if off < 0 else left + wide, abs(off), high, 0.0, high])
            self.floors.append((max(self.x, left), keep))
        self.score += 1
        # The next one comes from the side, every second time from the other
        self.way = 1 if self.score % 2 else -1
        self.x = 0.0 if self.way > 0 else self.wide - self.floors[-1][1]

    def _block(self, paint: QPainter, size: float, left: float, wide: float, floor: float, number: float, light: bool = False) -> None:
        y = self.high - 2 - (floor - self.view)
        color = rainbow(0.5 - 0.5 * math.cos(number * 0.16))
        room = QRectF(left * size, y * size, wide * size, size * 0.96)
        paint.setPen(QPen(QColor(255, 255, 255, 230), 2) if light else Qt.PenStyle.NoPen)
        paint.setBrush(color)
        paint.drawRoundedRect(room, size * 0.14, size * 0.14)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(255, 255, 255, 46))
        paint.drawRoundedRect(QRectF(room.x(), room.y(), room.width(), size * 0.3), size * 0.14, size * 0.14)

    def draw(self, paint: QPainter, size: float) -> None:
        paint.setClipRect(QRectF(0, 0, self.wide * size, self.high * size))
        stars = random.Random(5)
        paint.setPen(Qt.PenStyle.NoPen)
        for _ in range(46):  # they go by as it gets higher
            x, y, big = stars.random() * self.wide, (stars.random() * self.high + self.view * 0.35) % self.high, stars.uniform(0.03, 0.09)
            paint.setBrush(QColor(255, 255, 255, stars.randrange(50, 150)))
            paint.drawEllipse(QPointF(x * size, y * size), big * size, big * size)
        for i, (left, wide) in enumerate(self.floors):
            if i > self.view - 3:
                self._block(paint, size, left, wide, i, i, self.shine > 0 and i == len(self.floors) - 1)
        for left, wide, high, _, number in self.parts:
            self._block(paint, size, left, wide, high, number)
        if not self.over:
            self._block(paint, size, self.x, self.floors[-1][1], len(self.floors), len(self.floors))
        self.words(paint, QRectF(0, size * 0.5, self.wide * size, size * 1.8), str(self.score), size * 1.5, display=True)
        if self.row > 1 and self.going:
            self.words(paint, QRectF(0, size * 2.2, self.wide * size, size), f"{self.row} in a row", size * 0.55, SOFT)
