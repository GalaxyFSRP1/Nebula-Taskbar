"""The part that is always there: it opens the apps and shows the Alt+Tab menu when the helper asks for it."""

import logging
import logging.handlers
import os
import sys
import time
from collections.abc import Callable
from datetime import date
from typing import Any
from urllib.parse import unquote

from PyQt6.QtCore import QAbstractNativeEventFilter, QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtWidgets import QApplication, QWidget

from nebula_apps import win
from nebula_apps.look import NebulaWindow, art, config_dir, when

log = logging.getLogger("nebula")
_open: dict[str, NebulaWindow] = {}
WM_COPYDATA, WM_QUERYENDSESSION = 0x4A, 0x11


# Windows of our own: the file they are in, and their name there
WINDOWS = {
    "apps": ("allapps", "Apps"),
    "backup": ("backup", "Backup"),
    "beats": ("beats", "Beats"),
    "birthdays": ("birthdays", "Birthdays"),
    "calendar": ("days", "Days"),
    "connection": ("connection", "Connection"),
    "contacts": ("contacts", "Contacts"),
    "links": ("links", "Links"),
    "stash": ("stash", "Stash"),
    "colors": ("colors", "Colors"),
    "diary": ("diary", "Diary"),
    "ideas": ("ideas", "Ideas"),
    "pdf": ("pdfs", "Pdf"),
    "recipes": ("recipes", "Recipes"),
    "tidy": ("tidy", "Tidy"),
    "fonts": ("fonts", "Fonts"),
    "gallery": ("gallery", "Gallery"),
    "games": ("arcade", "Arcade"),
    "habits": ("habits", "Habits"),
    "money": ("money", "Money"),
    "learn": ("learn", "Learn"),
    "passwords": ("passwords", "Passwords"),
    "pick": ("pick", "Pick"),
    "checksums": ("checksums", "Checksums"),
    "split": ("split", "Split"),
    "units": ("units", "Units"),
    "rename": ("rename", "Rename"),
    "focus": ("focus", "FocusTimer"),
    "shred": ("shred", "Shred"),
    "reader": ("reader", "SpeedReader"),
    "regex": ("regex", "RegexLab"),
    "data": ("data", "DataLab"),
    "markdown": ("markdown", "MarkdownLab"),
    "typing": ("typing", "TypingTest"),
    "cron": ("cron", "CronLab"),
    "subnet": ("subnet", "SubnetLab"),
    "readability": ("readability", "ReadabilityLab"),
    "contrast": ("contrast", "ContrastLab"),
    "morse": ("morse", "MorseLab"),
    "cipher": ("cipher", "CipherLab"),
    "pods": ("pods", "Pods"),
    "number": ("number", "NumberLab"),
    "palette": ("palette", "PaletteLab"),
    "datelab": ("datelab", "DateLab"),
    "gradient": ("gradient", "GradientLab"),
    "lorem": ("lorem", "LoremLab"),
    "chance": ("chance", "ChanceLab"),
    "samplelab": ("samplelab", "SampleLab"),
    "visionlab": ("visionlab", "VisionLab"),
    "tablelab": ("tablelab", "TableLab"),
    "chartlab": ("chartlab", "ChartLab"),
    "music": ("music", "Music"),
    "news": ("news", "News"),
    "notes": ("notes", "Notes"),
    "paint": ("paint", "Paint"),
    "quick": ("quick", "Quick"),
    "recorder": ("music", "Recordings"),
    "sounds": ("sounds", "Sounds"),
    "space": ("space", "Space"),
    "speed": ("speed", "Speed"),
    "terminal": ("terminal", "Terminal"),
    "plans": ("plans", "Plans"),
    "prices": ("prices", "Prices"),
    "compare": ("compare", "Compare"),
    "convert": ("convert", "Convert"),
    "todo": ("todos", "Todos"),
    "twins": ("twins", "Twins"),
    "walls": ("walls", "Walls"),
    "weather": ("weather", "Weather"),
    "work": ("work", "Work"),
}


def _make(name: str, rest: str) -> NebulaWindow:
    # Loaded when first used, so that the menu alone stays small
    if name in WINDOWS:
        from importlib import import_module

        file, kind = WINDOWS[name]
        return getattr(import_module("nebula_apps." + file), kind)(rest)
    if name == "files":
        from nebula_apps.files import Files

        return Files(rest)
    if name == "notepad":
        from nebula_apps.notepad import Notepad

        return Notepad(rest)
    if name == "calculator":
        from nebula_apps.calculator import Calculator

        return Calculator(rest)
    if name == "pictures":
        from nebula_apps.pictures import Pictures

        return Pictures(rest)
    if name == "tasks":
        from nebula_apps.tasks import Tasks

        return Tasks(rest)
    if name == "phone":
        from nebula_apps.phone import Phone

        return Phone()
    if name == "clock":
        from nebula_apps.clock import Clock

        return Clock(rest)
    from nebula_apps.settings import Settings

    return Settings("theme" if name == "theme" else rest or "home")


