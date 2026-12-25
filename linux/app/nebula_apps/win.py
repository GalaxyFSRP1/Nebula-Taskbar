"""Everything the apps ask the computer, on Linux. The version for Windows has the same names in it."""

import json
import logging
import os
import queue
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

log = logging.getLogger("nebula")

NO_PICTURE = "Your desktop did not give us a picture. On KDE install Spectacle, on Hyprland, Sway and others install grim. If it asked for permission, say yes."


def __getattr__(name: str) -> Any:
    if name == "TOOL":  # what kind of window our small tools are: on tiling desktops one that is left alone
        from PyQt6.QtCore import Qt

        return Qt.WindowType.Tool | Qt.WindowType.BypassWindowManagerHint if _desk().loose else Qt.WindowType.Tool
    raise AttributeError(name)
LINUX, SYSTEM, BIN, MAIN_DRIVE, UPDATER = True, "Linux", "Trash", "/", "nebula --update"
HKCU, HKLM = 1, 2
OWN_KEY = "own"
ADVANCED = "advanced"
RUN_KEY = "run"
HUB_TITLE = "NebulaAppsHub"
HOME = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "nebula-taskbar")

_lock = threading.RLock()


def _config() -> str:
    return os.environ.get("YASB_CONFIG_HOME") or os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "nebula-taskbar")


# ------------------------------------------------ our own switches. Windows keeps these in its registry

_own: tuple[float, dict[str, Any]] = (-1.0, {})


def _switches() -> dict[str, Any]:
    global _own
    path = os.path.join(_config(), "nebula", "switches.json")
    try:
        stamp = os.stat(path).st_mtime_ns
    except OSError:
        return _own[1] if _own[0] == 0 else {}
    if stamp != _own[0]:
        try:
            with open(path, encoding="utf-8") as file:
                data = json.load(file)
            _own = (stamp, data if isinstance(data, dict) else {})
        except (OSError, ValueError):
            return _own[1]
    return _own[1]


# Not the same start as on Windows: the desktop has these already, or they cost more here
_START = {"Glow": 0, "AltTab": 0, "HidePanel": 1}


def reg_get(path: str, name: str, default: Any = None, root: int = HKCU) -> Any:
    if path != OWN_KEY:
        return default
    with _lock:
        return _switches().get(name, _START.get(name, default))


def reg_set(path: str, name: str, value: Any, root: int = HKCU) -> None:
    global _own
    if path != OWN_KEY:
        return
    with _lock:
        data = dict(_switches())
        if data.get(name) == value and name in data:
            return
        data[name] = value
        file = os.path.join(_config(), "nebula", "switches.json")
        os.makedirs(os.path.dirname(file), exist_ok=True)
        with open(file + ".new", "w", encoding="utf-8") as out:
            json.dump(data, out, indent=2)
        os.replace(file + ".new", file)
        _own = (os.stat(file).st_mtime_ns, data)


def reg_delete(path: str, name: str, root: int = HKCU) -> None:
    global _own
    if path != OWN_KEY:
        return
    with _lock:
        data = dict(_switches())
        if data.pop(name, None) is not None:
            file = os.path.join(_config(), "nebula", "switches.json")
            with open(file + ".new", "w", encoding="utf-8") as out:
                json.dump(data, out, indent=2)
            os.replace(file + ".new", file)
            _own = (os.stat(file).st_mtime_ns, data)


def reg_values(path: str, root: int = HKCU, wow: int = 0) -> list[tuple[str, Any]]:
    return []


def reg_children(path: str, root: int, wow: int = 0) -> list[tuple[str, dict[str, Any]]]:
    return []


def tell(what: str) -> None: ...
def tell_folders() -> None: ...


# ------------------------------------------------ small tools


def quiet(*command: str, timeout: float = 20) -> str:
    """Runs a small program and returns what it says, or nothing when it isn't there."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=timeout, stdin=subprocess.DEVNULL, env=os.environ | {"LC_ALL": "C.UTF-8"})
        return done.stdout or ""
    except (OSError, subprocess.SubprocessError) as error:
        log.info("%s did not work: %s", command[0], error)
        return ""


def works(*command: str, timeout: float = 20) -> bool:
    try:
        return subprocess.run(command, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def ping(ip: str, wait: float = 1.0) -> float | None:
    """How many milliseconds an answer takes, or nothing when none comes."""
    global _pings
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_ICMP) as line:
            _pings = (_pings + 1) & 0xFFFF
            mark = _pings
            head = bytes((8, 0, 0, 0, 0, 1)) + mark.to_bytes(2, "big") + b"nebula"
            total = sum(int.from_bytes(head[i : i + 2], "big") for i in range(0, len(head), 2))
            total = (total >> 16) + (total & 0xFFFF)
            total = ~(total + (total >> 16)) & 0xFFFF
            line.connect((ip, 0))
            start = time.perf_counter()
            line.send(head[:2] + total.to_bytes(2, "big") + head[4:])
            while (left := wait - (time.perf_counter() - start)) > 0:
                line.settimeout(left)
                back = line.recv(256)
                if len(back) >= 8 and back[0] == 0 and int.from_bytes(back[6:8], "big") == mark:
                    return (time.perf_counter() - start) * 1000
    except PermissionError:  # some systems only let their own small program do it
        if shutil.which("ping"):
            said = quiet("ping", "-n", "-c", "1", "-W", str(max(1, round(wait))), ip, timeout=wait + 2)
            if found := re.search(r"[=<]\s*([\d.]+)\s*ms", said):
                return float(found[1])
    except OSError:
        pass
    return None


_pings = os.getpid() & 0xFFFF


def gateway() -> str:
    """The address of the router, or nothing."""
    try:
        with open("/proc/net/route", encoding="ascii") as file:
            rows = [line.split() for line in file.readlines()[1:]]
        ways = [(int(r[6]), r[2]) for r in rows if len(r) > 7 and r[1] == "00000000" and r[2] != "00000000" and int(r[3], 16) & 3 == 3]
        return socket.inet_ntoa(int(min(ways)[1], 16).to_bytes(4, sys.byteorder)) if ways else ""
    except (OSError, ValueError):
        return ""


def arp_table() -> list[tuple[str, str]]:
    """Address and hardware number of everything in the network that this PC spoke to lately."""
    try:
        with open("/proc/net/arp", encoding="ascii") as file:
            rows = [line.split() for line in file.readlines()[1:]]
    except OSError:
        return []
    return [(r[0], r[3]) for r in rows if len(r) > 5 and r[3] != "00:00:00:00:00:00"]


_work: queue.Queue[Callable[[], None]] = queue.Queue()
_work_lock = threading.Lock()
_workers = 0


def _work_loop() -> None:
    while True:
        job = _work.get()
        try:
            job()
        except Exception:
            log.warning("Something in the background did not work", exc_info=True)
        finally:
            _work.task_done()


def in_background(job: Callable[[], None]) -> None:
    """Runs the job on one of a few reused threads. Creating a new thread for every small check
    (several happen each few seconds) added up in memory and scheduler wake-ups."""
    global _workers
    with _work_lock:
        if _workers < 4:
            _workers += 1
            threading.Thread(target=_work_loop, daemon=True, name=f"nebula-job-{_workers}").start()
    _work.put(job)


def setting(schema: str, key: str) -> Any:
    """A setting of GNOME, Cinnamon or MATE, or None when this desktop doesn't have it."""
    text = quiet("gsettings", "get", schema, key, timeout=4).strip() if shutil.which("gsettings") else ""
    if not text:
        return None
    text = re.sub(r"^(?:u?int(?:16|32|64)|double|byte|objectpath) ", "", text)
    if text in ("true", "false"):
        return text == "true"
    if text[:1] in "'\"":
        return text[1:-1].replace("\\'", "'")
    try:
        return float(text) if "." in text else int(text)
    except ValueError:
        return text


