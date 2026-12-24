"""Your shortcuts: the ones of the bar (keys.json) and your own (shortcuts.txt). Which keys, what they do, and whether they work."""

import logging
import os
import re
from dataclasses import dataclass
from typing import Any

from nebula_apps import choices, routines, wheel, win
from nebula_apps.look import art, config_dir, read_json, write_json, write_text

log = logging.getLogger("nebula")

ORDER = ("ctrl", "alt", "shift", "win")
NAMES = {
    0x08: "backspace", 0x09: "tab", 0x0D: "enter", 0x13: "pause", 0x14: "capslock", 0x1B: "esc", 0x20: "space", 0x21: "pageup", 0x22: "pagedown",
    0x23: "end", 0x24: "home", 0x25: "left", 0x26: "up", 0x27: "right", 0x28: "down", 0x2C: "printscreen", 0x2D: "insert", 0x2E: "delete",
    0x6A: "multiply", 0x6B: "add", 0x6D: "subtract", 0x6E: "decimal", 0x6F: "divide", 0x90: "numlock", 0x91: "scrolllock",
    0xBA: "semicolon", 0xBB: "equal", 0xBC: "comma", 0xBD: "minus", 0xBE: "period", 0xBF: "slash", 0xC0: "grave",
    0xDB: "bracketleft", 0xDC: "backslash", 0xDD: "bracketright", 0xDE: "quote",
}  # fmt: skip
NAMES |= {n: chr(n).lower() for n in (*range(0x30, 0x3A), *range(0x41, 0x5B))}
NAMES |= {0x60 + n: f"numpad{n}" for n in range(10)}
NAMES |= {0x70 + n: f"f{n + 1}" for n in range(24)}
SAME = {"control": "ctrl", "windows": "win", "super": "win", "meta": "win", "return": "enter", "escape": "esc", "del": "delete", "ins": "insert", "pgup": "pageup",
        "pgdn": "pagedown", "equals": "equal", "backquote": "grave", "caps": "capslock", "prtsc": "printscreen", ",": "comma", ".": "period", "-": "minus",
        "/": "slash", ";": "semicolon", "`": "grave", "[": "bracketleft", "]": "bracketright", "\\": "backslash", "'": "quote"}  # fmt: skip
SAID = {"grave": "`", "slash": "/", "comma": ",", "period": ".", "minus": "-", "equal": "=", "semicolon": ";", "quote": "'", "backslash": "\\", "bracketleft": "[",
        "bracketright": "]", "pageup": "Page Up", "pagedown": "Page Down", "capslock": "Caps Lock", "numlock": "Num Lock", "scrolllock": "Scroll Lock",
        "printscreen": "Print Screen", "multiply": "Num *", "add": "Num +", "subtract": "Num -", "decimal": "Num .", "divide": "Num /"}  # fmt: skip
# Windows keeps these for itself, or they are needed for typing and copying
NEVER = {
    "win+l": f"{win.SYSTEM} always locks the PC with these.",
    "ctrl+alt+delete": f"{win.SYSTEM} always keeps these for itself.",
    "alt+f4": "These close a window.",
    "ctrl+alt+shift+delete": f"{win.SYSTEM} always keeps these for itself.",
    "alt+tab": "These switch between windows.",
    "ctrl+c": "These copy.",
    "ctrl+v": "These paste.",
    "ctrl+x": "These cut.",
    "ctrl+z": "These undo.",
    "ctrl+a": "These select everything.",
    "ctrl+s": "These save.",
}
ALONE = {f"f{n}" for n in range(1, 25)} | {"pause", "scrolllock"}

# What the helper can do by itself
HELPER = {
    "@color": "Copy a color",
    "@plain": "Paste as plain text",
    "@center": "Center the window",
    "@left-third": "Window: left third",
    "@middle-third": "Window: middle third",
    "@right-third": "Window: right third",
    "@mini": "Mini window",
    "@spotlight": "Spotlight",
    "@see-through": "See-through window",
    "@top": "Keep window on top",
    "@save-windows": "Remember all windows",
    "@restore-windows": "Put all windows back",
    "@glow": "Glowing window borders",
    "@awake": "Keep the PC awake",
    "@alt-tab": "Our own Alt+Tab menu" if win.LINUX else "Our own Alt+Tab or the one from Windows",
    "@update": "Look for a new version",
    "wt.exe": "Terminal",
    "shell:Downloads": "Downloads folder",
}


@dataclass
class Key:
    name: str  # of the bar: part/action, of yours: the number of its line
    keys: str
    title: str
    state: str = ""  # ok, taken, twice, wrong, off, or nothing when nobody has said it yet
    what: str = ""