def set_look(value: str) -> None:
    """One transparency for the bar, its popups and our windows. The status panel on the bar asks for this."""
    from nebula_apps import themes
    from nebula_apps.look import look

    try:
        share = min(1.0, max(0.05, float(value)))
    except ValueError:
        return
    look.windows = look.popups = share
    look.save()
    win.in_background(lambda: themes.apply(share))
    _restyle()


def shot(mode: str = "") -> None:
    from nebula_apps import capture, snip

    mode = mode.strip().lower() or "area"
    if mode.split(" ")[0] == "wait":
        count = mode[4:].strip()
        capture.wait(int(count) if count.isdigit() else 3, shot)
        return
    if mode in ("area", "text", "pin") and snip.system():
        snip.take("" if mode == "area" else mode)  # what the system has itself
    else:
        capture.start(mode)


def _theme_link(code: str) -> None:
    """Three colors from the website, or from a friend. Nothing changes before you say yes."""
    from PyQt6.QtWidgets import QFrame, QLabel

    from nebula_apps import extras, themes
    from nebula_apps.look import Ask, look

    open_app("theme")
    window, found = _open.get("settings"), extras.read_code("nebula:" + code)
    if not window or not found:
        return
    colors = tuple(found[0])

    def use() -> None:
        look.follow = False  # the next wallpaper must not take it away again
        themes.use(colors, window, lambda: window.again() if "settings" in _open else None)  # type: ignore[arg-type, attr-defined]

    ask = Ask(window, "Use these colors?", "They come from the link you clicked. The bar and all our apps change to them.", [("Use them", use), ("No, thanks", None)])
    strip = QLabel()
    strip.setFixedHeight(44)
    strip.setStyleSheet(f"border-radius: 8px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {colors[0]}, stop:0.5 {colors[1]}, stop:1 {colors[2]});")
    ask.findChild(QFrame, "ask").layout().insertWidget(1, strip)  # type: ignore[union-attr]


def flip_cards() -> None:
    from nebula_apps import widgets

    now = widgets.read()
    if now["items"]:
        widgets.set_all(on=not now["on"])
    else:
        widgets.add(*widgets.START)


def _password(rest: str) -> None:
    """Copies a new one. It is marked, so that no clipboard history keeps it."""
    import secrets

    from PyQt6.QtCore import QMimeData

    size = min(64, max(8, int(rest))) if rest.strip().isdigit() else 20
    kinds = ("abcdefghijkmnpqrstuvwxyz", "ABCDEFGHJKLMNPQRSTUVWXYZ", "23456789", "!#%+-=?@_")  # without those that look the same
    while True:
        made = "".join(secrets.choice("".join(kinds)) for _ in range(size))
        if all(set(made) & set(kind) for kind in kinds):
            break
    data = QMimeData()
    data.setText(made)
    if win.LINUX:
        data.setData("x-kde-passwordManagerHint", b"secret")
    else:
        for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
            data.setData(f'application/x-qt-windows-mime;value="{name}"', b"\0\0\0\0")
    if board := QApplication.clipboard():
        board.setMimeData(data)
        card.emit("New password copied", f"{size} characters. Paste it where you need it. We don't keep it anywhere.")


_rest = [0.0, 0.0]  # how many seconds you have looked at the screen, and when we counted last


class _Codes(QObject):
    made = pyqtSignal(str)


_codes = _Codes()


def _wifi_code() -> None:
    """The Wi-Fi you are in as a code for a phone."""
    from nebula_apps import qr
    from nebula_apps.set_page import side, wifi_code

    if not _codes.receivers(_codes.made):
        _codes.made.connect(lambda text: qr.Card(text).come())

    def work() -> None:
        do = side()
        now = next((n["name"] for n in do.wifi_list()[0] if n["on"]), "")
        password = do.wifi_password(now) if now else None
        if not now:
            card.emit("You are not on Wi-Fi", "")
        elif password is None:
            card.emit("No code for this Wi-Fi", f"{win.SYSTEM} does not tell its password.")
        else:
            _codes.made.emit(wifi_code(now, password))

    win.in_background(work)


def _eyes() -> None:
    """Every now and then: look at something far away."""
    import time

    every, now = int(win.reg_get(win.OWN_KEY, "Eyes", 0) or 0), time.monotonic()
    gone, _rest[1] = now - _rest[1], now
    if not every or gone > 120 or win.idle_seconds() > 90:
        _rest[0] = 0.0  # you were away, and that is rest too
        return
    _rest[0] += gone
    if _rest[0] >= every * 60 and not win.full_screen():
        _rest[0] = 0.0
        card.emit("Rest your eyes", "Look at something far away for 20 seconds, and move your shoulders.", "remind")


