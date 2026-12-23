"""NebulaMapper: the shortcuts of the bar.

A part that is not on the bar, because you switched it off or because the screen is too narrow, still answers to its
shortcut. Keys that another program holds are tried again, and the helper catches them in the meantime. Which ones
work is written down for the Settings app.
"""

import ctypes
import json
import logging
import os
import threading
from collections.abc import Collection, Mapping
from ctypes import wintypes
from typing import Any

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QWidget

from core.utils import nebula_windows

WM_QUIT, WM_TIMER, WM_HOTKEY = 0x12, 0x113, 0x312
NO_REPEAT = 0x4000
LOOK = 2500  # milliseconds between two looks at the keys that did not work, and at your changes

# What each shortcut in config.yaml does, by widget type and action
ACTION_NAMES = {
    ("nebula_status", "toggle_menu"): "Status panel",
    ("nebula_status", "toggle_shortcuts"): "List of shortcuts",
    ("nebula_status", "toggle_history"): "History graphs",
    ("quick_launch", "toggle_quick_launch"): "Search",
    ("launchpad", "toggle_launchpad"): "All apps",
    ("window_switcher", "toggle_window_switcher"): "Open windows",
    ("home", "toggle_menu"): "Star menu",
    ("open_meteo", "toggle_card"): "Weather",
    ("media", "toggle_media_menu"): "Now playing",
    ("todo", "toggle_menu"): "To-do list",
    ("notes", "toggle_menu"): "Notes",
    ("pomodoro", "toggle_timer"): "Start focus timer",
    ("pomodoro", "toggle_menu"): "Focus timer",
    ("wallpapers", "toggle_gallery"): "Wallpapers",
    ("wifi", "toggle_menu"): "Wi-Fi",
    ("bluetooth", "toggle_menu"): "Bluetooth",
    ("volume", "toggle_volume_menu"): "Volume for each app",
    ("volume", "toggle_mute"): "Mute the sound",
    ("microphone", "toggle_mute"): "Mute the microphone",
    ("microphone", "toggle_mic_menu"): "Microphone",
    ("notifications", "toggle_menu"): "Notifications",
    ("clock", "toggle_calendar"): "Calendar",
    ("clock", "toggle_timer"): "Timer",
    ("control_center", "toggle_menu"): "Control center",
    ("recycle_bin", "open_bin"): "Recycle bin",
}


def _path(name: str) -> str:
    return os.path.join(os.path.dirname(nebula_windows.file()), name)


# ------------------------------------------------ which keys


def wishes() -> dict[str, str]:
    """Your own keys from Settings > Shortcuts: part/action and the keys. No keys means that it is off."""
    try:
        with open(_path("keys.json"), encoding="utf-8-sig") as file:
            data = json.load(file)
        return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def kind_of(config: Any) -> str:
    return (str(config.get("type", "")) + "..").split(".")[1] if isinstance(config, dict) else ""


def collect(widgets: Mapping[str, Any], active: Collection[str]) -> list[Any]:
    """Every shortcut in config.yaml. What is on the bar goes first when two want the same keys."""
    from core.utils.win32.hotkeys import collect_widget_keybindings

    mine, found, taken = wishes(), [], {}
    names = [n for n in widgets if n in active] + [n for n in widgets if n not in active]
    for name in names:
        config = widgets[name]
        options = config.get("options") if isinstance(config, dict) else None
        wanted = []
        for one in (options or {}).get("keybindings") or []:
            keys = str(one.get("keys", ""))
            if keys.lower() != "f24":  # the Windows key, see the helper
                keys = mine.get(f"{name}/{one.get('action')}", keys)
            if keys:
                wanted.append({**one, "keys": keys})
        for binding in collect_widget_keybindings(name, wanted):
            combo = (binding.modifiers, binding.vk)
            if combo in taken:
                logging.warning("%s is used for %s already, not for %s", binding.hotkey, taken[combo], name)
                continue
            taken[combo] = name
            found.append(binding)
    return found


class Keys:
    """The keys of one listener, and whether Windows gave them to us. All of it runs on the thread of the listener."""

    def __init__(self, user32: Any, bindings: list[Any], widgets: Mapping[str, Any], active: Collection[str]):
        self.user32, self.widgets, self.active = user32, widgets, active
        self.all: dict[int, Any] = {}
        self.ours: set[int] = set()
        self.next = 1
        self.written = ""
        self.seen = self._stamp()
        self.thread = ctypes.WinDLL("kernel32").GetCurrentThreadId()
        self._take(bindings)

    @staticmethod
    def _stamp() -> int:
        try:
            return os.stat(_path("keys.json")).st_mtime_ns
        except OSError:
            return 0

    def _take(self, bindings: list[Any]) -> None:
        self.free()
        # New numbers each time, so that a key pressed a moment ago can't start something else
        self.all = {self.next + i: binding for i, binding in enumerate(bindings)}
        self.next = (self.next + len(bindings)) % 40000 + 1
        self._try()

    def _try(self) -> None:
        for number, binding in self.all.items():
            if number not in self.ours and self.user32.RegisterHotKey(None, number, binding.modifiers | NO_REPEAT, binding.vk):
                self.ours.add(number)
        self._write()

    def free(self) -> None:
        for number in self.ours:
            self.user32.UnregisterHotKey(None, number)
        self.ours.clear()

    def look(self) -> None:
        now = self._stamp()
        if now != self.seen:
            self.seen = now
            self._take(collect(self.widgets, self.active))
        elif len(self.ours) < len(self.all) or not self.written:
            self._try()

    def _write(self) -> None:
        """For the helper, which catches the keys we did not get, and for the Settings app."""
        lines = [f"{self.thread}|{os.getpid()}"]
        for number, b in self.all.items():
            kind = kind_of(self.widgets.get(b.widget_name))
            title = ACTION_NAMES.get((kind, b.action)) or f"{b.widget_name}: {b.action}".replace("_", " ")
            state = "ok" if number in self.ours else "taken"
            place = "bar" if b.widget_name in self.active else "off"
            lines.append("|".join((str(number), f"{b.widget_name}/{b.action}", b.hotkey.lower(), state, place, title.replace("|", " "))))
        text = "\n".join(lines) + "\n"
        if text == self.written:
            return
        try:
            path = _path("keys-bar.txt")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".new", "w", encoding="utf-8") as file:
                file.write(text)
            os.replace(path + ".new", path)
            self.written = text
        except OSError:
            self.written = ""  # somebody is reading it, so once more at the next look


