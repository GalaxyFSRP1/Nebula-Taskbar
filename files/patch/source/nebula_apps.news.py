"""News from the websites you pick, without their ads. Reads RSS and Atom, and only asks while you look at it."""

import html
import logging
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QMenu, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Ask, NebulaWindow, art, button, label, mark, read_json, style, toast, when, write_json

log = logging.getLogger("nebula")
START = [
    {"name": "BBC World", "url": "https://feeds.bbci.co.uk/news/world/rss.xml"},
    {"name": "NPR", "url": "https://feeds.npr.org/1001/rss.xml"},
    {"name": "Ars Technica", "url": "https://feeds.arstechnica.com/arstechnica/index"},
    {"name": "The Verge", "url": "https://www.theverge.com/rss/index.xml"},
    {"name": "NASA", "url": "https://www.nasa.gov/news-release/feed/"},
]
IDEAS = (
    ("Hacker News", "https://news.ycombinator.com/rss"),
    ("Guardian World", "https://www.theguardian.com/world/rss"),
    ("ESPN", "https://www.espn.com/espn/rss/news"),
    ("PC Gamer", "https://www.pcgamer.com/rss/"),
    ("Phoronix", "https://www.phoronix.com/rss.php"),
    ("OMG! Ubuntu", "https://www.omgubuntu.co.uk/feed"),
    ("Science Daily", "https://www.sciencedaily.com/rss/top/science.xml"),
)
MOST = 3_000_000  # bytes of one answer


def feeds() -> list[dict[str, Any]]:
    saved = read_json(art("news.json"), {})
    found = saved.get("feeds") if isinstance(saved, dict) else None
    return [f for f in found if isinstance(f, dict) and f.get("name") and _web(f.get("url"))] if isinstance(found, list) else [dict(f) for f in START]


def _keep(**new: Any) -> None:
    saved = read_json(art("news.json"), {})
    write_json(art("news.json"), (saved if isinstance(saved, dict) else {}) | new)


def _web(address: Any) -> str:
    """Only websites. What a feed says could also be a file or a program."""
    address = str(address or "").strip()
    return address if urllib.parse.urlsplit(address).scheme in ("http", "https") and not re.search(r"[\s\"<>]", address) else ""


def _plain(text: str, most: int = 0) -> str:
    text = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", text, flags=re.S)
    text = html.unescape(text) if "&lt;" in text else text
    text = re.sub(r"<(script|style).*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", text))).strip()
    return text[:most].rsplit(" ", 1)[0] + "..." if most and len(text) > most else text


def _part(piece: str, *names: str) -> str:
    for name in names:
        if found := re.search(rf"<{name}(?:\s[^>]*)?>(.*?)</{name}>", piece, re.S | re.I):
            return found[1].strip()
    return ""


def _time(text: str) -> float:
    text = _plain(text)
    for read in (parsedate_to_datetime, lambda t: datetime.fromisoformat(t.replace("Z", "+00:00"))):
        try:
            moment = read(text)
            return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp()
        except (ValueError, TypeError, IndexError):
            continue
    return 0.0


def read_feed(text: str, source: str) -> list[dict[str, Any]]:
    """RSS and Atom are simple enough to read them without a big XML reader, which a bad website could make very slow."""
    found = []
    for piece in re.findall(r"<(?:item|entry)(?:\s[^>]*)?>(.*?)</(?:item|entry)>", text, re.S | re.I)[:60]:
        link = _plain(_part(piece, "link"))
        if not _web(link):
            links = re.findall(r"<link\b([^>]*)>", piece, re.I)
            best = next((one for one in links if 'rel="alternate"' in one or "rel=" not in one), links[0] if links else "")
            href = re.search(r"href=[\"']([^\"']+)", best)
            link = html.unescape(href[1]) if href else ""
        title = _plain(_part(piece, "title"), 220)
        if title and _web(link):
            found.append({"title": title, "link": link, "words": _plain(_part(piece, "description", "summary", "content:encoded", "content"), 260), "at": _time(_part(piece, "pubDate", "published", "updated", "dc:date")), "from": source})
    return found


