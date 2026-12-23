"""Speed or battery, how bright the screen is, do not disturb, and updates of the system."""

import glob
import logging
import os
import re
import shutil
import threading
from typing import Any

from nebula_apps import win
from nebula_bar import bus
from nebula_bar.desk import session_name

log = logging.getLogger("nebula")

# ------------------------------------------------ power mode

MODES = [("Best power efficiency", "power-saver"), ("Balanced", "balanced"), ("Best performance", "performance")]
_PP = (("org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles"), ("net.hadess.PowerProfiles", "/net/hadess/PowerProfiles"))


def modes() -> list[tuple[str, str]]:
    """Those this computer has. Empty without power-profiles-daemon or tuned-ppd."""
    try:
        for name, path in _PP:
            found = bus.system().get(name, path, name, "Profiles")
            if found:
                there = {p.get("Profile") for p in found}
                return [(title, key) for title, key in MODES if key in there]
    except (bus.Gone, OSError):
        pass
    return []


def mode() -> str:
    try:
        for name, path in _PP:
            if now := bus.system().get(name, path, name, "ActiveProfile"):
                return next((title for title, key in MODES if key == now), "")
    except (bus.Gone, OSError):
        pass
    return ""


def set_mode(title: str) -> None:
    key = dict(MODES).get(title, title)
    for name, path in _PP:
        try:
            bus.system().set(name, path, name, "ActiveProfile", "s", key)
            return
        except (bus.Gone, OSError):
            continue


# ------------------------------------------------ brightness


def screens() -> list[tuple[str, str]]:
    """Folder and name of each screen that can be made darker."""
    found = [(path, "This screen") for path in sorted(glob.glob("/sys/class/backlight/*"))[:1]]
    if shutil.which("ddcutil") and _outside is not None:
        found += [(f"ddc:{bus_}", name) for bus_, name in _outside]
    return found


_outside: list[tuple[str, str]] | None = None


def look_outside() -> None:
    """Screens with a cable, when ddcutil is installed. Takes a second, so in the background."""
    global _outside
    found = []
    if shutil.which("ddcutil"):
        now = ""
        for line in win.quiet("ddcutil", "detect", "--brief", timeout=15).splitlines():
            if match := re.search(r"/dev/i2c-(\d+)", line):
                now = match[1]
            elif (match := re.search(r"Monitor:\s*(.*)", line)) and now:
                found.append((now, match[1].split(":")[1] if ":" in match[1] else match[1]))
                now = ""
    _outside = found


def bright(key: str) -> int | None:
    if key.startswith("ddc:"):
        match = re.search(r"C (\d+) (\d+)", win.quiet("ddcutil", "--bus", key[4:], "getvcp", "10", "--brief", timeout=8))
        return round(100 * int(match[1]) / max(1, int(match[2]))) if match else None
    try:
        with open(os.path.join(key, "brightness"), encoding="ascii") as now, open(os.path.join(key, "max_brightness"), encoding="ascii") as most:
            return round(100 * int(now.read()) / max(1, int(most.read())))
    except (OSError, ValueError):
        return None


def set_bright(key: str, value: int) -> None:
    value = min(100, max(1, value))
    if key.startswith("ddc:"):
        win.works("ddcutil", "--bus", key[4:], "setvcp", "10", str(value), timeout=8)
        return
    try:
        with open(os.path.join(key, "max_brightness"), encoding="ascii") as most:
            number = max(1, round(int(most.read()) * value / 100))
        # systemd does this for whoever sits at the computer, without a password
        line = bus.system()
        path = line.call("org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager", "GetSession", "s", "auto")[0]
        line.call("org.freedesktop.login1", path, "org.freedesktop.login1.Session", "SetBrightness", "ssu", "backlight", os.path.basename(key), number)
    except (bus.Gone, OSError, ValueError):
        if shutil.which("brightnessctl"):
            win.works("brightnessctl", "set", f"{value}%", timeout=4)


