"""How long nobody has touched this computer, and keeping it awake."""

import logging
import os
import shutil
import subprocess
from typing import Any

from nebula_bar import bus

log = logging.getLogger("nebula")
_way = ""


def seconds() -> float:
    global _way
    from nebula_bar.desk import desk

    wire = getattr(desk(), "wire", None)
    if wire is not None and wire.idles and not wire.closed:
        import time

        return time.monotonic() - wire.idle_since if wire.idle_since else 0.0
    if _way in ("", "gnome"):
        try:
            for name, path in (("org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core"), ("org.cinnamon.Muffin.IdleMonitor", "/org/cinnamon/Muffin/IdleMonitor/Core")):
                if bus.session().has(name):
                    value = bus.session().call(name, path, name, "GetIdletime", timeout=2)[0] / 1000
                    _way = "gnome"
                    return float(value)
        except (bus.Gone, OSError):
            pass
    if _way in ("", "x11"):
        value = _x11()
        if value is not None:
            _way = "x11"
            return value
    if _way in ("", "login"):
        # Only knows it after the desktop said so itself
        try:
            here = bus.system().call("org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager", "GetSessionByPID", "u", os.getpid(), timeout=2)[0]
            facts = bus.system().all("org.freedesktop.login1", here, "org.freedesktop.login1.Session")
            _way = "login"
            if facts.get("IdleHint"):
                import time

                return max(0.0, time.time() - facts.get("IdleSinceHint", 0) / 1e6)
        except (bus.Gone, OSError):
            _way = "none"
    return 0.0


def _x11() -> float | None:
    from nebula_bar.desk import desk, wayland

    if wayland():
        return None  # Xwayland only sees what happens in its own windows
    here = desk()
    try:
        from Xlib.ext import screensaver  # type: ignore[attr-defined]

        with here.lock:
            return screensaver.query_info(here.root).idle / 1000
    except Exception:
        log.info("No idle time from X11", exc_info=True)
        return None


# ------------------------------------------------ awake

_holding: Any = None
_cookie: tuple[str, str, int] | None = None


def keep_awake(on: bool) -> None:
    """No sleep and no screen off. Asks the desktop and the system, whichever listens."""
    global _holding, _cookie
    if on == (_holding is not None or _cookie is not None):
        return
    if on:
        if shutil.which("systemd-inhibit"):
            try:
                _holding = subprocess.Popen(["systemd-inhibit", "--what=idle:sleep", "--who=Nebula Taskbar", "--why=Keep the PC awake", "--mode=block", "sleep", "infinity"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                _holding = None
        for name, path in (("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver"), ("org.freedesktop.ScreenSaver", "/ScreenSaver"), ("org.gnome.SessionManager", "/org/gnome/SessionManager")):
            try:
                if name == "org.gnome.SessionManager":
                    cookie = bus.session().call(name, path, name, "Inhibit", "susu", "Nebula Taskbar", 0, "Keep the PC awake", 12, timeout=3)[0]
                else:
                    cookie = bus.session().call(name, path, name, "Inhibit", "ss", "Nebula Taskbar", "Keep the PC awake", timeout=3)[0]
                _cookie = (name, path, cookie)
                break
            except (bus.Gone, OSError):
                continue
        return
    if _holding is not None:
        _holding.terminate()
        try:
            _holding.wait(2)
        except subprocess.SubprocessError:
            pass
        _holding = None
    if _cookie:
        name, path, cookie = _cookie
        _cookie = None
        try:
            bus.session().call(name, path, name, "Uninhibit" if name.startswith("org.gnome") else "UnInhibit", "u", cookie, timeout=3)
        except (bus.Gone, OSError):
            pass


def x11_awake() -> None:
    """Desktops without a power manager only listen to this."""
    from nebula_bar.desk import desk, wayland

    if not wayland():
        here = desk()
        try:
            from Xlib import X

            with here.lock:
                here.d.force_screen_saver(X.ScreenSaverReset)
                here.d.flush()
        except Exception:
            pass
