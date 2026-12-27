"""What is in the Settings app. Each row is a switch, a slider, a choice, a button, or a part that
draws itself. This file has the pages about our bar, win_pages.py the ones about Windows."""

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
    kind: str = "link"  # link (starts a program), switch, slider, choice, button, text, head, or the name of a special part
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


def _own(name: str, title: str, hint: str, start: int = 1, words: str = "", after: Callable[[], Any] | None = None) -> Row:
    return value(title, win.OWN_KEY, name, start=start, hint=hint, words=words, after=after)


def _glow_changed() -> None:
    if win.LINUX:
        from nebula_bar import actions

        actions.overlays().look()


SLIDES = [("Never", 0), ("Every 15 minutes", 15), ("Every hour", 60), ("Every 6 hours", 360), ("Every day", 1440)]


def _set_slides(minutes: int) -> None:
    import time

    win.reg_set(win.OWN_KEY, "SlidesLast", int(time.time()))
    win.reg_set(win.OWN_KEY, "Slides", int(minutes))
    if minutes:
        win.reg_set(win.OWN_KEY, "WallDaily", 0)  # the wallpaper maker would take it away again


CORNERS = [("Top left", "tl"), ("Top right", "tr"), ("Bottom left", "bl"), ("Bottom right", "br")]


def _set_clips(on: bool) -> None:
    from nebula_apps import clips

    clips.set_on(on)


def _shot(mode: str) -> str:
    from nebula_apps.hub import shot

    shot(mode)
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
    if not win.LINUX:
        rows.append(head("Full screen and windows"))
        rows.append(
            Row(
                "Hide the bar in full-screen apps",
                "The bar gets out of the way when a game, video or any window covers the whole screen, so clicks near the edge reach the app.",
                "switch",
                choices.hide_on_fullscreen,
                choices.set_hide_on_fullscreen,
                words="fullscreen full screen game video hide auto taskbar clicks",
            )
        )
        rows.append(
            Row(
                "Maximized windows stop above the bar",
                "On keeps a maximized window from covering the bar. Off lets it use the whole screen and slip under the bar.",
                "switch",
                choices.windows_app_bar,
                choices.set_windows_app_bar,
                words="maximize maximized appbar reserve space windows bar full screen",
            )
        )
    rows += [head("All of them"), Row("Everything back on the bar", "If the screen is too narrow, the bar still leaves out what does not fit.", "button", set=choices.back_to_all, more="Show all", words="reset")]
    return rows


