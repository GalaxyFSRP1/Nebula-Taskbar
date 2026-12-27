"""What you switched on and off on the bar, kept through restarts and updates, and whole setups to go back to."""

import logging
import os
import re
import threading
import time
from typing import Any

from nebula_apps import win
from nebula_apps.look import _patiently, art, config_dir, look, read_json, write_json, write_text

log = logging.getLogger("nebula")

# The parts of the bar: name in config.yaml, title, what it is
ISLANDS: dict[str, tuple[tuple[str, str, str], ...]] = {
    "launcher_island": (
        ("home", "Star menu", "Your shortcuts and the power options."),
        ("drawer", "App drawer", "All apps on this PC."),
        ("search", "Search", "Its keys still open it when this is off." if win.LINUX else "The Windows key still opens it when this is off."),
        ("windows", "Task view", "All windows and desktops at once."),
        ("status", "Heart: PC status", "Ctrl+Alt+S still opens it when this is off."),
    ),
    "stats_island": (
        ("weather", "Weather", ""),
        ("cpu", "Processor", ""),
        ("gpu", "Graphics card", ""),
        ("memory", "Memory", ""),
        ("drives", "Drives", "How full they are."),
        ("traffic", "Internet speed", ""),
    ),
    "media_island": (
        ("visualizer", "Music bars", "They move with the sound."),
        ("media", "What is playing", ""),
    ),
    "tools_island": (
        ("updates", f"{win.SYSTEM} updates", "Only there when some are waiting."),
        ("todo", "To-do list", ""),
        ("notes", "Notes", ""),
        ("focus", "Focus timer", ""),
        ("snip", "Screenshot", ""),
        ("wallpapers", "Wallpapers", ""),
        ("bin", "Recycle Bin", ""),
    ),
    "tray_island": (
        ("systray", "Icons of running programs", ""),
        ("microphone", "Microphone", ""),
        ("wifi", "Wi-Fi", ""),
        ("bluetooth", "Bluetooth", ""),
        ("volume", "Volume", ""),
        ("battery", "Battery", "Only there on a laptop."),
        ("notifications", "Notifications", ""),
        ("clock", "Clock", ""),
        ("control_center", "Control center", ""),
    ),
}
SIDES = {"left": ("launcher_island", "desktops", "stats_island"), "right": ("media_island", "tools_island", "tray_island")}
PARTS = ("desktops", *(name for parts in ISLANDS.values() for name, _, _ in parts))
FIXED = ("home",)  # the way back to these settings
HIDDEN = ("search", "status")  # only hidden when off, because their keys must keep working. nebula_fit.py does that.
SWITCHES = ("Line", "AltTab", "AltTabAll", "OurApps", "AutoUpdate", "Glow", "Awake", "WindowsKey", "Rest", "ThemeColors", "GameAuto", "Slides", "SlidesFolder", "PrintKey", "Clips", "Time", "OverlayGames", "OverlayCorner", "VolumeKeys", "SnipCard", "SnipGlow", "LockCard", "Sky", "SkyMany", "CornerTL", "CornerTR", "CornerBL", "CornerBR", "Eyes", "ShotKey", "Standby", "StandbyFace", "StandbySky", "StandbyLock", "LayoutGap", "SongCard", "WallDaily", "WallKind")
DATE = "<font color='#93a4c8'>%a %b %d</font>&nbsp;&nbsp;&nbsp;"
_lock = threading.RLock()


def _config() -> str:
    return os.path.join(config_dir(), "config.yaml")


def _read(path: str) -> str:
    def work() -> str:
        with open(path, encoding="utf-8-sig", newline="") as file:
            return file.read()

    try:
        return _patiently(work)
    except OSError:
        return ""


# ------------------------------------------------ the lists in config.yaml


def _side(name: str) -> re.Pattern[str]:
    return re.compile(r"(?m)^(      " + name + r": )\[([^\]\r\n]*)\]")