# ------------------------------------------------ do not disturb

_cookie: Any = None


def _daemon() -> str:
    """Who shows the messages on desktops that are put together from parts."""
    if session_name() in ("kde", "lxqt", "deepin", "pantheon", "cosmic"):
        return ""
    for name, program, tool in (("swaync", "swaync", "swaync-client"), ("mako", "mako", "makoctl"), ("dunst", "dunst", "dunstctl")):
        if shutil.which(tool) and win.quiet("pgrep", "-x", program, timeout=3).strip():
            return name
    return ""


def quiet() -> bool:
    kind = session_name()
    if kind in ("gnome", "budgie"):
        return win.setting("org.gnome.desktop.notifications", "show-banners") is False
    if kind == "cinnamon":
        return win.setting("org.cinnamon.desktop.notifications", "display-notifications") is False
    if kind == "mate":
        return win.setting("org.mate.NotificationDaemon", "do-not-disturb") is True
    if kind == "pantheon":
        return win.setting("io.elementary.notifications", "do-not-disturb") is True
    if kind == "xfce":
        return win.quiet("xfconf-query", "-c", "xfce4-notifyd", "-p", "/do-not-disturb", timeout=4).strip() == "true"
    if way := _daemon():
        return way == "swaync" and "true" in win.quiet("swaync-client", "-D", timeout=4) or way == "mako" and "do-not-disturb" in win.quiet("makoctl", "mode", timeout=4) or way == "dunst" and "true" in win.quiet("dunstctl", "is-paused", timeout=4)
    return _cookie is not None or bool(win.reg_get(win.OWN_KEY, "Quiet", 0))


def set_quiet(on: bool) -> None:
    global _cookie
    kind = session_name()
    if kind in ("gnome", "budgie"):
        win.set_setting("org.gnome.desktop.notifications", "show-banners", not on)
    elif kind == "cinnamon":
        win.set_setting("org.cinnamon.desktop.notifications", "display-notifications", not on)
    elif kind == "mate":
        win.set_setting("org.mate.NotificationDaemon", "do-not-disturb", on)
    elif kind == "xfce":
        win.works("xfconf-query", "-c", "xfce4-notifyd", "-p", "/do-not-disturb", "-n", "-t", "bool", "-s", str(on).lower())
    elif kind == "pantheon":
        win.set_setting("io.elementary.notifications", "do-not-disturb", on)
    elif way := _daemon():
        if way == "swaync":
            win.works("swaync-client", "-dn" if on else "-df")
        elif way == "mako":
            win.works("makoctl", "mode", "-a" if on else "-r", "do-not-disturb")
        else:
            win.works("dunstctl", "set-paused", str(on).lower())
    else:
        # KDE holds them back as long as whoever asked is there
        try:
            line, name, path = bus.session(), "org.freedesktop.Notifications", "/org/freedesktop/Notifications"
            if on and _cookie is None:
                _cookie = line.call(name, path, name, "Inhibit", "ssa{sv}", "nebula-taskbar", "Do not disturb", {})[0]
            elif not on and _cookie is not None:
                line.call(name, path, name, "UnInhibit", "u", _cookie)
                _cookie = None
        except (bus.Gone, OSError):
            log.info("These notifications can't be held back")
        win.reg_set(win.OWN_KEY, "Quiet", int(on))


# ------------------------------------------------ updates of the system


