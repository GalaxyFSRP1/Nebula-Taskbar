"""Your phone and this PC, over your own Wi-Fi: scan the code, and send files, pictures and text both ways.

The phone only needs its browser. The page has a long secret name that is new each time, and it is gone when the window closes.
The web server is our own, because the one of Python is not in the Python that comes with YASB."""

import json
import logging
import os
import re
import shutil
import socket
import threading
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import quote, unquote, urlsplit

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import qr, win
from nebula_apps.look import NebulaWindow, button, label, look

log = logging.getLogger("nebula")
REST = 30 * 60  # seconds without anybody, then it ends by itself
MOST_TEXT = 200_000


def address() -> str:
    """This PC on your own network. Nothing is sent for that: it only asks which way would be taken."""
    for there in ("192.168.255.254", "10.255.255.254", "8.8.8.8"):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
            try:
                line.connect((there, 9))
                found = str(line.getsockname()[0])
            except OSError:
                continue
        if not found.startswith(("127.", "0.")):
            return found
    return ""


def clean(name: str) -> str:
    """A file name from somewhere else, so that it can only be a name, and one that Windows and Linux both take."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f\u200e\u200f\u202a-\u202e\u2066-\u2069]', "_", name.replace("\\", "/").rsplit("/", 1)[-1]).strip(" .")
    stem, dot, end = name.rpartition(".")
    name = f"{(stem if dot else name)[:120].rstrip(' .')}{dot + end[:20] if dot else ''}"
    if not name or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name):
        name = "From phone" + ("_" + name if name else "")
    return name


def free_place(folder: str, name: str) -> tuple[str, Any]:
    """Opens a new file that was not there before, and says where it is."""
    stem, end = os.path.splitext(name)
    for number in range(1, 10_000):
        path = os.path.join(folder, name if number == 1 else f"{stem} ({number}){end}")
        try:
            return path, open(path, "xb")
        except FileExistsError:
            continue
    raise OSError("no free name")


def size_words(size: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1000 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "bytes" or size >= 10 else f"{size:.1f} {unit}"
        size /= 1024
    return ""


class Share:
    """The small web server. news(kind, text) is called from its threads."""

    def __init__(self, news: Callable[[str, str], None]):
        self.news = news
        self.secret = os.urandom(6).hex()
        self.files: list[str] = []
        self.text = ""
        self.last = time.monotonic()
        self.busy = 0
        self.on = True
        self.seats = threading.BoundedSemaphore(24)  # so that nobody can fill the PC with connections
        self.door = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        for port in (8765, 8766, 8767, 0):
            try:
                self.door.bind(("0.0.0.0", port))
                break
            except OSError:
                if not port:
                    raise
        self.door.listen(16)
        self.door.settimeout(0.5)
        self.port = int(self.door.getsockname()[1])
        threading.Thread(target=self._wait, daemon=True).start()

    def link(self) -> str:
        here = address()
        return f"http://{here}:{self.port}/{self.secret}/" if here else ""

    def stop(self) -> None:
        self.on = False

    def _wait(self) -> None:
        while self.on:
            try:
                line, _ = self.door.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            if not self.seats.acquire(blocking=False):
                line.close()
                continue
            threading.Thread(target=self._serve, args=(line,), daemon=True).start()
        self.door.close()

    def _serve(self, line: socket.socket) -> None:
        try:
            line.settimeout(40)
            with line, line.makefile("rb") as read:
                _Answer(self, line, read).answer()
        except (OSError, ValueError):
            log.info("The phone went away", exc_info=True)
        except Exception:
            log.exception("The phone got no answer")
        finally:
            self.seats.release()


WORDS = {200: "OK", 404: "Not Found", 500: "Server Error", 507: "Insufficient Storage"}


class _Answer:
    """One question of the phone. Every one gets a line of its own, which keeps this simple."""

    def __init__(self, here: Share, line: socket.socket, read: Any):
        self.here, self.line, self.read = here, line, read

    def answer(self) -> None:
        first = self.read.readline(4096).decode("latin-1").split()
        heads: dict[str, str] = {}
        for _ in range(101):
            line = self.read.readline(8192)
            if line in (b"\r\n", b"\n", b""):
                break
            name, _, value = line.decode("latin-1").partition(":")
            heads[name.strip().lower()] = value.strip()
        else:
            return
        if len(first) != 3 or not first[2].startswith("HTTP/1"):
            return
        self.only_head = first[0] == "HEAD"
        parts = first[1].partition("?")[0].split("/")
        if len(parts) < 2 or parts[1] != self.here.secret or not self.here.on:
            self._say(404)
            return
        self.here.last = time.monotonic()
        if first[0] in ("GET", "HEAD"):
            self._get(parts[2:])
        elif first[0] == "POST":
            self._post(parts[2:], heads)
        else:
            self._say(404)

    def _head(self, code: int, size: int, kind: str, *more: str) -> None:
        lines = [
            f"HTTP/1.1 {code} {WORDS[code]}", f"Content-Type: {kind}", f"Content-Length: {size}", "Connection: close", "Cache-Control: no-store", "Referrer-Policy: no-referrer", "X-Content-Type-Options: nosniff",
            "Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'", *more,
        ]  # fmt: skip
        self.line.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))

    def _say(self, code: int, body: bytes = b"", kind: str = "text/plain; charset=utf-8") -> None:
        self._head(code, len(body), kind)
        if body and not getattr(self, "only_head", False):
            self.line.sendall(body)

    def _get(self, part: list[str]) -> None:
        if part in ([], [""]):
            self.here.news("came", "")
            self._say(200, page().encode(), "text/html; charset=utf-8")
        elif part == ["list"]:
            files = [{"at": i, "name": os.path.basename(p), "size": size_words(os.path.getsize(p))} for i, p in enumerate(self.here.files) if p and os.path.isfile(p)]
            self._say(200, json.dumps({"files": files, "text": self.here.text}).encode(), "application/json")
        elif len(part) == 3 and part[0] == "file" and part[1].isdecimal() and int(part[1]) < len(self.here.files):
            self._send(self.here.files[int(part[1])])
        else:
            self._say(404)

    def _send(self, path: str) -> None:
        try:
            file = open(path, "rb")
        except OSError:
            self._say(404)
            return
        with file:
            size = os.fstat(file.fileno()).st_size
            self._head(200, size, "application/octet-stream", "Content-Disposition: attachment; filename*=UTF-8''" + quote(os.path.basename(path), safe=""))
            if self.only_head:
                return
            self.here.busy += 1
            try:
                left = size
                while left and self.here.on and (some := file.read(min(left, 256 * 1024))):
                    self.line.sendall(some)
                    left -= len(some)
                    self.here.last = time.monotonic()
            finally:
                self.here.busy -= 1
        if not left:
            self.here.news("sent", os.path.basename(path))

    def _post(self, part: list[str], heads: dict[str, str]) -> None:
        length = heads.get("content-length", "")
        # A page on another website can't send this one without asking first, and it never gets a yes
        if heads.get("x-nebula") != "1" or not length.isdecimal():
            self._say(404)
            return
        size = int(length)
        if part == ["text"] and size <= MOST_TEXT:
            text = self.read.read(size).decode("utf-8", "replace").replace("\0", "").strip()
            if text:
                self.here.news("text", text)
            self._say(200, b"ok")
        elif len(part) == 2 and part[0] == "up":
            self._take(clean(unquote(part[1], errors="replace")), size)
        else:
            self._say(404)

    def _take(self, name: str, size: int) -> None:
        folder = win.known_folder("Downloads")
        try:
            os.makedirs(folder, exist_ok=True)
            if shutil.disk_usage(folder).free < size + 200_000_000:
                self._say(507, b"The PC has no room for that.")
                return
            path, file = free_place(folder, name)
        except OSError:
            log.warning("Nothing can be saved in %s", folder, exc_info=True)
            self._say(500, b"The PC could not save it.")
            return
        self.here.busy += 1
        left = size
        try:
            with file:
                while left and self.here.on:
                    some = self.read.read1(min(left, 256 * 1024))
                    if not some:
                        break
                    file.write(some)
                    left -= len(some)
                    self.here.last = time.monotonic()
        except OSError:
            log.info("A file from the phone stopped halfway", exc_info=True)
            left = left or 1
        finally:
            self.here.busy -= 1
        if left:
            os.unlink(path)  # never half a file
            return
        self.here.news("got", path)
        self._say(200, b"ok")


def page() -> str:
    """What the phone shows. Everything is in it, so it loads nothing from the internet."""
    a, b, c = look.colors
    name = "".join(c for c in socket.gethostname() if c.isalnum() or c in "-_. ") or "Your PC"
    return PAGE.replace("{A}", a).replace("{B}", b).replace("{C}", c).replace("{NAME}", name)


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>NebulaMapper</title><style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;color:#eef2ff;font:16px system-ui,sans-serif;background:radial-gradient(120vw 70vh at 0 0,{A}44,transparent),radial-gradient(120vw 70vh at 100% 100%,{C}3c,transparent),#050816;padding:22px 16px 60px}
main{max-width:560px;margin:auto}h1{font-size:23px;margin:0 0 4px}p{color:#a9b3d4;margin:0 0 18px;font-size:14px}h2{font-size:15px;margin:0 0 10px}
section{background:#0b1030b8;border:1px solid {A}55;border-radius:16px;padding:16px;margin:0 0 14px}
.go{display:block;width:100%;border:0;border-radius:12px;padding:15px;color:#fff;font:700 16px system-ui,sans-serif;text-align:center;background:linear-gradient(100deg,{A},{B},{C})}
textarea{width:100%;min-height:84px;border-radius:12px;border:1px solid {A}55;background:#050816;color:#fff;font:16px system-ui,sans-serif;padding:11px;margin:0 0 10px;resize:vertical}
a.file{display:flex;gap:10px;justify-content:space-between;color:#fff;text-decoration:none;padding:13px 12px;border-radius:11px;background:#151d47;margin:0 0 8px}a.file b{overflow-wrap:anywhere;font-weight:600}a.file span{color:#a9b3d4;white-space:nowrap;font-size:14px}
.bar{height:8px;border-radius:5px;background:#151d47;margin:6px 0 10px;overflow:hidden}.bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,{A},{C})}.row{font-size:14px;overflow-wrap:anywhere}#text{white-space:pre-wrap;overflow-wrap:anywhere;background:#050816;border-radius:11px;padding:11px;user-select:all;-webkit-user-select:all}[hidden]{display:none!important}
</style></head><body><main><h1>{NAME}</h1><p id="state">Connected. Keep this page open while something is on its way.</p>
<section><h2>To the PC</h2><input type="file" id="pick" multiple hidden><button class="go" id="send">Pick photos or files</button><div id="ups" style="margin-top:12px"></div></section>
<section><h2>Text or a link to the PC</h2><textarea id="words" placeholder="It is copied there, ready to paste"></textarea><button class="go" id="say">Send</button></section>
<section id="from" hidden><h2>From the PC</h2><div id="files"></div><div id="text" hidden></div></section></main><script>
const $=i=>document.getElementById(i),head={"X-Nebula":"1"};let queue=[],busy=false,seen="";
$("send").onclick=()=>$("pick").click();
$("pick").onchange=()=>{for(const f of $("pick").files){const row=document.createElement("div");row.className="row";const t=document.createElement("span");t.textContent=f.name;const bar=document.createElement("div");bar.className="bar";const i=document.createElement("i");bar.append(i);row.append(t,bar);$("ups").prepend(row);queue.push([f,t,i])}$("pick").value="";next()};
function next(){if(busy||!queue.length)return;busy=true;const [f,t,i]=queue.shift(),x=new XMLHttpRequest();x.open("POST","up/"+encodeURIComponent(f.name));x.setRequestHeader("X-Nebula","1");
x.upload.onprogress=e=>{if(e.lengthComputable)i.style.width=100*e.loaded/e.total+"%"};const end=w=>{t.textContent=f.name+": "+w;busy=false;next()};
x.onload=()=>{if(x.status==200)i.style.width="100%";end(x.status==200?"is on the PC":(x.responseText||"did not work"))};x.onerror=()=>end("did not work");x.send(f)}
$("say").onclick=async()=>{const w=$("words").value.trim();if(!w)return;try{const r=await fetch("text",{method:"POST",headers:head,body:w});$("say").textContent=r.ok?"It is on the PC":"That did not work";if(r.ok)$("words").value=""}catch{$("say").textContent="That did not work"}setTimeout(()=>$("say").textContent="Send",1800)};
async function look(){try{const r=await fetch("list");if(!r.ok)throw 0;const raw=await r.text();$("state").textContent="Connected. Keep this page open while something is on its way.";if(raw!=seen){seen=raw;const d=JSON.parse(raw);$("files").replaceChildren(...d.files.map(f=>{const a=document.createElement("a");a.className="file";a.href="file/"+f.at+"/"+encodeURIComponent(f.name);const b=document.createElement("b"),s=document.createElement("span");b.textContent=f.name;s.textContent=f.size;a.append(b,s);return a}));$("text").textContent=d.text;$("text").hidden=!d.text;$("from").hidden=!d.text&&!d.files.length}}catch{$("state").textContent="The PC does not answer. Is its window still open?"}setTimeout(look,2500)}look();
</script></body></html>"""