def set_setting(schema: str, key: str, value: Any) -> bool:
    text = str(value).lower() if isinstance(value, bool) else str(value)
    return works("gsettings", "set", schema, key, text, timeout=6)


def _desk() -> Any:
    from nebula_bar.desk import desk

    return desk()


def _desktop() -> str:
    from nebula_bar.desk import session_name

    return session_name()


# ------------------------------------------------ wallpaper, dark or light


def _plasma(script: str) -> str:
    try:
        from nebula_bar import bus

        return str(bus.session().call("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript", "s", script)[0])
    except Exception:
        return ""


def _path(address: str) -> str:
    from urllib.parse import unquote

    address = address.strip()
    return unquote(address[7:]) if address.startswith("file://") else address


def wallpaper() -> str:
    kind = _desktop()
    path = ""
    if kind == "kde":
        path = _plasma('var d = desktops()[0]; d.currentConfigGroup = ["Wallpaper", d.wallpaperPlugin, "General"]; print(d.readConfig("Image"));')
        path = _path(path)
        if os.path.isdir(path):  # a KDE wallpaper is a folder with one picture for each screen size
            inside = os.path.join(path, "contents", "images")
            try:
                path = os.path.join(inside, max(os.listdir(inside), key=lambda n: os.path.getsize(os.path.join(inside, n))))
            except (OSError, ValueError):
                path = ""
    elif kind == "xfce":
        for line in quiet("xfconf-query", "-c", "xfce4-desktop", "-l", timeout=4).split():
            if line.endswith("last-image"):
                path = quiet("xfconf-query", "-c", "xfce4-desktop", "-p", line, timeout=4).strip()
                if path and os.path.exists(path):
                    break
    elif kind == "mate":
        path = str(setting("org.mate.background", "picture-filename") or "")
    elif kind == "cinnamon":
        path = _path(str(setting("org.cinnamon.desktop.background", "picture-uri") or ""))
    elif kind == "deepin":
        path = _path(str(setting("com.deepin.wrap.gnome.desktop.background", "picture-uri") or ""))
    elif kind in ("gnome", "budgie", "pantheon"):
        dark = setting("org.gnome.desktop.interface", "color-scheme") == "prefer-dark"
        path = _path(str(setting("org.gnome.desktop.background", "picture-uri-dark" if dark else "picture-uri") or ""))
    return path if path and os.path.isfile(path) else str(reg_get(OWN_KEY, "Wallpaper", "") or "")


def set_wallpaper(path: str) -> None:
    path = os.path.abspath(path)
    kind = _desktop()
    from pathlib import Path

    link = Path(path).as_uri()
    if kind == "kde":
        safe = json.dumps(link)
        _plasma(f'desktops().forEach(function (d) {{ d.wallpaperPlugin = "org.kde.image"; d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"]; d.writeConfig("Image", {safe}); }});')
    elif kind == "xfce":
        names = [n for n in quiet("xfconf-query", "-c", "xfce4-desktop", "-l", timeout=4).split() if n.endswith("last-image")]
        for name in names or ["/backdrop/screen0/monitor0/workspace0/last-image"]:
            works("xfconf-query", "-c", "xfce4-desktop", "-p", name, "-n", "-t", "string", "-s", path)
    elif kind == "mate":
        set_setting("org.mate.background", "picture-filename", path)
    elif kind == "cinnamon":
        set_setting("org.cinnamon.desktop.background", "picture-uri", link)
    elif kind == "deepin":
        set_setting("com.deepin.wrap.gnome.desktop.background", "picture-uri", link)
    elif kind in ("gnome", "budgie", "pantheon"):
        set_setting("org.gnome.desktop.background", "picture-uri", link)
        set_setting("org.gnome.desktop.background", "picture-uri-dark", link)
        set_setting("org.gnome.desktop.background", "picture-options", "zoom")
    else:
        if _wayland_wallpaper(kind, path):
            reg_set(OWN_KEY, "Wallpaper", path)
            return
        for command in (("feh", "--no-fehbg", "--bg-fill", path), ("nitrogen", "--set-zoom-fill", path), ("xwallpaper", "--zoom", path), ("pcmanfm-qt", "--set-wallpaper", path)):
            if shutil.which(command[0]) and works(*command):
                break
    reg_set(OWN_KEY, "Wallpaper", path)


def _wayland_wallpaper(kind: str, path: str) -> bool:
    """With whatever program shows the wallpaper there."""
    if not os.environ.get("WAYLAND_DISPLAY"):
        return False
    for name in ("awww", "swww"):  # the same program, before and after it got another name
        if shutil.which(name) and works(name, "query", timeout=4):
            return works(name, "img", path, "--transition-type", "grow", timeout=15)
    if kind == "hyprland" and shutil.which("hyprpaper") and works("pgrep", "-x", "hyprpaper", timeout=4):
        works("hyprctl", "hyprpaper", "preload", path, timeout=8)
        if works("hyprctl", "hyprpaper", "wallpaper", "," + path, timeout=8):
            return True
    if kind == "sway":
        return works("swaymsg", "output", "*", "bg", '"' + path.replace('"', '\\"') + '"', "fill", timeout=6)
    if shutil.which("swaybg"):
        # A new one first, so that there is no black in between
        old = quiet("pgrep", "-x", "swaybg", timeout=4).split()
        start(["swaybg", "-i", path, "-m", "fill"])
        time.sleep(0.6)
        for number in old:
            works("kill", number, timeout=4)
        return True
    return False


def dark_mode() -> bool:
    if _desktop() == "kde":
        text = quiet("kreadconfig6" if shutil.which("kreadconfig6") else "kreadconfig5", "--group", "General", "--key", "ColorScheme", timeout=4)
        return "dark" in text.lower()
    now = setting("org.gnome.desktop.interface", "color-scheme")
    if now in ("prefer-dark", "prefer-light"):
        return now == "prefer-dark"
    return "dark" in str(setting("org.gnome.desktop.interface", "gtk-theme") or "").lower()


def set_dark_mode(on: bool) -> None:
    def work() -> None:
        kind = _desktop()
        if shutil.which("gsettings"):  # also what browsers and most apps look at, on any desktop
            set_setting("org.gnome.desktop.interface", "color-scheme", "prefer-dark" if on else "prefer-light" if kind in ("kde", "xfce") else "default")
        if kind == "kde":
            works("plasma-apply-colorscheme", "BreezeDark" if on else "BreezeLight")
        elif kind == "xfce":
            now = quiet("xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName", timeout=4).strip()
            works("xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName", "-s", _dark_name(now, on))
        elif kind == "cinnamon":
            now = str(setting("org.cinnamon.desktop.interface", "gtk-theme") or "")
            set_setting("org.cinnamon.desktop.interface", "gtk-theme", _dark_name(now, on))
            set_setting("org.x.apps.portal", "color-scheme", "prefer-dark" if on else "prefer-light")
        elif kind == "mate":
            now = str(setting("org.mate.interface", "gtk-theme") or "")
            set_setting("org.mate.interface", "gtk-theme", _dark_name(now, on))

    in_background(work)


