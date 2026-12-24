"""Things that work by themselves: game mode, reminders, day and night, new wallpapers. Also clean-up, checks and theme codes."""

import logging
import os
import random
import re
import time
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

from nebula_apps import win
from nebula_apps.look import art, config_dir, read_json, when, write_json

log = logging.getLogger("nebula")

# ------------------------------------------------ game mode

VIDEO = ("firefox", "chrome", "chromium", "brave", "opera", "vivaldi", "vlc", "mpv", "totem", "celluloid", "haruna", "smplayer", "soffice.bin", "firefox-esr", "msedge") if win.LINUX else ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "vlc.exe", "mpv.exe", "video.ui.exe", "powerpnt.exe", "netflix.exe")


def _power(name: str = "") -> str:
    """The power mode now, or puts one on."""
    try:
        from core.widgets.services.power_mode import power_mode_api as power

        if not power.is_mode_supported():
            return ""
        if not name:
            now = power.get_active_mode()
            return str(now[0]) if now else ""
        for known, guid in power.get_modes():
            if known == name:
                power.set_mode(guid)
        return name
    except Exception:
        log.warning("No power mode", exc_info=True)
        return ""


def _quiet(mode: str = "") -> str:
    """Do not disturb now, or turns it on or off."""
    try:
        from core.widgets.services.dnd.dnd_api import DndService

        if mode:
            DndService.set_status(mode)
            return mode
        return str(DndService.get_status())
    except Exception:
        log.warning("No do not disturb", exc_info=True)
        return ""


def game_on() -> bool:
    return bool(read_json(art("game.json"), {}).get("on"))


def set_game(on: bool, itself: bool = False) -> None:
    """Quiet, fast and awake. What it changes is written down first, so that off brings back exactly what was there."""
    state = read_json(art("game.json"), {})
    if bool(state.get("on")) == on:
        return
    if on:
        before = {"Glow": win.reg_get(win.OWN_KEY, "Glow", 1), "Awake": win.reg_get(win.OWN_KEY, "Awake", 0), "power": _power(), "quiet": _quiet()}
        write_json(art("game.json"), {"on": True, "itself": itself, "before": before})
        win.reg_set(win.OWN_KEY, "Glow", 0)
        win.reg_set(win.OWN_KEY, "Awake", 1)
        if before["power"]:
            _power("Best performance")
        if before["quiet"] == "disabled":
            _quiet("priority")
        return
    before = state.get("before") or {}
    for name, start in (("Glow", 1), ("Awake", 0)):
        value = before.get(name, start)
        win.reg_set(win.OWN_KEY, name, int(value) if isinstance(value, int) else start)
    if before.get("power"):
        _power(str(before["power"]))
    if before.get("quiet") == "disabled":
        _quiet("disabled")
    write_json(art("game.json"), {"on": False})


class GameWatch:
    """Turns game mode on when a game fills the screen, and off again half a minute after it is gone."""

    def __init__(self) -> None:
        self.seen = 0
        self.gone = 0

    def look(self) -> None:
        state = read_json(art("game.json"), {})
        if not win.reg_get(win.OWN_KEY, "GameAuto", 0) and not state.get("itself"):
            return
        playing = win.full_screen()
        game = bool(playing) and playing not in VIDEO
        self.seen = self.seen + 1 if game else 0
        self.gone = 0 if game else self.gone + 1
        if self.seen >= 2 and not state.get("on") and win.reg_get(win.OWN_KEY, "GameAuto", 0):
            set_game(True, itself=True)
        elif self.gone >= 3 and state.get("on") and state.get("itself"):
            set_game(False)


# ------------------------------------------------ reminders

_LENGTH = re.compile(r"(\d+(?:[.,]\d+)?)\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h)\b", re.I)
_CLOCK = re.compile(r"^at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", re.I)
_START = re.compile(r"^(remind(?:\s+me)?|timer|alarm)\b\s*", re.I)


_AGAIN = re.compile(r"^every\s+((?:\d+\s*)?(?:minutes?|mins?|hours?|hrs?|h)\b|day\b|morning\b|evening\b|weekend\b|(?:week|work)days?\b|(?:(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:days?)?\b[\s,]*(?:and\s+)?)+)[\s,]*", re.I)
_LATER = re.compile(r"\s+at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$", re.I)


