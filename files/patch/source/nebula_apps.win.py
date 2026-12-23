"""Everything that talks to Windows itself. The rest of the apps only use the functions in here."""

import ctypes
import logging
import os
import subprocess
import threading
import winreg
from collections.abc import Callable
from ctypes import wintypes
from typing import Any

log = logging.getLogger("nebula")

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
user32.SendMessageTimeoutW.restype = LRESULT
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
user32.SystemParametersInfoW.restype = wintypes.BOOL
user32.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
user32.IsHungAppWindow.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsWindow.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetSystemMetrics.argtypes = [ctypes.c_int]

HKCU = winreg.HKEY_CURRENT_USER
HKLM = winreg.HKEY_LOCAL_MACHINE
OWN_KEY = r"Software\VioletTaskbar"
ADVANCED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
HUB_TITLE = "NebulaAppsHub"


# ------------------------------------------------ registry


def reg_get(path: str, name: str, default: Any = None, root: int = HKCU) -> Any:
    try:
        with winreg.OpenKey(root, path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return default


def reg_set(path: str, name: str, value: Any, root: int = HKCU) -> None:
    kind = winreg.REG_DWORD if isinstance(value, int) else winreg.REG_BINARY if isinstance(value, bytes) else winreg.REG_SZ
    with winreg.CreateKeyEx(root, path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, name, 0, kind, value)


def reg_delete(path: str, name: str, root: int = HKCU) -> None:
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, name)
    except OSError:
        pass


def reg_values(path: str, root: int = HKCU, wow: int = 0) -> list[tuple[str, Any]]:
    found = []
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_READ | wow) as key:
            while True:
                name, value, _ = winreg.EnumValue(key, len(found))
                found.append((name, value))
    except OSError:
        return found


def reg_children(path: str, root: int, wow: int = 0) -> list[tuple[str, dict[str, Any]]]:
    names = []
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_READ | wow) as key:
            while True:
                names.append(winreg.EnumKey(key, len(names)))
    except OSError:
        pass
    return [(name, dict(reg_values(path + "\\" + name, root, wow))) for name in names]


def tell(what: str) -> None:
    """Lets open programs know that a setting changed. Never waits for a program that hangs."""

    def run() -> None:
        text = ctypes.create_unicode_buffer(what)
        user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, ctypes.addressof(text), 2, 1000, None)

    threading.Thread(target=run, daemon=True).start()


def tell_folders() -> None:
    """Makes open File Explorer windows and the desktop show the new view settings."""
    shell32.SHChangeNotify(0x08000000, 0, None, None)
    tell("ShellState")


# ------------------------------------------------ settings kept by Windows itself (SystemParametersInfo)


def spi_number(action: int) -> int:
    value = ctypes.c_uint(0)
    user32.SystemParametersInfoW(action, 0, ctypes.byref(value), 0)
    return value.value


def spi_set(read: int, write: int, value: int) -> None:
    """Some of these take the value in one place and some in the other, so check that it worked."""
    for param, pointer in ((0, ctypes.c_void_p(value)), (value, None)):
        user32.SystemParametersInfoW(write, param, pointer, 3)
        if spi_number(read) == value:
            return


def spi_param(write: int, value: int) -> None:
    user32.SystemParametersInfoW(write, value, None, 3)


def precise_pointer() -> bool:
    data = (ctypes.c_int * 3)()
    user32.SystemParametersInfoW(3, 0, data, 0)
    return data[2] != 0


def set_precise_pointer(on: bool) -> None:
    data = (ctypes.c_int * 3)(*((6, 10, 1) if on else (0, 0, 0)))
    user32.SystemParametersInfoW(4, 0, data, 3)


class _Keys(ctypes.Structure):  # STICKYKEYS and TOGGLEKEYS look the same
    _fields_ = [("size", wintypes.UINT), ("flags", wintypes.DWORD)]


def key_help(read: int) -> int:
    data = _Keys(ctypes.sizeof(_Keys), 0)
    user32.SystemParametersInfoW(read, data.size, ctypes.byref(data), 0)
    return data.flags


def set_key_help(read: int, bit: int, on: bool) -> None:
    data = _Keys(ctypes.sizeof(_Keys), 0)
    user32.SystemParametersInfoW(read, data.size, ctypes.byref(data), 0)
    data.flags = data.flags | bit if on else data.flags & ~bit
    user32.SystemParametersInfoW(read + 1, data.size, ctypes.byref(data), 3)