def updates() -> tuple[list[str], str]:
    """Names of what can be updated, and the command that does it. Only looks at what the system already knows."""
    names: list[str] = []
    commands: list[str] = []
    if shutil.which("apt-get"):
        found = [line.split()[1] for line in win.quiet("apt-get", "-s", "-o", "Debug::NoLocking=true", "upgrade", timeout=60).splitlines() if line.startswith("Inst ")]
        names += found
        if found:
            commands.append("sudo apt update && sudo apt upgrade")
    elif shutil.which("dnf"):
        found = [line.split()[0].rsplit(".", 1)[0] for line in win.quiet("dnf", "-q", "--cacheonly", "check-update", timeout=90).splitlines() if re.match(r"^\S+\.\S+\s+\S+\s+\S+", line)]
        names += found
        if found:
            commands.append("sudo dnf upgrade")
    elif shutil.which("pacman"):
        found = [line.split()[0] for line in (win.quiet("checkupdates", timeout=90) if shutil.which("checkupdates") else win.quiet("pacman", "-Qu", timeout=30)).splitlines() if line.strip()]
        names += found
        if found:
            commands.append("sudo pacman -Syu")
    elif shutil.which("zypper"):
        found = [line.split("|")[2].strip() for line in win.quiet("zypper", "--no-refresh", "-q", "list-updates", timeout=90).splitlines() if line.startswith("v ")]
        names += found
        if found:
            commands.append("sudo zypper update")
    elif shutil.which("xbps-install"):
        found = [line.split()[0].rsplit("-", 1)[0] for line in win.quiet("xbps-install", "-Mun", timeout=60).splitlines() if line.strip()]
        names += found
        if found:
            commands.append("sudo xbps-install -Su")
    elif shutil.which("apk"):
        found = [line.split()[0].rsplit("-", 2)[0] for line in win.quiet("apk", "list", "-u", timeout=60).splitlines() if line.strip()]
        names += found
        if found:
            commands.append("sudo apk upgrade")
    elif shutil.which("eopkg"):
        found = [line.split(" - ")[0].strip() for line in win.quiet("eopkg", "list-upgrades", "-N", timeout=60).splitlines() if " - " in line]
        names += found
        if found:
            commands.append("sudo eopkg upgrade")
    elif shutil.which("rpm-ostree"):
        found = re.findall(r"^\s+(\S+) \S+ -> \S+", win.quiet("rpm-ostree", "upgrade", "--preview", timeout=120), re.M)
        names += found
        if found:
            commands.append("rpm-ostree upgrade")
    if shutil.which("flatpak"):
        found = [line.strip() for line in win.quiet("flatpak", "remote-ls", "--updates", "--columns=name", timeout=60).splitlines() if line.strip()]
        names += found
        if found:
            commands.append("flatpak update")
    return list(dict.fromkeys(names)), "; ".join(commands)


# ------------------------------------------------ the panel of the desktop itself


PANELS = ("kde", "xfce", "cinnamon", "mate", "gnome", "budgie", "deepin", "pantheon")


