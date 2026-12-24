"""What coins and currencies cost now, what yours are worth, and a message when a price gets where you want it."""

import json
import logging
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from PyQt6.QtCore import QObject, QPointF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QMenu, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Ask, Combo, NebulaWindow, art, button, label, read_json, style, toast, when, write_json

log = logging.getLogger("nebula")
UP, DOWN = "#39d58a", "#ff7a8a"
MONEY = {"usd": "$", "eur": "€", "gbp": "£", "jpy": "¥", "cad": "C$", "aud": "A$", "chf": "CHF ", "inr": "₹", "brl": "R$", "pln": "zł "}
FIRST = [{"id": "bitcoin", "name": "Bitcoin", "sign": "BTC"}, {"id": "ethereum", "name": "Ethereum", "sign": "ETH"}, {"id": "solana", "name": "Solana", "sign": "SOL"}]
_kept: dict[str, Any] = {"at": 0.0, "rows": {}, "in": ""}


def read() -> dict[str, Any]:
    saved = read_json(art("prices.json"), {})
    saved = saved if isinstance(saved, dict) else {}
    mine = saved.get("mine", FIRST)
    unit = saved.get("in")
    return {
        "in": unit if unit in MONEY else "usd",
        "mine": [{"id": str(m["id"]), "name": str(m.get("name") or m["id"]), "sign": str(m.get("sign") or ""), "have": float(m.get("have") or 0), "over": m.get("over"), "under": m.get("under")} for m in mine if isinstance(m, dict) and m.get("id")][:25] if isinstance(mine, list) else [],
    }


def change(work: Callable[[dict[str, Any]], Any]) -> None:
    saved = read()
    work(saved)
    write_json(art("prices.json"), saved)


def _ask(address: str) -> Any:
    ask = urllib.request.Request(address, headers={"User-Agent": "NebulaMapper", "Accept": "application/json"})
    with urllib.request.urlopen(ask, timeout=12) as answer:
        return json.loads(answer.read(3_000_000))


def find(words: str) -> list[dict[str, str]]:
    from nebula_apps.calculator import CODES

    low = words.lower()
    found = [{"id": "money:" + code, "name": name, "sign": code} for code, name in CODES.items() if low == code.lower() or len(low) > 2 and low in name.lower()]
    return found[:4] + [{"id": str(c["id"]), "name": str(c["name"]), "sign": str(c["symbol"])} for c in (_ask("https://api.coingecko.com/api/v3/search?query=" + urllib.parse.quote(words)).get("coins") or [])[:7]]


def load(old: float = 240) -> dict[str, dict[str, Any]]:
    """What everything on the list costs. Slow, so not for the main thread. Asks again after four minutes, because it is free for everyone."""
    saved = read()
    ids = [m["id"] for m in saved["mine"]]
    if time.time() - _kept["at"] < old and _kept["in"] == saved["in"] and all(i in _kept["rows"] for i in ids):
        return _kept["rows"]
    rows: dict[str, dict[str, Any]] = {}
    if coins := [i for i in ids if not i.startswith("money:")]:
        address = "https://api.coingecko.com/api/v3/coins/markets?" + urllib.parse.urlencode({"vs_currency": saved["in"], "ids": ",".join(coins), "sparkline": "true", "price_change_percentage": "24h"})
        for one in _ask(address):
            line = [float(p) for p in (one.get("sparkline_in_7d") or {}).get("price") or [] if p]
            if one.get("current_price"):
                rows[one["id"]] = {"price": float(one["current_price"]), "day": float(one.get("price_change_percentage_24h") or 0), "line": line[::4], "said": "7 days"}
    if codes := [i[6:] for i in ids if i.startswith("money:") and i[6:].lower() != saved["in"]]:
        found = _ask(f"https://api.frankfurter.dev/v1/{date.today() - timedelta(31)}..?" + urllib.parse.urlencode({"base": saved["in"].upper(), "symbols": ",".join(codes)}))
        days = [found["rates"][d] for d in sorted(found.get("rates") or {})]
        for code in codes:
            line = [1 / d[code] for d in days if d.get(code)]
            if len(line) > 1:
                rows["money:" + code] = {"price": line[-1], "day": (line[-1] / line[-2] - 1) * 100, "line": line, "said": "a month"}
    _kept.update(at=time.time(), rows=rows, **{"in": saved["in"]})
    return rows


def show(price: float, unit: str, whole: bool = False) -> str:
    size = abs(price)
    digits = 2 if whole else 0 if size >= 10000 else 2 if size >= 1 else 4 if size >= 0.01 else 8
    return ("\u2212" if price < 0 else "") + f"{MONEY[unit]}{size:,.{digits}f}"


def watched() -> bool:
    return any(m["over"] or m["under"] for m in read()["mine"])


