"""Win+R in our look: a program, a folder, a website or one of our apps."""

import os
import re
import shlex
import shutil
from typing import Any

from PyQt6.QtCore import QEvent, QRect, Qt
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import art, button, label, look, paint_back, read_json, style, write_json

# The short names people know, and what we have for them. With .exe behind it you get the one of Windows.
OURS = {"mspaint": "paint", "paint": "paint", "calc": "calculator", "calculator": "calculator", "notepad": "notepad", "taskmgr": "tasks", "explorer": "files", "files": "files", "control": "settings", "settings": "settings", "charmap": "emoji", "stikynot": "notes", "notes": "notes", "calendar": "calendar", "clock": "clock", "music": "music", "wmplayer": "music", "soundrecorder": "recorder", "recorder": "recorder", "fonts": "fonts", "magnify": "zoom", "snippingtool": "shot", "cleanmgr": "space", "space": "space", "msinfo32": "settings system", "winver": "settings system", "apps": "apps", "terminal": "terminal", "theme": "theme", "pictures": "pictures", "phone": "phone", "weather": "weather", "news": "news", "todo": "todo", "games": "games", "graph": "calculator graph", "learn": "learn", "diary": "diary", "pdf": "pdf", "ideas": "ideas", "mindmap": "ideas", "recipes": "recipes", "tidy": "tidy", "birthdays": "birthdays", "contacts": "contacts", "contact": "contacts", "links": "links", "link": "links", "bookmarks": "links", "bookmark": "links", "reading": "links", "stash": "stash", "inventory": "stash", "warranty": "stash", "quick": "quick", "connection": "connection", "ping": "connection", "beats": "beats", "plans": "plans", "board": "plans", "backup": "backup", "journal": "diary", "sounds": "sounds", "chess": "games chess", "wallpaper": "walls", "walls": "walls", "convert": "convert", "resize": "convert", "password": "passwords", "passwords": "passwords", "tip": "calculator pay", "money": "money", "work": "work", "invoice": "work bills", "prices": "prices", "compare": "compare", "standby": "do standby", "layouts": "layouts"}  # fmt: skip


def run(line: str, admin: bool = False) -> str:
    """Starts it. The answer says what went wrong, or nothing."""
    from nebula_apps.hub import open_app

    line = os.path.expandvars(os.path.expanduser(line.strip()))
    plain = line.strip('"')
    if not plain:
        return "Type something first."
    if line.lower() in OURS and not admin:
        open_app(OURS[line.lower()])
        return ""
    if os.path.isdir(plain):
        open_app(f'files "{plain}"')
        return ""
    if re.match(r"(https?://|www\.)\S+$", plain, re.I) or re.fullmatch(r"[\w-]+(\.[\w-]+)*\.(com|org|net|io|dev|de|gg|tv|co|uk|app)(/\S*)?", plain, re.I):
        win.open_it(plain if "://" in plain else "https://" + plain)
        return ""
    if os.path.isfile(plain) or re.match(r"[a-z][a-z0-9+.-]{2,}:", plain, re.I):
        win.open_it(plain, verb="runas" if admin else "open")
        return ""
    if win.LINUX:
        try:
            words = shlex.split(line)
        except ValueError:
            return "A quotation mark is missing."
        if not shutil.which(words[0]):
            return f"There is no program called {words[0]}."
        win.start(words)
        return ""
    found = re.match(r'"([^"]+)"\s*(.*)|(\S+)\s*(.*)', line)
    program, rest = (found[1] or found[3], found[2] or found[4] or "") if found else (line, "")
    import ctypes

    ask = ctypes.windll.shell32.ShellExecuteW
    ask.restype = ctypes.c_ssize_t
    code = ask(None, "runas" if admin else "open", ctypes.c_wchar_p(program), ctypes.c_wchar_p(rest or None), ctypes.c_wchar_p(os.path.expanduser("~")), 1)
    return "" if code > 32 or code == 5 and admin else f"{program} was not found."


class Box(QWidget):
    now: "Box | None" = None

    def __init__(self) -> None:
        super().__init__(None, win.TOOL | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        Box.now = self
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Run")
        self.setStyleSheet(style())
        self.setFixedSize(520, 164)
        self.before = [str(x) for x in read_json(art("run.json"), [])][:40]
        self.at = -1
        whole = QVBoxLayout(self)
        whole.setContentsMargins(18, 14, 18, 14)
        whole.setSpacing(9)
        whole.addWidget(label("Run", "big"))
        self.line = QLineEdit(self.before[0] if self.before else "")
        self.line.setPlaceholderText("A program, folder, file or website")
        self.line.selectAll()
        self.line.installEventFilter(self)
        whole.addWidget(self.line)
        foot = QHBoxLayout()
        self.said = label("Up and down: what you ran before", "dim")
        foot.addWidget(self.said, 1)
        if not win.LINUX:
            foot.addWidget(button("As administrator", lambda: self.go(True), "", "Ctrl+Shift+Enter"))
        foot.addWidget(button("Run", self.go, "main", "Enter"))
        whole.addLayout(foot)
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        room = screen.availableGeometry() if screen else QRect(0, 0, 1900, 1000)
        self.move(room.left() + 24, room.bottom() - self.height() - 24)

    def come(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        win.to_front(int(self.winId()))
        self.line.setFocus()

    def go(self, admin: bool = False) -> None:
        line = self.line.text().strip()
        wrong = run(line, admin)
        if wrong:
            self.said.setText(wrong)
            return
        write_json(art("run.json"), [line, *(x for x in self.before if x != line)][:40])
        self.close()

    def eventFilter(self, a0: Any, a1: Any) -> bool:
        if a0 is self.line and a1.type() == QEvent.Type.KeyPress:
            key = a1.key()
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                keys = Qt.KeyboardModifier
                self.go(bool(a1.modifiers() & keys.ControlModifier and a1.modifiers() & keys.ShiftModifier) and not win.LINUX)
                return True
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down) and self.before:
                self.at = max(0, min(len(self.before) - 1, self.at + (1 if key == Qt.Key.Key_Up else -1)))
                self.line.setText(self.before[self.at])
                return True
        return super().eventFilter(a0, a1)

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Escape:
            self.close()

    def closeEvent(self, a0: Any) -> None:
        if Box.now is self:
            Box.now = None
        super().closeEvent(a0)

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, max(0.92, look.popups), 12, "panel-small.png")


def toggle() -> None:
    if Box.now:
        Box.now.close()
    else:
        Box().come()