def hide_panel(on: bool) -> None:
    """Our bar takes its place. The desktop's own one waits at the edge, and comes back exactly as it was."""
    kind = session_name()
    if kind not in PANELS:
        return
    from nebula_apps.look import art, read_json, write_json

    file = art("panel.json")
    before = read_json(file, {})
    if on == bool(before.get("kind")):
        return
    if on:
        saved: dict[str, Any] = {}
        if kind == "kde":
            text = win._plasma('panels().forEach(function (p) { print(p.id + "=" + p.hiding + ";"); });')
            saved = dict(p.strip().split("=", 1) for p in text.split(";") if "=" in p)
            low = win._plasma('panels().forEach(function (p) { if (p.location == "bottom") { p.hiding = "autohide"; } });')
            del low
        elif kind == "xfce":
            for name in win.quiet("xfconf-query", "-c", "xfce4-panel", "-l", timeout=4).split():
                if match := re.match(r"(/panels/panel-\d+)/position$", name):
                    spot = win.quiet("xfconf-query", "-c", "xfce4-panel", "-p", name, timeout=4)
                    # p=8, 10 and 12 are the places at the bottom
                    if re.search(r"p=(8|10|12)\b", spot):
                        key = match[1] + "/autohide-behavior"
                        saved[key] = win.quiet("xfconf-query", "-c", "xfce4-panel", "-p", key, timeout=4).strip() or "0"
                        win.works("xfconf-query", "-c", "xfce4-panel", "-p", key, "-n", "-t", "uint", "-s", "2")
        elif kind == "cinnamon":
            now = str(win.setting("org.cinnamon", "panels-autohide") or "")
            low = re.findall(r"'(\d+):\d+:bottom'", str(win.setting("org.cinnamon", "panels-enabled") or ""))
            if now and low:
                saved["panels-autohide"] = now
                new = now
                for number in low:
                    new = re.sub(rf"'{number}:\w+'", f"'{number}:true'", new)
                win.set_setting("org.cinnamon", "panels-autohide", new)
        elif kind == "mate":
            schema = "org.mate.panel.toplevel:/org/mate/panel/toplevels/"
            for name in re.findall(r"'([\w-]+)'", str(win.setting("org.mate.panel", "toplevel-id-list") or "")):
                where = f"{schema}{name}/"
                if win.setting(where, "orientation") == "bottom":
                    saved[where] = win.setting(where, "auto-hide")
                    win.set_setting(where, "auto-hide", True)
        elif kind == "gnome":
            schema = "org.gnome.shell.extensions.dash-to-dock"
            fixed = win.setting(schema, "dock-fixed")
            if fixed is not None:
                saved = {"dock-fixed": fixed, "autohide": win.setting(schema, "autohide"), "intellihide": win.setting(schema, "intellihide")}
                win.set_setting(schema, "dock-fixed", False)
                win.set_setting(schema, "autohide", True)
                win.set_setting(schema, "intellihide", False)
        elif kind == "budgie":
            for name in re.findall(r"'([\w-]+)'", str(win.setting("com.solus-project.budgie-panel", "panels") or "")):
                where = f"com.solus-project.budgie-panel.panel:/com/solus-project/budgie-panel/panels/{{{name}}}/"
                if win.setting(where, "location") == "bottom":
                    saved[where] = win.setting(where, "autohide")
                    win.set_setting(where, "autohide", "automatic")
        elif kind == "deepin":
            now = str(win.setting("com.deepin.dde.dock", "hide-mode") or "")
            if now and win.setting("com.deepin.dde.dock", "position") == "bottom":
                saved["hide-mode"] = now
                win.set_setting("com.deepin.dde.dock", "hide-mode", "keep-hidden")
        elif kind == "pantheon":
            now = str(win.setting("io.elementary.dock", "autohide-mode") or "")
            if now:
                saved["autohide-mode"] = now
                win.set_setting("io.elementary.dock", "autohide-mode", "always")
        write_json(file, {"kind": kind, "saved": saved})
        return
    saved = before.get("saved") or {}
    kind = before["kind"]
    if kind == "kde":
        for key, value in saved.items():
            if re.fullmatch(r"\d+", key) and re.fullmatch(r"\w+", value):
                win._plasma(f'var p = panelById({key}); if (p) p.hiding = "{value}";')
    elif kind == "xfce":
        for key, value in saved.items():
            win.works("xfconf-query", "-c", "xfce4-panel", "-p", key, "-s", str(value))
    elif kind == "cinnamon":
        for key, value in saved.items():
            win.set_setting("org.cinnamon", key, value)
    elif kind == "mate":
        for key, value in saved.items():
            win.set_setting(key, "auto-hide", bool(value))
    elif kind == "gnome":
        for key, value in saved.items():
            if value is not None:
                win.set_setting("org.gnome.shell.extensions.dash-to-dock", key, bool(value))
    elif kind in ("budgie", "deepin", "pantheon"):
        for key, value in saved.items():
            if value is not None:
                schema, name = (key, "autohide") if kind == "budgie" else ("com.deepin.dde.dock" if kind == "deepin" else "io.elementary.dock", key)
                win.set_setting(schema, name, value)
    os.remove(file)


def in_thread(job: Any) -> None:
    threading.Thread(target=job, daemon=True).start()
