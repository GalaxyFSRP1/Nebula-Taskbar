#!/usr/bin/env python3
"""Installs, updates and removes NebulaMapper Taskbar on Linux. install.sh, update.sh and uninstall.sh start it.
It only needs Python itself, and only writes into your own home folder."""

import contextlib
import fcntl
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
CONF = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
HOME = DATA / "nebula-taskbar"
APP = HOME / "app"
UPDATE = HOME / "update"
CONFIG = Path(os.environ.get("YASB_CONFIG_HOME") or CONF / "nebula-taskbar")
ART = CONFIG / "nebula"
MENU = DATA / "applications"
START = CONF / "autostart" / "nebula-taskbar.desktop"
COMMAND = Path.home() / ".local/bin/nebula"
BRIDGE = "nebula-taskbar@nebulamapper"
BRIDGES = DATA / "gnome-shell/extensions"
SAID = "# NebulaMapper Taskbar"
QUIET = False
# The name in the menu, what it opens, its picture, and what kind of program it is
APPS = (
    ("Settings", "settings", "settings", "Settings;"),
    ("Files", "files", "files", "System;FileManager;"),
    ("Notepad", "notepad", "notepad", "Utility;TextEditor;"),
    ("Calculator", "calculator", "calculator", "Utility;Calculator;"),
    ("Clock", "clock", "clock", "Utility;Clock;"),
    ("Phone", "phone", "phone", "Network;FileTransfer;"),
    ("Pictures", "pictures", "pictures", "Graphics;Viewer;"),
    ("Tasks", "tasks", "tasks", "System;Monitor;"),
    ("Apps", "apps", "apps", "Utility;"),
    ("Calendar", "calendar", "calendar", "Office;Calendar;"),
    ("Notes", "notes", "notes", "Utility;"),
    ("Paint", "paint", "paint", "Graphics;2DGraphics;"),
    ("Music", "music", "music", "AudioVideo;Player;"),
    ("Voice Recorder", "recorder", "recorder", "AudioVideo;Recorder;"),
    ("Terminal", "terminal", "terminal", "System;"),
    ("Space", "space", "space", "System;Filesystem;"),
    ("Fonts", "fonts", "fonts", "Utility;"),
    ("Screenshots", "gallery", "gallery", "Graphics;Viewer;"),
    ("Speed Test", "speed", "speed", "Network;Utility;"),
    ("Colors", "colors", "colors", "Graphics;Utility;"),
    ("Games", "games", "games", "Game;"),
    ("Habits", "habits", "habits", "Utility;"),
    ("Duplicate Files", "twins", "twins", "System;Filesystem;"),
    ("To-do", "todo", "todo", "Office;ProjectManagement;"),
    ("Money", "money", "money", "Office;Finance;"),
    ("Learn", "learn", "learn", "Education;"),
    ("Wallpaper Maker", "walls", "walls", "Graphics;Utility;"),
    ("Plans", "plans", "plans", "Office;ProjectManagement;"),
    ("Backup", "backup", "backup", "System;Utility;"),
    ("Birthdays", "birthdays", "birthdays", "Office;Calendar;"),
    ("Contacts", "contacts", "contacts", "Office;ContactManagement;"),
    ("Links", "links", "links", "Network;WebBrowser;"),
    ("Stash", "stash", "stash", "Utility;"),
    ("Quick Texts", "quick", "quick", "Utility;"),
    ("Connection", "connection", "connection", "Network;Utility;"),
    ("Beats", "beats", "beats", "AudioVideo;Audio;"),
    ("PDF", "pdf", "pdf", "Office;Utility;"),
    ("Tidy", "tidy", "tidy", "Utility;"),
    ("Ideas", "ideas", "ideas", "Office;Utility;"),
    ("Recipes", "recipes", "recipes", "Utility;"),
    ("Diary", "diary", "diary", "Utility;Office;"),
    ("Calm Sounds", "sounds", "sounds", "AudioVideo;Audio;"),
    ("Change Pictures", "convert", "convert", "Graphics;Utility;"),
    ("Passwords", "passwords", "passwords", "Utility;Security;"),
    ("Work", "work", "work", "Office;Finance;"),
    ("Prices", "prices", "prices", "Office;Finance;"),
    ("Compare", "compare", "compare", "Development;Utility;"),
    ("Weather", "weather", "weather", "Utility;"),
    ("News", "news", "news", "Network;News;"),
)  # fmt: skip


