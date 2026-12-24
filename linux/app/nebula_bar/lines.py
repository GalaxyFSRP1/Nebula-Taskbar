"""For desktops where no program can hold keys: lines for their own settings, to have our shortcuts there too. nebula keys niri"""

import os
import shutil
from xml.sax.saxutils import quoteattr

KINDS = ("hyprland", "hyprland-lua", "sway", "i3", "niri", "river", "labwc", "openbox", "wayfire", "sxhkd")
WHERE = {
    "hyprland": "~/.config/hypr/hyprland.conf", "hyprland-lua": "~/.config/hypr/hyprland.lua", "sway": "~/.config/sway/config", "i3": "~/.config/i3/config",
    "niri": "~/.config/niri/config.kdl, inside of binds { }", "river": "~/.config/river/init", "labwc": "~/.config/labwc/rc.xml, inside of <keyboard>",
    "openbox": "~/.config/openbox/rc.xml, inside of <keyboard>", "wayfire": "~/.config/wayfire.ini, under [command]", "sxhkd": "~/.config/sxhkd/sxhkdrc",
}  # fmt: skip


def guess() -> str:
    from nebula_bar.desk import session_name
    from nebula_bar.tiles import kind

    name = kind() or session_name()
    if name == "hyprland" and os.path.exists(os.path.expanduser("~/.config/hypr/hyprland.lua")):
        return "hyprland-lua"
    return name if name in KINDS else "sxhkd" if name == "bspwm" else ""


def lines(kind: str) -> list[str]:
    from nebula_apps import keys
    from nebula_bar.shortcuts import sym

    all_ = [(one.keys, one.title or one.what) for one in keys.own() if one.keys and not keys.refused(one.keys)]
    all_ += [(one.keys, one.title) for one in keys.bar(plain=True) if one.keys]
    all_.append(("win+shift+s", "Screenshot"))
    command, made, seen = shutil.which("nebula") or os.path.expanduser("~/.local/bin/nebula"), [], set()
    for number, (combo, title) in enumerate(all_):
        if combo in seen:
            continue
        seen.add(combo)
        *held, last = combo.split("+")
        try:
            key = sym(last)
        except KeyError:
            continue
        run = f"{command} press {combo}"

        def mods(names: dict[str, str], held: list[str] = held) -> list[str]:
            return [names[h] for h in held]

        big = {"ctrl": "CTRL", "alt": "ALT", "shift": "SHIFT", "win": "SUPER"}
        if kind == "hyprland":
            made.append(f"bind = {' '.join(mods(big))}, {key}, exec, {run}  # {title}")
        elif kind == "hyprland-lua":
            made.append(f'hl.bind("{" + ".join([*mods(big), key])}", hl.dsp.exec_cmd("{run}"))  -- {title}')
        elif kind in ("sway", "i3"):
            made.append(f"bindsym {'+'.join([*mods({'ctrl': 'Ctrl', 'alt': 'Mod1', 'shift': 'Shift', 'win': 'Mod4'}), key])} exec {run}")
        elif kind == "niri":
            made.append(f'    {"+".join([*mods({"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Super"}), key])} {{ spawn "{command}" "press" "{combo}"; }}  // {title}')
        elif kind == "river":
            made.append(f"riverctl map normal {'+'.join(mods({'ctrl': 'Control', 'alt': 'Alt', 'shift': 'Shift', 'win': 'Super'})) or 'None'} {key} spawn '{run}'")
        elif kind in ("labwc", "openbox"):
            combo_ = "-".join([*mods({"ctrl": "C", "alt": "A", "shift": "S", "win": "W"}), key])
            made.append(f'  <keybind key={quoteattr(combo_)}><action name="Execute"><command>{run}</command></action></keybind>')
        elif kind == "wayfire":
            made += [f"binding_nebula{number} = {' '.join(f'<{h}>' for h in held)} KEY_{last.upper()}", f"command_nebula{number} = {run}"]
        else:
            made += [f"# {title}", " + ".join([*held, key]).replace("win", "super"), f"    {run}"]
    return made


def main(words: list[str]) -> int:
    kind = words[0].lower() if words else guess()
    if kind not in KINDS:
        print("Say for which desktop: nebula keys " + "|".join(KINDS))
        print("On Hyprland and Sway, and on every X11 desktop, the shortcuts work without this.")
        return 1
    sign = {"niri": "//", "hyprland-lua": "--"}.get(kind, "#")
    start, end = ("  <!-- ", " -->") if kind in ("labwc", "openbox") else (sign + " ", "")
    print(f"{start}NebulaMapper Taskbar: put these in {WHERE[kind]}{end}")
    print("\n".join(lines(kind)))
    return 0