def _dark_name(now: str, on: bool) -> str:
    """The other half of a theme, like Mint-Y-Aqua and Mint-Y-Dark-Aqua. The same name when there is none."""
    if on == ("dark" in now.lower()):
        return now
    guesses = [now + "-dark", now + "-Dark", re.sub(r"^(Mint-[XY])", r"\1-Dark", now)] if on else [re.sub(r"-?dark", "", now, flags=re.I)]
    for name in guesses:
        for place in ("/usr/share/themes", os.path.expanduser("~/.themes"), os.path.expanduser("~/.local/share/themes")):
            if name != now and os.path.isdir(os.path.join(place, name)):
                return name
    return now


def toggle_desktop_icons() -> None:
    kind = _desktop()
    if kind == "xfce":
        now = quiet("xfconf-query", "-c", "xfce4-desktop", "-p", "/desktop-icons/style", timeout=4).strip()
        works("xfconf-query", "-c", "xfce4-desktop", "-p", "/desktop-icons/style", "-n", "-t", "int", "-s", "2" if now == "0" else "0")
    elif kind == "cinnamon":
        now = str(setting("org.nemo.desktop", "desktop-layout") or "true::false")
        set_setting("org.nemo.desktop", "desktop-layout", "false::false" if now != "false::false" else "true::false")
    elif kind == "mate":
        set_setting("org.mate.background", "show-desktop-icons", not setting("org.mate.background", "show-desktop-icons"))
    elif kind == "gnome":
        for name in ("ding@rastersoft.com", "gtk4-ding@smedius.gitlab.com", "desktop-icons@csoriano"):
            if name in quiet("gnome-extensions", "list", "--enabled", timeout=5):
                works("gnome-extensions", "disable", name)
                reg_set(OWN_KEY, "DesktopIcons", name)
                return
        if name := reg_get(OWN_KEY, "DesktopIcons", ""):
            works("gnome-extensions", "enable", str(name))
    elif kind == "kde":
        # Folder View has icons, the plain desktop has none
        _plasma('desktops().forEach(function (d) { d.currentConfigGroup = ["General"]; var f = d.readConfig("filterMode", "0"); d.writeConfig("filterMode", f == "0" ? "1" : "0"); d.writeConfig("filterPattern", f == "0" ? "nothing-to-see" : "*"); d.reloadConfig(); });')


# ------------------------------------------------ screens


def _outputs() -> dict[str, dict[str, Any]]:
    """What xrandr knows: of each screen its modes and the one that is on."""
    found: dict[str, dict[str, Any]] = {}
    now = None
    for line in quiet("xrandr", "--current", timeout=5).splitlines():
        if match := re.match(r"^(\S+) connected", line):
            now = found.setdefault(match[1], {"modes": [], "now": (0, 0, 0)})
        elif re.match(r"^\S", line):
            now = None
        elif now is not None and (match := re.match(r"^\s+(\d+)x(\d+)\s+(.*)", line)):
            for rate, mark in re.findall(r"(\d+(?:\.\d+)?)\s*(\*?)", match[3]):
                mode = (int(match[1]), int(match[2]), round(float(rate)))
                if mode not in now["modes"]:
                    now["modes"].append(mode)
                if mark:
                    now["now"] = mode
    return found


def screen_mode(device: str) -> tuple[int, int, int]:
    from nebula_bar.desk import wayland

    if not wayland() and (facts := _outputs().get(device)):
        return facts["now"]
    from PyQt6.QtGui import QGuiApplication

    for screen in QGuiApplication.screens():
        if screen.name() == device:
            size, much = screen.size(), screen.devicePixelRatio()
            return round(size.width() * much), round(size.height() * much), round(screen.refreshRate())
    return 0, 0, 0


def screen_modes(device: str) -> list[tuple[int, int, int]]:
    from nebula_bar.desk import wayland

    if wayland():  # only the desktop itself may change these
        return [screen_mode(device)]
    return sorted(_outputs().get(device, {}).get("modes", []), reverse=True)


def set_screen_mode(device: str, width: int, height: int, rate: int) -> bool:
    for line in quiet("xrandr", "--current", timeout=5).splitlines():
        if match := re.match(rf"^\s+{width}x{height}\s+(.*)", line):
            for exact in re.findall(r"\d+(?:\.\d+)?", match[1]):
                if round(float(exact)) == rate:
                    return works("xrandr", "--output", device, "--mode", f"{width}x{height}", "--rate", exact)
    return False


# ------------------------------------------------ programs

_FIELD = re.compile(r"%[a-zA-Z]")


def _clean_env() -> dict[str, str]:
    """Without what is only meant for us, so that other programs start the way they always do."""
    env = dict(os.environ)
    for name in ("QT_QPA_PLATFORM", "PYTHONPATH", "YASB_CONFIG_HOME", "NEBULA_HOME", "QT_ENABLE_HIGHDPI_SCALING"):
        env.pop(name, None)
        if old := env.pop("NEBULA_OLD_" + name, None):
            env[name] = old
    return env