def ours() -> list[Page]:
    """The pages about the taskbar itself. Linux has the same ones."""
    from nebula_apps import corners, layouts, sky, snip, standby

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
        Page("widgets", "Desktop cards", "\ue7f9", [Row("Desktop cards", kind="widgets", words="widgets clock weather music calendar note countdown pictures desktop gadgets"), *([head("Living wallpaper"), *sky.rows()] if sky.there() else [])]),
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
                Row("Take one", ("Ctrl+Alt+4 or Super+Shift+S. " if win.LINUX else "Ctrl+Alt+4 or Win+Shift+S. ") + "Drag over a part, and paste it anywhere.", "button", set=lambda: _shot("area"), more="Take one", words="screenshot screen capture snip pin"),
                Row("All screenshots", "Look at them, copy, edit, read or throw them away.", "button", set=lambda: _open("gallery"), more="Open", words="gallery pictures folder screenshots"),
                *snip.rows(),
                Row("In a moment", "Counts down first, so that you can open a menu.", "button", set=lambda: _shot("wait 5"), more="In 5 seconds", words="screenshot delay timer wait countdown"),
                Row("The same part again", "The same place on the screen as last time, at once.", "button", set=lambda: _shot("again"), more="Again", words="screenshot repeat last area region"),
                Row("Copy a color from the screen", "Click it, and it is copied like #2EB4FF.", "button", set=lambda: _shot("color"), more="Pick one", words="color picker eyedropper hex"),
                Row("Copy text from the screen", "Ctrl+Alt+5. For text that can't be selected, like in a video or a picture.", "button", set=lambda: _shot("text"), more="Read text", words="ocr read text screen"),
                Row("Record a GIF", "Drag over the part you want, up to a minute.", "button", set=lambda: _shot("gif"), more="Record", words="record screen video gif clip"),
                _own("PrintKey", "Print Screen takes a screenshot", "Ctrl+Print Screen saves the whole screen at once.", 0, "printscreen key prtsc"),
                head("Calm sounds"),
                Row("Play", "For work, reading or sleep. It is made on this PC and goes on until you stop it.", "choice", calm.now, lambda kind: win.in_background(lambda: calm.play(kind)), [("Off", ""), *((name, kind) for kind, name in calm.KINDS.items())], "rain waves noise white brown sleep focus relax ambient"),
                Row("Mix your own", "Nine sounds, each as loud as you like, and it can stop by itself.", "button", set=lambda: _open("sounds"), more="Open", words="calm mixer rain fire campfire sleep timer ambient"),
                Row("How loud", "", "slider", calm.volume, lambda v: win.in_background(lambda: calm.set_volume(int(v))), (5, 100, "%"), "rain waves volume"),
                head("You"),
                Row("Find my mouse", "Ctrl+Alt+Shift+U. Rings run to it, wherever it is.", "button", set=lambda: _open("do mouse"), more="Show me", words="cursor pointer lost locate rings"),
                Row("To-do", "The same list as on the bar and on the desktop card. Add a day at the end, like: call Sam tomorrow, or: water the plants every friday.", "button", set=lambda: _open("todo"), more="Open", words="todo list tasks remember"),
                Row("Backup", "Copies of your folders on another drive, by themselves. What you change or delete is kept for a while.", "button", set=lambda: _open("backup"), more="Open", words="copy save external drive usb restore files safe"),
                Row("Plans", "Boards with lists of cards that you drag from list to list.", "button", set=lambda: _open("plans"), more="Open", words="board kanban trello project cards"),
                Row("Birthdays", "Who has one next and how old they get. You are told a week before, so there is time for a gift.", "button", set=lambda: _open("birthdays"), more="Open", words="anniversary gift age contacts wedding"),
                Row("Contacts", "Names, phone numbers and emails, with .vcf and .csv import and export.", "button", set=lambda: _open("contacts"), more="Open", words="address book people phone email vcf vcard csv google outlook apple"),
                Row("Links", "Bookmarks and a reading list with folders. Takes in the bookmark file of your browser and saves one back.", "button", set=lambda: _open("links"), more="Open", words="bookmarks browser website url favorite reading list chrome firefox edge"),
                Row("Stash", "Where your things are, what they cost, serial numbers and when the warranty ends. Saves as a spreadsheet.", "button", set=lambda: _open("stash"), more="Open", words="inventory belongings warranty receipt serial price place storage"),
                Row("Quick texts", "What you write again and again, like your address. Its short word in the search pastes it.", "button", set=lambda: _open("quick"), more="Open", words="snippets templates paste canned text"),
                Row("Connection", "Shows whether your Wi-Fi, your router or the line is slow, and who is in your network.", "button", set=lambda: _open("connection"), more="Open", words="ping internet latency router devices network lag"),
                Row("Tell me when the internet is gone", "Asks 1.1.1.1 every ten seconds if it is there, and writes down every break.", "switch", lambda: bool(win.reg_get(win.OWN_KEY, "Line", 0)), lambda on: win.reg_set(win.OWN_KEY, "Line", int(on)), words="offline outage break connection watch"),
                Row("Beats", "Make your own music from drums, bass and melody, and save it.", "button", set=lambda: _open("beats"), more="Open", words="music drum machine sequencer song"),
                Row("PDF", "Puts PDFs and pictures together, takes pages out, turns them and makes the file smaller. Nothing is sent anywhere.", "button", set=lambda: _open("pdf"), more="Open", words="merge join split pages rotate compress scan"),
                Row("Tidy", "Puts the files of a full folder, like Downloads, into folders. You see it first, and can take it back.", "button", set=lambda: _open("tidy"), more="Open", words="downloads sort clean organize desktop folder files"),
                Row("Ideas", "Mind maps. Tab makes a branch, Enter one more beside it, and everything finds its own place.", "button", set=lambda: _open("ideas"), more="Open", words="mind map brainstorm thoughts tree"),
                Row("Recipes", "Takes only the recipe from a website, counts it for more or fewer people, and shows it step by step.", "button", set=lambda: _open("recipes"), more="Open", words="cook food kitchen shopping list meal"),
                Row("Diary", "A page for every day and how it was. Each one is a text file in your Documents.", "button", set=lambda: _open("diary"), more="Open", words="journal mood write day log"),
                Row("Ask me for the diary", "One message in the evening, when you wrote nothing that day.", "choice", lambda: int(win.reg_get(win.OWN_KEY, "DiaryAt", 0) or 0), lambda v: win.reg_set(win.OWN_KEY, "DiaryAt", int(v)), [("Never", 0), *((f"{h}:00", h) for h in (18, 19, 20, 21, 22, 23))], "journal mood remind evening diary"),
                Row("Learn", "Cards with a question and an answer, for words, tests and names. What you know comes back later and later.", "button", set=lambda: _open("learn"), more="Open", words="flashcards vocabulary study school language test anki quizlet"),
                Row("Wallpaper maker", "Makes new wallpapers in your colors. It can put up another one every day.", "button", set=lambda: _open("walls"), more="Open", words="background desktop picture generate daily"),
                Row("Change pictures", "Many at once: smaller, in another format, or all of them in one PDF.", "button", set=lambda: _open("convert"), more="Open", words="convert resize jpg png webp pdf compress"),
                Row("Passwords", "Makes one nobody can guess, from letters or words. It is not saved, and leaves the clipboard by itself.", "button", set=lambda: _open("passwords"), more="Open", words="generator random secure strong pin passphrase"),
                Row("Money", "What comes in and goes out, what you pay every month, a budget and goals. Type: 12.50 lunch. It stays on this PC.", "button", set=lambda: _open("money"), more="Open", words="budget spending subscriptions savings expenses finance bank salary"),
                Row("Work", "A clock for each client, what you earned, and invoices as PDF.", "button", set=lambda: _open("work"), more="Open", words="invoice hours freelance client earn timer job bill"),
                Row("Prices", "Coins and currencies, with a message when one is where you want it.", "button", set=lambda: _open("prices"), more="Open", words="crypto bitcoin ethereum exchange rate currency alert"),
                Row("Compare", "Two texts or files next to each other, and what is different.", "button", set=lambda: _open("compare"), more="Open", words="diff difference text files merge"),
                Row("Weather", "Hour by hour, ten days, sun, wind and air, for up to six cities.", "button", set=lambda: _open("weather"), more="Open", words="forecast rain temperature city"),
                Row("News", "From the websites you pick, without anything else around it.", "button", set=lambda: _open("news"), more="Open", words="rss headlines feed articles"),
                Row("Habits", "Things you want to do every day. There is a desktop card for it too.", "button", set=lambda: _open("habits"), more="Open", words="habit streak daily"),
                Row("Rest your eyes", "A small card tells you to look away, when you have been at the screen that long. Never during a game or video.", "choice", lambda: int(win.reg_get(win.OWN_KEY, "Eyes", 0) or 0), lambda v: win.reg_set(win.OWN_KEY, "Eyes", int(v)), [("Never", 0), ("Every 20 minutes", 20), ("Every 40 minutes", 40), ("Every hour", 60)], "break health pause remind stretch 20-20-20"),
                head("Standby screen"),
                *standby.rows(),
                *([head("Hot corners"), Row("Put the mouse into a corner of the screen for a moment. Nothing happens during games or while you drag something.", kind="note"), *corners.rows()] if corners.there() else []),
                head("Keys and windows"),
                *layouts.rows(),
                Row("Microphone off or on", "Ctrl+Alt+Shift+F. For every program at once, and a sign tells you which it is.", "button", set=lambda: _open("do mic"), more="Switch it", words="mute mic microphone discord teams zoom call"),
                _own("LockCard", "Show Caps Lock and Num Lock", "A small sign tells you when you switch one of them.", words="caps lock num lock indicator keyboard"),
                _own("AltTab", "Our own Alt+Tab menu", "Off gives you the normal one back.", words="alt tab window switcher"),
                _own("AltTabAll", "Alt+Tab shows all desktops", "Off shows only the windows of the desktop you are on.", words="alt tab window switcher virtual desktop everything"),
                _own("OurApps", "Windows keys open our apps", "Win+E files, Win+I settings, Win+R run, Win+dot emoji, Ctrl+Shift+Esc task manager.", 0 if win.LINUX else 1, "explorer task manager keys default replace run emoji"),
                _own("VolumeKeys", "Our own volume display", "The volume keys show how loud it is in our look, above the bar.", words="osd sound keys flyout louder"),
                _own("SongCard", "Show the next song", "Its name and picture at the top of the screen for a moment, when another one starts. Not over games and films.", 0, "music media spotify now playing osd"),
                Row(
                    "Windows key opens the search",
                    "Off opens the normal Start menu.",
                    "switch",
                    lambda: win.reg_get(win.OWN_KEY, "WindowsKey", "search") != "start",
                    lambda on: win.reg_set(win.OWN_KEY, "WindowsKey", "search" if on else "start"),
                    words="start menu win key",
                ),
                _own("Glow", "Glowing window borders", "The window you are using gets a glowing edge.", words="border glow", after=lambda: _glow_changed()),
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
    from nebula_apps.win_pages import pages as here

    return ours() + here()


def _config() -> str:
    from nebula_apps.look import config_dir

    return config_dir()
