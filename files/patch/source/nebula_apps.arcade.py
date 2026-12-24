"""Four small games in your colors: Blocks, Snake, 2048 and Mines."""

import random
import time
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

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
            self.words(paint, QRectF(room.x(), room.center().y() - high * 1.5, room.width(), high * 1.5), ("You won" if self.won else "Game over") if self.over else self.name if not self.score else "Pause", high, display=True)
            self.words(paint, QRectF(room.x() + 14, room.center().y() + 6, room.width() - 28, 70), "Press Enter to play again" if self.over else self.hint, 14, SOFT)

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


class Arcade(NebulaWindow):
    app_name, app_code = "Games", "\ue7fc"

    def __init__(self, rest: str = ""):
        super().__init__("Games", (760, 720), (520, 520))
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 14, 12)
        room.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.stack = QStackedWidget()
        self.games: list[Game] = [kind(self._told) for kind in (Blocks, Snake, Twenty, Mines)]
        self.picks = []
        for i, game in enumerate(self.games):
            self.stack.addWidget(game)
            self.picks.append(button(game.name, lambda i=i: self.play(i), "nav"))
            top.addWidget(self.picks[-1])
        top.addStretch(1)
        top.addWidget(button("New game", lambda: self.game().new(), "main", "Enter, when a game is over"))
        room.addLayout(top)
        room.addWidget(self.stack, 1)
        foot = QHBoxLayout()
        self.said, self.best = label("", "big"), label("", "dim")
        foot.addWidget(self.said)
        foot.addStretch(1)
        foot.addWidget(self.best)
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self.go(rest or "blocks")

    def game(self) -> Game:
        return self.games[max(0, self.stack.currentIndex())]

    def go(self, name: str) -> None:
        self.play(next((i for i, g in enumerate(self.games) if g.name.lower() == name.lower()), 0))

    def play(self, index: int) -> None:
        self.game().rest()
        self.stack.setCurrentIndex(index)
        for i, one in enumerate(self.picks):
            mark(one, i == index)
        self._told()
        QTimer.singleShot(0, self.game().setFocus)

    def _told(self) -> None:
        if not hasattr(self, "best") or len(self.games) < 4:
            return
        game, best = self.game(), scores()
        if isinstance(game, Mines):
            self.said.setText(f"{game.score} seconds" if game.won else f"{max(0, game.many - len(game.flags))} left")
        else:
            self.said.setText(f"{game.score}")
        self.best.setText((f"Best: {best[game.name]}{' s' if game.low else ''}      " if game.name in best else "") + game.hint)
