"""NebulaMapper: which windows are on the bar and in Alt+Tab, and whether the bar can rest.

One set of rules for both, close to what Windows does itself. A window without a minimize button counts too: a game in
full screen has none. windows.json has the programs you always or never want to see."""

import json
import logging
import os
import time
from dataclasses import dataclass
from typing import Any

SHOW, HIDE, AUTO = "show", "hide", "auto"
ALWAYS = ["beat saber.exe"]  # until you change it in Settings > Open windows
STAND_IN = "Ghost"  # what Windows draws in front of a window that does not answer


@dataclass
class Facts:
    """What the rules look at."""

    top: bool = True
    visible: bool = True
    small: bool = False  # minimized
    width: int = 800
    height: int = 600
    full: bool = False  # covers its whole screen
    titled: bool = True
    process: str = ""
    kind: str = ""  # the class of the window
    shell: bool = False
    asleep: bool = False
    caption: bool = True
    minimizes: bool = True
    tool: bool = False
    app: bool = False
    untouchable: bool = False  # never gets the keyboard
    see_through: bool = False  # clicks go through it
    layered: bool = False
    owned: bool = False
    owner_shown: bool = False
    deleted: bool = False
    choice: str = AUTO


def decide(f: Facts) -> tuple[bool, str]:
    """Whether the window is shown, and why."""
    if not f.top:
        return False, "Part of another window"
    if not f.visible:
        return False, "Hidden by its program"
    if f.choice == HIDE:
        return False, "You switched it off"
    if f.shell:
        return False, "Part of Windows"
    if f.kind == STAND_IN:
        return False, "Stands in for a window that does not answer"
    if f.asleep:
        return False, "Not open yet, Windows only got it ready"
    big = f.small or f.full or (f.width >= 200 and f.height >= 150)
    if f.choice == SHOW and big:
        return True, "You always want to see it"
    if not f.small and (f.width <= 1 or f.height <= 1):
        return False, "Has no size"
    if f.tool:
        return False, "A small tool window"
    if f.deleted and not f.full:
        return False, "Its program does not want it on a taskbar"
    named = f.titled or (bool(f.process) and f.process.lower() != "explorer.exe" and big and (f.full or f.caption or f.app))
    if not named:
        return False, "Has no name"
    if f.app:
        return True, "Its program wants it on the taskbar"
    if f.untouchable:
        return False, "Can't be used, only looked at"
    if f.see_through and not f.caption:
        return False, "An overlay"
    if f.owned and (f.owner_shown or not (f.caption or f.full)):
        return False, "Belongs to another window"
    if f.minimizes or f.caption or f.full or f.small:
        return True, "An app window"
    if f.width >= 320 and f.height >= 200 and not f.layered:
        return True, "An app window without a frame"
    return False, "A popup"


# ------------------------------------------------ what you chose


def file() -> str:
    home = os.environ.get("YASB_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config", "yasb")
    return os.path.join(home, "nebula", "windows.json")


_choices: dict[str, str] = {}
_stamp: Any = 0
_looked = -10.0


def stamp() -> Any:
    """Changes when your choices change. Looks at the file at most once a second."""
    global _choices, _looked, _stamp
    now = time.monotonic()
    if now - _looked < 1:
        return _stamp
    _looked = now
    try:
        seen = os.stat(file())
        fresh: Any = (seen.st_mtime_ns, seen.st_size, seen.st_ino)
    except OSError:
        fresh = None
    if fresh != _stamp:
        _choices = read()
        _stamp = fresh
    return _stamp


def _patiently(work: Any) -> Any:
    """Windows refuses a file for a moment while the other program has it open."""
    for wait in (0.01, 0.03, 0.08, 0.2):
        try:
            return work()
        except PermissionError:
            time.sleep(wait)
    return work()


def _load() -> Any:
    with open(file(), encoding="utf-8-sig") as source:
        return json.load(source)


def read() -> dict[str, str]:
    try:
        data = _patiently(_load)
        return {str(name).lower(): what for what in (SHOW, HIDE) for name in data.get(what, [])}
    except FileNotFoundError:
        return dict.fromkeys(ALWAYS, SHOW)
    except OSError, ValueError, AttributeError, TypeError:
        return {}


def choose(process: str, what: str) -> None:
    """Always, never, or back to the rules."""
    global _looked
    now = read()
    now.pop(process.lower(), None)
    if what in (SHOW, HIDE):
        now[process.lower()] = what
    path = file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as target:
        json.dump({kind: sorted(n for n, w in now.items() if w == kind) for kind in (SHOW, HIDE)}, target, indent=2)
    _patiently(lambda: os.replace(path + ".new", path))
    _looked = -10.0