class Phone(NebulaWindow):
    app_name, app_code = "Phone", "\ue8ea"
    news = pyqtSignal(str, str)

    def __init__(self) -> None:
        super().__init__("Phone", (720, 500), (640, 440))
        self.setAcceptDrops(True)
        self.news.connect(self._news)
        self.share: Share | None = None
        whole = QHBoxLayout()
        whole.setContentsMargins(20, 10, 20, 18)
        whole.setSpacing(22)
        self.body.addLayout(whole, 1)

        left = QVBoxLayout()
        left.setSpacing(10)
        self.view = QLabel()
        self.view.setFixedSize(264, 264)
        self.view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.view)
        self.state = label("", "title", True)
        self.state.setFixedWidth(264)
        left.addWidget(self.state)
        self.where = label("", "dim", True)
        self.where.setFixedWidth(264)
        self.where.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        left.addWidget(self.where)
        left.addStretch(1)
        whole.addLayout(left)

        right = QVBoxLayout()
        right.setSpacing(8)
        right.addWidget(label("For the phone", "h2"))
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(button("Pick files", self._pick, "main"))
        row.addWidget(button("What I copied", self._copied, tip="Files or text from the clipboard"))
        row.addWidget(button("From the shelf", self._shelf))
        row.addStretch(1)
        right.addLayout(row)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right.addWidget(self.scroll, 1)
        self.got: list[tuple[str, str]] = []
        whole.addLayout(right, 1)
        self.tick = QTimer(self)
        self.tick.setInterval(5000)
        self.tick.timeout.connect(self._rest)
        self.start()

    def start(self) -> None:
        old = self.share
        try:
            self.share = Share(self.news.emit)
        except OSError:
            log.warning("The page for the phone can't be made", exc_info=True)
            self.share = None
        if old:
            if self.share:
                self.share.files, self.share.text = old.files, old.text
            old.stop()
        link = self.share.link() if self.share else ""
        if not link:
            self._off("There is no network. Connect this PC to the Wi-Fi of your phone, then try again.")
            return
        code = qr.make(link)
        if code:
            self.view.setPixmap(_pixmap(code))
        self.state.setText("Scan it with the camera of your phone")
        self.where.setText(f"Both have to be on the same Wi-Fi. Or type it: {link}" + ("" if win.LINUX else "\nIf Windows asks, allow it for private networks."))
        self.tick.start()
        self.fill()

    def _off(self, why: str) -> None:
        self.tick.stop()
        if self.share:
            self.share.stop()
        self.view.clear()
        self.state.setText(why)
        self.where.setText("")
        self.fill()

    def _rest(self) -> None:
        if self.share and not self.share.busy and time.monotonic() - self.share.last > REST:
            self._off("It was quiet for half an hour, so the page is closed.")

    def fill(self) -> None:
        inside = QWidget()
        column = QVBoxLayout(inside)
        column.setContentsMargins(0, 2, 8, 2)
        column.setSpacing(6)
        if self.share is None or not self.share.on:
            row = QHBoxLayout()
            row.addWidget(button("Start again", self.start, "main"))
            row.addStretch(1)
            column.addLayout(row)
        share = self.share
        if share:
            for path in filter(None, share.files):
                column.addWidget(self._line("\ue8a5", os.path.basename(path), "", "\ue8bb", lambda path=path: self._drop(path), "Take it back"))
            if share.text:
                column.addWidget(self._line("\ue8d2", " ".join(share.text.split())[:300], "", "\ue8bb", self._no_text, "Take it back"))
            if not any(share.files) and not share.text:
                column.addWidget(label("Nothing yet. Drop files here, and the phone can download them.", "dim", True))
        if self.got:
            column.addSpacing(8)
            column.addWidget(label("From the phone", "h2"))
        for kind, what in reversed(self.got[-60:]):
            if kind == "got":
                column.addWidget(self._line("\ue896", os.path.basename(what), "In your Downloads", "\ue838", lambda what=what: self._show(what), "Show the folder", lambda what=what: self._open(what)))
            else:
                column.addWidget(self._line("\ue8d2", " ".join(what.split())[:300], "Copied", "\ue8c8", lambda what=what: _copy(what), "Copy it again"))
        column.addStretch(1)
        self.scroll.setWidget(inside)

    def _line(self, sign: str, name: str, more: str, tool: str, act: Callable[[], Any], tip: str, open_it: Callable[[], Any] | None = None) -> QWidget:
        from PyQt6.QtWidgets import QFrame

        made = QFrame()
        made.setObjectName("tile")
        row = QHBoxLayout(made)
        row.setContentsMargins(11, 7, 7, 7)
        row.setSpacing(9)
        row.addWidget(label(sign, "icon"))
        words = QVBoxLayout()
        words.setSpacing(0)
        first = label("", "")
        first.setText(first.fontMetrics().elidedText(name, Qt.TextElideMode.ElideMiddle, 215))
        first.setToolTip(name)
        words.addWidget(first)
        if more:
            words.addWidget(label(more, "dim"))
        row.addLayout(words, 1)
        if open_it:
            row.addWidget(button("Open", open_it))
        row.addWidget(button(tool, act, "tool", tip))
        return made

    # ---- what goes to the phone

    def give(self, paths: list[str]) -> None:
        if not self.share:
            return
        folders = [p for p in paths if os.path.isdir(p)]
        for path in paths:
            if os.path.isfile(path) and path not in self.share.files:
                self.share.files.append(path)
        self.share.last = time.monotonic()
        self.fill()
        if folders:
            from nebula_apps.look import toast

            toast(self, "Folders can't be sent. Pick the files in it.")

    def _pick(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "For the phone", os.path.expanduser("~"))
        self.give(paths)

    def _copied(self) -> None:
        board = QApplication.clipboard()
        data = board.mimeData() if board else None
        paths = [u.toLocalFile() for u in data.urls() if u.isLocalFile()] if data and data.hasUrls() else []
        if paths:
            self.give(paths)
        elif data and data.text().strip() and self.share:
            self.share.text = data.text().strip()[:MOST_TEXT]
            self.fill()

    def _shelf(self) -> None:
        from nebula_apps import shelf

        self.give([i["what"] for i in shelf.read() if i["kind"] == "file"])

    def _drop(self, path: str) -> None:
        if self.share and path in self.share.files:
            # The others keep their numbers, because the phone may be loading one now
            self.share.files[self.share.files.index(path)] = ""
        self.fill()

    def _no_text(self) -> None:
        if self.share:
            self.share.text = ""
        self.fill()

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()

    def dropEvent(self, a0: Any) -> None:
        a0.acceptProposedAction()
        self.give([u.toLocalFile() for u in a0.mimeData().urls() if u.isLocalFile()])

    # ---- what comes from it

    def _news(self, kind: str, what: str) -> None:
        if kind == "came":
            self.state.setText("Your phone is connected")
            return
        if kind == "sent":
            self.state.setText(f"The phone has {what}")
            return
        self.got.append((kind, what))
        if kind == "text":
            _copy(what)
        self.fill()
        if not self.isActiveWindow():
            from nebula_apps import hub

            hub.card.emit("From your phone", os.path.basename(what) + " is in your Downloads" if kind == "got" else "Text is copied. Paste it with Ctrl+V.")

    @staticmethod
    def _open(path: str) -> None:
        """Pictures and text in our own apps. Anything else only shows its folder: it came from another device."""
        from nebula_apps.hub import open_app

        if path.lower().rsplit(".", 1)[-1] in ("png", "jpg", "jpeg", "gif", "bmp", "webp", "jfif", "txt", "md"):
            open_app(path)
        else:
            open_app("files " + os.path.dirname(path))

    @staticmethod
    def _show(path: str) -> None:
        from nebula_apps.hub import open_app

        open_app("files " + os.path.dirname(path))

    def closeEvent(self, a0: Any) -> None:
        super().closeEvent(a0)
        if a0.isAccepted():
            self.tick.stop()
            if self.share:
                self.share.stop()


def _pixmap(code: list[list[bool]]) -> Any:
    from PyQt6.QtGui import QPixmap

    return QPixmap.fromImage(qr.picture(code, 8)).scaled(264, 264, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


def _copy(text: str) -> None:
    if board := QApplication.clipboard():
        board.setText(text)