def _hour(clock: Any) -> tuple[int, int] | None:
    hour, minute, half = int(clock[1]), int(clock[2] or 0), (clock[3] or "").lower()
    if minute > 59 or hour > 23 or (half and not 1 <= hour <= 12):
        return None
    return (hour % 12 + (12 if half == "pm" else 0) if half else hour), minute


def next_time(again: str, last: float, now: float) -> float:
    """When one that comes back is due next. again is m45 for every 45 minutes, or d135 for those days of the week."""
    if again[0] == "m":
        step = int(again[1:]) * 60
        return last + step * (int((now - last) // step) + 1) if now >= last else last
    moment = datetime.fromtimestamp(last)
    while moment.timestamp() <= now or str(moment.isoweekday()) not in again:
        moment += timedelta(days=1)  # on the clock, so summer time changes nothing
    return moment.timestamp()


def again_words(again: str) -> str:
    if not _good(again):
        return ""
    if again[0] == "m":
        count = int(again[1:])
        return "every hour" if count == 60 else f"every {count // 60} hours" if count % 60 == 0 else f"every {count} minutes"
    from nebula_apps.routines import day_names

    said = day_names(again[1:])
    return said[0].lower() + said[1:] if again == "d1234567" else said


def _good(again: Any) -> bool:
    return isinstance(again, str) and bool(re.fullmatch(r"m[1-9]\d{0,4}|d[1-7]{1,7}", again))


def _every(rest: str, found: Any, now: datetime) -> tuple[float, str, str] | None:
    """ "every day at 8 take the pills", "every mon and thu at 18:30 trash", "every 2 hours drink something"."""
    kind = found[1].lower()
    rest = rest[found.end() :]
    if length := re.match(r"(\d*)\s*(m|h)", kind) if not kind.startswith("mo") else None:
        count = int(length[1] or 1) * (60 if length[2] == "h" else 1)
        if not 1 <= count <= 1440:
            return None
        return now.timestamp() + count * 60, _said(rest), f"m{count}"
    clock = _CLOCK.match(rest)
    if clock:
        rest = rest[clock.end() :]
    elif clock := _LATER.search(rest):
        rest = rest[: clock.start()]
    time_ = _hour(clock) if clock else (8, 0) if kind == "morning" else (19, 0) if kind == "evening" else (9, 0)
    if time_ is None:
        return None
    if kind in ("day", "morning", "evening"):
        days = "1234567"
    elif kind == "weekend":
        days = "67"
    elif kind.startswith(("weekday", "workday")):
        days = "12345"
    else:
        days = "".join(sorted({str(["mon", "tue", "wed", "thu", "fri", "sat", "sun"].index(name[:3]) + 1) for name in re.findall(r"[a-z]+", kind) if name != "and"}))
    first = now.replace(hour=time_[0], minute=time_[1], second=0, microsecond=0)
    again = "d" + days
    return next_time(again, first.timestamp(), now.timestamp()), _said(rest), again


def _said(rest: str) -> str:
    return re.sub(r"^\s*(?:to|for|:|-)\s+", "", rest).strip()[:120] or "Time is up"


def parse_reminder(text: str, now: datetime | None = None) -> tuple[float, str, str] | None:
    """ "10 min tea", "remind me in 1 h 30 min to stretch", "remind at 5:30 pm call Sam", "remind every day at 8 pills".
    When, what, and how it comes back ("" when it doesn't). None when it is something else."""
    now = now or datetime.now()
    rest = text.strip()
    asked = _START.match(rest)
    if asked:
        rest = rest[asked.end() :]
    rest = re.sub(r"^in\s+(?=\d)", "", rest, flags=re.I)
    if asked and (found := _AGAIN.match(rest)):
        return _every(rest, found, now)
    clock = _CLOCK.match(rest) if asked else None
    if clock:
        if (exact := _hour(clock)) is None:
            return None
        (hour, minute), half = exact, clock[3]
        when_ = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if when_ <= now and not half and hour < 12 and when_ + timedelta(hours=12) > now:
            when_ += timedelta(hours=12)  # "at 5" in the afternoon is 5 pm
        if when_ <= now:
            when_ += timedelta(days=1)
        rest = rest[clock.end() :]
        due = when_.timestamp()
    else:
        seconds, end = 0.0, 0
        while found := _LENGTH.match(rest, end):
            unit = found[2].lower()
            if not asked and len(unit) < 3 and unit != "hr":
                return None  # "10 m" may be meters
            seconds += float(found[1].replace(",", ".")) * (1 if unit[0] == "s" else 60 if unit[0] == "m" else 3600)
            end = found.end()
            while end < len(rest) and rest[end] in " ,":
                end += 1
        if not seconds and asked and (bare := re.match(r"(\d{1,4})\b", rest)):
            seconds, end = int(bare[1]) * 60.0, bare.end()  # "timer 10"
        if not 1 <= seconds <= 7 * 86400:
            return None
        rest = rest[end:]
        due = now.timestamp() + seconds
    return due, _said(rest), ""


def reminders() -> list[dict[str, Any]]:
    found = read_json(art("reminders.json"), [])
    return sorted((r for r in found if isinstance(r, dict) and isinstance(r.get("when"), (int, float))), key=lambda r: r["when"])


def add_reminder(due: float, text: str, again: str = "") -> None:
    write_json(art("reminders.json"), [*reminders(), {"when": due, "text": text} | ({"again": again} if again else {})])


def drop_reminder(due: float, text: str) -> None:
    write_json(art("reminders.json"), [r for r in reminders() if (r["when"], r.get("text")) != (due, text)])


def take_due(now: float | None = None) -> list[dict[str, Any]]:
    """The ones whose time has come. They are taken off the list, or get their next time when they come back."""
    now = now or time.time()
    every = reminders()
    due = [r for r in every if r["when"] <= now]
    if due:
        later = [r | {"when": next_time(r["again"], r["when"], now)} for r in due if _good(r.get("again"))]
        write_json(art("reminders.json"), [r for r in every if r["when"] > now] + later)
    return due


# ------------------------------------------------ day and night, and a new wallpaper now and then


def day_plan() -> dict[str, Any]:
    plan = {"on": False, "day": "", "night": "", "from": 8, "to": 20, "last": ""}
    plan.update({k: v for k, v in read_json(art("day.json"), {}).items() if k in plan and isinstance(v, type(plan[k]))})
    return plan


def set_day_plan(**changes: Any) -> None:
    write_json(art("day.json"), day_plan() | {"last": ""} | changes)


def day_or_night(plan: dict[str, Any], hour: int) -> str:
    start, end = plan["from"], plan["to"]
    if start == end:
        return "day"
    day = start <= hour < end if start < end else hour >= start or hour < end
    return "day" if day else "night"


def follow_day() -> str:
    """Puts on the setup of the day or the night, once when it begins. Gives back its name, or nothing."""
    plan = day_plan()
    if not plan["on"]:
        return ""
    now = day_or_night(plan, datetime.now().hour)
    if plan["last"] == now:
        return ""
    write_json(art("day.json"), plan | {"last": now})
    return str(plan[now])


def slides_folder() -> str:
    return str(win.reg_get(win.OWN_KEY, "SlidesFolder", "") or win.known_folder("Pictures"))


def next_wallpaper() -> str:
    """A picture from the folder, but not the one that is on."""
    now = os.path.normcase(win.wallpaper())
    try:
        found = [e.path for e in os.scandir(slides_folder()) if e.is_file() and e.name.lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".webp"))]
    except OSError:
        return ""
    found = [p for p in found if os.path.normcase(p) != now]
    return random.choice(found) if found else ""


