"""QR codes: a link or some text as a picture your phone can read. Made here, nothing goes to the internet."""

import os
import time
from typing import Any

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import button, label, paint_back, style

# Of level M, by size of the code: how many bytes repair each block, and how many blocks there are
REPAIR = (10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28)
BLOCKS = (1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21)
BIGGEST = 20  # bigger ones have such small squares that phones struggle


def _room(version: int) -> int:
    """How many bytes fit in the picture, the repair bytes too."""
    bits = (16 * version + 128) * version + 64
    if version >= 2:
        n = version // 7 + 2
        bits -= (25 * n - 10) * n - 55
        if version >= 7:
            bits -= 36
    return bits // 8


def _times(x: int, y: int) -> int:
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _repair(data: list[int], many: int) -> list[int]:
    divisor = [0] * (many - 1) + [1]
    root = 1
    for _ in range(many):
        for j in range(many):
            divisor[j] = _times(divisor[j], root)
            if j + 1 < many:
                divisor[j] ^= divisor[j + 1]
        root = _times(root, 2)
    rest = [0] * many
    for byte in data:
        factor = byte ^ rest.pop(0)
        rest.append(0)
        for i, one in enumerate(divisor):
            rest[i] ^= _times(one, factor)
    return rest


def _bytes(text: bytes) -> tuple[int, list[int]]:
    """The size it needs, and everything that goes in it. The size is 0 when it is too long."""
    for version in range(1, BIGGEST + 1):
        many, blocks = REPAIR[version - 1], BLOCKS[version - 1]
        space = _room(version) - many * blocks
        count = 8 if version < 10 else 16
        if 4 + count + 8 * len(text) <= space * 8:
            break
    else:
        return 0, []
    bits = f"0100{len(text):0{count}b}" + "".join(f"{b:08b}" for b in text)
    bits += "0" * min(4, space * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    data = [int(bits[i : i + 8], 2) for i in range(0, len(bits), 8)]
    data += [0xEC, 0x11] * ((space - len(data)) // 2 + 1)
    data = data[:space]
    short = blocks - _room(version) % blocks
    length = _room(version) // blocks - many
    parts, at = [], 0
    for i in range(blocks):
        size = length + (i >= short)
        parts.append((data[at : at + size], _repair(data[at : at + size], many)))
        at += size
    mixed = [d[i] for i in range(length + 1) for d, _ in parts if i < len(d)]
    mixed += [r[i] for i in range(many) for _, r in parts]
    return version, mixed


MASKS = (
    lambda x, y: (x + y) % 2,
    lambda x, y: y % 2,
    lambda x, y: x % 3,
    lambda x, y: (x + y) % 3,
    lambda x, y: (x // 3 + y // 2) % 2,
    lambda x, y: x * y % 2 + x * y % 3,
    lambda x, y: (x * y % 2 + x * y % 3) % 2,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2,
)


def make(text: str) -> list[list[bool]]:
    """Rows of dark and light. Nothing when the text is too long."""
    version, data = _bytes(text.encode("utf-8"))
    if not version:
        return []
    size = version * 4 + 17
    dark = [[False] * size for _ in range(size)]
    fixed = [[False] * size for _ in range(size)]

    def put(x: int, y: int, on: bool) -> None:
        if 0 <= x < size and 0 <= y < size:
            dark[y][x], fixed[y][x] = on, True

    for i in range(size):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dx in range(-4, 5):
            for dy in range(-4, 5):
                put(cx + dx, cy + dy, max(abs(dx), abs(dy)) not in (2, 4))
    if version >= 2:
        n = version // 7 + 2
        step = (version * 4 + n * 2 + 1) // (n * 2 - 2) * 2
        spots = sorted([6, *(size - 7 - i * step for i in range(n - 1))])
        for i, x in enumerate(spots):
            for j, y in enumerate(spots):
                if (i, j) not in ((0, 0), (0, n - 1), (n - 1, 0)):
                    for dx in range(-2, 3):
                        for dy in range(-2, 3):
                            put(x + dx, y + dy, max(abs(dx), abs(dy)) != 1)

    def facts(mask: int) -> None:
        value = mask  # level M is 0
        rest = value
        for _ in range(10):
            rest = (rest << 1) ^ ((rest >> 9) * 0x537)
        bits = (value << 10 | rest) ^ 0x5412
        for i in range(6):
            put(8, i, bool(bits >> i & 1))
        put(8, 7, bool(bits >> 6 & 1))
        put(8, 8, bool(bits >> 7 & 1))
        put(7, 8, bool(bits >> 8 & 1))
        for i in range(9, 15):
            put(14 - i, 8, bool(bits >> i & 1))
        for i in range(8):
            put(size - 1 - i, 8, bool(bits >> i & 1))
        for i in range(8, 15):
            put(8, size - 15 + i, bool(bits >> i & 1))
        put(8, size - 8, True)

    facts(0)
    if version >= 7:
        rest = version
        for _ in range(12):
            rest = (rest << 1) ^ ((rest >> 11) * 0x1F25)
        bits = version << 12 | rest
        for i in range(18):
            a, b = size - 11 + i % 3, i // 3
            put(a, b, bool(bits >> i & 1))
            put(b, a, bool(bits >> i & 1))
    at = 0
    for right in range(size - 1, 0, -2):
        right -= right <= 6
        for down in range(size):
            for x in (right, right - 1):
                y = size - 1 - down if (right + 1) & 2 == 0 else down
                if not fixed[y][x] and at < len(data) * 8:
                    dark[y][x] = bool(data[at >> 3] >> (7 - (at & 7)) & 1)
                    at += 1

    def turn(mask: int) -> None:
        for y in range(size):
            for x in range(size):
                if not fixed[y][x] and MASKS[mask](x, y) == 0:
                    dark[y][x] = not dark[y][x]

    best, least = 0, 0
    for mask in range(8):
        turn(mask)
        facts(mask)
        points = _ugly(dark)
        if not mask or points < least:
            best, least = mask, points
        turn(mask)
    turn(best)
    facts(best)
    return dark


def _ugly(dark: list[list[bool]]) -> int:
    """How hard this one is to read: long runs, blocks, and things that look like a corner."""
    size, points = len(dark), 0
    for rows in (dark, [list(column) for column in zip(*dark)]):
        for row in rows:
            line = "".join("1" if d else "0" for d in row)
            run, before = 0, ""
            for sign in line + "x":
                if sign == before:
                    run += 1
                    continue
                points += run - 2 if run >= 5 else 0
                run, before = 1, sign
            points += 40 * sum(line.startswith(form, i) for form in ("10111010000", "00001011101") for i in range(size - 10))
    points += 3 * sum(dark[y][x] == dark[y][x + 1] == dark[y + 1][x] == dark[y + 1][x + 1] for y in range(size - 1) for x in range(size - 1))
    share = sum(map(sum, dark)) * 100 / size / size
    return points + 10 * int(abs(share - 50) / 5)


def picture(dark: list[list[bool]], dot: int = 10) -> QImage:
    side = (len(dark) + 8) * dot
    image = QImage(side, side, QImage.Format.Format_RGB32)
    image.fill(QColor("#ffffff"))
    paint = QPainter(image)
    for y, row in enumerate(dark):
        for x, on in enumerate(row):
            if on:
                paint.fillRect((x + 4) * dot, (y + 4) * dot, dot, dot, QColor("#000000"))
    paint.end()
    return image


class Card(QWidget):
    """The code in a small window. Esc or a click next to it closes it."""

    now: "Card | None" = None

    def __init__(self, text: str):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("QR code")
        self.setStyleSheet(style())
        self.text = text
        self.code = make(text)
        self.image = picture(self.code) if self.code else QImage()
        whole = QVBoxLayout(self)
        whole.setContentsMargins(18, 14, 18, 16)
        whole.setSpacing(10)
        top = QHBoxLayout()
        top.addWidget(label("Scan it with your phone", "title"), 1)
        top.addWidget(button("\ue8bb", self.close, "tool", "Close"))
        whole.addLayout(top)
        self.view = View(self.image)
        whole.addWidget(self.view)
        short = text if len(text) <= 110 else text[:107] + "..."
        words = label(short, "dim", True)
        words.setFixedWidth(300)
        whole.addWidget(words)
        row = QHBoxLayout()
        row.addWidget(button("Copy the picture", self.copy, "main"))
        row.addWidget(button("Save it", self.save))
        row.addStretch(1)
        whole.addLayout(row)
        self.used = False

    def copy(self) -> None:
        if board := QApplication.clipboard():
            board.setImage(self.image)
        self.close()

    def save(self) -> None:
        folder = win.known_folder("Pictures")
        path = os.path.join(folder, time.strftime("QR code %Y-%m-%d %H%M%S.png"))
        from nebula_apps import hub

        hub.card.emit("Saved in Pictures", os.path.basename(path)) if self.image.save(path) else hub.card.emit("It could not be saved", folder)
        self.close()

    def come(self) -> None:
        if Card.now:
            Card.now.close()
        Card.now = self
        self.adjustSize()
        if screen := QApplication.primaryScreen():
            room = screen.availableGeometry()
            self.move(room.x() + (room.width() - self.width()) // 2, room.y() + (room.height() - self.height()) // 2)
        self.show()
        self.raise_()
        self.activateWindow()
        win.to_front(int(self.winId()))

    def closeEvent(self, a0: Any) -> None:
        if Card.now is self:
            Card.now = None
        super().closeEvent(a0)

    def changeEvent(self, a0: Any) -> None:
        super().changeEvent(a0)
        if a0.type() == a0.Type.ActivationChange:
            if self.isActiveWindow():
                self.used = True
            elif self.used:
                self.close()

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Escape:
            self.close()

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, 0.97, 12)


class View(QWidget):
    def __init__(self, image: QImage):
        super().__init__()
        self.image = image
        self.setFixedSize(300, 300)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor("#ffffff"))
        paint.drawRoundedRect(QRectF(self.rect()), 10, 10)
        # Whole pixels for each square, so that every phone can read it
        dots = self.image.width() // 10
        if dots:
            ratio = self.devicePixelRatioF()
            side = max(1, int(300 * ratio / dots)) * dots / ratio
            edge = (300 - side) / 2
            paint.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            paint.drawImage(QRectF(edge, edge, side, side), self.image)


def of_clipboard() -> None:
    """A code of what you copied last."""
    from nebula_apps import hub

    board = QApplication.clipboard()
    text = board.text().strip() if board else ""
    if not text:
        hub.card.emit("Copy a link or some text first", "Then this makes a QR code of it.")
        return
    card = Card(text)
    if not card.code:
        card.deleteLater()
        hub.card.emit("That is too long for a QR code", "About 650 letters fit.")
        return
    card.come()