def _open(address: str, most: int) -> str:
    ask = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0 (NebulaMapper news reader)", "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, text/html;q=0.8"})
    with urllib.request.urlopen(ask, timeout=12) as answer:
        raw = answer.read(most)
        kind = answer.headers.get_content_charset() or ""
    if not kind:
        said = re.search(rb"encoding=[\"']([\w-]+)", raw[:200])
        kind = said[1].decode("ascii") if said else "utf-8"
    try:
        return raw.decode(kind, "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


def load() -> tuple[list[dict[str, Any]], list[str]]:
    """Everything new, and which websites did not answer. Slow, so not for the main thread."""
    from concurrent.futures import ThreadPoolExecutor

    def one(feed: dict[str, Any]) -> list[dict[str, Any]] | None:
        try:
            return read_feed(_open(feed["url"], MOST), feed["name"])
        except (OSError, ValueError) as error:
            log.info("No news from %s: %s", feed["name"], error)
            return None

    every = feeds()
    with ThreadPoolExecutor(6) as pool:
        answers = list(pool.map(one, every))
    rows: dict[str, dict[str, Any]] = {}
    for answer in answers:
        for row in answer or []:
            rows.setdefault(row["link"], row)
    found = sorted(rows.values(), key=lambda r: -r["at"])[:250]
    if found:
        _keep(rows=found, at=time.time())
    return found, [f["name"] for f, a in zip(every, answers) if not a]


def newest(old: float = 1800) -> list[dict[str, Any]]:
    """For the card on the desktop. Asks again when what we have is too old."""
    saved = read_json(art("news.json"), {})
    saved = saved if isinstance(saved, dict) else {}
    if time.time() - float(saved.get("at") or 0) > old:
        return load()[0] or list(saved.get("rows") or [])
    return list(saved.get("rows") or [])


def find_feed(address: str) -> dict[str, str] | None:
    """The feed of a website, also when only the website itself was typed."""
    address = address.strip()
    address = address if "://" in address else "https://" + address
    if not _web(address):
        return None
    text = _open(address, MOST)
    if not read_feed(text, ""):
        tag = next((t for t in re.findall(r"<link\b[^>]*>", text, re.I) if re.search(r"application/(rss|atom)\+xml", t, re.I)), "")
        href = re.search(r"href=[\"']([^\"']+)", tag)
        if not href:
            return None
        address = urllib.parse.urljoin(address, html.unescape(href[1]))
        if not _web(address):
            return None
        text = _open(address, MOST)
        if not read_feed(text, ""):
            return None
    head = re.split(r"<(?:item|entry)\b", text, maxsplit=1, flags=re.I)[0]
    return {"name": _plain(_part(head, "title"), 40) or urllib.parse.urlsplit(address).netloc, "url": address}


class Post(QObject):
    news = pyqtSignal(list, list)
    feed = pyqtSignal(object)


class Story(QFrame):
    def __init__(self, row: dict[str, Any], seen: bool, open_: Any):
        super().__init__()
        self.setObjectName("tile")
        self.row, self.open_ = row, open_
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(row["title"])
        inside = QVBoxLayout(self)
        inside.setContentsMargins(14, 10, 14, 10)
        inside.setSpacing(3)
        self.title = label("", "title", True)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setText(row["title"])
        self.title.setStyleSheet("font-size: 15px;" + (" color: #8d9ab8;" if seen else ""))
        inside.addWidget(self.title)
        if row["words"] and row["words"] != row["title"]:
            words = label("", "", True)
            words.setTextFormat(Qt.TextFormat.PlainText)
            words.setText(row["words"])
            inside.addWidget(words)
        foot = label("", "dim")
        foot.setTextFormat(Qt.TextFormat.PlainText)
        foot.setText(row["from"] + (f"     {when(row['at'])}" if row["at"] else ""))
        inside.addWidget(foot)

    def _go(self) -> None:
        self.title.setStyleSheet("font-size: 15px; color: #8d9ab8;")
        self.open_(self.row)

    def mouseReleaseEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.LeftButton and self.rect().contains(a0.position().toPoint()):
            self._go()

    def keyPressEvent(self, a0: Any) -> None:
        self._go() if a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Space) else super().keyPressEvent(a0)