def change_wallpaper() -> bool:
    path = next_wallpaper()
    if path:
        win.set_wallpaper(os.path.normpath(path))
    win.reg_set(win.OWN_KEY, "SlidesLast", int(time.time()))
    return bool(path)


def slides_due() -> bool:
    minutes = win.reg_get(win.OWN_KEY, "Slides", 0)
    if not isinstance(minutes, int) or minutes <= 0:
        return False
    last = win.reg_get(win.OWN_KEY, "SlidesLast", 0)
    return time.time() - (last if isinstance(last, int) else 0) >= minutes * 60


# ------------------------------------------------ clean up

KEEP = 7 * 86400  # newer files may still be needed


def _files(folder: str) -> Iterator[os.DirEntry[str]]:
    """Every file below a folder. Links to other folders are not followed, so nothing outside is ever touched."""
    todo = [folder]
    while todo:
        try:
            with os.scandir(todo.pop()) as inside:
                for entry in inside:
                    try:
                        if entry.is_symlink() or entry.is_junction():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            todo.append(entry.path)
                        else:
                            yield entry
                    except OSError:
                        continue
        except OSError:
            continue


def _places() -> dict[str, list[str]]:
    if win.LINUX:
        return win.rubbish_places()
    local = os.environ.get("LOCALAPPDATA", "")
    temp = os.path.normpath(os.environ.get("TEMP") or os.path.join(local, "Temp"))
    # Only a folder that is really called Temp, in case somebody pointed TEMP at a drive or at their documents
    temps = [temp] if os.path.basename(temp).lower() in ("temp", "tmp") and os.path.isdir(temp) else []
    reports = [os.path.join(local, "CrashDumps"), os.path.join(local, "Microsoft", "Windows", "WER", "ReportArchive"), os.path.join(local, "Microsoft", "Windows", "WER", "ReportQueue")] if local else []
    return {"temp": temps, "crash": [p for p in reports if os.path.isdir(p)]}


