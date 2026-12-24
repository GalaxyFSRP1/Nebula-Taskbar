"""Routines: when something happens, the PC does what you want. At a time, when a program starts, when you are away."""

import logging
import os
import queue
import re
import threading
import time
from datetime import datetime
from typing import Any

from PyQt6.QtCore import QLocale, QTime, QTimer

from nebula_apps import calm, sky, themes, wheel, win
from nebula_apps.look import art, read_json, write_json

log = logging.getLogger("nebula")

# What a routine waits for: words in front of its value, what kind of value, and what the sentence says
WHENS: dict[str, tuple[str, str]] = {
    "time": ("At a time", "time"),
    "every": ("Again and again, every", "minutes"),
    "opens": ("When a program starts", "program"),
    "closes": ("When a program closes", "program"),
    "away": ("When I am away for", "minutes"),
    "back": ("When I come back", ""),
    "start": ("When I sign in", ""),
    "battery": ("When the battery is below", "percent"),
    "unplugged": ("When I pull out the charger", ""),
    "plugged": ("When I plug in the charger", ""),
    "wifi": ("When I join the Wi-Fi", "network"),
    "left": ("When I leave the Wi-Fi", "network"),
    "offline": ("When the internet is gone", ""),
    "online": ("When the internet is back", ""),
    "never": ("Only when I start it", ""),
}
# What it can do, in the order of the list
DOES: dict[str, tuple[str, str]] = {
    "setup": ("Use the setup", "setup"),
    "open": ("Open", "thing"),
    "close": ("Close the program", "program"),
    "volume": ("Set the volume to", "percent"),
    "mute": ("Sound", "mute"),
    "dark": (f"{win.SYSTEM} gets", "dark"),
    "quiet": ("Do not disturb", "onoff"),
    "game": ("Game mode", "onoff"),
    "awake": ("Keep the PC awake", "onoff"),
    "cards": ("Desktop cards", "onoff"),
    "overlay": ("Numbers in the corner", "onoff"),
    "power": ("Power mode", "power"),
    "night": ("Night light", "night"),
    "wifi": ("Wi-Fi", "onoff"),
    "blue": ("Bluetooth", "onoff"),
    "calm": ("Calm sound", "calm"),
    "wallpaper": ("Next wallpaper", ""),
    "sky": ("Living wallpaper", "sky"),
    "theme": ("Theme", "theme"),
    "thing": ("Do", "wheel"),
    "say": ("Say", "words"),
    "lock": ("Lock the PC", ""),
    "backup": ("Make the backups", ""),
    "todo": ("Put on my to-do list", "words"),
    "wait": ("Wait", "seconds"),
}
# Only then does it run by itself. Starting one by hand always works.
ONLYS: dict[str, tuple[str, str]] = {
    "between": ("it is between", "span"),
    "runs": ("this program is open", "program"),
    "notruns": ("this program is not open", "program"),
    "wifi": ("I am in the Wi-Fi", "network"),
    "notwifi": ("I am not in the Wi-Fi", "network"),
    "plugged": ("the charger is in", ""),
    "unplugged": ("it runs on battery", ""),
    "days": ("it is one of these days", "days"),
}
VALUES: dict[str, tuple[tuple[str, str], ...]] = {
    "sky": (*((name, kind) for kind, name in sky.KINDS.items()), ("off", "off")),
    "theme": (*((name, name) for name, *_ in themes.THEMES), ("Surprise me", "surprise")),
    "wheel": tuple((name, what) for what, (name, _) in wheel.THINGS.items()),
    "onoff": (("on", "on"), ("off", "off")),
    "night": (("on", "on"), ("off", "off"), ("in the evening", "auto")),
    "calm": (*((name, kind) for kind, name in calm.KINDS.items()), ("off", "off")),
    "mute": (("off", "off"), ("on", "on")),
    "dark": (("dark", "dark"), ("light", "light")),
    "power": (("Best performance", "Best performance"), ("Balanced", "Balanced"), ("Best power efficiency", "Best power efficiency")),
}
DAYS = (("Every day", "1234567"), ("Monday to Friday", "12345"), ("Saturday and Sunday", "67"))