def start(command: list[str], folder: str | None = None) -> bool:
    """Starts a program that goes on without us."""
    try:
        child = subprocess.Popen(command, cwd=folder if folder and os.path.isdir(folder) else os.path.expanduser("~"), env=_clean_env(), start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        threading.Thread(target=child.wait, daemon=True).start()  # so that nothing dead stays in the list of programs
        return True
    except OSError as error:
        log.warning("%s could not start: %s", command[0], error)
        return False


TERMINALS = ("x-terminal-emulator", "kgx", "gnome-terminal", "konsole", "xfce4-terminal", "ptyxis", "tilix", "mate-terminal", "lxterminal", "qterminal", "kitty", "alacritty", "wezterm", "foot", "xterm")


def terminal(folder: str = "", command: str = "") -> bool:
    """A terminal in a folder, or with a command that stays on the screen when it is done."""
    wish = os.environ.get("TERMINAL", "")
    name = next((t for t in (wish, *TERMINALS) if t and shutil.which(t)), "")
    if not name:
        return False
    if not command:
        return start([name], folder)
    script = f"{command}; echo; echo 'Done. Press Enter to close this.'; read -r _"
    real = os.path.basename(os.path.realpath(shutil.which(name) or name)).replace(".wrapper", "")
    if real in ("gnome-terminal", "kgx", "ptyxis", "mate-terminal"):
        return start([name, "--", "bash", "-c", script], folder)
    if real in ("xfce4-terminal", "lxterminal", "terminator", "tilix"):
        return start([name, "-e", "bash -c " + shlex.quote(script)], folder)
    if real == "wezterm":
        return start([name, "start", "--", "bash", "-c", script], folder)
    if real in ("kitty", "foot"):
        return start([name, "bash", "-c", script], folder)
    return start([name, "-e", "bash", "-c", script], folder)


def clean_env() -> dict[str, str]:
    return _clean_env()


OLD_LETTERS = "latin-1"


def run_line(job: Any, line: str) -> None:
    """Starts a QProcess with a line, the way a terminal would."""
    job.start("bash" if shutil.which("bash") else "sh", ["-c", line])


def shells() -> list[tuple[str, str]]:
    return [("Terminal", "")]


def open_shell(folder: str, kind: str = "", line: str = "", admin: bool = False) -> bool:
    return terminal(folder, line)


_PLACES = {"downloads": "Downloads", "personal": "Documents", "my pictures": "Pictures", "my music": "Music", "my video": "Videos", "desktop": "Desktop"}


def open_it(what: str, arguments: str = "", verb: str = "open", folder: str | None = None) -> None:
    """A file, folder, link, command or program. Names that only Windows has are translated."""

    def run() -> None:
        name = what.strip().strip('"')
        low = name.lower()
        if low.startswith("nebula:"):
            send_to_hub(name)
            return
        if low == "shell:recyclebinfolder":
            show_bin()
            return
        if low.startswith("shell:"):
            name = known_folder(_PLACES.get(low[6:], low[6:].capitalize()))
        elif low in ("notepad.exe", "notepad"):
            file = arguments.strip().strip('"')
            if not (os.path.exists(file) and works("xdg-open", file)):
                send_to_hub("notepad " + file)
            return
        elif low in ("wt.exe", "powershell.exe", "cmd.exe", "terminal"):
            terminal(folder or "")
            return
        elif low == "explorer.exe":
            name = arguments.strip().strip('"') or os.path.expanduser("~")
        name = os.path.expanduser(os.path.expandvars(name))
        if name.endswith(".desktop") and os.path.isfile(name):
            from nebula_bar.programs import start_file

            start_file(name)
        elif os.path.isfile(name) and os.access(name, os.X_OK) and (arguments or name.lower().endswith((".appimage", ".sh", ".run")) or "." not in os.path.basename(name)):
            start([name, *shlex.split(arguments)], folder or os.path.dirname(name))
        elif "://" in name or name.startswith("mailto:") or os.path.exists(name):
            if not start(["xdg-open", name], folder):
                log.warning("Could not open %s", name)
        elif shutil.which(name):
            start([name, *shlex.split(arguments)], folder)
        else:
            from nebula_bar.programs import by_name, start_file

            if found := by_name(name):
                start_file(found)
                return
            try:
                parts = shlex.split(name)
            except ValueError:
                parts = []
            if parts and shutil.which(os.path.expanduser(parts[0])):
                start([os.path.expanduser(parts[0]), *parts[1:], *shlex.split(arguments)], folder)
            else:
                log.warning("Could not open %s", name)
                try:
                    from nebula_apps import hub

                    hub.card.emit("This can't be opened", name[:200])
                except Exception:
                    pass

    threading.Thread(target=run, daemon=True).start()


def properties(path: str) -> None:
    """The window with facts about a file, from the file manager of the desktop."""
    from pathlib import Path

    def work() -> None:
        try:
            from nebula_bar import bus

            bus.session().call("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1", "ShowItemProperties", "ass", [Path(path).as_uri()], "", timeout=8)
        except Exception:
            from nebula_apps import hub
            from nebula_apps.look import when

            try:
                facts = os.stat(path)
                hub.card.emit(os.path.basename(path) or path, f"{facts.st_size:,} bytes. Changed {when(facts.st_mtime)}. {oct(facts.st_mode & 0o777)[2:]}")
            except OSError:
                pass

    in_background(work)


def open_with(path: str) -> None:
    """Lets you choose the program."""
    from nebula_bar.programs import choose_for

    choose_for(path)


def installed_apps() -> list[dict[str, str]]:
    return []


def run_uninstaller(command: str) -> None: ...


def start_command(command: str) -> None:
    start(shlex.split(command))


def beep() -> None:
    def work() -> None:
        for sound in ("/usr/share/sounds/freedesktop/stereo/complete.oga", "/usr/share/sounds/freedesktop/stereo/bell.oga", "/usr/share/sounds/ocean/stereo/bell.oga", "/usr/share/sounds/Yaru/stereo/complete.oga"):
            if os.path.exists(sound):
                for player in ("paplay", "pw-play", "ffplay"):
                    if shutil.which(player) and works(player, *(("-nodisp", "-autoexit") if player == "ffplay" else ()), sound, timeout=8):
                        return
        if shutil.which("canberra-gtk-play"):
            works("canberra-gtk-play", "-i", "complete", timeout=8)

    in_background(work)


# ------------------------------------------------ updates


def update_state() -> dict[str, str]:
    state = {"mine": ""}
    try:
        with open(os.path.join(HOME, "app", "version.txt"), encoding="utf-8") as file:
            state["mine"] = file.read().strip()
        with open(os.path.join(HOME, "update", "state.txt"), encoding="utf-8") as file:
            state.update(line.rstrip("\r\n").split("=", 1) for line in file if "=" in line)
    except OSError:
        pass  # not checked yet
    return state


def site() -> str:
    """The website, which has the same name as the project on GitHub."""
    try:
        with open(os.path.join(HOME, "app", "repo.txt"), encoding="utf-8-sig") as file:
            owner, name = file.read().strip().split("/")
    except (OSError, ValueError):
        return ""
    return f"https://{owner.lower()}.github.io/" + ("" if name.lower() == f"{owner.lower()}.github.io" else f"{name}/")


def support() -> str:
    """The link to support the project, or nothing. It is in files/support.txt."""
    try:
        with open(os.path.join(HOME, "app", "support.txt"), encoding="utf-8-sig") as file:
            return next((line.strip() for line in file if re.fullmatch(r"https://[^\s\"'<>]+", line.strip())), "")
    except OSError:
        return ""


def start_updater(*what: str) -> "subprocess.Popen[bytes]":
    """Runs update.sh. It goes on when the update closes this program."""
    words = [w.lstrip("-").lower() for w in what]
    return subprocess.Popen(["bash", os.path.join(HOME, "app", "update.sh"), *words], cwd=HOME, env=_clean_env(), start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ------------------------------------------------ what starts when you sign in


def _starts() -> list[tuple[str, str]]:
    """File name and where it is. Yours go before those of the system."""
    mine = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "autostart")
    found: dict[str, str] = {}
    for place in ("/etc/xdg/autostart", mine):
        try:
            for name in sorted(os.listdir(place)):
                if name.endswith(".desktop"):
                    found[name] = os.path.join(place, name)
        except OSError:
            continue
    return list(found.items())


def startup_apps() -> list[tuple[str, str, bool, bool]]:
    from nebula_bar.programs import read_file

    apps = []
    now = os.environ.get("XDG_CURRENT_DESKTOP", "").split(":")
    for name, path in _starts():
        facts = read_file(path)
        only = [d for d in facts.get("OnlyShowIn", "").split(";") if d]
        never = [d for d in facts.get("NotShowIn", "").split(";") if d]
        if not facts.get("Name") or (only and not set(only) & set(now)) or set(never) & set(now):
            continue
        if path.startswith("/etc/") and facts.get("NoDisplay", "").lower() == "true":
            continue  # parts of the desktop itself
        on = facts.get("Hidden", "").lower() != "true" and facts.get("X-GNOME-Autostart-enabled", "").lower() != "false"
        title = "Nebula Taskbar" if name == "nebula-taskbar.desktop" else facts["Name"]
        apps.append((title, facts.get("Exec", ""), on, True))
    return sorted(apps, key=lambda a: a[0].lower())


def set_startup(name: str, on: bool) -> None:
    from nebula_bar.programs import read_file

    mine = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "autostart")
    for file, path in _starts():
        title = "Nebula Taskbar" if file == "nebula-taskbar.desktop" else read_file(path).get("Name")
        if title != name:
            continue
        with open(path, encoding="utf-8", errors="replace") as old:
            lines = [line for line in old.read().splitlines() if not re.match(r"(?i)\s*(Hidden|X-GNOME-Autostart-enabled)\s*=", line)]
        head = next((i for i, line in enumerate(lines) if line.strip() == "[Desktop Entry]"), -1)
        lines[head + 1 : head + 1] = [] if on else ["Hidden=true"]
        os.makedirs(mine, exist_ok=True)
        with open(os.path.join(mine, file), "w", encoding="utf-8") as new:
            new.write("\n".join(lines) + "\n")
        return