def look_out() -> list[tuple[str, str]]:
    """What got where you wanted it. Each only once. Runs in the background."""
    saved, rows, told = read(), load(), []
    for one in saved["mine"]:
        if not (row := rows.get(one["id"])):
            continue
        for key, there, words in (("over", bool(one["over"]) and row["price"] >= float(one["over"] or 0), "is over"), ("under", bool(one["under"]) and row["price"] <= float(one["under"] or 0), "is under")):
            if there:
                told.append((f"{one['name']} {words} {show(float(one[key]), saved['in'])}", f"It costs {show(row['price'], saved['in'])} now."))
                change(lambda s, one=one, key=key: [m.update({key: None}) for m in s["mine"] if m["id"] == one["id"]])
    return told


def line_of(paint: QPainter, points: list[float], x: float, y: float, wide: float, high: float, color: str) -> None:
    if len(points) < 2:
        return
    low, top = min(points), max(points)
    road = QPainterPath()
    for i, price in enumerate(points):
        spot = QPointF(x + wide * i / (len(points) - 1), y + high - high * (price - low) / ((top - low) or 1))
        road.lineTo(spot) if i else road.moveTo(spot)
    under = QPainterPath(road)
    under.lineTo(x + wide, y + high)
    under.lineTo(x, y + high)
    shade = QLinearGradient(0, y, 0, y + high)
    a, b = QColor(color), QColor(color)
    a.setAlpha(80)
    b.setAlpha(0)
    shade.setColorAt(0, a)
    shade.setColorAt(1, b)
    paint.fillPath(under, shade)
    paint.setPen(QPen(QColor(color), 1.8))
    paint.setBrush(Qt.BrushStyle.NoBrush)
    paint.drawPath(road)


class Line(QWidget):
    def __init__(self, points: list[float]) -> None:
        super().__init__()
        self.points = points
        self.setFixedSize(150, 40)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.points:
            line_of(paint, self.points, 2, 3, 146, 34, UP if self.points[-1] >= self.points[0] else DOWN)


class _Post(QObject):
    came = pyqtSignal(object)
    found = pyqtSignal(object)


