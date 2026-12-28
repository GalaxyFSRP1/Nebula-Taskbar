"""The theme maker's engine: turns the blue-to-crimson originals in nebula/base into any three colors, and sets how
see-through everything is. Nothing in base is ever changed, so every theme starts from the same originals."""

import colorsys
import logging
import os
import re
import threading
from typing import Any

from PIL import Image, ImageDraw

from nebula_apps import win
from nebula_apps.look import DEFAULT, art, config_dir, look, read_json, write_json, write_text

log = logging.getLogger("nebula")

THEMES = (
    ("Nebula", "#2eb4ff", "#8a5ae0", "#ff2a55"),
    ("Aurora", "#2ee6a8", "#2ea8e0", "#8a5ae0"),
    ("Sunset", "#ffb02e", "#ff5a4a", "#c02ee0"),
    ("Ocean", "#2ee0ff", "#2e8bff", "#4a4aff"),
    ("Toxic", "#a8ff2e", "#2ee07a", "#12b8a0"),
    ("Sakura", "#ff8ac8", "#c87aff", "#7a8cff"),
    ("Ember", "#ffcf4a", "#ff7a2e", "#e02a2a"),
    ("Violet", "#b08aff", "#8a5ae0", "#e05ac8"),
    ("Saber", "#ff2a3c", "#a030d0", "#2e8bff"),
    ("Mint", "#7affd4", "#4ac8ff", "#6a8aff"),
    ("Candy", "#ff6ad5", "#ff9a6a", "#ffd84a"),
    ("Ice", "#c8f0ff", "#7ab8ff", "#9a8aff"),
    ("Neon", "#00f0ff", "#ff2ee0", "#ffe62e"),
    ("Dawn", "#ffb8a8", "#ff7ab0", "#8a6aff"),
    ("Forest", "#b8e04a", "#3cc26a", "#1a9a8a"),
    ("Gold", "#ffe08a", "#ffb52e", "#e07a1a"),
    ("Midnight", "#6a8aff", "#4a5ae0", "#7a3ad0"),
    ("Rose", "#ff9ab0", "#ff5a80", "#c03ac0"),
    ("Lava", "#ff5a2a", "#ff2a4a", "#8a1ad0"),
    ("Arctic", "#9affea", "#5ad0ff", "#5a8aff"),
    ("Cosmos", "#ff8a5a", "#c04aff", "#3a6aff"),
    ("Lagoon", "#5affc0", "#1ab8c8", "#2a6ae0"),
    ("Peach", "#ffd0a0", "#ff9a8a", "#ff6aa8"),
    ("Grape", "#d07aff", "#8a3ae0", "#4a3ad8"),
    ("Lemon", "#fff06a", "#b8e83a", "#3ac88a"),
    ("Steel", "#a8c0d8", "#6a8ab0", "#4a6a9a"),
    ("Orchid", "#ffa8f0", "#b85aff", "#3ad0ff"),
    ("Volcano", "#ffd84a", "#ff5a2a", "#a81a4a"),
    ("Reef", "#ff8a7a", "#2ed8c8", "#2a7ae0"),
    ("Matcha", "#d8f0a0", "#8ac86a", "#4a9a7a"),
    ("Royal", "#ffd06a", "#7a5aff", "#2a3ad8"),
    ("Cherry", "#ffb0c0", "#ff3a6a", "#8a1a5a"),
    ("Treasure", "#ffe08a", "#e0a030", "#8a5a1a"),
    ("Dollar", "#c8f0a8", "#3ac06a", "#0f7a5a"),
    ("Galaxy", "#7ad8ff", "#a05aff", "#ff4ac8"),
    ("Twilight", "#8ab0ff", "#4a60d8", "#2a2a8a"),
    ("Coral", "#ff9a6a", "#ff5a8a", "#8a5ae0"),
    ("Ultraviolet", "#b45cff", "#6a3cff", "#ff2e9a"),
    ("Solar", "#fff06a", "#ff9a2e", "#ff3a2e"),
    ("Aqua", "#3affd8", "#2eb4ff", "#6a5cff"),
    ("Magenta", "#ff5ad8", "#c04aff", "#4a5cff"),
    ("Copper", "#ffb87a", "#e0703a", "#a82a4a"),
    ("Emerald", "#5affa8", "#1ac88a", "#1a7ac8"),
    ("Blueberry", "#8ac8ff", "#5a7aff", "#3a3ad0"),
    ("Flare", "#ffd24a", "#ff6a3a", "#ff2e6a"),
    ("Haze", "#c8b8ff", "#8a9aff", "#ff8ad0"),
    ("Prism", "#ff4fa3", "#7a5cff", "#2ed8ff"),
    ("Frost", "#d8f4ff", "#6ab8ff", "#8a7aff"),
    ("Jade", "#9affc8", "#2ac89a", "#1a8a8a"),
    ("Sorbet", "#ffd0b0", "#ff8a9a", "#b06aff"),
    ("Mirage", "#ffb86a", "#ff6a8a", "#5a3ad0"),
    ("Sunburst", "#fff29a", "#ff9a3a", "#ff3a5a"),
    ("Deep Sea", "#2ad8e8", "#1a6ad8", "#2a2a8a"),
    ("Lilac", "#e0c8ff", "#a87aff", "#ff8ae0"),
    ("Wisteria", "#c8a2ff", "#8e6ae8", "#ff7ab8"),
    ("Sandstone", "#ffe0b8", "#d8a070", "#a05a4a"),
    ("Deep Forest", "#7ae0a8", "#2a9a7a", "#1a5a6a"),
    ("Electric", "#4affff", "#7a5cff", "#ff4ac8"),
    ("Autumn", "#ffc46a", "#e0703a", "#8a3a2a"),
    ("Moonlight", "#d8e4ff", "#8aa0e0", "#5a50a8"),
    ("Starfall", "#7ab8ff", "#b07aff", "#ff5a9a"),
    ("Aurora Ice", "#9affd8", "#5ad0ff", "#7a6aff"),
    ("Ember Sky", "#ffd27a", "#ff7a4a", "#b03ad0"),
    ("Cyber Lime", "#c8ff4a", "#3affb0", "#2a8aff"),
    ("Velvet", "#ff8ad8", "#a05aff", "#4a3ad8"),
    ("Horizon", "#ffb86a", "#ff6a8a", "#6a5aff"),
    ("Citrus", "#ffe45a", "#ff9a3a", "#3ac86a"),
    ("Neon Reef", "#3affd8", "#ff4fa3", "#6a5cff"),
    ("Blue Hour", "#8ab8ff", "#5a6ae0", "#2a2a7a"),
    ("Rose Quartz", "#ffd0e0", "#ff7ab0", "#9a5ad8"),
    ("Solar Flare", "#fff29a", "#ff8a2e", "#ff3a6a"),
    ("Deep Space", "#3a5cff", "#8a3ae0", "#ff3a9a"),
    ("Paper Lantern", "#ffcf6a", "#ff7a4a", "#b03a8a"),
    ("Sea Glass", "#9affd0", "#4ad8e0", "#4a7aff"),
    ("Purple Rain", "#c88aff", "#7a5cff", "#ff5ab0"),
    ("Mango", "#ffe05a", "#ff9a2e", "#ff4a6a"),
    ("Midnight Mint", "#7affd8", "#2aa8c8", "#2a3a8a"),
    ("Cinder", "#ffb07a", "#ff4a4a", "#5a1a3a"),
    ("Lavender Haze", "#e0b8ff", "#a47aff", "#6a5ae0"),
    ("Frostbite", "#c8f0ff", "#62c8ff", "#3a6ae0"),
    ("Sunset Strip", "#ffcf5a", "#ff7a5a", "#c83a9a"),
    ("Neon Lime", "#d8ff4a", "#5aff8a", "#1ec8c8"),
    ("Obsidian Gold", "#ffd77a", "#c88a3a", "#4a2a6a"),
    ("Rosewood", "#ffb8c8", "#d85a7a", "#6a2a5a"),
    ("Tidal Glass", "#43d6c9", "#2f7bff", "#1e3a8a"),
    ("Copper Sky", "#ff9e64", "#4aa8ff", "#8f4bd8"),
    ("Candy Pop", "#ff7ac8", "#ffd166", "#7c6cff"),
    ("Forest Night", "#7bd88f", "#2a9d8f", "#274690"),
    ("Golden Hour", "#ffd166", "#ff7b54", "#d7263d"),
    ("Blueberry Milk", "#b8c8ff", "#7aa2ff", "#ff9ecb"),
)
# How big the bar is. The files are made for the second one.
SIZES = (("Small", 0.89), ("Normal", 1.0), ("Big", 1.13), ("Huge", 1.27))
# The numbers in config.yaml that belong to it, as they are for the normal size
_SIZED = tuple(
    (re.compile(pattern), number)
    for pattern, number in (
        (r'(?m)(^    dimensions:[ \t]*\r?\n\s+width: [^\r\n]*\r?\n\s+height: )(\d+)', 58),
        (r'(yasb\.taskbar\.TaskbarWidget"\r?\n\s+options:\r?\n\s+icon_size: )(\d+)', 27),
        (r'(yasb\.systray\.SystrayWidget"\r?\n\s+options:\r?\n\s+class_name: "systray"\r?\n\s+icon_size: )(\d+)', 18),
        (r"(progress_bar: &ring \{ enabled: true, size: )(\d+)", 22),
        (r'(yasb\.audio_visualizer\.AudioVisualizerWidget"\r?\n\s+options:\r?\n\s+style: [^\r\n]*\r?\n\s+height: )(\d+)', 20),
        (r'(calendar:[ \t]*\r?\n\s+direction: [^\r\n]*\r?\n\s+offset_top: \d+\r?\n\s+offset_left: )(\d+)', 48),
        (r'(control_center\.ControlCenterWidget"(?:\r?\n[ \t]+[^\r\n]*){1,8}?\r?\n\s+offset_left: )(\d+)', 8),
    )
)
_one = threading.Lock()
_PIXELS = re.compile(r"\b(\d+(?:\.\d+)?)px\b")
_BAR = re.compile(r"(--opacity:\s*)([\d.]+)(?=\s*;)")
_COLOR = re.compile(r"#([0-9a-fA-F]{6})\b|(rgba?\(\s*)(\d+)(\s*,\s*)(\d+)(\s*,\s*)(\d+)")