# To start with. Each can be changed before it is saved.
IDEAS: tuple[dict[str, Any], ...] = (
    {"name": "Good night", "when": "time", "value": "23:00", "days": "1234567", "do": [["dark", "dark"], ["quiet", "on"], ["volume", "20"]]},
    {"name": "Streaming", "when": "opens", "value": "obs" if win.LINUX else "obs64.exe", "do": [["quiet", "on"], ["awake", "on"], ["power", "Best performance"]]},
    {"name": "Stream is over", "when": "closes", "value": "obs" if win.LINUX else "obs64.exe", "do": [["quiet", "off"], ["awake", "off"], ["power", "Balanced"]]},
    {"name": "At home", "when": "wifi", "value": "The name of your Wi-Fi", "do": [["volume", "50"], ["blue", "on"]]},
    {"name": "Lunch", "when": "away", "value": "10", "do": [["mute", "off"], ["lock", ""]]},
    {"name": "Look away", "when": "every", "value": "45", "only": [["between", "09:00-18:00"], ["days", "12345"]], "do": [["say", "Look out of the window for a moment"]]},
    {"name": "Copies at night", "when": "time", "value": "22:00", "do": [["backup", ""]]},
)


# ------------------------------------------------ what is saved


def every() -> list[dict[str, Any]]:
    found = []
    for one in read_json(art("routines.json"), []):
        if isinstance(one, dict) and one.get("when") in WHENS and isinstance(one.get("do"), list) and one.get("name"):
            does = [[str(d[0]), str(d[1])] for d in one["do"] if isinstance(d, list) and len(d) == 2 and d[0] in DOES]
            only = [[str(o[0]), str(o[1])] for o in one.get("only") or [] if isinstance(o, list) and len(o) == 2 and o[0] in ONLYS] if isinstance(one.get("only"), list) else []
            found.append({"name": str(one["name"]), "on": bool(one.get("on", True)), "when": one["when"], "value": str(one.get("value", "")), "days": str(one.get("days") or "1234567"), "only": only, "do": does})
    return found


def save(new: dict[str, Any], old: str = "") -> None:
    """A new routine, or a change of the one called old. Two of them never have the same name."""
    found = every()
    names = {r["name"].lower() for r in found if r["name"] != old}
    name, count = new["name"], 2
    while name.lower() in names:
        name, count = f"{new['name']} {count}", count + 1
    new = new | {"name": name}
    at = next((i for i, r in enumerate(found) if r["name"] == old), None)
    if at is None:
        found.append(new)
    else:
        found[at] = new
    write_json(art("routines.json"), found)


def drop(name: str) -> None:
    write_json(art("routines.json"), [r for r in every() if r["name"] != name])


def switch(name: str, on: bool) -> None:
    write_json(art("routines.json"), [r | {"on": on} if r["name"] == name else r for r in every()])


def find(name: str) -> dict[str, Any] | None:
    return next((r for r in every() if r["name"].lower() == name.strip().lower()), None)


# ------------------------------------------------ checking and reading aloud


def program(name: str) -> str:
    """ "Discord", "discord.exe" and a whole path all mean the same."""
    name = name.strip().strip('"').replace("/", "\\").rsplit("\\", 1)[-1].lower()
    return name if win.LINUX or not name or name.endswith(".exe") else name + ".exe"


def tidy(kind: str, value: str) -> str | None:
    """The value the way it is kept, or None when it makes no sense."""
    value = value.strip()
    if kind == "":
        return ""
    if kind == "time":
        found = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)?", value.lower())
        if not found:
            return None
        hour, minute = int(found[1]), int(found[2] or 0)
        if found[3]:
            if not 1 <= hour <= 12:
                return None
            hour = hour % 12 + (12 if found[3] == "pm" else 0)
        return f"{hour:02d}:{minute:02d}" if hour < 24 and minute < 60 else None
    if kind == "span":
        ends = [tidy("time", part) for part in re.split(r"\s*(?:-|\u2013|to|and)\s*", value.lower(), maxsplit=1)]
        return f"{ends[0]}-{ends[1]}" if len(ends) == 2 and all(ends) and ends[0] != ends[1] else None
    if kind == "days":
        return "".join(d for d in "1234567" if d in value) or None
    if kind in ("percent", "minutes", "seconds"):
        found = re.match(r"(\d+)", value)
        low, high = {"percent": (0, 100), "minutes": (1, 1440), "seconds": (1, 3600)}[kind]
        return str(int(found[1])) if found and low <= int(found[1]) <= high else None
    if kind == "program":
        return program(value) or None
    if kind in VALUES:
        return value if any(value == v for _, v in VALUES[kind]) else None
    return value[:500] or None


_NAMES = {"obs64": "OBS", "msedge": "Edge", "winword": "Word", "powerpnt": "PowerPoint", "wt": "Terminal", "code": "VS Code", "vlc": "VLC"}


def _nice(name: str) -> str:
    name = name.removesuffix(".exe")
    if name in _NAMES:
        return _NAMES[name]
    return " ".join(word[:1].upper() + word[1:] for word in name.split(" "))