KINDS = {
    "temp": ("Small pictures and other copies", "Programs make them again when they need them. Only what is older than a week.") if win.LINUX else ("Temporary files", "Left behind by apps. Only what is older than a week."),
    "crash": ("Crash reports", f"What {win.SYSTEM} wrote down when a program stopped working."),
    "bin": (win.BIN, "What you deleted. After this it is really gone."),
}


def rubbish() -> dict[str, tuple[int, int]]:
    """How much there is of each kind: bytes and number of files."""
    old = time.time() - KEEP
    found = {}
    for kind, folders in _places().items():
        total = count = 0
        for folder in folders:
            for entry in _files(folder):
                try:
                    facts = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if facts.st_mtime < old:
                    total += facts.st_size
                    count += 1
        found[kind] = (total, count)
    found["bin"] = win.recycle_bin()
    return found


def _older(path: str, than: float) -> bool:
    try:
        return os.path.getmtime(path) < than
    except OSError:
        return False


def clean_up(kind: str) -> int:
    """Gives back how many bytes are free again. A file that is in use stays."""
    if kind == "bin":
        total = win.recycle_bin()[0]
        win.empty_recycle_bin()
        return max(0, total - win.recycle_bin()[0])
    old = time.time() - KEEP
    freed = 0
    for folder in _places().get(kind, []):
        # Looked up first, because emptying a folder makes it look new
        aged = [path for path, _, _ in os.walk(folder, topdown=False) if path != folder and _older(path, old)]
        for entry in list(_files(folder)):
            try:
                facts = entry.stat(follow_symlinks=False)
                if facts.st_mtime < old:
                    os.remove(entry.path)
                    freed += facts.st_size
            except OSError:
                continue
        for path in aged:
            try:
                os.rmdir(path)  # only works on an empty one
            except OSError:
                continue
    return freed


def biggest(count: int = 12) -> list[tuple[str, int]]:
    """The biggest files in your own folder. What belongs to apps is left out."""
    import heapq

    home = os.path.expanduser("~")
    top: list[tuple[int, str]] = []
    try:
        starts = [e for e in os.scandir(home) if not e.name.startswith(".") and e.name.lower() != "appdata" and not e.is_symlink() and not e.is_junction()]
    except OSError:
        return []
    for start in starts:
        for entry in _files(start.path) if start.is_dir() else (start,):
            try:
                item = (entry.stat(follow_symlinks=False).st_size, entry.path)
            except OSError:
                continue
            if len(top) < count:
                heapq.heappush(top, item)
            elif item > top[0]:
                heapq.heapreplace(top, item)
    return [(path, total) for total, path in sorted(top, reverse=True) if total > 50_000_000]


# ------------------------------------------------ is everything all right?


def _log_errors() -> list[str]:
    today = time.strftime("%Y-%m-%d")
    found: list[str] = []
    for name in ("yasb.log", "nebula-apps.log"):
        try:
            with open(os.path.join(config_dir(), name), "rb") as file:
                file.seek(max(0, os.path.getsize(file.name) - 200_000))
                lines = file.read().decode("utf-8", "replace").splitlines()
        except OSError:
            continue
        found += [f"{name}: {line[:300]}" for line in lines if today in line and (" ERROR" in line or "CRITICAL" in line)]
    return found


