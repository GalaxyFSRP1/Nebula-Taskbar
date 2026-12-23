"""Fills the app drawer with the apps on this PC. Added by the NebulaMapper taskbar, not part of YASB.

Works on launchpad/apps.json, the same file the drawer itself uses. Apps you remove stay removed,
apps you install later are added, and apps you uninstall disappear.
"""

import hashlib
import json
import logging
import os
import time

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from core.utils.icons import nebula
from core.utils.icons.sources import load_icon
from core.utils.win32.app_loader import AppListLoader, app_icon_source
from core.utils.win32.bindings.ole32 import CoInitialize, CoUninitialize

ICON_SIZE = 128
BATCH = 16
SHELL = "explorer.exe shell:AppsFolder\\"
# Start menu folders that only hold leftovers
SKIP = {"startup", "administrative tools"}


def _read(path, default):
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return default


def _write(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def _group(path):
    """The Start menu folder a shortcut is in, or nothing."""
    parts = os.path.normpath(path).split(os.sep)
    for i in range(len(parts) - 3, 0, -1):
        if parts[i].lower() == "start menu":
            return parts[i + 2] if len(parts) > i + 3 else ""
    return ""


class _Scan(QThread):
    batch = pyqtSignal(list, list)  # apps to add or change, paths that are gone

    def __init__(self, folder):
        super().__init__()
        self.folder = folder

    def run(self):
        hr = CoInitialize()
        try:
            self._scan()
        except Exception:
            logging.exception("Could not fill the app drawer")
        finally:
            if hr >= 0:
                CoUninitialize()

    def _scan(self):
        found = []
        loader = AppListLoader()
        loader.clear_cache()
        loader.apps_loaded.connect(found.extend)
        loader.run()

        icons = os.path.join(self.folder, "nebula-icons")
        os.makedirs(icons, exist_ok=True)
        look = nebula.look()
        have = {app.get("path"): app for app in _read(os.path.join(self.folder, "apps.json"), [])}
        known = set(_read(os.path.join(self.folder, "known.json"), []))

        entries = []
        folders = {}
        for name, source, _ in found:
            if source.startswith("CPL::"):
                continue
            path = SHELL + source[5:] if source.startswith("UWP::") else source
            group = "" if source.startswith("UWP::") else _group(source)
            if group.lower() in SKIP:
                continue
            folders[group] = folders.get(group, 0) + 1
            entries.append((name, path, source, group))
        entries.sort(key=lambda e: e[0].casefold())
        # A folder with one app in it is not worth a click
        groups = {g for g, n in folders.items() if g and n > 1} | {app.get("group") for app in have.values()}

        here = {e[1] for e in entries}
        gone = [p for p in have if p in known and p not in here] if entries else []
        self.batch.emit([], gone) if gone else None

        ready = []
        for name, path, source, group in entries:
            app = have.get(path)
            if app is None and path in known:
                continue  # you removed it
            icon = os.path.join(icons, f"{hashlib.sha1(path.encode()).hexdigest()[:16]}-{look}.png")
            if app is not None and (app.get("icon") == icon or os.path.dirname(app.get("icon") or "") != icons):
                if os.path.isfile(app.get("icon") or ""):
                    continue
            if not os.path.isfile(icon):
                try:
                    image = load_icon(app_icon_source(source), ICON_SIZE).image
                    nebula.themed(image).save(icon, format="PNG")
                except Exception:
                    logging.debug("No icon for %s", name, exc_info=True)
                    icon = ""
            ready.append({"title": name, "path": path, "icon": icon, "type": "app", "group": group if group in groups else None})
            if len(ready) >= BATCH:
                self.batch.emit(ready, [])
                ready = []
        if ready:
            self.batch.emit(ready, [])


class DrawerFiller(QObject):
    changed = pyqtSignal()

    def __init__(self, folder):
        super().__init__()
        self._folder = folder
        self._thread = _Scan(folder)
        self._thread.batch.connect(self._merge)

    def start(self):
        if not self._thread.isRunning():
            self._thread.start()

    def _merge(self, new, gone):
        # Runs in the main thread, like everything else that writes apps.json
        try:
            data, record = (os.path.join(self._folder, name) for name in ("apps.json", "known.json"))
            apps = _read(data, [])
            if apps and not os.path.exists(record):
                _write(os.path.join(self._folder, "apps.original.json"), apps)  # your own list, for the uninstaller
            known = set(_read(record, []))
            gone = set(gone)
            apps = [app for app in apps if app.get("path") not in gone]
            known -= gone
            by_path = {app.get("path"): app for app in apps}
            titles = [app.get("title", "").casefold() for app in apps]
            ordered = titles == sorted(titles)
            number = max([int(time.time() * 1000)] + [app.get("id", 0) + 1 for app in apps])
            for app in new:
                known.add(app["path"])
                old = by_path.get(app["path"])
                if old is not None:
                    old["icon"] = app["icon"]
                    continue
                apps.append({**app, "id": number})
                number += 1
            if ordered:
                apps.sort(key=lambda app: app.get("title", "").casefold())
            _write(data, apps)
            _write(record, sorted(known))
            self.changed.emit()
        except Exception:
            logging.exception("Could not save the app drawer")


_fillers = {}


def filler(folder):
    # One for all screens
    if folder not in _fillers:
        _fillers[folder] = DrawerFiller(folder)
    return _fillers[folder]