def clock(value: str) -> str:
    return QLocale.system().toString(QTime.fromString(value, "HH:mm"), QLocale.FormatType.ShortFormat)


def day_names(days: str) -> str:
    """ "135" as Mon, Wed, Fri, in the language of the PC."""
    known = {d: t for t, d in DAYS}.get(days)
    return known or ", ".join(QLocale.system().dayName(int(d), QLocale.FormatType.ShortFormat) for d in days if d in "1234567")


def when_words(one: dict[str, Any]) -> str:
    kind, value = one["when"], one["value"]
    if kind == "time":
        return f"{day_names(one['days'])} at {clock(value)}"
    return {
        "every": f"Every {value} minutes" if value != "60" else "Every hour",
        "opens": f"When {_nice(value)} starts",
        "closes": f"When {_nice(value)} closes",
        "away": f"When I am away for {value} minutes",
        "battery": f"When the battery is below {value}%",
        "wifi": f"When I join {value}",
        "left": f"When I leave {value}",
        "offline": "When the internet is gone",
        "online": "When the internet is back",
    }.get(kind, WHENS[kind][0])


def only_words(what: str, value: str) -> str:
    first, _, last = value.partition("-")
    return {
        "between": f"between {clock(first)} and {clock(last)}",
        "runs": f"while {_nice(value)} is open",
        "notruns": f"while {_nice(value)} is not open",
        "wifi": f"in {value}",
        "notwifi": f"not in {value}",
        "plugged": "with the charger in",
        "unplugged": "on battery",
        "days": day_names(value),
    }[what]


def allowed(one: dict[str, Any], now: datetime | None = None) -> bool:
    """Whether everything behind "only if" is true right now."""
    now = now or datetime.now()
    for what, value in one.get("only") or []:
        if what == "between":
            first, _, last = value.partition("-")
            here = f"{now:%H:%M}"
            good = first <= here < last if first < last else here >= first or here < last  # also over midnight
        elif what in ("runs", "notruns"):
            good = (value in win.programs()) == (what == "runs")
        elif what in ("wifi", "notwifi"):
            good = (win.network_name().lower() == value.lower()) == (what == "wifi")
        elif what in ("plugged", "unplugged"):
            power = win.battery()
            good = (power is None or bool(power[1])) == (what == "plugged")  # a PC without a battery always has power
        else:
            good = str(now.isoweekday()) in value
        if not good:
            return False
    return True


def do_words(what: str, value: str) -> str:
    return {
        "setup": f"use {value}",
        "open": "open " + re.sub(r"^https?://(www\.)?", "", value if value.startswith("http") else os.path.basename(value.replace("\\", "/")) or value).rstrip("/")[:40],
        "close": f"close {_nice(value)}",
        "volume": f"volume {value}%",
        "mute": f"sound {value}",
        "dark": f"{value} mode",
        "quiet": f"do not disturb {value}",
        "game": f"game mode {value}",
        "awake": "stay awake" if value == "on" else "may sleep",
        "cards": f"desktop cards {value}",
        "overlay": f"numbers in the corner {value}",
        "power": value.lower(),
        "night": f"night light {'in the evening' if value == 'auto' else value}",
        "wifi": f"Wi-Fi {value}",
        "blue": f"Bluetooth {value}",
        "calm": "no calm sound" if value == "off" else f"play {calm.KINDS.get(value, value).lower()}",
        "wallpaper": "next wallpaper",
        "sky": "no living wallpaper" if value == "off" else f"living wallpaper: {sky.KINDS.get(value, value).lower()}",
        "theme": "surprise colors" if value == "surprise" else f"theme {value}",
        "thing": wheel.THINGS.get(value, (value, ""))[0],
        "say": f"say \u201c{value[:40]}\u201d",
        "lock": "lock the PC",
        "backup": "make the backups",
        "todo": f"to-do: {value[:40]}",
        "wait": f"wait {value} seconds" if value != "1" else "wait a second",
    }[what]


def words(one: dict[str, Any]) -> str:
    only = ", only " + ", ".join(only_words(*o) for o in one["only"]) if one.get("only") else ""
    return f"{when_words(one)}{only}:  " + ", ".join(do_words(*d) for d in one["do"])


# ------------------------------------------------ doing it


def _volume(value: float | None = None, mute: bool | None = None) -> None:
    from core.widgets.services.volume.service import AudioOutputService

    sound = AudioOutputService().get_volume_interface()
    if sound is None:
        return
    if value is not None:
        sound.SetMasterVolumeLevelScalar(value, None)
    if mute is not None:
        sound.SetMute(mute, None)