def check_all() -> list[tuple[str, bool, str, str]]:
    """Title, good or not, what is wrong, and which repair helps."""
    import psutil

    running = {(p.info["name"] or "").lower() for p in psutil.process_iter(["name"])}
    found: list[tuple[str, bool, str, str]] = []

    def add(title: str, good: bool, wrong: str, repair: str = "") -> None:
        found.append((title, good, "" if good else wrong, "" if good else repair))

    if win.LINUX:
        for one in win.health():
            add(*one)
    else:
        add("The bar is running", "yasb.exe" in running, "It is closed.", "bar")
        add("The helper is running", "taskbarhider.exe" in running, "Without it there are no shortcuts and no Alt+Tab menu.", "helper")
    try:
        import yaml

        with open(os.path.join(config_dir(), "config.yaml"), encoding="utf-8-sig") as file:
            good, wrong = isinstance(yaml.safe_load(file), dict), "It is empty."
    except Exception as error:
        spot = getattr(error, "problem_mark", None)
        good, wrong = False, f"There is a mistake in line {spot.line + 1}." if spot else "It can't be read."
    add("Your settings file is fine", good, wrong + " The bar keeps the last good one.", "config")
    add("The theme files are there", os.path.isdir(art("base")) and os.path.isfile(os.path.join(config_dir(), "styles.css")), f"Run {win.UPDATER} again.", "update")
    starts = {name.lower(): on for name, _, on, _ in win.startup_apps()}
    add(f"It starts with {win.SYSTEM}" if not win.LINUX else "It starts when you sign in", bool(starts.get("nebula taskbar")) if win.LINUX else bool(starts.get("yasb")) and bool(starts.get("violettaskbar")), "You may have turned that off yourself.", "startup")
    state = win.update_state()
    mine, there = state.get("mine", ""), state.get("version", "")
    ready = state.get("state") in ("ready", "ask") and there != mine
    add("It is up to date", not ready and state.get("state") != "failed", f"You have {mine}, and {there} is ready." if ready else "The last update did not work.", "update")
    errors = _log_errors()
    add("No mistakes written down today", not errors, f"{len(errors)} today. Copy the report and send it to whoever helps you.")
    return found


def report() -> str:
    """For whoever helps you. Your name is taken out of it."""
    lines = [f"NebulaMapper Taskbar {win.update_state().get('mine') or '?'}, {when(time.time())}"]
    lines += [f"{'ok ' if good else 'NOT OK'}  {title}  {wrong}" for title, good, wrong, _ in check_all()]
    lines += _log_errors()[-25:]
    text = "\n".join(lines)
    user = os.path.basename(os.path.expanduser("~"))
    return text.replace(user, "you") if len(user) > 2 else text


def repair(what: str) -> bool:
    if win.LINUX and what in ("bar", "helper"):
        return win.restart()
    if what in ("bar", "helper"):
        name = {"bar": "yasb", "helper": "violettaskbar"}[what]
        for title, command, _, _ in win.startup_apps():
            if title.lower() == name:
                win.start_command(command)
                return True
        return False
    if what == "startup":
        for name in ("Nebula Taskbar",) if win.LINUX else ("YASB", "VioletTaskbar"):
            win.set_startup(name, True)
        return True
    if what == "config":
        win.open_it("notepad.exe", '"' + os.path.join(config_dir(), "config.yaml") + '"')
        return True
    return False


def restart_bar() -> bool:
    if win.LINUX:
        return win.restart()
    import psutil

    for process in psutil.process_iter(["name"]):
        if (process.info["name"] or "").lower() == "yasb.exe":
            try:
                process.terminate()
                process.wait(5)
            except psutil.Error:
                pass
    return repair("bar")


# ------------------------------------------------ theme codes, to give a theme to a friend


def theme_code(colors: list[str] | tuple[str, ...], bar: float, popups: float, windows: float) -> str:
    return "Nebula:" + "-".join(c.lstrip("#").upper() for c in colors) + "-" + "-".join(str(round(100 * v)) for v in (bar, popups, windows))


def read_code(text: str) -> tuple[list[str], tuple[float, float, float]] | None:
    found = re.search(r"nebula:\s*([0-9a-f]{6})-([0-9a-f]{6})-([0-9a-f]{6})(?:-(\d{1,3})-(\d{1,3})-(\d{1,3}))?", text, re.I)
    if not found:
        return None
    shares = [min(1.0, max(0.05, int(found[i] or 25) / 100)) for i in (4, 5, 6)]
    return ["#" + found[i].lower() for i in (1, 2, 3)], (shares[0], shares[1], shares[2])