def tidy(keys: str) -> str:
    """One way to write it: ctrl+alt+shift+win and then the key."""
    parts = [p.strip().lower() for p in keys.split("+") if p.strip()]
    parts = [SAME.get(p, p) for p in parts]
    return "+".join([p for p in ORDER if p in parts] + [p for p in parts if p not in ORDER])


def said(keys: str) -> str:
    return "+".join(SAID.get(p, p.replace("numpad", "Num ").capitalize() if len(p) > 1 else p.upper()) for p in tidy(keys).split("+") if p)


def combo(modifiers: set[str], vk: int) -> str:
    """What was pressed, or nothing when it is not a key we know."""
    name = NAMES.get(vk, "")
    return "+".join([m for m in ORDER if m in modifiers] + [name]) if name else ""


def refused(keys: str) -> str:
    """Why these can't be a shortcut, or nothing."""
    keys = tidy(keys)
    if keys in NEVER:
        return NEVER[keys]
    *before, last = keys.split("+")
    if last in ORDER or not last:
        return "There has to be another key with it."
    if not set(before) - {"shift"} and last not in ALONE:
        return "Hold Ctrl, Alt or the Windows key with it, or you could not type anymore."
    return ""


# ------------------------------------------------ the states, written by the bar and by the helper


def _rows(name: str) -> list[list[str]]:
    try:
        with open(art(name), encoding="utf-8-sig") as file:
            return [line.rstrip("\r\n").split("|") for line in file]
    except OSError:
        return []


def stamp() -> tuple[Any, ...]:
    """Changes when there is something new to show."""
    found = []
    for path in (art("keys-bar.txt"), art("keys-own.txt"), art("keys.json"), _file()):
        try:
            found.append(os.stat(path).st_mtime_ns)
        except OSError:
            found.append(0)
    return tuple(found)


# ------------------------------------------------ the bar


def _names() -> dict[tuple[str, str], str]:
    try:
        from core.utils.nebula_keys import ACTION_NAMES

        return ACTION_NAMES
    except Exception:
        log.warning("The names of the shortcuts are missing", exc_info=True)
        return {}


def _mine() -> dict[str, str]:
    data = read_json(art("keys.json"), {})
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def _config() -> dict[str, tuple[str, str]]:
    """Of each part/action: the keys in config.yaml and what it is."""
    try:
        from yaml import safe_load

        widgets = safe_load(choices._read(choices._config()))["widgets"]
    except Exception:
        log.warning("The shortcuts of the bar could not be read", exc_info=True)
        return {}
    names, found = _names(), {}
    for name, config in widgets.items():
        kind = (str((config or {}).get("type", "")) + "..").split(".")[1]
        for one in ((config or {}).get("options") or {}).get("keybindings") or []:
            keys, action = str(one.get("keys", "")), str(one.get("action", ""))
            if keys and keys.lower() != "f24":  # that one is the Windows key
                found[f"{name}/{action}"] = (tidy(keys), names.get((kind, action)) or f"{name}: {action}".replace("_", " "))
    return found


def bar(plain: bool = False) -> list[Key]:
    """plain: the keys as they are written, not the spare ones that Linux took instead."""
    spare = {(row[1], row[2]): row[4] for row in _rows("keys-bar.txt") if len(row) == 6 and row[4]} if win.LINUX and not plain else {}
    states = {row[1]: row[3] for row in _rows("keys-bar.txt") if len(row) == 6 and row[2] != "f24"}
    mine = _mine()
    found = []
    for name, (keys, title) in _config().items():
        now = tidy(mine.get(name, keys))
        # Not told by the bar at all: another one has the same keys
        state = "off" if not now else states.get(name, "twice" if states else "")
        if instead := spare.get((name, now)):
            now, state = instead, "ok"
        found.append(Key(name, now, title, state))
    return sorted(found, key=lambda k: k.title.lower())


def set_bar(name: str, keys: str) -> None:
    """No keys switches it off."""
    mine = _mine()
    start = _config().get(name, ("", ""))[0]
    if tidy(keys) == start:
        mine.pop(name, None)
    else:
        mine[name] = tidy(keys)
    write_json(art("keys.json"), mine)


# ------------------------------------------------ your own

_LINE = re.compile(r"^\s*([^#=\s][^=]*?)\s*=\s*(.+?)(?:\s{2,}#\s*(.*?))?\s*$")


def _file() -> str:
    return os.path.join(config_dir(), "shortcuts.txt")


def _lines() -> list[str]:
    return choices._read(_file()).replace("\r\n", "\n").split("\n")


