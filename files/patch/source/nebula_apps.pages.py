"""What is in the Settings app. Each row is a switch, a slider, a choice, a button, or a link to the page in
Windows Settings for the things only Windows itself can change (passwords, updates, pairing and so on)."""

import os
import platform
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from nebula_apps import calm, win

PERSONAL = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
CONSENT = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
CONTENT = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
GAMEBAR = r"Software\Microsoft\GameBar"
CAPTURE = r"Software\Microsoft\Windows\CurrentVersion\GameDVR"
DESKTOP = r"Control Panel\Desktop"


@dataclass
class Row:
    title: str
    hint: str = ""
    kind: str = "link"  # link, switch, slider, choice, button, text, head, or the name of a special part
    get: Callable[[], Any] | None = None
    set: Callable[[Any], Any] | None = None
    more: Any = None  # link: address, slider: (low, high, unit), choice: [(name, value)], button: its text
    words: str = ""  # more words the search finds this row by


@dataclass
class Page:
    key: str
    title: str
    icon: str
    rows: list[Row]


def head(title: str) -> Row:
    return Row(title, kind="head")


def link(title: str, address: str, hint: str = "", words: str = "") -> Row:
    return Row(title, hint, "link", more="ms-settings:" + address, words=words + " " + address.replace("-", " "))


def run(title: str, program: str, hint: str = "", arguments: str = "", words: str = "") -> Row:
    return Row(title, hint, "link", more=(program, arguments), words=words)


def value(title: str, path: str, name: str, on: Any = 1, off: Any = 0, start: Any = None, hint: str = "", after: Callable[[], Any] | None = None, words: str = "") -> Row:
    """A switch that is one value in the registry. start is what Windows does when the value is not there."""

    def change(now: bool) -> None:
        win.reg_set(path, name, on if now else off)
        if after:
            after()

    return Row(title, hint, "switch", lambda: win.reg_get(path, name, on if start is None else start) == on, change, words=words)


def access(title: str, name: str) -> Row:
    path = CONSENT + "\\" + name

    def change(now: bool) -> None:
        win.reg_set(path, "Value", "Allow" if now else "Deny")

    return Row(title, "", "switch", lambda: win.reg_get(path, "Value", "Allow") != "Deny", change, words="privacy permission access " + name)


def system_switch(title: str, read: int, write: int, hint: str = "", words: str = "") -> Row:
    return Row(title, hint, "switch", lambda: win.spi_number(read) != 0, lambda on: win.spi_set(read, write, int(on)), words=words)


def system_slider(title: str, read: int, write: int, low: int, high: int, hint: str = "", unit: str = "", words: str = "") -> Row:
    return Row(title, hint, "slider", lambda: win.spi_number(read), lambda v: win.spi_set(read, write, int(v)), (low, high, unit), words)


# ------------------------------------------------ things that need a little more


def _sticky(read: int, title: str, hint: str) -> Row:
    return Row(title, hint, "switch", lambda: bool(win.key_help(read) & 4), lambda on: win.set_key_help(read, 4, on), words="sticky filter toggle keys shift five times")


def _minutes(part: str, name: str, change: str, title: str, hint: str) -> Row:
    """How long until the screen or the PC goes to sleep. The last two numbers powercfg prints are plugged in and battery."""

    def read() -> int:
        found = re.findall(r"0x([0-9a-fA-F]{8})", win.quiet("powercfg", "/q", "SCHEME_CURRENT", part, name))
        return int(found[-2], 16) // 60 if len(found) > 1 else 0

    def write(minutes: int) -> None:
        win.in_background(lambda: win.quiet("powercfg", "/change", change, str(minutes)))

    steps = [1, 2, 3, 5, 10, 15, 20, 25, 30, 45, 60, 120, 180, 240, 300]
    choices = [(f"{m} minutes" if 1 < m < 60 else "1 minute" if m == 1 else "1 hour" if m == 60 else f"{m // 60} hours", m) for m in steps] + [("Never", 0)]
    return Row(title, hint, "slow choice", read, write, choices, "sleep screen off power timeout")


def _power_modes() -> list[tuple[str, Any]]:
    from core.widgets.services.power_mode import power_mode_api

    return [(name, name) for name, _ in power_mode_api.get_modes()] if power_mode_api.is_mode_supported() else []


def _power_mode() -> str:
    from core.widgets.services.power_mode import power_mode_api

    now = power_mode_api.get_active_mode()
    return now[0] if now else ""


def _set_power_mode(name: str) -> None:
    from core.widgets.services.power_mode import power_mode_api

    for known, guid in power_mode_api.get_modes():
        if known == name:
            power_mode_api.set_mode(guid)


