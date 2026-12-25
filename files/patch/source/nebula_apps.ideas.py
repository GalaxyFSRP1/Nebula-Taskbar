"""Mind maps: one thought in the middle, everything that belongs to it around it. Tab makes a branch, Enter one more beside it."""

import json
import time
from collections.abc import Iterator
from typing import Any

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QMenu, QPlainTextEdit, QVBoxLayout, QWidget

from nebula_apps.look import Ask, Combo, NebulaWindow, art, button, dark, fill, label, look, read_json, toast, write_json

COLORS = ("#38bdf8", "#a78bfa", "#f472b6", "#fb923c", "#facc15", "#4ade80", "#2dd4bf", "#f87171")
WIDE, DEEP, MOST = 250.0, 40, 3000  # widest box, how deep a map may go, how many thoughts it may have
AWAY, BELOW = 54.0, 12.0


def new(text: str = "", color: str = "") -> dict[str, Any]:
    return {"text": text, "color": color, "done": False, "fold": False, "note": "", "kids": []}


def _tidy(one: Any, deep: int = 0, room: list[int] | None = None) -> dict[str, Any]:
    room = room if room is not None else [MOST]
    room[0] -= 1
    one = one if isinstance(one, dict) else {}
    color = str(one.get("color") or "")
    made = new(str(one.get("text") or "")[:2000], color if QColor.isValidColorName(color) else "")
    made.update(done=one.get("done") is True, fold=one.get("fold") is True, note=str(one.get("note") or "")[:20_000])
    if one.get("side") in (-1, 1):
        made["side"] = one["side"]
    if deep < DEEP and isinstance(one.get("kids"), list):
        for kid in one["kids"]:
            if room[0] > 0:
                made["kids"].append(_tidy(kid, deep + 1, room))
    return made


def read() -> list[dict[str, Any]]:
    found = read_json(art("ideas.json"), [])
    rows = [{"id": m["id"], "root": _tidy(m.get("root"))} for m in found if isinstance(m, dict) and isinstance(m.get("id"), int)] if isinstance(found, list) else []
    return rows or [{"id": int(time.time() * 1000), "root": new("My idea")}]


