"""The pages of the settings that are about the computer itself. Each desktop only gets the rows it can really do."""

import os
import platform
import re
import shutil
from typing import Any

from nebula_apps import win
from nebula_apps.pages import Page, Row, head
from nebula_bar import power

GNOME, CINNAMON = "org.gnome.desktop.", "org.cinnamon.desktop."


def tool(title: str, names: tuple[str, ...], hint: str = "", words: str = "") -> list[Row]:
    """A program, if one of these is installed. A name can have arguments behind it."""
    for name in names:
        program, _, rest = name.partition(" ")
        if shutil.which(program):
            return [Row(title, hint, "link", more=(program, rest), words=words + " " + program)]
    return []


def panel(title: str, gnome: str = "", kde: str = "", xfce: str = "", cinnamon: str = "", mate: str = "", hint: str = "", words: str = "") -> list[Row]:
    """The window of the desktop's own settings."""
    kind = win._desktop()
    ways = {
        "gnome": (f"gnome-control-center {gnome}",) if gnome else (),
        "kde": (f"systemsettings {kde}", f"kcmshell6 {kde}", f"systemsettings5 {kde}") if kde else (),
        "xfce": (xfce,) if xfce else (),
        "cinnamon": (f"cinnamon-settings {cinnamon}",) if cinnamon else (),
        "mate": (mate,) if mate else (),
    }
    return tool(title, ways.get(kind, ()), hint, words)


def _none(*_: Any, **__: Any) -> list[Row]:
    return []


def gset(title: str, area: str, key: str, hint: str = "", on: Any = True, off: Any = False, words: str = "") -> list[Row]:
    """A switch of GNOME, Budgie or Cinnamon, if this desktop has it."""
    kind = win._desktop()
    schema = (CINNAMON if kind == "cinnamon" else GNOME) + area
    if kind not in ("gnome", "cinnamon") or win.setting(schema, key) is None:
        return []
    return [Row(title, hint, "switch", lambda: win.setting(schema, key) == on, lambda now: win.set_setting(schema, key, on if now else off), words=words)]


def slide(title: str, area: str, key: str, low: int, high: int, unit: str = "", much: float = 1, hint: str = "", words: str = "") -> list[Row]:
    kind = win._desktop()
    schema = (CINNAMON if kind == "cinnamon" else GNOME) + area
    if kind not in ("gnome", "cinnamon") or win.setting(schema, key) is None:
        return []
    return [Row(title, hint, "slider", lambda: round(float(win.setting(schema, key) or 0) * much), lambda v: win.set_setting(schema, key, v / much if much != 1 else v), (low, high, unit), words)]


def pick(title: str, area: str, key: str, choices: list[tuple[str, Any]], hint: str = "", words: str = "") -> list[Row]:
    kind = win._desktop()
    schema = (CINNAMON if kind == "cinnamon" else GNOME) + area
    if kind not in ("gnome", "cinnamon") or win.setting(schema, key) is None:
        return []
    return [Row(title, hint, "choice", lambda: win.setting(schema, key), lambda v: win.set_setting(schema, key, v), choices, words)]


def _brightness() -> list[Row]:
    rows = []
    for key, name in power.screens():
        rows.append(Row("Brightness" if name == "This screen" else f"Brightness of {name}", "", "slider", lambda key=key: power.bright(key) or 50, lambda v, key=key: power.set_bright(key, v), (1, 100, "%"), "bright dark dim screen"))
    return rows


def _modes() -> list[Row]:
    choices = [(title, title) for title, _ in power.modes()]
    return [Row("Power mode", "More battery, or more speed.", "choice", power.mode, power.set_mode, choices, "performance efficiency balanced battery")] if choices else []


def _first(*paths: str) -> str:
    for path in paths:
        try:
            with open(path, encoding="utf-8", errors="replace") as file:
                if text := file.read().strip("\0\n "):
                    return text
        except OSError:
            continue
    return ""


