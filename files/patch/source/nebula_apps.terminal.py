"""A terminal in our look: as many tabs as you want, each in its own folder. What needs a whole terminal opens in the real one."""

import os
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QHBoxLayout, QMenu, QStackedWidget

from nebula_apps import win
from nebula_apps.console import Console
from nebula_apps.look import NebulaWindow, Tabs, art, button, read_json, toast, write_json

LINES = (
    ("My addresses in the network", "ip -brief address" if win.LINUX else "ipconfig"),
    ("Is the internet there?", "ping -c 4 1.1.1.1" if win.LINUX else "ping 1.1.1.1"),
    ("About this PC", "uname -a" if win.LINUX else "systeminfo"),
    ("What waits for a connection", "ss -tuln" if win.LINUX else "netstat -ano"),
    ("Update all programs", "flatpak update -y" if win.LINUX else "winget upgrade --all"),
    ("Space on the drives", "df -h" if win.LINUX else "wmic logicaldisk get caption,freespace,size"),
)
if not win.LINUX:
    LINES = LINES[:-1] + (("Space on the drives", "powershell -NoProfile -Command \"Get-PSDrive -PSProvider FileSystem | Format-Table Name,Used,Free\""), ("Names of websites anew", "ipconfig /flushdns"))


class Terminal(NebulaWindow):
    app_name, app_code = "Terminal", "\ue756"

    def __init__(self, folder: str = ""):
        super().__init__("Terminal", (940, 600), (560, 320))
        self.title.hide()
        self.tabs = Tabs(self.close_tab)
        self.tabs.currentChanged.connect(self._turned)
        self.tools.addWidget(self.tabs)
        self.tools.addWidget(button("\ue710", self.new, "tool", "New tab (Ctrl+T)"))
        self.tools.addWidget(button("\ue70d", self._menu, "tool", "Ready-made lines"))
        self.stack = QStackedWidget()
        room = QHBoxLayout()
        room.setContentsMargins(12, 2, 12, 12)
        room.addWidget(self.stack)
        self.body.addLayout(room, 1)
        self.places: list[str] = []
        for keys, action in (("Ctrl+T", self.new), ("Ctrl+W", lambda: self.close_tab(self.tabs.currentIndex())), ("Ctrl+Tab", lambda: self._next(1)), ("Ctrl+Shift+Tab", lambda: self._next(-1))):
            QShortcut(QKeySequence(keys), self, action)
        self.new(folder)

    def new(self, folder: str = "") -> None:
        folder = folder if folder and os.path.isdir(folder) else (self.places[self.tabs.currentIndex()] if self.places else os.path.expanduser("~"))
        made: list[Console] = []

        def index() -> int:
            return self.stack.indexOf(made[0]) if made else len(self.places) - 1

        def go(path: str) -> None:
            self.places[index()] = path
            self.tabs.setTabText(index(), os.path.basename(path.rstrip("\\/")) or path)
            made[0].moved()

        def outside(line: str) -> None:
            if not win.open_shell(self.places[index()], "", line):
                toast(self, "No terminal was found")

        self.places.append(folder)
        console = Console(lambda: self.places[index()], go, outside, lambda: self.close_tab(index()))
        made.append(console)
        console.before = [str(line) for line in read_json(art("terminal.json"), [])][-200:]
        console.at = len(console.before)
        self.stack.addWidget(console)
        self.tabs.add(os.path.basename(folder.rstrip("\\/")) or folder)
        self.tabs.setCurrentIndex(self.tabs.count() - 1)
        self._turned(self.tabs.currentIndex())

    def go(self, folder: str) -> None:
        self.new(folder)

    def _turned(self, index: int) -> None:
        if 0 <= index < self.stack.count():
            self.stack.setCurrentIndex(index)
            self.stack.currentWidget().line.setFocus()  # type: ignore[union-attr]

    def _next(self, by: int) -> None:
        self.tabs.setCurrentIndex((self.tabs.currentIndex() + by) % self.tabs.count())

    def _menu(self) -> None:
        menu = QMenu(self)
        console: Any = self.stack.currentWidget()
        for title, line in LINES:
            menu.addAction(title, lambda line=line: console.run(line))
        menu.addSeparator()
        for kind, title in win.shells():
            menu.addAction(f"Open {title}", lambda kind=kind: win.open_shell(self.places[self.tabs.currentIndex()], kind))
        menu.exec(self.mapToGlobal(self.top.geometry().bottomLeft()))

    def _remember(self, console: Any) -> None:
        write_json(art("terminal.json"), console.before[-200:])

    def close_tab(self, index: int) -> None:
        console: Any = self.stack.widget(index)
        if console is None:
            return
        self._remember(console)
        console.end()
        if self.tabs.count() == 1:
            self.close()
            return
        self.stack.removeWidget(console)
        console.deleteLater()
        del self.places[index]
        self.tabs.removeTab(index)
        self._turned(self.tabs.currentIndex())

    def showEvent(self, a0: Any) -> None:
        super().showEvent(a0)
        self._turned(self.tabs.currentIndex())

    def closeEvent(self, a0: Any) -> None:
        if self.stack.count():
            self._remember(self.stack.currentWidget())
        for index in range(self.stack.count()):
            self.stack.widget(index).end()  # type: ignore[union-attr]
        super().closeEvent(a0)

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Escape:
            self._turned(self.tabs.currentIndex())