def do(what: str) -> None:
    """One thing at once, without a window. The search on the bar and your own shortcuts ask for these."""
    from nebula_apps import extras, themes
    from nebula_apps.look import look

    what, _, rest = what.partition(" ")
    what = what.lower()

    def game() -> None:
        extras.set_game(not extras.game_on())
        card.emit("Game mode is on", "Quiet, fast and awake.") if extras.game_on() else card.emit("Game mode is off", "Everything is as it was before.")

    def paper() -> None:
        if not extras.change_wallpaper():
            card.emit("No other wallpaper", "There is no other picture in " + extras.slides_folder())

    if what == "game":
        win.in_background(game)
    elif what == "wallpaper":
        win.in_background(paper)
    elif what == "colors":
        themes.use(themes.surprise(), QApplication.instance())
    elif what == "code":
        text = QApplication.clipboard().text()  # type: ignore[union-attr]
        found = extras.read_code(text)
        if not found:
            card.emit("No theme code", "Copy one first. It starts with Nebula:")
            return
        colors, (bar, popups, windows) = found
        look.popups, look.windows = popups, windows
        themes.set_bar_share(bar)
        themes.use((colors[0], colors[1], colors[2]), QApplication.instance())
    elif what == "password":
        _password(rest)
    elif what == "dark":
        win.set_dark_mode(not win.dark_mode())
    elif what == "night":
        from nebula_apps import warm

        on = warm.flip()
        card.emit("Night light is on" if on else "Night light is off", "Less blue, easier on your eyes." if on else "")
    elif what == "wificode":
        _wifi_code()
    elif what == "quiet":

        def quiet() -> None:
            on = extras._quiet() in ("", "disabled")
            extras._quiet("priority" if on else "disabled")
            card.emit("Do not disturb is on" if on else "Do not disturb is off", "Messages wait." if on else "")

        win.in_background(quiet)
    elif what == "cards":
        flip_cards()
    elif what == "sky":
        from nebula_apps import sky

        if not sky.there():
            card.emit("Not on this desktop", "Wayland does not let programs put something behind your windows.")
        elif was := sky.kind():
            win.reg_set(win.OWN_KEY, "SkyLast", was)
            sky.put("")
        else:
            sky.put(str(win.reg_get(win.OWN_KEY, "SkyLast", "") or "stars"))
    elif what == "shot":
        shot(rest)
    elif what == "mouse":
        from nebula_apps import rings

        if not rings.show():
            card.emit("Not on this desktop", "Wayland does not tell programs where your mouse is.")
    elif what == "standby":
        from nebula_apps import standby

        QTimer.singleShot(350, standby.show)  # the key that started it is up again by then
    elif what == "layout":
        from nebula_apps import layouts

        if win.LINUX and not win.can_arrange():
            layouts.toggle()  # it says why not
        elif rest.strip() == "back":
            layouts.back()
        elif rest.strip().isdigit() and 1 <= int(rest) <= len(layouts.LAYOUTS):
            layouts.arrange(int(rest) - 1)
        else:
            layouts.toggle()
    elif what == "mic":
        from nebula_apps import osd

        osd.microphone()
    elif what == "bright":
        from nebula_apps import osd

        osd.brightness(rest.strip().lower())
    elif what in ("spent", "earned"):
        from nebula_apps import money

        text = rest.strip() if what == "spent" else "+" + rest.strip().lstrip("+")
        found = money.understand(text)
        if found:
            money.add_row(*found)
            card.emit(f"{money.show(abs(found[0]))} {found[1]}", "It is in Money")
        else:
            card.emit("How much?", f"Try: {what} 12.50 lunch" if what == "spent" else "Try: earned 800 salary")
    elif what in ("idea", "recipe"):
        open_app(f"{what}s {rest}")
    elif what == "tidy":
        open_app("tidy")
    elif what == "diary":
        from nebula_apps import diary

        try:
            card.emit("It is in your diary", rest) if diary.add(rest) else open_app("diary")
        except OSError as error:
            card.emit("Not saved", str(error.strerror))
    elif what == "plan":
        from nebula_apps import plans

        card.emit("On your plan", title) if (title := plans.add(rest)) else open_app("plans")
    elif what == "event":
        from nebula_apps import days

        if got := days.add(rest):
            card.emit("It is in your calendar", f"{got[0]}, {days.spoken(date.fromisoformat(got[1]))}{' at ' + got[2] if got[2] else ''}")
        else:
            card.emit("What?", "Try: event dentist friday 14:30")
    elif what == "birthday":
        from nebula_apps import birthdays

        card.emit("I will tell you in time", said) if (said := birthdays.add(rest)) else card.emit("Who, and when?", "Try: birthday Sam 14 May 1990")
    elif what == "text":
        from nebula_apps import quick

        if not quick.use(rest):
            open_app("quick")
    elif what == "backup":
        routines_now("backup")
    elif what == "read":
        from nebula_apps import aloud

        board = QApplication.clipboard()
        if not aloud.stop() and (wrong := aloud.read(board.text() if board else "")):
            card.emit("Nothing to read", wrong)
    elif what == "work":
        from nebula_apps import money, work

        saved = work.read()
        if saved["running"]:
            done = work.stop()
            card.emit("The clock is stopped", f"{work.long(done['end'] - done['start'])}, {money.show(work.worth(saved, done))}" if done else "That was less than half a minute")
        elif saved["clients"]:
            who = work.client(saved, saved["times"][0]["client"]) if saved["times"] else saved["clients"][0]
            work.start(who["id"])
            card.emit("The clock runs", who["name"])
        else:
            open_app("work")
    elif what == "todo":
        from nebula_apps import todos

        card.emit("It is on your list", todos.understand(rest)[0]) if todos.add(rest) else card.emit("What?", "Try: todo call Sam tomorrow")
    elif what == "overlay":
        win.reg_set(win.OWN_KEY, "Overlay", 0 if win.reg_get(win.OWN_KEY, "Overlay", 0) else 1)
        _overlay()
    elif what == "routine":
        from nebula_apps import routines

        if one := routines.find(rest):
            routines.run(one)
        else:
            card.emit("There is no such routine", rest)
    elif what == "calm":
        from nebula_apps import calm

        kind = rest.strip().lower()
        if kind not in calm.KINDS:
            kind = "" if calm.now() or kind == "off" else str(win.reg_get(win.OWN_KEY, "Calm", "rain"))
        elif kind == calm.now():
            kind = ""  # the same again is off

        def sound() -> None:
            if not calm.play(kind):
                card.emit("No sound came out", "Is a speaker connected?")
            elif kind:
                win.reg_set(win.OWN_KEY, "Calm", kind)

        win.in_background(sound)
        card.emit(calm.KINDS[kind], "The same again stops it.") if kind else card.emit("Quiet", "")
    elif what == "volume":
        from nebula_apps import osd

        osd.volume(rest.strip().lower())
    elif what == "icons":
        win.toggle_desktop_icons()
    elif what == "awake":
        on = 0 if win.reg_get(win.OWN_KEY, "Awake", 0) else 1
        win.reg_set(win.OWN_KEY, "Awake", on)
        card.emit("The PC stays awake" if on else "The PC may sleep again", "No sleep and no screen off." if on else "")
    elif what == "bar":
        win.in_background(extras.restart_bar)
    elif what == "remind":
        found = extras.parse_reminder("remind " + rest)
        if found:
            extras.add_reminder(*found)
            card.emit("I will remind you", f"{when(found[0])}{', then ' + extras.again_words(found[2]) if found[2] else ''}   {found[1]}")
        else:
            card.emit("When?", "Try: remind 10 min tea, or remind every day at 17:30 call Sam")
    elif what == "forget":
        due, _, text = rest.partition(" ")
        extras.drop_reminder(float(due), text)
    else:
        log.warning("Nobody knows how to do %s", what)