class News(NebulaWindow):
    app_name, app_code = "News", "\ue8a5"
    STEP = 40

    def __init__(self, _: str = ""):
        super().__init__("News", (860, 760), (600, 420))
        self.post, self.busy, self.source, self.shown = Post(), False, "", self.STEP
        self.post.news.connect(self._got)
        self.post.feed.connect(self._new_feed)
        saved = read_json(art("news.json"), {})
        saved = saved if isinstance(saved, dict) else {}
        self.rows = [r for r in saved.get("rows") or [] if isinstance(r, dict) and {"title", "link", "words", "at", "from"} <= r.keys()]
        self.seen = set(saved.get("seen") or [])
        self.at = float(saved.get("at") or 0)
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 8, 12)
        room.setSpacing(8)
        top = QHBoxLayout()
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a word")
        self.find.textChanged.connect(lambda _: self._show(True))
        top.addWidget(self.find, 1)
        self.fresh = button("Look for new", self.load, "main")
        top.addWidget(self.fresh)
        top.addWidget(button("Websites", self._menu))
        room.addLayout(top)
        self.line = QHBoxLayout()
        self.line.setSpacing(3)
        room.addLayout(self.line)
        self.said = label("", "dim")
        room.addWidget(self.said)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 8, 0)
        self.list.setSpacing(7)
        area.setWidget(holder)
        self.area = area
        room.addWidget(area, 1)
        self.body.addLayout(room, 1)
        self._sources()
        self._show()
        if time.time() - self.at > 900:
            QTimer.singleShot(0, self.load)

    def load(self) -> None:
        if self.busy:
            return
        self.busy = True
        self.fresh.setText("One moment...")

        def work() -> None:
            try:
                rows, gone = load()
            except Exception:
                log.warning("No news", exc_info=True)
                rows, gone = [], []
            try:
                self.post.news.emit(rows, gone)
            except RuntimeError:
                pass  # the window is closed

        win.in_background(work)

    def _got(self, rows: list[Any], gone: list[str]) -> None:
        self.busy = False
        self.fresh.setText("Look for new")
        if rows:
            self.rows, self.at = rows, time.time()
        self._show()
        if gone:
            self.said.setText(("No answer from " + ", ".join(gone) + ".") if rows else "The internet does not answer.")

    def _sources(self) -> None:
        while item := self.line.takeAt(0):
            if widget := item.widget():
                widget.deleteLater()
        for name in ("", *(f["name"] for f in feeds()[:7])):
            one = button(name[:16] or "All", lambda name=name: self._pick(name), "nav")
            mark(one, name == self.source)
            self.line.addWidget(one)
        self.line.addStretch(1)

    def _pick(self, name: str) -> None:
        self.source = name
        self._sources()
        self._show(True)

    def _show(self, top: bool = False) -> None:
        self.shown = self.STEP if top else self.shown
        while item := self.list.takeAt(0):
            if widget := item.widget():
                widget.hide()
                widget.deleteLater()
        words = self.find.text().lower().split()
        rows = [r for r in self.rows if (not self.source or r["from"] == self.source) and all(w in f"{r['title']} {r['words']}".lower() for w in words)]
        for row in rows[: self.shown]:
            self.list.addWidget(Story(row, row["link"] in self.seen, self._read))
        if len(rows) > self.shown:
            self.list.addWidget(button(f"{len(rows) - self.shown} more", self._more))
        self.list.addStretch(1)
        if top and (bar := self.area.verticalScrollBar()):
            bar.setValue(0)
        self.said.setText(f"{len(rows)} stories" + (f", from {when(self.at)}" if self.at else "") if rows else "One moment..." if not self.rows else "Nothing with these words")

    def _more(self) -> None:
        self.shown += self.STEP
        self._show()

    def _read(self, row: dict[str, Any]) -> None:
        if address := _web(row["link"]):
            self.seen.add(address)
            now = {r["link"] for r in self.rows}
            _keep(seen=[s for s in self.seen if s in now])
            win.open_it(address)

    # ---- websites

    def _menu(self) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(style())
        menu.addAction("Add a website...", lambda: Ask(self, "Add a website", "Its address, like omgubuntu.co.uk, or the address of its RSS feed.", [("Add", self._add), ("Cancel", None)], ""))
        have = {f["url"] for f in feeds()}
        ideas = menu.addMenu("Ideas")
        for name, url in IDEAS:
            if url not in have and ideas:
                ideas.addAction(name, lambda name=name, url=url: self._new_feed({"name": name, "url": url}))
        gone = menu.addMenu("Remove")
        for one in feeds():
            if gone:
                gone.addAction(one["name"], lambda one=one: self._drop(one))
        menu.exec(self.cursor().pos())

    def _add(self, address: str) -> None:
        toast(self, "Looking for its news...")

        def work() -> None:
            try:
                found = find_feed(address)
            except (OSError, ValueError):
                found = None
            try:
                self.post.feed.emit(found)
            except RuntimeError:
                pass

        win.in_background(work)

    def _new_feed(self, feed: Any) -> None:
        if not feed:
            toast(self, "No news feed was found there")
            return
        have = feeds()
        if feed["url"] not in [f["url"] for f in have]:
            names = {f["name"] for f in have}
            _keep(feeds=[*have, feed | {"name": feed["name"] if feed["name"] not in names else feed["name"] + " 2"}])
            toast(self, f"{feed['name']} is added")
        self._sources()
        self.busy = False
        self.load()

    def _drop(self, one: dict[str, Any]) -> None:
        _keep(feeds=[f for f in feeds() if f["url"] != one["url"]])
        self.rows = [r for r in self.rows if r["from"] != one["name"]]
        self.source = "" if self.source == one["name"] else self.source
        self._sources()
        self._show()