def _island(name: str) -> re.Pattern[str]:
    return re.compile(r"(?m)^(  " + name + r":[^\n]*\n(?:(?:    [^\n]*|[ \t]*\r?)\n)*?      widgets: )\[([^\]\r\n]*)\]")


def _names(text: str, pattern: re.Pattern[str]) -> list[str] | None:
    found = pattern.search(text)
    return None if not found else [n.strip().strip("\"'") for n in found[2].split(",") if n.strip()]


def _put(text: str, pattern: re.Pattern[str], names: list[str]) -> str:
    return pattern.sub(lambda m: m[1] + "[" + ", ".join(f'"{n}"' for n in names) + "]", text, count=1)


def _in_order(names: list[str], new: str, order: tuple[str, ...]) -> list[str]:
    """Puts a name where it belongs. Names we do not know, like widgets of your own, stay where they are."""
    before = order[: order.index(new)]
    at = max((names.index(n) + 1 for n in before if n in names), default=0)
    return [*names[:at], new, *names[at:]]


def shown(text: str) -> set[str]:
    """The parts that are on the bar."""
    here: set[str] = set()
    for side in SIDES:
        for name in _names(text, _side(side)) or []:
            here |= set(_names(text, _island(name)) or []) if name in ISLANDS else {name}
    return here & set(PARTS)


def arrange(text: str, wishes: dict[str, bool]) -> str:
    """Puts parts on the bar and takes others away. A part without a wish stays as it is."""
    on = shown(text)
    for side, order in SIDES.items():
        names = _names(text, _side(side))
        if names is None:
            continue
        for name in order:
            if name == "desktops":
                want = wishes.get(name, name in on)
                if want and name not in names:
                    names = _in_order(names, name, order)
                elif not want and name in names:
                    names.remove(name)
                continue
            inside = _names(text, _island(name))
            if inside is None:
                continue
            parts = tuple(part for part, _, _ in ISLANDS[name])
            if name not in names:
                inside = [n for n in inside if n not in parts]  # it was not there, so neither were its parts
            for part in parts:
                want = part in FIXED or part in HIDDEN or wishes.get(part, part in on)
                if want and part not in inside and re.search(rf"(?m)^  {part}:", text):
                    inside = _in_order(inside, part, parts)
                elif not want and part in inside:
                    inside.remove(part)
            if inside and name not in names:
                names = _in_order(names, name, order)
            elif not inside and name in names:
                names.remove(name)
            text = _put(text, _island(name), inside or [parts[-1]])
        text = _put(text, _side(side), names)
    return text


# ------------------------------------------------ choices, kept in choices.json


def _saved() -> dict[str, Any]:
    data = read_json(art("choices.json"), {})
    if not isinstance(data, dict):
        data = {}
    parts = data.get("parts")
    data["parts"] = {k: bool(v) for k, v in parts.items() if k in PARTS} if isinstance(parts, dict) else {}
    return data


def is_on(part: str) -> bool:
    wish = _saved()["parts"].get(part)
    return part in shown(_read(_config())) if wish is None else wish


_wait: threading.Timer | None = None


def switch(part: str, on: bool) -> None:
    """Kept at once. The bar follows a moment later, so that five switches in a row draw it only once."""
    global _wait
    with _lock:
        data = _saved()
        data["parts"][part] = on
        write_json(art("choices.json"), data)
        if _wait:
            _wait.cancel()
        _wait = threading.Timer(0.8, flush)
        _wait.daemon = True
        _wait.start()


def flush() -> None:
    """Brings config.yaml in line with the choices."""
    global _wait
    with _lock:
        if _wait:
            _wait.cancel()
            _wait = None
        old = _read(_config())
        if not old:
            return
        data = _saved()
        new = arrange(old, data["parts"])
        if new != old:
            write_text(_config(), new)
        data["written"] = sorted(shown(new))
        write_json(art("choices.json"), data)