class _Card(QObject):
    """Shows a card, no matter which thread asks for it."""

    said = pyqtSignal(str, str, str)

    def emit(self, title: str, text: str = "", kind: str = "") -> None:
        self.said.emit(title, text, kind)

    def show(self, title: str, text: str, kind: str) -> None:
        from nebula_apps.look import Note

        Note(title, text, kind).come()


card = _Card()


def _beep() -> None:
    from nebula_apps import calm

    win.beep()
    calm.again()


def _reminders() -> None:
    """Every second, but the list is only read again when it changed or when one is due."""
    import time

    from nebula_apps import extras

    try:
        stamp = os.stat(art("reminders.json")).st_mtime_ns
    except OSError:
        return
    if stamp != _reminders.stamp:  # type: ignore[attr-defined]
        first = extras.reminders()[:1]
        _reminders.stamp, _reminders.next = stamp, first[0]["when"] if first else None  # type: ignore[attr-defined]
    if _reminders.next is None or _reminders.next > time.time():  # type: ignore[attr-defined]
        return
    for one in extras.take_due():
        card.emit(str(one.get("text") or "Time is up"), when(one["when"]), "remind")
        _beep()


def _bells() -> None:
    """The timers and alarms of the clock and what is in the calendar, every second."""
    global _bell, _days
    if _days is None and os.path.exists(art("days.json")):
        from nebula_apps.days import Bell as Days

        _days = Days()
    if _days is not None:
        for text, hint in _days.ring():
            card.emit(text, hint, "remind")
            _beep()
    if _bell is None:
        if not os.path.exists(art("clock.json")):
            return
        from nebula_apps.clock import Bell

        _bell = Bell()
    for text in _bell.ring():
        card.emit(text, "Time is up", "remind")
        _beep()


_bell: Any = None
_days: Any = None
_reminders.stamp = _reminders.next = None  # type: ignore[attr-defined]
_watch: Any = None


def routines_now(what: str) -> None:
    from nebula_apps import routines

    routines.act(what, "")


def _line() -> None:
    """Whether the internet is there, when you want to be told. It asks every ten seconds."""
    if win.reg_get(win.OWN_KEY, "Line", 0):
        from nebula_apps import connection

        win.in_background(lambda: connection.look_now(True))


def _backups() -> None:
    from nebula_apps import backup

    if os.path.exists(art("backup.json")):
        win.in_background(backup.look)
    if os.path.exists(art("tidy.json")):

        def tidy_up() -> None:
            from nebula_apps import tidy

            if said := tidy.look():
                card.emit("Tidied up", said + ". Tidy can take it back", "")

        win.in_background(tidy_up)


def _lists() -> None:
    """The bar of Windows ticks things off without knowing what comes again. And the diary asks in the evening."""
    from nebula_apps import diary, todos

    try:
        stamp = os.stat(todos.path()).st_mtime_ns
    except OSError:
        stamp = 0
    if stamp and stamp != _lists.stamp:  # type: ignore[attr-defined]
        todos.sweep()
        _lists.stamp = stamp  # type: ignore[attr-defined]
    if diary.asks():
        card.emit("How was your day?", "Type diary and a few words in the search of the bar, or open the Diary.")


