"""Finds monitors that a full-screen window covers on Windows.

Windows tells an AppBar about a full-screen app only in some cases. Borderless
games, F11 windows and shell-hosted apps often never send ABN_FULLSCREENAPP,
so the bar stayed on top and swallowed clicks near the screen edge. Looking at
the visible bounds of top-level windows catches every one of them. The taskbar
hides while a window covers its monitor, and comes back when it leaves.
"""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

# Shell and desktop windows that fill a monitor but are not an app to get out of the way for
EXCLUDED_CLASSES = frozenset(
    {
        "Progman",
        "WorkerW",
        "Shell_TrayWnd",
        "Shell_SecondaryTrayWnd",
        "XamlWindow",
        "XamlExplorerHostIslandWindow",
        "CEF-OSC-WIDGET",
        "CEFCLIENT",
        "Shell_InputSwitchTopLevelWindow",
        "MultitaskingViewFrame",
        "ForegroundStaging",
        "LockApp",
    }
)

_DWMWA_EXTENDED_FRAME_BOUNDS = 9
_DWMWA_CLOAKED = 14
_MONITOR_DEFAULTTONEAREST = 2
_TOLERANCE = 2  # pixels an app may stop short of a screen edge and still count as full screen

if os.name == "nt":
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    _ENUM_PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _user32.EnumWindows.argtypes = [_ENUM_PROC, wintypes.LPARAM]
    _user32.EnumWindows.restype = wintypes.BOOL
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.IsWindowVisible.restype = wintypes.BOOL
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _user32.IsIconic.restype = wintypes.BOOL
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetClassNameW.restype = ctypes.c_int
    _user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _user32.GetWindowRect.restype = wintypes.BOOL
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    _user32.MonitorFromWindow.restype = wintypes.HANDLE
    _user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MONITORINFO)]
    _user32.GetMonitorInfoW.restype = wintypes.BOOL
    _dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD]
    _dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long


def _class_name(hwnd: int) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    if not _user32.GetClassNameW(hwnd, buffer, 256):
        return ""
    return buffer.value


def _rect(hwnd: int) -> wintypes.RECT | None:
    """The visible bounds of a window, falling back to its outer rectangle."""
    rect = wintypes.RECT()
    try:
        result = _dwmapi.DwmGetWindowAttribute(
            hwnd, _DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect)
        )
    except Exception:
        result = -1
    if result != 0 or rect.right <= rect.left or rect.bottom <= rect.top:
        rect = wintypes.RECT()
        if not _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
    return rect


def _cloaked(hwnd: int) -> bool:
    flag = wintypes.DWORD(0)
    try:
        result = _dwmapi.DwmGetWindowAttribute(hwnd, _DWMWA_CLOAKED, ctypes.byref(flag), ctypes.sizeof(flag))
    except Exception:
        return False
    return result == 0 and bool(flag.value)


def monitor_of_window(hwnd: int) -> int:
    """The monitor a window sits on, or 0 when Windows has no answer."""
    try:
        found = _user32.MonitorFromWindow(hwnd, _MONITOR_DEFAULTTONEAREST)
    except Exception:
        return 0
    return int(found or 0)


def is_window_covering_monitor(hwnd: int, own_pid: int | None = None) -> bool:
    """Whether this visible top-level window fills its whole monitor."""
    try:
        if not _user32.IsWindowVisible(hwnd) or _user32.IsIconic(hwnd):
            return False
        if _class_name(hwnd) in EXCLUDED_CLASSES:
            return False
        pid = wintypes.DWORD(0)
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if own_pid is None:
            own_pid = os.getpid()
        if pid.value == own_pid:
            return False
        if _cloaked(hwnd):
            return False
        rect = _rect(hwnd)
        if rect is None:
            return False
        monitor = _user32.MonitorFromWindow(hwnd, _MONITOR_DEFAULTTONEAREST)
        if not monitor:
            return False
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(_MONITORINFO)
        if not _user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return False
        room = info.rcMonitor
        return (
            rect.left <= room.left + _TOLERANCE
            and rect.top <= room.top + _TOLERANCE
            and rect.right >= room.right - _TOLERANCE
            and rect.bottom >= room.bottom - _TOLERANCE
        )
    except Exception:
        return False


def fullscreen_monitors() -> set[int]:
    """Every monitor handle with a visible top-level window filling it."""
    if os.name != "nt":
        return set()
    found: set[int] = set()
    own_pid = os.getpid()

    def look(hwnd: int, _lparam: int) -> bool:
        try:
            if is_window_covering_monitor(hwnd, own_pid):
                monitor = monitor_of_window(hwnd)
                if monitor:
                    found.add(monitor)
        except Exception:
            pass
        return True

    try:
        _user32.EnumWindows(_ENUM_PROC(look), 0)
    except Exception:
        return set()
    return found