# ------------------------------------------------ Wi-Fi and Bluetooth on or off


def network_name() -> str:
    """What the network you are in is called, or nothing."""
    from nebula_bar import net

    return str(net.state().get("name", ""))


def radios() -> list[tuple[str, bool]]:
    from nebula_bar import net

    found = []
    if net.has_wifi():
        found.append(("Wi-Fi", net.wifi_on()))
    if (on := net.blue_on()) is not None:
        found.append(("Bluetooth", on))
    return found


def set_radio(name: str, on: bool) -> None:
    from nebula_bar import net

    net.set_blue(on) if "blue" in name.lower() else net.set_wifi(on)


# ------------------------------------------------ files


def file_job(kind: str, sources: list[str], target: str | None = None, recycle: bool = True) -> None:
    """Copy, move or delete, with a small window when it takes longer. Deleting uses the trash."""
    from nebula_bar import jobs

    jobs.run(kind, sources, target, recycle)


def recycle_bin() -> tuple[int, int]:
    from nebula_bar import jobs

    return jobs.trash_size()


def empty_recycle_bin() -> None:
    from nebula_bar import jobs

    jobs.empty_trash()


def show_bin() -> None:
    if _desktop() == "kde" and shutil.which("dolphin"):
        start(["dolphin", "trash:/"])
    elif not (shutil.which("gio") and works("gio", "open", "trash:///")):
        from nebula_bar import jobs

        send_to_hub("files " + os.path.join(jobs.trash_home(), "files"))


_REAL = {"ext2", "ext3", "ext4", "btrfs", "xfs", "zfs", "f2fs", "jfs", "reiserfs", "bcachefs", "ntfs", "ntfs3", "fuseblk", "vfat", "exfat", "hfsplus", "apfs", "iso9660", "udf", "nfs", "nfs4", "cifs", "smb3", "fuse.sshfs", "overlay"}


def drives() -> list[tuple[str, str, int, int]]:
    """Where it is, its name, total and free bytes."""
    found, seen = [], set()
    labels = {}
    try:
        for name in os.listdir("/dev/disk/by-label"):
            labels[os.path.realpath(os.path.join("/dev/disk/by-label", name))] = name.replace("\\x20", " ")
    except OSError:
        pass
    try:
        with open("/proc/self/mounts", encoding="utf-8") as file:
            mounts = [line.split() for line in file]
    except OSError:
        mounts = []
    for source, place, kind, *_ in sorted(mounts, key=lambda m: (m[1] != "/", m[1])):
        place = place.replace("\\040", " ")
        if kind not in _REAL or place.startswith(("/boot", "/snap", "/var/lib", "/var/snap", "/efi", "/sys", "/proc", "/dev", "/run/snapd", "/nix", "/etc")):
            continue
        if source in seen or (kind == "overlay" and place != "/"):
            continue  # the same drive a second time, like /home on btrfs
        try:
            facts = os.statvfs(place)
        except OSError:
            continue
        if not facts.f_blocks:
            continue
        seen.add(source)
        name = "System" if place == "/" else labels.get(os.path.realpath(source)) or os.path.basename(place) or place
        found.append((place, name, facts.f_blocks * facts.f_frsize, facts.f_bavail * facts.f_frsize))
    return found


_KEYS = {"Desktop": "DESKTOP", "Documents": "DOCUMENTS", "Pictures": "PICTURES", "Music": "MUSIC", "Videos": "VIDEOS", "Downloads": "DOWNLOAD"}


def known_folder(name: str) -> str:
    """Desktop, Documents and the others, also when they have a name in another language."""
    name = name.capitalize()
    home = os.path.expanduser("~")
    file = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "user-dirs.dirs")
    if key := _KEYS.get(name):
        try:
            with open(file, encoding="utf-8") as lines:
                for line in lines:
                    if match := re.match(rf'\s*XDG_{key}_DIR="(.*)"', line):
                        path = match[1].replace("$HOME", home)
                        if os.path.isdir(path) and os.path.normpath(path) != home:
                            return os.path.normpath(path)
        except OSError:
            pass
    return os.path.join(home, name)


def is_hidden(entry: os.stat_result) -> bool:
    return False  # a dot in front of the name says it here


# ------------------------------------------------ windows


def to_front(hwnd: int) -> None:
    from PyQt6.QtWidgets import QApplication

    for window in QApplication.topLevelWidgets():
        if window.isVisible() and int(window.winId()) == hwnd:
            window.raise_()
            window.activateWindow()
            return
    _desk().activate(hwnd)


def active_window() -> int:
    front = _desk().front()
    return front.hwnd if front else 0


def app_windows(everywhere: bool = False) -> list[Any]:
    """The windows, the last used one first."""
    here = _desk()
    order = {h: i for i, h in enumerate(_used)}
    found = [w for w in here.windows if everywhere or not w.desktop or w.desktop == here.space]
    found = [w for w in found if not hidden(w)]
    return sorted(found, key=lambda w: order.get(w.hwnd, 999))


_used: list[int] = []


def used(hwnd: int) -> None:
    """The bar tells which window was used last."""
    if hwnd in _used:
        _used.remove(hwnd)
    _used.insert(0, hwnd)
    del _used[80:]


def program_of(window: Any) -> str:
    """The program of a window, like "firefox"."""
    import psutil

    try:
        name = psutil.Process(window.process_pid).name().lower() if window.process_pid else ""
    except (psutil.Error, OSError):
        name = ""
    # A program inside flatpak or a script has a name that says nothing
    return name if name and name not in ("bwrap", "python3", "python", "gjs", "electron", "java", "wine64-preloader", "wine-preloader", "sh", "bash") else (window.kind or name).lower()


def window_report() -> list[tuple[str, str, bool, str, str]]:
    found = []
    for w in _desk().windows:
        name = program_of(w)
        way = window_choices().get(name, "auto")
        found.append((w.title or name, name, way != "hide", "You never want to see it" if way == "hide" else "A window", way))
    return found


def window_choices() -> dict[str, str]:
    """Programs you want to see always or never."""
    found = reg_get(OWN_KEY, "Windows", None)
    return found if isinstance(found, dict) else {}


def choose_window(process: str, what: str) -> None:
    now = dict(window_choices())
    now.pop(process.lower(), None)
    if what != "auto":
        now[process.lower()] = what
    reg_set(OWN_KEY, "Windows", now)
    _desk().changed.emit()


def hidden(window: Any) -> bool:
    never = {name for name, what in window_choices().items() if what == "hide"}
    return bool(never) and program_of(window) in never


def close_window(hwnd: int) -> None:
    _desk().close(hwnd)


def minimize_window(hwnd: int) -> None:
    _desk().minimize(hwnd)


def can_arrange() -> bool:
    """niri and some others put their windows in place by themselves."""
    return _desk().name not in ("niri", "none", "") and type(_desk()).place is not _base().place


def _base() -> Any:
    from nebula_bar.desk import Desk

    return Desk


def places_like_qt() -> bool:
    return _desk().name not in ("x11", "xwayland")