_lists.stamp = 0  # type: ignore[attr-defined]


def _slow_look() -> None:
    """Every 15 seconds: a game, the time of the day, the next wallpaper."""
    from nebula_apps import choices, extras

    global _watch
    _watch = _watch or extras.GameWatch()
    from nebula_apps import warm

    if not win.LINUX:
        warm.look()
    from nebula_apps import standby

    if standby.after():
        standby.look_around()
    if time.time() - _slow_look.paid > 1800:  # type: ignore[attr-defined]
        _slow_look.paid = time.time()  # type: ignore[attr-defined]
        from nebula_apps import money

        for words in money.settle() if os.path.exists(money.path()) else []:
            card.emit(words, "You pay this one again and again")

    from nebula_apps import walls

    size = walls.screen_size() if walls.daily() else None

    def work() -> None:
        if win.LINUX:
            warm.look()
        _watch.look()
        if time.time() - _slow_look.prices > 300:  # type: ignore[attr-defined]
            _slow_look.prices = time.time()  # type: ignore[attr-defined]
            from nebula_apps import prices

            if prices.watched():
                try:
                    for title, words in prices.look_out():
                        card.emit(title, words)
                except (OSError, ValueError, KeyError, TypeError):
                    pass  # no internet, so later
        if not win.full_screen():  # not in the middle of a game or a film
            if size:
                walls.new_day(size)
            elif extras.slides_due():
                extras.change_wallpaper()
            setup = extras.follow_day()
            if setup:
                choices.use_setup(setup)
                fresh.emit()

    if not _slow_look.busy:  # type: ignore[attr-defined]
        _slow_look.busy = True  # type: ignore[attr-defined]

        def run() -> None:
            try:
                work()
            finally:
                _slow_look.busy = False  # type: ignore[attr-defined]

        win.in_background(run)


_slow_look.busy = False  # type: ignore[attr-defined]
_slow_look.paid = _slow_look.prices = 0.0  # type: ignore[attr-defined]


class _Fresh(QObject):
    said = pyqtSignal()

    def emit(self) -> None:
        self.said.emit()


def _restyle() -> None:
    for window in _open.values():
        window.restyle()
    if _desk:
        _desk.restyle()


fresh = _Fresh()


def open_app(what: str) -> None:
    """what is the name of an app, and for some a page, folder or file behind it."""
    what = what.strip()
    if what.lower().startswith("nebula:"):  # a link, like nebula:tasks or nebula:settings%20sound
        what = unquote(what[7:].strip("/ ")) or "settings"
        # A website may use such a link too, so it can't open files, or folders on somebody else's PC
        if what.split(" ")[0].lower() not in ("settings", "theme", "files", "shot", "clock", "notes", "do") or "\\\\" in what or "//" in what:
            what = what.split(" ")[0]
        if what.lower() in ("do night", "do wificode", "do game", "do awake", "do dark", "do mouse", "do standby", "do work"):  # the buttons of the bar use these
            do(what[3:])
            return
        if what.split(" ")[0].lower() in ("do", "run", "say"):
            return
        if what.split(" ")[0].lower() == "shot" and what.lower() not in ("shot text", "shot gif", "shot pin", "shot again", "shot wait", "shot wait 3", "shot wait 5", "shot wait 10", "shot color", "shot screen"):
            what = "shot"
    name, _, rest = what.partition(" ")
    name, rest = name.lower(), rest.strip().strip('"')
    if name in ("alttab", "windows"):
        switcher().step(1, stay=True)
        return
    if name == "theme" and rest:
        _theme_link(rest)
        return
    if name == "look":
        set_look(rest)
        return
    if name == "clips":
        from nebula_apps import clips

        clips.toggle()
        return
    if name == "layouts":
        from nebula_apps import layouts

        layouts.toggle()
        return
    if name == "wheel":
        from nebula_apps import wheel

        wheel.toggle()
        return
    if name == "shelf":
        from nebula_apps import shelf

        shelf.toggle()
        return
    if name == "ruler":
        from nebula_apps import ruler

        ruler.toggle()
        return
    if name == "emoji":
        from nebula_apps import emoji

        emoji.toggle()
        return
    if name == "draw":
        from nebula_apps import draw

        draw.toggle()
        return
    if name == "zoom":
        from nebula_apps import zoom

        zoom.toggle()
        return
    if name == "texts":
        from nebula_apps import texts

        texts.toggle()
        return
    if name == "runbox":
        from nebula_apps import runbox

        runbox.toggle()
        return
    if name == "qr":
        from nebula_apps import qr

        qr.of_clipboard()
        return
    if name == "say":  # from the bar, about a shortcut for example
        card.emit(*(rest.split("|", 1) if "|" in rest else (rest,)))
        return
    if name == "run":  # what a place on the wheel does, from a shortcut
        from nebula_apps import wheel

        try:
            wheel.run(rest)
        except Exception:
            log.exception("%s did not work", rest)
        return
    if name in ("do", "shot"):  # a screenshot is in the star menu, so it has a name of its own
        try:
            do(rest if name == "do" else "shot " + rest)
        except Exception:
            log.exception("%s did not work", rest)
        return
    if name not in ("settings", "theme", "files", "notepad", "calculator", "tasks", "pictures", "clock", "phone", *WINDOWS):
        # A file or folder on its own
        path = os.path.expandvars(what.strip().strip('"'))
        picture = path.lower().rsplit(".", 1)[-1] in ("png", "jpg", "jpeg", "gif", "bmp", "webp", "ico", "jfif")
        sound = path.lower().rsplit(".", 1)[-1] in ("mp3", "m4a", "aac", "wav", "wma", "flac", "ogg", "opus", "mp4", "mkv", "mov", "avi", "webm", "wmv", "m4v")
        name, rest = ("files", path) if os.path.isdir(path) else ("pictures" if picture else "music" if sound else "notepad", path) if os.path.isfile(path) else ("settings", "home")
    if name == "files" and rest:
        rest = os.path.normpath(os.path.expandvars(win.known_folder(rest) if rest.isalpha() and not os.path.isdir(rest) else rest))
        if not os.path.isdir(rest):
            rest = ""
    key = "settings" if name == "theme" else name
    window = _open.get(key)
    if window is not None:
        # One window per app. Asking again brings it to the front, on the page that was asked for.
        if key == "settings" and (name == "theme" or rest):
            window.go("theme" if name == "theme" else rest)  # type: ignore[attr-defined]
        elif key in (*WINDOWS, "calculator") and rest and hasattr(window, "go"):
            window.go(rest)
        elif key == "files" and rest:
            window.new_tab(rest)  # type: ignore[attr-defined]
        elif key == "pictures" and rest:
            window.leave(lambda: window.open_path(rest))  # type: ignore[attr-defined]
        elif key == "clock" and rest:
            window.go(rest if rest in window.buttons else "world")  # type: ignore[attr-defined]
        elif key == "notepad" and rest:
            window.open_path(rest)  # type: ignore[attr-defined]
        window.come()
        return
    try:
        window = _make(name, rest)
    except Exception:
        log.exception("%s could not open", name)
        return
    _open[key] = window
    window.destroyed.connect(lambda *_: _open.pop(key, None))
    window.come()