def graphics() -> str:
    names = []
    for line in win.quiet("lspci", timeout=5).splitlines() if shutil.which("lspci") else []:
        if match := re.search(r"(?:VGA compatible controller|3D controller|Display controller): (.*)", line):
            name = re.sub(r"\s*\(rev \w+\)$", "", match[1])
            inside = re.findall(r"\[([^\[\]]+)\]", name)
            maker = "NVIDIA" if "NVIDIA" in name else "AMD" if "AMD" in name or "ATI" in name else "Intel" if "Intel" in name else ""
            names.append(f"{maker} {inside[-1]}".strip() if inside and inside[-1] not in ("AMD/ATI",) else name)
    return ", ".join(dict.fromkeys(names))


_NAMES = {"gnome": "GNOME", "kde": "KDE Plasma", "xfce": "Xfce", "cinnamon": "Cinnamon", "mate": "MATE", "lxqt": "LXQt", "lxde": "LXDE", "budgie": "Budgie", "pantheon": "Pantheon", "deepin": "Deepin", "cosmic": "COSMIC", "hyprland": "Hyprland", "sway": "Sway", "niri": "niri", "bspwm": "bspwm", "i3": "i3", "river": "river", "labwc": "labwc", "wayfire": "Wayfire"}


def about() -> list[tuple[str, str]]:
    import psutil

    facts = dict(re.findall(r'(?m)^(\w+)="?([^"\n]*)"?$', _first("/etc/os-release", "/usr/lib/os-release")))
    from nebula_bar.desk import desk, session_name, wayland

    board = "/sys/class/dmi/id/"
    model = " ".join(dict.fromkeys(f"{_first(board + 'sys_vendor')} {_first(board + 'product_name')}".split()))
    chip = next((line.split(":", 1)[1].strip() for line in _first("/proc/cpuinfo").splitlines() if line.startswith("model name")), platform.machine())
    found = [
        ("PC name", platform.node()),
        ("System", facts.get("PRETTY_NAME", "Linux")),
        ("Kernel", platform.release()),
        ("Desktop", f"{_NAMES.get(session_name()) or os.environ.get('XDG_CURRENT_DESKTOP') or 'No name'} on {'Wayland' if wayland() else 'X11'}"),
        ("Our bar sees windows with", {"x11": "X11", "kwin": "KWin", "gnome": "our GNOME extension", "xwayland": "Xwayland, so only some of them", "hyprland": "Hyprland", "sway": "Sway", "niri": "niri", "wayland": "Wayland"}.get(desk().name, desk().name)),
        ("Model", model),
        ("Motherboard", _first(board + "board_name")),
        ("Processor", chip),
        ("Cores", f"{psutil.cpu_count(False) or '?'} cores, {psutil.cpu_count()} threads"),
        ("Graphics", graphics()),
        ("Memory", f"{psutil.virtual_memory().total / 1024**3:.0f} GB"),
        ("Folder", os.path.expanduser("~")),
    ]
    try:
        from nebula_bar.diagnose import summary

        found.extend(summary())
    except Exception:
        pass
    return [(name, value) for name, value in found if value]


def _other() -> bool:
    """Desktops whose mouse and keyboard we can't set ourselves."""
    return win._desktop() not in ("gnome", "cinnamon")


