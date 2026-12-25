"""Waybar next to us: where it is, our buttons on it, and Waybar as the only bar with our apps and popups behind it.

Only what is asked for is written into its settings, with a copy of them made first."""

import json
import logging
import os
import re
import shutil
import signal
import time
from html import escape
from typing import Any

log = logging.getLogger("nebula")
SIGNAL = 21  # Waybar asks our buttons again when it gets SIGRTMIN+21
COPY = ".before-nebula"
MARK = "NebulaMapper Taskbar"
# Which button, on which side, what a click opens, what a right click does
BUTTONS = {
    "nebula": ("left", "bar home left", "settings"),
    "nebula-media": ("right", "bar media right", "play"),
    "nebula-weather": ("right", "bar weather right", "settings bar"),
    "nebula-focus": ("right", "bar focus right", "focus"),
    "nebula-bell": ("right", "bar notifications right", "bar control_center right"),
}


def folder() -> str:
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "waybar")


_there: tuple[float, bool] = (-99.0, False)


def there() -> bool:
    """Installed. Remembered for a minute so repeated layout checks stay cheap."""
    global _there
    now = time.monotonic()
    if now - _there[0] > 60:
        _there = (now, bool(shutil.which("waybar")))
    return _there[1]


_seen: tuple[float, list[int]] = (-99.0, [])


def running(fresh: bool = False) -> list[int]:
    """The numbers of its processes. Remembered for some seconds."""
    global _seen
    now = time.monotonic()
    if fresh or now - _seen[0] > 15:
        found = []
        if there():  # no waybar binary: never scan every process every few seconds
            for name in os.listdir("/proc"):
                if name.isdigit():
                    try:
                        with open(f"/proc/{name}/comm", encoding="utf-8", errors="replace") as file:
                            said = file.read().strip()
                        if said in ("waybar", ".waybar-wrapped") and os.stat(f"/proc/{name}").st_uid == os.getuid():
                            found.append(int(name))
                    except OSError:
                        continue
        _seen = (now, found)
    return _seen[1]


def alone() -> bool:
    """Whether Waybar is the only bar."""
    from nebula_apps import win
    from nebula_bar.desk import desk

    if not desk().own_bar:
        return True
    # Without Waybar there would be no bar at all, so ours is back until Waybar is
    return win.reg_get(win.OWN_KEY, "Waybar", "both") == "alone" and there()


# ------------------------------------------------ reading its settings


def _files(*names: str) -> str:
    """The first one that Waybar itself would take."""
    home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    for place in (os.path.join(home, "waybar"), os.path.expanduser("~/waybar"), "/etc/xdg/waybar"):
        for name in names:
            if os.path.isfile(path := os.path.join(place, name)):
                return path
    return ""


def config() -> str:
    return _files("config.jsonc", "config")


def hidden(text: str) -> str:
    """The same text with comments and what is inside of quotes as spaces, so that brackets can be counted."""
    out, at = list(text), 0
    for match in re.finditer(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', text, re.S):
        start, end = match.span()
        if text[start] == '"':
            start, end = start + 1, end - 1
        for at in range(start, end):
            if out[at] != "\n":
                out[at] = " "
    return "".join(out)


def parse(text: str) -> Any:
    """JSON with comments and commas at the end."""
    plain = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda m: m[1] or " ", text, flags=re.S)
    return json.loads(re.sub(r'("(?:\\.|[^"\\])*")|,(?=\s*[\]}])', lambda m: m[1] or "", plain, flags=re.S))


def _facts() -> dict[str, Any]:
    try:
        with open(config(), encoding="utf-8") as file:
            found = parse(file.read())
        return found if isinstance(found, dict) else next((f for f in found if isinstance(f, dict)), {})
    except (OSError, ValueError, TypeError):
        return {}


_placed: tuple[Any, tuple[bool, int]] = (None, (True, 34))