def can_place(hwnd: int) -> bool:
    window = _desk().find(hwnd)
    return bool(window) and not window.small and not window.whole


def is_big(hwnd: int) -> bool:
    return False


def window_box(hwnd: int) -> tuple[int, int, int, int] | None:
    window = _desk().find(hwnd)
    return window.box if window and window.box[2] > 0 else None


def free_room(screen: Any) -> Any:
    """The part of a screen that no bar covers, as Qt counts it."""
    from PyQt6.QtCore import QRect

    from nebula_bar import bar

    room = QRect(screen.availableGeometry())
    if bar.high and room.bottom() >= screen.geometry().bottom() - 2:
        room.setBottom(screen.geometry().bottom() - bar.high)
    return room


def put_back(hwnd: int, box: tuple[int, int, int, int], big: bool = False) -> None:
    _desk().place(hwnd, box)


def place_window(hwnd: int, spot: Any, _screen: Any = None) -> None:
    from nebula_bar.desk import far

    _desk().place(hwnd, far(spot))


def above_all(hwnd: int) -> None:
    from PyQt6.QtWidgets import QApplication

    for window in QApplication.topLevelWidgets():
        if window.isVisible() and int(window.winId()) == hwnd:
            window.raise_()


def on_top(hwnd: int, on: bool) -> None:
    here = _desk()
    here.set_above(hwnd, on) if here.find(hwnd) else (here.x or here).set_above(hwnd, on) if getattr(here, "x", None) else None


def full_screen() -> str:
    """The program that fills the screen, or nothing."""
    front = _desk().front()
    return program_of(front) if front and front.whole else ""


def _x_side() -> Any:
    here = _desk()
    return here if hasattr(here, "root") else getattr(here, "x", None)


def glass(hwnd: int) -> None:
    """Blur behind a window. Only KDE has that."""
    if (side := _x_side()) and side.blurs():
        side.blur(hwnd)


def solid(share: float) -> float:
    """Without blur, text over a bright window could not be read, so there is more of the dark behind it."""
    side = _x_side()
    return share if side and side.blurs() else 0.66 + 0.34 * share


def clear() -> bool:
    from nebula_bar import desk

    return desk.clear()


def set_app_id(hwnd: int, name: str) -> None:
    """Gives each of our apps its own icon on the bar."""
    if side := _x_side():
        side.name_it(hwnd, name.replace("NebulaMapper.", "nebula-").lower())


def app_icon(hwnd: int, size: int, dpr: float) -> Any:
    from nebula_bar.programs import icon_of

    window = _desk().find(hwnd)
    if not window:
        return None
    made = icon_of(window).pixmap(round(size * dpr), round(size * dpr))
    made.setDevicePixelRatio(max(1.0, made.width() / size))
    return made


def when_icons_change(call: Callable[[], None]) -> None: ...


def make_thumb(host: int, source: int) -> Any:
    """On Linux a picture is drawn by the window itself. See alttab.py."""
    window = _desk().find(source)
    if not window or (window.desktop and window.desktop != _desk().space):
        return None
    return _desk().picture(source, 640, 400)


def drop_thumb(thumb: Any) -> None: ...
def place_thumb(thumb: Any, room: Any, dpr: float) -> None: ...


def is_window(hwnd: int) -> bool:
    return _desk().find(hwnd) is not None


def is_small(hwnd: int) -> bool:
    window = _desk().find(hwnd)
    return bool(window and window.small)


# ------------------------------------------------ cards on the desktop


def put_on_desktop(hwnd: int) -> None:
    """Below all windows, on every desktop, and not in any list of windows."""
    from PyQt6.QtWidgets import QApplication

    here = _desk()
    side = here if here.name in ("x11", "xwayland") else getattr(here, "x", None)
    if side:
        if hwnd not in _cards:
            _cards.add(hwnd)
            side.mark(hwnd, "_NET_WM_WINDOW_TYPE_UTILITY")
        for name in ("_NET_WM_STATE_BELOW", "_NET_WM_STATE_STICKY", "_NET_WM_STATE_SKIP_TASKBAR", "_NET_WM_STATE_SKIP_PAGER"):
            side.state(hwnd, name, True)
    for window in QApplication.topLevelWidgets():
        if window.isVisible() and int(window.winId()) == hwnd:
            window.lower()


_cards: set[int] = set()


def on_desktop(hwnd: int) -> bool:
    return True


def is_seen(hwnd: int) -> bool:
    """False when a window covers the whole screen the card is on, so that it can rest."""
    front = _desk().front()
    return not (front and front.whole)


def window_boxes() -> list[tuple[int, int, int, int]]:
    here = _desk()
    return [w.box for w in here.windows if not w.small and w.box[2] > 20 and w.box[3] > 20 and (not w.desktop or w.desktop == here.space)]


def not_in_pictures(hwnd: int) -> None: ...


def grab(screen: Any) -> Any:
    """What is on a screen now, as a picture."""
    from PyQt6.QtGui import QPixmap

    whole = _whole.get("now")
    if whole is None:
        whole = _desk().screenshot()
        _whole["now"] = whole if whole is not None else False
        from PyQt6.QtCore import QTimer

        QTimer.singleShot(0, _whole.clear)
    if not whole:
        return QPixmap() if _wayland() else screen.grabWindow(0)  # Xwayland would only give a black one
    from PyQt6.QtGui import QGuiApplication

    room = screen.geometry()
    every = QGuiApplication.primaryScreen().virtualGeometry()  # type: ignore[union-attr]
    much = whole.width() / max(1, every.width())
    made = QPixmap.fromImage(whole.copy(round((room.x() - every.x()) * much), round((room.y() - every.y()) * much), round(room.width() * much), round(room.height() * much)))
    made.setDevicePixelRatio(made.width() / max(1, room.width()))
    return made


_whole: dict[str, Any] = {}


def system_shot() -> Any:
    """Lets you choose a part with the tool of the desktop. A picture, False when you changed your mind, None when there
    is no such tool. Slow, so not for the main thread."""
    import tempfile

    from PyQt6.QtGui import QImage

    from nebula_apps.look import look
    from nebula_bar.desk import _portal_picture

    handle, path = tempfile.mkstemp(".png", "nebula-")
    os.close(handle)
    os.unlink(path)  # the tools make it themselves, so that no file means nothing was chosen
    a, b = (c.lstrip("#") for c in look.colors[:2])
    ways: dict[str, tuple[str, ...]] = {
        "spectacle": ("spectacle", "-r", "-b", "-n", "-o", path),
        "slurp": ("sh", "-c", f'part=$(slurp -b 05081455 -c {a}ff -s {b}22 -w 2) && grim -g "$part" "$1"', "sh", path),
        "xfce4-screenshooter": ("xfce4-screenshooter", "-r", "-s", path),
        "gnome-screenshot": ("gnome-screenshot", "-a", "-f", path),
    }
    name = _desktop()
    order = ["spectacle"] if name == "kde" else ["xfce4-screenshooter"] if name == "xfce" else [] if name == "gnome" else ["gnome-screenshot"] if name in ("cinnamon", "mate", "budgie", "unity") else ["slurp"] if _wayland() else []
    try:
        for tool in order:
            if not shutil.which(tool) or (tool == "slurp" and not shutil.which("grim")):
                continue
            subprocess.run(ways[tool], timeout=180, capture_output=True, env=clean_env())
            image = QImage(path) if os.path.exists(path) else QImage()
            return False if image.isNull() else image
        return _portal_picture(True)
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        if os.path.exists(path):
            os.unlink(path)