def finish() -> None:
    """Before the apps close: a switch of a moment ago still has to reach the bar."""
    if _wait:
        flush()


def back_to_all() -> None:
    """Every part back on the bar."""
    with _lock:
        data = _saved()
        data["parts"] = dict.fromkeys(PARTS, True)
        write_json(art("choices.json"), data)
        flush()


# ------------------------------------------------ clock and units


def _change(work: Any) -> None:
    with _lock:
        old = _read(_config())
        new = work(old)
        if new and new != old:
            write_text(_config(), new)


def _clock(text: str) -> str:
    found = re.search(r'(?m)^      label: "(\{[^"\r\n]*%[IH]:%M[^"\r\n]*\})"', text)
    return found[1] if found else ""


def clock24() -> bool:
    return "%H" in _clock(_read(_config()))


def _to24(text: str, on: bool) -> str:
    def lines(m: re.Match[str]) -> str:
        return re.sub(r"%I:%M(:%S)? %p", r"%H:%M\1", m[0]) if on else re.sub(r"%H:%M(:%S)?(?! %p)", r"%I:%M\1 %p", m[0])

    text = re.sub(r'(?m)^      label(?:_alt)?: "\{[^"\r\n]*%[IH]:%M[^"\r\n]*\}"', lines, text)
    return re.sub(r'(time_format: )"(?:12|24)h"', rf'\1"{24 if on else 12}h"', text)


def set_clock24(on: bool) -> None:
    _change(lambda text: _to24(text, on))


def date() -> bool:
    return "%d" in _clock(_read(_config()))


def _with_date(text: str, on: bool) -> str:
    now = _clock(text)
    new = "{" + DATE + now[1:] if on and "%d" not in now else now.replace(DATE, "") if not on else now
    return text.replace(f'      label: "{now}"', f'      label: "{new}"', 1) if now else text


def set_date(on: bool) -> None:
    _change(lambda text: _with_date(text, on))


def metric() -> bool:
    return bool(re.search(r'(?m)^      units: "metric"', _read(_config())))


def _to_metric(text: str, on: bool) -> str:
    return re.sub(r'(?m)^(      units: )"(?:imperial|metric)"', rf'\1"{"metric" if on else "imperial"}"', text)


def set_metric(on: bool) -> None:
    _change(lambda text: _to_metric(text, on))


def hide_on_fullscreen() -> bool:
    """Whether the bar gets out of the way of a window that covers the whole screen."""
    found = re.search(r"(?m)^[ \t]+hide_on_fullscreen:[ \t]*(true|false)\b", _read(_config()))
    return found is None or found[1] == "true"


def _to_hide_fullscreen(text: str, on: bool) -> str:
    value = "true" if on else "false"
    line = re.compile(r"(?m)^([ \t]+hide_on_fullscreen:[ \t]*)(true|false)([^\r\n]*)$")
    if line.search(text):
        return line.sub(lambda m: m[1] + value + m[3], text, count=1)
    block = re.search(r"(?m)^([ \t]+)window_flags:[ \t]*\r?\n", text)
    if not block:
        return text
    newline = "\r\n" if "\r\n" in text else "\n"
    insert = f"{block[1]}  hide_on_fullscreen: {value}{newline}"
    return text[: block.end()] + insert + text[block.end() :]


def set_hide_on_fullscreen(on: bool) -> None:
    _change(lambda text: _to_hide_fullscreen(text, on))


def windows_app_bar() -> bool:
    """Whether maximized windows stop above the bar instead of covering it."""
    found = re.search(r"(?m)^[ \t]+windows_app_bar:[ \t]*(true|false)\b", _read(_config()))
    return found is None or found[1] == "true"