def about() -> list[tuple[str, str]]:
    if win.LINUX:
        from nebula_bar.pages import about as here

        return here()
    import psutil

    now = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    build = win.reg_get(now, "CurrentBuild", "", win.HKLM)
    name = str(win.reg_get(now, "ProductName", "Windows", win.HKLM))
    if str(build).isdigit() and int(build) >= 22000:
        name = name.replace("Windows 10", "Windows 11")
    bios = r"HARDWARE\DESCRIPTION\System\BIOS"
    graphics = [
        str(item.get("DriverDesc"))
        for _, item in win.reg_children(r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}", win.HKLM)
        if item.get("DriverDesc") and "Basic" not in str(item.get("DriverDesc"))
    ]
    model = " ".join(str(win.reg_get(bios, part, "", win.HKLM)) for part in ("SystemManufacturer", "SystemProductName")).strip()
    return [
        ("PC name", platform.node()),
        ("Windows", f"{name} {win.reg_get(now, 'DisplayVersion', '', win.HKLM)}"),
        ("Build", f"{build}.{win.reg_get(now, 'UBR', 0, win.HKLM)}"),
        ("Model", model or "Unknown"),
        ("Motherboard", str(win.reg_get(bios, "BaseBoardProduct", "Unknown", win.HKLM))),
        ("Processor", str(win.reg_get(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString", "Unknown", win.HKLM)).strip()),
        ("Cores", f"{psutil.cpu_count(False) or '?'} cores, {psutil.cpu_count()} threads"),
        ("Graphics", ", ".join(dict.fromkeys(graphics)) or "Unknown"),
        ("Memory", f"{psutil.virtual_memory().total / 1024**3:.0f} GB"),
        ("Folder", os.path.expanduser("~")),
    ]


def addresses() -> list[tuple[str, str]]:
    """The network connections that are up, and what they are called on the network."""
    import socket

    import psutil

    found = []
    states = psutil.net_if_stats()
    for name, parts in psutil.net_if_addrs().items():
        here = [p.address for p in parts if p.family == socket.AF_INET and not p.address.startswith(("127.", "169.254."))]
        if here and name in states and states[name].isup:
            speed = states[name].speed
            found.append((name, ", ".join(here) + (f"   {speed} Mbps" if speed else "")))
    return found or [("Network", "Not connected")]


def _folders() -> None:
    win.tell_folders()


def _colors() -> None:
    win.tell("ImmersiveColorSet")


def _snap(on: bool) -> None:
    win.reg_set(DESKTOP, "WindowArrangementActive", "1" if on else "0")
    win.spi_param(0x83, int(on))


def _own(name: str, title: str, hint: str, start: int = 1, words: str = "") -> Row:
    return value(title, win.OWN_KEY, name, start=start, hint=hint, words=words)


SLIDES = [("Never", 0), ("Every 15 minutes", 15), ("Every hour", 60), ("Every 6 hours", 360), ("Every day", 1440)]


def _set_slides(minutes: int) -> None:
    import time

    win.reg_set(win.OWN_KEY, "SlidesLast", int(time.time()))
    win.reg_set(win.OWN_KEY, "Slides", int(minutes))


CORNERS = [("Top left", "tl"), ("Top right", "tr"), ("Bottom left", "bl"), ("Bottom right", "br")]


def _set_clips(on: bool) -> None:
    from nebula_apps import clips

    clips.set_on(on)


def _shot(mode: str) -> str:
    from nebula_apps import capture

    capture.start(mode)
    return "quiet"  # a word on the screen would be in the picture


def _open(what: str) -> None:
    from nebula_apps.hub import open_app

    open_app(what)


def _bar() -> list[Row]:
    from nebula_apps import choices

    def part(name: str, title: str, hint: str) -> Row:
        return Row(title, hint, "switch", lambda: choices.is_on(name), lambda on: choices.switch(name, on), words="bar part show hide off " + name)

    titles = {"launcher_island": "Left side", "stats_island": "Your PC in numbers", "media_island": "Music", "tools_island": "Tools", "tray_island": "Right side"}
    rows = [
        Row("What you switch off stays off, also after a restart or an update. The keys of a part stop with it, unless it says otherwise.", kind="note"),
        head("Clock and units"),
        Row("24-hour clock", "", "switch", choices.clock24, choices.set_clock24, words="time am pm"),
        Row("Date next to the clock", "", "switch", choices.date, choices.set_date, words="day calendar"),
        Row("Celsius", "Off is Fahrenheit.", "switch", choices.metric, choices.set_metric, words="metric units temperature weather"),
        Row("Look of the music bars", "", "choice", choices.music_style, choices.set_music_style, [("Bars", "bars"), ("Waves", "waves"), ("Dots", "dots")], "visualizer sound"),
    ]
    for island, parts in choices.ISLANDS.items():
        rows.append(head(titles[island]))
        rows += [part(*p) for p in parts if p[0] not in choices.FIXED]
        if island == "launcher_island":
            rows.append(part("desktops", "Desktop numbers", ""))
    rows += [head("All of them"), Row("Everything back on the bar", "If the screen is too narrow, the bar still leaves out what does not fit.", "button", set=choices.back_to_all, more="Show all", words="reset")]
    return rows


def ours() -> list[Page]:
    """The pages about the taskbar itself. Linux has the same ones."""
    return [
        Page("home", "Home", "\ue80f", [Row("Home", kind="home")]),
        Page(
            "theme",
            "Nebula theme",
            "\ue790",
            [
                Row("Theme maker", kind="theme", words="colors color theme maker transparent transparency opacity popups bar icons preset"),
                Row("Your own style", "For anything the theme maker does not have.", "button", set=lambda: win.open_it("notepad.exe", '"' + os.path.join(_config(), "my-style.css") + '"'), more="Edit", words="css"),
            ],
        ),
        Page("bar", "The bar", "\ue7f4", _bar()),
        Page("windows", "Open windows", "\ue8a9", [Row("Which windows you see", kind="openwindows", words="game missing bar alt tab hide show window beat saber")]),
        Page(
            "setups",
            "My setups",
            "\ue74e",
            [
                Row("Your setups", kind="setups", words="backup save restore profile export settings"),
                head("Day and night"),
                Row("Day and night", kind="daynight", words="schedule time automatic dark light evening morning"),
            ],
        ),
        Page("widgets", "Desktop cards", "\ue7f9", [Row("Desktop cards", kind="widgets", words="widgets clock weather music calendar note countdown pictures desktop gadgets")]),
        Page(
            "routines",
            "Routines",
            "\ue916",
            [
                Row("Routines", kind="routines", words="automation automatic schedule when program starts away battery do by itself"),
                head("Reminders"),
                Row("Reminders", kind="reminders", words="timer alarm remind me"),
            ],
        ),
        Page("wheel", "The wheel", "\ue739", [Row("Hold Ctrl+Alt and press the key left of 1. Move to one and let go, or click it.", kind="note"), Row("The wheel", kind="wheel", words="radial menu quick launch circle ring mouse")]),
        Page("shortcuts", "Shortcuts", "\ue765", [Row("Click the keys of one to change them.", kind="note"), Row("Shortcuts", kind="keys", words="keyboard hotkeys keys shortcut change broken")]),
        Page("screentime", "Your time", "\ue9f9", [Row("Your time", kind="screentime", words="screen time usage hours programs limit break statistics how long")]),
        Page(
            "extras",
            "Extras",
            "\ue945",
            [
                head("Games"),
                Row("Game mode", kind="game", words="fps performance quiet do not disturb play"),
                _own("GameAuto", "Game mode by itself", "When a game fills the screen, and off again after it. Browsers and video players don't count.", 0, "game mode automatic"),
                _own("Rest", "The bar rests during games", "While a game or video fills the screen, the bar does less and leaves more power to it.", words="game mode performance fps optimize"),
                _own("OverlayGames", "Numbers over games", "Processor, graphics card, heat, memory and the time, in a corner. Clicks go through it. Some games only show it in a borderless window.", 0, "overlay fps monitor temperature gpu cpu performance hud"),
                _own("Overlay", "Numbers all the time", "Also without a game. Ctrl+Alt+Shift+O.", 0, "overlay monitor temperature gpu cpu hud"),
                Row("Corner for the numbers", "", "choice", lambda: win.reg_get(win.OWN_KEY, "OverlayCorner", "tl"), lambda v: win.reg_set(win.OWN_KEY, "OverlayCorner", v), CORNERS, "overlay position"),
                head("Clipboard"),
                Row("Remember what I copy", "Win+V or Ctrl+Alt+Shift+V shows it, to paste it again. It stays on this PC, and is gone when you sign out. Only what you pin is saved.", "switch", lambda: win.reg_get(win.OWN_KEY, "Clips", 0) == 1, _set_clips, words="clipboard history copy paste"),
                head("Screenshots"),
                Row("Take one", "Ctrl+Alt+4. Copy it, draw on it, pin it over your windows, or read the text in it. Saved in Pictures > Screenshots.", "button", set=lambda: _shot("area"), more="Take one", words="screenshot screen capture snip pin"),
                Row("Copy text from the screen", "Ctrl+Alt+5. For text that can't be selected, like in a video or a picture.", "button", set=lambda: _shot("text"), more="Read text", words="ocr read text screen"),
                Row("Record a GIF", "Drag over the part you want, up to a minute.", "button", set=lambda: _shot("gif"), more="Record", words="record screen video gif clip"),
                _own("PrintKey", "Print Screen takes our screenshots", "Ctrl+Print Screen saves the whole screen at once.", 0, "printscreen key prtsc"),
                head("Calm sounds"),
                Row("Play", "For work, reading or sleep. It is made on this PC and goes on until you stop it.", "choice", calm.now, lambda kind: win.in_background(lambda: calm.play(kind)), [("Off", ""), *((name, kind) for kind, name in calm.KINDS.items())], "rain waves noise white brown sleep focus relax ambient"),
                Row("How loud", "", "slider", calm.volume, lambda v: win.in_background(lambda: calm.set_volume(int(v))), (5, 100, "%"), "rain waves volume"),
                head("You"),
                Row("Rest your eyes", "A small card tells you to look away, when you have been at the screen that long. Never during a game or video.", "choice", lambda: int(win.reg_get(win.OWN_KEY, "Eyes", 0) or 0), lambda v: win.reg_set(win.OWN_KEY, "Eyes", int(v)), [("Never", 0), ("Every 20 minutes", 20), ("Every 40 minutes", 40), ("Every hour", 60)], "break health pause remind stretch 20-20-20"),
                head("Keys and windows"),
                _own("AltTab", "Our own Alt+Tab menu", "Off gives you the normal one back.", words="alt tab window switcher"),
                _own("AltTabAll", "Alt+Tab shows all desktops", "Off shows only the windows of the desktop you are on.", words="alt tab window switcher virtual desktop everything"),
                _own("OurApps", "Windows keys open our apps", "Win+E files, Win+I settings, Win+R run, Win+dot emoji, Win+Shift+S screenshot, Ctrl+Shift+Esc task manager.", 0 if win.LINUX else 1, "explorer task manager keys default replace run emoji"),
                _own("VolumeKeys", "Our own volume display", "The volume keys show how loud it is in our look, above the bar.", words="osd sound keys flyout louder"),
                Row(
                    "Windows key opens the search",
                    "Off opens the normal Start menu.",
                    "switch",
                    lambda: win.reg_get(win.OWN_KEY, "WindowsKey", "search") != "start",
                    lambda on: win.reg_set(win.OWN_KEY, "WindowsKey", "search" if on else "start"),
                    words="start menu win key",
                ),
                _own("Glow", "Glowing window borders", "The window you are using gets a glowing edge.", words="border glow"),
                _own("Awake", "Keep the PC awake", "No sleep and no screen off while this is on.", 0, "caffeine sleep"),
            ],
        ),
        Page(
            "care",
            "Updates and care",
            "\ue90f",
            [
                Row("NebulaMapper Taskbar", kind="updates", words="update version new github check automatic"),
                _own("AutoUpdate", "Install new versions by itself", "Right after you sign in, or when nobody has used the PC for 5 minutes. Never during a game or video.", words="update automatic github"),
                head("Is everything all right?"),
                Row("Check the taskbar", kind="check", words="health problem broken repair fix restart bar log error report"),
                head("Make room"),
                Row("Clean up", kind="clean", words="temporary files junk recycle bin disk space delete free"),
            ],
        ),
    ]


def pages() -> list[Page]:
    if win.LINUX:
        from nebula_bar.pages import mine, pages as here

        return mine(ours()) + here()
    return ours() + [
        Page(
            "system",
            "System",
            "\ue7f9",
            [
                head("Screen"),
                Row("Screens", kind="screens", words="display monitor resolution refresh rate hz brightness hertz"),
                link("Size of text and apps", "display", "Scale, HDR, and how your screens are placed.", "scale dpi hdr orientation rotate multiple displays"),
                link("Night light", "nightlight", "Warmer colors in the evening.", "blue light"),
                link("Graphics", "display-advancedgraphics", "Which GPU an app uses.", "gpu hardware acceleration vrr"),
                head("Sound"),
                Row("Sound", kind="sound", words="volume speaker output device mute headphones audio"),
                link("All sound settings", "sound", "Microphone, balance and surround sound.", "input microphone spatial"),
                Row("Volume of every program", kind="mixer", words="mixer app volume louder quieter"),
                run("Classic sound window", "control.exe", "Recording devices and system sounds.", "mmsys.cpl", "recording playback"),
                head("Notifications"),
                value("Notifications", r"Software\Microsoft\Windows\CurrentVersion\PushNotifications", "ToastEnabled", hint="Messages from apps in the corner of the screen."),
                value("Tips from Windows", CONTENT, "SubscribedContent-338389Enabled", words="suggestions ads"),
                link("Notifications per app", "notifications", words="toast banner sounds"),
                link("Do not disturb and focus", "quiethours", words="focus assist quiet hours"),
                head("Power"),
                Row("Power mode", "More battery, or more speed.", "choice", _power_mode, _set_power_mode, _power_modes, "performance efficiency balanced battery"),
                _minutes("SUB_VIDEO", "VIDEOIDLE", "monitor-timeout-ac", "Turn the screen off after", "When the PC is plugged in."),
                _minutes("SUB_SLEEP", "STANDBYIDLE", "standby-timeout-ac", "Go to sleep after", "When the PC is plugged in."),
                link("Power and battery", "powersleep", words="lid button hibernate battery saver"),
                link("Energy recommendations", "energyrecommendations"),
                head("Storage"),
                Row("Drives", kind="drives", words="disk space storage free full ssd"),
                value("Storage Sense", r"Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", "01", start=0, hint="Windows cleans up temporary files by itself.", words="clean"),
                Row("What fills the drive", "Every folder as a block, as big as what is in it.", "button", set=lambda: _open("space"), more="Look", words="disk usage storage big files folder size"),
                link("Storage in Windows", "storagesense", words="temporary files cleanup recommendations"),
                link("Disks and volumes", "disksandvolumes", words="partition format"),
                head("Multitasking"),
                Row("Snap windows", "Drag a window to an edge to give it that half.", "switch", lambda: str(win.reg_get(DESKTOP, "WindowArrangementActive", "1")) == "1", _snap, words="split half"),
                value("Suggest a window for the other half", win.ADVANCED, "SnapAssist", words="snap assist"),
                value("Layouts when you point at maximize", win.ADVANCED, "EnableSnapAssistFlyout", words="snap layouts"),
                value("Shake a window to minimize the others", win.ADVANCED, "DisallowShaking", on=0, off=1, start=1, words="title bar shake"),
                link("All multitasking settings", "multitasking", words="desktops virtual"),
                head("Clipboard"),
                value("Clipboard history", r"Software\Microsoft\Clipboard", "EnableClipboardHistory", start=0, hint="Win+V shows what you copied before.", words="copy paste"),
                link("Clipboard on your other devices", "clipboard", words="sync"),
                head("This PC"),
                Row("About this PC", kind="about", words="version build specs processor memory name graphics motherboard bios"),
                link("Rename this PC", "about", words="computer name specifications domain"),
                link("Activation", "activation", words="product key license"),
                link("Fix problems", "troubleshoot", words="troubleshooter repair"),
                link("Recovery", "recovery", "Reset this PC or go back to an older version.", "reset restore reinstall"),
                link("Projecting to this PC", "project", words="miracast cast"),
                link("Nearby sharing", "crossdevice", words="share"),
                link("Remote Desktop", "remotedesktop", words="rdp"),
                link("For developers", "developers", words="developer mode sudo terminal"),
            ],
        ),
        Page(
            "devices",
            "Bluetooth and devices",
            "\ue772",
            [
                Row("Radios", kind="radios", more="blue", words="bluetooth on off"),
                link("Bluetooth devices", "bluetooth", "Add a device or remove one.", "pair connect headphones controller"),
                link("Printers and scanners", "printers", words="print"),
                link("Your phone", "mobile-devices", words="phone link android iphone"),
                link("Cameras", "camera", words="webcam"),
                head("Mouse"),
                system_slider("Pointer speed", 0x70, 0x71, 1, 20, words="mouse sensitivity"),
                Row("Mouse acceleration", "Called enhance pointer precision. Many gamers turn it off.", "switch", win.precise_pointer, win.set_precise_pointer, words="enhance pointer precision"),
                Row("Lines per scroll step", "", "slider", lambda: win.spi_number(0x68), lambda v: win.spi_param(0x69, v), (1, 20, ""), "wheel mouse"),
                system_switch("Scroll the window under the mouse", 0x201C, 0x201D, "Also when you use another window.", "inactive windows wheel"),
                Row("Swap the left and right button", "", "switch", lambda: win.metric(23) != 0, lambda on: win.spi_param(0x21, int(on)), words="left handed primary button"),
                Row("Double-click speed", "Lower is faster.", "slider", win.double_click_time, lambda v: win.spi_param(0x20, v), (200, 900, " ms"), "mouse"),
                link("Pointer size and color", "easeofaccess-mousepointer", words="cursor"),
                run("Classic mouse window", "control.exe", "Pointer pictures and more.", "main.cpl", "cursor scheme"),
                link("Touchpad", "devices-touchpad", words="gestures laptop"),
                head("Keyboard"),
                Row("Repeat delay", "How long to hold a key before it repeats.", "slider", lambda: win.spi_number(0x16), lambda v: win.spi_param(0x17, v), (0, 3, ""), "keyboard"),
                Row("Repeat speed", "", "slider", lambda: win.spi_number(0x0A), lambda v: win.spi_param(0x0B, v), (0, 31, ""), "keyboard"),
                value("Print Screen opens the snipping tool", r"Control Panel\Keyboard", "PrintScreenKeyForSnippingEnabled", words="screenshot capture"),
                link("Typing", "typing", "Autocorrect and suggestions.", "spelling autocorrect"),
                link("Pen", "pen", words="ink stylus"),
                head("Other"),
                value("AutoPlay", r"Software\Microsoft\Windows\CurrentVersion\Explorer\AutoplayHandlers", "DisableAutoplay", on=0, off=1, start=0, hint="Asks what to do when you plug in a drive.", words="usb stick"),
                link("AutoPlay per drive", "autoplay"),
                link("USB", "usb"),
                run("Device Manager", "devmgmt.msc", "Drivers for everything in your PC.", words="drivers hardware"),
            ],
        ),
        Page(
            "network",
            "Network and internet",
            "\ue701",
            [
                Row("Addresses", kind="addresses", words="ip address ipv4 connected speed"),
                Row("Radios", kind="radios", more="wifi", words="wifi wi-fi on off wireless"),
                link("Wi-Fi", "network-wifi", "Networks near you and saved networks.", "wireless password"),
                link("Ethernet", "network-ethernet", words="cable dns ip"),
                link("VPN", "network-vpn"),
                link("Mobile hotspot", "network-mobilehotspot", "Share your internet with other devices.", "tethering"),
                link("Airplane mode", "network-airplanemode", words="flight"),
                link("Proxy", "network-proxy"),
                link("Dial-up", "network-dialup"),
                link("Advanced network settings", "network-advancedsettings", "Data usage and network reset.", "reset adapters sharing"),
                link("Network status", "network-status"),
                run("Network connections", "control.exe", "The classic list of adapters.", "ncpa.cpl", "adapter dns"),
                Row("Forget old web addresses", "Fixes some websites that do not open.", "button", set=lambda: win.in_background(lambda: win.quiet("ipconfig", "/flushdns")), more="Clear DNS", words="dns flush cache"),
                run("Firewall", "wf.msc", words="firewall ports"),
            ],
        ),
        Page(
            "look",
            "Personalization",
            "\ue8b9",
            [
                Row("Wallpaper", kind="wallpaper", words="background picture desktop image"),
                Row("Change it by itself", "Takes a picture from the folder below, but never during a game.", "choice", lambda: win.reg_get(win.OWN_KEY, "Slides", 0), _set_slides, SLIDES, "wallpaper slideshow automatic"),
                Row("Folder with wallpapers", kind="slides", words="wallpaper slideshow"),
                link("Background", "personalization-background", "Slideshow and fit.", "wallpaper slideshow spotlight"),
                head("Colors"),
                value("Dark mode in apps", PERSONAL, "AppsUseLightTheme", on=0, off=1, start=1, after=_colors, words="light theme"),
                value("Dark mode in Windows", PERSONAL, "SystemUsesLightTheme", on=0, off=1, start=1, after=_colors, words="light theme start"),
                value("See-through Windows menus", PERSONAL, "EnableTransparency", after=_colors, words="transparency effects blur"),
                value("Color on title bars", r"Software\Microsoft\Windows\DWM", "ColorPrevalence", start=0, after=_colors, words="accent title bar border"),
                link("All colors", "colors", words="accent color"),
                link("Contrast themes", "easeofaccess-highcontrast", words="high contrast"),
                head("Desktop"),
                Row("Icons on the desktop", "", "switch", lambda: win.reg_get(win.ADVANCED, "HideIcons", 0) == 0, lambda _: win.toggle_desktop_icons(), words="hide show desktop"),
                run("This PC and Recycle Bin on the desktop", "rundll32.exe", "Pick which icons Windows adds.", "shell32.dll,Control_RunDLL desk.cpl,,0", "desktop icon settings"),
                head("Windows"),
                link("Themes", "themes", words="sounds cursors"),
                link("Lock screen", "lockscreen", words="screen saver"),
                run("Screen saver", "control.exe", "", "desk.cpl,,@screensaver", "screensaver"),
                link("Start", "personalization-start", words="start menu recommended pinned"),
                link("Windows taskbar", "taskbar", "Only for when you turn our bar off.", "taskbar alignment"),
                Row("Fonts", "All of them, with your own words. You can add some too.", "button", set=lambda: _open("fonts"), more="Look", words="typeface install"),
                link("Lighting", "personalization-lighting", words="rgb dynamic lighting"),
                link("Touch keyboard", "personalization-textinput", words="emoji"),
                link("How you use this PC", "deviceusage"),
            ],
        ),
        Page(
            "folders",
            "Files and folders",
            "\ue8b7",
            [
                value("Show the end of file names", win.ADVANCED, "HideFileExt", on=0, off=1, start=1, hint="Like .png and .exe.", after=_folders, words="extensions extension"),
                Row("Show hidden files", "", "switch", lambda: win.reg_get(win.ADVANCED, "Hidden", 2) == 1, lambda on: (win.reg_set(win.ADVANCED, "Hidden", 1 if on else 2), _folders()), words="hidden folders"),
                Row("File Explorer opens with", "", "choice", lambda: win.reg_get(win.ADVANCED, "LaunchTo", 2), lambda v: win.reg_set(win.ADVANCED, "LaunchTo", v), [("Home", 2), ("This PC", 1), ("Downloads", 3)], "start explorer"),
                value("Checkboxes next to files", win.ADVANCED, "AutoCheckSelect", start=0, after=_folders, words="select"),
                value("Less space between files", win.ADVANCED, "UseCompactMode", start=0, after=_folders, words="compact view"),
                value("Full path in the title", r"Software\Microsoft\Windows\CurrentVersion\Explorer\CabinetState", "FullPath", start=0, after=_folders),
                value("Show recent files", r"Software\Microsoft\Windows\CurrentVersion\Explorer", "ShowRecent", words="history quick access"),
                value("Show frequently used folders", r"Software\Microsoft\Windows\CurrentVersion\Explorer", "ShowFrequent", words="history quick access"),
                run("All folder options", "control.exe", "", "folders"),
            ],
        ),
        Page(
            "apps",
            "Apps",
            "\ue71d",
            [
                head("Start with Windows"),
                Row("Startup apps", kind="startup", words="startup autostart boot"),
                link("Startup apps from the Store", "startupapps", words="startup"),
                head("More"),
                link("Default apps", "defaultapps", "Your browser, music player and so on.", "browser file type"),
                link("Optional features", "optionalfeatures", words="openssh language"),
                link("Apps for websites", "appsforwebsites"),
                link("Video playback", "videoplayback", words="hdr"),
                run("Windows features", "optionalfeatures.exe", "Hyper-V, .NET and others.", words="hyper-v wsl sandbox"),
                link("Apps from the Store", "appsfeatures", "To remove or repair them.", "uninstall installed repair"),
                head("Installed apps"),
                Row("Installed apps", kind="installed", words="uninstall remove programs"),
            ],
        ),
        Page(
            "accounts",
            "Accounts",
            "\ue77b",
            [
                Row("You", kind="you", words="user name account"),
                link("Your info", "yourinfo", "Picture and Microsoft account.", "profile avatar"),
                link("Sign-in options", "signinoptions", "PIN, face, fingerprint and password.", "windows hello pin password lock"),
                link("Email and accounts", "emailandaccounts"),
                link("Family", "family-group", words="parental kids"),
                link("Other users", "otherusers", words="add user"),
                link("Windows backup", "sync", words="sync onedrive"),
                link("Work or school", "workplace", words="company"),
                run("Users, the classic window", "netplwiz.exe"),
            ],
        ),
        Page(
            "time",
            "Time and language",
            "\ue823",
            [
                Row("Clock", kind="clock", words="time date zone"),
                link("Date and time", "dateandtime", words="time zone automatic sync"),
                value("Show seconds in the Windows clock", win.ADVANCED, "ShowSecondsInSystemClock", start=0),
                link("Language and region", "regionlanguage", words="display language country"),
                link("How dates and numbers look", "regionformatting", words="format 24 hour calendar"),
                link("Keyboard and languages", "keyboard", words="layout input"),
                link("Speech", "speech", words="voice"),
                run("Region, the classic window", "control.exe", "", "intl.cpl"),
            ],
        ),
        Page(
            "gaming",
            "Gaming",
            "\ue7fc",
            [
                value("Game Mode", GAMEBAR, "AutoGameModeEnabled", hint="Gives a game more of your PC while you play."),
                value("Record what happened", CAPTURE, "HistoricalCaptureEnabled", start=0, hint="Keeps the last moments of a game, so you can save them afterwards.", words="background recording clips"),
                value("Game recording", CAPTURE, "AppCaptureEnabled", hint="Win+Alt+R records the game.", words="game dvr capture"),
                value("Controller button opens Game Bar", GAMEBAR, "UseNexusForGameBarEnabled", words="xbox"),
                link("Game Bar", "gaming-gamebar", words="overlay"),
                link("Captures", "gaming-gamedvr", "Quality, sound and folder.", "recording clips"),
                link("Game Mode in Windows", "gaming-gamemode"),
            ],
        ),
        Page(
            "access",
            "Accessibility",
            "\ue776",
            [
                head("Seeing"),
                link("Text size", "easeofaccess-display", words="bigger font"),
                system_switch("Animations", 0x1042, 0x1043, "Windows fade and slide.", "animation effects motion"),
                system_switch("Show window contents while dragging", 0x26, 0x25),
                Row("Always show scroll bars", "", "switch", lambda: win.reg_get(r"Control Panel\Accessibility", "DynamicScrollbars", 1) == 0, lambda on: win.reg_set(r"Control Panel\Accessibility", "DynamicScrollbars", int(not on)), words="scrollbar hide"),
                system_slider("Thickness of the text cursor", 0x2006, 0x2007, 1, 20, words="caret width"),
                link("Visual effects", "easeofaccess-visualeffects"),
                link("Text cursor color", "easeofaccess-cursor", words="caret"),
                Row("Zoom in", "Ctrl+Alt+Shift+Z. The wheel makes the screen bigger.", "button", set=lambda: _open("zoom"), more="Zoom", words="magnifier"),
                link("Magnifier in Windows", "easeofaccess-magnifier", words="zoom"),
                link("Color filters", "easeofaccess-colorfilter", words="color blind grayscale"),
                link("Narrator", "easeofaccess-narrator", words="screen reader"),
                head("Hearing"),
                link("Sound as one channel", "easeofaccess-audio", words="mono audio flash"),
                link("Captions", "easeofaccess-closedcaptioning", words="subtitles live captions"),
                link("Hearing devices", "easeofaccess-hearingaids"),
                head("Typing and moving"),
                _sticky(0x3A, "Shortcut for sticky keys", "Pressing Shift five times asks to turn them on. Off is nice for games."),
                _sticky(0x34, "Shortcut for toggle keys", "Holding Num Lock for five seconds."),
                system_switch("Underline the letters in menus", 0x100A, 0x100B, words="access keys alt"),
                link("Voice typing and access", "easeofaccess-speechrecognition", words="dictation"),
                link("Keyboard", "easeofaccess-keyboard", words="on-screen"),
                link("Move the pointer with keys", "easeofaccess-mouse", words="mouse keys"),
                link("Eye control", "easeofaccess-eyecontrol"),
            ],
        ),
        Page(
            "privacy",
            "Privacy and security",
            "\uea18",
            [
                head("Security"),
                link("Windows Security", "windowsdefender", "Virus protection and firewall.", "defender antivirus"),
                link("Find my device", "findmydevice"),
                link("Device encryption", "deviceencryption", words="bitlocker"),
                head("What Windows shares"),
                value("Advertising ID", r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "Enabled", hint="Lets apps show ads that follow you.", words="ads tracking"),
                Row(
                    "Websites see your languages",
                    "",
                    "switch",
                    lambda: win.reg_get(r"Control Panel\International\User Profile", "HttpAcceptLanguageOptOut", 0) == 0,
                    lambda on: win.reg_set(r"Control Panel\International\User Profile", "HttpAcceptLanguageOptOut", int(not on)),
                ),
                value("Windows remembers which apps you open", win.ADVANCED, "Start_TrackProgs", words="track launches"),
                value("Suggestions in Settings", CONTENT, "SubscribedContent-338393Enabled", words="ads"),
                link("Diagnostics and feedback", "privacy-feedback", words="telemetry data"),
                link("Speech", "privacy-speech"),
                link("Search", "search-permissions", words="web history safesearch"),
                link("Activity history", "privacy-activityhistory"),
                head("What apps may use"),
                access("Camera", "webcam"),
                access("Microphone", "microphone"),
                access("Location", "location"),
                access("Notifications", "userNotificationListener"),
                access("Account info", "userAccountInformation"),
                access("Contacts", "contacts"),
                access("Calendar", "appointments"),
                access("Phone calls", "phoneCall"),
                access("Call history", "phoneCallHistory"),
                access("Email", "email"),
                access("Tasks", "userDataTasks"),
                access("Messages", "chat"),
                access("Radios", "radios"),
                access("Other devices", "bluetoothSync"),
                access("Info about other apps", "appDiagnostics"),
                access("Documents", "documentsLibrary"),
                access("Downloads", "downloadsFolder"),
                access("Music", "musicLibrary"),
                access("Pictures", "picturesLibrary"),
                access("Videos", "videosLibrary"),
                access("All files", "broadFileSystemAccess"),
                link("Which apps used the camera", "privacy-webcam", words="webcam recent"),
                link("Which apps used the microphone", "privacy-microphone", words="recent"),
                link("Voice activation", "privacy-voiceactivation"),
                link("All permissions", "privacy", words="permissions"),
            ],
        ),
        Page(
            "update",
            "Windows Update",
            "\ue895",
            [
                link("Check for updates", "windowsupdate", words="update"),
                link("Update history", "windowsupdate-history", words="uninstall update"),
                link("Active hours", "windowsupdate-activehours", "When your PC must not restart."),
                link("Optional updates", "windowsupdate-optionalupdates", words="drivers"),
                link("Advanced options", "windowsupdate-options", words="metered pause"),
                link("Delivery optimization", "delivery-optimization", words="bandwidth download"),
                link("Windows Insider", "windowsinsider", words="beta preview"),
            ],
        ),
        Page(
            "tools",
            "Windows tools",
            "\ue90f",
            [
                run("Control Panel", "control.exe"),
                run("Registry Editor", "regedit.exe"),
                run("Services", "services.msc"),
                run("Task Scheduler", "taskschd.msc"),
                run("Event Viewer", "eventvwr.msc"),
                run("Disk Management", "diskmgmt.msc", words="partition"),
                run("Disk Cleanup", "cleanmgr.exe"),
                run("Resource Monitor", "resmon.exe"),
                run("System Information", "msinfo32.exe"),
                run("System Configuration", "msconfig.exe", words="boot safe mode"),
                run("Environment variables", "rundll32.exe", "", "sysdm.cpl,EditEnvironmentVariables", "path"),
                run("System Restore", "rstrui.exe"),
                run("Windows' own Settings", "ms-settings:"),
                run("Windows' own Task Manager", "taskmgr.exe"),
            ],
        ),
    ]


def _config() -> str:
    from nebula_apps.look import config_dir

    return config_dir()