def own() -> list[Key]:
    states: dict[str, list[str]] = {}
    for row in _rows("keys-own.txt"):
        if len(row) == 2:
            states.setdefault(tidy(row[0]), []).append(row[1])
    found = []
    for number, line in enumerate(_lines()):
        if match := _LINE.match(line):
            keys = tidy(match[1])
            state = states.get(keys) or [""]
            found.append(Key(str(number), keys, match[3] or describe(match[2]), state.pop(0) if len(state) > 1 else state[0], match[2]))
    return found


def describe(what: str) -> str:
    """A name for it."""
    if what in HELPER:
        return HELPER[what]
    if what.startswith("@type "):
        return "Type: " + what[6:].strip()[:40]
    if what.startswith("nebula:"):
        inner = what[7:].strip()
        inner = inner[4:] if inner.startswith("run ") else inner[3:] if inner.startswith("do routine ") else inner
        return wheel.facts(inner)[0] or {"clock": "Clock", "shelf": "Shelf", "wheel": "The wheel", "phone": "Phone", "ruler": "Ruler", "emoji": "Emoji and signs", "draw": "Draw on the screen", "zoom": "Zoom in", "texts": "Change copied text"}.get(inner, inner)
    return wheel.facts("open " + what.strip('"'))[0] or what


def _write(lines: list[str]) -> None:
    write_text(_file(), "\r\n".join(lines))


def _made(keys: str, what: str, title: str) -> str:
    title = re.sub(r"\s+", " ", title).strip()
    return f"{tidy(keys)} = {what.strip()}   # {title or describe(what)}"


def save_own(number: str, keys: str, what: str, title: str) -> None:
    """number is the line it had, or nothing for a new one."""
    lines = _lines()
    if number and int(number) < len(lines) and _LINE.match(lines[int(number)]):
        lines[int(number)] = _made(keys, what, title)
    else:
        # After the last one that is used, so above the examples
        at = max((i + 1 for i, line in enumerate(lines) if _LINE.match(line)), default=len(lines))
        lines.insert(at, _made(keys, what, title))
    _write(lines)


def drop_own(number: str) -> None:
    lines = _lines()
    if int(number) < len(lines) and _LINE.match(lines[int(number)]):
        del lines[int(number)]
        _write(lines)


# ------------------------------------------------ all of them


def used(keys: str, but: tuple[str, str] = ("", "")) -> tuple[str, Key] | None:
    """Who has these keys already: "bar" or "own" and which one. but is the one that is being changed."""
    keys = tidy(keys)
    for kind, every in (("bar", bar()), ("own", own())):
        for one in every:
            if one.keys == keys and (kind, one.name) != but:
                return kind, one
    ours = {
        "win+v": ("Clips", "Clipboard"),
        "win+e": ("OurApps", "Files"),
        "win+i": ("OurApps", "Settings"),
        "win+r": ("OurApps", "Run"),
        "win+period": ("OurApps", "Emoji and signs"),
        "ctrl+shift+esc": ("OurApps", "Task manager"),
        "printscreen": ("PrintKey", "Screenshot"),
    }
    if keys == "win+shift+s" and (not win.LINUX or win.reg_get(win.OWN_KEY, "ShotKey", 1)):
        return "switch", Key("", keys, "Screenshot")
    if keys in ours and win.reg_get(win.OWN_KEY, ours[keys][0], int(ours[keys][0] == "OurApps" and not win.LINUX)):
        return "switch", Key("", keys, ours[keys][1])
    return None


def give(keys: str, kind: str, one: Key) -> None:
    """Puts keys on a shortcut and takes them away from the one that had them."""
    if other := used(keys, (kind, one.name)):
        if other[0] == "bar":
            set_bar(other[1].name, "")
        elif other[0] == "own":
            drop_own(other[1].name)
            if kind == "own" and one.name and int(one.name) > int(other[1].name):
                one = Key(str(int(one.name) - 1), one.keys, one.title, one.state, one.what)
    if kind == "bar":
        set_bar(one.name, keys)
    else:
        save_own(one.name, keys, one.what, one.title)


def things() -> list[tuple[str, str]]:
    """Everything a shortcut can do, as name and what to write in the file."""
    found = [(name, ("nebula:run " if key.startswith("key ") or key == "lock" else "nebula:") + key) for key, (name, _) in wheel.THINGS.items() if key != "do awake"]  # the helper does that one
    found += [("The wheel", "nebula:wheel")]
    found += [(name, what) for what, name in HELPER.items()]
    found.sort(key=lambda item: item[0].lower())
    found += [(f"Setup: {name}", f"nebula:run setup {name}") for name, _ in choices.setups()[:12]]
    found += [(f"Routine: {one['name']}", f"nebula:do routine {one['name']}") for one in routines.every()]
    return found


def reset_bar() -> None:
    write_json(art("keys.json"), {})