def say(text: str) -> None:
    print("  " + text, flush=True)


class Stop(Exception):
    pass


def run(*command: str, wait: float = 20) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=wait).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def version_of(folder: Path) -> str:
    for name in ("files/version.txt", "version.txt"):
        with contextlib.suppress(OSError):
            text = (folder / name).read_text(encoding="utf-8").strip()
            if re.fullmatch(r"\d{1,4}(\.\d{1,4}){1,3}", text):
                return text
    return ""


def number(text: str) -> tuple[int, ...]:
    """9.10 is newer than 9.9, and 9.9.0 is the same as 9.9."""
    parts = [int(p) for p in text.split(".")] if text else [0]
    while len(parts) > 1 and not parts[-1]:
        parts.pop()
    return tuple(parts)


# ------------------------------------------------ installing


def package() -> Path:
    """The unpacked folder this is in: linux/manage.py, with files/ next to linux/."""
    root = HERE.parent
    if not (root / "files/config.yaml").is_file() or not (root / "linux/app/nebula.py").is_file():
        raise Stop("some files are missing. Unpack everything first, and start linux/install.sh from there.")
    return root


def write(path: Path, text: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(path.name + ".new")
    new.write_text(text, encoding="utf-8")
    new.chmod(mode)
    new.replace(path)


def running() -> list[int]:
    mine, found = str(APP / "nebula.py"), []
    for name in os.listdir("/proc"):
        if not name.isdigit() or int(name) == os.getpid():
            continue
        with contextlib.suppress(OSError):
            if os.stat(f"/proc/{name}").st_uid == os.getuid() and mine in Path(f"/proc/{name}/cmdline").read_text(errors="replace").split("\0")[:4]:
                found.append(int(name))
    return found


def stop_bar() -> bool:
    if not running():
        return False
    if COMMAND.exists():
        run(str(COMMAND), "--quit", wait=8)
    for signal in (15, 9):
        for _ in range(40):
            if not running():
                return True
            time.sleep(0.1)
        for pid in running():
            with contextlib.suppress(OSError):
                os.kill(pid, signal)
    return True


def start_bar() -> bool:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        return False
    subprocess.Popen([str(COMMAND), "--stay"], cwd=str(Path.home()), start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        time.sleep(0.2)
        if running():
            time.sleep(1.2)
            return bool(running())  # it did not end at once
    return False


def put_program(root: Path) -> None:
    """Next to the old one first, so that the old one can come back."""
    new, old = HOME / "app.new", HOME / "app.old"
    shutil.rmtree(new, ignore_errors=True)
    shutil.copytree(root / "linux/app", new, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("install.sh", "update.sh", "uninstall.sh", "manage.py"):
        shutil.copy2(root / "linux" / name, new / name)
        (new / name).chmod(0o755)
    shutil.copytree(root / "linux/gnome", new / "gnome")
    shutil.copy2(root / "files/version.txt", new / "version.txt")
    shutil.copy2(root / "files/repo.txt", new / "repo.txt")
    if (root / "files/support.txt").exists():
        shutil.copy2(root / "files/support.txt", new / "support.txt")
    shutil.copy2(root / "CHANGELOG.txt", new / "CHANGELOG.txt")
    shutil.copytree(root / "files/licenses", new / "licenses")
    (new / "config").mkdir()
    for name in ("config.yaml", "styles.css", "my-style.css", "shortcuts.txt"):
        shutil.copy2(root / "files" / name, new / "config" / name)
    test = subprocess.run([sys.executable, str(new / "nebula.py"), "--version"], capture_output=True, text=True, timeout=60)
    if test.returncode or test.stdout.strip() != version_of(root):
        shutil.rmtree(new, ignore_errors=True)
        raise Stop("the program does not start: " + (test.stderr.strip().splitlines() or ["no reason given"])[-1])
    shutil.rmtree(old, ignore_errors=True)
    if APP.exists():
        APP.rename(old)
    new.rename(APP)


_LINE = re.compile(r"^\s*([^#=\s][^=]*?)\s*=\s*(.+?)(?:\s{2,}#.*)?\s*$")


def new_shortcuts(mine: Path, ours: Path, before: Path) -> int:
    """Adds what is new in this version to your own list. What you took out stays out."""
    lines = mine.read_text(encoding="utf-8-sig").splitlines()
    keys, does = set(), set()
    for line in lines:
        if match := _LINE.match(line):
            keys.add(re.sub(r"\s", "", match[1]).lower())
            does.add(match[2].lower())
    known = set(before.read_text(encoding="utf-8-sig").splitlines()) if before.is_file() else set()
    new = [line for line in ours.read_text(encoding="utf-8-sig").splitlines() if (m := _LINE.match(line)) and line not in known and re.sub(r"\s", "", m[1]).lower() not in keys and m[2].lower() not in does]
    if new:
        write(mine, "\n".join([*lines, "", "# New in this version", *new]) + "\n")
    return len(new)


def picture_from(ico: Path, png: Path) -> None:
    """The biggest picture in an .ico. Not every desktop can show those."""
    data = ico.read_bytes()
    best = (0, 0, 0)
    for i in range(struct.unpack_from("<H", data, 4)[0]):
        wide, _, _, _, _, _, size, at = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        best = max(best, (wide or 256, size, at))
    inside = data[best[2] : best[2] + best[1]]
    if not inside.startswith(b"\x89PNG"):
        raise ValueError("no PNG inside")
    png.write_bytes(inside)


def put_settings(root: Path, reset: bool) -> list[str]:
    """Returns what the program needs to carry your own settings over."""
    files, previous = root / "files", HOME / "previous"
    fresh = not (CONFIG / "config.yaml").is_file()
    for folder in (ART / "base", ART / "fonts", previous):
        folder.mkdir(parents=True, exist_ok=True)
    for one in (files / "nebula").iterdir():
        if one.is_file():
            shutil.copy2(one, ART / one.name)
            if one.suffix == ".png":
                shutil.copy2(one, ART / "base" / one.name)
            if one.suffix == ".ico":
                with contextlib.suppress(ValueError, struct.error, OSError):
                    picture_from(one, ART / (one.stem + ".png"))
    shutil.copy2(files / "styles.css", ART / "base/styles.css")
    for one in (files / "fonts").glob("*.ttf"):
        shutil.copy2(one, ART / "fonts" / one.name)
    shutil.copy2(root / "CHANGELOG.txt", ART / "CHANGELOG.txt")
    if not (ART / "icons.json").exists():
        shutil.copy2(files / "icons.json", ART / "icons.json")
    if reset:
        for name in ("theme", "choices", "windows", "day", "game", "widgets", "routines", "reminders", "wheel", "time", "clips", "keys", "switches"):
            (ART / f"{name}.json").unlink(missing_ok=True)
        shutil.rmtree(ART / "clips", ignore_errors=True)
    if not fresh:
        for name in ("config.yaml", "styles.css"):
            if (CONFIG / name).is_file():
                shutil.copy2(CONFIG / name, previous / name)
    for name in ("config.yaml", "styles.css"):
        shutil.copy2(files / name, CONFIG / name)
    if not (CONFIG / "my-style.css").exists():
        shutil.copy2(files / "my-style.css", CONFIG / "my-style.css")
    keys = CONFIG / "shortcuts.txt"
    before = HOME / "app.old/config"
    if reset or not keys.exists():
        shutil.copy2(files / "shortcuts.txt", keys)
    elif added := new_shortcuts(keys, files / "shortcuts.txt", before / "shortcuts.txt"):
        say(f"Added {added} new shortcut{'s' if added > 1 else ''} to your list.")
    if fresh or reset or not (before / "config.yaml").is_file():
        return []
    return [str(previous), str(before / "config.yaml"), version_of(root)]


def quoted(path: Path) -> str:
    """For an Exec line, which has rules of its own."""
    text = re.sub(r'(["`$\\])', r"\\\1", str(path)).replace("\\", "\\\\").replace("%", "%%")
    return f'"{text}"' if re.search(r'[\s"\'\\<>~|&;$*?#()`]', str(path)) else text


def entry(name: str, words: str, icon: Path, groups: str, window: str, more: str = "") -> str:
    command = quoted(COMMAND) + (f" {words}" if words else "")
    return f"[Desktop Entry]\nType=Application\nName={name}\nComment=Part of NebulaMapper Taskbar\nExec={command}\nIcon={icon}\nTerminal=false\nCategories={groups}\nStartupWMClass={window}\n{more}"


def put_menu() -> None:
    write(COMMAND, f"#!/bin/sh\n{SAID}\nexec {shell(sys.executable)} {shell(str(APP / 'nebula.py'))} \"$@\"\n", 0o755)
    star = ART / "app-theme.png"
    write(MENU / "nebula-taskbar.desktop", entry("Nebula Taskbar", "--restart", star, "Utility;", "nebula-taskbar", "Actions=stop;\n\n[Desktop Action stop]\nName=Stop it\nExec=" + quoted(COMMAND) + " --quit\n"))
    for title, words, picture, groups in APPS:
        more = {"files": "MimeType=inode/directory;\n", "notepad": "MimeType=text/plain;\n", "pictures": "MimeType=image/png;image/jpeg;image/webp;image/gif;image/bmp;\n"}.get(words, "")
        text = entry(f"Nebula {title}", words + (" %f" if more else ""), ART / f"app-{picture}.png", groups, f"nebula-{words}", more)
        write(MENU / f"nebula-{words}.desktop", text)
    # So that a link like nebula:theme on a website opens it. It is not an app of its own in the menu
    write(MENU / "nebula-link.desktop", entry("Nebula Link", "%u", star, "Utility;", "nebula-settings", "NoDisplay=true\nMimeType=x-scheme-handler/nebula;\n"))
    if shutil.which("update-desktop-database"):
        run("update-desktop-database", str(MENU))


def shell(text: str) -> str:
    return "'" + text.replace("'", "'\\''") + "'"


def put_start() -> None:
    """You may have switched that off, so only the first time."""
    if not START.exists():
        write(START, entry("Nebula Taskbar", "--stay", ART / "app-theme.png", "Utility;", "nebula-taskbar", "X-GNOME-Autostart-enabled=true\n"))


# Desktops that are put together from parts don't start what other desktops start by themselves
STARTS = {
    "hyprland": ("~/.config/hypr/hyprland.conf", "exec-once = {}"), "sway": ("~/.config/sway/config", "exec {}"), "i3": ("~/.config/i3/config", "exec --no-startup-id {}"),
    "niri": ("~/.config/niri/config.kdl", 'spawn-at-startup "{}" "--stay"'), "river": ("~/.config/river/init", "{} &"), "labwc": ("~/.config/labwc/autostart", "{} &"),
    "bspwm": ("~/.config/bspwm/bspwmrc", "{} &"), "openbox": ("~/.config/openbox/autostart", "{} &"), "wayfire": ("~/.config/wayfire.ini, under [autostart]", "nebula = {}"),
    "qtile": ("~/.config/qtile/autostart.sh", "{} &"), "awesome": ("~/.config/awesome/rc.lua", 'awful.spawn.once("{}")'), "herbstluftwm": ("~/.config/herbstluftwm/autostart", "{} &"),
}  # fmt: skip


def niri() -> bool:
    here = (os.environ.get("XDG_CURRENT_DESKTOP", "") + ":" + os.environ.get("DESKTOP_SESSION", "") + ":niri" * bool(os.environ.get("NIRI_SOCKET"))).lower()
    return "niri" in re.split(r"[^a-z0-9]+", here)


def waybar_setup() -> str:
    """On niri Waybar is the bar, so our buttons go on it right away. Returns what to tell you."""
    if not niri():
        return ""
    if not shutil.which("waybar"):
        return "niri uses Waybar as its bar, and Waybar is not installed yet. Install waybar, start it once, then run: nebula waybar add"
    if not shutil.which("waybar") or not (CONF / "waybar" / "nebula.jsonc").is_file():
        try:
            done = subprocess.run([str(COMMAND), "waybar", "add"], capture_output=True, text=True, timeout=30)
            said = (done.stdout or done.stderr).strip().splitlines()
        except (OSError, subprocess.SubprocessError):
            said = []
        if (CONF / "waybar" / "nebula.jsonc").is_file():
            return "Our buttons are on Waybar. Your old Waybar settings were saved next to them."
        return (said[-1] if said else "") or "Put our buttons on Waybar: nebula waybar add"
    return ""


def by_hand() -> str:
    """The line that starts the bar at sign-in, where you have to write it yourself."""
    here = (os.environ.get("XDG_CURRENT_DESKTOP", "") + ":" + os.environ.get("DESKTOP_SESSION", "")).lower()
    here += ":hyprland" * bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")) + ":niri" * bool(os.environ.get("NIRI_SOCKET")) + ":sway" * bool(os.environ.get("SWAYSOCK")) + ":i3" * bool(os.environ.get("I3SOCK") and not os.environ.get("SWAYSOCK"))
    name = next((n for n in STARTS if n in re.split(r"[^a-z0-9]+", here)), "")
    if not name:
        return ""
    file, line = STARTS[name]
    if name == "hyprland" and (CONF / "hypr/hyprland.lua").is_file():
        file, line = "~/.config/hypr/hyprland.lua", 'hl.on("hyprland.start", function() hl.exec_cmd("{}") end)'
    try:
        if "bin/nebula" in Path(file.split(",")[0]).expanduser().read_text(encoding="utf-8", errors="replace"):
            return ""
    except OSError:
        pass
    line = line.format(str(COMMAND) if name == "niri" else f"{COMMAND} --stay")
    more = "" if name in ("hyprland", "sway", "i3", "bspwm", "openbox", "awesome", "qtile", "herbstluftwm") else f"\nFor the shortcuts, this shows lines for the settings of your desktop:\n  {COMMAND} keys" + (f" {name}" if name == "niri" else "")
    if shutil.which("waybar") and name == "niri" and not (CONF / "waybar/nebula.jsonc").is_file():
        more += f"\nWaybar is your bar on niri. Run this once to put our buttons on it:\n  {COMMAND} waybar add"
    if os.environ.get("WAYLAND_DISPLAY") and (lacks := [n for n in ("grim", "wtype") if not shutil.which(n)]):
        more += "\nScreenshots and pasting need: " + " and ".join(lacks)
    return f"To start it when you sign in, put this line in {file}:\n  {line}{more}"


def gnome() -> str:
    """Which GNOME Shell there is, or nothing."""
    here = (os.environ.get("XDG_CURRENT_DESKTOP", "") + ":" + os.environ.get("DESKTOP_SESSION", "")).lower()
    if "gnome" not in here and "ubuntu" not in here:
        return ""
    match = re.search(r"(\d+)", run("gnome-shell", "--version"))
    return match[1] if match else ""


def put_bridge(root: Path) -> str:
    """GNOME only shows its windows to its own extensions. Returns what is left for you to do."""
    shell_version = gnome()
    if not shell_version:
        return ""
    here = BRIDGES / BRIDGE
    first = not here.is_dir()
    new = BRIDGES / f"{BRIDGE}.new"
    shutil.rmtree(new, ignore_errors=True)
    shutil.copytree(root / "linux/gnome" / BRIDGE, new)
    changed = first or any((new / n).read_bytes() != (here / n).read_bytes() for n in ("extension.js", "metadata.json") if (here / n).is_file())
    shutil.rmtree(here, ignore_errors=True)
    new.rename(here)
    if int(shell_version) < 45:
        return "Your GNOME is older than 45, so the bar can't see windows of Wayland programs. Choose \"GNOME on Xorg\" when you sign in, and everything works."
    if shell_version not in (here / "metadata.json").read_text(encoding="utf-8"):
        return f"GNOME {shell_version} is newer than our extension knows. If the bar shows no windows, choose \"GNOME on Xorg\" when you sign in."
    if first:
        now = run("gsettings", "get", "org.gnome.shell", "enabled-extensions").strip()
        names = re.findall(r"'([^']+)'", now)
        if BRIDGE not in names:
            run("gsettings", "set", "org.gnome.shell", "enabled-extensions", "[" + ", ".join(f"'{n}'" for n in [*names, BRIDGE]) + "]")
    wayland = os.environ.get("XDG_SESSION_TYPE") == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY"))
    return "Sign out and in again once. GNOME only then loads the part that shows your windows to the bar." if changed and wayland else ""


def optional() -> None:
    """Nice to have, and not needed."""
    lacks = [f"{package_} ({what})" for program, package_, what in (
        ("tesseract", "tesseract-ocr", "reads text on the screen"), ("pactl", "pulseaudio-utils", "volume of every program"), ("nmcli", "network-manager", "Wi-Fi"),
        ("brightnessctl", "brightnessctl", "brightness of a laptop"), ("ddcutil", "ddcutil", "brightness of a monitor"),
    ) if not shutil.which(program)]  # fmt: skip
    if lacks:
        say("Not needed, but the bar can use it when you add it: " + ", ".join(lacks))


def install(words: list[str]) -> int:
    global QUIET
    QUIET = "--auto" in words
    root = package()
    mine, there = version_of(root), version_of(APP)
    if not mine:
        raise Stop("files/version.txt has no version number.")
    UPDATE.mkdir(parents=True, exist_ok=True)
    was = stop_bar()
    say(f"Putting version {mine} in {APP}")
    try:
        put_program(root)
    except Exception:
        if was:
            start_bar()
        raise
    try:
        carry = put_settings(root, "--reset" in words)
        put_menu()
        if not there:
            put_start()
        todo = put_bridge(root)
        made = subprocess.run([str(COMMAND), "--apply", *carry], capture_output=True, text=True, timeout=120)
        if made.returncode:
            raise Stop("the theme could not be made. " + (made.stderr.strip().splitlines() or [""])[-1])
        if "--no-start" not in words and (was or not QUIET):
            say("Starting the bar...")
            if not start_bar() and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
                raise Stop("the bar did not start. This shows why: " + str(COMMAND))
    except Exception:
        # The one before still works
        if there and (HOME / "app.old").is_dir():
            stop_bar()
            shutil.rmtree(APP, ignore_errors=True)
            (HOME / "app.old").rename(APP)
            for name in ("config.yaml", "styles.css"):
                if (HOME / "previous" / name).is_file():
                    shutil.copy2(HOME / "previous" / name, CONFIG / name)
            if was:
                start_bar()
            say(f"You still have version {there}.")
        raise
    shutil.rmtree(HOME / "app.old", ignore_errors=True)
    if not QUIET:
        optional()
        print(f"\n\033[32mDone. NebulaMapper Taskbar {mine} is ready.\033[0m")
        if todo:
            print(f"\n\033[33m{todo}\033[0m")
        if extra := waybar_setup():
            print(f"\n\033[33m{extra}\033[0m")
        if hand := by_hand():
            print(f"\n\033[33m{hand}\033[0m\n")
            say("It updates itself.")
        else:
            say("It starts by itself when you sign in, and updates itself.")
        if str(COMMAND.parent) not in os.environ.get("PATH", "").split(":"):
            say(f"In a terminal: {COMMAND} --help")
        else:
            say("In a terminal: nebula --help")
    return 0


# ------------------------------------------------ updating


def write_state(state: str, version: str, text: str = "") -> None:
    now = time.strftime("%Y-%m-%d %H:%M")
    write(UPDATE / "state.txt", f"state={state}\nversion={version}\nchecked={now}\ntext={' '.join(text.split())}\n")
    log = UPDATE / "update.log"
    if log.exists() and log.stat().st_size > 200_000:
        log.unlink()
    with log.open("a", encoding="utf-8") as file:
        file.write(f"{now} {state} {version} {text}\n")


def repo() -> str:
    for place in (HERE / "repo.txt", HERE.parent / "files/repo.txt"):
        with contextlib.suppress(OSError):
            name = place.read_text(encoding="utf-8").strip()
            if re.fullmatch(r"[\w.-]+/[\w.-]+", name):
                return name
    raise Stop("repo.txt is missing.")


def fetch(address: str, to: Path | None = None) -> bytes:
    ask = urllib.request.Request(address, headers={"User-Agent": "nebula-taskbar", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(ask, timeout=60) as answer:
        if to is None:
            return answer.read(100_000)
        with to.open("wb") as file:
            shutil.copyfileobj(answer, file)
    return b""


def online(source: str) -> str:
    text = fetch(f"{source}/version.txt" if source else f"https://raw.githubusercontent.com/{repo()}/main/files/version.txt").decode("utf-8", "replace").strip()
    if not re.fullmatch(r"\d{1,4}(\.\d{1,4}){1,3}", text):
        raise Stop("the version number on GitHub is not readable.")
    return text


def compare(root: Path) -> tuple[list[str], list[str]]:
    """Every file against the list that came with it: which are missing, and which are different."""
    missing, changed, count = [], [], 0
    with contextlib.suppress(OSError):
        for line in (root / "files/manifest.txt").read_text(encoding="utf-8").splitlines():
            if match := re.match(r"([0-9A-F]{64})  (\S.*)$", line):
                count += 1
                file = root / match[2]
                if not file.is_file():
                    missing.append(match[2])
                elif (now := hashlib.sha256(file.read_bytes()).hexdigest().upper()) != match[1]:
                    changed.append(f"{match[2]} {now}")
    if not count:
        missing.append("files/manifest.txt")
    if not (root / "linux/manage.py").is_file():
        missing.append("linux/manage.py")
    return missing, changed


def unpack(file: Path) -> Path:
    """Only plain files and folders that stay inside. Returns the folder with the taskbar in it."""
    to = UPDATE / "unpacked"
    shutil.rmtree(to, ignore_errors=True)
    to.mkdir(parents=True)
    with tarfile.open(file, "r:gz") as pack:
        inside = []
        for one in pack:
            place = os.path.normpath(one.name)
            if place.startswith(("/", "..")) or not (one.isfile() or one.isdir()):
                continue
            one.mode = 0o755 if one.isdir() or one.name.endswith(".sh") else 0o644
            inside.append(one)
        if sys.version_info >= (3, 12):
            pack.extractall(to, members=inside, filter="data")
        else:
            pack.extractall(to, members=inside)
    for folder in to.iterdir():
        if folder.is_dir() and version_of(folder):
            return folder
    raise Stop("the download has no taskbar in it.")


def download(source: str) -> Path:
    file = UPDATE / "download.tar.gz"
    try:
        fetch(f"{source}/main.tar.gz" if source else f"https://github.com/{repo()}/archive/refs/heads/main.tar.gz", file)
        root = unpack(file)
    finally:
        file.unlink(missing_ok=True)
    missing, changed = compare(root)
    if missing:
        raise Stop("the new version is not complete yet. Missing: " + ", ".join(missing[:3]))
    note = UPDATE / "waiting.txt"
    if changed:
        # Edited by hand on GitHub, or an upload is still going on. So wait until nothing has changed for an hour.
        now = "|".join(changed)
        if not note.is_file() or note.read_text(encoding="utf-8") != now:
            write(note, now)
        if time.time() - note.stat().st_mtime < 3600:
            raise Stop("the new version is still being changed on GitHub. It is used when nothing has changed for an hour.")
    else:
        note.unlink(missing_ok=True)
    return root


def tries(version: str) -> int:
    with contextlib.suppress(OSError, ValueError, IndexError):
        name, count = (UPDATE / "tries.txt").read_text().split()
        return int(count) if name == version else 0
    return 0


def run_installer(root: Path, *words: str) -> int:
    """That of the new version, as a program of its own."""
    log = UPDATE / "install.log"
    with log.open("w") as file:
        try:
            return subprocess.run(["bash", str(root / "linux/install.sh"), *words], stdin=subprocess.DEVNULL, stdout=file, stderr=file, timeout=900).returncode
        except subprocess.TimeoutExpired:
            return 99


def update(words: list[str]) -> int:
    source = os.environ.get("NEBULA_SOURCE", "")  # only for tests: a web folder with version.txt and main.tar.gz
    UPDATE.mkdir(parents=True, exist_ok=True)
    lock = (UPDATE / "lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        if "auto" in words:
            return 0
        raise Stop("an update is running already. Wait a minute, then try again.") from None
    mine, ready = version_of(APP), UPDATE / "ready"
    if "auto" not in words:
        there = online(source)
        if number(there) <= number(mine) and mine:
            say(f"You have the newest version ({mine}). To repair it: nebula --update --again")
            write_state("current", mine)
            if "--again" not in words:
                return 0
        say(f"Downloading version {there}...")
        root = download(source)
        lock.close()  # the installer may take a while, and starts the bar, which looks for updates too
        end = subprocess.run(["bash", str(root / "linux/install.sh"), *(["--yes"] if "--yes" in words else [])]).returncode
        if not end:
            shutil.rmtree(ready, ignore_errors=True)
            (UPDATE / "tries.txt").unlink(missing_ok=True)
            shutil.rmtree(UPDATE / "unpacked", ignore_errors=True)
            write_state("current", there)
        return end
    if not mine:
        return 0  # uninstalled in the meantime
    version = ""
    try:
        if "install" not in words:
            version = online(source)
            if number(version) <= number(mine):
                shutil.rmtree(ready, ignore_errors=True)
                write_state("current", mine)
                return 0
            if version_of(ready) != version or compare(ready)[0]:
                root = download(source)
                version = version_of(root)
                if number(version) <= number(mine):
                    write_state("current", mine)
                    return 0
                shutil.rmtree(ready, ignore_errors=True)
                root.rename(ready)
                shutil.rmtree(UPDATE / "unpacked", ignore_errors=True)
            if tries(version) >= 2:
                write_state("stopped", version, "Installing it did not work twice, so it is not tried again by itself. Run nebula --update in a terminal, or wait for the next version.")
            elif tries(version) == 1 and time.time() - (UPDATE / "tries.txt").stat().st_mtime < 12 * 3600:
                write_state("waiting", version, "Installing it did not work the first time. It is tried once more later today.")
            else:
                write_state("ready", version)
            return 0
        version = version_of(ready)
        if not version or number(version) <= number(mine):
            write_state("current", mine)
            return 0
        if compare(ready)[0]:
            shutil.rmtree(ready, ignore_errors=True)
            raise Stop("The downloaded files are damaged. They will be downloaded again.")
        # Written down first, so that a crash or power cut counts too
        write(UPDATE / "tries.txt", f"{version} {tries(version) + 1}")
        code = run_installer(ready, "--auto")
        if code == 5:
            (UPDATE / "tries.txt").unlink(missing_ok=True)
            write_state("stopped", version, "This version needs another program. Open a terminal and run: nebula --update")
            return 0
        if code:
            raise Stop(f"Version {version} did not work, so you still have {version_of(APP) or mine}.")
        (UPDATE / "tries.txt").unlink(missing_ok=True)
        shutil.rmtree(ready, ignore_errors=True)
        write_state("installed", version)
        return 0
    except Exception as error:
        write_state("stopped" if "install" in words and tries(version) >= 2 else "failed", version, str(error))
        return 1


# ------------------------------------------------ removing


def uninstall(words: list[str]) -> int:
    print("\n\033[35mRemoving NebulaMapper Taskbar\033[0m\n")
    keep = "--all" not in words
    if keep and "--yes" not in words and sys.stdin.isatty():
        keep = not input("  Press Enter to keep your settings for later, or type ALL to remove those too: ").strip().lower().startswith("all")
    if (CONF / "waybar/nebula.jsonc").is_file() and COMMAND.is_file():
        run(str(COMMAND), "waybar", "remove")
        say("Our buttons are off Waybar.")
    stop_bar()
    say("The bar is closed, and the panel of your desktop is back.")
    if "NebulaMapper" in (COMMAND.read_text(errors="replace") if COMMAND.is_file() else ""):
        COMMAND.unlink()
    START.unlink(missing_ok=True)
    for name in ("taskbar", "link", *(a[1] for a in APPS)):
        (MENU / f"nebula-{name}.desktop").unlink(missing_ok=True)
    if shutil.which("update-desktop-database"):
        run("update-desktop-database", str(MENU))
    if (BRIDGES / BRIDGE).is_dir():
        names = re.findall(r"'([^']+)'", run("gsettings", "get", "org.gnome.shell", "enabled-extensions"))
        if BRIDGE in names:
            names.remove(BRIDGE)
            run("gsettings", "set", "org.gnome.shell", "enabled-extensions", "[" + ", ".join(f"'{n}'" for n in names) + "]" if names else "@as []")
        shutil.rmtree(BRIDGES / BRIDGE, ignore_errors=True)
    shutil.rmtree(HOME, ignore_errors=True)
    if not keep:
        shutil.rmtree(CONFIG, ignore_errors=True)
    print("\n\033[32mDone.\033[0m" + (f" Your settings are still in {CONFIG}" if keep else ""))
    return 0


def main() -> int:
    if sys.version_info < (3, 10):
        print("Python 3.10 or newer is needed.", file=sys.stderr)
        return 1
    what = {"install": install, "update": update, "uninstall": uninstall}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    if not what:
        print(__doc__)
        return 1
    try:
        return what(sys.argv[2:])
    except KeyboardInterrupt:
        print()
        return 130
    except (Stop, OSError, subprocess.SubprocessError, tarfile.TarError) as error:
        print(f"\n\033[31mStopped: {error}\033[0m", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
