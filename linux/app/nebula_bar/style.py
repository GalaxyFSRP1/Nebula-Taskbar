"""Reads styles.css and my-style.css, the same files as on Windows, for the bar."""

import os
import re

from nebula_apps.look import config_dir

_VAR = re.compile(r"var\(\s*(--[\w-]+)\s*\)")


def _file(name: str) -> str:
    try:
        with open(os.path.join(config_dir(), name), encoding="utf-8-sig") as file:
            return file.read()
    except OSError:
        return ""


def sheet() -> str:
    """Qt knows no variables and no transitions, so they are worked out here."""
    main = _file("styles.css")
    main = main.split("/* ================================ POPUPS")[0]  # those have the look of our apps
    text = re.sub(r"/\*.*?\*/", "", main + "\n" + _file("my-style.css"), flags=re.S)
    known: dict[str, str] = {}

    def root(found: re.Match[str]) -> str:
        known.update((name, value.strip()) for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", found[1]))
        return ""

    text = re.sub(r":root\s*\{(.*?)\}", root, text, flags=re.S)
    for _ in range(6):
        if not _VAR.search(text):
            break
        text = _VAR.sub(lambda m: known.get(m[1], "transparent"), text)
    text = re.sub(r"(?m)(?<=[;{\s])transition\s*:[^;}]*;?", "", text)
    folder = config_dir().replace("\\", "/")
    return re.sub(r"url\(\s*[\"']?(?!/|file:|data:|:)([^\"')]+)[\"']?\s*\)", lambda m: f'url("{folder}/{m[1]}")', text)


def stamp() -> tuple[int, ...]:
    found = []
    for name in ("styles.css", "my-style.css", "config.yaml"):
        try:
            facts = os.stat(os.path.join(config_dir(), name))
            found += [facts.st_mtime_ns, facts.st_size]
        except OSError:
            found.append(0)
    return tuple(found)
