"""Our own night light: less blue in the evening. Windows and X11 get it from us, other desktops from their own.

Settings: Night is off, on or auto. NightFrom and NightTo are hours. NightWarm is how warm, 1 to 100."""

import logging
import math
import os
import shutil
import subprocess
from datetime import datetime
from typing import Any

from nebula_apps import win

log = logging.getLogger("nebula")

SOFTLY = 40  # minutes until it is all there in the evening
_state: dict[str, Any] = {"share": 0.0, "job": None}


def mode() -> str:
    now = str(win.reg_get(win.OWN_KEY, "Night", "off"))
    return now if now in ("off", "on", "auto") else "off"


def hours() -> tuple[int, int]:
    return int(win.reg_get(win.OWN_KEY, "NightFrom", 20)), int(win.reg_get(win.OWN_KEY, "NightTo", 7))


def strength() -> int:
    return min(100, max(1, int(win.reg_get(win.OWN_KEY, "NightWarm", 55))))


def wanted(minute: int | None = None) -> float:
    """How much of it there should be now, 0 to 1. In the evening it comes slowly, so that you don't notice."""
    way = mode()
    if way != "auto":
        return float(way == "on")
    start, end = hours()
    if start == end:
        return 0.0
    if minute is None:
        now = datetime.now()
        minute = now.hour * 60 + now.minute
    since, long = (minute - start * 60) % 1440, (end - start) * 60 % 1440
    return min(1.0, (since + 1) / SOFTLY) if since < long else 0.0


def light(kelvin: float) -> tuple[float, float, float]:
    """The color of light of this warmth, as shares of red, green and blue."""
    t = kelvin / 100
    green = 99.4708 * math.log(t) - 161.1196 if t <= 66 else 255.0
    blue = 255.0 if t >= 66 else 0.0 if t <= 19 else 138.5177 * math.log(t - 10) - 305.0448
    return 1.0, min(1.0, max(0.0, green / 255)), min(1.0, max(0.0, blue / 255))


def kelvin(share: float) -> float:
    return 6500 - 3700 * strength() / 100 * share


def _windows(share: float) -> bool:
    import ctypes

    from PyQt6.QtGui import QGuiApplication

    gdi32 = ctypes.WinDLL("gdi32")
    gdi32.CreateDCW.restype, gdi32.CreateDCW.argtypes = ctypes.c_void_p, [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_void_p]
    gdi32.SetDeviceGammaRamp.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
    # Windows does not allow less than half of a color
    shares = [max(0.52, part) for part in light(kelvin(share))] if share else [1.0, 1.0, 1.0]
    ramp = (ctypes.c_ushort * 768)(*(min(65535, round(i * 257 * part)) for part in shares for i in range(256)))
    good = False
    names = [s.name() if s.name().startswith("\\\\") else f"\\\\.\\DISPLAY{i + 1}" for i, s in enumerate(QGuiApplication.screens())]
    for name in names:
        if line := gdi32.CreateDCW("DISPLAY", name, None, None):
            good = bool(gdi32.SetDeviceGammaRamp(line, ramp)) or good
            gdi32.DeleteDC(line)
    return good


def _linux(share: float) -> bool:
    where, warm = win._desktop(), round(kelvin(1.0))
    color = "org.gnome.settings-daemon.plugins.color"
    if where == "kde":
        for key, text in (("Mode", "Constant"), ("NightTemperature", str(warm)), ("Active", "true" if share else "false")):
            win.works("kwriteconfig6", "--notify", "--file", "kwinrc", "--group", "NightColor", "--key", key, text)
        return win.works("dbus-send", "--session", "--type=method_call", "--dest=org.kde.KWin", "/KWin", "org.kde.KWin.reconfigure")
    if win.setting(color, "night-light-enabled") is not None and where in ("gnome", "budgie", "ubuntu"):
        if share:
            for key, value in (("night-light-schedule-automatic", False), ("night-light-schedule-from", 0.0), ("night-light-schedule-to", 23.99), ("night-light-temperature", f"uint32 {warm}")):
                win.set_setting(color, key, value)
        return win.set_setting(color, "night-light-enabled", bool(share))
    if os.environ.get("WAYLAND_DISPLAY"):
        if old := _state["job"]:
            old.terminate()
            _state["job"] = None
        for command in (["hyprsunset", "-t", str(round(kelvin(share)))], ["gammastep", "-P", "-O", str(round(kelvin(share)))], ["wlsunset", "-T", str(round(kelvin(share)) + 1), "-t", str(round(kelvin(share)))]):
            if shutil.which(command[0]):
                if share:
                    _state["job"] = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
                return True
        return False
    red, green, blue = light(kelvin(share)) if share else (1.0, 1.0, 1.0)
    good = False
    for line in win.quiet("xrandr", "--listactivemonitors", timeout=5).splitlines()[1:]:
        good = win.works("xrandr", "--output", line.split()[-1], "--gamma", f"{red:.2f}:{max(0.1, green):.2f}:{max(0.1, blue):.2f}", timeout=6) or good
    return good


def look(now: bool = False) -> bool:
    """Every few seconds. Windows forgets it after a game or a new resolution, so there it is put on again each time."""
    share = wanted()
    if share == _state["share"] and not now and (win.LINUX or not share):
        return True
    if win.LINUX and share and not now and abs(share - _state["share"]) < 0.12 and share < 1:
        return True  # small steps, but not a program every 15 seconds
    _state["share"] = share
    try:
        return _linux(share) if win.LINUX else _windows(share)
    except Exception:
        log.warning("No night light", exc_info=True)
        return False


def is_on() -> bool:
    return wanted() > 0


def flip() -> bool:
    """On or off by hand. Says whether it is on now."""
    on = not is_on()
    win.reg_set(win.OWN_KEY, "Night", "on" if on else "off")
    look(True)
    return on


def put(way: str) -> bool:
    win.reg_set(win.OWN_KEY, "Night", way)
    return look(True)


def close() -> None:
    """The colors as they were, when we leave."""
    if _state["share"] and (not win.LINUX or _state["job"]):
        if _state["job"]:
            _state["job"].terminate()
            return
        try:
            _windows(0.0)
        except Exception:
            log.warning("The night light did not go away", exc_info=True)
