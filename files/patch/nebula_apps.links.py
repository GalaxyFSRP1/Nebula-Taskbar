"""Links: bookmarks and a reading list, with folders, search and imports from browsers."""

import json
import os
import re
import time
from html import escape, unescape
from typing import Any
from urllib.parse import urlparse

from PyQt6.QtCore import QTimer, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLineEdit, QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Ask, NebulaWindow, art, button, fill, label, mark, read_json, toast, write_json

FIELDS = ("title", "url", "folder", "note")
LIMITS = {"title": 120, "url": 2000, "folder": 60, "note": 1000}


def read() -> list[dict[str, Any]]:
    found = read_json(art("links.json"), [])
    if not isinstance(found, list):
        return []
    rows = []
    for one in found:
        if isinstance(one, dict) and isinstance(one.get("id"), int):
            rows.append({"id": one["id"], **{key: str(one.get(key) or "")[:LIMITS[key]] for key in FIELDS}})
    return rows


def write(rows: list[dict[str, Any]]) -> None:
    write_json(art("links.json"), [one for one in rows if clean_url(one["url"])])


def next_id(rows: list[dict[str, Any]]) -> int:
    return max(int(time.time() * 1000), max((r["id"] for r in rows), default=0) + 1)


def clean_url(text: str) -> str:
    """A web address that a browser can open. Empty when it is not one."""
    text = (text or "").strip()
    if not text or any(c in text for c in "\r\n\t"):
        return ""
    low = text.lower()
    if low.startswith(("javascript:", "data:", "vbscript:")):
        return ""
    if "://" not in text and not low.startswith("mailto:"):
        if low.startswith("file:"):
            return ""
        text = "https://" + text
        low = text.lower()
    if low.startswith(("http://", "https://", "mailto:", "ftp://")):
        return text[:LIMITS["url"]]
    return ""


def host(url: str) -> str:
    address = clean_url(url)
    if not address:
        return ""
    if address.lower().startswith("mailto:"):
        return address[7:].split("?")[0]
    try:
        net = urlparse(address).netloc
    except ValueError:
        net = ""
    return net[4:] if net.lower().startswith("www.") else net


def label_of(one: dict[str, Any]) -> str:
    return one["title"] or host(one["url"]) or one["url"][:80] or "Link"