def place() -> tuple[bool, int]:
    """Whether it is at the top, and how high it is."""
    global _placed
    try:
        stamp: Any = (config(), os.stat(config()).st_mtime_ns)
    except OSError:
        stamp = ""
    if stamp != _placed[0]:
        facts = _facts()
        high = facts.get("height")
        margins = [facts.get(n) for n in ("margin-top", "margin-bottom")]
        tall = (high if isinstance(high, int) and high > 0 else 34) + sum(m for m in margins if isinstance(m, int))
        _placed = (stamp, (facts.get("position", "top") != "bottom", tall))
    return _placed[1]


def below(screen: str) -> int:
    """How much of the bottom of a screen it takes, as good as that can be known from its settings."""
    if not running():
        return 0
    top, tall = place()
    if top:
        return 0
    out = _facts().get("output")
    if isinstance(out, str) and out not in (screen, "*") or isinstance(out, list) and screen not in out and "*" not in out:
        return 0
    return tall


# ------------------------------------------------ what our buttons say


def _state() -> str:
    path = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/nebula-{os.getuid()}", "nebula-taskbar")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def _short(text: str, most: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= most else text[: most - 1].rstrip() + "\u2026"


SKY = {"sunny": "\u2600", "clear": "\u263e", "cloud": "\u2601", "fog": "\u2601", "rain": "\u2602", "drizzle": "\u2602", "snow": "\u2744", "thunder": "\u26a1"}


def _say(text: str, tip: str, kind: str) -> dict[str, str]:
    # Waybar reads both as Pango text, where < and & mean something
    return {"text": escape(text, False), "tooltip": escape(tip, False), "class": kind}


def _now() -> dict[str, dict[str, str]]:
    from nebula_bar.focus import focus
    from nebula_bar.notices import notices
    from nebula_bar.players import players
    from nebula_bar.weather import weather

    made = {"nebula": _say("\u2726", "NebulaMapper\nClick: the star menu\nRight click: settings", "nebula")}
    song = players().now
    if song.get("title"):
        name = " - ".join(p for p in (str(song.get("artist") or ""), str(song["title"])) if p)
        made["nebula-media"] = _say(("\u266a " if song.get("playing") else "\u2016 ") + _short(name, 34), name + "\nRight click: play or pause", "playing" if song.get("playing") else "paused")
    air = weather()
    if now := air.now():
        kind = air.kind()
        sign = next((s for n, s in SKY.items() if n in kind.lower()), "\u2601")
        made["nebula-weather"] = _say(f"{sign} {now.get('temperature_2m', 0):.0f}\u00b0", air.place, kind)
    clock = focus()
    if clock.started:
        made["nebula-focus"] = _say(f"\u25f7 {clock.left // 60}:{clock.left % 60:02d}", "Work" if clock.kind == "work" else "Break", clock.kind if clock.running else "paused")
    if new := getattr(notices(), "new", 0):
        made["nebula-bell"] = _say(f"\u25cf {new}", f"{new} new message" + ("s" if new != 1 else ""), "new")
    return made


_old: dict[str, dict[str, str]] = {}


def tell() -> None:
    """Every two seconds. Only something new is written, and only then Waybar is asked to look."""
    global _old
    if not in_use() or not running():
        return
    now = _now()
    if now == _old:
        return
    place_ = _state()
    for name in BUTTONS:
        if now.get(name) != _old.get(name) or not _old:
            path = os.path.join(place_, name + ".json")
            with open(path + ".new", "w", encoding="utf-8") as file:
                file.write(json.dumps(now.get(name) or {"text": ""}, ensure_ascii=False) + "\n")
            os.replace(path + ".new", path)
    _old = now
    for pid in running():
        try:
            if time.time() - os.stat(f"/proc/{pid}").st_ctime > 4:  # before that it may not listen for it yet, and would end
                os.kill(pid, signal.SIGRTMIN + SIGNAL)
        except OSError:
            continue


def quiet() -> None:
    """When we end: buttons without anything behind them go away."""
    if in_use():
        for name in BUTTONS:
            path = os.path.join(_state(), name + ".json")
            if os.path.exists(path):
                with open(path, "w", encoding="utf-8") as file:
                    file.write('{"text": ""}\n')
        for pid in running():
            os.kill(pid, signal.SIGRTMIN + SIGNAL)


# ------------------------------------------------ our buttons on it