def _sleep() -> list[Row]:
    kind = win._desktop()
    schema = {"gnome": "org.gnome.settings-daemon.plugins.power", "cinnamon": "org.cinnamon.settings-daemon.plugins.power"}.get(kind, "")
    rows = pick("Turn the screen off after", "session", "idle-delay", [("Never", 0), ("1 minute", 60), ("3 minutes", 180), ("5 minutes", 300), ("10 minutes", 600), ("15 minutes", 900), ("30 minutes", 1800)], words="blank monitor") if kind == "gnome" else []
    if schema and win.setting(schema, "sleep-inactive-ac-timeout") is not None:

        def put(seconds: int) -> None:
            if win.setting(schema, "sleep-inactive-ac-type") is not None:
                win.set_setting(schema, "sleep-inactive-ac-type", "suspend" if seconds else "nothing")
            win.set_setting(schema, "sleep-inactive-ac-timeout", seconds)

        def now() -> int:
            return 0 if win.setting(schema, "sleep-inactive-ac-type") == "nothing" else int(win.setting(schema, "sleep-inactive-ac-timeout") or 0)

        rows.append(Row("Go to sleep after", "When the PC is plugged in.", "choice", now, put, [("Never", 0), ("15 minutes", 900), ("20 minutes", 1200), ("30 minutes", 1800), ("1 hour", 3600), ("2 hours", 7200)], "suspend"))
    return rows


def _panel(on: bool) -> None:
    win.reg_set(win.OWN_KEY, "HidePanel", int(on))
    power.in_thread(lambda: power.hide_panel(on))


def mine(found: list[Page]) -> list[Page]:
    """The pages about the bar itself, in the words of Linux and without what only Windows can do."""
    from nebula_bar.desk import desk

    words = {
        "Our own Alt+Tab menu": "Your desktop has one already, and most don't let it go. Turn that off in the desktop first.",
        "Print Screen takes a screenshot": "Ctrl+Print Screen saves the whole screen at once. Turn off the one of your desktop first.",
        "Windows keys open our apps": "Super+E files, Super+I settings, Super+R run, Super+dot emoji, Ctrl+Shift+Esc task manager.",
        "Remember what I copy": "Super+V or Ctrl+Alt+Shift+V shows it, to paste it again. It stays on this PC, and is gone when you sign out. Only what you pin is saved.",
        "Copy text from the screen": "Ctrl+Alt+5. For text that can't be selected, like in a video or a picture." + ("" if shutil.which("tesseract") else " Needs the program tesseract-ocr."),
    }
    names = {"Windows keys open our apps": "Super keys open our apps", "Install new versions by itself": "Install new versions by itself"}
    gone = {"Windows key opens the search", "Show Caps Lock and Num Lock", "Our own volume display"} | (set() if desk().name == "x11" else {"Our own Alt+Tab menu", "Alt+Tab shows all desktops"})
    for page in found:
        page.rows = [row for row in page.rows if row.title not in gone]
        for row in page.rows:
            row.hint = words.get(row.title, row.hint)
            row.title = names.get(row.title, row.title)
        if page.key == "bar":
            page.rows[1:1] = _place()
        if page.key == "bar" and win._desktop() in power.PANELS:
            page.rows[1:1] = [Row("Put the desktop's own panel away", "The one at the bottom hides while our bar runs, and comes back when it ends.", "switch", lambda: bool(win.reg_get(win.OWN_KEY, "HidePanel", 1)), _panel, words="dock taskbar panel hide twice")]
    return found


