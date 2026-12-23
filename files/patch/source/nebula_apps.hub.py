"""The part that is always there: it opens the apps and shows the Alt+Tab menu when the helper asks for it."""

import logging
import logging.handlers
import os
import sys
from collections.abc import Callable
from typing import Any
from urllib.parse import unquote

from PyQt6.QtCore import QAbstractNativeEventFilter, QTimer
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtWidgets import QApplication, QWidget

from nebula_apps import win
from nebula_apps.look import NebulaWindow, config_dir

log = logging.getLogger("nebula")
_open: dict[str, NebulaWindow] = {}
WM_COPYDATA, WM_QUERYENDSESSION = 0x4A, 0x11


def _make(name: str, rest: str) -> NebulaWindow:
    # Loaded when first used, so that the menu alone stays small
    if name == "files":
        from nebula_apps.files import Files

        return Files(rest)
    if name == "notepad":
        from nebula_apps.notepad import Notepad

        return Notepad(rest)
    if name == "calculator":
        from nebula_apps.calculator import Calculator

        return Calculator(rest)
    if name == "pictures":
        from nebula_apps.pictures import Pictures

        return Pictures(rest)
    if name == "tasks":
        from nebula_apps.tasks import Tasks

        return Tasks(rest)
    from nebula_apps.settings import Settings

    return Settings("theme" if name == "theme" else rest or "home")


def set_look(value: str) -> None:
    """One transparency for the bar, its popups and our windows. The status panel on the bar asks for this."""
    from nebula_apps import themes
    from nebula_apps.look import look

    try:
        share = min(1.0, max(0.05, float(value)))
    except ValueError:
        return
    look.windows = look.popups = share
    look.save()
    win.in_background(lambda: themes.apply(share))
    for window in _open.values():
        window.restyle()


def open_app(what: str) -> None:
    """what is the name of an app, and for some a page, folder or file behind it."""
    what = what.strip()
    if what.lower().startswith("nebula:"):  # a link, like nebula:tasks or nebula:settings%20sound
        what = unquote(what[7:].strip("/ ")) or "settings"
        # A website may use such a link too, so it can't open files, or folders on somebody else's PC
        if what.split(" ")[0].lower() not in ("settings", "theme", "files") or "\\\\" in what or "//" in what:
            what = what.split(" ")[0]
    name, _, rest = what.partition(" ")
    name, rest = name.lower(), rest.strip().strip('"')
    if name in ("alttab", "windows"):
        switcher().step(1, stay=True)
        return
    if name == "look":
        set_look(rest)
        return
    if name not in ("settings", "theme", "files", "notepad", "calculator", "tasks", "pictures"):
        # A file or folder on its own
        path = os.path.expandvars(what.strip().strip('"'))
        picture = path.lower().rsplit(".", 1)[-1] in ("png", "jpg", "jpeg", "gif", "bmp", "webp", "ico", "jfif")
        name, rest = ("files", path) if os.path.isdir(path) else ("pictures" if picture else "notepad", path) if os.path.isfile(path) else ("settings", "home")
    if name == "files" and rest:
        rest = os.path.normpath(os.path.expandvars(win.known_folder(rest) if rest.isalpha() and not os.path.isdir(rest) else rest))
        if not os.path.isdir(rest):
            rest = ""
    key = "settings" if name == "theme" else name
    window = _open.get(key)
    if window is not None:
        # One window per app. Asking again brings it to the front, on the page that was asked for.
        if key == "settings" and (name == "theme" or rest):
            window.go("theme" if name == "theme" else rest)  # type: ignore[attr-defined]
        elif key == "files" and rest:
            window.new_tab(rest)  # type: ignore[attr-defined]
        elif key == "pictures" and rest:
            window.leave(lambda: window.open_path(rest))  # type: ignore[attr-defined]
        elif key == "notepad" and rest:
            window.open_path(rest)  # type: ignore[attr-defined]
        window.come()
        return
    try:
        window = _make(name, rest)
    except Exception:
        log.exception("%s could not open", name)
        return
    _open[key] = window
    window.destroyed.connect(lambda *_: _open.pop(key, None))
    window.come()


_switcher: Any = None


def switcher() -> Any:
    global _switcher
    if _switcher is None:
        from nebula_apps.alttab import AltTab

        _switcher = AltTab()
    return _switcher


def _key(number: int) -> None:
    if number in (11, 12, 13):  # Win+E, Win+I and Ctrl+Shift+Esc, if chosen in the settings
        open_app({11: "files", 12: "settings", 13: "tasks"}[number])
        return
    menu = switcher()
    if 21 <= number <= 29:  # the number keys, while the menu is open
        menu.pick(number - 21)
        return
    actions: dict[int, Callable[[], None]] = {
        1: lambda: menu.step(1),
        2: lambda: menu.step(-1),
        3: menu.pick,
        4: menu.cancel,
        5: lambda: menu.row(-1),
        6: lambda: menu.row(1),
        7: menu.close_chosen,
        8: lambda: menu.step(1, same=True),
        9: lambda: menu.step(-1, same=True),
    }
    if number in actions:
        actions[number]()