def desk_seen(x: int, y: int, wide: int, high: int) -> bool:
    """Whether some of the desktop can be seen in this part of the screen, in real pixels."""
    return not any(w >= wide * 0.98 and h >= high * 0.86 and left <= x + 12 and left + w >= x + wide - 12 and top < y + high and top + h > y for left, top, w, h in window_boxes())


def grab_part(screen: Any, x: int, y: int, wide: int, tall: int) -> Any:
    from PyQt6.QtCore import QRect

    if _desk().name in ("x11", "xwayland") and not _wayland():
        return screen.grabWindow(0, x, y, wide, tall)
    whole = grab(screen)
    much = whole.devicePixelRatio()
    made = whole.copy(QRect(round(x * much), round(y * much), round(wide * much), round(tall * much)))
    made.setDevicePixelRatio(much)
    return made


def _wayland() -> bool:
    from nebula_bar.desk import wayland

    return wayland()


def read_text(path: str) -> str | None:
    """Tesseract reads it, on this computer. None when it isn't installed."""
    if not shutil.which("tesseract"):
        return None
    have = quiet("tesseract", "--list-langs", timeout=8).split()
    here = {"de": "deu", "es": "spa", "fr": "fra", "it": "ita", "pt": "por", "nl": "nld", "pl": "pol", "ru": "rus", "tr": "tur", "sv": "swe", "ja": "jpn", "ko": "kor", "zh": "chi_sim", "uk": "ukr", "cs": "ces"}.get(os.environ.get("LANG", "en")[:2], "")
    use = "+".join(lang for lang in dict.fromkeys((here, "eng")) if lang in have) or next((lang for lang in have if len(lang) == 3), "eng")
    text = quiet("tesseract", path, "-", "-l", use, "--psm", "6", timeout=40)
    return "\n".join(line.rstrip() for line in text.replace("\f", "").splitlines() if line.strip())


# ------------------------------------------------ what routines wait for, and what they do


def idle_seconds() -> float:
    """How long nobody has touched the mouse or the keyboard."""
    from nebula_bar import idle

    return idle.seconds()


def programs() -> set[str]:
    """The names of everything that runs, in small letters. The windows count too, for programs inside flatpak."""
    import psutil

    found = {(p.info["name"] or "").lower() for p in psutil.process_iter(["name"])}
    return found | {program_of(w) for w in list(_desk().windows)}


def battery() -> tuple[int, bool] | None:
    import psutil

    now = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    return (int(now.percent), bool(now.power_plugged)) if now else None


def power(what: str) -> None:
    """sleep, restart, off, out (sign out) or lock."""

    def work() -> None:
        from nebula_bar import bus

        kind = _desktop()
        if what == "lock":
            try:
                here = os.environ.get("XDG_SESSION_ID", "auto")
                path = bus.system().call("org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager", "GetSession", "s", here)[0]
                bus.system().call("org.freedesktop.login1", path, "org.freedesktop.login1.Session", "Lock")
            except (bus.Gone, OSError):
                pass
            if kind in ("gnome", "kde"):
                return  # these listen to that
            running = {"hyprland": [("hyprlock",)], "sway": [("swaylock", "-f")], "niri": [("swaylock", "-f")]}.get(kind, [])
            for command in running + [("swaylock", "-f"), ("gtklock", "-d"), ("waylock", "-fork-on-lock"), ("hyprlock",)] if os.environ.get("WAYLAND_DISPLAY") and kind not in ("lxqt", "budgie", "cosmic") else []:
                if shutil.which(command[0]) and quiet("pgrep", "-x", command[0], timeout=3).strip():
                    return  # something like hypridle heard us already
                if shutil.which(command[0]) and start(list(command)):
                    return
            for command in (("cinnamon-screensaver-command", "-l"), ("mate-screensaver-command", "-l"), ("xfce4-screensaver-command", "-l"), ("light-locker-command", "-l"), ("xflock4",), ("xdg-screensaver", "lock"), ("loginctl", "lock-session")):
                if shutil.which(command[0]) and works(*command, timeout=6):
                    return
            return
        if what == "out":
            for command in {"gnome": [("gnome-session-quit", "--logout", "--no-prompt")], "kde": [("qdbus6", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown.logout"), ("qdbus", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown.logout"), ("loginctl", "terminate-session", os.environ.get("XDG_SESSION_ID", ""))], "xfce": [("xfce4-session-logout", "--logout")], "cinnamon": [("cinnamon-session-quit", "--logout", "--no-prompt")], "mate": [("mate-session-save", "--logout")], "lxqt": [("lxqt-leave", "--logout")], "budgie": [("gnome-session-quit", "--logout", "--no-prompt")], "pantheon": [("gnome-session-quit", "--logout", "--no-prompt")], "hyprland": [("uwsm", "stop"), ("hyprctl", "dispatch", "exit"), ("hyprctl", "dispatch", "hl.dsp.exit()")], "sway": [("swaymsg", "exit")],
                "niri": [("niri", "msg", "action", "quit", "--skip-confirmation")], "i3": [("i3-msg", "exit")], "bspwm": [("bspc", "quit")], "river": [("riverctl", "exit")], "labwc": [("labwc", "--exit")], "openbox": [("openbox", "--exit")], "awesome": [("awesome-client", "awesome.quit()")], "qtile": [("qtile", "cmd-obj", "-o", "cmd", "-f", "shutdown")], "lxde": [("lxsession-logout",)]}.get(kind, []):
                if shutil.which(command[0]) and works(*command, timeout=8):
                    return
            works("loginctl", "terminate-session", os.environ.get("XDG_SESSION_ID", ""))
            return
        name = {"sleep": "Suspend", "hibernate": "Hibernate", "restart": "Reboot", "off": "PowerOff"}[what]
        try:
            bus.system().call("org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager", name, "b", True, timeout=30)
        except (bus.Gone, OSError) as error:
            works("systemctl", {"sleep": "suspend", "hibernate": "hibernate", "restart": "reboot", "off": "poweroff"}[what])
            log.warning("%s: %s", name, error)

    in_background(work)


def lock() -> None:
    power("lock")


def user_name() -> str:
    import pwd

    me = pwd.getpwuid(os.getuid())
    return me.pw_gecos.split(",")[0].strip() or me.pw_name


def restart() -> bool:
    """Starts the bar again, from a program of its own, because this one ends."""
    return start([sys.executable, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "nebula.py"), "--restart"])


def health() -> list[tuple[str, bool, str, str]]:
    """What "Check the taskbar" looks at here: name, fine or not, what to say, how to repair."""
    from nebula_bar import desk, shortcuts

    here = _desk()
    lost = [k for k in getattr(shortcuts.now, "lost", [])] if shortcuts.now else ["all"]
    return [
        ("It sees your windows", here.name != "xwayland", "Your desktop hides them. X11, GNOME with our extension, KDE, Hyprland, Sway, niri, labwc, river, Wayfire and COSMIC show them.", ""),
        ("The shortcuts are on", not lost, "Your desktop doesn't let programs have shortcuts. Type this in a terminal, it shows the lines for its settings: nebula keys" if len(lost) > 8 and getattr(here, "loose", False) else "Taken by another program: " + ", ".join(lost[:6]) + ". Choose other keys in Shortcuts.", ""),
        ("It can take pictures", not desk.wayland() or here.name in ("gnome", "kwin") or bool(shutil.which("grim")), "Install the program grim for that.", ""),
    ]