_jobs: queue.Queue[Any] = queue.Queue()
_worker: threading.Thread | None = None


def _after(job: Any) -> None:
    """In the background, but one after the other, so that the last word of a routine counts."""
    global _worker

    def work() -> None:
        while True:
            try:
                _jobs.get()()
            except Exception:
                log.warning("Part of a routine did not work", exc_info=True)

    _jobs.put(job)
    if _worker is None:
        _worker = threading.Thread(target=work, daemon=True)
        _worker.start()


def act(what: str, value: str) -> None:
    """One thing. Runs in the main thread, so what is slow goes to the background."""
    from nebula_apps import choices, extras, hub

    if what == "setup":

        def use() -> None:
            if choices.use_setup(value):
                hub.fresh.emit()
            else:
                hub.card.emit("This setup is gone", value)

        _after(use)
    elif what == "open":
        found = re.match(r'"([^"]+)"\s*(.*)', value)
        path = os.path.expandvars(found[1] if found else value)
        win.open_it(path, found[2] if found else "")
    elif what == "close":
        import psutil

        # Asked nicely, like with the cross, so that nothing unsaved is lost
        for window in win.app_windows(everywhere=True):
            try:
                if psutil.Process(window.process_pid).name().lower() == program(value):
                    win.close_window(window.hwnd)
            except (psutil.Error, OSError):
                continue
    elif what == "volume":
        _volume(int(value) / 100, False)
    elif what == "mute":
        _volume(mute=value == "off")
    elif what == "dark":
        win.set_dark_mode(value == "dark")
    elif what == "quiet":
        _after(lambda: extras._quiet("priority" if value == "on" else "disabled"))
    elif what == "game":
        _after(lambda: extras.set_game(value == "on"))
    elif what == "awake":
        win.reg_set(win.OWN_KEY, "Awake", int(value == "on"))
    elif what == "cards":
        from nebula_apps import widgets

        widgets.set_all(on=value == "on")
    elif what == "overlay":
        win.reg_set(win.OWN_KEY, "Overlay", int(value == "on"))
    elif what == "power":
        _after(lambda: extras._power(value))
    elif what == "night":
        from nebula_apps import warm

        warm.put(value)
    elif what in ("wifi", "blue"):

        def radio() -> None:
            for name, _ in win.radios():
                if ("blue" in name.lower()) == (what == "blue"):
                    win.set_radio(name, value == "on")

        _after(radio)
    elif what == "calm":
        _after(lambda: calm.play("" if value == "off" else value))
    elif what == "wallpaper":
        _after(extras.change_wallpaper)
    elif what == "sky":
        sky.put("" if value == "off" else value)
    elif what == "theme":
        from PyQt6.QtWidgets import QApplication

        colors = next(((a, b, c) for name, a, b, c in themes.THEMES if name == value), None)
        if colors or value == "surprise":
            themes.use(colors or themes.surprise(), QApplication.instance(), system=True)
    elif what == "thing":
        if value in wheel.THINGS:
            wheel.run(value)
    elif what == "say":
        hub.card.emit(value)
        win.beep()
    elif what == "lock":
        win.lock()
    elif what == "backup":
        from nebula_apps import backup

        def copies() -> None:
            if not backup.read():
                hub.card.emit("There is no backup yet", "Open Backup and click New backup.")
                return
            good, bad = backup.all_now()
            hub.card.emit("Not every backup worked" if bad else "The copies are done", bad)

        win.in_background(copies)  # it can take long, so the rest doesn't wait for it
    elif what == "todo":
        hub.do("todo " + value)


def _steps(one: dict[str, Any], first: int) -> None:
    """From this step on. After a wait it goes on where it was, and the bar is never blocked."""
    for i, (what, value) in enumerate(one["do"][first:], first):
        if what == "wait":
            QTimer.singleShot(int(value) * 1000, lambda i=i: _steps(one, i + 1))
            return
        try:
            act(what, value)
        except Exception:
            log.warning("%s: %s %s did not work", one["name"], what, value, exc_info=True)


def run(one: dict[str, Any], loud: bool = True) -> None:
    _steps(one, 0)
    if loud and not any(what in ("say", "lock") for what, _ in one["do"]):
        from nebula_apps import hub

        hub.card.emit(one["name"], ", ".join(do_words(*d) for d in one["do"]).capitalize())