def _place() -> list[Row]:
    """How high our bar is, and Waybar next to it."""
    from nebula_apps import hub
    from nebula_bar import bar, waybar
    from nebula_bar.desk import desk

    def again() -> None:
        if bar.all_bars is not None:
            bar.all_bars.again()

    def lift(much: int) -> None:
        win.reg_set(win.OWN_KEY, "BarUp", int(much))
        again()

    def check() -> None:
        from nebula_bar.diagnose import report

        hub.card.emit("Diagnostics", report())

    def which(kind: str) -> None:
        win.reg_set(win.OWN_KEY, "Waybar", kind)
        waybar.running(True)
        if kind == "alone" and not waybar.in_use():
            hub.card.emit("Our bar is away", "Add our buttons to Waybar too, one line below. The shortcuts open everything as before.")
        again()

    def buttons(on: bool) -> None:
        said = waybar.add() if on else waybar.remove()
        hub.card.emit("Waybar", said)

    rows = []
    if desk().own_bar:
        rows.append(Row("How high it sits", "Pixels above the edge of the screen, for a bar that floats.", "slider", lambda: int(win.reg_get(win.OWN_KEY, "BarUp", 0) or 0), lift, (0, 40, " px"), "position gap margin float bottom"))
    if waybar.there():
        rows.append(head("Waybar"))
        if desk().own_bar:
            rows.append(Row("Which bar you want", "Ours stays at the bottom and never lies over Waybar. Only Waybar: our apps, popups and shortcuts still work.", "choice", lambda: win.reg_get(win.OWN_KEY, "Waybar", "both"), which, [("Both", "both"), ("Only Waybar", "alone")], "waybar hyprland sway panel"))
        rows.append(Row("Our buttons on Waybar", "The star menu, music, weather, focus timer and messages. A copy of your settings is made first, and off takes them away again.", "switch", waybar.in_use, buttons, words="waybar module custom hyprland sway"))
    rows.append(head("If something is wrong"))
    rows.append(Row("Check the bar", "Shows the compositor, renderer and layer-shell state with a report you can copy. Also in a terminal: nebula doctor.", "button", set=check, more="Show report", words="doctor diagnose report layer shell niri wayland"))
    return rows


_ACCENTS = [(name.capitalize(), name) for name in ("blue", "teal", "green", "yellow", "orange", "red", "pink", "purple", "slate")]