def _clean(text: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def parse_html(text: str) -> list[dict[str, str]]:
    """Bookmarks from the HTML file that Chrome, Edge, Firefox, Brave and Safari export."""
    tokens = re.compile(r"<h3[^>]*>(.*?)</h3>|<dl[^>]*>|</dl>|<a\s[^>]*href\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.I | re.S)
    folders: list[str] = []
    waiting = ""
    found: list[dict[str, str]] = []
    for token in tokens.finditer(text):
        if token.group(1) is not None:
            waiting = _clean(token.group(1))[:LIMITS["folder"]]
        elif token.group(0).lower().startswith("</dl"):
            if folders:
                folders.pop()
        elif token.group(0).lower().startswith("<dl"):
            folders.append(waiting)
            waiting = ""
        else:
            url = clean_url(unescape(token.group(2)))
            if not url:
                continue
            title = _clean(token.group(3))[:LIMITS["title"]] or host(url)
            found.append({"title": title, "url": url, "folder": " / ".join(x for x in folders if x)[:LIMITS["folder"]], "note": ""})
    return found


def parse_json(text: str) -> list[dict[str, str]]:
    found = json.loads(text)
    if isinstance(found, dict):
        found = found.get("links") or found.get("bookmarks") or []
    if not isinstance(found, list):
        return []
    rows = []
    for one in found:
        if not isinstance(one, dict):
            continue
        url = clean_url(str(one.get("url") or one.get("href") or ""))
        if not url:
            continue
        rows.append({
            "title": str(one.get("title") or one.get("name") or host(url) or url)[:LIMITS["title"]],
            "url": url,
            "folder": str(one.get("folder") or one.get("group") or "")[:LIMITS["folder"]],
            "note": str(one.get("note") or "")[:LIMITS["note"]],
        })
    return rows


def import_file(rows: list[dict[str, Any]], path: str) -> tuple[int, int]:
    """Adds the bookmarks in an HTML or JSON file that are not here yet. Returns how many are new, and how many were in it."""
    if os.path.getsize(path) > 200_000_000:
        raise OSError("too big")
    with open(path, encoding="utf-8-sig", errors="replace") as file:
        text = file.read()
    found = parse_json(text) if path.lower().endswith(".json") or text.lstrip()[:1] in "[{" else parse_html(text)
    have = {clean_url(one["url"]).lower().rstrip("/") for one in rows}
    new = 0
    for one in found:
        key = one["url"].lower().rstrip("/")
        if key in have:
            continue
        have.add(key)
        rows.append({"id": next_id(rows), **one})
        new += 1
    if new:
        write(rows)
    return new, len(found)


def export_json(rows: list[dict[str, Any]]) -> str:
    return json.dumps([{key: one[key] for key in FIELDS} for one in rows], indent=2, ensure_ascii=False) + "\n"


def export_html(rows: list[dict[str, Any]]) -> str:
    """A bookmarks file that Chrome, Edge, Firefox, Brave and Safari can take in again."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for one in rows:
        groups.setdefault(one["folder"] or "Links", []).append(one)
    lines = [
        "<!DOCTYPE NETSCAPE-Bookmark-file-1>",
        "<!-- Made with NebulaMapper Taskbar -->",
        '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
        "<TITLE>Bookmarks</TITLE>",
        "<H1>Bookmarks</H1>",
        "<DL><p>",
    ]
    for folder in sorted(groups):
        lines.append(f"    <DT><H3>{escape(folder)}</H3>")
        lines.append("    <DL><p>")
        for one in groups[folder]:
            lines.append(f'        <DT><A HREF="{escape(one["url"], quote=True)}">{escape(label_of(one))}</A>')
            if one["note"]:
                lines.append(f"        <DD>{escape(one['note'])}")
        lines.append("    </DL><p>")
    lines.append("</DL><p>")
    return "\n".join(lines) + "\n"


def _copy(text: str) -> bool:
    board = QApplication.clipboard()
    if board and text:
        board.setText(text)
        return True
    return False


class Links(NebulaWindow):
    app_name, app_code = "Links", "\ue71d"

    def __init__(self, rest: str = ""):
        super().__init__("Links", (960, 620), (720, 460))
        self.rows = read()
        self.id = self.rows[0]["id"] if self.rows else 0
        self.filling = False
        self.tools.addWidget(button("New link", self.new, "", "Ctrl+N"))
        self.tools.addWidget(button("From bookmarks...", self.bring, "", "An HTML or JSON file from your browser"))
        self.tools.addWidget(button("Save a copy...", self.save, "", "A bookmarks file or JSON"))
        whole = QHBoxLayout()
        whole.setContentsMargins(14, 2, 16, 14)
        whole.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a link, folder or note")
        self.search.textChanged.connect(lambda _: self.show_())
        left.addWidget(self.search)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFixedWidth(258)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 4, 0)
        self.list.setSpacing(4)
        area.setWidget(holder)
        left.addWidget(area, 1)
        self.count = label("", "dim")
        left.addWidget(self.count)
        whole.addLayout(left)
        right = QVBoxLayout()
        right.setSpacing(8)
        self.title = QLineEdit()
        self.title.setPlaceholderText("Name it, like: Home backup guide")
        self.title.setMaxLength(LIMITS["title"])
        right.addWidget(self.title)
        self.url = QLineEdit()
        self.url.setPlaceholderText("Web address, like example.com/page")
        self.url.setMaxLength(LIMITS["url"])
        right.addWidget(self.url)
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("Folder or group, like Work or Read later")
        self.folder.setMaxLength(LIMITS["folder"])
        right.addWidget(self.folder)
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText("A note about it, like why you saved it")
        right.addWidget(fill(self.note), 1)
        foot = QHBoxLayout()
        self.hint = label("", "dim", True)
        foot.addWidget(self.hint, 1)
        foot.addWidget(button("Copy link", self.copy))
        foot.addWidget(button("Open", self.open))
        foot.addWidget(button("Delete", self.drop))
        right.addLayout(foot)
        whole.addLayout(right, 1)
        self.body.addLayout(whole, 1)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(400)
        self.wait.timeout.connect(self.keep)
        for box in (self.title, self.url, self.folder, self.note):
            box.textChanged.connect(self._typed)
        if not self.rows:
            self.new()
        self.pick(self.id)
        if rest:
            self.search.setText(rest)
        QTimer.singleShot(0, self.url.setFocus)

    def go(self, rest: str) -> None:
        if rest:
            self.search.setText(rest)

    def one(self) -> dict[str, Any] | None:
        return next((r for r in self.rows if r["id"] == self.id), None)

    def new(self) -> None:
        self.keep()
        empty = next((r for r in self.rows if not clean_url(r["url"])), None)
        if not empty:
            empty = {"id": next_id(self.rows), **{key: "" for key in FIELDS}}
            self.rows.insert(0, empty)
        self.search.clear()
        self.pick(empty["id"])
        self.url.setFocus()

    def pick(self, key: int) -> None:
        if key != self.id:
            self.keep()
        self.id = key
        one = self.one() or {key: "" for key in FIELDS}
        self.filling = True
        self.title.setText(one["title"])
        self.url.setText(one["url"])
        self.folder.setText(one["folder"])
        self.note.setPlainText(one["note"])
        self.filling = False
        self.show_()

    def _typed(self) -> None:
        if not self.filling:
            self.wait.start()

    def keep(self) -> None:
        self.wait.stop()
        if one := self.one():
            new = {"title": self.title.text().strip()[:LIMITS["title"]], "url": self.url.text().strip()[:LIMITS["url"]],
                   "folder": self.folder.text().strip()[:LIMITS["folder"]], "note": self.note.toPlainText()[:LIMITS["note"]]}
            if any(one[key] != value for key, value in new.items()):
                one.update(new)
                write(self.rows)
                self.show_()

    def show_(self) -> None:
        while item := self.list.takeAt(0):
            if made := item.widget():
                made.deleteLater()
        words = self.search.text().lower().split()
        shown = 0
        for one in self.rows:
            if not clean_url(one["url"]):
                continue
            if not all(w in f"{one['title']} {one['url']} {one['folder']} {one['note']} {host(one['url'])}".lower() for w in words):
                continue
            shown += 1
            second = one["folder"] or host(one["url"])
            made = button(label_of(one)[:28] + (f"\n{second[:34]}" if second else ""), lambda key=one["id"]: self.pick(key), "nav")
            made.setMinimumHeight(46 if second else 34)
            mark(made, one["id"] == self.id)
            self.list.addWidget(made)
        self.list.addStretch(1)
        real = len([one for one in self.rows if clean_url(one["url"])])
        self.count.setText(f"{real} link{'' if real == 1 else 's'}")
        one = self.one()
        if one and clean_url(one["url"]) and not one["title"]:
            self.hint.setText(f"Saved. In lists it shows as {host(one['url']) or 'the address'}")
        elif one and not clean_url(one["url"]) and one["url"]:
            self.hint.setText("That does not look like a web address. Try example.com")
        else:
            self.hint.setText("Saved by itself. Open a browser bookmark file with From bookmarks" if real else "No links yet. New link adds the first one")

    def copy(self) -> None:
        self.keep()
        one = self.one()
        address = clean_url(one["url"]) if one else ""
        toast(self, f"Copied {address}" if address and _copy(address) else "Add a web address first")

    def open(self) -> None:
        self.keep()
        one = self.one()
        address = clean_url(one["url"]) if one else ""
        if not address or not QDesktopServices.openUrl(QUrl(address)):
            toast(self, "This one can't be opened. Check the address")

    def drop(self) -> None:
        if not (one := self.one()):
            return

        def gone() -> None:
            self.rows = [r for r in self.rows if r["id"] != one["id"]]
            write(self.rows)
            self.id = 0
            if self.rows:
                self.pick(self.rows[0]["id"])
            else:
                self.new()
            toast(self, "Link deleted")

        Ask(self, f"Delete {label_of(one)}?", "It is gone from your links.", [("Delete", gone), ("Keep it", None)])

    def bring(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "A bookmarks file", win.known_folder("Downloads"), "Bookmarks (*.html *.htm *.json)")
        if path:
            self.bring_file(path)

    def bring_file(self, path: str) -> None:
        try:
            new, found = import_file(self.rows, path)
        except (OSError, ValueError, json.JSONDecodeError):
            toast(self, "This file can't be read")
            return
        self.rows = read()
        if self.rows and not self.one():
            self.pick(self.rows[0]["id"])
        self.show_()
        toast(self, f"{new} new link{'' if new == 1 else 's'}" if new else "They are all here already" if found else "No links in that file")

    def save(self) -> None:
        self.keep()
        rows = [one for one in self.rows if clean_url(one["url"])]
        if not rows:
            toast(self, "There are no links to save yet")
            return
        start = os.path.join(win.known_folder("Documents"), "links.html")
        path, _ = QFileDialog.getSaveFileName(self, "Save your links", start, "Bookmarks (*.html);;JSON (*.json)")
        if not path:
            return
        as_json = path.lower().endswith(".json")
        if not path.lower().endswith((".html", ".htm", ".json")):
            path += ".json" if "json" in path.lower() else ".html"
        try:
            with open(path, "w", encoding="utf-8", newline="") as file:
                file.write(export_json(rows) if as_json or path.lower().endswith(".json") else export_html(rows))
        except OSError:
            toast(self, "That folder can't be written to")
            return
        toast(self, f"Saved {len(rows)} link{'' if len(rows) == 1 else 's'}")

    def keyPressEvent(self, a0: Any) -> None:
        from PyQt6.QtCore import Qt

        if a0.modifiers() & Qt.KeyboardModifier.ControlModifier and a0.key() == Qt.Key.Key_N:
            self.new()
        elif a0.modifiers() & Qt.KeyboardModifier.ControlModifier and a0.key() == Qt.Key.Key_F:
            self.search.setFocus()
            self.search.selectAll()
        else:
            super().keyPressEvent(a0)

    def closeEvent(self, a0: Any) -> None:
        self.keep()
        super().closeEvent(a0)
