"""The rules of chess, and somebody to play against. The window for it is in arcade.py."""

import random
import time

# The board is a list of 120 fields, 10 in a row. The real ones are 21 to 98, and the edge around them stops every piece.
# White pieces are 1 to 6, black ones -1 to -6: pawn, knight, bishop, rook, queen, king.
EDGE = 99
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -"
SIGNS = " pnbrqk"
JUMPS = {2: (-21, -19, -12, -8, 8, 12, 19, 21), 3: (-11, -9, 9, 11), 4: (-10, -1, 1, 10), 5: (-11, -10, -9, -1, 1, 9, 10, 11), 6: (-11, -10, -9, -1, 1, 9, 10, 11)}
WORTH = (0, 100, 320, 330, 500, 900, 0)
MATE = 100_000
Move = tuple[int, int, int]  # from, to, and what a pawn becomes

# Where a white piece stands well, seen from white, in hundredths of a pawn
_GOOD = {
    1: "0 0 0 0 0 0 0 0 50 50 50 50 50 50 50 50 10 10 20 30 30 20 10 10 5 5 10 25 25 10 5 5 0 0 0 20 20 0 0 0 5 -5 -10 0 0 -10 -5 5 5 10 10 -20 -20 10 10 5 0 0 0 0 0 0 0 0",
    2: "-50 -40 -30 -30 -30 -30 -40 -50 -40 -20 0 0 0 0 -20 -40 -30 0 10 15 15 10 0 -30 -30 5 15 20 20 15 5 -30 -30 0 15 20 20 15 0 -30 -30 5 10 15 15 10 5 -30 -40 -20 0 5 5 0 -20 -40 -50 -40 -30 -30 -30 -30 -40 -50",
    3: "-20 -10 -10 -10 -10 -10 -10 -20 -10 0 0 0 0 0 0 -10 -10 0 5 10 10 5 0 -10 -10 5 5 10 10 5 5 -10 -10 0 10 10 10 10 0 -10 -10 10 10 10 10 10 10 -10 -10 5 0 0 0 0 5 -10 -20 -10 -10 -10 -10 -10 -10 -20",
    4: "0 0 0 0 0 0 0 0 5 10 10 10 10 10 10 5 -5 0 0 0 0 0 0 -5 -5 0 0 0 0 0 0 -5 -5 0 0 0 0 0 0 -5 -5 0 0 0 0 0 0 -5 -5 0 0 0 0 0 0 -5 0 0 0 5 5 0 0 0",
    5: "-20 -10 -10 -5 -5 -10 -10 -20 -10 0 0 0 0 0 0 -10 -10 0 5 5 5 5 0 -10 -5 0 5 5 5 5 0 -5 0 0 5 5 5 5 0 -5 -10 5 5 5 5 5 0 -10 -10 0 5 0 0 0 0 -10 -20 -10 -10 -5 -5 -10 -10 -20",
    6: "-30 -40 -40 -50 -50 -40 -40 -30 -30 -40 -40 -50 -50 -40 -40 -30 -30 -40 -40 -50 -50 -40 -40 -30 -30 -40 -40 -50 -50 -40 -40 -30 -20 -30 -30 -40 -40 -30 -30 -20 -10 -20 -20 -20 -20 -20 -20 -10 20 20 0 0 0 0 20 20 20 30 10 0 0 10 30 20",
}
# With few pieces left, the king belongs in the middle
_LATE = "-50 -40 -30 -20 -20 -30 -40 -50 -30 -20 -10 0 0 -10 -20 -30 -30 -10 20 30 30 20 -10 -30 -30 -10 30 40 40 30 -10 -30 -30 -10 30 40 40 30 -10 -30 -30 -10 20 30 30 20 -10 -30 -30 -30 0 0 0 0 -30 -30 -50 -30 -30 -30 -30 -30 -30 -50"


def _table(text: str, plus: int) -> list[int]:
    numbers = [int(n) + plus for n in text.split()]
    table = [0] * 120
    for y in range(8):
        for x in range(8):
            table[21 + y * 10 + x] = numbers[y * 8 + x]
    return table


def _turned(table: list[int]) -> list[int]:
    """The same for black, who sees the board from the other side."""
    made = [0] * 120
    for y in range(8):
        for x in range(8):
            made[21 + y * 10 + x] = -table[21 + (7 - y) * 10 + x]
    return made


