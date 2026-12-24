"""Connection: is the internet slow or gone, and whose fault is it? Asks your router and the internet every second."""

import contextlib
import socket
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, NebulaWindow, Switch, art, button, fill, label, look, read_json, toast, when, write_json

FAR = ("1.1.1.1", "8.8.8.8")
SHOWN = 90  # seconds on the picture
_lock = threading.Lock()


def _door(ip: str, port: int, wait: float) -> float | None:
    """How long a connection takes, for networks that don't let a ping through."""
    start = time.perf_counter()
    try:
        with socket.create_connection((ip, port), wait):
            pass
    except ConnectionRefusedError:
        pass  # it answered, only not this door
    except OSError:
        return None
    return (time.perf_counter() - start) * 1000


def ask_far(wait: float = 1.0) -> float | None:
    """Milliseconds to the internet, or nothing."""
    global _doors
    if _doors and (found := _door(FAR[0], 443, wait)) is not None:
        return found
    for ip in FAR:
        if (found := win.ping(ip, wait)) is not None:
            _doors = False
            return found
    found = None if _doors else _door(FAR[0], 443, wait)
    _doors = found is not None  # a network without pings: next time it doesn't wait for one first
    return found


_doors = False


def verdict(near: list[float | None], far: list[float | None], router: str, talks: bool) -> tuple[str, str, bool]:
    """What the last answers mean: the short words, what to do, and whether it is good. talks: this router ever answered."""
    if not router:
        return "Not connected", "This PC is in no network. Look at the cable, or at the Wi-Fi.", False
    late = far[-3:]
    if len(late) == 3 and all(v is None for v in late):
        if near and near[-1] is not None:
            return "The internet is gone", "Your router answers, so this PC and the Wi-Fi are fine. It is the line or the provider. Restart the router, or wait.", False
        if talks:
            return "The router doesn't answer", "The way to your router is broken. Go nearer to it, look at the cable, or restart it.", False
        return "The internet is gone", "Nothing answers. Restart the router, then look at the cable or the Wi-Fi.", False
    good = [v for v in far if v is not None]
    if not good:
        return "One moment...", "", True
    lost = far.count(None) / len(far)
    close = [v for v in near if v is not None]
    middle, home = sorted(good)[len(good) // 2], sorted(close)[len(close) // 2] if close else 0
    if len(far) >= 15 and lost > 0.04:
        if talks and near.count(None) / max(1, len(near)) > 0.04:
            return "Some of it gets lost", "Already on the way to your router. The Wi-Fi is weak here: go nearer, or take a cable.", False
        return "Some of it gets lost", "Behind your router. Games and calls can stutter. If it stays, tell your provider.", False
    if len(close) >= 10 and home > 30:
        return "Your Wi-Fi is slow", f"It takes {home:.0f} ms only to your router. Go nearer to it, or use 5 GHz or a cable.", False
    if len(good) >= 10 and unsteady(good) > 30:
        return "It jumps", "The answers come fast, then slow. That happens when someone loads something big.", False
    if middle > 120:
        return "It works, but it is slow", "Websites are fine, games are not. Mobile internet and satellites are often like this.", False
    return "Everything is fine", "Your router and the internet answer quickly.", True


def unsteady(rows: list[float]) -> float:
    """How much one answer differs from the next, on average."""
    return sum(abs(a - b) for a, b in zip(rows, rows[1:])) / (len(rows) - 1) if len(rows) > 1 else 0.0


# ------------------------------------------------ watching when no window is open


def breaks() -> list[dict[str, Any]]:
    found = read_json(art("connection.json"), [])
    return [f for f in found if isinstance(f, dict) and all(isinstance(f.get(k), (int, float)) for k in ("from", "to"))] if isinstance(found, list) else []


def is_on() -> bool:
    return bool(win.reg_get(win.OWN_KEY, "Line", 0))


class Watcher:
    """Two bad answers in a row are a break. It is written down when it is over."""

    def __init__(self) -> None:
        self.good: bool | None = None  # not known yet
        self.first, self.last, self.count = 0.0, 0.0, 0
        self.why, self.fresh = "", False

    def look(self, now: float | None = None) -> list[tuple[str, str]]:
        """Gives back what to say."""
        now = now or time.time()
        if now - self.last > 90 and self.last:  # the PC slept, and the Wi-Fi needs a moment
            self.good, self.count, self.last = None, 0, now
            return []
        self.last = now
        if ask_far(1.5) is not None:
            self.count = 0
            was, self.good = self.good, True
            if was is False and not self.fresh:
                gone = now - self.first
                write_json(art("connection.json"), [*breaks()[-300:], {"from": round(self.first), "to": round(now), "why": self.why}])
                return [("The internet is back", f"It was gone for {spoken(gone)}.")]
            return []
        self.count += 1
        if self.count == 1:
            self.first = now
        if self.count >= 2 and self.good is not False:
            # Right after the start or a sleep it is no break, only not there yet
            self.fresh, self.good = self.good is None, False
            router = win.gateway()
            self.why = "" if not router else "line" if win.ping(router, 1.0) is not None else "router"
            return [] if self.fresh else [("The internet is gone", "Your router answers, so it is the line or the provider." if self.why == "line" else "Not even the router answers." if self.why == "router" else "This PC is in no network.")]
        return []


watcher = Watcher()
_then = 0.0


def look_now(tell: bool) -> bool | None:
    """The hub and the routines ask often. It looks every ten seconds, and says whether the internet is there."""
    global _then
    if not _lock.acquire(blocking=False):
        return watcher.good
    try:
        if time.monotonic() - _then >= 9.5:
            _then = time.monotonic()
            said = watcher.look()
            if tell:
                from nebula_apps import hub

                for title, text in said:
                    hub.card.emit(title, text)
    finally:
        _lock.release()
    return watcher.good


def spoken(seconds: float) -> str:
    seconds = round(seconds)
    if seconds < 90:
        return f"{seconds} seconds"
    minutes = round(seconds / 60)
    return f"{minutes} minutes" if minutes < 90 else f"{minutes // 60} h {minutes % 60} min"


# ------------------------------------------------ who else is in the network


def neighbors(mine: str, stop: threading.Event) -> list[tuple[str, str]]:
    """Address and hardware number of everything that answers in the home network."""
    if not mine or mine.count(".") != 3:
        return []
    home = mine.rsplit(".", 1)[0]

    def knock(last: int) -> str:
        ip = f"{home}.{last}"
        return ip if not stop.is_set() and win.ping(ip, 0.7) is not None else ""

    with ThreadPoolExecutor(32) as pool:
        there = {ip for ip in pool.map(knock, range(1, 255)) if ip}
    # Many phones don't answer a ping, but they have to say their hardware number
    known = {ip: number for ip, number in win.arp_table() if ip.startswith(home + ".") and not ip.endswith(".255")}
    return sorted(((ip, known.get(ip, "")) for ip in there | set(known) | {mine}), key=lambda row: int(row[0].rsplit(".", 1)[1]))


def my_address() -> str:
    """The address of this PC in its network. Nothing is sent for it."""
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
        line.connect((FAR[0], 53))
        return line.getsockname()[0]
    return ""


# ------------------------------------------------ the window


class Lines(QWidget):
    """The last minute and a half: the internet and the router. A red line is an answer that never came."""

    def __init__(self, near: "deque[float | None]", far: "deque[float | None]"):
        super().__init__()
        self.near, self.far = near, far
        self.setMinimumHeight(170)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont("Nebula UI")
        font.setPixelSize(11)
        paint.setFont(font)
        a, _, c = look.colors
        room = QRectF(42, 8, self.width() - 52, self.height() - 30)
        good = [v for v in (*self.near, *self.far) if v is not None]
        most = next((m for m in (20, 50, 100, 200, 500, 1000) if not good or max(good) <= m * 0.95), 1000)
        for i in range(5):
            y = room.bottom() - room.height() * i / 4
            paint.setPen(QPen(QColor(255, 255, 255, 26), 1))
            paint.drawLine(QPointF(room.left(), y), QPointF(room.right(), y))
            paint.setPen(QColor(SOFT))
            paint.drawText(QRectF(0, y - 8, 36, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{most * i // 4}")
        paint.drawText(QRectF(room.left(), room.bottom() + 4, room.width(), 16), Qt.AlignmentFlag.AlignLeft, "90 seconds ago")
        paint.drawText(QRectF(room.left(), room.bottom() + 4, room.width(), 16), Qt.AlignmentFlag.AlignRight, "now")
        each = room.width() / (SHOWN - 1)
        for rows, color, wide in ((self.near, SOFT, 1.4), (self.far, a, 2.4)):
            path, going = QPainterPath(), False
            start = room.right() - (len(rows) - 1) * each
            for i, value in enumerate(rows):
                x = start + i * each
                if value is None:
                    if rows is self.far:
                        paint.setPen(QPen(QColor(c), 2))
                        paint.drawLine(QPointF(x, room.top()), QPointF(x, room.bottom()))
                    going = False
                    continue
                spot = QPointF(x, room.bottom() - min(1.0, value / most) * room.height())
                path.lineTo(spot) if going else path.moveTo(spot)
                if not going:  # one alone is a dot
                    path.lineTo(spot + QPointF(0.1, 0))
                going = True
            paint.setPen(QPen(QColor(color), wide, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            paint.setBrush(Qt.BrushStyle.NoBrush)
            paint.drawPath(path)


class _Post(QObject):
    one = pyqtSignal(object, object, str)
    found = pyqtSignal(object)
    named = pyqtSignal(str, str)


class Connection(NebulaWindow):
    app_name, app_code = "Connection", "\ue839"

    def __init__(self, rest: str = ""):
        super().__init__("Connection", (880, 660), (720, 560))
        self.near: deque[float | None] = deque(maxlen=SHOWN)
        self.far: deque[float | None] = deque(maxlen=SHOWN)
        self.router, self.mine, self.talks = "", "", False
        self.halt = threading.Event()
        self.post = _Post(self)
        self.post.one.connect(self._one)
        self.post.found.connect(self._found)
        self.post.named.connect(self._named)
        room = QVBoxLayout()
        room.setContentsMargins(18, 2, 16, 14)
        room.setSpacing(9)
        self.big, self.hint = label("One moment...", "h1"), label("", "dim", True)
        room.addWidget(self.big)
        room.addWidget(self.hint)
        numbers = QHBoxLayout()
        numbers.setSpacing(9)
        self.boxes: dict[str, Any] = {}
        for key, name, tip in (("far", "To the internet", "How long an answer takes. Under 40 ms is good for games"), ("near", "To your router", "Under 5 ms with a cable, under 15 ms with good Wi-Fi"), ("jump", "It jumps by", "How much one answer differs from the next. Under 10 ms is good for calls"), ("lost", "Lost", "How many answers never came")):
            card = QFrame()
            card.setObjectName("tile")
            card.setToolTip(tip)
            inside = QVBoxLayout(card)
            inside.setContentsMargins(14, 8, 14, 9)
            inside.setSpacing(0)
            self.boxes[key] = label("-")
            self.boxes[key].setStyleSheet("font-size: 22px; font-weight: 800;")
            inside.addWidget(self.boxes[key])
            inside.addWidget(label(name, "dim"))
            numbers.addWidget(card, 1)
        room.addLayout(numbers)
        self.lines = Lines(self.near, self.far)
        room.addWidget(fill(self.lines), 2)
        line = QHBoxLayout()
        line.addWidget(label("Tell me when the internet is gone, and write it down"))
        self.switch = Switch(is_on())
        self.switch.changed.connect(self._watch)
        line.addWidget(self.switch)
        line.addStretch(1)
        self.where = label("", "dim")
        self.where.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        line.addWidget(self.where)
        room.addLayout(line)
        both = QHBoxLayout()
        both.setSpacing(12)
        self.lists = []
        for name, action, tip in (("When it was gone", None, ""), ("Who is in my network", self.search, "Asks all 254 addresses of your home network once")):
            side = QVBoxLayout()
            side.setSpacing(6)
            head = QHBoxLayout()
            head.addWidget(label(name, "title"), 1)
            if action:
                self.asker = button("Look", action, "", tip)
                head.addWidget(button("The router's page", self.open_router, "", "Its settings, in your browser"))
                head.addWidget(self.asker)
            side.addLayout(head)
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setMinimumHeight(110)
            holder = QWidget()
            rows = QGridLayout(holder)
            rows.setContentsMargins(2, 0, 6, 0)
            rows.setHorizontalSpacing(12)
            rows.setVerticalSpacing(4)
            rows.setAlignment(Qt.AlignmentFlag.AlignTop)
            self.lists.append(rows)
            area.setWidget(holder)
            side.addWidget(area, 1)
            both.addLayout(side, 1)
        room.addLayout(both, 2)
        self.body.addLayout(room, 1)
        self.names: dict[str, Any] = {}
        self._breaks()
        self._fill(self.lists[1], [("Click Look to see every phone, TV and PC in it.",)])
        self.beat = QTimer(self)
        self.beat.setInterval(5000)
        self.beat.timeout.connect(self._breaks)
        self.beat.start()
        threading.Thread(target=self._ask, daemon=True).start()

    def go(self, rest: str) -> None: ...

    # ---- asking

    def _ask(self) -> None:
        """In a thread of its own, once a second as long as the window is open."""
        while not self.halt.is_set():
            start = time.monotonic()
            router = win.gateway()
            with ThreadPoolExecutor(2) as pool:
                far = pool.submit(ask_far)
                near = win.ping(router, 1.0) if router else None
                got = far.result()
            with contextlib.suppress(RuntimeError):
                self.post.one.emit(near, got, router)
            self.halt.wait(max(0.1, 1 - (time.monotonic() - start)))

    def _one(self, near: float | None, far: float | None, router: str) -> None:
        if router != self.router or not self.mine:
            self.router, self.mine = router, my_address()
            self.talks = False
            self.near.clear()
            self.where.setText("   ".join(p for p in (f"This PC {self.mine}" if self.mine else "", f"Router {router}" if router else "") if p))
        self.talks = self.talks or near is not None
        self.near.append(near)
        self.far.append(far)
        rows, close = list(self.far), list(self.near)
        title, hint, good = verdict(close, rows, router, self.talks)
        self.big.setText(title)
        self.big.setStyleSheet(f"color: {'#5fe0a0' if good else '#ffb454'};")
        self.hint.setText(hint)
        some = [v for v in rows if v is not None]
        self.boxes["far"].setText(self._ms(some[-1] if some else None))
        self.boxes["near"].setText(self._ms(near) if self.talks or not router else "Is silent")
        self.boxes["jump"].setText(self._ms(unsteady(some)) if len(some) > 1 else "-")
        self.boxes["lost"].setText(f"{rows.count(None) * 100 / len(rows):.0f} %")
        self.lines.update()

    @staticmethod
    def _ms(value: float | None) -> str:
        return "-" if value is None else f"{value:.1f} ms" if value < 10 else f"{value:.0f} ms"

    # ---- the two lists

    @staticmethod
    def _fill(rows: QGridLayout, lines: list[tuple[str, ...]]) -> list[list[Any]]:
        while item := rows.takeAt(0):
            if made := item.widget():
                made.deleteLater()
        found = []
        for y, line in enumerate(lines):
            found.append([])
            for x, text in enumerate(line):
                one = label(text, "dim" if x or len(line) == 1 else "", len(line) == 1)
                if len(line) > 1:
                    one.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                rows.addWidget(one, y, x)
                found[-1].append(one)
            rows.setColumnStretch(max(0, len(line) - 1), 1)
        return found

    def _breaks(self) -> None:
        rows = breaks()[::-1]
        if (key := (len(rows), is_on(), rows[0]["from"] if rows else 0)) == getattr(self, "seen", None):
            return
        self.seen = key
        why = {"line": "the line", "router": "the router", "": "no network"}
        lines: list[tuple[str, ...]] = [(when(r["from"]), spoken(r["to"] - r["from"]), why.get(str(r.get("why") or ""), "")) for r in rows[:80]]
        self._fill(self.lists[0], lines or [("Nothing so far." if is_on() else "Turn on the switch above, and every break is written down here. Good to show your provider.",)])

    def _watch(self, on: bool) -> None:
        win.reg_set(win.OWN_KEY, "Line", int(on))
        self._breaks()

    def search(self) -> None:
        self.asker.setEnabled(False)
        self.asker.setText("Looking...")

        def work() -> None:
            mine = my_address()
            found = neighbors(mine, self.halt)
            with contextlib.suppress(RuntimeError):
                self.post.found.emit((mine, win.gateway(), found))

        win.in_background(work)

    def _found(self, got: tuple[str, str, list[tuple[str, str]]]) -> None:
        mine, router, found = got
        self.asker.setEnabled(True)
        self.asker.setText("Look")
        if not found:
            self._fill(self.lists[1], [("This PC is in no network.",)])
            return
        own = {mine: socket.gethostname() + " (this PC)", router: "Your router"}
        # A phone makes up its hardware number, a new one for every network. The second letter tells
        lines = [(ip, own.get(ip) or ("..." if number else "Without a name"), number + ("  (private)" if number[1:2] in tuple("26ae") else "")) for ip, number in found]
        made = self._fill(self.lists[1], lines)
        self.names = {ip: row[1] for (ip, _), row in zip(found, made)}
        toast(self, f"{len(found)} in your network")
        for ip, _ in found:
            if ip not in own:
                threading.Thread(target=self._name, args=(ip,), daemon=True).start()

    def _name(self, ip: str) -> None:
        name = ""
        with contextlib.suppress(OSError):
            name = socket.gethostbyaddr(ip)[0]
        with contextlib.suppress(RuntimeError):
            self.post.named.emit(ip, name if name != ip else "")

    def _named(self, ip: str, name: str) -> None:
        if one := self.names.get(ip):
            with contextlib.suppress(RuntimeError):
                one.setText(name.split(".")[0] if name else "Without a name")

    def open_router(self) -> None:
        if self.router:
            win.open_it(f"http://{self.router}")
        else:
            toast(self, "This PC has no router now")

    def closeEvent(self, a0: Any) -> None:
        self.halt.set()
        super().closeEvent(a0)
