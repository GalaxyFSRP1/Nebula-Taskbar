"""Small games in your colors: Blocks, Bricks, Snake, 2048, Mines, Sudoku, Four in a row, Reversi, Chess, Checkers, Solitaire, Pairs, Word, Typing, Rocks and Tower."""

import math
import random
import time
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from nebula_apps import chess, win
from nebula_apps.look import SOFT, TEXT, NebulaWindow, art, button, label, look, mark, read_json, write_json

KEYS = {Qt.Key.Key_Left: "l", Qt.Key.Key_A: "l", Qt.Key.Key_Right: "r", Qt.Key.Key_D: "r", Qt.Key.Key_Up: "u", Qt.Key.Key_W: "u", Qt.Key.Key_Down: "d", Qt.Key.Key_S: "d"}


def scores() -> dict[str, int]:
    saved = read_json(art("arcade.json"), {})
    return {str(k): int(v) for k, v in saved.items() if isinstance(v, (int, float))} if isinstance(saved, dict) else {}


def between(first: str, second: str, share: float) -> QColor:
    a, b = QColor(first).getRgb()[:3], QColor(second).getRgb()[:3]
    return QColor(*(round(x + (y - x) * share) for x, y in zip(a, b)))


def rainbow(share: float) -> QColor:
    """Somewhere on the way through the three colors of the theme."""
    share = max(0.0, min(1.0, share)) * 2
    return between(look.colors[0], look.colors[1], share) if share <= 1 else between(look.colors[1], look.colors[2], share - 1)


class Game(QWidget):
    """What all of them have: a board in the middle, a score, a start and an end."""

    name, hint, low = "", "", False  # low: the smaller score is the better one
    wide, high, tick = 10, 10, 0
    cheer = ""  # instead of "You won"
    ending = ""  # what is said before "Press Enter to play again"

    def __init__(self, told: Callable[[], None]):
        super().__init__()
        self.told = told
        self.score, self.over, self.going, self.won = 0, False, False, False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.beat = QTimer(self)
        self.beat.timeout.connect(self._beat)
        self.fresh()

    # ---- each game has its own of these

    def fresh(self) -> None: ...
    def step(self) -> None: ...
    def key(self, way: str) -> None: ...
    def draw(self, paint: QPainter, size: float) -> None: ...

    # ---- the same for all

    def new(self) -> None:
        self.score, self.over, self.going, self.won = 0, False, False, False
        self.beat.stop()
        self.fresh()
        self.told()
        self.update()
        self.setFocus()

    def go(self) -> None:
        if not self.going and not self.over:
            self.going = True
            if self.tick:
                self.beat.start(self.tick)

    def rest(self) -> None:
        if self.going and self.tick:
            self.going = False
            self.beat.stop()
            self.update()

    def _beat(self) -> None:
        self.step()
        self.told()
        self.update()

    def end(self, won: bool = False) -> None:
        self.over, self.going, self.won = True, False, won
        self.beat.stop()
        best = scores()
        if self.score and (not self.low or won) and (self.name not in best or (self.score < best[self.name] if self.low else self.score > best[self.name])):
            best[self.name] = self.score
            write_json(art("arcade.json"), best)
        self.told()
        self.update()

    def board(self) -> tuple[QRectF, float]:
        size = min((self.width() - 12) / self.wide, (self.height() - 12) / self.high)
        wide, high = size * self.wide, size * self.high
        return QRectF((self.width() - wide) / 2, (self.height() - high) / 2, wide, high), size

    def cell(self, paint: QPainter, size: float, x: float, y: float, color: QColor, gap: float = 0.06, round_: float = 0.2) -> None:
        room = QRectF((x + gap) * size, (y + gap) * size, size * (1 - 2 * gap), size * (1 - 2 * gap))
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(color)
        paint.drawRoundedRect(room, size * round_, size * round_)

    def words(self, paint: QPainter, room: QRectF, text: str, size: float, color: str = "#ffffff", display: bool = False) -> None:
        font = QFont("Nebula Display" if display else "Nebula UI")
        font.setPixelSize(max(1, round(size)))
        font.setBold(True)
        paint.setFont(font)
        paint.setPen(QColor(color))
        paint.drawText(room, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, text)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        room, size = self.board()
        paint.setPen(QPen(look.gradient(room.left(), room.top(), room.right(), room.bottom(), 170), 1.5))
        paint.setBrush(QColor(5, 9, 24, 150))
        paint.drawRoundedRect(room.adjusted(-5, -5, 5, 5), 12, 12)
        paint.save()
        paint.translate(room.topLeft())
        self.draw(paint, size)
        paint.restore()
        if self.over or (not self.going and self.tick):
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor(4, 7, 20, 165))
            paint.drawRoundedRect(room.adjusted(-5, -5, 5, 5), 12, 12)
            high = min(46.0, room.width() / 8)
            self.words(paint, QRectF(room.x(), room.center().y() - high * 1.5, room.width(), high * 1.5), (self.cheer or "You won" if self.won else "Game over") if self.over else self.name if not self.score else "Pause", high, display=True)
            self.words(paint, QRectF(room.x() + 14, room.center().y() + 6, room.width() - 28, 70), self.ending + "Press Enter to play again" if self.over else self.hint, 14, SOFT)

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.over:
                self.new()
            self.go()
        elif a0.key() == Qt.Key.Key_P:
            self.rest() if self.going else self.go()
        elif a0.key() == Qt.Key.Key_Space and not self.over:
            self.go() if not self.going else self.key("space")
        elif (way := KEYS.get(a0.key())) and not self.over:
            self.go()
            self.key(way)
        else:
            super().keyPressEvent(a0)
            return
        self.told()
        self.update()

    def focusOutEvent(self, a0: Any) -> None:
        self.rest()
        super().focusOutEvent(a0)

    def mousePressEvent(self, a0: Any) -> None:
        self.setFocus()
        if self.tick and not self.over:
            self.go()
        self.update()


