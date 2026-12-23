"""The theme maker's engine: turns the blue-to-crimson originals in nebula/base into any three colors, and sets how
see-through everything is. Nothing in base is ever changed, so every theme starts from the same originals."""

import colorsys
import logging
import os
import re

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
)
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
    base = art("base")
    if not os.path.isdir(base):
        return False
    share = bar_share() if bar is None else bar
    table = None if tuple(c.lower() for c in look.colors) == DEFAULT else _table(look.colors)
    for name in sorted(os.listdir(base)):
        if name.endswith(".png"):
            _picture(os.path.join(base, name), art(name), table, look.popups if name.startswith("panel-") else None)
    icons = read_json(art("icons.json"), {})
    colors = ["#1ea0ff", "#8a54e8", "#ff2e5c"] if table is None else list(look.colors)
    if icons.get("colors") != colors:
        icons["colors"] = colors
        write_json(art("icons.json"), icons)
    # The style file goes last: saving it is what makes the bar load everything again
    with open(os.path.join(base, "styles.css"), encoding="utf-8-sig") as file:
        text = _style(file.read(), table)
    write_text(os.path.join(config_dir(), "styles.css"), _BAR.sub(lambda m: f"{m[1]}{share:.2f}", text, count=1))
    return True


def windows_colors() -> None:
    """Uses the theme for Windows' own accent and title bars too. Uninstalling still brings your first colors back."""

    def number(rgb: tuple[int, int, int], front: int = 0xFF) -> int:
        return front << 24 | rgb[2] << 16 | rgb[1] << 8 | rgb[0]

    hue, light, sat = _hls(look.colors[1])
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
    spare = tuple(int(look.colors[2][i : i + 2], 16) for i in (1, 3, 5))
    win.reg_set(accent, "AccentPalette", b"".join(bytes(s) + b"\0" for s in [*shades, spare]))
    win.reg_set(win.OWN_KEY, "ThemeColors", 1)  # tells the uninstaller that these came from here
    win.tell("ImmersiveColorSet")