_WHITE = {kind: _table(text, WORTH[kind]) for kind, text in _GOOD.items()}
PLACE = {**_WHITE, **{-kind: _turned(table) for kind, table in _WHITE.items()}}
_KING = _table(_LATE, 0)
LATE = {6: [a - b for a, b in zip(_KING, _WHITE[6])], -6: [a - b for a, b in zip(_turned(_KING), PLACE[-6])]}


def name(spot: int) -> str:
    return "abcdefgh"[spot % 10 - 1] + str(10 - spot // 10)


def spot_of(text: str) -> int:
    return 21 + "abcdefgh".index(text[0]) + (8 - int(text[1])) * 10


class Board:
    def __init__(self, text: str = START):
        rows, side, rights, passing = text.split()[:4]
        self.cells = [EDGE] * 120
        for y, row in enumerate(rows.split("/")):
            x = 0
            for sign in row:
                for _ in range(int(sign) if sign.isdigit() else 1):
                    self.cells[21 + y * 10 + x] = 0 if sign.isdigit() else SIGNS.index(sign.lower()) * (1 if sign.isupper() else -1)
                    x += 1
        self.side = 1 if side == "w" else -1
        self.rights = "".join(r for r in "KQkq" if r in rights)
        self.passing = spot_of(passing) if passing != "-" else 0  # the field a pawn just jumped over
        self.kings = {1: self.cells.index(6), -1: self.cells.index(-6)}
        self.points = sum(PLACE[p][s] for s, p in enumerate(self.cells) if p and p != EDGE)
        self.heavy = sum(WORTH[abs(p)] for p in self.cells if p != EDGE and abs(p) > 1)
        self.quiet = 0  # half moves without a pawn or a catch
        self.past: list[tuple[int, ...]] = []

    def copy(self) -> "Board":
        made = Board.__new__(Board)
        made.__dict__ = {**self.__dict__, "cells": self.cells[:], "kings": dict(self.kings), "past": self.past[:]}
        return made

    def key(self) -> tuple[object, ...]:
        return (*self.cells, self.side, self.rights, self.passing)

    def hit(self, spot: int, by: int) -> bool:
        """Can that side catch what is on this field?"""
        cells = self.cells
        if cells[spot + 9 * by] == by or cells[spot + 11 * by] == by:
            return True
        for jump in JUMPS[2]:
            if cells[spot + jump] == 2 * by:
                return True
        for ways, one in ((JUMPS[3], 3), (JUMPS[4], 4)):
            for way in ways:
                to = spot + way
                if cells[to] == 6 * by:
                    return True
                while not cells[to]:
                    to += way
                if (piece := cells[to]) != EDGE and (piece == one * by or piece == 5 * by):
                    return True
        return False

    def loose(self, only_catches: bool = False) -> list[Move]:
        """Every move a piece could make, also those that leave the own king in danger."""
        cells, side = self.cells, self.side
        found: list[Move] = []
        for spot in range(21, 99):
            piece = cells[spot] * side
            if piece <= 0 or cells[spot] == EDGE:
                continue
            if piece == 1:
                step, last = -10 * side, 2 if side == 1 else 9
                to = spot + step
                kinds = (5, 2, 4, 3) if to // 10 == last else (0,)
                if not cells[to] and (not only_catches or kinds[0]):
                    found += [(spot, to, kind) for kind in kinds]
                    if not only_catches and spot // 10 == (8 if side == 1 else 3) and not cells[to + step]:
                        found.append((spot, to + step, 0))
                for to in (spot + step - 1, spot + step + 1):
                    if cells[to] != EDGE and cells[to] * side < 0 or to == self.passing and self.passing:
                        found += [(spot, to, kind) for kind in kinds]
            elif piece == 2 or piece == 6:
                for way in JUMPS[piece]:
                    there = cells[spot + way]
                    if there != EDGE and (there * side < 0 or not there and not only_catches):
                        found.append((spot, spot + way, 0))
            else:
                for way in JUMPS[piece]:
                    to = spot + way
                    while not cells[to]:
                        if not only_catches:
                            found.append((spot, to, 0))
                        to += way
                    if cells[to] != EDGE and cells[to] * side < 0:
                        found.append((spot, to, 0))
        if not only_catches and self.rights:
            home = 95 if side == 1 else 25
            short, long = ("K", "Q") if side == 1 else ("k", "q")
            if short in self.rights and not cells[home + 1] and not cells[home + 2] and not any(self.hit(home + i, -side) for i in (0, 1, 2)):
                found.append((home, home + 2, 0))
            if long in self.rights and not cells[home - 1] and not cells[home - 2] and not cells[home - 3] and not any(self.hit(home - i, -side) for i in (0, 1, 2)):
                found.append((home, home - 2, 0))
        return found

    def _lay(self, spot: int, piece: int) -> None:
        old = self.cells[spot]
        if old:
            self.points -= PLACE[old][spot]
            self.heavy -= WORTH[abs(old)] if abs(old) > 1 else 0
        if piece:
            self.points += PLACE[piece][spot]
            self.heavy += WORTH[abs(piece)] if abs(piece) > 1 else 0
        self.cells[spot] = piece

    def go(self, move: Move) -> tuple[object, ...]:
        """Makes the move. What it gives back is for back()."""
        spot, to, kind = move
        cells, side = self.cells, self.side
        piece, caught = cells[spot], cells[to]
        before = (piece, caught, self.rights, self.passing, self.points, self.heavy, self.quiet)
        self.quiet = 0 if caught or abs(piece) == 1 else self.quiet + 1
        self._lay(spot, 0)
        self._lay(to, kind * side if kind else piece)
        if abs(piece) == 1 and to == self.passing and self.passing:
            self._lay(to + 10 * side, 0)
        self.passing = (spot + to) // 2 if abs(piece) == 1 and abs(spot - to) == 20 else 0
        if abs(piece) == 6:
            self.kings[side] = to
            if to - spot == 2:
                self._lay(spot + 3, 0)
                self._lay(spot + 1, 4 * side)
            elif spot - to == 2:
                self._lay(spot - 4, 0)
                self._lay(spot - 1, 4 * side)
        if self.rights:
            for corner, gone in ((95, "KQ"), (98, "K"), (91, "Q"), (25, "kq"), (28, "k"), (21, "q")):
                if spot == corner or to == corner:
                    self.rights = "".join(r for r in self.rights if r not in gone)
        self.side = -side
        return before

    def back(self, move: Move, before: tuple[object, ...]) -> None:
        spot, to, _ = move
        self.side = side = -self.side
        piece, caught, self.rights, self.passing, self.points, self.heavy, self.quiet = before  # type: ignore[assignment]
        cells = self.cells
        cells[spot], cells[to] = piece, caught  # type: ignore[call-overload]
        if piece == side and to == self.passing and self.passing:
            cells[to + 10 * side] = -side
        if piece == 6 * side:
            self.kings[side] = spot
            if to - spot == 2:
                cells[spot + 3], cells[spot + 1] = 4 * side, 0
            elif spot - to == 2:
                cells[spot - 4], cells[spot - 1] = 4 * side, 0

    def moves(self) -> list[Move]:
        found = []
        for move in self.loose():
            before = self.go(move)
            if not self.hit(self.kings[-self.side], self.side):
                found.append(move)
            self.back(move, before)
        return found

    def check(self) -> bool:
        return self.hit(self.kings[self.side], -self.side)

    def play(self, move: Move) -> None:
        """A real move, that counts for "three times the same"."""
        self.past.append(hash(self.key()))  # type: ignore[arg-type]
        self.go(move)

    def over(self) -> str:
        """Why the game ends here, or nothing."""
        if not self.moves():
            return "Checkmate" if self.check() else "A draw, because there is no move left"
        left = [abs(p) for p in self.cells if p and p != EDGE and abs(p) != 6]
        if not left or left in ([2], [3]):
            return "A draw, because nobody can win with these pieces"
        if self.quiet >= 100:
            return "A draw, after 50 moves without catching anything"
        if self.past.count(hash(self.key())) >= 2:  # type: ignore[arg-type]
            return "A draw, because this was on the board three times"
        return ""


class _Late(Exception):
    pass


class Player:
    """Looks some moves ahead. It can be told to stop, because it runs behind the window."""

    def __init__(self, level: int):
        self.level, self.halt = level, False
        self.known: dict[object, tuple[int, int, int, Move | None]] = {}
        self.end = 0.0
        self.count = 0

    @staticmethod
    def _points(board: Board) -> int:
        points = board.points
        if board.heavy < 2600:
            points += LATE[6][board.kings[1]] + LATE[-6][board.kings[-1]]
            if abs(points) > 250:  # who is ahead drives the other king to the edge, and comes closer
                weak, strong = board.kings[-1 if points > 0 else 1], board.kings[1 if points > 0 else -1]
                y, x = weak // 10 - 2, weak % 10 - 1
                far = abs(weak // 10 - strong // 10) + abs(weak % 10 - strong % 10)
                points += (1 if points > 0 else -1) * (round(12 * max(abs(x - 3.5), abs(y - 3.5))) + 4 * (14 - far))
        return points * board.side

    def _order(self, board: Board, moves: list[Move], first: Move | None) -> list[Move]:
        cells = board.cells
        return sorted(moves, key=lambda m: -(1_000_000 if m == first else (10 * WORTH[abs(cells[m[1]])] - abs(cells[m[0]]) + 5000 if cells[m[1]] else 0) + WORTH[m[2]] + (PLACE[cells[m[0]]][m[1]] - PLACE[cells[m[0]]][m[0]]) * board.side))

    def _calm(self, board: Board, low: int, high: int) -> int:
        """Goes on with catches until nothing hangs any more."""
        self.count += 1
        if not self.count & 255 and (self.halt or time.monotonic() > self.end):
            raise _Late
        points = self._points(board)
        if points >= high:
            return points
        low = max(low, points)
        for move in self._order(board, board.loose(True), None):
            if not move[2] and points + WORTH[abs(board.cells[move[1]])] + 200 < low:
                continue
            before = board.go(move)
            if board.hit(board.kings[-board.side], board.side):
                board.back(move, before)
                continue
            try:
                worth = -self._calm(board, -high, -low)
            finally:
                board.back(move, before)
            if worth >= high:
                return worth
            low = max(low, worth)
        return low

    def _think(self, board: Board, deep: int, low: int, high: int, far: int) -> int:
        check = board.check()
        if check:
            deep += 1  # never stop in the middle of a check
        if deep <= 0:
            return self._calm(board, low, high)
        self.count += 1
        if not self.count & 255 and (self.halt or time.monotonic() > self.end):
            raise _Late
        if board.quiet >= 100:
            return 0
        key = hash(board.key())
        if far and key in board.past:
            return 0
        first, start = None, low
        if old := self.known.get(key):
            first = old[3]
            if old[0] >= deep and abs(old[1]) < MATE - 500 and far:
                if old[2] == 0 or old[2] == 1 and old[1] >= high or old[2] == -1 and old[1] <= low:
                    return old[1]
        best, choice = -MATE * 2, None
        for move in self._order(board, board.loose(), first):
            before = board.go(move)
            if board.hit(board.kings[-board.side], board.side):
                board.back(move, before)
                continue
            board.past.append(key)  # type: ignore[arg-type]
            try:
                worth = -self._think(board, deep - 1, -high, -low, far + 1)
            finally:
                board.past.pop()
                board.back(move, before)
            if worth > best:
                best, choice = worth, move
            low = max(low, worth)
            if low >= high:
                break
        if choice is None:
            return -MATE + far if check else 0
        if len(self.known) < 400_000:
            self.known[key] = (deep, best, 1 if best >= high else -1 if best <= start else 0, choice)
        return best

    def answer(self, board: Board) -> Move | None:
        """1 plays like somebody who learns it, 2 like most people, 3 takes a few seconds and makes few mistakes."""
        board = board.copy()
        moves = board.moves()
        if not moves:
            return None
        if self.level == 1 and random.random() < 0.22:
            return random.choice(moves)
        self.end = time.monotonic() + {1: 1.0, 2: 1.5, 3: 4.0}[self.level]
        most = {1: 1, 2: 2, 3: 30}[self.level]
        best = random.choice(moves)
        for deep in range(1, most + 1):
            rows = []
            low = -MATE * 2
            try:
                for move in self._order(board, moves, best):
                    key = hash(board.key())
                    before = board.go(move)
                    board.past.append(key)  # type: ignore[arg-type]
                    # A little chance, so that no two games are the same
                    wide = {1: 60, 2: 18, 3: 0 if len(board.past) > 8 else 8}[self.level]
                    try:
                        worth = -self._think(board, deep - 1, -MATE * 2, -low + wide, 1)
                    finally:
                        board.past.pop()
                        board.back(move, before)
                    rows.append((worth + (random.randrange(wide + 1) if abs(worth) < MATE - 500 else 0), len(rows), move))
                    low = max(low, worth)
            except _Late:
                if rows and max(rows)[2] != best and len(rows) > 1:
                    best = max(rows, key=lambda r: (r[0], -r[1]))[2]
                break
            best = max(rows, key=lambda r: (r[0], -r[1]))[2]
            if low > MATE - 500:
                break
        return best
