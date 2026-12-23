"""The programs on this computer: their names, icons, and how to start them."""

import logging
import os
import re
import shlex
import shutil
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from PyQt6.QtCore import QSize
from PyQt6.QtGui import QIcon, QPixmap

log = logging.getLogger("nebula")


@dataclass
class Program:
    file: str
    id: str  # the file name without .desktop
    name: str
    command: str = ""
    icon: str = ""
    about: str = ""
    words: str = ""
    groups: tuple[str, ...] = ()
    window: str = ""  # StartupWMClass
    terminal: bool = False
    folder: str = ""
    actions: list[tuple[str, str]] = field(default_factory=list)
    kinds: tuple[str, ...] = ()
    shown: bool = True


def _places() -> list[str]:
    mine = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    rest = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    extra = ["/var/lib/flatpak/exports/share", os.path.expanduser("~/.local/share/flatpak/exports/share"), "/var/lib/snapd/desktop"]
    return list(dict.fromkeys(p.rstrip("/") for p in (mine, *rest, *extra) if p))


def _languages() -> list[str]:
    now = (os.environ.get("LC_MESSAGES") or os.environ.get("LC_ALL") or os.environ.get("LANG") or "").split(".")[0].split("@")[0]
    return [now, now.split("_")[0]] if now and now not in ("C", "POSIX") else []