def in_use() -> bool:
    return os.path.isfile(os.path.join(folder(), "nebula.jsonc"))


def _modules() -> dict[str, Any]:
    nebula = shutil.which("nebula") or os.path.expanduser("~/.local/bin/nebula")
    nebula = "'" + nebula.replace("'", "'\\''") + "'"
    made = {}
    for name, (_side, left, right) in BUTTONS.items():
        made["custom/" + name] = {
            "exec": f'cat "${{XDG_RUNTIME_DIR:-/tmp/nebula-$(id -u)}}/nebula-taskbar/{name}.json" 2>/dev/null',
            "return-type": "json",
            "interval": 30,
            "signal": SIGNAL,
            "on-click": f"{nebula} {left}",
            "on-click-right": f"{nebula} {right}",
        }
    return made


def _style() -> str:
    from nebula_apps.look import look

    a, b, c = look.colors
    return (
        f"/* {MARK}: the look of our buttons. Written again when you add them again. */\n"
        "#custom-nebula, #custom-nebula-media, #custom-nebula-weather, #custom-nebula-focus, #custom-nebula-bell { padding: 0 10px; margin: 0 2px; }\n"
        f"#custom-nebula {{ color: {a}; font-size: 130%; }}\n#custom-nebula:hover {{ color: {c}; }}\n#custom-nebula-focus.work, #custom-nebula-bell {{ color: {c}; }}\n"
        f"#custom-nebula-media.playing {{ color: {b}; }}\n#custom-nebula-media.paused, #custom-nebula-focus.paused {{ opacity: 0.6; }}\n"
    )


def _inside(text: str) -> int:
    """Right after the { of the first bar."""
    return hidden(text).index("{") + 1


def _list(text: str, name: str) -> int:
    """Right after the [ of a list that belongs to the first bar itself, or -1."""
    plain, deep, start = hidden(text), 0, _inside(text)
    for match in re.finditer(r'[{}\[\]]|"', plain[start:]):
        at = start + match.start()
        sign = match[0]
        if sign in "{[":
            deep += 1
        elif sign in "}]":
            deep -= 1
            if deep < 0:
                return -1
        elif deep == 0 and (found := re.compile(rf'"{re.escape(name)}"\s*:\s*\[').match(text, at)):
            return found.end()
    return -1


def _with(text: str) -> str:
    """The settings with our buttons in them. Everything else, comments too, stays as it is."""
    for side in ("left", "right"):
        names = [f'"custom/{n}"' for n, b in BUTTONS.items() if b[0] == side and f'"custom/{n}"' not in text]
        if not names:
            continue
        at = _list(text, "modules-" + side)
        if at >= 0:
            empty = hidden(text)[at:].lstrip().startswith("]")
            text = text[:at] + ", ".join(names) + ("" if empty else ", ") + text[at:]
        else:
            at = _inside(text)
            text = text[:at] + f'\n    "modules-{side}": [{", ".join(names)}],' + text[at:]
    ours = json.dumps(os.path.join(folder(), "nebula.jsonc"))
    if ours not in text:
        at = _list(text, "include")
        if at >= 0:
            empty = hidden(text)[at:].lstrip().startswith("]")
            text = text[:at] + ours + ("" if empty else ", ") + text[at:]
        elif one := re.search(r'"include"\s*:\s*("(?:\\.|[^"\\])*")', text):
            text = text[: one.start(1)] + f"[{ours}, {one[1]}]" + text[one.end(1) :]
        else:
            at = _inside(text)
            text = text[:at] + f'\n    "include": [{ours}],' + text[at:]
    return text


def _without(text: str) -> str:
    ours = re.escape(json.dumps(os.path.join(folder(), "nebula.jsonc")))
    names = "|".join(re.escape(f'"custom/{n}"') for n in BUTTONS)
    text = re.sub(rf'\n    "include": \[{ours}\],', "", text)
    return re.sub(rf"(?:{ours}|{names})\s*,\s*|\s*,\s*(?:{ours}|{names})(?=\s*\])|(?:{ours}|{names})", "", text)