_switcher: Any = None
_desk: Any = None


def _cards() -> None:
    """The cards on the desktop. Nothing of them is loaded before you have some."""
    global _desk
    if _desk is None and os.path.exists(art("widgets.json")):
        from nebula_apps.widgets import Desk

        _desk = Desk(open_app)


_numbers: Any = None


def _overlay() -> None:
    """The numbers over a game. Nothing of them is loaded before they are wanted."""
    global _numbers
    want = bool(win.reg_get(win.OWN_KEY, "Overlay", 0))
    if not want and win.reg_get(win.OWN_KEY, "OverlayGames", 0):
        from nebula_apps.extras import VIDEO

        playing = win.full_screen()
        want = bool(playing) and playing not in VIDEO
    if want and _numbers is None:
        from nebula_apps.overlay import Overlay

        _numbers = Overlay()
    if _numbers:
        _numbers.on() if want else _numbers.off()


class _Routines(QObject):
    """Asks a thread every 5 seconds whether something happened, and does what was asked for."""

    due = pyqtSignal(object)

    def __init__(self, first: bool):
        super().__init__()
        from nebula_apps.routines import Watch
        from nebula_apps.times import Count

        self.watch, self.first, self.busy = Watch(), first, False
        self.count = Count()
        self.due.connect(self._run)

    def look(self) -> None:
        if self.busy:
            return
        self.busy = True

        def work() -> None:
            try:
                if due := self.watch.look(first=self.first):
                    self.due.emit(due)
                _eyes()
                if said := self.count.look():
                    card.emit(*said, "remind")
            except Exception:
                log.warning("The slow look did not work", exc_info=True)
            finally:
                self.busy = False

        win.in_background(work)

    def _run(self, due: list[Any]) -> None:
        from nebula_apps import routines

        for one in due:
            routines.run(one)


def _just_signed_in() -> bool:
    """True once after you signed in, not when the bar is started again."""
    try:
        since = win.signed_in_at()
    except Exception:
        log.warning("No sign-in time", exc_info=True)
        return False
    if not since or abs(since - int(win.reg_get(win.OWN_KEY, "SignIn", 0) or 0)) < 5:
        return False
    import time

    win.reg_set(win.OWN_KEY, "SignIn", since)
    return time.time() - since < 600


def switcher() -> Any:
    global _switcher
    if _switcher is None:
        from nebula_apps.alttab import AltTab

        _switcher = AltTab()
    return _switcher