def pages() -> list[Page]:
    system = [
        head("Screens"),
        Row("Screens", kind="screens", words="resolution refresh rate monitor hz display size"),
        *_brightness(),
        Row("Night light", kind="night", words="blue light warm evening color temperature"),
        *panel("Size and order of your screens", "display", "kcm_kscreen", "xfce4-display-settings", "display", "mate-display-properties", words="scale arrange monitor"),
        head("Sound"),
        Row("Sound", kind="sound", words="volume speaker output mute headphones"),
        Row("Volume of every program", kind="mixer", words="mixer app volume louder quieter"),
        Row("Microphone", kind="microphone", words="mic input record level mute"),
        head("Notifications"),
        Row("Do not disturb", "Messages wait in the list until this is off.", "switch", power.quiet, power.set_quiet, words="quiet focus notifications"),
        *panel("Notifications per program", "notifications", "kcm_notifications", "xfce4-notifyd-config", "notifications", "mate-notification-properties"),
        head("Power"),
        *_modes(),
        *_sleep(),
        Row("Battery", kind="battery", words="health capacity cycles charge laptop"),
        head("Storage"),
        Row("Drives", kind="drives", words="disk space storage free full ssd"),
        *tool("What takes up space", ("baobab", "filelight", "qdirstat"), words="disk usage big files"),
        Row("Health of your drives", kind="disks", words="smart broken ssd hard drive"),
        head("This PC"),
        Row("About this PC", kind="about", words="version kernel specs processor memory name graphics motherboard"),
        Row("Name of this PC", kind="name", words="rename computer hostname"),
        Row("What went wrong lately", kind="problems", words="errors journal log crash"),
        Row("Services", kind="services", words="background systemd start stop"),
    ]
    devices = [
        Row("Radios", kind="radios", more="blue", words="bluetooth on off"),
        Row("Bluetooth devices", kind="bluetooth", words="pair connect headphones controller remove battery"),
        head("Printers"),
        Row("Printers", kind="printers", words="print scanner queue"),
        head("Mouse"),
        *slide("Pointer speed", "peripherals.mouse", "speed", -100, 100, "", 100, words="mouse sensitivity"),
        *pick("Mouse acceleration", "peripherals.mouse", "accel-profile", [("As the mouse wants", "default"), ("Off, for games", "flat"), ("On", "adaptive")], "Off moves the same distance however fast you are.", "flat adaptive precision"),
        *gset("Scroll the other way", "peripherals.mouse", "natural-scroll", "The page follows your finger, like on a phone.", words="natural reverse"),
        *gset("Swap the left and right button", "peripherals.mouse", "left-handed", words="left handed"),
        *(panel if _other() else _none)("Mouse", "mouse", "kcm_mouse", "xfce4-mouse-settings", "mouse", "mate-mouse-properties"),
        head("Touchpad"),
        *gset("Tap to click", "peripherals.touchpad", "tap-to-click", words="laptop"),
        *gset("Two fingers scroll", "peripherals.touchpad", "two-finger-scrolling-enabled", words="laptop"),
        *gset("Off while you type", "peripherals.touchpad", "disable-while-typing", words="laptop palm"),
        head("Keyboard"),
        *slide("Repeat delay", "peripherals.keyboard", "delay", 150, 1000, " ms", words="keyboard"),
        *slide("Time between repeats", "peripherals.keyboard", "repeat-interval", 10, 100, " ms", hint="Lower is faster.", words="keyboard speed"),
        *gset("Num Lock stays as it was", "peripherals.keyboard", "remember-numlock-state", words="numlock"),
        *panel("Keyboard layouts", "keyboard", "kcm_keyboard", "xfce4-keyboard-settings", "keyboard", "mate-keyboard-properties", words="layout language"),
    ]
    network = [
        Row("Your connections", kind="addresses", words="ip address speed"),
        Row("Wi-Fi", kind="radios", more="wifi", words="wifi wireless on off"),
        Row("Wi-Fi networks", kind="wifi", words="wireless network password connect saved qr code hidden"),
        Row("Adapters", kind="adapters", words="ethernet cable dns ip mac adapter"),
        head("Share and hide"),
        Row("Hotspot", kind="hotspot", words="tethering share internet phone"),
        Row("VPN", kind="vpn", words="vpn tunnel wireguard openvpn"),
        Row("Proxy", kind="proxy", words="proxy server"),
        *tool("Firewall", ("firewall-config", "gufw"), words="security ports"),
    ]
    looks = [
        Row("Wallpaper", kind="wallpaper", words="background picture desktop"),
        Row("Change it by itself", kind="slides", words="slideshow wallpaper"),
        Row("Dark mode in apps", "For programs that follow the desktop.", "switch", win.dark_mode, win.set_dark_mode, words="light theme"),
        *(pick("Accent color", "interface", "accent-color", _ACCENTS, words="colour highlight")),
        *slide("Size of text", "interface", "text-scaling-factor", 80, 200, "%", 100, words="font bigger smaller scale"),
        *slide("Size of the pointer", "interface", "cursor-size", 16, 96, "", words="mouse cursor"),
        *gset("Animations", "interface", "enable-animations", "Windows and menus move. Off feels faster.", words="motion effects"),
        *gset("Hot corner", "interface", "enable-hot-corners", "The mouse in the top left corner shows all windows.", words="activities overview"),
        *gset("Battery in percent", "interface", "show-battery-percentage"),
        *panel("All looks", "background", "kcm_lookandfeel", "xfce4-appearance-settings", "themes", "mate-appearance-properties", words="theme icons fonts"),
        *tool("Tweaks", ("gnome-tweaks", "refine"), words="fonts title bar buttons"),
        *tool("Extensions", ("gnome-extensions-app", "extension-manager"), words="gnome shell"),
    ]
    apps = [
        head("Starts when you sign in"),
        Row("Startup apps", kind="startup", words="autostart boot begin"),
        head("Installed"),
        *tool("Get and remove programs", ("gnome-software", "plasma-discover", "mintinstall", "pamac-manager", "snap-store", "software-center", "octopi", "cosmic-store"), words="uninstall install store software flatpak"),
        head("Which program opens what"),
        Row("Which program opens what", kind="defaults", words="default browser mail music player pictures pdf"),
    ]
    update = [Row("Updates of your system", kind="osupdates", words="upgrade packages security apt dnf pacman flatpak")]
    account = [
        Row("You", kind="you", words="account name user lock"),
        head("Users"),
        Row("Users", kind="users", words="add user remove administrator password"),
        *gset("Lock when the screen turns off", "screensaver", "lock-enabled", words="password security"),
    ]
    time = [
        Row("Clock", kind="clock", words="time date"),
        Row("Time zone and clock", kind="zone", words="time zone automatic sync internet set date"),
        *panel("Region and language", "region", "kcm_regionandlang", "", "", "", words="format locale"),
        *gset("Week numbers in the calendar", "calendar", "show-weekdate"),
    ]
    privacy = [
        *gset("Remember recent files", "privacy", "remember-recent-files", words="history"),
        *gset("Empty the trash by itself", "privacy", "remove-old-trash-files", "What is older than a month.", words="bin delete"),
        *gset("Delete temporary files by itself", "privacy", "remove-old-temp-files", words="clean"),
        *gset("Programs may use the camera", "privacy", "disable-camera", on=False, off=True, words="webcam"),
        *gset("Programs may use the microphone", "privacy", "disable-microphone", on=False, off=True),
    ]
    access = [
        *gset("Bigger contrast", "a11y.interface", "high-contrast", words="see eyes"),
        *gset("Zoom", "a11y.applications", "screen-magnifier-enabled", words="magnifier bigger"),
        *gset("Read the screen aloud", "a11y.applications", "screen-reader-enabled", words="orca voice blind"),
        *gset("Keyboard on the screen", "a11y.applications", "screen-keyboard-enabled", words="touch"),
        *gset("Sticky keys", "a11y.keyboard", "stickykeys-enable", "Press Shift, Ctrl and Alt one after the other."),
        *(panel if _other() else _none)("All of it", "universal-access", "kcm_access", "xfce4-accessibility-settings", "universal-access", "mate-at-properties", words="accessibility"),
    ]
    tools = [
        Row("Terminal", "", "link", more=("terminal", ""), words="console shell command"),
        *tool("The desktop's own settings", ("gnome-control-center", "systemsettings", "xfce4-settings-manager", "cinnamon-settings", "mate-control-center", "lxqt-config")),
        *tool("System monitor", ("gnome-system-monitor", "plasma-systemmonitor", "resources", "missioncenter", "xfce4-taskmanager", "mate-system-monitor", "lxtask")),
        *tool("Logs", ("gnome-logs", "ksystemlog", "logview"), words="errors journal"),
        *tool("Every hidden setting", ("dconf-editor",), "Careful in there.", "registry"),
        *tool("Steam", ("steam",), words="games"),
        *tool("Lutris", ("lutris",), words="games wine"),
        *tool("Bottles", ("bottles",), words="wine windows programs"),
    ]
    found = [
        Page("system", "System", "\ue7f9", system),
        Page("devices", "Bluetooth and devices", "\ue772", devices),
        Page("network", "Network", "\ue701", network),
        Page("look", "Personalization", "\ue8b9", looks),
        Page("apps", "Apps", "\ue71d", apps),
        Page("accounts", "You", "\ue77b", account),
        Page("time", "Time and language", "\ue823", time),
        Page("access", "Accessibility", "\ue776", access),
        Page("privacy", "Privacy", "\uea18", privacy),
        Page("update", "Linux updates", "\ue895", update),
        Page("tools", "Tools", "\ue90f", tools),
    ]
    for page in found:
        page.rows = _tidy(page.rows)
        if page.key in ("devices", "network", "look") and not any(row.kind in ("switch", "slider", "choice", "link") and "Dark mode" not in row.title for row in page.rows):
            page.rows.append(Row("The rest of this is in the settings of your desktop.", kind="note"))
    return [page for page in found if page.rows]


def _tidy(rows: list[Row]) -> list[Row]:
    """Without titles that have nothing under them."""
    return [row for i, row in enumerate(rows) if row.kind != "head" or (i + 1 < len(rows) and rows[i + 1].kind != "head")]