def listen(listener: Any) -> None:
    """The whole life of the thread that waits for the shortcuts."""
    # Its own library, because the shared one checks for other structures
    user32 = ctypes.WinDLL("user32")
    message = wintypes.MSG()
    user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # makes the queue
    listener._thread_id = ctypes.WinDLL("kernel32").GetCurrentThreadId()
    widgets, active = listener.nebula
    keys = Keys(user32, listener._bindings, widgets, active)
    user32.SetTimer(None, 0, LOOK, None)
    try:
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            try:
                if message.message == WM_TIMER:
                    keys.look()
                elif message.message == WM_HOTKEY and (binding := keys.all.get(message.wParam)):
                    listener._emit_binding(binding)
            except Exception:
                logging.exception("A shortcut did not work")
    finally:
        keys.free()


def listing() -> list[tuple[str, str, bool]]:
    """Keys, what they do, and whether they work: for the list in the status panel."""
    try:
        with open(_path("keys-bar.txt"), encoding="utf-8") as file:
            rows = [line.rstrip("\n").split("|") for line in file][1:]
        return [(row[2], row[5], row[3] == "ok") for row in rows if len(row) == 6]
    except OSError:
        return []


# ------------------------------------------------ parts that are not on the bar


def _find(bar: QWidget, name: str) -> Any:
    for one in bar.findChildren(QWidget):
        if getattr(one, "widget_name", None) == name and not getattr(one, "_nebula_spare", False):
            return one
    return None


def _spare(manager: Any, bar: QWidget, name: str) -> Any:
    """Makes the part once, without showing it. Its popup then opens above the middle of the bar."""
    spares = bar.__dict__.setdefault("_nebula_spares", {})
    if name not in spares:
        builder = manager._widget_builder
        widget = builder.build_widget(name)
        if widget is None:
            return None
        widget._nebula_spare = True
        widget.hotkey_enabled = False  # it is asked directly
        widget.screen_name = bar.target_screen.name()
        widget.setParent(bar)
        widget.setGeometry(bar.width() // 2, 0, 1, bar.height())
        widget.hide()
        spares[name] = widget
        for listener in builder._widget_event_listeners - set(manager._threads):
            manager.widget_event_listeners.add(listener)
            manager._threads[listener] = thread = listener()
            thread.start()
    return spares[name]


def _ready(kind: str, widget: Any) -> bool:
    """The weather and the music need a moment before there is something to show."""
    try:
        if kind == "open_meteo":
            return not widget._location_data or (widget._weather_data is not None and widget._has_valid_weather_data)
        if kind == "media":
            return widget.current_session is not None
    except AttributeError:
        pass
    return True


def say(text: str) -> None:
    """A small card from our own apps, for what you can't see."""

    def run() -> None:
        try:
            from nebula_apps import win

            win.send_to_hub("say " + text)
        except Exception:
            logging.debug("Nobody to say it", exc_info=True)

    threading.Thread(target=run, name="NebulaSay", daemon=True).start()


def serve(manager: Any, name: str, action: str, screen: str) -> bool:
    """True when the shortcut was taken care of here, and the bar itself has nothing more to do."""
    bars = manager.bars
    bar = next((b for b in bars if b.target_screen.name() == screen), bars[0] if bars else None)
    if bar is None:
        return False
    kind = kind_of(manager.config.widgets.get(name))
    widget = _find(bar, name)
    fresh = widget is None and name not in bar.__dict__.get("_nebula_spares", {})
    if (kind, action) == ("pomodoro", "toggle_timer") and (widget is None or not widget.isVisible()):
        action = "toggle_menu"  # a timer you can't see would only be confusing
    elif (kind, action) == ("microphone", "toggle_mute"):
        widget = widget or _spare(manager, bar, name)
        if widget is not None:
            widget._run_callback(action)
            try:
                end = widget.audio_endpoint
                say("No microphone" if end is None else "Microphone off" if end.GetMute() else "Microphone on")
            except Exception:
                logging.debug("The microphone did not answer", exc_info=True)
        return True
    elif widget is not None:
        return False
    widget = widget or _spare(manager, bar, name)
    if widget is None:
        say("That part could not open")
        return True

    def run(tries: int) -> None:
        try:
            if tries > 0 and not _ready(kind, widget):
                QTimer.singleShot(150, lambda: run(tries - 1))
                return
            widget._run_callback(action)
        except RuntimeError:
            pass  # the bar has gone in the meantime
        except Exception:
            logging.exception("%s could not open", name)

    run(20 if fresh else 0)
    return True