def _to_windows_app_bar(text: str, on: bool) -> str:
    value = "true" if on else "false"
    line = re.compile(r"(?m)^([ \t]+windows_app_bar:[ \t]*)(true|false)([^\r\n]*)$")
    if line.search(text):
        return line.sub(lambda m: m[1] + value + m[3], text, count=1)
    anchor = re.search(r"(?m)^([ \t]+)hide_on_fullscreen:[ \t]*(?:true|false)[^\r\n]*(\r?\n)", text)
    if anchor:
        newline = anchor[2] or ("\r\n" if "\r\n" in text else "\n")
        insert = f"{anchor[1]}windows_app_bar: {value}{newline}"
        return text[: anchor.end()] + insert + text[anchor.end() :]
    block = re.search(r"(?m)^([ \t]+)window_flags:[ \t]*\r?\n", text)
    if not block:
        return text
    newline = "\r\n" if "\r\n" in text else "\n"
    insert = f"{block[1]}  windows_app_bar: {value}{newline}"
    return text[: block.end()] + insert + text[block.end() :]


def set_windows_app_bar(on: bool) -> None:
    _change(lambda text: _to_windows_app_bar(text, on))


def music_style() -> str:
    found = re.search(r'(?m)^      style: "(bars|waves|dots)"', _read(_config()))
    return found[1] if found else "bars"


def _with_style(text: str, style: str) -> str:
    return re.sub(r'(?m)^(      style: )"(?:bars|waves|dots)"', rf'\1"{style}"', text)


def set_music_style(style: str) -> None:
    _change(lambda text: _with_style(text, style))


# ------------------------------------------------ carrying your own changes in config.yaml over an update


def _values(text: str) -> dict[str, tuple[int, int, int, str]]:
    """Path of each single value: its line, where it starts and ends, and the value. Lists over several lines are left out."""
    found: dict[str, tuple[int, int, int, str]] = {}
    above: list[tuple[int, str]] = []
    skip = -1
    for number, line in enumerate(text.splitlines()):
        words = line.strip()
        if not words or words.startswith("#"):
            continue
        deep = len(line) - len(line.lstrip())
        if skip >= 0:
            if deep > skip or (deep == skip and words.startswith("-")):
                continue
            skip = -1
        if words.startswith("-"):
            skip = deep
            continue
        match = re.match(r"\s*([\w\"'-]+):(?:\s+|$)", line)
        if not match:
            continue
        while above and above[-1][0] >= deep:
            above.pop()
        above.append((deep, match[1]))
        # The value ends at a comment, but not at a # inside quotes
        quote, end = "", len(line)
        for spot in range(match.end(), len(line)):
            sign = line[spot]
            if quote:
                if sign == quote and line[spot - 1] != "\\":
                    quote = ""
            elif sign in "\"'":
                quote = sign
            elif sign == "#" and line[spot - 1] in " \t":
                end = spot
                break
        value = line[match.end() : end].rstrip()
        if value and not (value.startswith("&") and " " not in value):
            found["/".join(name for _, name in above)] = (number, match.end(), match.end() + len(value), value)
    return found


def carry(before: str, mine: str, new: str) -> str:
    """before is the file as it was delivered, mine what you made of it, new the one of this version."""
    if not before or not mine or "nebula:" not in mine:
        return new
    a, b, c = _values(before), _values(mine), _values(new)
    lines = new.splitlines(keepends=True)
    for path, (_, _, _, value) in b.items():
        name = path.rsplit("/", 1)[-1]
        if path not in a or path not in c or value in (a[path][3], c[path][3]) or name in ("widgets", "left", "center", "right"):
            continue
        number, start, end, _ = c[path]
        lines[number] = lines[number][:start] + value + lines[number][end:]
        log.info("Kept %s", path)
    return "".join(lines)


_LARGE = {"drives", "traffic", "wallpapers", "bin", "visualizer"}
_MEDIUM = _LARGE | {"weather", "todo", "notes", "focus"}
_SMALL = _MEDIUM | {"gpu", "windows", "media", "updates", "snip", "microphone"}