class Blocks(Game):
    name, hint = "Blocks", "Arrows move and turn, Space drops, C keeps one for later, P is a break"
    wide, high, tick = 15, 20, 600
    SHAPES = (((0, 1), (1, 1), (2, 1), (3, 1)), ((0, 0), (0, 1), (1, 1), (2, 1)), ((2, 0), (0, 1), (1, 1), (2, 1)), ((1, 0), (2, 0), (1, 1), (2, 1)), ((1, 0), (2, 0), (0, 1), (1, 1)), ((1, 0), (0, 1), (1, 1), (2, 1)), ((0, 0), (1, 0), (1, 1), (2, 1)))
    ROOM = 10

    def fresh(self) -> None:
        self.rows: list[list[int]] = [[-1] * self.ROOM for _ in range(self.high)]
        self.bag: list[int] = []
        self.lines, self.kept, self.may = 0, -1, True
        self.next = self._draw()
        self._come(self._draw())

    def _draw(self) -> int:
        if not self.bag:  # every shape once, then again, so that none stays away for long
            self.bag = random.sample(range(7), 7)
        return self.bag.pop()

    def _come(self, kind: int) -> None:
        self.kind, self.x, self.y = kind, 3, 0
        self.now = list(self.SHAPES[kind])
        if not self._fits(self.now, self.x, self.y):
            self.end()

    def _fits(self, spots: list[tuple[int, int]], x: int, y: int) -> bool:
        return all(0 <= x + a < self.ROOM and y + b < self.high and (y + b < 0 or self.rows[y + b][x + a] < 0) for a, b in spots)

    def key(self, way: str) -> None:
        if way == "l" and self._fits(self.now, self.x - 1, self.y):
            self.x -= 1
        elif way == "r" and self._fits(self.now, self.x + 1, self.y):
            self.x += 1
        elif way == "d":
            if self._fits(self.now, self.x, self.y + 1):
                self.y += 1
                self.score += 1
        elif way == "u" and self.kind != 3:
            side = 3 if self.kind == 0 else 2
            turned = [(side - b, a) for a, b in self.now]
            for by in (0, -1, 1, -2, 2):  # next to a wall it moves away from it
                if self._fits(turned, self.x + by, self.y):
                    self.now, self.x = turned, self.x + by
                    break
        elif way == "space":
            low = self._low()
            self.score += 2 * (low - self.y)
            self.y = low
            self._land()

    def _low(self) -> int:
        y = self.y
        while self._fits(self.now, self.x, y + 1):
            y += 1
        return y

    def step(self) -> None:
        if self._fits(self.now, self.x, self.y + 1):
            self.y += 1
        else:
            self._land()

    def _land(self) -> None:
        for a, b in self.now:
            self.rows[self.y + b][self.x + a] = self.kind
        left = [row for row in self.rows if min(row) < 0]
        gone = self.high - len(left)
        if gone:
            self.rows = [[-1] * self.ROOM for _ in range(gone)] + left
            self.lines += gone
            self.score += (0, 100, 300, 500, 800)[gone] * (1 + self.lines // 10)
            self.beat.setInterval(max(80, 600 - 48 * (self.lines // 10)))
        self.may = True
        kind, self.next = self.next, self._draw()
        self._come(kind)

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_C and self.going and self.may:
            self.may = False
            kept, self.kept = self.kept, self.kind
            if kept < 0:
                kept, self.next = self.next, self._draw()
            self._come(kept)
            self.update()
        else:
            super().keyPressEvent(a0)

    def draw(self, paint: QPainter, size: float) -> None:
        paint.setPen(QPen(QColor(255, 255, 255, 14), 1))
        for x in range(1, self.ROOM + 1):
            paint.drawLine(QPointF(x * size, 0), QPointF(x * size, self.high * size))
        for y, row in enumerate(self.rows):
            for x, kind in enumerate(row):
                if kind >= 0:
                    self.cell(paint, size, x, y, rainbow(kind / 6))
        if not self.over:
            shade = rainbow(self.kind / 6)
            shade.setAlpha(55)
            low = self._low()
            for a, b in self.now:
                self.cell(paint, size, self.x + a, low + b, shade)
            for a, b in self.now:
                self.cell(paint, size, self.x + a, self.y + b, rainbow(self.kind / 6).lighter(112))
        for title, kind, top in (("Next", self.next, 0.4), ("Kept", self.kept, 5.4)):
            self.words(paint, QRectF(10.3 * size, top * size, 4.4 * size, size), title, size * 0.55, SOFT)
            if kind >= 0:
                wide = max(a for a, _ in self.SHAPES[kind]) + 1
                for a, b in self.SHAPES[kind]:
                    paint.save()
                    paint.translate((12.5 - wide * 0.4) * size, (top + 1.4) * size)
                    self.cell(paint, size * 0.8, a, b, rainbow(kind / 6))
                    paint.restore()
        self.words(paint, QRectF(10.3 * size, 11 * size, 4.4 * size, size), "Lines", size * 0.55, SOFT)
        self.words(paint, QRectF(10.3 * size, 12 * size, 4.4 * size, 1.6 * size), str(self.lines), size * 1.1, TEXT)


class Snake(Game):
    name, hint = "Snake", "Arrows or W A S D. It gets faster. P is a break"
    wide, high, tick = 24, 18, 130

    def fresh(self) -> None:
        self.body = [(8 - i, 9) for i in range(4)]
        self.way, self.want = (1, 0), [(1, 0)]
        self._feed()

    def _feed(self) -> None:
        free = [(x, y) for x in range(self.wide) for y in range(self.high) if (x, y) not in self.body]
        self.food = random.choice(free) if free else (-1, -1)
        if not free:
            self.end(True)

    def key(self, way: str) -> None:
        if way == "space":
            return
        new = {"l": (-1, 0), "r": (1, 0), "u": (0, -1), "d": (0, 1)}[way]
        last = self.want[-1] if self.want else self.way
        if new != last and (new[0] + last[0], new[1] + last[1]) != (0, 0) and len(self.want) < 3:
            self.want.append(new)  # two quick keys both count

    def step(self) -> None:
        if self.want:
            self.way = self.want.pop(0)
        head = (self.body[0][0] + self.way[0], self.body[0][1] + self.way[1])
        if not (0 <= head[0] < self.wide and 0 <= head[1] < self.high) or head in self.body[:-1]:
            self.end()
            return
        self.body.insert(0, head)
        if head == self.food:
            self.score += 10
            self.beat.setInterval(max(55, 130 - self.score // 8))
            self._feed()
        else:
            self.body.pop()

    def draw(self, paint: QPainter, size: float) -> None:
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(255, 255, 255, 9))
        for y in range(self.high):
            for x in range(y % 2, self.wide, 2):
                paint.drawRect(QRectF(x * size, y * size, size, size))
        self.cell(paint, size, *self.food, QColor(look.colors[2]).lighter(115), 0.12, 0.38)
        for i, (x, y) in reversed(list(enumerate(self.body))):
            self.cell(paint, size, x, y, rainbow(min(1.0, i / max(8, len(self.body)))), 0.04 if i else 0.0, 0.3)
        x, y = self.body[0]
        paint.setBrush(QColor("#ffffff"))
        for side in (-0.2, 0.2):
            paint.drawEllipse(QPointF((x + 0.5 + self.way[0] * 0.18 - self.way[1] * side) * size, (y + 0.5 + self.way[1] * 0.18 + self.way[0] * side) * size), size * 0.11, size * 0.11)


class Twenty(Game):
    name, hint = "2048", "Arrows push everything. Two of the same become one"
    wide, high = 4, 4

    def fresh(self) -> None:
        self.cells = [[0] * 4 for _ in range(4)]
        self.before: tuple[list[list[int]], int] | None = None
        self.seen = False  # 2048 was there already, and you went on
        self._add()
        self._add()

    def _add(self) -> None:
        free = [(x, y) for y in range(4) for x in range(4) if not self.cells[y][x]]
        if free:
            x, y = random.choice(free)
            self.cells[y][x] = 4 if random.random() < 0.1 else 2

    def _push(self, row: list[int]) -> tuple[list[int], int]:
        full, made, more, i = [n for n in row if n], [], 0, 0
        while i < len(full):
            if i + 1 < len(full) and full[i] == full[i + 1]:
                made.append(full[i] * 2)
                more += full[i] * 2
                i += 2
            else:
                made.append(full[i])
                i += 1
        return made + [0] * (4 - len(made)), more

    def _moved(self, way: str) -> tuple[list[list[int]], int]:
        cells = [list(r) for r in zip(*self.cells)] if way in "ud" else [list(r) for r in self.cells]
        more = 0
        for i, row in enumerate(cells):
            new, plus = self._push(row[::-1] if way in "rd" else row)
            cells[i], more = new[::-1] if way in "rd" else new, more + plus
        return ([list(r) for r in zip(*cells)] if way in "ud" else cells), more

    def key(self, way: str) -> None:
        if way == "space":
            return
        cells, more = self._moved(way)
        if cells == self.cells:
            return
        self.before = (self.cells, self.score)
        self.cells = cells
        self.score += more
        self._add()
        if all(self._moved(w)[0] == self.cells for w in "lrud"):
            self.end(max(max(r) for r in self.cells) >= 2048)

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() in (Qt.Key.Key_Z, Qt.Key.Key_Backspace) and self.before and not self.over:
            (self.cells, self.score), self.before = self.before, None
            self.told()
            self.update()
        else:
            super().keyPressEvent(a0)

    def draw(self, paint: QPainter, size: float) -> None:
        for y, row in enumerate(self.cells):
            for x, n in enumerate(row):
                self.cell(paint, size, x, y, rainbow((n.bit_length() - 2) / 10) if n else QColor(255, 255, 255, 13), 0.04, 0.09)
                if n:
                    self.words(paint, QRectF(x * size, y * size, size, size), str(n), size * (0.42 if n < 100 else 0.34 if n < 1000 else 0.27), display=True)


class Mines(Game):
    name, hint, low = "Mines", "Click opens, right-click puts a flag. The score is your time in seconds", True
    wide, high, many = 16, 12, 28

    def fresh(self) -> None:
        self.mines: set[tuple[int, int]] = set()
        self.open: dict[tuple[int, int], int] = {}
        self.flags: set[tuple[int, int]] = set()
        self.since = 0.0

    def _near(self, x: int, y: int) -> list[tuple[int, int]]:
        return [(a, b) for a in range(max(0, x - 1), min(self.wide, x + 2)) for b in range(max(0, y - 1), min(self.high, y + 2)) if (a, b) != (x, y)]

    def _open(self, x: int, y: int) -> None:
        if not self.mines:  # the first one is always free, and so is what is around it
            safe = {(x, y), *self._near(x, y)}
            self.mines = set(random.sample([(a, b) for a in range(self.wide) for b in range(self.high) if (a, b) not in safe], self.many))
            self.since = time.monotonic()
        todo = [(x, y)]
        while todo:
            spot = todo.pop()
            if spot in self.open or spot in self.flags:
                continue
            if spot in self.mines:
                self.open[spot] = -1
                self.end()
                return
            self.open[spot] = sum(n in self.mines for n in self._near(*spot))
            if not self.open[spot]:
                todo += self._near(*spot)
        if len(self.open) == self.wide * self.high - self.many:
            self.score = max(1, round(time.monotonic() - self.since))
            self.flags = set(self.mines)
            self.end(True)

    def mousePressEvent(self, a0: Any) -> None:
        self.setFocus()
        if self.over:
            self.new()
            return
        room, size = self.board()
        x, y = int((a0.position().x() - room.x()) // size), int((a0.position().y() - room.y()) // size)
        if not (0 <= x < self.wide and 0 <= y < self.high):
            return
        spot = (x, y)
        if a0.button() == Qt.MouseButton.RightButton:
            if spot not in self.open:
                self.flags ^= {spot}
        elif spot in self.open:  # all flags are there, so the rest around it can be opened at once
            if sum(n in self.flags for n in self._near(x, y)) == self.open[spot]:
                for near in self._near(x, y):
                    if not self.over:
                        self._open(*near)
        elif spot not in self.flags:
            self._open(x, y)
        self.told()
        self.update()

    def draw(self, paint: QPainter, size: float) -> None:
        for y in range(self.high):
            for x in range(self.wide):
                spot = (x, y)
                room = QRectF(x * size, y * size, size, size)
                number = self.open.get(spot)
                if self.over and spot in self.mines and spot not in self.flags:
                    self.cell(paint, size, x, y, QColor("#ff2a4a") if number == -1 else QColor(255, 60, 90, 90), 0.05, 0.16)
                    paint.setBrush(QColor("#0a0f22"))
                    paint.drawEllipse(room.center(), size * 0.2, size * 0.2)
                elif number is None:
                    color = rainbow((x + y) / (self.wide + self.high))
                    color.setAlpha(120)
                    self.cell(paint, size, x, y, color, 0.05, 0.16)
                    if spot in self.flags:
                        left, top = room.x() + size * 0.36, room.y() + size * 0.24
                        paint.setPen(QPen(QColor("#ffffff"), max(1.4, size * 0.06), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                        paint.drawLine(QPointF(left, top), QPointF(left, top + size * 0.54))
                        paint.setPen(Qt.PenStyle.NoPen)
                        paint.setBrush(QColor("#ff3a5a"))
                        paint.drawPolygon(QPolygonF([QPointF(left, top), QPointF(left + size * 0.36, top + size * 0.16), QPointF(left, top + size * 0.32)]))
                else:
                    self.cell(paint, size, x, y, QColor(255, 255, 255, 10), 0.05, 0.16)
                    if number > 0:
                        self.words(paint, room, str(number), size * 0.5, ("#7ac8ff", "#7affb0", "#ff8a8a", "#c8a0ff", "#ffc060", "#60f0f0", "#ffffff", "#a0a8c0")[number - 1])


class Bricks(Game):
    name, hint = "Bricks", "Arrows or the mouse move the plate. Some bricks drop something good. P is a break"
    wide, high, tick = 26, 20, 16
    GIFTS = ("wide", "three", "slow", "life")

    def fresh(self) -> None:
        self.setMouseTracking(True)
        self.level, self.lives, self.plate, self.held = 1, 3, 13.0, 0
        self._wall()

    def _wall(self) -> None:
        self.long, self.slow = 4.2, 0
        self.bricks: dict[tuple[int, int], int] = {}
        for y in range(5 + min(3, self.level)):
            for x in range(13):
                if (self.level + x * y) % 5 != 4 or self.level == 1:
                    self.bricks[x, y] = 2 if y == 0 and self.level > 1 else 1
        self.gifts: list[list[Any]] = []
        self._ball()

    def _ball(self) -> None:
        way = random.uniform(-0.5, 0.5)
        self.balls = [[self.plate, 17.6, math.sin(way), -math.cos(way)]]

    def key(self, way: str) -> None:
        if way in "lr":
            self.held = -1 if way == "l" else 1

    def keyReleaseEvent(self, a0: Any) -> None:
        if not a0.isAutoRepeat() and KEYS.get(a0.key()) in ("l", "r"):
            self.held = 0

    def mouseMoveEvent(self, a0: Any) -> None:
        room, size = self.board()
        self.plate = max(self.long / 2, min(self.wide - self.long / 2, (a0.position().x() - room.x()) / size))
        self.update()

    def step(self) -> None:
        self.plate = max(self.long / 2, min(self.wide - self.long / 2, self.plate + self.held * 0.52))
        self.slow = max(0, self.slow - 1)
        speed = (0.2 + 0.018 * min(8, self.level)) * (0.62 if self.slow else 1)
        for ball in list(self.balls):
            for _ in range(2):  # small steps, so that it never jumps through a brick
                self._fly(ball, speed / 2)
            if ball[1] > self.high + 0.5:
                self.balls.remove(ball)
        for gift in list(self.gifts):
            gift[1] += 0.085
            if 18 < gift[1] < 19 and abs(gift[0] - self.plate) < self.long / 2 + 0.6:
                self._take(gift[2])
                self.gifts.remove(gift)
            elif gift[1] > self.high:
                self.gifts.remove(gift)
        if not self.balls:
            self.lives -= 1
            self.gifts.clear()
            self.long = 4.2
            self._ball() if self.lives else self.end()
        elif not self.bricks:
            self.level += 1
            self.score += 100
            self._wall()

    def _fly(self, ball: list[float], far: float) -> None:
        for side in (0, 1):
            ball[side] += ball[side + 2] * far
            hit = (int(ball[0] // 2), int(ball[1] - 2))
            if hit in self.bricks and ball[1] >= 2:
                ball[side + 2] = -ball[side + 2]
                ball[side] += 2 * ball[side + 2] * far
                self._break(hit)
        if ball[0] < 0.3 and ball[2] < 0 or ball[0] > self.wide - 0.3 and ball[2] > 0:
            ball[2] = -ball[2]
        if ball[1] < 0.3 and ball[3] < 0:
            ball[3] = -ball[3]
        if ball[3] > 0 and 18 <= ball[1] + 0.3 < 18.7 and abs(ball[0] - self.plate) < self.long / 2 + 0.25:
            turn = (ball[0] - self.plate) / (self.long / 2 + 0.25) * 1.05  # where it hits says where it goes
            ball[2], ball[3] = math.sin(turn), -math.cos(turn)

    def _break(self, spot: tuple[int, int]) -> None:
        self.bricks[spot] -= 1
        self.score += 5
        if self.bricks[spot] <= 0:
            del self.bricks[spot]
            if random.random() < 0.13:
                self.gifts.append([spot[0] * 2 + 1.0, spot[1] + 2.5, random.choices(self.GIFTS, (4, 4, 3, 1))[0]])

    def _take(self, what: str) -> None:
        self.score += 10
        if what == "wide":
            self.long = min(8.0, self.long + 1.6)
        elif what == "slow":
            self.slow = 60 * 8
        elif what == "life":
            self.lives = min(6, self.lives + 1)
        elif self.balls:
            x, y, a, b = self.balls[0]
            for turn in (-0.45, 0.45):
                self.balls.append([x, y, a * math.cos(turn) - b * math.sin(turn), a * math.sin(turn) + b * math.cos(turn)])

    def draw(self, paint: QPainter, size: float) -> None:
        paint.setPen(Qt.PenStyle.NoPen)
        for (x, y), hard in self.bricks.items():
            color = rainbow(y / 7)
            paint.setBrush(color.lighter(135) if hard > 1 else color)
            paint.drawRoundedRect(QRectF((x * 2 + 0.07) * size, (y + 2.08) * size, 1.86 * size, 0.84 * size), size * 0.2, size * 0.2)
        for x, y, what in self.gifts:
            paint.setBrush(QColor(255, 255, 255, 235))
            paint.drawRoundedRect(QRectF((x - 0.85) * size, (y - 0.42) * size, 1.7 * size, 0.84 * size), size * 0.4, size * 0.4)
            self.words(paint, QRectF((x - 0.9) * size, (y - 0.45) * size, 1.8 * size, 0.9 * size), {"wide": "<  >", "three": "x3", "slow": "slow", "life": "+1"}[what], size * 0.5, "#101630")
            paint.setPen(Qt.PenStyle.NoPen)
        left = (self.plate - self.long / 2) * size
        paint.setBrush(look.gradient(left, 0, left + self.long * size, 0))
        paint.drawRoundedRect(QRectF(left, 18 * size, self.long * size, 0.55 * size), size * 0.27, size * 0.27)
        for x, y, *_ in self.balls:
            paint.setBrush(QColor(255, 255, 255, 40))
            paint.drawEllipse(QPointF(x * size, y * size), size * 0.55, size * 0.55)
            paint.setBrush(QColor("#ffffff"))
            paint.drawEllipse(QPointF(x * size, y * size), size * 0.3, size * 0.3)
        self.words(paint, QRectF(0.4 * size, 0.3 * size, 8 * size, 1.2 * size), f"Level {self.level}", size * 0.7, SOFT)
        self.words(paint, QRectF(self.wide * size - 8 * size, 0.3 * size, 8 * size, 1.2 * size), "\u2022 " * self.lives, size * 0.9, look.colors[2])


class Sudoku(Game):
    name, hint, low = "Sudoku", "Click a field and type a number. N is for small notes, H helps. The score is your time in seconds", True
    wide, high = 9, 9

    def fresh(self) -> None:
        # A full one, made from a pattern and mixed, and then numbers are taken away as long as there is one way to solve it
        three = range(3)
        rows = [3 * a + b for a in random.sample(three, 3) for b in random.sample(three, 3)]
        columns = [3 * a + b for a in random.sample(three, 3) for b in random.sample(three, 3)]
        numbers = random.sample(range(1, 10), 9)
        self.full = [[numbers[(3 * (r % 3) + r // 3 + c) % 9] for c in columns] for r in rows]
        self.now = [list(row) for row in self.full]
        spots = random.sample([(x, y) for x in range(9) for y in range(9)], 81)
        left = 81
        for x, y in spots:
            if left <= 34:
                break
            old, self.now[y][x] = self.now[y][x], 0
            if self._ways([list(r) for r in self.now], [600]) != 1:
                self.now[y][x] = old
            else:
                left -= 1
        self.given = {(x, y) for x in range(9) for y in range(9) if self.now[y][x]}
        self.small: dict[tuple[int, int], set[int]] = {}
        self.at, self.notes, self.helps, self.since = (4, 4), False, 0, 0.0

    @staticmethod
    def _free(rows: list[list[int]], x: int, y: int) -> list[int]:
        a, b = x // 3 * 3, y // 3 * 3
        used = {*rows[y], *(rows[i][x] for i in range(9)), *(rows[j][i] for j in range(b, b + 3) for i in range(a, a + 3))}
        return [n for n in range(1, 10) if n not in used]

    def _ways(self, rows: list[list[int]], left: list[int]) -> int:
        """How many ways there are to finish it, but it stops at two. left keeps it from thinking for too long."""
        left[0] -= 1
        if left[0] < 0:
            return 2
        best: tuple[int, int, list[int]] | None = None
        for y in range(9):
            for x in range(9):
                if not rows[y][x]:
                    free = self._free(rows, x, y)
                    if best is None or len(free) < len(best[2]):
                        best = (x, y, free)
                        if len(free) < 2:
                            break
        if best is None:
            return 1
        x, y, free = best
        count = 0
        for n in free:
            rows[y][x] = n
            count += self._ways(rows, left)
            if count > 1:
                break
        rows[y][x] = 0
        return count

    def _put(self, number: int) -> None:
        if self.over or self.at in self.given:
            return
        self.since = self.since or time.monotonic()
        x, y = self.at
        if self.notes and number and not self.now[y][x]:
            self.small.setdefault(self.at, set()).symmetric_difference_update({number})
            return
        self.now[y][x] = 0 if self.now[y][x] == number else number
        if self.now == self.full:
            self.score = max(1, round(time.monotonic() - self.since) + 30 * self.helps)
            self.end(True)

    def key(self, way: str) -> None:
        if way == "space":
            self._put(0)
        else:
            x, y = {"l": (-1, 0), "r": (1, 0), "u": (0, -1), "d": (0, 1)}[way]
            self.at = ((self.at[0] + x) % 9, (self.at[1] + y) % 9)

    def keyPressEvent(self, a0: Any) -> None:
        text = a0.text()
        if self.over:
            super().keyPressEvent(a0)
            return
        if text.isdigit():
            self._put(int(text))
        elif a0.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self._put(0)
        elif a0.key() == Qt.Key.Key_N:
            self.notes = not self.notes
        elif a0.key() == Qt.Key.Key_H and self.at not in self.given:
            self.helps += 1
            x, y = self.at
            self.now[y][x], notes, self.notes = 0, self.notes, False
            self._put(self.full[y][x])
            self.notes = notes
        else:
            super().keyPressEvent(a0)
        self.told()
        self.update()

    def mousePressEvent(self, a0: Any) -> None:
        self.setFocus()
        room, size = self.board()
        x, y = int((a0.position().x() - room.x()) // size), int((a0.position().y() - room.y()) // size)
        if 0 <= x < 9 and 0 <= y < 9:
            self.at = (x, y)
        self.update()

    def draw(self, paint: QPainter, size: float) -> None:
        ax, ay = self.at
        chosen = self.now[ay][ax]
        for y in range(9):
            for x in range(9):
                number, room = self.now[y][x], QRectF(x * size, y * size, size, size)
                near = x == ax or y == ay or (x // 3, y // 3) == (ax // 3, ay // 3)
                if (x, y) == self.at:
                    self.cell(paint, size, x, y, rainbow((x + y) / 16), 0.03, 0.12)
                elif chosen and number == chosen:
                    color = rainbow((x + y) / 16)
                    color.setAlpha(110)
                    self.cell(paint, size, x, y, color, 0.03, 0.12)
                elif near:
                    self.cell(paint, size, x, y, QColor(255, 255, 255, 14), 0.03, 0.12)
                if number:
                    twice = sum(self.now[y][i] == number for i in range(9)) > 1 or sum(self.now[i][x] == number for i in range(9)) > 1 or sum(self.now[j][i] == number for j in range(y // 3 * 3, y // 3 * 3 + 3) for i in range(x // 3 * 3, x // 3 * 3 + 3)) > 1
                    self.words(paint, room, str(number), size * 0.5, "#ff6a7a" if twice and (x, y) not in self.given else "#ffffff" if (x, y) in self.given or (x, y) == self.at else "#8fd0ff")
                else:
                    for n in self.small.get((x, y), ()):
                        self.words(paint, QRectF((x + (n - 1) % 3 / 3) * size, (y + (n - 1) // 3 / 3) * size, size / 3, size / 3), str(n), size * 0.22, SOFT)
        for i in range(10):
            paint.setPen(QPen(QColor(255, 255, 255, 120 if i % 3 == 0 else 30), 2 if i % 3 == 0 else 1))
            paint.drawLine(QPointF(i * size, 0), QPointF(i * size, 9 * size))
            paint.drawLine(QPointF(0, i * size), QPointF(9 * size, i * size))


class Four(Game):
    name, hint = "Four in a row", "You are blue. Click a column, or arrows and Space. Every game you win makes it think further"
    wide, high = 7, 7  # the first row is where a piece waits
    LINES = [[(x + i * a, y + i * b) for i in range(4)] for x in range(7) for y in range(6) for a, b in ((1, 0), (0, 1), (1, 1), (1, -1)) if 0 <= x + 3 * a < 7 and 0 <= y + 3 * b < 6]
    wins = 0  # in a row, and that is the score

    def fresh(self) -> None:
        self.cells: dict[tuple[int, int], int] = {}
        self.at, self.thinking, self.line = 3, False, []  # type: ignore[var-annotated]
        self.setMouseTracking(True)

    def _low(self, x: int) -> int:
        return next((y for y in range(5, -1, -1) if (x, y) not in self.cells), -1)

    def _won(self, who: int) -> list[tuple[int, int]]:
        return next((line for line in self.LINES if all(self.cells.get(s) == who for s in line)), [])

    def _worth(self) -> int:
        """How good it looks for the PC."""
        worth = sum({2: 4, 1: -4}.get(self.cells.get((3, y), 0), 0) for y in range(6))
        for line in self.LINES:
            mine = theirs = 0
            for spot in line:
                who = self.cells.get(spot, 0)
                mine += who == 2
                theirs += who == 1
            if not theirs:
                worth += (0, 1, 6, 40)[mine] if mine < 4 else 9000
            elif not mine:
                worth -= (0, 1, 6, 44)[theirs] if theirs < 4 else 9000
        return worth

    def _think(self, deep: int, low: int, high: int, who: int) -> int:
        if self._won(3 - who):
            return (-10000 - deep) if who == 2 else 10000 + deep
        free = [x for x in (3, 2, 4, 1, 5, 0, 6) if self._low(x) >= 0]
        if not free:
            return 0
        if not deep:
            return self._worth()
        best = -99999 if who == 2 else 99999
        for x in free:
            spot = (x, self._low(x))
            self.cells[spot] = who
            worth = self._think(deep - 1, low, high, 3 - who)
            del self.cells[spot]
            if who == 2:
                best = max(best, worth)
                low = max(low, best)
            else:
                best = min(best, worth)
                high = min(high, best)
            if low >= high:
                break
        return best

    def _answer(self) -> None:
        if self.over or not self.thinking:
            return
        deep = min(5, 2 + Four.wins)
        rows = []
        for x in (3, 2, 4, 1, 5, 0, 6):
            if (y := self._low(x)) >= 0:
                self.cells[x, y] = 2
                rows.append((self._think(deep - 1, -99999, 99999, 1), random.random(), x))
                del self.cells[x, y]
        self.thinking = False
        self._drop(max(rows)[2], 2)

    def _drop(self, x: int, who: int) -> None:
        if (y := self._low(x)) < 0:
            return
        self.cells[x, y] = who
        if line := self._won(who):
            self.line = line
            Four.wins = Four.wins + 1 if who == 1 else 0
            self.score = Four.wins
            self.end(who == 1)
        elif len(self.cells) == 42:
            self.end()
        elif who == 1:
            self.thinking = True
            QTimer.singleShot(220, self._answer)
        self.told()
        self.update()

    def key(self, way: str) -> None:
        if way in "lr":
            self.at = (self.at + (1 if way == "r" else -1)) % 7
        elif not self.thinking:
            self._drop(self.at, 1)

    def _column(self, a0: Any) -> int:
        room, size = self.board()
        x = int((a0.position().x() - room.x()) // size)
        return x if 0 <= x < 7 else -1

    def mouseMoveEvent(self, a0: Any) -> None:
        if (x := self._column(a0)) >= 0:
            self.at = x
            self.update()

    def mousePressEvent(self, a0: Any) -> None:
        self.setFocus()
        if self.over:
            self.new()
        elif not self.thinking and (x := self._column(a0)) >= 0:
            self.at = x
            self._drop(x, 1)

    def draw(self, paint: QPainter, size: float) -> None:
        mine, theirs = QColor(look.colors[0]), QColor(look.colors[2])
        if not self.over:
            color = QColor(theirs if self.thinking else mine)
            color.setAlpha(190)
            self.cell(paint, size, self.at, 0, color, 0.1, 0.5)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(255, 255, 255, 12))
        paint.drawRoundedRect(QRectF(0, size, 7 * size, 6 * size), size * 0.2, size * 0.2)
        for y in range(6):
            for x in range(7):
                who = self.cells.get((x, y), 0)
                self.cell(paint, size, x, y + 1, mine if who == 1 else theirs if who == 2 else QColor(0, 0, 0, 110), 0.1, 0.5)
                if (x, y) in self.line:
                    paint.setPen(QPen(QColor("#ffffff"), size * 0.06))
                    paint.setBrush(Qt.BrushStyle.NoBrush)
                    paint.drawEllipse(QPointF((x + 0.5) * size, (y + 1.5) * size), size * 0.33, size * 0.33)


class Cards(Game):
    name, hint, low = "Solitaire", "Click a card and it goes where it fits, or drag it. U takes back a move. The score is your time in seconds", True
    wide, high = 9.2, 8.4
    STEP, TALL, BROAD = 1.3, 1.62, 1.18  # between the piles, and how big a card is, all in fields
    REDS = (1, 2)  # of spades, hearts, diamonds, clubs

    def fresh(self) -> None:
        pack = [(kind, number) for kind in range(4) for number in range(1, 14)]
        random.shuffle(pack)
        # 0 is the pack, 1 what is open next to it, 2 to 5 the four homes, 6 to 12 the seven piles. A card is kind, number, open
        self.piles: list[list[tuple[int, int, bool]]] = [[] for _ in range(13)]
        for i in range(7):
            self.piles[6 + i] = [(*pack.pop(), k == i) for k in range(i + 1)]
        self.piles[0] = [(*card, False) for card in pack]
        self.before: list[list[list[tuple[int, int, bool]]]] = []
        self.held: list[tuple[int, int, bool]] = []
        self.home, self.spot, self.press = -1, QPointF(), QPointF()
        self.since = 0.0
        self.setMouseTracking(False)

    def place(self, pile: int, index: int = 0) -> QRectF:
        x, y = {0: (0, 0), 1: (1, 0)}.get(pile, (pile + 1, 0) if pile < 6 else (pile - 6, 1.9))
        if pile >= 6:
            rows = self.piles[pile]
            shut, open_ = 0.16, 0.42
            need = sum(open_ if c[2] else shut for c in rows[:-1])
            if need > 4.7:
                open_ *= 4.7 / need
            y += sum(open_ if c[2] else shut for c in rows[:index])
        return QRectF(0.08 + x * self.STEP, 0.1 + y, self.BROAD, self.TALL)

    def fits(self, card: tuple[int, int, bool], pile: int, many: int = 1) -> bool:
        rows = self.piles[pile]
        if 2 <= pile <= 5:
            return many == 1 and (rows[-1][0] == card[0] and rows[-1][1] == card[1] - 1 if rows else card[1] == 1)
        if pile < 6:
            return False
        return rows[-1][2] and rows[-1][1] == card[1] + 1 and (rows[-1][0] in self.REDS) != (card[0] in self.REDS) if rows else card[1] == 13

    def _keep(self) -> None:
        self.since = self.since or time.monotonic()
        self.before = [*self.before[-300:], [list(p) for p in self.piles]]

    def _opened(self) -> None:
        for pile in self.piles[6:]:
            if pile and not pile[-1][2]:
                pile[-1] = (*pile[-1][:2], True)
        if all(len(self.piles[i]) == 13 for i in range(2, 6)):
            self.score = max(1, round(time.monotonic() - self.since))
            self.end(True)

    def _turn(self) -> None:
        self._keep()
        if self.piles[0]:
            self.piles[1].append((*self.piles[0].pop()[:2], True))
        else:
            self.piles[0] = [(*c[:2], False) for c in reversed(self.piles[1])]
            self.piles[1] = []

    def _under(self, spot: QPointF) -> tuple[int, int]:
        """The pile and the card in it. An empty pile is card -1."""
        for pile in range(13):
            rows = self.piles[pile]
            for index in range(len(rows) - 1, -1, -1) if pile >= 6 else [len(rows) - 1] if rows else []:
                if self.place(pile, index).contains(spot):
                    return pile, index
            if not rows and self.place(pile).contains(spot):
                return pile, -1
        return -1, -1

    def _at(self, a0: Any) -> QPointF:
        room, size = self.board()
        return QPointF((a0.position().x() - room.x()) / size, (a0.position().y() - room.y()) / size)

    def mousePressEvent(self, a0: Any) -> None:
        self.setFocus()
        if self.over:
            self.new()
            return
        self.press = self.spot = self._at(a0)
        pile, index = self._under(self.press)
        if pile == 0:
            self._turn()
        elif pile > 0 and index >= 0 and self.piles[pile][index][2]:
            self.home, self.held = pile, self.piles[pile][index:]
            self.piles[pile] = self.piles[pile][:index]
        self.told()
        self.update()

    def mouseMoveEvent(self, a0: Any) -> None:
        if self.held:
            self.spot = self._at(a0)
            self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        if not self.held:
            return
        held, home, self.held = self.held, self.home, []
        moved = self.spot - self.press
        to = -1
        if abs(moved.x()) + abs(moved.y()) < 0.15:  # a click: the best place for it
            to = next((p for p in (*range(2, 6), *sorted(range(6, 13), key=lambda p: not self.piles[p])) if p != home and self.fits(held[0], p, len(held)) and not (p >= 6 and held[0][1] == 13 and home >= 6 and not self.piles[home])), -1)
        else:
            middle = self.place(home, len(self.piles[home])).translated(moved).center() if home >= 6 else self.place(home).translated(moved).center()
            near = [(abs((where := self.place(p, max(0, len(self.piles[p]) - 1))).center().x() - middle.x()) + abs(where.center().y() - middle.y()) * 0.4, p) for p in range(2, 13) if p != home and self.fits(held[0], p, len(held))]
            if near and min(near)[0] < 1.3:
                to = min(near)[1]
        self.piles[home] += held
        if to >= 0:
            self._keep()
            self.piles[home] = self.piles[home][: -len(held)]
            self.piles[to] += held
            self._opened()
        self.told()
        self.update()

    def keyPressEvent(self, a0: Any) -> None:
        if self.over:
            super().keyPressEvent(a0)
            return
        if a0.key() == Qt.Key.Key_U or a0.key() == Qt.Key.Key_Z and a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if self.before and not self.held:
                self.piles = self.before.pop()
        elif a0.key() == Qt.Key.Key_Space and not self.held:
            self._turn()
        else:
            super().keyPressEvent(a0)
            return
        self.told()
        self.update()

    def _suit(self, paint: QPainter, kind: int, x: float, y: float, size: float) -> None:
        """Drawn, because not every font has them, and some make them colorful."""
        road = QPainterPath()
        s = size / 2
        if kind == 2:
            road.addPolygon(QPolygonF([QPointF(x, y - s), QPointF(x + s * 0.76, y), QPointF(x, y + s), QPointF(x - s * 0.76, y), QPointF(x, y - s)]))
        elif kind == 3:
            for dx, dy in ((0, -0.45), (-0.47, 0.2), (0.47, 0.2)):
                road.addEllipse(QPointF(x + dx * s, y + dy * s), s * 0.44, s * 0.44)
            road.addEllipse(QPointF(x, y), s * 0.24, s * 0.24)
        else:
            up = -1 if kind == 1 else 1  # a spade is a heart upside down with a foot
            road.moveTo(x, y - up * s * 0.95)
            road.cubicTo(x + s * 0.3, y - up * s * 0.45, x + s, y - up * s * 0.1, x + s * 0.95, y + up * s * 0.38)
            road.cubicTo(x + s * 0.9, y + up * s * 0.92, x + s * 0.2, y + up * s * 0.9, x, y + up * s * 0.35)
            road.cubicTo(x - s * 0.2, y + up * s * 0.9, x - s * 0.9, y + up * s * 0.92, x - s * 0.95, y + up * s * 0.38)
            road.cubicTo(x - s, y - up * s * 0.1, x - s * 0.3, y - up * s * 0.45, x, y - up * s * 0.95)
        road.setFillRule(Qt.FillRule.WindingFill)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor("#e8264f") if kind in self.REDS else QColor("#1b2140"))
        paint.drawPath(road)
        if kind in (0, 3):
            paint.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x + s * 0.32, y + s), QPointF(x - s * 0.32, y + s)]))

    def _card(self, paint: QPainter, room: QRectF, card: tuple[int, int, bool], size: float) -> None:
        room = QRectF(room.x() * size, room.y() * size, room.width() * size, room.height() * size)
        round_ = size * 0.1
        paint.setPen(QPen(QColor(8, 12, 30, 170), 1))
        if not card[2]:
            paint.setBrush(look.gradient(room.left(), room.top(), room.right(), room.bottom()))
            paint.drawRoundedRect(room, round_, round_)
            paint.setPen(QPen(QColor(255, 255, 255, 90), 1.2))
            paint.setBrush(Qt.BrushStyle.NoBrush)
            paint.drawRoundedRect(room.adjusted(size * 0.08, size * 0.08, -size * 0.08, -size * 0.08), round_, round_)
            return
        paint.setBrush(QColor("#f3f5fd"))
        paint.drawRoundedRect(room, round_, round_)
        kind, number, _ = card
        name = {1: "A", 11: "J", 12: "Q", 13: "K"}.get(number, str(number))
        color = "#e8264f" if kind in self.REDS else "#1b2140"
        self.words(paint, QRectF(room.x() + size * 0.03, room.y() + size * 0.02, size * 0.5, size * 0.4), name, size * 0.32, color)
        self._suit(paint, kind, room.right() - size * 0.22, room.y() + size * 0.22, size * 0.26)
        self._suit(paint, kind, room.center().x(), room.center().y() + size * 0.2, size * 0.62)

    def draw(self, paint: QPainter, size: float) -> None:
        for pile in range(13):
            room = self.place(pile)
            paint.setPen(QPen(QColor(255, 255, 255, 45), 1.2))
            paint.setBrush(QColor(255, 255, 255, 10))
            paint.drawRoundedRect(QRectF(room.x() * size, room.y() * size, room.width() * size, room.height() * size), size * 0.1, size * 0.1)
            rows = self.piles[pile]
            if pile == 0 and not rows and self.piles[1]:
                self.words(paint, QRectF(room.x() * size, room.y() * size, room.width() * size, room.height() * size), "\ue72c", size * 0.45, SOFT)
            for index in range(len(rows)) if pile >= 6 else range(max(0, len(rows) - 1), len(rows)):
                self._card(paint, self.place(pile, index), rows[index], size)
        for i, card in enumerate(self.held):
            room = self.place(self.home, len(self.piles[self.home])) if self.home >= 6 else self.place(self.home)
            self._card(paint, room.translated(self.spot - self.press).translated(0, i * 0.42), card, size)


class Typing(Game):
    name, hint = "Typing", "Type the words, a space after each. You have one minute, and the score is words per minute"
    wide, high, tick = 14, 8, 200
    WORDS = "the of and to in is you that it he was for on are with as his they be at one have this from or had by hot but some what there we can out other were all your when up use word how said an each she which do their time if will way about many then them would write like so these her long make thing see him two has look more day could go come did my sound no most number who over know water than call first people may down side been now find any new work part take get place made live where after back little only round man year came show every good me give our under name very through just form much great think say help low line before turn cause same mean differ move right boy old too does tell sentence set three want air well also play small end put home read hand port large spell add even land here must big high such follow act why ask men change went light kind off need house picture try again animal point mother world near build self earth father head stand own page should country found answer school grow study still learn plant cover food sun four thought let keep eye never last door between city tree cross since hard start might story saw far sea draw left late run while press close night real life few stop open seem together next white children begin got walk example ease paper often always music those both mark book letter until mile river car feet care second group carry took rain eat room friend began idea fish mountain north once base hear horse cut sure watch color face wood main enough plain girl usual young ready above ever red list though feel talk bird soon body dog family direct leave song measure state product black short class wind question happen complete ship area half rock order fire south problem piece told knew pass farm top whole king size heard best hour better true during hundred remember step early hold west ground interest reach fast five sing listen six table travel less morning ten simple several toward war lay against pattern slow center love person money serve appear road map science rule govern pull cold notice voice fall power town fine certain fly unit lead cry dark machine note wait plan figure star box noun field rest correct able pound done beauty drive stood contain front teach week final gave green quick develop sleep warm free minute strong special mind behind clear tail produce fact street inch lot nothing course stay wheel full force blue object decide surface deep moon island foot yet busy test record boat common gold possible plane age dry wonder laugh thousand ago ran check game shape yes cool miss brought heat snow bed bring sit perhaps fill east weight language among".split()

    def fresh(self) -> None:
        self.words_ = random.choices([w for w in self.WORDS if len(w) > 1], k=260)
        self.at, self.typed, self.good, self.bad, self.left = 0, "", 0, 0, 60.0
        self.right: list[bool] = []

    def step(self) -> None:
        self.left -= self.tick / 1000
        gone = 60 - self.left
        self.score = round(self.good / 5 / max(gone, 3) * 60)
        if self.left <= 0:
            self.score = round(self.good / 5)
            self.end(True)

    def keyPressEvent(self, a0: Any) -> None:
        text = a0.text()
        if self.over or a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                super().keyPressEvent(a0)
            return
        if a0.key() == Qt.Key.Key_Escape or a0.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            super().keyPressEvent(a0)
            return
        if a0.key() == Qt.Key.Key_Backspace:
            self.typed = self.typed[:-1]
        elif text == " " and self.typed:
            word = self.words_[self.at]
            self.right.append(self.typed == word)
            if self.right[-1]:
                self.good += len(word) + 1
            else:
                self.bad += 1
            self.at, self.typed = self.at + 1, ""
            if self.at + 60 > len(self.words_):
                self.words_ += random.choices(self.WORDS, k=100)
        elif text.isprintable() and text.strip():
            self.go()
            self.typed = (self.typed + text)[:24]
        self.told()
        self.update()

    def draw(self, paint: QPainter, size: float) -> None:
        font = QFont("Nebula UI")
        font.setPixelSize(max(1, round(size * 0.62)))
        measure = QFontMetricsF(font)
        lines: list[list[int]] = [[]]
        wide = 0.0
        for i, word in enumerate(self.words_):
            far = measure.horizontalAdvance(word + " ")
            if wide + far > size * 13:
                if len(lines) > 90:
                    break
                lines.append([])
                wide = 0
            lines[-1].append(i)
            wide += far
        here = next((n for n, line in enumerate(lines) if self.at in line), 0)
        for row, line in enumerate(lines[max(0, here - 1) : max(0, here - 1) + 5]):
            x = size * 0.5
            y = size * (1.8 + row * 1.15)
            for i in line:
                word = self.words_[i]
                paint.setFont(font)
                if i == self.at:
                    room = QRectF(x - size * 0.1, y, measure.horizontalAdvance(max(word, self.typed, key=len)) + size * 0.2, size)
                    paint.setPen(Qt.PenStyle.NoPen)
                    paint.setBrush(QColor(255, 255, 255, 26))
                    paint.drawRoundedRect(room, size * 0.14, size * 0.14)
                    left = x
                    for k, letter in enumerate(word):
                        paint.setPen(QColor("#ffffff" if k >= len(self.typed) else "#39d58a" if self.typed[k] == letter else "#ff5b78"))
                        paint.drawText(QPointF(left, y + size * 0.72), letter)
                        left += measure.horizontalAdvance(letter)
                    if len(self.typed) > len(word):
                        paint.setPen(QColor("#ff5b78"))
                        paint.drawText(QPointF(left, y + size * 0.72), self.typed[len(word) :])
                else:
                    paint.setPen(QColor(("#39d58a" if self.right[i] else "#ff5b78") if i < len(self.right) else SOFT))
                    paint.drawText(QPointF(x, y + size * 0.72), word)
                x += measure.horizontalAdvance(word + " ")
        self.words(paint, QRectF(0, size * 0.2, size * 14, size * 1.3), f"{max(0, round(self.left))}", size * 1.0, "#ffffff" if self.left > 10 else "#ff5b78", True)


class Reversi(Game):
    name, hint = "Reversi", "Catch red ones between two blue ones, and they turn blue"
    wide, high = 8, 8
    WAYS = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]
    # A corner can never be turned again. The fields next to one give it away.
    WORTH = [[90, -18, 9, 6, 6, 9, -18, 90], [-18, -34, -4, -2, -2, -4, -34, -18], [9, -4, 6, 2, 2, 6, -4, 9], [6, -2, 2, 1, 1, 2, -2, 6]]
    WORTH += WORTH[::-1]

    def fresh(self) -> None:
        self.cells: dict[tuple[int, int], int] = {(3, 3): 2, (4, 4): 2, (3, 4): 1, (4, 3): 1}
        self.at, self.thinking, self.last, self.said = (2, 3), False, (-1, -1), ""
        self.setMouseTracking(True)

    def turns(self, spot: tuple[int, int], who: int) -> list[tuple[int, int]]:
        if spot in self.cells:
            return []
        found = []
        for a, b in self.WAYS:
            x, y = spot[0] + a, spot[1] + b
            line = []
            while self.cells.get((x, y)) == 3 - who:
                line.append((x, y))
                x, y = x + a, y + b
            if line and self.cells.get((x, y)) == who:
                found += line
        return found

    def moves(self, who: int) -> list[tuple[int, int]]:
        return [(x, y) for x in range(8) for y in range(8) if self.turns((x, y), who)]

    def _with(self, spot: tuple[int, int], who: int, turned: list[tuple[int, int]]) -> None:
        self.cells[spot] = who
        for one in turned:
            self.cells[one] = who

    def _think(self, deep: int, low: float, high: float, who: int) -> float:
        mine, theirs = self.moves(2), self.moves(1)
        if not mine and not theirs:
            return 1000 * sum(1 if v == 2 else -1 for v in self.cells.values())
        if not deep:
            return sum(self.WORTH[y][x] * (1 if v == 2 else -1) for (x, y), v in self.cells.items()) + 5 * (len(mine) - len(theirs))
        free = mine if who == 2 else theirs
        if not free:
            return self._think(deep - 1, low, high, 3 - who)
        best = -1e9 if who == 2 else 1e9
        for spot in sorted(free, key=lambda s: -self.WORTH[s[1]][s[0]]):
            turned = self.turns(spot, who)
            self._with(spot, who, turned)
            worth = self._think(deep - 1, low, high, 3 - who)
            del self.cells[spot]
            for one in turned:
                self.cells[one] = 3 - who
            if who == 2:
                best, low = max(best, worth), max(low, worth)
            else:
                best, high = min(best, worth), min(high, worth)
            if low >= high:
                break
        return best

    def _answer(self) -> None:
        if self.over or not self.thinking:
            return
        rows = []
        for spot in self.moves(2):
            turned = self.turns(spot, 2)
            self._with(spot, 2, turned)
            rows.append((self._think(2, -1e9, 1e9, 1), random.random(), spot))
            del self.cells[spot]
            for one in turned:
                self.cells[one] = 1
        self.thinking = False
        if rows:
            self._put(max(rows)[2], 2)

    def _put(self, spot: tuple[int, int], who: int) -> None:
        turned = self.turns(spot, who)
        if not turned or self.over:
            return
        self._with(spot, who, turned)
        self.last, self.said = spot, ""
        next_ = 3 - who
        if not self.moves(next_):
            next_ = who
            if not self.moves(who):
                self.score = sum(v == 1 for v in self.cells.values())
                self.end(self.score > len(self.cells) - self.score)
                return
            self.said = "Red can't move, so it is your turn again" if who == 1 else "You can't move, so red goes again"
        if next_ == 2:
            self.thinking = True
            QTimer.singleShot(420, self._answer)
        self.told()
        self.update()

    def _mine(self, spot: tuple[int, int]) -> None:
        if self.over:
            self.new()
        elif not self.thinking:
            self._put(spot, 1)

    def _spot(self, a0: Any) -> tuple[int, int]:
        room, size = self.board()
        return int((a0.position().x() - room.x()) // size), int((a0.position().y() - room.y()) // size)

    def mouseMoveEvent(self, a0: Any) -> None:
        if (spot := self._spot(a0)) != self.at and 0 <= spot[0] < 8 and 0 <= spot[1] < 8:
            self.at = spot
            self.update()

    def mousePressEvent(self, a0: Any) -> None:
        self.setFocus()
        self._mine(self._spot(a0))

    def keyPressEvent(self, a0: Any) -> None:
        way = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}.get(a0.key())
        if way and not self.over:
            self.at = ((self.at[0] + way[0]) % 8, (self.at[1] + way[1]) % 8)
            self.update()
        elif a0.key() == Qt.Key.Key_Space:
            self._mine(self.at)
        else:
            super().keyPressEvent(a0)

    def draw(self, paint: QPainter, size: float) -> None:
        free = set() if self.thinking or self.over else set(self.moves(1))
        for y in range(8):
            for x in range(8):
                spot = (x, y)
                self.cell(paint, size, x, y, QColor(255, 255, 255, 34 if spot == self.at else 15), 0.03, 0.12)
                middle = QPointF((x + 0.5) * size, (y + 0.5) * size)
                if who := self.cells.get(spot):
                    paint.setBrush(QColor("#2ea8ff" if who == 1 else "#ff3a5e"))
                    paint.setPen(QPen(QColor(255, 255, 255, 230 if spot == self.last else 50), 2.4 if spot == self.last else 1.2))
                    paint.drawEllipse(middle, size * 0.38, size * 0.38)
                elif spot in free:
                    paint.setPen(QPen(QColor(120, 200, 255, 150), 1.6))
                    paint.setBrush(Qt.BrushStyle.NoBrush)
                    paint.drawEllipse(middle, size * 0.13, size * 0.13)


def _chess_shape(kind: int) -> list[QPainterPath]:
    """The pieces, drawn here so that they look the same on every PC. In a field that is 100 big. The second part is only lines."""
    body, lines = QPainterPath(), QPainterPath()

    def shape(*points: Any) -> None:
        """Two numbers are a straight line, four are a curve."""
        body.moveTo(*points[0])
        for point in points[1:]:
            body.lineTo(*point) if len(point) == 2 else body.quadTo(*point)
        body.closeSubpath()

    body.setFillRule(Qt.FillRule.WindingFill)
    body.addRoundedRect(QRectF(24, 80, 52, 10), 4, 4)
    if kind == 1:
        body.addEllipse(QPointF(50, 34), 12.5, 12.5)
        shape((38, 47), (62, 47), (60, 52), (57, 66, 68, 80), (32, 80), (43, 66, 40, 52))
    elif kind == 2:
        shape((31, 80), (33, 62, 50, 50), (42, 53, 34, 58), (26, 62, 22, 54), (20, 48, 28, 43), (34, 30, 42, 24), (42, 17), (49, 21), (72, 24, 73, 52), (74, 68, 70, 80))
        lines.addEllipse(QPointF(42.5, 34), 1.6, 1.6)
        lines.moveTo(57, 28)
        lines.quadTo(68, 38, 65, 68)
    elif kind == 3:
        body.addEllipse(QPointF(50, 17), 4.5, 4.5)
        shape((50, 20), (68, 36, 64, 50), (62, 57, 57, 60), (59, 72, 67, 80), (33, 80), (41, 72, 43, 60), (38, 57, 36, 50), (32, 36, 50, 20))
        lines.moveTo(56, 32)
        lines.lineTo(49, 43)
        lines.moveTo(41, 60)
        lines.lineTo(59, 60)
    elif kind == 4:
        shape((29, 20), (38, 20), (38, 26), (45, 26), (45, 20), (55, 20), (55, 26), (62, 26), (62, 20), (71, 20), (71, 34), (63, 41), (65, 70), (69, 80), (31, 80), (35, 70), (37, 41), (29, 34))
        lines.moveTo(37, 41)
        lines.lineTo(63, 41)
        lines.moveTo(35, 70)
        lines.lineTo(65, 70)
    elif kind == 5:
        for x, y in ((18, 31), (34, 22), (50, 18), (66, 22), (82, 31)):
            body.addEllipse(QPointF(x, y), 4.6, 4.6)
        shape((18, 32), (32, 54), (34, 24), (44, 51), (50, 20), (56, 51), (66, 24), (68, 54), (82, 32), (72, 62), (67, 70, 70, 80), (30, 80), (33, 70, 28, 62))
        lines.moveTo(29, 64)
        lines.quadTo(50, 57, 71, 64)
    else:
        shape((47, 10), (53, 10), (53, 15), (58, 15), (58, 21), (53, 21), (53, 30), (47, 30), (47, 21), (42, 21), (42, 15), (47, 15))
        shape((50, 44), (54, 28, 68, 31), (86, 37, 76, 56), (72, 62, 70, 66), (69, 73, 71, 80), (29, 80), (31, 73, 30, 66), (28, 62, 24, 56), (14, 37, 32, 31), (46, 28, 50, 44))
        shape((44, 34), (50, 24, 56, 34), (50, 52))
        lines.moveTo(30, 66)
        lines.quadTo(50, 58, 70, 66)
    return [body.simplified(), lines]


class _Said(QObject):
    done = pyqtSignal(int, object)


class Chess(Game):
    name, hint, low = "Chess", "Click a piece and where it goes, or drag it. U takes back a move", True
    wide, high = 11, 8
    LEVELS = ((1, "Easy"), (2, "Medium"), (3, "Hard"), (0, "Two people"))
    SHAPES = {kind: _chess_shape(kind) for kind in range(1, 7)}

    def __init__(self, told: Callable[[], None]):
        saved = read_json(art("chess.json"), {})
        self.saved = saved if isinstance(saved, dict) else {}
        self.level = self.saved.get("level") if self.saved.get("level") in (0, 1, 2, 3) else 1
        self.player: chess.Player | None = None
        self.round = 0
        super().__init__(told)
        self.voice = _Said(self)
        self.voice.done.connect(self._answered)
        self.setMouseTracking(True)
        self._again([m for m in self.saved.get("moves", []) if isinstance(m, list) and len(m) == 3])

    def fresh(self) -> None:
        self.game, self.done = chess.Board(), []
        self.pick, self.at, self.drag, self.thinking = 0, 85, None, False
        self.free = self.game.moves()
        self._quiet()

    def new(self) -> None:
        super().new()
        self._save()

    def _quiet(self) -> None:
        self.round += 1
        self.thinking = False
        if self.player:
            self.player.halt = True

    def _again(self, moves: list[list[int]]) -> None:
        """The game from last time, or the one before the last move."""
        self.game, self.done, self.pick = chess.Board(), [], 0
        self.over = self.won = False
        self.score = 0
        for move in moves:
            if tuple(move) not in self.game.moves():
                break
            self.game.play(tuple(move))  # type: ignore[arg-type]
            self.done.append(tuple(move))
        self.free = self.game.moves()
        if self.game.over():  # it was over already
            self.fresh()
        elif self.level and self.game.side == -1:
            self._ask()

    def _save(self) -> None:
        write_json(art("chess.json"), {"level": self.level, "moves": self.done})

    def _ask(self) -> None:
        self._quiet()
        self.thinking = True
        turn, player, game = self.round, chess.Player(self.level), self.game.copy()
        self.player = player

        def work() -> None:
            start = time.monotonic()
            answer = player.answer(game)
            time.sleep(max(0.0, 0.45 - (time.monotonic() - start)))  # so that you see what moves
            try:
                self.voice.done.emit(turn, answer)
            except RuntimeError:
                pass  # the window is closed

        win.in_background(work)

    def _answered(self, turn: int, move: Any) -> None:
        if turn == self.round and move:
            self.thinking = False
            self._go(move)

    def _go(self, move: tuple[int, int, int]) -> None:
        self.game.play(move)
        self.done.append(move)
        self.pick, self.free = 0, self.game.moves()
        if why := self.game.over():
            mate, mine = why == "Checkmate", self.game.side == -1
            self.cheer = "" if self.level else "White wins" if mine else "Black wins"
            self.score = (len(self.done) + 1) // 2
            self.ending = "Checkmate. " if mate else why + ". "
            if not self.level or self.level and not mate:
                self.score = 0  # not something to be the best at
            self.end(mate and (mine or not self.level))
        elif self.level and self.game.side == -1:
            self._ask()
        self._save()
        self.told()
        self.update()

    def take_back(self) -> None:
        if not self.done:
            return
        self._quiet()
        count = 2 if self.level and len(self.done) % 2 == 0 else 1
        self._again([list(m) for m in self.done[:-count]])
        self._save()
        self.told()
        self.update()

    def set_level(self, level: int) -> None:
        self.level = level
        self._quiet()
        if self.over:
            self.new()
        elif level and self.game.side == -1:
            self._ask()
        self._save()
        self.told()
        self.update()

    # ---- the mouse and the keys

    def _try(self, spot: int) -> None:
        """A click on a field: choose a piece, or move the chosen one here."""
        if self.over:
            self.new()
            return
        if self.thinking:
            return
        for move in self.free:
            if move[0] == self.pick and move[1] == spot:  # a pawn becomes a queen, which comes first in the list
                self._go(move)
                return
        piece = self.game.cells[spot]
        self.pick = spot if piece != chess.EDGE and piece * self.game.side > 0 else 0
        self.update()

    def _spot(self, a0: Any) -> int:
        room, size = self.board()
        x, y = (a0.position().x() - room.x()) / size, (a0.position().y() - room.y()) / size
        return 21 + int(y) * 10 + int(x) if 0 <= x < 8 and 0 <= y < 8 else 0

    def _buttons(self) -> list[tuple[QRectF, str, Callable[[], None], bool]]:
        rows: list[tuple[QRectF, str, Callable[[], None], bool]] = []
        for i, (level, name) in enumerate(self.LEVELS):
            rows.append((QRectF(8.3, 0.12 + i * 0.68, 2.6, 0.58), name, lambda level=level: self.set_level(level), level == self.level))
        rows.append((QRectF(8.3, 7.3, 2.6, 0.58), "Take back", self.take_back, False))
        return rows

    def mousePressEvent(self, a0: Any) -> None:
        self.setFocus()
        room, size = self.board()
        point = QPointF((a0.position().x() - room.x()) / size, (a0.position().y() - room.y()) / size)
        for place, _, action, _on in self._buttons():
            if place.contains(point):
                action()
                return
        if spot := self._spot(a0):
            self._try(spot)
            self.drag = a0.position() if self.pick == spot else None

    def mouseMoveEvent(self, a0: Any) -> None:
        if self.drag is not None:
            self.drag = a0.position()
            self.update()
        elif (spot := self._spot(a0)) and spot != self.at:
            self.at = spot
            self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        if self.drag is not None:
            self.drag = None
            if (spot := self._spot(a0)) and spot != self.pick and any(m[0] == self.pick and m[1] == spot for m in self.free):
                self._try(spot)
            self.update()

    def keyPressEvent(self, a0: Any) -> None:
        way = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: -10, Qt.Key.Key_Down: 10}.get(a0.key())
        if way and not self.over:
            if self.game.cells[self.at + way] != chess.EDGE:
                self.at += way
            self.update()
        elif a0.key() == Qt.Key.Key_U:
            self.take_back()
        elif a0.key() == Qt.Key.Key_Space or a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not self.over:
            self._try(self.at)
        else:
            super().keyPressEvent(a0)

    # ---- how it looks

    def _piece(self, paint: QPainter, piece: int, x: float, y: float, size: float) -> None:
        body, lines = self.SHAPES[abs(piece)]
        white = piece > 0
        paint.save()
        paint.translate(x, y)
        paint.scale(size / 100, size / 100)
        paint.setBrush(QColor("#f4f7ff" if white else "#12172b"))
        paint.setPen(QPen(QColor("#141a33" if white else "#c9d4ff"), 3.2 if white else 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        paint.drawPath(body)
        paint.setBrush(Qt.BrushStyle.NoBrush)
        paint.drawPath(lines)
        paint.restore()

    def draw(self, paint: QPainter, size: float) -> None:
        last = self.done[-1] if self.done else (0, 0, 0)
        targets = {m[1] for m in self.free if m[0] == self.pick} if self.pick else set()
        danger = self.game.kings[self.game.side] if self.game.check() else 0
        light, dark = between(look.colors[0], "#dfe7ff", 0.62), between(look.colors[1], "#1c2347", 0.55)
        for y in range(8):
            for x in range(8):
                spot, room = 21 + y * 10 + x, QRectF(x * size, y * size, size, size)
                paint.fillRect(room.adjusted(0, 0, 0.5, 0.5), dark if (x + y) % 2 else light)
                if spot in last[:2]:
                    paint.fillRect(room, QColor(255, 214, 64, 105))
                if spot == danger:
                    paint.fillRect(room, QColor(255, 40, 70, 170))
                if spot == self.pick:
                    paint.fillRect(room, QColor(60, 220, 140, 140))
                if spot == self.at:
                    paint.setBrush(Qt.BrushStyle.NoBrush)
                    paint.setPen(QPen(QColor(255, 255, 255, 170), size * 0.04))
                    paint.drawRect(room.adjusted(size * 0.03, size * 0.03, -size * 0.03, -size * 0.03))
                if y == 7 or x == 0:
                    ink = "#2a3566" if not (x + y) % 2 else "#d5dcff"
                    if x == 0:
                        self.words(paint, QRectF(1, room.y() + 1, size * 0.24, size * 0.26), str(8 - y), size * 0.17, ink)
                    if y == 7:
                        self.words(paint, QRectF(room.right() - size * 0.25, room.bottom() - size * 0.27, size * 0.24, size * 0.26), "abcdefgh"[x], size * 0.17, ink)
        for y in range(8):
            for x in range(8):
                spot = 21 + y * 10 + x
                piece = self.game.cells[spot]
                if piece and not (spot == self.pick and self.drag is not None):
                    self._piece(paint, piece, x * size, y * size, size)
                if spot in targets:
                    paint.setPen(QPen(QColor(10, 30, 60, 150), size * 0.015))
                    paint.setBrush(QColor(60, 220, 140, 225))
                    spread = 0.13 if not piece else 0.1
                    paint.drawEllipse(QPointF((x + (0.5 if not piece else 0.84)) * size, (y + (0.5 if not piece else 0.16)) * size), size * spread, size * spread)
        for place, text, _, on in self._buttons():
            room = QRectF(place.x() * size, place.y() * size, place.width() * size, place.height() * size)
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(look.gradient(room.left(), room.top(), room.right(), room.bottom()) if on else QColor(255, 255, 255, 22))
            paint.drawRoundedRect(room, size * 0.12, size * 0.12)
            self.words(paint, room, text, size * 0.26)
        # What was caught, the big ones first
        for side, top in ((-1, 3.2), (1, 5.2)):
            start = {1: 8, 2: 2, 3: 2, 4: 2, 5: 1}
            gone = [kind for kind in (5, 4, 3, 2, 1) for _ in range(start[kind] - self.game.cells.count(kind * side))]
            for i, kind in enumerate(gone[:16]):
                self._piece(paint, kind * side, (8.3 + (i % 6) * 0.43) * size, (top + i // 6 * 0.55) * size, size * 0.5)
        if self.drag is not None and self.pick:
            room, _ = self.board()
            self._piece(paint, self.game.cells[self.pick], self.drag.x() - room.x() - size * 0.55, self.drag.y() - room.y() - size * 0.6, size * 1.1)


class Pairs(Game):
    name, hint, low = "Pairs", "Find the two that are the same, in few tries", True
    wide, high = 6, 5
    SIGNS = "\ue706\ue708\ue734\ue767\ue774\ue787\ue790\ue7fc\ue713\ue722\ue823\ue8b7\ue720\ue756\ue94c"
    COLORS = ("#ffd84a", "#8f9bff", "#ff5aa8", "#39d5c4", "#4aa8ff", "#ff7a4a", "#c07aff", "#39d58a", "#a8b8d8", "#ff6a6a", "#5ad8ff", "#ffb454", "#e86aff", "#a8e04a", "#ffe9b0")

    def fresh(self) -> None:
        self.cards = [i // 2 for i in range(30)]
        random.shuffle(self.cards)
        self.found: set[int] = set()
        self.open: list[int] = []
        self.at, self.tries = 0, 0
        self.round = getattr(self, "round", 0) + 1
        self.setMouseTracking(True)

    def flip(self, index: int) -> None:
        if self.over:
            self.new()
            return
        if len(self.open) == 2:  # you don't have to wait until they turn back
            self.open = []
        if index in self.found or index in self.open:
            return
        self.open.append(index)
        if len(self.open) == 2:
            self.tries += 1
            if self.cards[self.open[0]] == self.cards[self.open[1]]:
                self.found |= set(self.open)
                self.open = []
                if len(self.found) == 30:
                    self.score = self.tries
                    self.end(True)
            else:
                pair, game = list(self.open), self.round
                QTimer.singleShot(1100, lambda: self._back(pair, game))
        self.told()
        self.update()

    def _back(self, pair: list[int], game: int) -> None:
        if self.open == pair and self.round == game:
            self.open = []
            self.update()

    def _index(self, a0: Any) -> int:
        room, size = self.board()
        x, y = int((a0.position().x() - room.x()) // size), int((a0.position().y() - room.y()) // size)
        return y * 6 + x if 0 <= x < 6 and 0 <= y < 5 else -1

    def mouseMoveEvent(self, a0: Any) -> None:
        if (index := self._index(a0)) >= 0 and index != self.at:
            self.at = index
            self.update()

    def mousePressEvent(self, a0: Any) -> None:
        self.setFocus()
        if (index := self._index(a0)) >= 0:
            self.flip(index)

    def keyPressEvent(self, a0: Any) -> None:
        way = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: -6, Qt.Key.Key_Down: 6}.get(a0.key())
        if way and not self.over:
            self.at = (self.at + way) % 30
            self.update()
        elif a0.key() == Qt.Key.Key_Space:
            self.flip(self.at)
        else:
            super().keyPressEvent(a0)

    def draw(self, paint: QPainter, size: float) -> None:
        for i, sign in enumerate(self.cards):
            x, y = i % 6, i // 6
            room = QRectF((x + 0.06) * size, (y + 0.06) * size, size * 0.88, size * 0.88)
            if i in self.found or i in self.open:
                paint.setPen(QPen(QColor(self.COLORS[sign]), 2 if i in self.open else 1))
                paint.setBrush(QColor(10, 16, 38, 235 if i in self.open else 90))
                paint.drawRoundedRect(room, size * 0.12, size * 0.12)
                paint.setOpacity(1.0 if i in self.open else 0.45)
                self.words(paint, room, self.SIGNS[sign], size * 0.46, self.COLORS[sign])
                paint.setOpacity(1.0)
            else:
                paint.setPen(QPen(QColor(255, 255, 255, 210 if i == self.at else 60), 1.4))
                paint.setBrush(look.gradient(room.left(), room.top(), room.right(), room.bottom(), 235 if i == self.at else 150))
                paint.drawRoundedRect(room, size * 0.12, size * 0.12)


class Word(Game):
    name, hint, low = "Word", "Guess it in six tries. Green is right, yellow is in the word but somewhere else", True
    wide, high = 10, 11
    KEYS = ("qwertyuiop", "asdfghjkl", "zxcvbnm")
    # Only words everybody knows. Any five letters may be tried
    ALL = "about above actor adult after again agree alarm album alert alien alive allow alone along angel anger angle angry apple apron arena argue armor arrow aside aware bacon badge baker basic basin beach beard beast begin below bench berry birth black blade blame blank blast blaze blend bless blind block blood bloom board boast bonus boost booth bound brain brake brand brave bread break brick bride brief bring broad broke brown brush build bunch burst cabin cable camel candy cargo carry catch cause chain chair chalk charm chart chase cheap check cheek cheer cheese chess chest chief child chill choir chose civil claim clash class clean clear clerk click cliff climb clock close cloth cloud clown coach coast color comet comic coral couch count court cover crack craft crane crash crazy cream creek crime crisp cross crowd crown cruel crumb crush crust curve cycle daily dairy daisy dance death delay depth diary dirty ditch dizzy donor doubt dough dozen draft drain drama dream dress dried drift drill drink drive drown eager eagle early earth eight elbow elder empty enemy enjoy enter entry equal error event every exact exist extra faint fairy faith false fancy fault favor feast fence ferry fever field fight final first flame flash fleet flesh float flock flood floor flour fluid flute focus force forge forty found frame fresh front frost fruit funny ghost giant glass globe glory glove goose grace grade grain grand grant grape graph grass great green greet grief grill group guard guess guest guide habit happy harsh heart heavy hobby honey honor horse hotel house human humor hurry ideal image index inner input ivory jeans jelly jewel joint juice judge knife knock label labor large laser laugh layer learn leave lemon level light limit linen liver local logic loose lucky lunch magic major maple march marry match maybe mayor medal melon mercy merge merry metal meter micro might minor mixer model money month moral motor mount mouse mouth movie music nerve never night noble noise north novel nurse ocean offer often olive onion opera orbit order organ other outer owner paint panel panic paper party patch pause peace peach pearl phone photo piano piece pilot pizza place plain plane plant plate poem point polar porch pound power press price pride prize proof proud pulse punch pupil puppy purse queen quick quiet quite radar radio raise ranch range rapid razor reach ready reply rider right river robin robot rocky roast rough round route royal rugby ruler rural salad sauce scale scare scarf scene scent scout screw sense seven shade shake shape share shark sharp sheep sheet shelf shell shine shirt shock shore short shout shown sight silly since skate skill skirt sleep slice slide slope small smart smell smile smoke snack snake solar solid solve sound south space spare spark speak speed spell spend spice spoon sport spray squad stage stair stamp stand start state steam steel steep stick still stone storm story stove straw strip study style sugar sunny super sweet swift swing sword table taste teach teeth thank theme thick thief thing think third three throw thumb tiger tight timer title toast today token tooth topic total touch tough tower toxic trace track trade trail train treat trend trial tribe trick truck trust truth tulip twice twist uncle under union until upper urban usual valid value video virus visit vital voice wagon waste watch water weigh whale wheat wheel where white whole width woman world worry worth wound write wrong yacht young youth zebra".split()

    def fresh(self) -> None:
        self.secret = random.choice([w for w in self.ALL if len(w) == 5])
        self.rows: list[str] = []
        self.typed = ""

    @staticmethod
    def judge(guess: str, secret: str) -> str:
        """g for the right place, y for another one, - for not in it. A letter that is in it once is only told once."""
        said = ["g" if a == b else "-" for a, b in zip(guess, secret)]
        left = [b for a, b in zip(guess, secret) if a != b]
        for i, letter in enumerate(guess):
            if said[i] == "-" and letter in left:
                said[i] = "y"
                left.remove(letter)
        return "".join(said)

    def press(self, letter: str) -> None:
        if self.over:
            return
        if letter == "back":
            self.typed = self.typed[:-1]
        elif letter == "enter":
            if len(self.typed) == 5:
                self.rows.append(self.typed)
                self.typed = ""
                if self.rows[-1] == self.secret or len(self.rows) == 6:
                    self.score = len(self.rows)
                    self.ending = f"The word was {self.secret.upper()}. "
                    self.end(self.rows[-1] == self.secret)
        elif len(self.typed) < 5:
            self.typed += letter
        self.told()
        self.update()

    def keyPressEvent(self, a0: Any) -> None:
        text = a0.text().lower()
        if not self.over and not a0.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            if a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                return self.press("enter")
            if a0.key() == Qt.Key.Key_Backspace:
                return self.press("back")
            if len(text) == 1 and "a" <= text <= "z":
                return self.press(text)
        super().keyPressEvent(a0)

    def _keys(self) -> list[tuple[QRectF, str]]:
        """Where each key is, in fields."""
        found = []
        for row, letters in enumerate(self.KEYS):
            x = (10 - len(letters)) / 2
            found += [(QRectF(x + i, 7.85 + row, 1, 1), letter) for i, letter in enumerate(letters)]
        return [*found, (QRectF(0, 9.85, 1.5, 1), "enter"), (QRectF(8.5, 9.85, 1.5, 1), "back")]

    def mousePressEvent(self, a0: Any) -> None:
        self.setFocus()
        if self.over:
            self.new()
            return
        room, size = self.board()
        spot = QPointF((a0.position().x() - room.x()) / size, (a0.position().y() - room.y()) / size)
        for place, letter in self._keys():
            if place.contains(spot):
                self.press(letter)

    def draw(self, paint: QPainter, size: float) -> None:
        shades = {"g": "#1f9d63", "y": "#c08a1a", "-": "#2a3350"}
        known: dict[str, str] = {}
        for guess in self.rows:
            for letter, said in zip(guess, self.judge(guess, self.secret)):
                if "-yg".index(said) >= "-yg".index(known.get(letter, "-")):
                    known[letter] = said
        for row in range(6):
            text = self.rows[row] if row < len(self.rows) else self.typed if row == len(self.rows) else ""
            said = self.judge(text, self.secret) if row < len(self.rows) else ""
            for i in range(5):
                room = QRectF((1.9 + i * 1.25) * size, (0.12 + row * 1.25) * size, 1.16 * size, 1.16 * size)
                paint.setPen(Qt.PenStyle.NoPen if said else QPen(QColor(255, 255, 255, 120 if i < len(text) else 44), 1.4))
                paint.setBrush(QColor(shades[said[i]]) if said else QColor(255, 255, 255, 10))
                paint.drawRoundedRect(room, size * 0.16, size * 0.16)
                if i < len(text):
                    self.words(paint, room, text[i].upper(), size * 0.66)
        for place, letter in self._keys():
            room = QRectF((place.x() + 0.05) * size, (place.y() + 0.05) * size, (place.width() - 0.1) * size, (place.height() - 0.1) * size)
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor(shades[known[letter]]) if letter in known and known[letter] != "-" else QColor(255, 255, 255, 12 if letter in known else 34))
            paint.drawRoundedRect(room, size * 0.14, size * 0.14)
            self.words(paint, room, {"enter": "Enter", "back": "Back"}.get(letter, letter.upper()), size * (0.36 if len(letter) > 1 else 0.44), "#6b7696" if known.get(letter) == "-" else "#ffffff")


class Rocks(Game):
    name, hint = "Rocks", "Left and right turn, up flies, Space shoots. Rocks break into smaller ones"
    wide, high, tick = 30, 21, 16
    SIZES = (0.55, 1.05, 1.9)
    HELD = {Qt.Key.Key_Left: "l", Qt.Key.Key_A: "l", Qt.Key.Key_Right: "r", Qt.Key.Key_D: "r", Qt.Key.Key_Up: "u", Qt.Key.Key_W: "u", Qt.Key.Key_Space: "s"}

    def fresh(self) -> None:
        self.x, self.y, self.vx, self.vy, self.turn = 15.0, 10.5, 0.0, 0.0, -math.pi / 2
        self.held: set[str] = set()
        self.shots: list[list[float]] = []
        self.dust: list[list[float]] = []
        self.rocks: list[list[Any]] = []
        self.gifts: list[list[Any]] = []
        self.lives, self.level, self.load, self.safe, self.triple, self.next = 3, 0, 0, 120, 0, 10_000
        self.stars = [(random.uniform(0, 30), random.uniform(0, 21), random.uniform(0.02, 0.07)) for _ in range(70)]
        self._wave()

    def _rock(self, size: int, x: float, y: float) -> None:
        way, fast = random.uniform(0, math.tau), random.uniform(0.6, 1.0) * (0.035 + self.level * 0.005) * (2.1 - size * 0.55)
        edge = [random.uniform(0.76, 1.1) for _ in range(11)]
        self.rocks.append([x, y, math.cos(way) * fast, math.sin(way) * fast, size, random.uniform(0, 6), random.uniform(-0.03, 0.03), edge])

    def _wave(self) -> None:
        self.level += 1
        for _ in range(min(10, 2 + self.level)):
            while True:  # never right on top of the ship
                x, y = random.uniform(0, self.wide), random.uniform(0, self.high)
                if math.hypot(*self._far(x, y, self.x, self.y)) > 6:
                    break
            self._rock(2, x, y)

    def _far(self, x: float, y: float, a: float, b: float) -> tuple[float, float]:
        """The shortest way between two spots, also over the edge."""
        return (x - a + self.wide / 2) % self.wide - self.wide / 2, (y - b + self.high / 2) % self.high - self.high / 2

    def _burst(self, x: float, y: float, many: int, color: float) -> None:
        for _ in range(many):
            way, fast = random.uniform(0, math.tau), random.uniform(0.02, 0.16)
            self.dust.append([x, y, math.cos(way) * fast, math.sin(way) * fast, random.randint(16, 42), color])

    def step(self) -> None:
        self.turn += (("r" in self.held) - ("l" in self.held)) * 0.075
        if "u" in self.held:
            self.vx += math.cos(self.turn) * 0.0062
            self.vy += math.sin(self.turn) * 0.0062
            self.dust.append([self.x - math.cos(self.turn) * 0.6, self.y - math.sin(self.turn) * 0.6, self.vx - math.cos(self.turn + random.uniform(-0.4, 0.4)) * 0.12, self.vy - math.sin(self.turn + random.uniform(-0.4, 0.4)) * 0.12, 14, 0.95])
        self.vx, self.vy = self.vx * 0.988, self.vy * 0.988
        self.x, self.y = (self.x + self.vx) % self.wide, (self.y + self.vy) % self.high
        self.load, self.safe, self.triple = max(0, self.load - 1), max(0, self.safe - 1), max(0, self.triple - 1)
        if "s" in self.held and not self.load:
            self.load = 11
            for aside in (-0.2, 0, 0.2) if self.triple else (0,):
                a, b = math.cos(self.turn + aside), math.sin(self.turn + aside)
                self.shots.append([self.x + a * 0.7, self.y + b * 0.7, self.vx + a * 0.33, self.vy + b * 0.33, 52])
        for one in (*self.shots, *self.dust):
            one[0], one[1], one[4] = (one[0] + one[2]) % self.wide, (one[1] + one[3]) % self.high, one[4] - 1
        self.dust = [d for d in self.dust if d[4] > 0][-300:]
        for rock in self.rocks:
            rock[0], rock[1], rock[5] = (rock[0] + rock[2]) % self.wide, (rock[1] + rock[3]) % self.high, rock[5] + rock[6]
        left = []
        for shot in self.shots:
            hit = next((r for r in self.rocks if math.hypot(*self._far(shot[0], shot[1], r[0], r[1])) < self.SIZES[r[4]]), None)
            if hit:
                self._break(hit)
            elif shot[4] > 0:
                left.append(shot)
        self.shots = left
        for gift in list(self.gifts):
            gift[3] -= 1
            if math.hypot(*self._far(self.x, self.y, gift[0], gift[1])) < 1.1:
                self.gifts.remove(gift)
                self.score += 100
                if gift[2] == "+1":
                    self.lives = min(6, self.lives + 1)
                else:
                    self.triple = 60 * 9
            elif gift[3] <= 0:
                self.gifts.remove(gift)
        if not self.safe and any(math.hypot(*self._far(self.x, self.y, r[0], r[1])) < self.SIZES[r[4]] + 0.32 for r in self.rocks):
            self._crash()
        if self.score >= self.next:
            self.lives, self.next = min(6, self.lives + 1), self.next + 10_000
        if not self.rocks and not self.over:
            self.safe = max(self.safe, 90)
            self._wave()

    def _break(self, rock: list[Any]) -> None:
        self.rocks.remove(rock)
        self.score += (100, 50, 20)[rock[4]]
        self._burst(rock[0], rock[1], 6 + rock[4] * 6, rock[4] / 2)
        if rock[4]:
            for _ in range(2):
                self._rock(rock[4] - 1, rock[0], rock[1])
        elif random.random() < 0.07:
            self.gifts.append([rock[0], rock[1], random.choice(("x3", "x3", "+1")), 60 * 9])

    def _crash(self) -> None:
        self._burst(self.x, self.y, 46, 0.1)
        self.lives -= 1
        self.x, self.y, self.vx, self.vy, self.turn, self.safe, self.triple = 15.0, 10.5, 0.0, 0.0, -math.pi / 2, 150, 0
        if self.lives <= 0:
            self.end()

    def keyPressEvent(self, a0: Any) -> None:
        if (way := self.HELD.get(a0.key())) and not self.over:  # held keys, not single steps
            self.go()
            self.held.add(way)
            self.told()
        else:
            super().keyPressEvent(a0)

    def keyReleaseEvent(self, a0: Any) -> None:
        if not a0.isAutoRepeat():
            self.held.discard(self.HELD.get(a0.key(), ""))

    def rest(self) -> None:
        self.held.clear()
        super().rest()

    def draw(self, paint: QPainter, size: float) -> None:
        paint.setClipRect(QRectF(0, 0, self.wide * size, self.high * size))
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(255, 255, 255, 90))
        for x, y, big in self.stars:
            paint.drawEllipse(QPointF(x * size, y * size), big * size, big * size)
        for x, y, _a, _b, left, share in self.dust:
            color = rainbow(share)
            color.setAlpha(min(255, left * 9))
            paint.setBrush(color)
            paint.drawEllipse(QPointF(x * size, y * size), size * 0.09, size * 0.09)
        for x, y, _a, _b, kind, turn, _c, edge in self.rocks:
            wide = self.SIZES[kind]
            spots = [(math.cos(turn + i * math.tau / 11) * wide * far, math.sin(turn + i * math.tau / 11) * wide * far) for i, far in enumerate(edge)]
            color = rainbow(1 - kind / 2)
            paint.setPen(QPen(color.lighter(125), max(1.2, size * 0.09)))
            color.setAlpha(75)
            paint.setBrush(color)
            for dx in (-self.wide, 0, self.wide):  # half over the edge shows on both sides
                for dy in (-self.high, 0, self.high):
                    if -2.2 < x + dx < self.wide + 2.2 and -2.2 < y + dy < self.high + 2.2:
                        paint.drawPolygon(QPolygonF([QPointF((x + dx + a) * size, (y + dy + b) * size) for a, b in spots]))
        paint.setPen(Qt.PenStyle.NoPen)
        for x, y, what, left in self.gifts:
            if left > 120 or left // 8 % 2:
                paint.setBrush(QColor(255, 255, 255, 235))
                paint.drawEllipse(QPointF(x * size, y * size), size * 0.62, size * 0.62)
                self.words(paint, QRectF((x - 1) * size, (y - 0.5) * size, 2 * size, size), what, size * 0.55, "#101630")
                paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor("#ffffff"))
        for x, y, *_ in self.shots:
            paint.drawEllipse(QPointF(x * size, y * size), size * 0.13, size * 0.13)
        if not self.over and not (self.safe and self.going and self.safe // 7 % 2):
            self._ship(paint, size, self.x, self.y, self.turn, 0.62)
        for i in range(self.lives):
            self._ship(paint, size, 0.9 + i * 0.95, 0.95, -math.pi / 2, 0.36)
        self.words(paint, QRectF((self.wide - 5.2) * size, 0.35 * size, 5 * size, 1.2 * size), f"Level {self.level}", size * 0.7, SOFT)

    def _ship(self, paint: QPainter, size: float, x: float, y: float, turn: float, wide: float) -> None:
        paint.setPen(QPen(QColor("#ffffff"), max(1.0, size * 0.07)))
        paint.setBrush(QColor(look.colors[0]))
        paint.drawPolygon(QPolygonF([QPointF((x + math.cos(turn + a) * wide * far) * size, (y + math.sin(turn + a) * wide * far) * size) for a, far in ((0, 1.2), (2.5, 1.0), (math.pi, 0.45), (-2.5, 1.0))]))


class Arcade(NebulaWindow):
    app_name, app_code = "Games", "\ue7fc"

    def __init__(self, rest: str = ""):
        super().__init__("Games", (920, 760), (720, 640))
        room = QVBoxLayout()
        room.setSpacing(8)
        side = QVBoxLayout()
        side.setSpacing(4)
        self.stack = QStackedWidget()
        from nebula_apps.arcade_more import Checkers, Tower

        self.kinds: tuple[Any, ...] = (Blocks, Bricks, Snake, Twenty, Mines, Sudoku, Four, Reversi, Chess, Checkers, Cards, Pairs, Word, Typing, Rocks, Tower)
        self.made: dict[int, Game] = {}  # a game is only set up when somebody plays it
        self.picks = []
        for i, kind in enumerate(self.kinds):
            self.picks.append(button(kind.name, lambda i=i: self.play(i), "nav"))
            side.addWidget(self.picks[-1])
        side.addStretch(1)
        side.addWidget(button("New game", lambda: self.game().new(), "main", "Enter, when a game is over"))
        room.addWidget(self.stack, 1)
        foot = QHBoxLayout()
        self.said, self.best = label("", "big"), label("", "dim")
        foot.addWidget(self.said)
        foot.addStretch(1)
        foot.addWidget(self.best)
        room.addLayout(foot)
        both = QHBoxLayout()
        both.setContentsMargins(12, 2, 14, 12)
        both.setSpacing(14)
        both.addLayout(side)
        both.addLayout(room, 1)
        self.body.addLayout(both, 1)
        self.go(rest or "blocks")

    def game(self) -> Game:
        game: Any = self.stack.currentWidget()
        return game

    def go(self, name: str) -> None:
        self.play(next((i for i, g in enumerate(self.kinds) if g.name.lower() == name.lower()), 0))

    def play(self, index: int) -> None:
        if self.made:
            self.game().rest()
        if index not in self.made:
            self.made[index] = self.kinds[index](self._told)
            self.stack.addWidget(self.made[index])
        self.stack.setCurrentWidget(self.made[index])
        for i, one in enumerate(self.picks):
            mark(one, i == index)
        self._told()
        QTimer.singleShot(0, self.game().setFocus)

    def _told(self) -> None:
        if not hasattr(self, "best") or not self.made:
            return
        game, best = self.game(), scores()
        if isinstance(game, Mines):
            self.said.setText(f"{game.score} seconds" if game.won else f"{max(0, game.many - len(game.flags))} left")
        elif isinstance(game, Sudoku):
            self.said.setText(f"{game.score} seconds" if game.won else "Notes are on" if game.notes else f"{sum(row.count(0) for row in game.now)} to go")
        elif isinstance(game, Four):
            self.said.setText("One moment..." if game.thinking else f"{Four.wins} wins in a row" if Four.wins != 1 else "One win")
        elif isinstance(game, Reversi):
            self.said.setText("One moment..." if game.thinking and not game.said else game.said or f"You {sum(v == 1 for v in game.cells.values())}, red {sum(v == 2 for v in game.cells.values())}")
        elif isinstance(game, Chess):
            self.said.setText("" if game.over else "One moment..." if game.thinking else "Check!" if game.game.check() else "Black's turn" if game.game.side == -1 else "Your turn" if game.level else "White's turn")
        elif game.name == "Checkers":
            self.said.setText(game.said)
        elif isinstance(game, Pairs):
            self.said.setText(f"{game.tries} tries,  {len(game.found) // 2} of 15 pairs")
        elif isinstance(game, Word):
            self.said.setText((f"Got it in {game.score}" if game.won else "Not this time") if game.over else f"Try {len(game.rows) + 1} of 6")
        elif isinstance(game, Cards):
            self.said.setText(f"{game.score} seconds" if game.won else f"{sum(len(p) for p in game.piles[2:6])} of 52 home")
        elif isinstance(game, Typing):
            self.said.setText(f"{game.score} words a minute" + (f", {game.bad} wrong" if game.bad else ""))
        else:
            self.said.setText(f"{game.score}")
        self.best.setToolTip(game.hint)
        self.best.setText((f"Best: {best[game.name]}{' moves' if isinstance(game, Chess) else ' tries' if isinstance(game, (Pairs, Word)) else ' s' if game.low else ''}      " if game.name in best else "") + game.hint)