class Ears(QAbstractNativeEventFilter):
    """Messages from the helper (keys) and from other copies of this program (what to open)."""

    def __init__(self, hub: int):
        super().__init__()
        self.hub = hub
        self.keys = win.key_message()

    def nativeEventFilter(self, eventType: Any, message: Any) -> tuple[bool, int]:  # type: ignore[override]
        try:
            note = win.wintypes.MSG.from_address(int(message))
            if note.message == self.keys and note.hWnd == self.hub:
                number = int(note.wParam)
                QTimer.singleShot(0, lambda: _key(number))
                return True, 0
            if note.message == WM_COPYDATA and note.hWnd == self.hub:
                text = win.read_note(note.lParam)
                if text == "quit":
                    QTimer.singleShot(0, _leave)
                elif text and text != "keep":
                    QTimer.singleShot(0, lambda: open_app(text))
                return True, 1
        except Exception:
            log.exception("A message could not be read")
        return False, 0


class Hub(QWidget):
    """A window nobody sees. Its title is how the others find it."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(win.HUB_TITLE)


def _leave() -> None:
    # Closing the windows lets the notepad keep what was not saved
    for window in list(_open.values()):
        if keep := getattr(window, "keep", None):
            keep()
        window.close()
    from nebula_apps import choices

    choices.finish()
    if app := QApplication.instance():
        app.quit()


def _notes() -> None:
    try:
        file = logging.handlers.RotatingFileHandler(os.path.join(config_dir(), "nebula-apps.log"), maxBytes=300_000, backupCount=1, encoding="utf-8", delay=True)
        file.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logging.basicConfig(level=logging.WARNING, handlers=[file])
    except OSError:
        pass

    def oops(kind: Any, error: Any, trace: Any) -> None:
        # Without this, one small mistake would close every window
        log.error("Something went wrong", exc_info=(kind, error, trace))

    sys.excepthook = oops


def _follow_wallpaper() -> None:
    """With "colors from my wallpaper" on, a new wallpaper brings a new theme."""
    from nebula_apps import themes
    from nebula_apps.look import look

    if not look.follow:
        return
    path = win.wallpaper()
    try:
        now = (path, os.path.getmtime(path))
    except OSError:
        return
    if _follow_wallpaper.last == now:  # type: ignore[attr-defined]
        return
    _follow_wallpaper.last = now  # type: ignore[attr-defined]
    colors = themes.from_picture(path)
    if colors and colors != tuple(look.colors):
        themes.use(colors, QApplication.instance())


_follow_wallpaper.last = None  # type: ignore[attr-defined]


def main(arguments: list[str]) -> int:
    _notes()
    if arguments[:1] == ["--apply"]:
        from nebula_apps import themes

        if len(arguments) > 3:  # after an update: your old folder, the config.yaml it was made from, the new version
            from nebula_apps import choices

            try:
                config, styles = (os.path.join(arguments[1], name) for name in ("config.yaml", "styles.css"))
                choices.keep_before(arguments[3], config, styles)
                choices.after_update(config, arguments[2])
            except Exception:
                log.exception("Your own settings could not be carried over")
        return 0 if themes.apply() else 1
    if arguments[:1] == ["--quit"]:
        win.send_to_hub("quit")
        return 0
    arguments = [os.path.abspath(a) if len(a) > 2 and os.path.exists(a) else a for a in arguments]
    wish = "keep" if arguments[:1] == ["--stay"] else " ".join(arguments) or "settings"
    if not win.only_one():
        import time

        # The first one may still be starting
        for _ in range(40):
            if win.send_to_hub(wish):
                return 0
            time.sleep(0.25)
        return 1
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("NebulaMapper")
    app.setStyle("Fusion")
    fonts = os.path.join(config_dir(), "nebula", "fonts")
    if os.path.isdir(fonts):
        for name in os.listdir(fonts):
            QFontDatabase.addApplicationFont(os.path.join(fonts, name))
    hub = Hub()
    ears = Ears(int(hub.winId()))
    app.installNativeEventFilter(ears)
    paper = QTimer()
    paper.setInterval(15000)
    paper.timeout.connect(_follow_wallpaper)
    paper.start()
    if wish == "keep":
        QTimer.singleShot(1500, lambda: switcher().winId())  # ready before the first Alt+Tab
    else:
        QTimer.singleShot(0, lambda: open_app(wish))
    return app.exec()