def _key(number: int) -> None:
    if number in (11, 12, 13):  # Win+E, Win+I and Ctrl+Shift+Esc, if chosen in the settings
        open_app({11: "files", 12: "settings", 13: "tasks"}[number])
        return
    if number in (14, 15):  # Print Screen, if chosen in the settings
        shot("screen" if number == 15 else "")
        return
    if number == 16:  # Win+V, while we remember what you copy
        open_app("clips")
        return
    if number in (17, 18, 19):  # the keys for louder, quieter and mute
        do("volume " + {17: "up", 18: "down", 19: "mute"}[number])
        return
    if number in (20, 30):  # Win+R and Win+dot
        open_app({20: "runbox", 30: "emoji"}[number])
        return
    if number == 31:  # Win+Shift+S. Windows got it too, unless you chose our own tool
        from nebula_apps import snip

        snip.seen() if snip.system() else shot()
        return
    if number in (32, 33):  # Caps Lock and Num Lock. Windows knows only a moment later how it is now
        from nebula_apps import osd

        QTimer.singleShot(70, lambda: osd.lock("caps" if number == 32 else "num"))
        return
    menu = switcher()
    if 21 <= number <= 29:  # the number keys, while the menu is open
        menu.pick(number - 21)
        return
    actions: dict[int, Callable[[], None]] = {
        1: lambda: menu.step(1),
        2: lambda: menu.step(-1),
        3: menu.pick,
        4: menu.cancel,
        5: lambda: menu.row(-1),
        6: lambda: menu.row(1),
        7: menu.close_chosen,
        8: lambda: menu.step(1, same=True),
        9: lambda: menu.step(-1, same=True),
    }
    if number in actions:
        actions[number]()


class Ears(QAbstractNativeEventFilter):
    """Messages from the helper (keys) and from other copies of this program (what to open)."""

    def __init__(self, hub: int):
        super().__init__()
        self.hub = hub
        self.keys = win.key_message()

    def nativeEventFilter(self, eventType: Any, message: Any) -> tuple[bool, int]:  # type: ignore[override]
        try:
            note = win.wintypes.MSG.from_address(int(message))
            if note.message == self.keys and note.hWnd == self.hub:
                number = int(note.wParam)
                QTimer.singleShot(0, lambda: _key(number))
                return True, 0
            if note.message == WM_COPYDATA and note.hWnd == self.hub:
                text = win.read_note(note.lParam)
                if text == "quit":
                    QTimer.singleShot(0, _leave)
                elif text and text != "keep":
                    QTimer.singleShot(0, lambda: open_app(text))
                return True, 1
        except Exception:
            log.exception("A message could not be read")
        return False, 0