def was_sized(then: set[str], before: str) -> bool:
    """The installer leaves these parts out on smaller screens (Set-BarSize), so nobody switched them off."""
    return any(then == shown(before) - less for less in (_LARGE, _MEDIUM, _SMALL))


def after_update(old_config: str, old_original: str) -> None:
    """Called by the installer, with your config.yaml from before and the one that came with that version."""
    from nebula_apps.themes import size_text

    mine, before, new = _read(old_config), _read(old_original), _read(_config())
    if not mine or not new:
        return
    data = _saved()
    was = data.get("written")
    then = shown(mine)
    # What you took out of the lists by hand counts as switched off. The first time this is compared with the new lists.
    against = set(was) if isinstance(was, list) else shown(new)
    if not isinstance(was, list) and was_sized(then, before):
        against = then  # the bar may be on a wider screen now
        if "%d" not in _clock(mine):
            before = _with_date(before, False)
    for part in PARTS:
        if (part in then) != (part in against) and re.search(rf"(?m)^  {part}:", mine):
            data["parts"][part] = part in then
    write_json(art("choices.json"), data)
    if look.sized:
        before = size_text(before, look.size)
    new = carry(before, mine, new)
    write_text(_config(), new)
    flush()


# ------------------------------------------------ whole setups

FILES = ("theme.json", "icons.json", "windows.json", "choices.json", "keys.json")
OWN = ("my-style.css", "shortcuts.txt")


def _folder() -> str:
    return art("setups")


def setups() -> list[tuple[str, float]]:
    """Name and age, the newest first."""
    try:
        found = [(e.name[:-5], e.stat().st_mtime) for e in os.scandir(_folder()) if e.name.endswith(".json")]
    except OSError:
        return []
    return sorted(found, key=lambda item: -item[1])