def choice(process: str | None) -> str:
    stamp()
    return _choices.get((process or "").lower(), AUTO)


# ------------------------------------------------ looking at a real window


_own: Any = None


def _user32() -> Any:
    """A copy of our own, because the shared one checks for other structures."""
    global _own
    if _own is None:
        import ctypes

        _own = ctypes.WinDLL("user32")
    return _own


def size(hwnd: int) -> tuple[int, int, bool]:
    """Width, height, and whether it covers its whole screen."""
    import ctypes
    from ctypes import wintypes

    class Monitor(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("all", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]

    user32 = _user32()
    r = wintypes.RECT()
    if not user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r)):
        return 0, 0, False
    from core.utils.win32.bindings.user32 import MonitorFromWindow

    info = Monitor()
    info.size = ctypes.sizeof(Monitor)
    full = False
    if user32.GetMonitorInfoW(wintypes.HANDLE(MonitorFromWindow(hwnd)), ctypes.byref(info)):
        m = info.all
        full = r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom
    return r.right - r.left, r.bottom - r.top, full


def glance(hwnd: int) -> tuple[Any, ...]:
    """Enough to see that a window that was passed over is still the same. Asks the program nothing."""
    from core.utils.win32.bindings.user32 import GetWindowLong, GetWindowTextLength, IsIconic

    return (GetWindowLong(hwnd, -16), GetWindowLong(hwnd, -20), GetWindowTextLength(hwnd), bool(IsIconic(hwnd)), size(hwnd))


def facts(window: Any) -> Facts:
    from ctypes import wintypes

    from core.utils.win32.bindings.user32 import GetAncestor, GetProp, GetWindow, GetWindowLong, IsIconic, IsWindow, IsWindowVisible

    hwnd = window.hwnd
    if not IsWindow(hwnd) or not IsWindowVisible(hwnd):
        return Facts(visible=False)
    style, more = GetWindowLong(hwnd, -16), GetWindowLong(hwnd, -20)
    owner = GetWindow(hwnd, 4)
    width, height, full = size(hwnd)
    owner_shown = False
    if owner and IsWindowVisible(owner):
        wide, high, _ = size(owner)
        owner_shown = (wide > 1 and high > 1) or bool(_user32().IsIconic(wintypes.HWND(owner)))
    try:
        deleted = bool(GetProp(hwnd, "ITaskList_Deleted"))
    except Exception:
        deleted = False
    process = window.process_name or ""
    return Facts(
        top=GetAncestor(hwnd, 2) == hwnd,
        small=bool(IsIconic(hwnd)),
        width=width,
        height=height,
        full=full,
        titled=not getattr(window, "untitled", False),
        process=process,
        kind=window.class_name or "",
        shell=process in window.DEFAULT_IGNORED_PROCESSES or window.class_name in window.DEFAULT_IGNORED_CLASSES or window._is_immersive_shell_window(),
        asleep=window._is_ghost_uwp_app(),
        caption=style & 0xC00000 == 0xC00000,
        minimizes=bool(style & 0x20000),
        tool=bool(more & 0x80),
        app=bool(more & 0x40000),
        untouchable=bool(more & 0x8000000),
        see_through=bool(more & 0x20),
        layered=bool(more & 0x80000),
        owned=bool(owner),
        owner_shown=owner_shown,
        deleted=deleted,
        choice=choice(process),
    )


def judge(window: Any) -> tuple[bool, str]:
    try:
        return decide(facts(window))
    except Exception:
        logging.debug("A window could not be judged", exc_info=True)
        return False, "Windows did not answer"


# ------------------------------------------------ resting while a game covers the bar

covered: dict[int, bool] = {}  # for each bar


def resting() -> bool:
    return bool(covered) and all(covered.values())


def pace() -> int:
    """How much slower the numbers on the bar are read right now."""
    return 3 if resting() else 1


def is_covered(bar: int) -> bool:
    """Whether the active window covers the screen this bar is on. Off when you switched resting off."""
    import winreg

    from core.utils.win32.bindings.user32 import GetClassName, GetForegroundWindow, IsIconic, MonitorFromWindow

    front = GetForegroundWindow()
    if not front or front == bar or IsIconic(front) or MonitorFromWindow(front) != MonitorFromWindow(bar) or not size(front)[2]:
        return False
    if GetClassName(front) in ("Progman", "WorkerW", "XamlExplorerHostIslandWindow", "Windows.UI.Core.CoreWindow"):
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\VioletTaskbar") as key:
            return winreg.QueryValueEx(key, "Rest")[0] != 0
    except OSError:
        return True