class Prices(NebulaWindow):
    app_name, app_code = "Prices", "\ue9d2"

    def __init__(self, rest: str = ""):
        super().__init__("Prices", (800, 660), (660, 420))
        self.rows: dict[str, dict[str, Any]] = _kept["rows"]
        self.busy, self.places = False, []  # type: ignore[var-annotated]
        self.post = _Post(self)
        self.post.came.connect(self._came)
        self.post.found.connect(self._found)
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 8, 12)
        room.setSpacing(9)
        top = QHBoxLayout()
        self.line = QLineEdit()
        self.line.setPlaceholderText("Add a coin or a currency, like: dogecoin or yen")
        self.line.returnPressed.connect(self._look_for)
        top.addWidget(self.line, 1)
        top.addWidget(button("Find", self._look_for, "main"))
        self.unit = Combo()
        for key, sign in MONEY.items():
            self.unit.addItem(f"{key.upper()}  {sign.strip()}", key)
        self.unit.setCurrentIndex(list(MONEY).index(read()["in"]))
        self.unit.activated.connect(self._unit)
        top.addWidget(self.unit)
        top.addWidget(button("\ue72c", lambda: self.ask(20), "tool", "Look again"))
        room.addLayout(top)
        self.said = label("One moment...", "dim")
        room.addWidget(self.said)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area = area
        room.addWidget(area, 1)
        room.addWidget(label("From CoinGecko, and the European Central Bank once a day. A price from the past says nothing about tomorrow.", "dim", True))
        self.body.addLayout(room, 1)
        self.beat = QTimer(self)
        self.beat.setInterval(300_000)
        self.beat.timeout.connect(self.ask)
        self.beat.start()
        self._show()
        self.ask()

    def ask(self, old: float = 240) -> None:
        if self.busy:
            return
        self.busy = True

        def work() -> None:
            try:
                answer: Any = load(old)
            except (OSError, ValueError, KeyError, TypeError) as error:
                log.info("No prices: %s", error)
                answer = None
            try:
                self.post.came.emit(answer)
            except RuntimeError:
                pass  # the window is gone

        win.in_background(work)

    def _came(self, rows: Any) -> None:
        self.busy = False
        if rows is None:
            self.said.setText("No answer. Is the internet there? It also says no when it was asked too often, then wait a minute.")
            return
        self.rows = rows
        self._show()

    def _unit(self) -> None:
        # A price you wait for was in the other money, so it means nothing now
        change(lambda s: (s.update({"in": self.unit.currentData()}), [m.update(over=None, under=None) for m in s["mine"]]))
        self.rows = {}
        self._show()
        self.ask()

    def _show(self) -> None:
        saved = read()
        unit = saved["in"]
        holder = QWidget()
        room = QVBoxLayout(holder)
        room.setContentsMargins(0, 0, 8, 0)
        room.setSpacing(6)
        for one in self.places:
            row = self._card(room)
            row.addWidget(label(f"{one['name']}   {one['sign']}", "title"), 1)
            row.addWidget(button("Add", lambda one=one: self._add(one), "main"))
        if self.places:
            room.addWidget(button("Done", self._no_places))
        total = before = 0.0
        for one in saved["mine"]:
            now = self.rows.get(one["id"])
            row = self._card(room)
            words = QVBoxLayout()
            words.setSpacing(0)
            name = label(one["name"], "title")
            name.setStyleSheet("font-size: 15px; font-weight: 700;")
            words.addWidget(name)
            more = one["sign"]
            if one["have"]:
                more = f"{one['have']:g} {more}" + (f" = {show(one['have'] * now['price'], unit)}" if now else "")
            for key in ("over", "under"):
                if one[key]:
                    more += f"   \ue787 {key} {show(float(one[key]), unit)}"
            words.addWidget(label(more, "dim"))
            row.addLayout(words, 1)
            if now:
                total += one["have"] * now["price"]
                before += one["have"] * now["price"] / (1 + now["day"] / 100)
                row.addWidget(Line(now["line"]))
                much = QVBoxLayout()
                much.setSpacing(0)
                price = label(show(now["price"], unit), "title")
                price.setStyleSheet("font-size: 16px; font-weight: 700;")
                way = label(f"{now['day']:+.2f}%", "dim")
                way.setStyleSheet(f"color: {UP if now['day'] >= 0 else DOWN}; font-weight: 700;")
                for part in (price, way):
                    part.setMinimumWidth(104)
                    part.setAlignment(Qt.AlignmentFlag.AlignRight)
                    much.addWidget(part)
                row.addLayout(much)
            else:
                row.addWidget(label("One moment..." if self.busy or not self.rows else "No price", "dim"))
            row.addWidget(button("\ue712", lambda one=one, now=now: self._menu(one, now), "tool", "More"))
        if not saved["mine"]:
            room.addWidget(label("Nothing on your list. Type a name above.", "dim"))
        room.addStretch(1)
        self.area.setWidget(holder)
        if self.rows:
            self.said.setText((f"Yours are worth {show(total, unit, True)},  {'up' if total >= before else 'down'} {show(abs(total - before), unit, True)} since yesterday.   " if total else "") + f"Asked {when(_kept['at']).lower()}")

    @staticmethod
    def _card(room: QVBoxLayout) -> QHBoxLayout:
        card = QFrame()
        card.setObjectName("tile")
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 7, 8, 7)
        row.setSpacing(14)
        room.addWidget(card)
        return row

    def _look_for(self) -> None:
        if not (words := self.line.text().strip()):
            return
        self.said.setText("Looking...")

        def work() -> None:
            try:
                answer: Any = find(words)
            except (OSError, ValueError, KeyError, TypeError):
                answer = None
            try:
                self.post.found.emit(answer)
            except RuntimeError:
                pass

        win.in_background(work)

    def _found(self, found: Any) -> None:
        self.places = found or []
        self._show()
        if not found:
            self.said.setText("No answer. Is the internet there?" if found is None else "Nothing with that name")

    def _no_places(self) -> None:
        self.places = []
        self.line.clear()
        self._show()

    def _add(self, one: dict[str, str]) -> None:
        if any(m["id"] == one["id"] for m in read()["mine"]):
            toast(self, "It is on your list already")
            return
        change(lambda s: s["mine"].append(one))
        self._no_places()
        self.ask()

    def _menu(self, one: dict[str, Any], now: dict[str, Any] | None) -> None:
        def update(**new: Any) -> None:
            change(lambda s: [m.update(new) for m in s["mine"] if m["id"] == one["id"]])
            self._show()

        def asked(title: str, hint: str, key: str) -> None:
            def answer(text: str) -> None:
                try:
                    value = float(text.replace(",", ".") or 0)
                    if not 0 <= value < 1e15:
                        raise ValueError
                    update(**{key: value or (0 if key == "have" else None)})
                except ValueError:
                    toast(self, "That is not a number")

            Ask(self, title, hint, [("Save", answer), ("Cancel", None)], f"{one[key]:g}" if one[key] else "")

        def up() -> None:
            def work(saved: dict[str, Any]) -> None:
                at = next((i for i, m in enumerate(saved["mine"]) if m["id"] == one["id"]), 0)
                if at:
                    saved["mine"][at - 1], saved["mine"][at] = saved["mine"][at], saved["mine"][at - 1]

            change(work)
            self._show()

        menu = QMenu(self)
        menu.setStyleSheet(style())
        costs = f"It costs {show(now['price'], read()['in'])} now. " if now else ""
        menu.addAction("How much I have...", lambda: asked(f"How much {one['name']} do you have?", "It stays on this PC.", "have"))
        menu.addAction("Tell me when it is over...", lambda: asked("Tell me when it is over", costs + "Nothing in the field switches it off.", "over"))
        menu.addAction("Tell me when it is under...", lambda: asked("Tell me when it is under", costs + "Nothing in the field switches it off.", "under"))
        menu.addAction("Move up", up)
        menu.addSeparator()
        menu.addAction("Remove", lambda: (change(lambda s: s.update(mine=[m for m in s["mine"] if m["id"] != one["id"]])), self._show()))
        menu.exec(self.cursor().pos())