def _hls(color: str) -> tuple[float, float, float]:
    r, g, b = (int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(r, g, b)


def _between(a: float, b: float, t: float) -> float:
    """From one hue to the other, the short way around the circle."""
    way = (b - a + 0.5) % 1 - 0.5
    return (a + way * t) % 1


def _table(colors: tuple[str, ...]) -> list[tuple[float, float]]:
    """For each of 256 hues of the original: the new hue, and how strong its color may be."""
    old = [_hls(c)[0] for c in DEFAULT]
    new = [_hls(c) for c in colors]
    table = []
    for step in range(256):
        hue = step / 256
        # Where this hue sits on the way from blue over violet to crimson
        along = (hue - old[0]) % 1
        first, whole = (old[1] - old[0]) % 1, (old[2] - old[0]) % 1
        if along <= first:
            a, b, t = new[0], new[1], along / first
        elif along <= whole:
            a, b, t = new[1], new[2], (along - first) / (whole - first)
        elif along - whole < (1 - whole) / 2:
            a, b, t = new[2], new[2], 0.0
        else:
            a, b, t = new[0], new[0], 0.0
        table.append((_between(a[0], b[0], t), min(1.0, a[2] + (b[2] - a[2]) * t)))
    return table


def _recolor(rgb: tuple[int, int, int], table: list[tuple[float, float]]) -> tuple[int, int, int]:
    hue, light, sat = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    if sat < 0.12 or light > 0.95:
        return rgb
    new, most = table[round(hue * 256) % 256]
    r, g, b = colorsys.hls_to_rgb(new, light, sat * most)
    return round(r * 255), round(g * 255), round(b * 255)


def _style(text: str, table: list[tuple[float, float]] | None) -> str:
    if table is None:
        return text

    def change(found: re.Match[str]) -> str:
        if found[1]:
            if found[1].lower() == "ffc861":  # yellow warnings stay yellow
                return found[0]
            return "#{:02x}{:02x}{:02x}".format(*_recolor(tuple(int(found[1][i : i + 2], 16) for i in (0, 2, 4)), table))
        r, g, b = _recolor((int(found[3]), int(found[5]), int(found[7])), table)
        return f"{found[2]}{r}{found[4]}{g}{found[6]}{b}"

    return _COLOR.sub(change, text)


def _picture(source: str, target: str, table: list[tuple[float, float]] | None, share: float | None) -> None:
    with Image.open(source) as opened:
        image = opened.convert("RGBA")
    alpha = image.getchannel("A")
    if table is not None:
        hue, sat, value = image.convert("RGB").convert("HSV").split()
        most = hue.point([round(255 * strong) for _, strong in table])
        from PIL import ImageChops

        image = Image.merge("HSV", (hue.point([round(new * 255) for new, _ in table]), ImageChops.multiply(sat, most), value)).convert("RGB")
    if share is not None:
        # The originals are 90% solid. The thin line around the edge keeps its strength.
        faded = alpha.point([min(255, round(a * share / 0.9)) for a in range(256)])
        ring = Image.new("L", image.size, 0)
        ImageDraw.Draw(ring).rounded_rectangle((0, 0, image.width - 1, image.height - 1), 16, outline=205, width=2)
        from PIL import ImageChops

        alpha = ImageChops.lighter(faded, ImageChops.multiply(ring, alpha.point([255 if a > 100 else a for a in range(256)])))
    image.putalpha(alpha)
    image.save(target + ".new", "PNG", compress_level=3)
    os.replace(target + ".new", target)


def scale_bar(text: str, size: float) -> str:
    """Every size in the part of the style file that is about the bar. The popups stay as they are."""
    if size == 1:
        return text
    start, end = text.find("THE BAR ="), text.find("= POPUPS =")
    if not 0 <= start < end:
        return text

    def change(found: re.Match[str]) -> str:
        pixels = float(found[1])
        return found[0] if pixels <= 1 else f"{max(1, round(pixels * size))}px"

    return text[:start] + _PIXELS.sub(change, text[start:end]) + text[end:]


def size_text(text: str, size: float) -> str:
    for pattern, number in _SIZED:
        text = pattern.sub(lambda m, number=number: f"{m[1]}{round(number * size)}", text, count=1)
    return text


def _size_config(size: float) -> None:
    path = os.path.join(config_dir(), "config.yaml")
    with open(path, encoding="utf-8-sig", newline="") as file:
        old = file.read()
    text = size_text(old, size)
    if text != old:
        write_text(path, text)


def from_picture(path: str) -> tuple[str, str, str] | None:
    """Three colors that go with a picture: its strongest ones, in the order of the rainbow, bright enough for the bar."""
    from PyQt6.QtCore import QSize, Qt
    from PyQt6.QtGui import QImageReader

    reader = QImageReader(path)
    reader.setDecideFormatFromContent(True)
    if reader.size().isValid():
        reader.setScaledSize(QSize(192, 108))
    image = reader.read()
    if image.isNull():
        return None
    small = image.scaled(96, 54, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    votes: dict[int, float] = {}
    for y in range(54):
        for x in range(96):
            dot = small.pixel(x, y)
            hue, light, sat = colorsys.rgb_to_hls((dot >> 16 & 255) / 255, (dot >> 8 & 255) / 255, (dot & 255) / 255)
            strength = sat * (1 - abs(2 * light - 1))
            if strength > 0.06:
                votes[round(hue * 36) % 36] = votes.get(round(hue * 36) % 36, 0) + strength
    picked: list[int] = []
    for hue in sorted(votes, key=lambda h: -votes[h]):
        if all(min((hue - other) % 36, (other - hue) % 36) >= 3 for other in picked):
            picked.append(hue)
        if len(picked) == 3:
            break
    if not picked:
        return None  # black and white
    while len(picked) < 3:
        picked.append((picked[-1] + 4) % 36)
    # Start after the widest gap, so that the three run into each other smoothly
    picked.sort()
    gaps = [((picked[i] - picked[i - 1]) % 36, i) for i in range(3)]
    first = max(gaps)[1]
    picked = picked[first:] + picked[:first]
    return tuple("#{:02x}{:02x}{:02x}".format(*(round(c * 255) for c in colorsys.hls_to_rgb(h / 36, 0.60, 0.92))) for h in picked)  # type: ignore[return-value]


GREY = ("#d3ddf0", "#93a3c4", "#6a7a9e")  # for a wallpaper without colors


def use(colors: tuple[str, str, str], over: Any, after: Any = None, system: bool = False) -> None:
    """Puts a theme on everything at once: the bar, its popups and our open windows. With system also on the menus and
    title bars of the desktop, unless you switched that off."""
    from PyQt6.QtWidgets import QApplication

    from nebula_apps import hub
    from nebula_apps.look import NebulaWindow, toast
    from nebula_apps.settings import Later

    look.colors = colors
    look.save()

    def finished(good: bool) -> None:
        for window in QApplication.topLevelWidgets():
            if isinstance(window, NebulaWindow):
                window.restyle()
        if isinstance(over, NebulaWindow):
            toast(over, "Your theme is on" if good else f"The theme files are missing. Run {win.UPDATER} again.")
        hub.fresh.emit()
        if after:
            after()

    def work() -> bool:
        if system and win.reg_get(win.OWN_KEY, "ThemeColors") != 2 or win.reg_get(win.OWN_KEY, "ThemeColors") == 1:
            try:
                windows_colors()
            except Exception:
                log.warning("The desktop did not take the colors", exc_info=True)
        return apply()

    Later(over, work, finished)


def surprise() -> tuple[str, str, str]:
    """Three colors that nobody picked."""
    import random

    hue, step = random.random(), random.choice((-1, 1)) * random.uniform(0.09, 0.2)
    return tuple("#{:02x}{:02x}{:02x}".format(*(round(c * 255) for c in colorsys.hls_to_rgb((hue + step * i) % 1, 0.60, 0.92))) for i in range(3))  # type: ignore[return-value]


def bar_share() -> float:
    try:
        with open(os.path.join(config_dir(), "styles.css"), encoding="utf-8-sig") as file:
            found = _BAR.search(file.read())
        return float(found[2]) if found else 0.25
    except (OSError, ValueError):
        return 0.25


def set_bar_share(value: float) -> None:
    path = os.path.join(config_dir(), "styles.css")
    with open(path, encoding="utf-8-sig", newline="") as file:
        text = file.read()
    write_text(path, _BAR.sub(lambda m: f"{m[1]}{value:.2f}", text, count=1))


def apply(bar: float | None = None) -> bool:
    """Puts the colors and transparency in look on the bar and all its popups. The bar picks them up by itself."""
    with _one:  # two changes in a row must not write the same files at once
        return _apply(bar)


def _apply(bar: float | None) -> bool:
    base = art("base")
    if not os.path.isdir(base):
        return False
    share = bar_share() if bar is None else bar
    table = None if tuple(c.lower() for c in look.colors) == DEFAULT else _table(look.colors)
    for name in sorted(os.listdir(base)):
        if name.endswith(".png"):
            _picture(os.path.join(base, name), art(name), table, look.popups if name.startswith("panel-") else None)
            if name.startswith("panel-"):
                _picture(os.path.join(base, name), art("back-" + name), table, None)  # for our own windows
    icons = read_json(art("icons.json"), {})
    colors = ["#1ea0ff", "#8a54e8", "#ff2e5c"] if table is None else list(look.colors)
    if icons.get("colors") != colors:
        icons["colors"] = colors
        write_json(art("icons.json"), icons)
    # The style file goes last: saving it is what makes the bar load everything again
    with open(os.path.join(base, "styles.css"), encoding="utf-8-sig") as file:
        text = scale_bar(_style(file.read(), table), look.size)
    write_text(os.path.join(config_dir(), "styles.css"), _BAR.sub(lambda m: f"{m[1]}{share:.2f}", text, count=1))
    if look.sized:
        _size_config(look.size)
    try:
        _programs(table)
    except Exception:
        log.warning("Terminal, VS Code, OBS and Discord kept their colors", exc_info=True)
    return True


def _in_part(text: str, table: list[tuple[float, float]] | None, last: float) -> str:
    """Like the bar, but only blue to violet, or to crimson. Red, green and yellow mean something in a terminal."""
    if table is None:
        return text

    def change(found: re.Match[str]) -> str:
        rgb = tuple(int(found[1][i : i + 2], 16) for i in (0, 2, 4))
        hue, _, sat = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
        if sat < 0.12 or not 0.52 <= hue <= last:
            return found[0]
        return "#{:02X}{:02X}{:02X}".format(*_recolor(rgb, table)) + (found[2] or "")  # type: ignore[arg-type]

    return re.sub(r"#([0-9a-fA-F]{6})([0-9a-fA-F]{2})?\b", change, text)


def _programs(table: list[tuple[float, float]] | None) -> None:
    """Our themes in Terminal, VS Code, OBS and Discord. Only where the installer has put them already."""
    if win.LINUX:
        return
    import glob
    import zipfile

    home, roaming = os.environ.get("LOCALAPPDATA", ""), os.environ.get("APPDATA", "")
    ours = os.path.join(home, "VioletTaskbar", "app", "files", "apps")

    def first(name: str) -> str:
        with open(os.path.join(ours, name), encoding="utf-8-sig") as file:
            return file.read()

    jobs = [
        (os.path.join(home, "Microsoft", "Windows Terminal", "Fragments", "NebulaMapper", "nebula.json"), "windows-terminal.json", 0.80),
        (os.path.join(roaming, "obs-studio", "themes", "NebulaMapper.ovt"), "NebulaMapper.ovt", 0.99),
        *((os.path.join(roaming, name, "themes", "NebulaMapper.theme.css"), "NebulaMapper.theme.css", 0.99) for name in ("Vencord", "vesktop")),
    ]
    for target, name, last in jobs:
        if os.path.isfile(target) and os.path.isfile(os.path.join(ours, name)):
            text = first(name)
            text = _style(text, table) if name.endswith(".css") else _in_part(text, table, last)
            with open(target, encoding="utf-8-sig") as file:
                if file.read() == text:
                    continue
            write_text(target, text)
    inside = "extension/themes/nebulamapper-color-theme.json"
    for target in glob.glob(os.path.join(os.path.expanduser("~"), ".vscode", "extensions", "*nebulamapper*", "themes", "nebulamapper-color-theme.json")):
        with zipfile.ZipFile(os.path.join(ours, "nebulamapper-theme.vsix")) as box:
            write_text(target, _in_part(box.read(inside).decode("utf-8-sig"), table, 0.99))


def windows_colors(on: bool = True) -> None:
    """Uses the theme for Windows' own accent and title bars too. Off brings back the violet they had before that.
    Uninstalling still brings your first colors back."""
    colors = look.colors if on else DEFAULT

    def number(rgb: tuple[int, int, int], front: int = 0xFF) -> int:
        return front << 24 | rgb[2] << 16 | rgb[1] << 8 | rgb[0]

    hue, light, sat = _hls(colors[1])
    shades = []
    for shade in (0.90, 0.83, 0.75, light, light * 0.76, light * 0.56, light * 0.37):
        r, g, b = colorsys.hls_to_rgb(hue, shade, min(sat, 0.85))
        shades.append((round(r * 255), round(g * 255), round(b * 255)))
    bar = tuple(round(c * 255) for c in colorsys.hls_to_rgb(hue, 0.20, min(sat, 0.55)))
    dwm = r"Software\Microsoft\Windows\DWM"
    accent = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent"
    r, g, b = shades[3]
    win.reg_set(dwm, "AccentColor", number(bar))  # type: ignore[arg-type]
    win.reg_set(dwm, "ColorizationColor", 0xC4 << 24 | r << 16 | g << 8 | b)
    win.reg_set(dwm, "ColorizationAfterglow", 0xC4 << 24 | r << 16 | g << 8 | b)
    win.reg_set(dwm, "ColorPrevalence", 1)
    win.reg_set(accent, "AccentColorMenu", number(shades[3]))
    win.reg_set(accent, "StartColorMenu", number(shades[4]))
    spare = tuple(int(colors[2][i : i + 2], 16) for i in (1, 3, 5))
    win.reg_set(accent, "AccentPalette", b"".join(bytes(s) + b"\0" for s in [*shades, spare]))
    win.reg_set(win.OWN_KEY, "ThemeColors", 1 if on else 2)  # tells the uninstaller that these came from here
    win.tell("ImmersiveColorSet")
