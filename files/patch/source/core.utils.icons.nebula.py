"""Draws app icons in the NebulaMapper colours. Added by the NebulaMapper taskbar, not part of YASB.

The look is read from nebula/icons.json in the YASB config folder:
    {"style": "nebula", "colors": ["#1ea0ff", "#8a54e8", "#ff2e5c"], "tray": true}
style is "nebula" or "original". Anything unexpected leaves the icon as it was.
"""

import json
import logging
import os

from PIL import Image

DEFAULT = ["#1ea0ff", "#8a54e8", "#ff2e5c"]

_settings = None
_gradients = {}


def _load():
    global _settings
    if _settings is None:
        _settings = {"style": "nebula", "colors": DEFAULT, "tray": True}
        try:
            home = os.environ.get("YASB_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config", "yasb")
            with open(os.path.join(home, "nebula", "icons.json"), encoding="utf-8-sig") as file:
                _settings.update(json.load(file))
        except (OSError, ValueError, TypeError):
            pass
    return _settings


def own_app_icon(aumid, size):
    """The icon of the NebulaMapper app with this app id, like NebulaMapper.Files. None for every other app."""
    if not aumid or not aumid.startswith("NebulaMapper."):
        return None
    home = os.environ.get("YASB_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config", "yasb")
    try:
        with Image.open(os.path.join(home, "nebula", f"app-{aumid[13:].lower()}.ico")) as file:
            sizes = sorted(file.info.get("sizes") or [])
            fits = [one for one in sizes if one[0] >= size]
            if sizes:
                file.size = fits[0] if fits else sizes[-1]
            return file.convert("RGBA")
    except (OSError, ValueError):
        return None


def look():
    """A short name for the current colours, so saved icons can tell when they are out of date."""
    settings = _load()
    if settings["style"] != "nebula":
        return "original"
    return "-".join(str(c).lstrip("#").lower() for c in settings["colors"])


def themed(image, tray=False):
    try:
        settings = _load()
        if settings["style"] != "nebula" or (tray and not settings["tray"]):
            return image
        return recolor(image.convert("RGBA"), settings["colors"])
    except Exception:
        logging.debug("Could not recolour an icon", exc_info=True)
        return image


def _gradient(size, colors):
    # blue at the top left to crimson at the bottom right, drawn small and stretched
    key = (size, tuple(colors))
    if key not in _gradients:
        stops = [tuple(int(c.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4)) for c in colors]
        if len(stops) == 1:
            stops *= 2
        n = 24
        small = Image.new("RGB", (n, n))
        for y in range(n):
            for x in range(n):
                t = (x + y) / (2 * n - 2) * (len(stops) - 1)
                i = min(int(t), len(stops) - 2)
                small.putpixel((x, y), tuple(round(a + (b - a) * (t - i)) for a, b in zip(stops[i], stops[i + 1])))
        _gradients[key] = small.resize(size, Image.Resampling.BICUBIC)
    return _gradients[key]


def recolor(image, colors=DEFAULT):
    """The icon's main tone becomes the gradient. Lighter details go towards white, darker ones towards night."""
    alpha = image.getchannel("A")
    solid = alpha.point([255 if a > 200 else 0 for a in range(256)])
    light = image.convert("RGB").convert("L")
    counts = light.histogram(solid)
    total = sum(counts)
    if not total:
        counts = light.histogram(alpha.point([255 if a > 40 else 0 for a in range(256)]))
        total = sum(counts)
        if not total:
            return image

    # the tone that covers the most, together with its neighbours
    main = max(range(256), key=lambda v: sum(counts[max(0, v - 14) : v + 15]))
    window = range(max(0, main - 14), min(256, main + 15))
    main = round(sum(v * counts[v] for v in window) / max(1, sum(counts[v] for v in window)))
    seen = [v for v in range(256) if counts[v] > total * 0.004] or [main]
    up, down = max(48, seen[-1] - main), max(48, main - seen[0])

    base = _gradient(image.size, colors)
    night = base.point([round(v * 0.16) for v in range(256)] * 3)
    pale = Image.blend(base, Image.new("RGB", image.size, (255, 255, 255)), 0.92)
    darker = [max(0, min(235, round((main - v - 6) * 235 / down))) for v in range(256)]
    lighter = [max(0, min(255, round((v - main - 6) * 255 / up))) for v in range(256)]
    result = Image.composite(night, base, light.point(darker))
    result = Image.composite(pale, result, light.point(lighter))
    result.putalpha(alpha)
    return result