def _write(path: str, text: str) -> None:
    """Through links, for those who keep their settings somewhere else."""
    path = os.path.realpath(path)
    with open(path + ".new", "w", encoding="utf-8") as file:
        file.write(text)
    shutil.copymode(path, path + ".new") if os.path.exists(path) else None
    os.replace(path + ".new", path)


def _reload() -> None:
    for pid in running(True):
        try:
            os.kill(pid, signal.SIGUSR2)
        except OSError:
            continue


def _mine(*names: str) -> str:
    """Your own file. When Waybar uses the one of the system, you get a copy of that first."""
    path = _files(*names)
    if path.startswith("/etc/") or not path:
        mine = os.path.join(folder(), os.path.basename(path or names[0]))
        os.makedirs(folder(), exist_ok=True)
        if path:
            shutil.copyfile(path, mine)
        return mine if path else ""
    return path


def add() -> str:
    """Puts our buttons on it. Gives back what to say."""
    global _old
    path = _mine("config.jsonc", "config")
    if not path:
        # A fresh Waybar has no settings of its own yet. Make a small one so that the buttons have a bar to sit on.
        os.makedirs(folder(), exist_ok=True)
        path = os.path.join(folder(), "config.jsonc")
        with open(path, "w", encoding="utf-8") as file:
            file.write(json.dumps({"layer": "top", "position": "top", "height": 34, "modules-left": [], "modules-right": []}, indent=4) + "\n")
    with open(path, encoding="utf-8") as file:
        old = file.read()
    try:
        new = _with(old)
        found = parse(new)
        first = found if isinstance(found, dict) else next(f for f in found if isinstance(f, dict))
        if not all("custom/" + n in first.get("modules-" + b[0], []) for n, b in BUTTONS.items()):
            raise ValueError("a button is missing")
    except (ValueError, StopIteration, TypeError) as error:
        log.warning("Waybar's settings can't be changed: %s", error)
        return f"The settings of Waybar could not be read, so nothing was changed: {path}"
    if not os.access(os.path.realpath(path), os.W_OK):
        return "The settings of Waybar are locked, like on NixOS. Add this to them yourself: nebula waybar show"
    if not os.path.exists(path + COPY):
        shutil.copyfile(path, path + COPY)
    _write(os.path.join(folder(), "nebula.jsonc"), f"// {MARK}: our buttons. \"nebula waybar remove\" takes them away.\n" + json.dumps(_modules(), indent=4, ensure_ascii=False) + "\n")
    _write(path, new)
    look = _mine("style.css")
    if look and os.access(os.path.realpath(look), os.W_OK):
        _write(os.path.join(folder(), "nebula.css"), _style())
        with open(look, encoding="utf-8") as file:
            text = file.read()
        if "nebula.css" not in text:
            if not os.path.exists(look + COPY):
                shutil.copyfile(look, look + COPY)
            _write(look, '@import "nebula.css";\n' + text)
    _old = {}
    _reload()
    return "Our buttons are on Waybar. Your old settings are next to the new ones, as " + os.path.basename(path) + COPY


def remove() -> str:
    path, look = config(), _files("style.css")
    for file_, clean in ((path, _without), (look, lambda t: re.sub(r'@import "nebula\.css";\n?', "", t))):
        if file_ and not file_.startswith("/etc/") and os.access(os.path.realpath(file_), os.W_OK):
            with open(file_, encoding="utf-8") as file:
                old = file.read()
            new = clean(old)
            if new != old:
                _write(file_, new)
    for name in ("nebula.jsonc", "nebula.css"):
        try:
            os.unlink(os.path.join(folder(), name))
        except OSError:
            pass
    _reload()
    return "Our buttons are off Waybar again."


def show() -> str:
    """For settings that a program can't write, or for those who like to do it themselves."""
    left = ", ".join(f'"custom/{n}"' for n, b in BUTTONS.items() if b[0] == "left")
    right = ", ".join(f'"custom/{n}"' for n, b in BUTTONS.items() if b[0] == "right")
    return f"// modules-left:  {left}\n// modules-right: {right}\n" + json.dumps(_modules(), indent=4, ensure_ascii=False)