def metric(index: int) -> int:
    return user32.GetSystemMetrics(index)


def double_click_time() -> int:
    return user32.GetDoubleClickTime()


def wallpaper() -> str:
    text = ctypes.create_unicode_buffer(520)
    user32.SystemParametersInfoW(0x73, 520, text, 0)
    return text.value


def set_wallpaper(path: str) -> None:
    user32.SystemParametersInfoW(0x14, 0, ctypes.c_wchar_p(path), 3)


def toggle_desktop_icons() -> None:
    def find(parent: int | None) -> int | None:
        return user32.FindWindowExW(parent, None, "SHELLDLL_DefView", None)

    view = find(user32.FindWindowW("Progman", None))
    worker = None
    while not view:
        worker = user32.FindWindowExW(None, worker, "WorkerW", None)
        if not worker:
            return
        view = find(worker)
    user32.SendMessageTimeoutW(view, 0x111, 0x7402, 0, 2, 1000, None)


# ------------------------------------------------ screens


class DEVMODE(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmPositionX", wintypes.LONG),
        ("dmPositionY", wintypes.LONG),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", wintypes.SHORT),
        ("dmDuplex", wintypes.SHORT),
        ("dmYResolution", wintypes.SHORT),
        ("dmTTOption", wintypes.SHORT),
        ("dmCollate", wintypes.SHORT),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("rest", wintypes.DWORD * 8),
    ]


user32.EnumDisplaySettingsW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(DEVMODE)]
user32.ChangeDisplaySettingsExW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(DEVMODE), wintypes.HWND, wintypes.DWORD, ctypes.c_void_p]


def screen_mode(device: str) -> tuple[int, int, int]:
    mode = DEVMODE()
    mode.dmSize = ctypes.sizeof(DEVMODE)
    user32.EnumDisplaySettingsW(device, 0xFFFFFFFF, ctypes.byref(mode))
    return mode.dmPelsWidth, mode.dmPelsHeight, mode.dmDisplayFrequency


def screen_modes(device: str) -> list[tuple[int, int, int]]:
    found = set()
    mode = DEVMODE()
    mode.dmSize = ctypes.sizeof(DEVMODE)
    index = 0
    while user32.EnumDisplaySettingsW(device, index, ctypes.byref(mode)):
        index += 1
        if mode.dmBitsPerPel == 32 and mode.dmPelsWidth >= 1024:
            found.add((mode.dmPelsWidth, mode.dmPelsHeight, mode.dmDisplayFrequency))
    return sorted(found, reverse=True)


def set_screen_mode(device: str, width: int, height: int, rate: int) -> bool:
    mode = DEVMODE()
    mode.dmSize = ctypes.sizeof(DEVMODE)
    user32.EnumDisplaySettingsW(device, 0xFFFFFFFF, ctypes.byref(mode))
    mode.dmPelsWidth, mode.dmPelsHeight, mode.dmDisplayFrequency = width, height, rate
    mode.dmFields = 0x80000 | 0x100000 | 0x400000
    if user32.ChangeDisplaySettingsExW(device, ctypes.byref(mode), None, 2, None) != 0:  # 2: only try
        return False
    return user32.ChangeDisplaySettingsExW(device, ctypes.byref(mode), None, 1, None) == 0  # 1: and remember


# ------------------------------------------------ programs


def open_it(what: str, arguments: str = "", verb: str = "open", folder: str | None = None) -> None:
    def run() -> None:
        ctypes.windll.ole32.CoInitialize(None)
        answer = ctypes.WinDLL("shell32").ShellExecuteW(None, ctypes.c_wchar_p(verb), ctypes.c_wchar_p(what), ctypes.c_wchar_p(arguments or None), ctypes.c_wchar_p(folder), 1)
        if answer <= 32:
            log.warning("Could not open %s (%s)", what, answer)

    threading.Thread(target=run, daemon=True).start()


def properties(path: str) -> None:
    shell32.SHObjectProperties(None, 2, ctypes.c_wchar_p(path), None)