def sections(path: str) -> dict[str, dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    now: dict[str, str] | None = None
    try:
        with open(path, encoding="utf-8", errors="replace") as file:
            for line in file:
                line = line.strip()
                if line.startswith("[") and line.endswith("]"):
                    now = found.setdefault(line[1:-1], {})
                elif now is not None and "=" in line and not line.startswith("#"):
                    key, _, value = line.partition("=")
                    now.setdefault(key.strip(), value.strip())
    except OSError:
        return {}
    speak = _languages()
    for part in found.values():
        for key in ("Name", "Comment", "Keywords", "GenericName"):
            for lang in reversed(speak):
                if value := part.get(f"{key}[{lang}]"):
                    part[key] = value
    return found


def read_file(path: str) -> dict[str, str]:
    return sections(path).get("Desktop Entry", {})


def _read(path: str, name: str) -> Program | None:
    parts = sections(path)
    facts = parts.get("Desktop Entry", {})
    if facts.get("Type", "Application") != "Application" or not facts.get("Name") or facts.get("Hidden", "").lower() == "true":
        return None
    if (wish := facts.get("TryExec")) and not (os.path.isfile(wish) if "/" in wish else shutil.which(wish)):
        return None
    desktop = set(os.environ.get("XDG_CURRENT_DESKTOP", "").split(":"))
    only = {d for d in facts.get("OnlyShowIn", "").split(";") if d}
    never = {d for d in facts.get("NotShowIn", "").split(";") if d}
    shown = facts.get("NoDisplay", "").lower() != "true" and not (only and not only & desktop) and not never & desktop
    actions = []
    for key in facts.get("Actions", "").split(";"):
        part = parts.get(f"Desktop Action {key}", {})
        if key and part.get("Name") and part.get("Exec"):
            actions.append((part["Name"], part["Exec"]))
    return Program(
        path,
        name,
        facts["Name"],
        facts.get("Exec", ""),
        facts.get("Icon", ""),
        facts.get("Comment") or facts.get("GenericName", ""),
        " ".join((facts.get("Keywords", "").replace(";", " "), facts.get("GenericName", ""), os.path.basename((facts.get("Exec", "") + " ").split(" ")[0]))),
        tuple(g for g in facts.get("Categories", "").split(";") if g),
        facts.get("StartupWMClass", ""),
        facts.get("Terminal", "").lower() == "true",
        facts.get("Path", ""),
        actions,
        tuple(k for k in facts.get("MimeType", "").split(";") if k),
        shown,
    )


_all: dict[str, Program] = {}
_stamp: tuple[Any, ...] = ()
_looked = 0.0
_lock = threading.RLock()


def every() -> dict[str, Program]:
    """All programs by their id. Looked up again when something was installed or removed."""
    global _all, _stamp, _looked
    with _lock:
        if _all and time.monotonic() - _looked < 3:
            return _all
        _looked = time.monotonic()
        folders = [os.path.join(p, "applications") if not p.endswith("/desktop") else os.path.join(p, "applications") for p in _places()]
        stamp = tuple(os.stat(f).st_mtime_ns if os.path.isdir(f) else 0 for f in folders)
        if stamp == _stamp and _all:
            return _all
        found: dict[str, Program] = {}
        seen: set[str] = set()
        for folder in folders:
            for place, _, names in os.walk(folder, followlinks=True):
                for name in names:
                    if not name.endswith(".desktop"):
                        continue
                    path = os.path.join(place, name)
                    key = os.path.relpath(path, folder).replace("/", "-")[:-8]
                    if key in seen:
                        continue
                    seen.add(key)
                    if program := _read(path, key):
                        found[key] = program
        _all, _stamp = found, stamp
        _matches.clear()
        return found


def shown() -> list[Program]:
    """Those for a menu. The same name twice is only there once."""
    names: dict[str, Program] = {}
    for program in every().values():
        if program.shown and program.command:
            names.setdefault(program.name.lower(), program)
    return sorted(names.values(), key=lambda p: p.name.lower())


def by_name(name: str) -> str:
    """The .desktop file of a program, from "Firefox", "firefox" or "firefox.desktop"."""
    low = name.strip().lower().removesuffix(".desktop").removesuffix(".exe")
    if not low:
        return ""
    for program in every().values():
        if low in (program.id.lower(), program.name.lower(), program.id.lower().rsplit(".", 1)[-1]):
            return program.file
    return ""


_matches: dict[tuple[str, int], Program | None] = {}


def of_window(window: Any) -> Program | None:
    """Which program a window belongs to."""
    key = (window.kind, window.process_pid)
    programs = every()
    if key in _matches:
        return _matches[key]
    found = _find(window.kind, window.process_pid, programs)
    if len(_matches) > 300:
        _matches.clear()
    _matches[key] = found
    return found


def _find(kind: str, pid: int, programs: dict[str, Program]) -> Program | None:
    low = kind.lower().removesuffix(".desktop")
    if low:
        for program in programs.values():
            if program.window and program.window.lower() == low:
                return program
        for program in programs.values():
            if program.id.lower() == low:
                return program
        for program in programs.values():
            if low == program.id.lower().rsplit(".", 1)[-1] or low == program.name.lower():
                return program
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as file:
            command = file.read().decode("utf-8", "replace").split("\0")
        # Flatpak and Steam say it in the environment
        with open(f"/proc/{pid}/environ", "rb") as file:
            env = file.read().decode("utf-8", "replace").split("\0")
    except OSError:
        command, env = [], []
    for line in env:
        if line.startswith("FLATPAK_ID=") and line[11:] in programs:
            return programs[line[11:]]
        if line.startswith("GIO_LAUNCHED_DESKTOP_FILE=") and f"GIO_LAUNCHED_DESKTOP_FILE_PID={pid}" in env:
            path = line[26:]
            for program in programs.values():
                if program.file == path:
                    return program
        if line.startswith("SteamAppId=") and line[11:].isdigit():
            for program in programs.values():
                if f"rungameid/{line[11:]}" in program.command:
                    return program
    names = {os.path.basename(c) for c in command[:2] if c and not c.startswith("-")} - {"python3", "python", "bash", "sh", "java", "electron", ""}
    for program in programs.values():
        first = _words(program.command)
        if first and os.path.basename(first[0]) in names and os.path.basename(first[0]) not in ("flatpak", "env", "snap"):
            return program
    return None


def _words(command: str) -> list[str]:
    try:
        return shlex.split(command)
    except ValueError:
        return command.split()


def launch(program: Program, command: str = "", files: list[str] | None = None) -> None:
    from nebula_apps import win

    parts: list[str] = []
    for word in _words(command or program.command):
        if word in ("%f", "%F", "%u", "%U"):
            parts += (files or [])[: 1 if word in ("%f", "%u") else None]
        elif word == "%i":
            parts += ["--icon", program.icon] if program.icon else []
        elif word == "%c":
            parts.append(program.name)
        elif word == "%k":
            parts.append(program.file)
        else:
            parts.append(re.sub(r"%([a-zA-Z%])", lambda m: "%" if m[1] == "%" else (files or [""])[0] if m[1] in "fu" else "", word))
    if not parts:
        return
    if program.terminal:
        win.terminal(program.folder, shlex.join(parts))
    elif not win.start(parts, program.folder or None):
        from nebula_apps import hub

        hub.card.emit(f"{program.name} did not start", "Its command is " + program.command[:120])


def start_file(path: str, files: list[str] | None = None) -> None:
    name = os.path.basename(path).removesuffix(".desktop")
    program = next((p for p in every().values() if p.file == path), None) or _read(path, name)
    if program:
        launch(program, files=files)


# ------------------------------------------------ icons

_icons: dict[str, QIcon] = {}


def theme_ready() -> None:
    """Qt only knows the icon theme of the desktop when it was told."""
    from nebula_apps import win
    from nebula_bar.desk import session_name

    QIcon.setThemeSearchPaths(list(dict.fromkeys([*QIcon.themeSearchPaths(), *(os.path.join(p, "icons") for p in _places()), os.path.expanduser("~/.icons"), "/usr/share/pixmaps"])))
    kind, name = session_name(), ""
    if kind == "kde":
        for tool in ("kreadconfig6", "kreadconfig5"):
            if shutil.which(tool) and (name := win.quiet(tool, "--group", "Icons", "--key", "Theme", "--default", "breeze", timeout=4).strip()):
                break
    elif kind == "xfce":
        name = win.quiet("xfconf-query", "-c", "xsettings", "-p", "/Net/IconThemeName", timeout=4).strip()
    elif kind == "cinnamon":
        name = str(win.setting("org.cinnamon.desktop.interface", "icon-theme") or "")
    elif kind == "mate":
        name = str(win.setting("org.mate.interface", "icon-theme") or "")
    name = name or str(win.setting("org.gnome.desktop.interface", "icon-theme") or "")
    there = [n for n in (name, "Papirus", "breeze", "Yaru", "Adwaita", "hicolor") if n and any(os.path.isfile(os.path.join(p, n, "index.theme")) for p in QIcon.themeSearchPaths())]
    if there:
        QIcon.setThemeName(there[0])
        QIcon.setFallbackThemeName("hicolor" if there[0] != "hicolor" else "Adwaita")
    QIcon.setFallbackSearchPaths(["/usr/share/pixmaps", *(os.path.join(p, "pixmaps") for p in _places())])


def named(name: str) -> QIcon:
    """An icon by its name in the theme or by its file."""
    if name in _icons:
        return _icons[name]
    made = QIcon()
    if name.startswith("/"):
        made = QIcon(name)
    elif name:
        made = QIcon.fromTheme(name)
        if made.isNull():
            made = QIcon.fromTheme(re.sub(r"\.(png|svg|xpm)$", "", name))
        if made.isNull():
            for place in _places():
                for end in (".svg", ".png", ".xpm"):
                    for path in (os.path.join(place, "pixmaps", name + end), os.path.join(place, "icons", name + end), os.path.join(place, "icons/hicolor/scalable/apps", name + end), *(os.path.join(place, f"icons/hicolor/{s}x{s}/apps", name + end) for s in (512, 256, 128, 96, 64, 48, 32))):
                        if made.isNull() and os.path.isfile(path):
                            made = QIcon(path)
    if len(_icons) > 600:
        _icons.clear()
    _icons[name] = made
    return made


def _letter(name: str) -> QIcon:
    """A tile with the first letter, for what has no icon."""
    from nebula_apps.look import app_badge

    key = "letter:" + name[:1].upper()
    if key not in _icons:
        _icons[key] = app_badge(name[:1].upper() or "?")
    return _icons[key]


def icon_for(program: Program | None, name: str = "") -> QIcon:
    if program:
        if program.id.startswith("nebula-") and program.icon.startswith("/"):
            return QIcon(program.icon)
        made = named(program.icon)
        if not made.isNull() and made.availableSizes() + [QSize(1, 1)]:
            if not made.pixmap(QSize(32, 32)).isNull():
                return made
        name = program.name
    return _letter(name or "?")


def icon_of(window: Any) -> QIcon:
    """The icon of a window: of its program, else the one it brings along."""
    from nebula_bar.desk import desk

    program = of_window(window)
    if program:
        made = named(program.icon)
        if not made.isNull() and not made.pixmap(QSize(32, 32)).isNull():
            return made
    if own := desk().icon(window):
        return own
    made = named(window.kind.lower())
    return made if not made.isNull() else icon_for(program, window.kind or window.title)


def forget_icons() -> None:
    _icons.clear()


def picture(icon: QIcon, size: int, much: float) -> QPixmap:
    made = icon.pixmap(QSize(size, size), much)
    if not made.isNull() and max(made.width(), made.height()) < size * much * 0.95:
        from PyQt6.QtCore import Qt

        made = made.scaled(round(size * much), round(size * much), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        made.setDevicePixelRatio(much)
    return made


# ------------------------------------------------ opening a file with another program


def for_file(path: str) -> list[Program]:
    from nebula_apps import win

    kind = win.quiet("xdg-mime", "query", "filetype", path, timeout=6).strip()
    general = {"text": "text/plain"}.get(kind.split("/")[0], "")
    best = win.quiet("xdg-mime", "query", "default", kind, timeout=6).strip().removesuffix(".desktop") if kind else ""
    fits = [p for p in every().values() if p.command and (kind in p.kinds or general and general in p.kinds)]
    return sorted({p.name: p for p in fits}.values(), key=lambda p: (p.id != best, p.name.lower()))


def choose_for(path: str) -> None:
    """A small menu at the mouse with the programs that know this kind of file."""
    from nebula_apps.look import style
    from PyQt6.QtGui import QCursor
    from PyQt6.QtWidgets import QFileDialog, QMenu

    menu = QMenu()
    menu.setStyleSheet(style())
    for program in for_file(path)[:14]:
        menu.addAction(icon_for(program), program.name).triggered.connect(lambda _=False, p=program: launch(p, files=[path]))  # type: ignore[union-attr]
    menu.addSeparator()

    def other() -> None:
        from nebula_apps import win

        found, _ = QFileDialog.getOpenFileName(None, "Which program?", "/usr/bin")
        if found:
            win.start([found, path])

    menu.addAction("Another program...").triggered.connect(lambda _=False: other())  # type: ignore[union-attr]
    menu.exec(QCursor.pos())