def rubbish_places() -> dict[str, list[str]]:
    """Small pictures and crash reports of yours. Never /tmp: running programs keep things there."""
    cache = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    small = [os.path.join(cache, "thumbnails"), os.path.join(cache, "fontconfig")]
    crash = [os.path.join(cache, "gdb"), os.path.expanduser("~/.local/share/apport/coredump"), os.path.join(cache, "drkonqi")]
    return {"temp": [p for p in small if os.path.isdir(p)], "crash": [p for p in crash if os.path.isdir(p)]}


def drive_title(place: str, name: str) -> str:
    return name if place == "/" or os.path.basename(place) == name else f"{name} ({place})"


def weather_file() -> str:
    """Where the bar keeps the last weather."""
    return os.path.join(_config(), "nebula", "weather.json")


def drive_folder(place: str) -> str:
    return place


# ------------------------------------------------ the clipboard, keys, and who is in front


def clip_private() -> bool | None:
    """KeePassXC and others mark what they copy, so that nobody keeps it."""
    from PyQt6.QtWidgets import QApplication

    board = QApplication.clipboard()
    data = board.mimeData() if board else None
    return bool(data and data.hasFormat("x-kde-passwordManagerHint"))


def front_program() -> str:
    front = _desk().front()
    return program_of(front) if front else ""


def tap(*keys: int) -> None:
    """The keys the apps ask for: paste, the desktop, and those of the music."""
    if keys == (0x11, 0x56):
        if not _desk().paste():
            from nebula_apps import hub

            hub.card.emit("It is copied", "Press Ctrl+V to paste it.")
    elif keys == (0x5B, 0x44):
        _desk().show_desktop()
    elif keys and keys[0] in (0xB3, 0xB0, 0xB1):
        from nebula_bar.players import players

        players().do({0xB3: "play", 0xB0: "next", 0xB1: "back"}[keys[0]])
    elif keys == (0xAD,):
        from nebula_bar.sound import sound

        sound().flip_mute()


def alt_down() -> bool:
    """For the Alt+Tab menu, which goes to a window when Alt comes up."""
    here = _desk()
    if here.name == "x11":
        return here.alt()
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication

    return bool(QApplication.queryKeyboardModifiers() & Qt.KeyboardModifier.AltModifier)


def held() -> bool:
    """Whether Ctrl, Shift, Alt or the Windows key is down."""
    here = _desk()
    if here.name == "x11":
        return here.held()
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication

    return bool(QApplication.queryKeyboardModifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.MetaModifier))


def screen_name(hwnd: int) -> str:
    from PyQt6.QtGui import QGuiApplication
    from nebula_bar.desk import near

    window = _desk().find(hwnd)
    screen = QGuiApplication.screenAt(near(window.box).center()) if window else None
    return screen.name() if screen else ""


def signed_in_at() -> int:
    """When this session started."""
    import psutil

    times = []
    me = os.getuid()
    for one in psutil.process_iter(["name", "uids"]):
        name = (one.info["name"] or "").lower()
        if name in ("gnome-session-binary", "gnome-session-b", "gnome-session-i", "ksmserver", "startplasma-x11", "startplasma-wayland", "startplasma-way", "xfce4-session", "cinnamon-session", "cinnamon-sessio", "mate-session", "lxqt-session", "openbox", "gnome-shell", "plasmashell") and one.info["uids"] and one.info["uids"].real == me:
            try:
                times.append(one.create_time())
            except psutil.Error:
                continue
    return int(min(times)) if times else 0


# ------------------------------------------------ catching keys, to choose a shortcut

MODIFIERS = {0xA0: "shift", 0xA2: "ctrl", 0xA4: "alt", 0x5B: "win"}


class KeyCatch:
    """While it is on, every key goes to the window that asks for it and starts nothing."""

    def __init__(self, hwnd: int, call: Callable[[set[str], int], Any]):
        self.hwnd, self.call = hwnd, call
        self._filter: Any = None

    def on(self) -> None:
        if self._filter is not None:
            return
        from nebula_bar import shortcuts
        from PyQt6.QtCore import QEvent, QObject, Qt
        from PyQt6.QtWidgets import QApplication

        shortcuts.pause(True)
        call = self.call

        class Filter(QObject):
            def eventFilter(self, a0: Any, a1: Any) -> bool:
                if a1.type() in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.ShortcutOverride):
                    if a1.type() == QEvent.Type.ShortcutOverride:
                        a1.accept()
                        return True
                    held = shortcuts.held_names(a1.modifiers())
                    code = shortcuts.code_of(a1)
                    own = {Qt.Key.Key_Control: "ctrl", Qt.Key.Key_Alt: "alt", Qt.Key.Key_AltGr: "alt", Qt.Key.Key_Shift: "shift", Qt.Key.Key_Meta: "win", Qt.Key.Key_Super_L: "win", Qt.Key.Key_Super_R: "win"}.get(a1.key())
                    if a1.type() == QEvent.Type.KeyPress:
                        call(held | ({own} if own else set()), 0 if own else code)
                    elif own:
                        call(held - {own}, 0)
                    return True
                return False

        self._filter = Filter()
        QApplication.instance().installEventFilter(self._filter)  # type: ignore[union-attr]

    def off(self, forget: bool = True) -> None:
        if self._filter is None:
            return
        from nebula_bar import shortcuts
        from PyQt6.QtWidgets import QApplication

        if app := QApplication.instance():
            app.removeEventFilter(self._filter)
        self._filter = None
        shortcuts.pause(False)


def double_click_time() -> int:
    return 400


# ------------------------------------------------ one program, and how others talk to it


def _socket() -> str:
    place = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    screen = re.sub(r"[^\w]", "-", os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY", ""))
    return os.path.join(place, f"nebula-{os.getuid()}{screen}.sock")


_heard: queue.Queue[str] = queue.Queue()
_server: Any = None


def only_one() -> bool:
    """True when this is the first one. It then listens for the others."""
    global _server
    import socket

    path = _socket()
    if send_to_hub("keep"):
        return False
    try:
        os.unlink(path)
    except OSError:
        pass
    _server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    _server.bind(path)
    os.chmod(path, 0o600)
    _server.listen(16)
    return True


def listen(call: Callable[[str], None]) -> None:
    """call gets what the others send, in a thread."""

    def run() -> None:
        while (server := _server) is not None:
            try:
                line, _ = server.accept()
                with line:
                    line.settimeout(3)
                    data = b""
                    while (part := line.recv(65536)) and len(data) < 1_000_000:
                        data += part
                    text = data.decode("utf-8", "replace")
                    line.sendall(b"ok")
                if text and text != "keep":
                    call(text)
            except OSError:
                if server.fileno() < 0:
                    return
            except Exception:
                log.warning("A message could not be read", exc_info=True)

    threading.Thread(target=run, daemon=True).start()


def hang_up() -> None:
    global _server
    if _server is not None:
        try:
            _server.close()
            os.unlink(_socket())
        except OSError:
            pass


def send_to_hub(text: str) -> bool:
    import socket

    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
            line.settimeout(3)
            line.connect(_socket())
            line.sendall(text.encode())
            line.shutdown(socket.SHUT_WR)
            return line.recv(8) == b"ok"
    except OSError:
        return False


def end(pid: int) -> None:
    os.kill(pid, signal.SIGTERM)