def quiet(*command: str, timeout: float = 20) -> str:
    """Runs one of Windows' own small tools without a window and returns what it says."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=timeout, creationflags=0x08000000, stdin=subprocess.DEVNULL)
        return done.stdout or ""
    except (OSError, subprocess.SubprocessError) as error:
        log.warning("%s did not work: %s", command[0], error)
        return ""


def installed_apps() -> list[dict[str, str]]:
    base = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    found: dict[str, dict[str, str]] = {}
    for root, wow in ((HKLM, winreg.KEY_WOW64_64KEY), (HKLM, winreg.KEY_WOW64_32KEY), (HKCU, 0)):
        for _, item in reg_children(base, root, wow):
            name = str(item.get("DisplayName") or "").strip()
            remove = str(item.get("UninstallString") or "").strip()
            if not name or not remove or item.get("SystemComponent") == 1 or item.get("ParentKeyName"):
                continue
            size = item.get("EstimatedSize")
            found[name.lower()] = {
                "name": name,
                "maker": str(item.get("Publisher") or ""),
                "version": str(item.get("DisplayVersion") or ""),
                "size": f"{size / 1024:.0f} MB" if isinstance(size, int) and size > 1024 else "",
                "remove": remove,
            }
    return sorted(found.values(), key=lambda app: app["name"].lower())


def run_uninstaller(command: str) -> None:
    """The app's own uninstaller, which asks before it removes anything."""
    if command.lower().startswith("msiexec"):
        open_it("msiexec.exe", command.split(None, 1)[1].replace("/I", "/X") if " " in command else "")
        return
    if command.startswith('"'):
        program, _, rest = command[1:].partition('"')
    else:
        end = command.lower().find(".exe")
        program, rest = (command[: end + 4], command[end + 4 :]) if end > 0 else (command, "")
    open_it(program, rest.strip())


def update_state() -> dict[str, str]:
    """What the updater did last. "mine" is the installed version, or empty when there is no updater."""
    home = os.path.join(os.environ.get("LOCALAPPDATA", ""), "VioletTaskbar")
    state = {"mine": ""}
    try:
        with open(os.path.join(home, "app", "files", "version.txt"), encoding="utf-8-sig") as file:
            state["mine"] = file.read().strip()
        with open(os.path.join(home, "update", "state.txt"), encoding="utf-8-sig") as file:
            state.update(line.rstrip("\r\n").split("=", 1) for line in file if "=" in line)
    except OSError:
        pass  # not checked yet
    return state