def clean(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip(" .")[:40]


def save_setup(name: str, config: str = "", styles: str = "", auto: bool = False) -> str:
    """Everything you chose, in one file."""
    from nebula_apps import themes

    name = clean(name) or time.strftime("Setup %d %b")
    text = _read(config or _config())
    share = re.search(r"--opacity:\s*([\d.]+)", _read(styles or os.path.join(config_dir(), "styles.css")))
    data = {
        "nebula": 1,
        "auto": auto,
        "files": {f: read_json(art(f), {}) or ({} if f == "keys.json" else None) for f in FILES},
        "own": {f: _read(os.path.join(config_dir(), f)) for f in OWN},
        "bar": {"share": float(share[1]) if share else themes.bar_share(), "clock24": "%H" in _clock(text), "date": "%d" in _clock(text)}
        | {"metric": 'units: "metric"' in text, "music": (re.search(r'(?m)^      style: "(bars|waves|dots)"', text) or ["", "bars"])[1], "parts": sorted(p for p in shown(text) if _saved()["parts"].get(p, True))},
        "switches": {n: win.reg_get(win.OWN_KEY, n) for n in SWITCHES},
    }
    write_json(os.path.join(_folder(), name + ".json"), data)
    return name


# What else goes along to another PC. Not your notes, reminders or times: those are private or belong to one PC.
MOVE = ("routines.json", "wheel.json", "colors.json", "news.json", "cities-weather.json", "fonts.json", "money.json", "learn.json", "work.json", "prices.json", "beats.json", "recipes.json", "recipes-look.json", "ideas.json")


def pack(path: str) -> None:
    """Everything you chose, as a file for another PC, no matter whether that one has Windows or Linux."""
    name = save_setup("Moving", auto=True)
    data = read_json(os.path.join(_folder(), name + ".json"), {})
    forget_setup(name)
    data["system"] = win.SYSTEM
    data["more"] = {file: saved for file in MOVE if (saved := read_json(art(file), []) or read_json(art(file), {}))}
    write_json(path, data)


def unpack(path: str) -> bool:
    """Your old choices are kept as a setup first."""
    try:
        if os.path.getsize(path) > 5_000_000:
            return False
    except OSError:
        return False
    data = read_json(path, {})
    if data.get("nebula") != 1 or not isinstance(data.get("files"), dict) or not all(isinstance(data.get(part) or {}, dict) for part in ("own", "bar", "switches", "more")):
        return False
    save_setup("Before the file")
    for file, saved in (data.get("more") or {}).items():
        if file in MOVE and isinstance(saved, (dict, list)):
            write_json(art(file), saved)
    if data.get("system") != win.SYSTEM and isinstance(data.get("own"), dict):
        # Programs have other names there, so what opens one stays as it is on this PC
        data["own"]["shortcuts.txt"] = _mix(str(data["own"].get("shortcuts.txt") or ""), _read(os.path.join(config_dir(), "shortcuts.txt")))
    return _use(data)


_KEY_LINE = re.compile(r"^\s*([^#=\s][^=]*?)\s*=\s*(.+?)(?:\s{2,}#.*)?\s*$")


def _mix(theirs: str, mine: str) -> str:
    """The shortcuts of a PC with another system. Those that open a program or a folder there are left out, and yours for
    the same kind of thing stay."""

    def anywhere(what: str) -> bool:
        return what.startswith(("@", "nebula:", "https://", "http://"))

    kept, taken = [], set()
    for line in theirs.splitlines():
        match = _KEY_LINE.match(line)
        if match and not anywhere(match[2]):
            continue
        if match:
            taken.add(re.sub(r"\s", "", match[1]).lower())
        kept.append(line)
    for line in mine.splitlines():
        if (match := _KEY_LINE.match(line)) and not anywhere(match[2]) and re.sub(r"\s", "", match[1]).lower() not in taken:
            kept.append(line)
    return "\r\n".join(kept) + "\r\n"


def use_setup(name: str) -> bool:
    data = read_json(os.path.join(_folder(), clean(name) + ".json"), {})
    return data.get("nebula") == 1 and _use(data)


def _use(data: dict[str, Any]) -> bool:
    from nebula_apps import themes

    with _lock:
        for file, content in (data.get("files") or {}).items():
            if file in FILES and isinstance(content, dict):
                write_json(art(file), content)
        for file, words in (data.get("own") or {}).items():
            if file in OWN and isinstance(words, str) and words:
                write_text(os.path.join(config_dir(), file), words)
        for switch_name, value in (data.get("switches") or {}).items():
            if switch_name not in SWITCHES:
                continue
            if isinstance(value, (int, str)):
                win.reg_set(win.OWN_KEY, switch_name, value)
            else:
                win.reg_delete(win.OWN_KEY, switch_name)
        bar = data.get("bar") or {}
        parts = bar.get("parts")
        if isinstance(parts, list):
            chosen = _saved()
            chosen["parts"] = {part: part in parts for part in PARTS}
            write_json(art("choices.json"), chosen)
        style = str(bar.get("music", "bars"))
        _change(lambda t: _with_style(_to_metric(_with_date(_to24(t, bool(bar.get("clock24"))), bool(bar.get("date", True))), bool(bar.get("metric"))), style if style in ("bars", "waves", "dots") else "bars"))
        flush()
    look.load()
    if win.reg_get(win.OWN_KEY, "ThemeColors") == 1:
        themes.windows_colors()
    share = bar.get("share")
    return themes.apply(min(1.0, max(0.05, float(share))) if isinstance(share, (int, float)) else None)


def forget_setup(name: str) -> None:
    try:
        os.remove(os.path.join(_folder(), clean(name) + ".json"))
    except OSError:
        pass


def keep_before(version: str, config: str, styles: str) -> None:
    """A setup from before each update. Only the last three of these are kept."""
    save_setup(f"Before the update to {version}", config, styles, auto=True)
    old = [name for name, _ in setups() if read_json(os.path.join(_folder(), name + ".json"), {}).get("auto")]
    for name in old[3:]:
        forget_setup(name)