def walk(one: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield one
    for kid in one["kids"]:
        yield from walk(kid)


def as_text(one: dict[str, Any], deep: int = 0) -> str:
    """The map as a list with steps to the right. Other programs, and this one, read it again."""
    line = "    " * deep + "- " + ("[x] " if one["done"] else "") + one["text"].replace("\n", " ")
    return "\n".join([line, *(as_text(kid, deep + 1) for kid in one["kids"])])


def from_text(text: str) -> list[dict[str, Any]]:
    """Any list, also with tabs, dots, numbers or # titles."""
    top = new()
    stack: list[tuple[int, dict[str, Any]]] = [(-1, top)]
    for line in text.expandtabs(4).splitlines()[:MOST]:
        words = line.strip()
        if not words:
            continue
        deep = len(line) - len(line.lstrip())
        if words.startswith("#"):
            deep = len(words) - len(words.lstrip("#")) - 100  # titles are above all lists
        words = words.lstrip("#").strip()
        for sign in ("- ", "* ", "\u2022 ", "+ "):
            words = words.removeprefix(sign)
        done = words[:4].lower() == "[x] "
        words = words[4:] if words[:4].lower() in ("[x] ", "[ ] ") else words
        if not words:
            continue
        while len(stack) > 1 and stack[-1][0] >= deep:
            stack.pop()
        one = new(words[:2000]) | {"done": done}
        stack[-1][1]["kids"].append(one)
        if len(stack) <= DEEP:
            stack.append((deep, one))
    return top["kids"]


def wrap(metrics: QFontMetricsF, text: str) -> Any:
    """Breaks between words. Only a word that is too long for a line is cut."""
    anywhere = any(metrics.horizontalAdvance(word) > WIDE for word in text.split())
    return Qt.TextFlag.TextWordWrap | (Qt.TextFlag.TextWrapAnywhere if anywhere else Qt.TextFlag.TextWordWrap)


class Map(QWidget):
    """The paper. Every thought finds its own place, so nothing has to be put in order by hand."""

    def __init__(self, home: "Ideas"):
        super().__init__()
        self.home = home
        self.root = new()
        self.now = self.root
        self.boxes: list[tuple[dict[str, Any], QRectF, int, QColor, dict[str, Any] | None]] = []
        self.at, self.zoom = QPointF(0, 0), 1.0
        self.hold: QPointF | None = None
        self.carried: dict[str, Any] | None = None
        self.over: dict[str, Any] | None = None
        self.mouse = QPointF()
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Mind map")
        self.write = QPlainTextEdit(self)
        self.write.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.write.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.write.hide()
        self.write.installEventFilter(self)
        self.write.textChanged.connect(self._grow)

    # ---- where everything goes

    @staticmethod
    def font_(deep: int) -> QFont:
        font = QFont("Nebula UI")
        font.setPixelSize((21, 16)[deep] if deep < 2 else 14)
        font.setBold(deep < 2)
        return font

    def _size(self, one: dict[str, Any], deep: int) -> tuple[float, float]:
        metrics, text = QFontMetricsF(self.font_(deep)), one["text"] or "..."
        rect = metrics.boundingRect(QRectF(0, 0, WIDE, 5000), wrap(metrics, text), text)
        return max(34.0, rect.width() + 2) + (34 if deep == 0 else 22) + (20 if one["done"] else 0) + (16 if one["note"] else 0), rect.height() + (22 if deep == 0 else 12)

    def place(self) -> None:
        self.boxes = []
        sizes: dict[int, tuple[float, float, float]] = {}

        def measure(one: dict[str, Any], deep: int) -> float:
            wide, high = self._size(one, deep)
            inside = sum(measure(k, deep + 1) + BELOW for k in one["kids"]) - BELOW if one["kids"] and not one["fold"] else 0
            sizes[id(one)] = wide, high, max(high, inside)
            return sizes[id(one)][2]

        def put(one: dict[str, Any], x: float, middle: float, side: int, deep: int, color: QColor, above: dict[str, Any] | None) -> None:
            wide, high, _ = sizes[id(one)]
            left = x if side > 0 else x - wide
            self.boxes.append((one, QRectF(left, middle - high / 2, wide, high), side, color, above))
            if not one["fold"]:
                rows(one["kids"], left + wide + AWAY if side > 0 else left - AWAY, middle, side, deep + 1, color, one)

        def rows(kids: list[dict[str, Any]], x: float, middle: float, side: int, deep: int, color: QColor | None, above: dict[str, Any]) -> None:
            y = middle - (sum(sizes[id(k)][2] + BELOW for k in kids) - BELOW) / 2
            for kid in kids:
                own = QColor(kid["color"]) if kid["color"] else color or QColor(COLORS[next(i for i, k in enumerate(above["kids"]) if k is kid) % len(COLORS)])
                put(kid, x, y + sizes[id(kid)][2] / 2, side, deep, own, above)
                y += sizes[id(kid)][2] + BELOW

        measure(self.root, 0)
        wide, high, _ = sizes[id(self.root)]
        self.boxes.append((self.root, QRectF(-wide / 2, -high / 2, wide, high), 1, QColor(look.colors[0]), None))
        if not self.root["fold"]:
            # A branch goes to the side with more room, and stays there from then on
            full = {1: 0.0, -1: 0.0}
            for kid in self.root["kids"]:
                if kid.get("side") in full:
                    full[kid["side"]] += sizes[id(kid)][2] + BELOW
            for kid in self.root["kids"]:
                if kid.get("side") not in full:
                    kid["side"] = 1 if full[1] <= full[-1] else -1
                    full[kid["side"]] += sizes[id(kid)][2] + BELOW
            for side in (1, -1):
                rows([k for k in self.root["kids"] if k["side"] == side], (wide / 2 + AWAY) * side, 0, side, 1, None, self.root)
        self.update()

    def box(self, one: dict[str, Any]) -> Any:
        return next((b for b in self.boxes if b[0] is one), None)

    def spot(self, place: QPointF) -> QPointF:
        return (place - QPointF(self.width() / 2, self.height() / 2)) / self.zoom - self.at

    def shown(self, rect: QRectF) -> QRectF:
        start = (rect.topLeft() + self.at) * self.zoom + QPointF(self.width() / 2, self.height() / 2)
        return QRectF(start, rect.size() * self.zoom)

    def hit(self, place: QPointF) -> dict[str, Any] | None:
        spot = self.spot(place)
        return next((b[0] for b in reversed(self.boxes) if b[1].contains(spot)), None)

    def knob(self, box: Any) -> QRectF:
        """The little round sign that folds a branch."""
        one, rect, side, *_ = box
        x = rect.right() + 13 if side > 0 else rect.left() - 13
        if one is self.root:
            return QRectF()
        return QRectF(x - 9, rect.center().y() - 9, 18, 18)

    def whole(self) -> QRectF:
        rect = QRectF()
        for box in self.boxes:
            rect = rect.united(box[1])
        return rect

    def fit(self) -> None:
        rect = self.whole().adjusted(-40, -40, 40, 40)
        self.zoom = max(0.2, min(1.15, self.width() / max(1, rect.width()), self.height() / max(1, rect.height())))
        self.at = -rect.center()
        self._follow()
        self.update()

    def see(self, one: dict[str, Any]) -> None:
        """Moves the paper only as far as needed."""
        if not (box := self.box(one)):
            return
        rect, edge = self.shown(box[1]), 36
        dx = edge - rect.left() if rect.left() < edge else min(0, self.width() - edge - rect.right())
        dy = edge - rect.top() if rect.top() < edge else min(0, self.height() - edge - rect.bottom())
        self.at += QPointF(dx, dy) / self.zoom
        self.update()

    # ---- painting

    def paintEvent(self, a0: Any) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(self.zoom, self.zoom)
        p.translate(self.at)
        seen = QRectF(self.spot(QPointF(0, 0)), self.spot(QPointF(self.width(), self.height())))
        self.draw(p, seen, True)
        if self.carried and self.hold and (box := self.box(self.carried)):
            p.setOpacity(0.7)
            p.translate(self.spot(self.mouse) - box[1].center())
            self._box(p, box, False)

    def draw(self, p: QPainter, seen: QRectF, live: bool) -> None:
        where = {id(b[0]): b for b in self.boxes}
        for one, rect, side, color, above in self.boxes:
            if above is None:
                continue
            first = where[id(above)][1]
            start = QPointF(first.right() if side > 0 else first.left(), first.center().y())
            end = QPointF(rect.left() if side > 0 else rect.right(), rect.center().y())
            if not QRectF(start, end).normalized().adjusted(-4, -4, 4, 4).intersects(seen):
                continue
            path = QPainterPath(start)
            half = (end.x() - start.x()) / 2
            path.cubicTo(start + QPointF(half, 0), end - QPointF(half, 0), end)
            p.setPen(QPen(color, 3.2 if above is self.root else 2, cap=Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        for box in self.boxes:
            if box[1].adjusted(-30, -30, 30, 30).intersects(seen):
                self._box(p, box, live)

    def _box(self, p: QPainter, box: Any, live: bool) -> None:
        one, rect, _, color, above = box
        deep = 0 if above is None else 1 if above is self.root else 2
        ground = QColor(color)
        if deep == 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(*dark(color.name(), 0.42)))
        else:
            ground = QColor(*dark(color.name(), 0.26 if deep == 1 else 0.13))
            p.setPen(QPen(color, 1.6 if deep == 1 else 1))
            p.setBrush(ground)
        p.drawRoundedRect(rect, 12 if deep == 0 else 9, 12 if deep == 0 else 9)
        if live and one is self.now or live and one is self.over:
            p.setPen(QPen(QColor("#ffffff"), 2.2, Qt.PenStyle.DashLine if one is self.over else Qt.PenStyle.SolidLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(-4, -4, 4, 4), 13, 13)
        inside = rect.adjusted(17 if deep == 0 else 11, 0, -(17 if deep == 0 else 11), 0)
        sign = QFont(self.font_(2))
        if one["done"]:
            p.setPen(QColor("#4ade80"))
            p.setFont(sign)
            p.drawText(QRectF(inside.left(), inside.top(), 18, inside.height()), Qt.AlignmentFlag.AlignVCenter, "\ue73e")
            inside.setLeft(inside.left() + 20)
        if one["note"]:
            p.setPen(QColor(255, 255, 255, 150))
            p.setFont(sign)
            p.drawText(QRectF(inside.right() - 14, inside.top(), 16, inside.height()), Qt.AlignmentFlag.AlignVCenter, "\ue70f")
            inside.setRight(inside.right() - 16)
        font = self.font_(deep)
        font.setStrikeOut(one["done"])
        p.setFont(font)
        p.setPen(QColor(255, 255, 255, 150 if one["done"] or not one["text"] else 245))
        p.drawText(inside.adjusted(0, 0, 2, 0), Qt.AlignmentFlag.AlignVCenter | wrap(QFontMetricsF(font), one["text"]), one["text"] or "...")
        if one["kids"] and above is not None and (one["fold"] or live and one is self.now):
            knob = self.knob(box)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawEllipse(knob)
            font = self.font_(2)
            font.setPixelSize(10)
            font.setBold(True)
            p.setFont(font)
            p.setPen(QColor("#0b0b14"))
            p.drawText(knob, Qt.AlignmentFlag.AlignCenter, str(min(999, sum(1 for _ in walk(one)) - 1)) if one["fold"] else "\u2212")

    def picture(self) -> QPixmap:
        rect = self.whole().adjusted(-40, -40, 40, 40)
        scale = min(2.0, 12_000 / max(rect.width(), rect.height()))
        made = QPixmap(int(rect.width() * scale), int(rect.height() * scale))
        made.fill(QColor(*dark(look.colors[0], 0.05)))
        p = QPainter(made)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        p.scale(scale, scale)
        p.translate(-rect.topLeft())
        self.draw(p, rect, False)
        p.end()
        return made

    # ---- writing

    def type_(self, start: str | None = None) -> None:
        self.write.setPlainText(self.now["text"] if start is None else start)
        self.write.moveCursor(self.write.textCursor().MoveOperation.End)
        if start is None:
            self.write.selectAll()
        self.write.show()
        self.write.raise_()
        self._follow()
        self.write.setFocus()

    def _follow(self) -> None:
        if self.write.isHidden() or not (box := self.box(self.now)):
            return
        font = self.font_(0 if box[4] is None else 1 if box[4] is self.root else 2)
        font.setPixelSize(max(12, round(font.pixelSize() * self.zoom)))
        self.write.setFont(font)
        self.write.setStyleSheet(f"font-size: {font.pixelSize()}px; font-weight: {700 if font.bold() else 400}; padding: 3px 6px; border: 2px solid white; border-radius: 9px; background: rgb{dark(box[3].name(), 0.2)};")
        rect = self.shown(box[1])
        wide = max(190.0, rect.width() + 40)
        rows = QFontMetricsF(font).boundingRect(QRectF(0, 0, wide - 30, 5000), Qt.TextFlag.TextWordWrap, self.write.toPlainText() + "|")
        high = max(rect.height() + 8, rows.height() + 26)
        self.write.setGeometry(QRectF(rect.center().x() - wide / 2, rect.center().y() - high / 2, wide, high).toRect())

    def _grow(self) -> None:
        self._follow()

    def done(self, keep: bool = True) -> None:
        if self.write.isHidden():
            return
        text = self.write.toPlainText().strip()
        self.write.hide()
        fresh = not self.now["text"] and not self.now["kids"] and self.now is not self.root
        if keep and text and text != self.now["text"]:
            self.home.before()
            self.now["text"] = text[:2000]
            self.home.changed()
        elif fresh and not (keep and text):  # an empty new one goes away again
            self.take_out(self.now)
            self.home.changed()
        self.setFocus()

    def eventFilter(self, a0: Any, a1: Any) -> bool:
        if a0 is self.write and a1.type() == QEvent.Type.KeyPress:
            K = Qt.Key
            shift = bool(a1.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            if a1.key() == K.Key_Escape:
                self.done(False)
                return True
            if a1.key() in (K.Key_Return, K.Key_Enter) and not shift:
                self.done()
                return True
            if a1.key() == K.Key_Tab:
                self.done()
                self.home.branch()
                return True
        elif a0 is self.write and a1.type() == QEvent.Type.FocusOut and a1.reason() != Qt.FocusReason.PopupFocusReason:
            QTimer.singleShot(0, self.done)
        return super().eventFilter(a0, a1)

    # ---- the tree

    def above(self, one: dict[str, Any]) -> dict[str, Any] | None:
        return next((p for p in walk(self.root) if any(k is one for k in p["kids"])), None)

    def take_out(self, one: dict[str, Any]) -> None:
        if above := self.above(one):
            index = next(i for i, k in enumerate(above["kids"]) if k is one)
            del above["kids"][index]
            self.now = above["kids"][min(index, len(above["kids"]) - 1)] if above["kids"] else above

    def pick(self, one: dict[str, Any]) -> None:
        if one is not self.now:
            self.done()
        self.now = one
        self.see(one)
        self.home.told()

    def go(self, key: int) -> None:
        """An arrow key goes to the nearest thought in that direction."""
        if not (here := self.box(self.now)):
            return
        K, side = Qt.Key, here[2]
        if key in (K.Key_Left, K.Key_Right):
            way = 1 if key == K.Key_Right else -1
            if self.now is self.root:
                kids = [b[0] for b in self.boxes if b[4] is self.root and b[2] == way]
                to = kids[len(kids) // 2] if kids else None
            elif way == side:
                to = self.now["kids"][len(self.now["kids"]) // 2] if self.now["kids"] and not self.now["fold"] else None
            else:
                to = here[4]
        else:
            down = key == K.Key_Down
            mine = here[1].center()
            rows = [(abs(b[1].center().y() - mine.y()) + abs(b[1].center().x() - mine.x()) * 0.6, i, b[0]) for i, b in enumerate(self.boxes) if b[2] == side and b[4] is not None and (b[1].center().y() > mine.y() + 1 if down else b[1].center().y() < mine.y() - 1)]
            to = min(rows)[2] if rows else None
        if to is not None:
            self.pick(to)

    # ---- mouse and keys

    def mousePressEvent(self, a0: Any) -> None:
        self.done()
        self.setFocus()
        place = a0.position()
        self.hold = self.mouse = place
        self.carried = self.over = None
        spot = self.spot(place)
        for box in self.boxes:
            if box[0]["kids"] and (box[0]["fold"] or box[0] is self.now) and self.knob(box).adjusted(-3, -3, 3, 3).contains(spot):
                self.now, self.hold = box[0], None
                self.home.fold()
                return
        if one := self.hit(place):
            self.pick(one)
            self.hold = place
            if a0.button() == Qt.MouseButton.RightButton:
                self.hold = None
                self.home.menu(a0.globalPosition().toPoint())
            elif one is not self.root:
                self.carried = one

    def mouseMoveEvent(self, a0: Any) -> None:
        place = a0.position()
        if self.hold is None or not a0.buttons():
            on = self.hit(place)
            self.setCursor(Qt.CursorShape.PointingHandCursor if on else Qt.CursorShape.ArrowCursor)
            self.setToolTip(on["note"][:400] if on else "")
            return
        if self.carried is None:
            self.at += (place - self.mouse) / self.zoom
        elif (place - self.hold).manhattanLength() > 8:
            to = self.hit(place)
            self.over = to if to and not any(k is to for k in walk(self.carried)) else None
        self.mouse = place
        self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        if self.carried and self.hold and (a0.position() - self.hold).manhattanLength() > 8:
            one, to = self.carried, self.over
            above = self.above(one)
            if to and to is not above:
                self.home.before()
                self.take_out(one)
                one.pop("side", None)
                to["kids"].append(one)
                to["fold"] = False
                self.now = one
                self.home.changed()
            elif above is self.root and not to:
                # Dropped on the empty paper: to the other side, and up or down
                self.home.before()
                spot = self.spot(a0.position())
                one["side"] = 1 if spot.x() > 0 else -1
                self.root["kids"].sort(key=lambda k: spot.y() if k is one else self.box(k)[1].center().y())
                self.home.changed()
        self.hold = self.carried = self.over = None
        self.update()

    def mouseDoubleClickEvent(self, a0: Any) -> None:
        if one := self.hit(a0.position()):
            self.now = one
            self.type_()

    def wheelEvent(self, a0: Any) -> None:
        if a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.closer(1.12 ** (a0.angleDelta().y() / 120), a0.position())
        else:
            self.at += QPointF(a0.angleDelta().x(), a0.angleDelta().y()) / 2 / self.zoom
        self._follow()
        self.update()

    def closer(self, by: float, around: QPointF | None = None) -> None:
        around = around or QPointF(self.width() / 2, self.height() / 2)
        spot = self.spot(around)
        self.zoom = max(0.2, min(3.0, self.zoom * by))
        self.at += self.spot(around) - spot
        self._follow()
        self.update()

    def event(self, a0: Any) -> bool:
        if a0.type() == QEvent.Type.KeyPress and a0.key() == Qt.Key.Key_Tab:  # or Qt would go to the next button
            self.home.branch()
            return True
        return super().event(a0)

    def keyPressEvent(self, a0: Any) -> None:
        K, ctrl = Qt.Key, bool(a0.modifiers() & Qt.KeyboardModifier.ControlModifier)
        key, alt = a0.key(), bool(a0.modifiers() & Qt.KeyboardModifier.AltModifier)
        if alt and key in (K.Key_Up, K.Key_Down):
            self.home.shift(1 if key == K.Key_Down else -1)
        elif key in (K.Key_Left, K.Key_Right, K.Key_Up, K.Key_Down):
            self.go(key)
        elif key in (K.Key_Return, K.Key_Enter):
            self.home.done() if ctrl else self.home.beside()
        elif key in (K.Key_Delete, K.Key_Backspace):
            self.home.drop()
        elif key == K.Key_F2:
            self.type_()
        elif key == K.Key_Space:
            self.home.fold()
        elif not ctrl and not alt and a0.text() and a0.text().isprintable():
            self.type_(a0.text())
        else:
            super().keyPressEvent(a0)

    def resizeEvent(self, a0: Any) -> None:
        self._follow()


class Ideas(NebulaWindow):
    app_name, app_code = "Ideas", "\uea80"

    def __init__(self, rest: str = ""):
        super().__init__("Ideas", (1060, 700), (700, 440))
        self.maps = read()
        self.index = 0
        self.undo_: list[str] = []
        self.redo_: list[str] = []
        self.which = Combo()
        self.which.currentIndexChanged.connect(self._other)
        self.tools.addWidget(self.which)
        self.tools.addWidget(button("New map", self.fresh, "", "Ctrl+N"))
        self.tools.addWidget(button("\ue712", self._more, "tool", "Save, copy, bring in a list"))
        self.map = Map(self)
        self.body.addWidget(fill(self.map), 1)
        foot = QHBoxLayout()
        foot.setContentsMargins(14, 4, 14, 10)
        foot.setSpacing(4)
        for sign, action, tip in (("\ue710", self.branch, "A branch of this one (Tab)"), ("\ue73e", self.done, "Done (Ctrl+Enter)"), ("\ue70f", self.note, "A longer note"), ("\ue74d", self.drop, "Delete it (Del)"), ("\ue7a7", self.undo, "Undo (Ctrl+Z)")):
            foot.addWidget(button(sign, action, "tool", tip))
        for color in COLORS:
            dot = button("", lambda color=color: self.paint_(color), "tool", "This color for the whole branch")
            dot.setStyleSheet(f"background: {color}; border: none; border-radius: 9px; padding: 0; margin: 0 1px; min-width: 18px; max-width: 18px; min-height: 18px; max-height: 18px;")
            foot.addWidget(dot)
        self.said = label("", "dim")
        foot.addSpacing(8)
        foot.addWidget(self.said, 1)
        foot.addWidget(button("See all of it", self.map.fit, "", "Ctrl+0"))
        self.body.addLayout(foot)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.timeout.connect(self.save)
        self.go(rest)
        QTimer.singleShot(0, self.map.fit)

    def go(self, rest: str) -> None:
        """A text makes a new map with it in the middle."""
        self.map.done()
        rest = rest.strip()
        if rest:
            found = next((i for i, m in enumerate(self.maps) if m["root"]["text"].lower() == rest.lower()), None)
            if found is None:
                self.maps.insert(0, {"id": max(int(time.time() * 1000), max(m["id"] for m in self.maps) + 1), "root": new(rest[:2000])})
                found = 0
                self.save()
            self.index = found
        self.show_()

    def show_(self) -> None:
        self.index = max(0, min(self.index, len(self.maps) - 1))
        self._names()
        self.map.root = self.map.now = self.maps[self.index]["root"]
        self.undo_, self.redo_ = [], []
        self.map.place()
        self.map.fit()
        self.told()
        self.map.setFocus()

    def _names(self) -> None:
        self.which.blockSignals(True)
        self.which.clear()
        for one in self.maps:
            self.which.addItem(one["root"]["text"].replace("\n", " ")[:32] or "No name")
        self.which.setCurrentIndex(self.index)
        self.which.blockSignals(False)

    def _other(self, index: int) -> None:
        self.map.done()
        if index >= 0:
            self.index = index
            self.show_()

    def told(self) -> None:
        one, many = self.map.now, sum(1 for _ in walk(self.map.root)) - 1
        if not many:
            self.said.setText("Type to change the middle. Tab makes a branch.")
        else:
            left = sum(1 for k in walk(one) if k["done"])
            self.said.setText(f"{many} thought{'' if many == 1 else 's'}" + (f", {left} done here" if left else "") + "    Tab: branch   Enter: next")

    # ---- every change goes through these two

    def before(self) -> None:
        self.undo_.append(json.dumps(self.map.root))
        del self.undo_[:-60]
        self.redo_ = []

    def changed(self) -> None:
        self.maps[self.index]["root"] = self.map.root
        self.map.place()
        self.map.see(self.map.now)
        self.which.setItemText(self.index, self.map.root["text"].replace("\n", " ")[:32] or "No name")
        self.told()
        self.wait.start(700)

    def save(self) -> None:
        self.wait.stop()
        write_json(art("ideas.json"), self.maps)

    def _back(self, take: list[str], give: list[str]) -> None:
        self.map.done()
        if not take:
            return
        path, one = [], self.map.now
        while above := self.map.above(one):
            path.insert(0, next(i for i, k in enumerate(above["kids"]) if k is one))
            one = above
        give.append(json.dumps(self.map.root))
        self.map.root = one = json.loads(take.pop())
        for index in path:  # stay near the same place
            if not one["kids"]:
                break
            one = one["kids"][min(index, len(one["kids"]) - 1)]
        self.map.now = one
        self.changed()

    def undo(self) -> None:
        self._back(self.undo_, self.redo_)

    def redo(self) -> None:
        self._back(self.redo_, self.undo_)

    def _full(self) -> bool:
        deep, one = 0, self.map.now
        while above := self.map.above(one):
            deep, one = deep + 1, above
        if deep + 1 >= DEEP or sum(1 for _ in walk(self.map.root)) >= MOST:
            toast(self, "This map is full. Make a new one for the rest")
            return True
        return False

    def branch(self) -> None:
        self.map.done()
        if self._full():
            return
        self.before()
        self.map.now["fold"] = False
        self.map.now["kids"].append(made := new())
        self.map.now = made
        self.changed()
        self.map.type_("")

    def beside(self) -> None:
        above = self.map.above(self.map.now)
        if above is None:
            self.branch()
            return
        if self._full():
            return
        self.before()
        made = new()
        if above is self.map.root:
            made["side"] = self.map.now.get("side", 1)
        above["kids"].insert(next(i for i, k in enumerate(above["kids"]) if k is self.map.now) + 1, made)
        self.map.now = made
        self.changed()
        self.map.type_("")

    def drop(self) -> None:
        if self.map.now is self.map.root:
            toast(self, "The middle stays. The menu with the dots deletes a whole map")
            return
        self.before()
        self.map.take_out(self.map.now)
        self.changed()

    def done(self) -> None:
        self.before()
        self.map.now["done"] = not self.map.now["done"]
        self.changed()

    def fold(self) -> None:
        if self.map.now["kids"] and self.map.now is not self.map.root:
            self.before()
            self.map.now["fold"] = not self.map.now["fold"]
            self.changed()

    def paint_(self, color: str) -> None:
        if self.map.now is self.map.root:
            toast(self, "Choose a branch first")
            return
        self.before()
        for one in walk(self.map.now):
            one["color"] = ""
        self.map.now["color"] = color
        self.changed()

    def shift(self, by: int) -> None:
        one = self.map.now
        if not (above := self.map.above(one)):
            return
        rows = [k for k in above["kids"] if k.get("side") == one.get("side")] if above is self.map.root else above["kids"]
        index = next(i for i, k in enumerate(rows) if k is one) + by
        if 0 <= index < len(rows):
            self.before()
            a, b = (next(i for i, k in enumerate(above["kids"]) if k is r) for r in (one, rows[index]))
            above["kids"][a], above["kids"][b] = above["kids"][b], above["kids"][a]
            self.changed()

    def note(self) -> None:
        from PyQt6.QtWidgets import QDialog

        one = self.map.now
        box = QDialog(self)
        box.setWindowTitle(one["text"][:60] or "Note")
        box.resize(420, 280)
        room = QVBoxLayout(box)
        text = QPlainTextEdit(one["note"])
        text.setPlaceholderText("Everything that is too long for the map")
        room.addWidget(text)
        line = QHBoxLayout()
        line.addStretch(1)
        line.addWidget(button("Cancel", box.reject))
        line.addWidget(button("Keep", box.accept, "main"))
        room.addLayout(line)
        if box.exec() and text.toPlainText().strip() != one["note"]:
            self.before()
            one["note"] = text.toPlainText().strip()[:20_000]
            self.changed()

    # ---- in and out

    def fresh(self) -> None:
        self.map.done()
        self.maps.insert(0, {"id": max(int(time.time() * 1000), max(m["id"] for m in self.maps) + 1), "root": new("New idea")})
        self.index = 0
        self.show_()
        self.save()
        self.map.type_()

    def menu(self, place: Any) -> None:
        menu = QMenu(self)
        for text, action in (("Change the text", self.map.type_), ("A branch", self.branch), ("Done, or not", self.done), ("A longer note...", self.note), ("Put it on my to-do list", self.todo), ("Copy this branch as text", self.copy)):
            menu.addAction(text).triggered.connect(lambda _=False, action=action: action())  # type: ignore[union-attr]
        if self.map.now is not self.map.root:
            menu.addSeparator()
            menu.addAction("Delete").triggered.connect(lambda _=False: self.drop())  # type: ignore[union-attr]
        menu.popup(place)

    def _more(self) -> None:
        self.map.done()
        menu = QMenu(self)
        for text, action in (("Save as a picture...", self.save_picture), ("Copy as a picture", self.copy_picture), ("Copy the whole map as text", lambda: self.copy(True)), ("Make branches of a copied list", self.bring), ("Redo", self.redo), ("Delete this map...", self.drop_map)):
            menu.addAction(text).triggered.connect(lambda _=False, action=action: action())  # type: ignore[union-attr]
        sender: Any = self.sender()
        menu.popup(sender.mapToGlobal(sender.rect().bottomLeft()) if isinstance(sender, QWidget) else self.mapToGlobal(self.rect().center()))

    def todo(self) -> None:
        from datetime import datetime

        from nebula_apps import todos

        one = self.map.now

        def work(tasks: list[dict[str, Any]]) -> None:
            key = max(int(time.time() * 1000), max((t["id"] for t in tasks if isinstance(t.get("id"), int)), default=0) + 1)
            steps = "\n".join("- " + k["text"].replace("\n", " ") for k in one["kids"])
            tasks.insert(0, {"id": key, "title": one["text"].replace("\n", " ")[:100], "description": steps or one["note"], "category": "default", "created_at": datetime.now().isoformat(), "completed": False, "order": max((int(t.get("order") or 0) for t in tasks), default=-1) + 1, "due": "", "star": False})

        todos.change(work)
        toast(self, "It is on your to-do list")

    def copy(self, whole: bool = False) -> None:
        if board := QApplication.clipboard():
            board.setText(as_text(self.map.root if whole else self.map.now))
            toast(self, "Copied as a list")

    def copy_picture(self) -> None:
        if board := QApplication.clipboard():
            board.setPixmap(self.map.picture())
            toast(self, "Copied as a picture")

    def save_picture(self) -> None:
        import os
        import re

        from nebula_apps import win

        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", self.map.root["text"])[:60].strip(" .") or "Ideas"
        path, _ = QFileDialog.getSaveFileName(self, "Save the map", os.path.join(win.known_folder("Pictures"), name + ".png"), "Picture (*.png)")
        if path:
            path += "" if path.lower().endswith(".png") else ".png"
            toast(self, "Saved" if self.map.picture().save(path) else "It could not be saved there")

    def bring(self) -> None:
        board = QApplication.clipboard()
        found = from_text(board.text()) if board else []
        if not found:
            toast(self, "Copy a list first")
            return
        room = [MOST - sum(1 for _ in walk(self.map.root))]
        deep, one = 0, self.map.now
        while above := self.map.above(one):
            deep, one = deep + 1, above
        rows = []
        for kid in found:
            if room[0] > 0 and deep + 1 < DEEP:
                rows.append(_tidy(kid, deep + 1, room))
        self.before()
        self.map.now["kids"] += rows
        self.map.now["fold"] = False
        self.changed()
        self.map.fit()

    def drop_map(self) -> None:
        def go() -> None:
            del self.maps[self.index]
            self.maps = self.maps or [{"id": int(time.time() * 1000), "root": new("My idea")}]
            self.index = 0
            self.save()
            self.show_()

        Ask(self, f"Delete the map \u201c{self.map.root['text'][:40]}\u201d?", "All of it, for good.", [("Delete", go), ("Cancel", None)])

    def keyPressEvent(self, a0: Any) -> None:
        K = Qt.Key
        if a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            action = {K.Key_Z: self.undo, K.Key_Y: self.redo, K.Key_N: self.fresh, K.Key_0: self.map.fit, K.Key_C: self.copy, K.Key_V: self.bring, K.Key_Plus: lambda: self.map.closer(1.2), K.Key_Equal: lambda: self.map.closer(1.2), K.Key_Minus: lambda: self.map.closer(1 / 1.2)}.get(a0.key())
            if action:
                action()
                return
        super().keyPressEvent(a0)

    def closeEvent(self, a0: Any) -> None:
        self.map.done()
        self.save()
        super().closeEvent(a0)