def start_updater(*what: str) -> "subprocess.Popen[bytes]":
    """Runs update.ps1 without a window. It goes on when the update closes this program."""
    home = os.path.join(os.environ.get("LOCALAPPDATA", ""), "VioletTaskbar")
    shell = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    script = os.path.join(home, "app", "files", "update.ps1")
    command = [shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", script, *what]
    return subprocess.Popen(command, cwd=home, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def startup_apps() -> list[tuple[str, str, bool, bool]]:
    """Name, command, on, and whether you may change it without admin rights."""
    apps = []
    for root in (HKCU, HKLM):
        marks = dict(reg_values(APPROVED, root))
        for name, command in reg_values(RUN_KEY, root):
            mark = marks.get(name)
            apps.append((name, str(command), not (isinstance(mark, bytes) and mark and mark[0] & 1), root == HKCU))
    return sorted(apps, key=lambda app: app[0].lower())


def set_startup(name: str, on: bool) -> None:
    reg_set(APPROVED, name, bytes([2 if on else 3]) + bytes(11))


def radios() -> list[tuple[str, bool]]:
    """Wi-Fi and Bluetooth, and whether they are on."""
    import asyncio

    from winrt.windows.devices.radios import Radio, RadioState

    async def read() -> list[tuple[str, bool]]:
        return [(radio.name, radio.state == RadioState.ON) for radio in await Radio.get_radios_async()]

    return asyncio.run(read())


def set_radio(name: str, on: bool) -> None:
    import asyncio

    from winrt.windows.devices.radios import Radio, RadioState

    async def write() -> None:
        await Radio.request_access_async()
        for radio in await Radio.get_radios_async():
            if radio.name == name:
                await radio.set_state_async(RadioState.ON if on else RadioState.OFF)

    asyncio.run(write())


# ------------------------------------------------ files


class _FileJob(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("func", wintypes.UINT),
        ("source", ctypes.c_void_p),
        ("target", ctypes.c_void_p),
        ("flags", wintypes.WORD),
        ("aborted", wintypes.BOOL),
        ("names", ctypes.c_void_p),
        ("title", wintypes.LPCWSTR),
    ]


def file_job(kind: str, sources: list[str], target: str | None = None, recycle: bool = True) -> None:
    """Copy, move or delete with Windows' own window for progress and questions. Deleting uses the recycle bin."""
    ctypes.windll.ole32.OleInitialize(None)
    first = ctypes.create_unicode_buffer("\0".join(sources) + "\0")
    second = ctypes.create_unicode_buffer((target or "") + "\0")
    job = _FileJob()
    job.func = {"move": 1, "copy": 2, "delete": 3}[kind]
    job.source = ctypes.addressof(first)
    job.target = ctypes.addressof(second) if target else None
    job.flags = 0x200  # makes missing folders without asking
    if kind == "delete" and recycle:
        job.flags |= 0x40 | 0x4000  # recycle bin, and a warning if something does not fit in it
    if kind == "copy" and target and all(os.path.normcase(os.path.dirname(s)) == os.path.normcase(target) for s in sources):
        job.flags |= 0x8  # a copy next to the original gets a new name
    code = shell32.SHFileOperationW(ctypes.byref(job))
    if code and not job.aborted:
        log.warning("%s gave code %s", kind, code)


class _Bin(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("size", ctypes.c_longlong), ("count", ctypes.c_longlong)]


def recycle_bin() -> tuple[int, int]:
    """Bytes and number of things in the recycle bin."""
    facts = _Bin(ctypes.sizeof(_Bin))
    if ctypes.WinDLL("shell32").SHQueryRecycleBinW(None, ctypes.byref(facts)):
        return 0, 0
    return facts.size, facts.count


def empty_recycle_bin() -> None:
    ctypes.WinDLL("shell32").SHEmptyRecycleBinW(None, None, 7)  # no question, no window, no sound


def start_command(command: str) -> None:
    """Starts what is written in the list of startup apps."""
    subprocess.Popen(os.path.expandvars(command), creationflags=getattr(subprocess, "DETACHED_PROCESS", 0), close_fds=True)


def beep() -> None:
    import winsound

    winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS | winsound.SND_ASYNC)


def drives() -> list[tuple[str, str, int, int]]:
    """Letter, name, total and free bytes of every drive that is ready."""
    found = []
    mask = kernel32.GetLogicalDrives()
    for index in range(26):
        if not mask & (1 << index):
            continue
        letter = f"{chr(65 + index)}:"
        total, free = ctypes.c_ulonglong(), ctypes.c_ulonglong()
        if not kernel32.GetDiskFreeSpaceExW(ctypes.c_wchar_p(letter + "\\"), None, ctypes.byref(total), ctypes.byref(free)):
            continue
        name = ctypes.create_unicode_buffer(261)
        kernel32.GetVolumeInformationW(ctypes.c_wchar_p(letter + "\\"), name, 261, None, None, None, None, 0)
        found.append((letter, name.value, total.value, free.value))
    return found


def known_folder(name: str) -> str:
    """Desktop, Documents and the others, also when OneDrive moved them."""
    name = name.capitalize()
    key = {"Documents": "Personal", "Pictures": "My Pictures", "Music": "My Music", "Videos": "My Video", "Downloads": "{374DE290-123F-4565-9164-39C4925E467B}"}.get(name, name)
    path = reg_get(r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders", key)
    return os.path.expandvars(str(path)) if path else os.path.join(os.path.expanduser("~"), name)


def is_hidden(entry: os.stat_result) -> bool:
    return bool(getattr(entry, "st_file_attributes", 0) & 6)


# ------------------------------------------------ windows


class _Input(ctypes.Structure):
    class _Mouse(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

    _fields_ = [("type", wintypes.DWORD), ("mouse", _Mouse)]


def to_front(hwnd: int) -> None:
    """Windows only lets the program that got the last input change the active window. An empty input does that."""
    try:
        if user32.IsHungAppWindow(wintypes.HWND(hwnd)):
            stand_in = user32.GhostWindowFromHungWindow
            stand_in.argtypes, stand_in.restype = [wintypes.HWND], wintypes.HWND
            hwnd = stand_in(hwnd) or hwnd
    except AttributeError:
        pass  # Windows does not promise that this function stays
    empty = _Input()
    user32.SendInput(1, ctypes.byref(empty), ctypes.sizeof(_Input))
    if user32.IsIconic(hwnd):
        user32.ShowWindowAsync(hwnd, 9)
    user32.SetForegroundWindow(hwnd)
    here = user32.GetForegroundWindow()
    if here and here != hwnd and not user32.IsHungAppWindow(here):
        # It did not work, so ask again as if we were the active program
        theirs, ours = user32.GetWindowThreadProcessId(here, None), kernel32.GetCurrentThreadId()
        if theirs != ours and user32.AttachThreadInput(ours, theirs, True):
            user32.SetForegroundWindow(hwnd)
            user32.AttachThreadInput(ours, theirs, False)
    if user32.GetForegroundWindow() != hwnd and not user32.IsIconic(hwnd):
        # The active program does not answer, like a game that waits for its debug console. Windows' own Alt+Tab way.
        user32.SwitchToThisWindow(wintypes.HWND(hwnd), True)


def active_window() -> int:
    return user32.GetForegroundWindow() or 0


def _cloak(hwnd: int) -> int:
    """0 for a window you can see, 2 when Windows hides it because it is on another desktop."""
    from core.utils.win32.bindings.dwmapi import DwmGetWindowAttribute

    value = ctypes.c_uint(0)
    return value.value if DwmGetWindowAttribute(int(hwnd), 14, ctypes.byref(value), 4) == 0 else 0


def _desktops() -> tuple[dict[bytes, int], bytes]:
    """The number of each desktop, and the one you are on."""
    where = r"Software\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops"
    ids = reg_get(where, "VirtualDesktopIDs", b"")
    ids = ids if isinstance(ids, bytes) else b""
    now = reg_get(where, "CurrentVirtualDesktop", b"")
    return {ids[i : i + 16]: i // 16 + 1 for i in range(0, len(ids) - 15, 16)}, now if isinstance(now, bytes) else b""


def _desktop_of(hwnd: int) -> bytes:
    from core.utils.win32.bindings.ole32 import create_com_object
    from core.utils.win32.bindings.shell32 import CLSID_VirtualDesktopManager, IVirtualDesktopManager
    from core.widgets.services.taskbar.application_window import ApplicationWindow

    try:
        if ApplicationWindow._vdm is None:
            ApplicationWindow._vdm = create_com_object(CLSID_VirtualDesktopManager, IVirtualDesktopManager, 1)
        manager: Any = ApplicationWindow._vdm
        return bytes(manager.GetWindowDesktopId(int(hwnd))) if manager else b""
    except Exception:
        return b""


def app_windows(everywhere: bool = False) -> list[Any]:
    """The windows Alt+Tab shows, the last used one first. everywhere: those on other desktops too.
    Each has desktop (its number, 0 for this one), small (minimized) and stuck (does not answer)."""
    from core.utils.win32.bindings.user32 import enum_windows
    from core.widgets.services.taskbar.application_window import ApplicationWindow

    found: list[Any] = []
    numbers: dict[bytes, int] = {}
    if everywhere:
        numbers, _ = _desktops()
    for hwnd in enum_windows():
        if not user32.IsWindowVisible(wintypes.HWND(hwnd)):
            continue
        cloak = _cloak(hwnd)
        if cloak and not (everywhere and cloak == 2):
            continue
        window: Any = ApplicationWindow(hwnd)
        if not window.is_taskbar_window():
            continue
        window.desktop = 0
        if cloak:
            window.desktop = numbers.get(_desktop_of(hwnd), 0)
            if not window.desktop:
                continue  # hidden for another reason
        window.small = bool(user32.IsIconic(wintypes.HWND(hwnd)))
        window.stuck = bool(user32.IsHungAppWindow(wintypes.HWND(hwnd)))
        found.append(window)
    # A game with a debug console: the game comes first, wherever its console was
    result: list[Any] = []
    for window in found:
        if window in result:
            continue
        if window.class_name in ("ConsoleWindowClass", "PseudoConsoleWindow"):
            result += [w for w in found if w.process_pid == window.process_pid and w.class_name != window.class_name and w not in result]
        result.append(window)
    return result


def window_report() -> list[tuple[str, str, bool, str, str]]:
    """Every window that is really there: title, program, whether it is shown, why, and what you chose."""
    from core.utils import nebula_windows
    from core.utils.win32.bindings.user32 import enum_windows
    from core.widgets.services.taskbar.application_window import ApplicationWindow

    found = []
    for hwnd in enum_windows():
        if not user32.IsWindowVisible(wintypes.HWND(hwnd)) or _cloak(hwnd) not in (0, 2):
            continue
        window = ApplicationWindow(hwnd)
        process = window.process_name or ""
        width, height, _ = nebula_windows.size(hwnd)
        if process.lower() in ("yasb.exe", "textinputhost.exe") or min(width, height) < 2:
            continue
        shown, why = nebula_windows.judge(window)
        if why in ("Part of Windows", "Not open yet, Windows only got it ready"):
            continue
        found.append((window.title or window.class_name or "?", process, shown, why, nebula_windows.choice(process)))
    return found


def window_choices() -> dict[str, str]:
    from core.utils import nebula_windows

    return nebula_windows.read()


def choose_window(process: str, what: str) -> None:
    from core.utils import nebula_windows

    nebula_windows.choose(process, what)


def close_window(hwnd: int) -> None:
    user32.PostMessageW(hwnd, 0x112, 0xF060, 0)


def minimize_window(hwnd: int) -> None:
    user32.PostMessageW(hwnd, 0x112, 0xF020, 0)


def above_all(hwnd: int) -> None:
    """Over every other window, without taking the keyboard from the active one."""
    user32.SetWindowPos(wintypes.HWND(hwnd), wintypes.HWND(-1), 0, 0, 0, 0, 0x0013)


def on_top(hwnd: int, on: bool) -> None:
    """Keeps one of our windows over the others, or lets it go."""
    user32.SetWindowPos(wintypes.HWND(hwnd), wintypes.HWND(-1 if on else -2), 0, 0, 0, 0, 0x0013)


def full_screen() -> str:
    """The program that fills a whole screen right now, like "game.exe". Empty when there is none."""
    import psutil

    front = user32.GetForegroundWindow()
    if not front or user32.IsIconic(front):
        return ""
    name = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(front, name, 256)
    if name.value in ("Progman", "WorkerW", "XamlExplorerHostIslandWindow", "Windows.UI.Core.CoreWindow", "Shell_TrayWnd"):
        return ""
    try:
        from core.utils import nebula_windows

        if not nebula_windows.size(front)[2]:
            return ""
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(front, ctypes.byref(owner))
        if owner.value == os.getpid():
            return ""
        return psutil.Process(owner.value).name().lower()
    except (psutil.Error, OSError):
        return ""


def glass(hwnd: int) -> None:
    from core.utils.win32.backdrop import enable_blur

    enable_blur(hwnd, True, True, "normal", "None")


def app_icon(hwnd: int, size: int, dpr: float) -> Any:
    from core.utils.icons.service import IconService, WindowIcon

    return IconService.instance().get_icon(WindowIcon(hwnd), size, dpr)


def set_app_id(hwnd: int, name: str) -> None:
    """Gives each of our apps its own icon on the bar."""
    try:
        import comtypes
        from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

        class Key(ctypes.Structure):
            _pack_ = 4
            _layout_ = "ms"
            _fields_ = [("id", GUID), ("pid", wintypes.DWORD)]

        class Value(ctypes.Structure):
            _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort), ("text", ctypes.c_wchar_p), ("more", ctypes.c_void_p)]

        class Store(IUnknown):
            _iid_ = GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
            _methods_ = [
                COMMETHOD([], HRESULT, "GetCount", (["in"], ctypes.c_void_p, "count")),
                COMMETHOD([], HRESULT, "GetAt", (["in"], wintypes.DWORD, "index"), (["in"], ctypes.c_void_p, "key")),
                COMMETHOD([], HRESULT, "GetValue", (["in"], ctypes.c_void_p, "key"), (["in"], ctypes.c_void_p, "value")),
                COMMETHOD([], HRESULT, "SetValue", (["in"], ctypes.c_void_p, "key"), (["in"], ctypes.c_void_p, "value")),
                COMMETHOD([], HRESULT, "Commit"),
            ]

        comtypes.CoInitialize()
        store = ctypes.POINTER(Store)()
        iid = Store._iid_
        if shell32.SHGetPropertyStoreForWindow(wintypes.HWND(hwnd), ctypes.byref(iid), ctypes.byref(store)) != 0:
            return
        key = Key(GUID("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"), 5)
        value = Value(vt=31, text=name)
        store.SetValue(ctypes.byref(key), ctypes.byref(value))
        store.Commit()
    except Exception:
        log.debug("No app name for the window", exc_info=True)


# ------------------------------------------------ messages between our own programs


class COPYDATA(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_size_t), ("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def key_message() -> int:
    return user32.RegisterWindowMessageW("NebulaAppsKeys")


def find_hub() -> int:
    return user32.FindWindowW(None, HUB_TITLE) or 0


def send_to_hub(text: str) -> bool:
    hub = find_hub()
    if not hub:
        return False
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hub, ctypes.byref(pid))
    user32.AllowSetForegroundWindow(pid)
    data = ctypes.create_unicode_buffer(text)
    note = COPYDATA(0x4E42, ctypes.sizeof(data), ctypes.addressof(data))
    return bool(user32.SendMessageTimeoutW(hub, 0x4A, 0, ctypes.addressof(note), 2, 5000, None))


def read_note(pointer: int) -> str:
    note = COPYDATA.from_address(pointer)
    if note.kind != 0x4E42 or not note.data or note.size > 70000:
        return ""
    return ctypes.wstring_at(note.data, note.size // 2).rstrip("\0")


def only_one() -> bool:
    """True for the first copy of this program. The handle stays open until it ends."""
    global _mutex
    _mutex = kernel32.CreateMutexW(None, False, "NebulaApps.One")
    return ctypes.get_last_error() != 183


def in_background(job: Callable[[], None]) -> None:
    def run() -> None:
        try:
            job()
        except Exception:
            log.warning("Something in the background did not work", exc_info=True)

    threading.Thread(target=run, daemon=True).start()


# ------------------------------------------------ live window pictures


def when_icons_change(call: Callable[[], None]) -> None:
    from core.utils.icons.service import IconService

    IconService.instance().icons_changed.connect(lambda *_: call())


def make_thumb(host: int, source: int) -> Any:
    from core.utils.win32.bindings.dwmapi import DwmRegisterThumbnail

    thumb = wintypes.HANDLE()
    return thumb if DwmRegisterThumbnail(host, source, ctypes.byref(thumb)) == 0 and thumb.value else None


def drop_thumb(thumb: Any) -> None:
    from core.utils.win32.bindings.dwmapi import DwmUnregisterThumbnail

    DwmUnregisterThumbnail(thumb)


def place_thumb(thumb: Any, room: Any, dpr: float) -> None:
    """Fits the picture into the room and keeps its shape."""
    from core.utils.win32.bindings.dwmapi import DwmQueryThumbnailSourceSize, DwmUpdateThumbnailProperties
    from core.utils.win32.constants import DWM_TNP_RECTDESTINATION, DWM_TNP_VISIBLE
    from core.utils.win32.structs import DWM_THUMBNAIL_PROPERTIES, SIZE

    box_w, box_h = round(room.width() * dpr), round(room.height() * dpr)
    width, height = box_w, box_h
    size = SIZE(0, 0)
    if DwmQueryThumbnailSourceSize(thumb, ctypes.byref(size)) == 0 and size.cx > 0 and size.cy > 0:
        fit = min(box_w / size.cx, box_h / size.cy)
        width, height = round(size.cx * fit), round(size.cy * fit)
    left, top = round(room.x() * dpr) + (box_w - width) // 2, round(room.y() * dpr) + (box_h - height) // 2
    data = DWM_THUMBNAIL_PROPERTIES()
    data.dwFlags = DWM_TNP_RECTDESTINATION | DWM_TNP_VISIBLE
    data.rcDestination.left, data.rcDestination.top = left, top
    data.rcDestination.right, data.rcDestination.bottom = left + width, top + height
    data.fVisible = True
    DwmUpdateThumbnailProperties(thumb, ctypes.byref(data))