class Watch:
    """Looks every few seconds whether the time of a routine has come. look() is called from a thread and gives back
    which ones to run."""

    def __init__(self) -> None:
        self._stamp: Any = None
        self.list: list[dict[str, Any]] = []
        self._ran: dict[str, str] = {}
        self._then: datetime | None = None
        self._running: set[str] | None = None
        self._away = 0.0
        self._was_away: set[str] = set()
        self._power: tuple[int, bool] | None = None
        self._low: set[str] = set()
        self._started = False
        self._wifi: str | None = None
        self._line: bool | None = None
        self._next = 0.0
        self._again: dict[tuple[str, str], float] = {}

    def _read(self) -> None:
        try:
            facts = os.stat(art("routines.json"))
            stamp: Any = (facts.st_mtime_ns, facts.st_size, facts.st_ino)
        except OSError:
            stamp = None
        if stamp != self._stamp:
            self._stamp = stamp
            self.list = [r for r in every() if r["on"] and r["when"] != "never"] if stamp else []

    def look(self, now: datetime | None = None, first: bool = False) -> list[dict[str, Any]]:
        now = now or datetime.now()
        self._read()
        due: list[dict[str, Any]] = []
        if not self.list:
            self._then, self._running, self._started = now, None, True
            return []
        kinds = {r["when"] for r in self.list}
        before, self._then = self._then, now
        if "time" in kinds and before and before < now:
            for one in self.list:
                if one["when"] != "time":
                    continue
                hour, minute = map(int, one["value"].split(":"))
                moment = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                # Asleep at that time? Up to a quarter of an hour later is still fine.
                if before < moment <= now and (now - moment).total_seconds() < 900 and str(now.isoweekday()) in one["days"]:
                    due.append(one)
        rounds = {(r["name"], r["value"]): r for r in self.list if r["when"] == "every"}
        self._again = {key: self._again.get(key, time.monotonic()) for key in rounds}
        for key, one in rounds.items():
            if time.monotonic() - self._again[key] >= int(one["value"]) * 60:
                self._again[key] = time.monotonic()
                due.append(one)
        if kinds & {"opens", "closes"}:
            running = win.programs()
            if self._running is not None:
                came, went = running - self._running, self._running - running
                due += [r for r in self.list if (r["when"] == "opens" and r["value"] in came) or (r["when"] == "closes" and r["value"] in went)]
            self._running = running
        else:
            self._running = None
        if kinds & {"away", "back"}:
            idle = win.idle_seconds()
            # A film or a game is not being away
            if idle > self._away and not win.full_screen():
                for one in self.list:
                    if one["when"] == "away" and idle >= int(one["value"]) * 60 and one["name"] not in self._was_away:
                        self._was_away.add(one["name"])
                        due.append(one)
                if idle >= 300:
                    self._was_away.add("")
            elif idle < self._away:
                if "" in self._was_away:
                    due += [r for r in self.list if r["when"] == "back"]
                self._was_away.clear()
            self._away = idle
        if kinds & {"battery", "plugged", "unplugged"}:
            power = win.battery()
            if power and self._power:
                if power[1] != self._power[1]:
                    due += [r for r in self.list if r["when"] == ("plugged" if power[1] else "unplugged")]
                    self._low.clear()
            if power and not power[1]:
                for one in self.list:
                    if one["when"] == "battery" and power[0] < int(one["value"]) and one["name"] not in self._low:
                        self._low.add(one["name"])
                        due.append(one)
            self._power = power or self._power
        if kinds & {"wifi", "left"} and time.monotonic() > self._next:
            self._next = time.monotonic() + 10
            here = win.network_name()
            if self._wifi is not None and here != self._wifi:
                due += [r for r in self.list if (r["when"] == "wifi" and r["value"].lower() == here.lower()) or (r["when"] == "left" and r["value"].lower() == self._wifi.lower())]
            self._wifi = here
        if kinds & {"offline", "online"}:
            from nebula_apps import connection

            win.in_background(lambda: connection.look_now(connection.is_on()))
            there = connection.watcher.good
            if there is not None:
                if self._line is not None and there != self._line:
                    due += [r for r in self.list if r["when"] == ("online" if there else "offline")]
                self._line = there
        if not self._started:
            self._started = True
            if first:
                due += [r for r in self.list if r["when"] == "start"]
        return [one for one in due if allowed(one, now)]


def idea(index: int) -> dict[str, Any]:
    one = dict(IDEAS[index])
    return {"on": True, "days": "1234567"} | one | {"do": [list(d) for d in one["do"]], "only": [list(o) for o in one.get("only", ())]}


def blank() -> dict[str, Any]:
    return {"name": "", "on": True, "when": "time", "value": "", "days": "1234567", "only": [], "do": [["dark", "dark"]]}