class Hub(QWidget):
    """A window nobody sees. Its title is how the others find it."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(win.HUB_TITLE)


def bring_notes() -> None:
    """The notes that were on the screen."""
    from nebula_apps import notes

    try:
        notes.bring_back()
    except Exception:
        log.exception("The notes did not come back")


def _leave() -> None:
    # Closing the windows lets the notepad keep what was not saved
    for window in list(_open.values()):
        if keep := getattr(window, "keep", None):
            keep()
        window.close()
    from nebula_apps import calm, choices, notes, warm
    from nebula_apps.times import Count

    warm.close()

    if notes._store:
        notes._store.write()

    calm.close()

    if _desk:
        _desk.close()
    if Count.now:
        Count.now.save()
    choices.finish()
    if app := QApplication.instance():
        app.quit()


def _notes() -> None:
    try:
        file = logging.handlers.RotatingFileHandler(os.path.join(config_dir(), "nebula-apps.log"), maxBytes=300_000, backupCount=1, encoding="utf-8", delay=True)
        file.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logging.basicConfig(level=logging.WARNING, handlers=[file])
    except OSError:
        pass

    def oops(kind: Any, error: Any, trace: Any) -> None:
        # Without this, one small mistake would close every window
        log.error("Something went wrong", exc_info=(kind, error, trace))

    sys.excepthook = oops


class _Paper(QObject):
    """Looks for another wallpaper, no matter who changed it, and gives everything its colors."""

    found = pyqtSignal(str, object)

    def __init__(self) -> None:
        super().__init__()
        self.busy = False
        self.found.connect(self._use)

    def look(self) -> None:
        if self.busy:
            return
        self.busy = True

        def work() -> None:
            from nebula_apps import themes
            from nebula_apps.look import look

            try:
                path = win.wallpaper()
                if not path and not look.paper:
                    self.found.emit("none", None)  # one plain color. The first picture after it counts as new
                    return
                facts = os.stat(path)
                now = f"{path}|{int(facts.st_mtime)}|{facts.st_size}"
                if now != look.paper:
                    # The first one we see is the one you have already. Its colors only come when you ask for them.
                    wanted = look.follow and look.paper
                    self.found.emit(now, (themes.from_picture(path) or themes.GREY) if wanted else None)
            except (OSError, ValueError):
                pass
            except Exception:
                log.warning("The colors of the wallpaper could not be read", exc_info=True)
            finally:
                self.busy = False

        win.in_background(work)

    def _use(self, now: str, colors: Any) -> None:
        from nebula_apps import themes
        from nebula_apps.look import look

        if now == look.paper:
            return
        look.paper = now
        if colors and tuple(colors) != tuple(look.colors):
            themes.use(tuple(colors), QApplication.instance(), lambda: card.emit("New wallpaper, new colors", "Not what you want? Pick others in the theme maker."), system=True)
        else:
            look.save()


paper = _Paper()


def _veils() -> None:
    """Our windows are see-through. Over something bright they get as much dark as their text needs."""
    from core.utils.nebula_shade import bright, strip

    windows = [w for w in QApplication.topLevelWidgets() if isinstance(w, NebulaWindow) and w.isVisible() and not w.isMinimized()]
    if not windows or _veils.busy:  # type: ignore[attr-defined]
        return
    _veils.busy = True  # type: ignore[attr-defined]
    asked = [(w, w.veil, win.window_rect(int(w.winId()))) for w in windows]

    def work() -> None:
        found = []
        try:
            for window, veil, (x, y, wide, tall) in asked:
                lights = []
                for row in (y + 5, y + tall - 6):  # above the title and under everything, where no text is
                    if pixels := strip(x + 14, row, wide - 28):
                        lights.append(bright(pixels, wide - 28, 0, wide - 28))
                if lights:
                    # What is seen now has our own dark in it already, so that is taken out first
                    light = min(1.0, max(0.0, (max(lights) - 0.03 * veil) / max(0.1, 1 - veil)))
                    found.append((window, 0.0 if light <= 0.30 else min(0.85, 1 - 0.30 / light)))
        except Exception:
            log.debug("What is behind our windows can't be seen", exc_info=True)
        veils.emit(found)

    win.in_background(work)


_veils.busy = False  # type: ignore[attr-defined]


class _Veils(QObject):
    said = pyqtSignal(object)

    def emit(self, found: Any) -> None:
        self.said.emit(found)

    def put(self, found: Any) -> None:
        _veils.busy = False  # type: ignore[attr-defined]
        for window, veil in found:
            try:
                if abs(window.veil - veil) > 0.06:
                    window.veil = veil
                    window.update()
            except RuntimeError:
                pass  # it is closed by now


veils = _Veils()


def main(arguments: list[str]) -> int:
    _notes()
    if arguments[:1] == ["--apply"]:
        from nebula_apps import themes

        if len(arguments) > 3:  # after an update: your old folder, the config.yaml it was made from, the new version
            from nebula_apps import choices

            try:
                config, styles = (os.path.join(arguments[1], name) for name in ("config.yaml", "styles.css"))
                choices.keep_before(arguments[3], config, styles)
                choices.after_update(config, arguments[2])
            except Exception:
                log.exception("Your own settings could not be carried over")
        return 0 if themes.apply() else 1
    if arguments[:1] == ["--quit"]:
        win.send_to_hub("quit")
        return 0
    arguments = [os.path.abspath(a) if len(a) > 2 and os.path.exists(a) else a for a in arguments]
    wish = "keep" if arguments[:1] == ["--stay"] else " ".join(arguments) or "settings"
    if not win.only_one():
        import time

        # The first one may still be starting
        for _ in range(40):
            if win.send_to_hub(wish):
                return 0
            time.sleep(0.25)
        return 1
    from nebula_apps.clips import Keeper

    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("NebulaMapper")
    app.setStyle("Fusion")
    fonts = os.path.join(config_dir(), "nebula", "fonts")
    if os.path.isdir(fonts):
        for name in os.listdir(fonts):
            QFontDatabase.addApplicationFont(os.path.join(fonts, name))
    hub = Hub()
    ears = Ears(int(hub.winId()))
    app.installNativeEventFilter(ears)
    slow = QTimer()
    slow.setInterval(15000)
    slow.timeout.connect(_slow_look)
    slow.start()
    card.said.connect(card.show)
    fresh.said.connect(_restyle)
    clock = QTimer()
    clock.setInterval(1000)
    clock.timeout.connect(_reminders)
    clock.timeout.connect(_bells)
    clock.timeout.connect(paper.look)
    clock.timeout.connect(_veils)
    veils.said.connect(veils.put)
    clock.start()
    cards = QTimer()
    cards.setInterval(1000)
    cards.timeout.connect(_cards)
    cards.start()
    numbers = QTimer()
    numbers.setInterval(3000)
    numbers.timeout.connect(_overlay)
    numbers.start()
    from nebula_apps.corners import Corners
    from nebula_apps.sky import Skies

    corners, skies = Corners(), Skies()
    from nebula_apps.osd import Songs

    songs = Songs()
    tunes = QTimer()
    tunes.setInterval(2000)
    tunes.timeout.connect(songs.look)
    tunes.start()
    living = QTimer()
    living.setInterval(2000)
    living.timeout.connect(skies.look)
    living.start()
    keeper = Keeper()  # it listens to the clipboard, but only keeps something when you turned that on
    routines = _Routines(_just_signed_in())
    events = QTimer()
    events.setInterval(5000)
    events.timeout.connect(routines.look)
    events.timeout.connect(_lists)
    events.timeout.connect(_line)
    events.start()
    copies = QTimer()
    copies.setInterval(60_000)
    copies.timeout.connect(_backups)
    copies.start()
    QTimer.singleShot(2500, bring_notes)
    if wish == "keep":
        QTimer.singleShot(1500, lambda: switcher().winId())  # ready before the first Alt+Tab
    else:
        QTimer.singleShot(0, lambda: open_app(wish))
    end = app.exec()
    del keeper, corners
    return end
