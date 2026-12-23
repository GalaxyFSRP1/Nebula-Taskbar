"""NebulaMapper: one panel with the state of the whole PC, its history, its parts, all shortcuts and what's new.

Added to YASB by the NebulaMapper taskbar. Everything is read on this PC. Two things use the internet: a connection
test to 1.1.1.1 for the "Ping" line while the panel is open, and the speed test when you click it.
"""

import ctypes
import json
import logging
import os
import re
import socket
import subprocess
import sys
import threading
import time
from collections import deque
from ctypes import wintypes
from typing import Any, override

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QConicalGradient, QFont, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPaintEvent, QPen
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.config import get_config_dir, get_config_path
from core.utils.qobject import is_valid_qobject
from core.utils.stat_popup import PinnablePopup
from core.utils.tooltip import set_tooltip
from core.utils.utilities import refresh_widget_style
from core.validation.widgets.base_model import CallbacksConfig, CustomBaseModel, KeybindingConfig
from core.widgets.base import BaseWidget

REG_PATH = r"Software\VioletTaskbar"  # shared with the helper program
GB = 1024**3
STEP = 2  # seconds between two points in the graphs
POINTS = 150  # five minutes
PAGES = ("Status", "History", "This PC", "Shortcuts", "What's new")
SPEED_URL = "https://speed.cloudflare.com/__down?bytes=25000000"
CLEARNESS = ((0.25, "Clear"), (0.60, "Glass"), (0.90, "Solid"))

APP_NAMES = {
    "applicationframehost": "Windows apps",
    "brave": "Brave",
    "chrome": "Google Chrome",
    "code": "VS Code",
    "discord": "Discord",
    "dwm": "Windows desktop",
    "epicgameslauncher": "Epic Games",
    "epicwebhelper": "Epic Games",
    "explorer": "File Explorer",
    "firefox": "Firefox",
    "fortniteclient-win64-shipping": "Fortnite",
    "javaw": "Java (Minecraft)",
    "memcompression": "Compressed memory",
    "memory compression": "Compressed memory",
    "minecraft.windows": "Minecraft",
    "msedge": "Microsoft Edge",
    "msedgewebview2": "Edge WebView",
    "msmpeng": "Windows Security",
    "obs64": "OBS Studio",
    "robloxplayerbeta": "Roblox",
    "robloxstudiobeta": "Roblox Studio",
    "searchhost": "Windows Search",
    "spotify": "Spotify",
    "steam": "Steam",
    "steamwebhelper": "Steam",
    "svchost": "Windows services",
    "taskbarhider": "Taskbar helper",
    "windowsterminal": "Terminal",
    "yasb": "This taskbar",
}

# What each shortcut in config.yaml does, by widget type and action
ACTION_NAMES = {
    ("nebula_status", "toggle_menu"): "Status panel",
    ("nebula_status", "toggle_shortcuts"): "This list",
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
KEY_NAMES = {
    "grave": "`", "backquote": "`", "slash": "/", "comma": ",", "period": ".", "minus": "-", "equal": "=", "equals": "=",
    "semicolon": ";", "quote": "'", "backslash": "\\", "bracketleft": "[", "bracketright": "]", "esc": "Esc",
    "pageup": "Page Up", "pagedown": "Page Down", "f24": "Windows key",
}  # fmt: skip
WINDOWS_KEYS = [
    ("Win+E", "File Explorer"),
    ("Win+D", "Show the desktop"),
    ("Win+L", "Lock the PC"),
    ("Win+Arrows", "Snap a window"),
    ("Win+Shift+S", "Screenshot of a part"),
    ("Win+Ctrl+Arrows", "Other desktop"),
    ("Win+V", "Clipboard history"),
    ("Alt+Tab", "Switch windows"),
    ("Alt+Tab, then 1 to 9", "Straight to that window"),
]


def pretty_keys(keys: str) -> str:
    parts = [p.strip().lower() for p in keys.split("+") if p.strip()]
    return "+".join(KEY_NAMES.get(p, p.capitalize() if len(p) > 1 else p.upper()) for p in parts)


def read_reg(name: str, default: int) -> int:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH) as key:
            return int(winreg.QueryValueEx(key, name)[0])
    except OSError, ValueError, TypeError:
        return default


def is_on(name: str, default: int) -> bool:
    if name != "Game":
        return bool(read_reg(name, default))
    try:
        from nebula_apps.extras import game_on

        return game_on()
    except Exception:
        return False


def write_reg(name: str, value: int) -> None:
    try:
        import winreg

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_PATH) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(value))
    except OSError:
        logging.exception("Status panel could not save %s", name)


def on_the_bar() -> list[tuple[str, dict[str, Any]]]:
    """Kind and settings of every widget in use, straight from config.yaml."""
    try:
        from yaml import safe_load

        with open(get_config_path(), encoding="utf-8") as file:
            config = safe_load(file)
        widgets = config["widgets"]
        names = [n for bar in config["bars"].values() for side in bar["widgets"].values() for n in side]
        found = []
        for name in names:  # groups add their own members while this runs
            widget = widgets.get(name) or {}
            options = widget.get("options") or {}
            names += options.get("widgets") or []
            found.append((str(widget.get("type", "..")).split(".")[1], options))
        return found
    except Exception:
        logging.exception("Status panel could not read config.yaml")
        return []


def size_text(n: float) -> str:
    if n >= 1000 * GB:
        return f"{n / 1024 / GB:.1f} TB"
    if n >= GB:
        return f"{n / GB:.0f} GB" if n >= 100 * GB else f"{n / GB:.1f} GB"
    return f"{n / 1024**2:.0f} MB"


def speed_text(bytes_per_second: float) -> str:
    bits = bytes_per_second * 8
    if bits >= 1e9:
        return f"{bits / 1e9:.1f} Gbps"
    if bits >= 1e6:
        return f"{bits / 1e6:.0f} Mbps" if bits >= 1e7 else f"{bits / 1e6:.1f} Mbps"
    return f"{bits / 1e3:.0f} Kbps"


def time_text(seconds: float) -> str:
    minutes = int(seconds // 60)
    if minutes < 60:
        return f"{minutes} min"
    if minutes < 1440:
        return f"{minutes // 60} h {minutes % 60} min"
    return f"{minutes // 1440} d {minutes % 1440 // 60} h"


def problems(live: dict[str, Any]) -> list[str]:
    """Everything that needs attention, worst first."""
    wrong = []
    cpu, memory, gpu = (live.get(k) for k in ("cpu", "memory", "gpu"))
    if cpu and cpu.percent >= 90:
        wrong.append("The processor is very busy")
    if gpu and gpu.temp and gpu.temp >= 85:
        wrong.append("The graphics card is hot")
    if memory:
        v = memory.virtual if hasattr(memory, "virtual") else memory[0]
        if v.percent >= 90:
            wrong.append("Memory is almost full")
    wrong += [f"Drive {letter}: is almost full" for letter, used, total in live.get("drives") or [] if used / total >= 0.92]
    battery = live.get("battery")
    if battery and battery.percent <= 20 and not battery.power_plugged:
        wrong.append("The battery is low")
    net = live.get("internet")
    if net and not net.get("ping"):
        wrong.append("No internet")
    return wrong


def style_file() -> str:
    return os.path.join(get_config_dir(), "styles.css")


OPACITY = re.compile(r"(--opacity:\s*)([\d.]+)(?=\s*;)")


def read_opacity() -> float:
    try:
        with open(style_file(), encoding="utf-8") as file:
            found = OPACITY.search(file.read())
        return float(found[2]) if found else 0.25
    except OSError, ValueError:
        return 0.25


def write_opacity(value: float) -> None:
    """YASB notices the change and draws the bar again."""
    try:
        with open(style_file(), encoding="utf-8", newline="") as file:
            text = file.read()
        new = OPACITY.sub(lambda m: f"{m[1]}{value:.2f}", text, count=1)
        if new != text:
            with open(style_file(), "w", encoding="utf-8", newline="") as file:
                file.write(new)
    except OSError:
        logging.exception("Status panel could not change styles.css")


def speed_test(seconds: float = 8.0) -> float | None:
    """Downloads for a few seconds over four lines at once. Answers in bytes per second."""
    import ssl
    from urllib.request import Request, urlopen

    import certifi

    context = ssl.create_default_context(cafile=certifi.where())
    done = [0, 0, 0, 0]
    started = time.monotonic()

    def fetch(line: int) -> None:
        try:
            with urlopen(Request(SPEED_URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=5, context=context) as answer:
                while time.monotonic() - started < seconds and (part := answer.read(65536)):
                    done[line] += len(part)
        except Exception:
            logging.debug("Speed test: one line failed", exc_info=True)

    lines = [threading.Thread(target=fetch, args=(i,), daemon=True) for i in range(4)]
    for line in lines:
        line.start()
    for line in lines:
        line.join(seconds + 6)
    span = time.monotonic() - started
    return sum(done) / span if sum(done) > 500_000 else None


def reg_text(path: str, name: str) -> Any:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def pc_details(live: dict[str, Any]) -> dict[str, list[tuple[str, str]]]:
    """What this PC is made of. Read from the registry, so it opens at once."""
    nt = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    build = str(reg_text(nt, "CurrentBuild") or "")
    name = str(reg_text(nt, "ProductName") or "Windows")
    if build.isdigit() and int(build) >= 22000:
        name = name.replace("Windows 10", "Windows 11")  # Windows itself never corrected this
    patch, installed = reg_text(nt, "UBR"), reg_text(nt, "InstallDate")
    windows = [
        ("Edition", name),
        ("Version", str(reg_text(nt, "DisplayVersion") or "")),
        ("Build", f"{build}.{patch}" if patch is not None else build),
        ("Installed", time.strftime("%b %d, %Y", time.localtime(installed)) if installed else ""),
        ("PC name", os.environ.get("COMPUTERNAME", "")),
    ]

    bios = r"HARDWARE\DESCRIPTION\System\BIOS"
    cpu, memory = live.get("cpu"), live.get("memory")
    chip = re.sub(r"\((R|TM)\)|\bCPU\b|\s@.*$|\s\d+-Core Processor", "", str(reg_text(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString") or ""), flags=re.I)
    parts = [("Processor", " ".join(chip.split()))]
    if cpu:
        parts.append(("Cores", f"{cpu.cores_physical}, with {os.cpu_count()} threads"))
    display = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    seen = set()
    for i in range(10):
        card = reg_text(rf"{display}\{i:04d}", "DriverDesc")
        if not card or card in seen or "Basic" in card:
            continue
        seen.add(card)
        size = reg_text(rf"{display}\{i:04d}", "HardwareInformation.qwMemorySize")
        parts.append(("Graphics card", str(card) + (f", {round(size / GB)} GB" if isinstance(size, int) and size >= GB else "")))
        parts.append(("Its driver", str(reg_text(rf"{display}\{i:04d}", "DriverVersion") or "")))
    if memory:
        v = memory.virtual if hasattr(memory, "virtual") else memory[0]
        parts.append(("Memory", f"{round(v.total / GB)} GB"))
    board = " ".join(str(reg_text(bios, n) or "") for n in ("BaseBoardManufacturer", "BaseBoardProduct"))
    parts.append(("Motherboard", " ".join(re.sub(r"\b(COMPUTER|TECHNOLOGY|MICRO-STAR INTERNATIONAL|CO\.?|LTD\.?|INC\.?|CORPORATION)(?=[\s,.]|$)[,.]*", "", board, flags=re.I).split())))
    parts.append(("BIOS", " ".join(str(reg_text(bios, n) or "") for n in ("BIOSVersion", "BIOSReleaseDate")).strip()))

    screens = []
    for i, screen in enumerate(QGuiApplication.screens(), 1):
        ratio, size = screen.devicePixelRatio(), screen.size()
        zoom = f", {ratio * 100:.0f}% size" if ratio != 1 else ""
        screens.append((f"Screen {i}", f"{round(size.width() * ratio)} x {round(size.height() * ratio)}, {screen.refreshRate():.0f} Hz{zoom}"))
    network = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as test:
            test.connect(("1.1.1.1", 80))  # only asks Windows which address it would use, nothing is sent
            network.append(("Local address", test.getsockname()[0]))
    except OSError:
        pass
    drives = [(f"Drive {letter}:", f"{size_text(total)}, {size_text(total - used)} free") for letter, used, total in live.get("drives") or []]
    found = {"Windows": windows, "Parts": parts, "Screens and network": screens + network, "Drives": drives}
    return {title: [(n, v) for n, v in rows if v] for title, rows in found.items()}


class Probe:
    """The slower questions, asked in a thread of their own while the panel is open."""

    def __init__(self) -> None:
        self._times: dict[int, int] = {}
        self._at = 0.0
        self._net: tuple[float, int, int] | None = None
        self._round = 0
        self._ping: int | None = None

    def ask(self, names: tuple[str, ...] = ("drives", "apps", "internet", "battery", "uptime")) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for name in names:
            try:
                out[name] = getattr(self, "_" + name)()
            except Exception:
                logging.debug("Status panel: no %s", name, exc_info=True)
                out[name] = None
        if "internet" in names:
            self._round += 1
        return out

    def _drives(self) -> list[tuple[str, int, int]]:
        from core.utils.win32.bindings.kernel32 import GetDiskFreeSpaceEx, kernel32

        found = []
        for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            root = f"{letter}:\\"
            if kernel32.GetDriveTypeW(root) not in (2, 3):  # USB sticks and fixed drives
                continue
            space = GetDiskFreeSpaceEx(root)
            if space and space[1]:
                found.append((letter, space[1] - space[2], space[1]))
        return found

    def _apps(self) -> list[tuple[str, float, int]]:
        from core.utils.win32.bindings.kernel32 import kernel32, snapshot_processes
        from core.utils.win32.bindings.psapi import psapi
        from core.utils.win32.structs import PROCESS_MEMORY_COUNTERS

        now = time.monotonic()
        span = (now - self._at) * 1e7 * (os.cpu_count() or 1)
        times: dict[int, int] = {}
        groups: dict[str, list[float]] = {}
        for process in snapshot_processes():
            if process.pid <= 4:
                continue
            handle = kernel32.OpenProcess(0x1000, False, process.pid)
            if not handle:
                continue
            try:
                made, ended, kernel, user = (wintypes.FILETIME() for _ in range(4))
                used = 0
                if kernel32.GetProcessTimes(
                    wintypes.HANDLE(handle), ctypes.byref(made), ctypes.byref(ended), ctypes.byref(kernel), ctypes.byref(user)
                ):
                    used = sum((t.dwHighDateTime << 32) + t.dwLowDateTime for t in (kernel, user))
                    times[process.pid] = used
                memory = PROCESS_MEMORY_COUNTERS()
                memory.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
                psapi.GetProcessMemoryInfo(handle, ctypes.byref(memory), memory.cb)
            finally:
                kernel32.CloseHandle(handle)
            base = re.sub(r"\.exe$", "", process.exe, flags=re.I)
            name = APP_NAMES.get(base.lower()) or (base if base != base.lower() else base.capitalize())
            group = groups.setdefault(name, [0.0, 0])
            before = self._times.get(process.pid)
            if before is not None and used > before:
                group[0] += used - before
            group[1] += memory.WorkingSetSize
        first = not self._times
        self._times, self._at = times, now
        rows = [(n, 0.0 if first else min(100.0, 100 * t / span), int(m)) for n, (t, m) in groups.items()]
        # Busy apps first. Among the quiet ones, the ones that use the most memory
        rows.sort(key=lambda r: (round(r[1]) if r[1] >= 1 else 0, r[2]), reverse=True)
        return rows[:5]

    def _net_now(self) -> tuple[float, int, int]:
        from core.widgets.services.traffic.network_api import NetworkAPI

        io = NetworkAPI.net_io_counters()
        return time.monotonic(), io.bytes_recv, io.bytes_sent

    def _internet(self) -> dict[str, Any]:
        now, before = self._net_now(), self._net
        self._net = now
        out: dict[str, Any] = {"down": None, "up": None}
        if before and now[0] > before[0]:
            out["down"] = max(0, now[1] - before[1]) / (now[0] - before[0])
            out["up"] = max(0, now[2] - before[2]) / (now[0] - before[0])
        if self._round % 3 == 0:
            started = time.perf_counter()
            try:
                with socket.create_connection(("1.1.1.1", 443), timeout=1.5):
                    self._ping = max(1, round((time.perf_counter() - started) * 1000))
            except OSError:
                self._ping = None
        out["ping"] = self._ping
        return out

    def _battery(self) -> Any:
        from core.widgets.services.battery.battery_api import BatteryAPI

        return BatteryAPI.instance().get_status()

    def _uptime(self) -> float:
        from core.utils.win32.bindings.kernel32 import GetTickCount64

        return GetTickCount64() / 1000


class Gauge(QWidget):
    """A ring that fills up from blue to crimson."""

    def __init__(self, title: str):
        super().__init__()
        self._title, self._value, self._shown = title, 0.0, 0.0
        self.setFixedSize(104, 104)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._step)

    def set_value(self, value: float) -> None:
        self._value = max(0.0, min(100.0, value))
        if not self._timer.isActive():
            self._timer.start()

    def _step(self) -> None:
        gap = self._value - self._shown
        self._shown = self._value if abs(gap) < 0.4 else self._shown + gap * 0.18
        if self._shown == self._value:
            self._timer.stop()
        self.update()

    @override
    def paintEvent(self, a0: QPaintEvent | None) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(7, 7, -7, -7)
        p.setPen(QPen(QColor(140, 180, 255, 38), 8, cap=Qt.PenCapStyle.FlatCap))
        p.drawEllipse(box)
        if self._shown > 0.5:
            shade = QConicalGradient(QPointF(box.center()), 94)  # runs counter-clockwise, so the colors go in backwards
            for at, color in ((0.0, "#2eb4ff"), (0.02, "#ff2a55"), (0.25, "#f3224f"), (0.6, "#8a5ae0"), (0.95, "#2eb4ff")):
                shade.setColorAt(at, QColor(color))
            p.setPen(QPen(shade, 8, cap=Qt.PenCapStyle.RoundCap))
            p.drawArc(box, 90 * 16, -round(self._shown * 3.6 * 16))
        font = QFont("Nebula UI")
        font.setPixelSize(25)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QColor("#ffffff"))
        p.drawText(self.rect().adjusted(0, -7, 0, -7), Qt.AlignmentFlag.AlignCenter, f"{self._value:.0f}%")
        font.setPixelSize(11)
        p.setFont(font)
        p.setPen(QColor("#93a4c8"))
        p.drawText(self.rect().adjusted(0, 23, 0, 23), Qt.AlignmentFlag.AlignCenter, self._title)


class Graph(QWidget):
    """The last five minutes as a line, blue when low and crimson when high."""

    def __init__(self, top: float | None):
        super().__init__()
        self._top, self._points = top, []
        self.setMinimumHeight(118)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def show_points(self, points: list[float]) -> None:
        self._points = points
        self.update()

    @override
    def paintEvent(self, a0: QPaintEvent | None) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height() - 4
        p.setPen(QPen(QColor(140, 180, 255, 26), 1))
        for part in range(5):
            y = 2 + round(h * part / 4) + 0.5
            p.drawLine(QPointF(0, y), QPointF(w, y))
        if len(self._points) < 2:
            return
        top = self._top or max(1.0, max(self._points) * 1.15)
        line = QPainterPath()
        start = w - (len(self._points) - 1) * w / (POINTS - 1)
        for i, value in enumerate(self._points):
            at = QPointF(start + i * w / (POINTS - 1), 2 + h * (1 - min(1.0, max(0.0, value / top))))
            line.lineTo(at) if i else line.moveTo(at)
        below = QPainterPath(line)
        below.lineTo(w, h + 2)
        below.lineTo(start, h + 2)
        below.closeSubpath()
        for path, strength in ((below, 60), (line, 255)):
            shade = QLinearGradient(0, h + 2, 0, 2)
            for place, name in ((0.0, "#2eb4ff"), (0.55, "#8a5ae0"), (1.0, "#ff2a55")):
                color = QColor(name)
                color.setAlpha(strength if path is line else round(strength * (0.25 + place)))
                shade.setColorAt(place, color)
            if path is line:
                p.setPen(QPen(shade, 2, join=Qt.PenJoinStyle.RoundJoin))
                p.drawPath(line)
            else:
                p.fillPath(below, shade)


def classed[T: QWidget](widget: T, name: str) -> T:
    widget.setProperty("class", name)
    return widget


def set_class(widget: QWidget, name: str) -> None:
    if widget.property("class") != name:
        widget.setProperty("class", name)
        refresh_widget_style(widget)


class Row(QFrame):
    """Name on the left, value on the right."""

    def __init__(self, name: str, icon: str = ""):
        super().__init__()
        classed(self, "ns-row")
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(0)
        if icon:
            line.addWidget(classed(QLabel(icon), "ns-icon"))
        self.name = classed(QLabel(name), "ns-name")
        self.value = classed(QLabel("\u2014"), "ns-value")
        line.addWidget(self.name)
        line.addStretch()
        line.addWidget(self.value)

    def set(self, value: str | None, state: str = "", room: int = 24) -> None:
        """Hides itself when there is nothing to tell."""
        self.setVisible(value is not None)
        if value is None:
            return
        text = value if len(value) <= room else value[: room - 1].rstrip() + "\u2026"
        self.value.setText(text)
        self.value.setToolTip("")
        set_class(self.value, f"ns-value {state}".strip())


class StatusPopup(PinnablePopup):
    ready = pyqtSignal(dict)
    speed = pyqtSignal(object)

    def __init__(self, owner: NebulaStatusWidget, config: MenuConfig):
        super().__init__(owner, blur=config.blur, round_corners=config.round_corners, round_corners_type=config.round_corners_type, border_color=config.border_color)
        self.owner, self.config = owner, config
        self.live: dict[str, Any] = {}
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        classed(self, "nebula-status")
        self._probe = owner.probe
        self._busy = False
        self.ready.connect(self._show_probe)
        self.speed.connect(self._show_speed)
        self._build()
        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.refresh)

    # ---------------------------------------------------------------- building

    def _build(self) -> None:
        page = QVBoxLayout(self)
        page.setContentsMargins(12, 12, 12, 12)
        page.setSpacing(0)

        head = classed(QFrame(), "ns-head")
        line = QHBoxLayout(head)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(6)
        words = QVBoxLayout()
        words.setSpacing(0)
        self.title = classed(QLabel("Status"), "ns-title")
        self.summary = classed(QLabel("Looking around..."), "ns-summary")
        words.addWidget(self.title)
        words.addWidget(self.summary)
        line.addLayout(words)
        line.addStretch()
        self.copy_button = self._button("\ue8c8", "Copy everything as text", self.copy)
        self.pin_button = self._button(self.config.pin_icon, "Keep it open. You can drag it then", self.pin)
        for button in (self.copy_button, self.pin_button):
            line.addWidget(button)
        page.addWidget(head)

        choice = classed(QFrame(), "ns-choice ns-tabs")
        line = QHBoxLayout(choice)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(0)
        self.tabs = [self._choice(name, line, lambda i=i: self.flip(i)) for i, name in enumerate(PAGES)]
        page.addWidget(choice)

        self.pages = QStackedWidget()
        for build in (self._status_page, self._history_page, self._pc_page, self._keys_page, self._news_page):
            self.pages.addWidget(build())
        page.addWidget(self.pages)
        self.flip(0)

    def _choice(self, name: str, line: QHBoxLayout, action: Any) -> QPushButton:
        button = classed(QPushButton(name), "ns-tint")
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(lambda: action())
        line.addWidget(button, 1)
        return button

    def _button(self, icon: str, tip: str, action: Any) -> QPushButton:
        button = classed(QPushButton(icon), "ns-button")
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        set_tooltip(button, tip)
        button.clicked.connect(lambda: action())
        return button

    def _card(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        card = classed(QFrame(), "ns-card")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(0)
        heading = classed(QLabel(title), "ns-card-title")
        heading.setIndent(0)
        inside.addWidget(heading)
        return card, inside

    def _status_page(self) -> QWidget:
        body = classed(QFrame(), "ns-body")
        grid = QGridLayout(body)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(10)
        for column in range(12):  # 3 or 4 of these make a card, so all cards in a row are equally wide
            grid.setColumnMinimumWidth(column, 62)
            grid.setColumnStretch(column, 1)

        self.gauges: dict[str, tuple[Gauge, QLabel, QLabel]] = {}
        for i, (key, title) in enumerate((("cpu", "CPU"), ("gpu", "GPU"), ("memory", "RAM"), ("disk", "Disk C"))):
            card = classed(QFrame(), "ns-card ns-gauge")
            line = QHBoxLayout(card)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(10)
            gauge = Gauge(title)
            line.addWidget(gauge)
            words = QVBoxLayout()
            words.setSpacing(2)
            words.addStretch()
            big, small = classed(QLabel(""), "ns-big"), classed(QLabel(""), "ns-small")
            words.addWidget(big)
            words.addWidget(small)
            words.addStretch()
            line.addLayout(words)
            line.addStretch()
            self.gauges[key] = (gauge, big, small)
            card.setFixedWidth(3 * 62 + 2 * 10)
            grid.addWidget(card, 0, i * 3, 1, 3)

        card, inside = self._card("Internet")
        self.speed_button = classed(QPushButton("Test speed"), "ns-small-button")
        self.speed_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        set_tooltip(self.speed_button, "Downloads up to 100 MB from Cloudflare to measure your internet")
        self.speed_button.clicked.connect(lambda: self._test_speed())
        title = inside.takeAt(0).widget()
        top = QHBoxLayout()
        top.addWidget(title)
        top.addStretch()
        top.addWidget(self.speed_button)
        inside.addLayout(top)
        self.net = {k: Row(n) for k, n in (("name", "Network"), ("down", "Download"), ("up", "Upload"), ("ping", "Ping"), ("today", "Today"))}
        for row in self.net.values():
            inside.addWidget(row)
        inside.addStretch()
        card.setFixedWidth(4 * 62 + 3 * 10)
        grid.addWidget(card, 1, 0, 1, 4)

        card, inside = self._card("Busiest apps")
        self.apps = [Row("") for _ in range(5)]
        for row in self.apps:
            inside.addWidget(row)
        inside.addStretch()
        card.setFixedWidth(4 * 62 + 3 * 10)
        grid.addWidget(card, 1, 4, 1, 4)

        card, inside = self._card("Drives")
        self.drives: list[tuple[QFrame, Row, QProgressBar]] = []
        for _ in range(4):
            box = QFrame()
            stack = QVBoxLayout(box)
            stack.setContentsMargins(0, 0, 0, 0)
            stack.setSpacing(0)
            row, bar = Row(""), classed(QProgressBar(), "ns-bar")
            bar.setTextVisible(False)
            bar.setRange(0, 100)
            stack.addWidget(row)
            stack.addWidget(bar)
            inside.addWidget(box)
            box.hide()
            self.drives.append((box, row, bar))
        inside.addStretch()
        card.setFixedWidth(4 * 62 + 3 * 10)
        grid.addWidget(card, 1, 8, 1, 4)

        card, inside = self._card("Sound and devices")
        self.devices = {k: Row(n) for k, n in (("volume", "Volume"), ("output", "Speakers"), ("mic", "Microphone"), ("bluetooth", "Bluetooth"), ("battery", "Battery"), ("music", "Playing"))}
        for row in self.devices.values():
            inside.addWidget(row)
        inside.addStretch()
        card.setFixedWidth(4 * 62 + 3 * 10)
        grid.addWidget(card, 2, 0, 1, 4)

        card, inside = self._card("Your day")
        self.day = {k: Row(n) for k, n in (("weather", "Weather"), ("notices", "Notifications"), ("todo", "To-do"), ("notes", "Notes"), ("focus", "Focus timer"), ("updates", "App updates"), ("bin", "Recycle bin"))}
        for row in self.day.values():
            inside.addWidget(row)
        inside.addStretch()
        card.setFixedWidth(4 * 62 + 3 * 10)
        grid.addWidget(card, 2, 4, 1, 4)

        card, inside = self._card("Switches")
        label = classed(QLabel("Look of everything"), "ns-label")
        label.setIndent(0)
        inside.addWidget(label)
        choice = classed(QFrame(), "ns-choice")
        line = QHBoxLayout(choice)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(0)
        self.looks = [self._choice(name, line, lambda v=value: self._set_look(v)) for value, name in CLEARNESS]
        inside.addWidget(choice)
        self.toggles: dict[str, tuple[QPushButton, int]] = {}
        for key, name, default in (("Game", "Game mode", 0), ("Glow", "Glowing window borders", 1), ("Awake", "Keep the PC awake", 0)):
            row = classed(QFrame(), "ns-row")
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.addWidget(classed(QLabel(name), "ns-name"))
            line.addStretch()
            button = classed(QPushButton("Off"), "ns-toggle")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda _=False, k=key, d=default: self._switch(k, 0 if is_on(k, d) else 1))
            line.addWidget(button)
            inside.addWidget(row)
            self.toggles[key] = (button, default)
        inside.addStretch()
        card.setFixedWidth(4 * 62 + 3 * 10)
        grid.addWidget(card, 2, 8, 1, 4)
        return body

    def _history_page(self) -> QWidget:
        body = classed(QFrame(), "ns-body")
        grid = QGridLayout(body)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(10)
        self.graphs: dict[str, tuple[Graph, QLabel, QLabel]] = {}
        names = (("cpu", "Processor", 100), ("gpu", "Graphics card", 100), ("memory", "Memory", 100), ("heat", "Graphics card heat", 100), ("down", "Download", None), ("up", "Upload", None))
        for i, (key, name, top) in enumerate(names):
            card, inside = self._card(name)
            title = inside.takeAt(0).widget()
            line = QHBoxLayout()
            line.addWidget(title)
            line.addStretch()
            now = classed(QLabel("\u2014"), "ns-big")
            line.addWidget(now)
            inside.addLayout(line)
            graph = Graph(top)
            inside.addWidget(graph, 1)
            words = classed(QLabel("The last 5 minutes"), "ns-small")
            inside.addWidget(words)
            self.graphs[key] = (graph, now, words)
            grid.addWidget(card, i // 2, i % 2)
        return body

    def _pc_page(self) -> QWidget:
        body = classed(QFrame(), "ns-body")
        grid = QGridLayout(body)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(10)
        self.details: dict[str, QVBoxLayout] = {}
        for i, title in enumerate(("Windows", "Parts", "Screens and network", "Drives")):
            card, inside = self._card(title)
            self.details[title] = inside
            grid.addWidget(card, i // 2, i % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(1, 1)
        return body

    def _news_page(self) -> QWidget:
        """CHANGELOG.txt: a line with a version, then lines that start with a dash."""
        try:
            with open(os.path.join(get_config_dir(), "nebula", "CHANGELOG.txt"), encoding="utf-8-sig") as file:
                text = file.read()
        except OSError:
            text = "The list of changes was not found."
        inner = classed(QFrame(), "ns-news")
        column = QVBoxLayout(inner)
        column.setContentsMargins(0, 0, 8, 0)
        column.setSpacing(10)
        inside = None
        for block in re.split(r"\n\s*\n", text.strip()):
            lines = block.splitlines()
            if re.match(r"\d+\.\d+", lines[0]):
                card, inside = self._card("Version " + lines.pop(0).strip())
                column.addWidget(card)
            if inside is None:
                continue  # the heading of the file
            for line in lines:
                point = line.startswith("-")
                label = classed(QLabel(("\u2022  " if point else "") + line.lstrip("- ").strip()), "ns-point" if point else "ns-part")
                label.setWordWrap(True)
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setIndent(0)
                inside.addWidget(label)
        column.addStretch()
        area = classed(QScrollArea(), "ns-scroll")
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(inner)
        return area

    def _keys_page(self) -> QWidget:
        body = classed(QFrame(), "ns-body")
        columns = QHBoxLayout(body)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(10)
        self.keys: dict[str, list[tuple[str, str]]] = {"The bar": self._bar_keys(), "Your PC": self._own_keys(), "Windows": WINDOWS_KEYS}
        for title, keys in self.keys.items():
            card, inside = self._card(title)
            for shortcut, what in keys:
                row = Row(what)
                row.value.setText(shortcut)
                set_class(row.value, "ns-key")
                set_class(row, "ns-row ns-tight")
                inside.addWidget(row)
            if title == "Your PC":
                note = classed(QLabel("Add your own in shortcuts.txt.\nIt is in your settings folder."), "ns-small ns-note")
                inside.addWidget(note)
            inside.addStretch()
            columns.addWidget(card, 1)
        return body

    def _bar_keys(self) -> list[tuple[str, str]]:
        found = []
        for kind, options in on_the_bar():
            for binding in options.get("keybindings") or []:
                name = ACTION_NAMES.get((kind, binding.get("action")))
                if name:
                    found.append((pretty_keys(str(binding.get("keys", ""))), name))
        found.sort(key=lambda k: (not k[0].startswith("Windows"), k[1]))
        return found

    def _own_keys(self) -> list[tuple[str, str]]:
        found = []
        try:
            with open(os.path.join(get_config_dir(), "shortcuts.txt"), encoding="utf-8-sig") as file:
                for line in file:
                    match = re.match(r"\s*([^#=\s][^=]*?)\s*=\s*(.+?)(?:\s{2,}#\s*(.*?))?\s*$", line)
                    if match:
                        found.append((pretty_keys(match[1]), match[3] or match[2]))
        except OSError:
            pass
        return found

    # ---------------------------------------------------------------- buttons

    def flip(self, page: int) -> None:
        self.pages.setCurrentIndex(page)
        self.title.setText(PAGES[page])
        for i, button in enumerate(self.tabs):
            set_class(button, "ns-tint on" if i == page else "ns-tint")
        self.copy_button.setVisible(page in (0, 2))
        if page == 1:
            self.show_history()
        elif page == 2:
            self._show_details()
        self._summarise()

    def _set_look(self, value: float) -> None:
        write_opacity(value)
        self._show_switches()
        # The apps also know how to change the popups and their own windows
        apps = os.path.join(os.path.dirname(sys.executable), "nebula.exe")
        if os.path.exists(apps):
            subprocess.Popen([apps, "look", str(value)])

    def _test_speed(self) -> None:
        if not self.speed_button.isEnabled():
            return
        self.speed_button.setEnabled(False)
        self.speed_button.setText("Testing...")

        def run() -> None:
            try:
                answer = speed_test()
            except Exception:
                logging.debug("Speed test failed", exc_info=True)
                answer = None
            try:
                self.speed.emit(answer)
            except RuntimeError:
                pass  # the panel is gone

        threading.Thread(target=run, name="NebulaSpeed", daemon=True).start()

    def _show_speed(self, answer: float | None) -> None:
        self.speed_button.setEnabled(True)
        self.speed_button.setText(speed_text(answer) if answer else "Did not work")
        set_tooltip(self.speed_button, "Your download speed. Click to test again")

    def _show_details(self) -> None:
        for title, rows in pc_details(self.owner.live | self.live).items():
            inside = self.details[title]
            while inside.count() > 1:
                item = inside.takeAt(1)
                if item.widget():
                    item.widget().deleteLater()
            for name, value in rows:
                row = Row(name)
                inside.addWidget(row)  # first, or it would open as a window of its own
                row.set(value, room=38)
            inside.addStretch()

    def show_history(self) -> None:
        for key, (graph, now, words) in self.graphs.items():
            points = list(self.owner.history[key])
            graph.show_points(points)
            if not points:
                continue
            tell = speed_text if key in ("down", "up") else self.owner.heat_text if key == "heat" else lambda v: f"{v:.0f}%"
            now.setText(tell(points[-1]))
            words.setText(f"Highest {tell(max(points))}, average {tell(sum(points) / len(points))}")

    def pin(self) -> None:
        self.is_pinned = not self.is_pinned
        self.pin_button.setText(self.config.unpin_icon if self.is_pinned else self.config.pin_icon)
        set_class(self.pin_button, "ns-button pinned" if self.is_pinned else "ns-button")

    def _switch(self, name: str, value: int) -> None:
        if name == "Game":  # more than one value, so nebula.exe does it
            apps = os.path.join(os.path.dirname(sys.executable), "nebula.exe")
            if os.path.exists(apps):
                subprocess.Popen([apps, "do", "game"])
                for wait in (400, 1200, 2500):
                    QTimer.singleShot(wait, self._show_switches)
            return
        write_reg(name, value)  # the helper looks at these twice a second
        self._show_switches()

    def copy(self) -> None:
        if self.pages.currentIndex() == 2:
            found = pc_details(self.owner.live | self.live)
            self._put("\n\n".join("\n".join([title, *(f"{n.rstrip(':')}: {v}" for n, v in rows)]) for title, rows in found.items() if rows))
            return
        lines = ["Status of " + os.environ.get("COMPUTERNAME", "this PC") + ", " + time.strftime("%Y-%m-%d %H:%M"), self.summary.text(), ""]
        for key, name in (("cpu", "CPU"), ("gpu", "GPU"), ("memory", "RAM"), ("disk", "Disk C")):
            gauge, big, small = self.gauges[key]
            joint = " " if small.text().startswith(("of ", "free")) else ", "
            detail = joint.join(t for t in (big.text(), small.text()) if t)
            lines.append(f"{name}: {gauge._value:.0f}%" + (f" ({detail})" if detail else ""))
        rows = [*self.net.values(), None, *self.apps, None, *(r for b, r, _ in self.drives if not b.isHidden()), None, *self.devices.values(), None, *self.day.values()]
        for row in rows:
            if row is None:
                lines.append("")
            elif not row.isHidden():
                lines.append(f"{row.name.text().rstrip(':')}: {row.value.text()}")
        self._put("\n".join(lines))

    def _put(self, text: str) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard:
            clipboard.setText(text)
        self.copy_button.setText("\ue73e")
        QTimer.singleShot(1200, self._copied)

    def _copied(self) -> None:
        if is_valid_qobject(self):
            self.copy_button.setText("\ue8c8")

    # ---------------------------------------------------------------- filling in

    @override
    def showEvent(self, a0: Any) -> None:
        super().showEvent(a0)
        self.refresh()
        self._timer.start()

    @override
    def hideEvent(self, a0: Any) -> None:
        self._timer.stop()
        super().hideEvent(a0)

    def refresh(self) -> None:
        self.show_live()
        self._show_switches()
        for step in (self._show_sound, self._show_bluetooth, self._show_music, self._show_day):
            try:
                step()
            except Exception:
                logging.debug("Status panel: %s", step.__name__, exc_info=True)
        self._summarise()
        if not self._busy:
            self._busy = True
            threading.Thread(target=self._ask, name="NebulaStatus", daemon=True).start()

    def _ask(self) -> None:
        try:
            answer = self._probe.ask()
        finally:
            self._busy = False
        try:
            self.ready.emit(answer)
        except RuntimeError:
            pass  # the bar was reloaded in the meantime

    def show_live(self) -> None:
        cpu, memory, gpu = (self.owner.live.get(k) for k in ("cpu", "memory", "gpu"))
        if cpu:
            self._gauge("cpu", cpu.percent, f"{cpu.freq.current / 1000:.1f} GHz", f"{cpu.cores_physical} cores")
        if memory:
            v = memory.virtual if hasattr(memory, "virtual") else memory[0]
            self._gauge("memory", v.percent, size_text(v.used), f"of {size_text(v.total)}")
        if gpu:
            heat = ""
            if gpu.temp:
                heat = self.owner.heat_text(gpu.temp)
            used = f"{gpu.mem_used / GB:.1f} / {gpu.mem_total / GB:.0f} GB" if gpu.mem_total else ""
            self._gauge("gpu", gpu.utilization, heat or used, used if heat else "")
        self.live |= {"cpu": cpu, "memory": memory, "gpu": gpu}

    def _gauge(self, key: str, value: float, big: str, small: str) -> None:
        gauge, first, second = self.gauges[key]
        gauge.set_value(value)
        first.setText(big)
        second.setText(small)

    def _show_probe(self, answer: dict[str, Any]) -> None:
        self.live.update(answer)
        drives = answer.get("drives") or []
        for i, (box, row, bar) in enumerate(self.drives):
            box.setVisible(i < len(drives))
            if i < len(drives):
                letter, used, total = drives[i]
                percent = 100 * used / total
                row.name.setText(f"{letter}:")
                row.set(f"{size_text(total - used)} free", "bad" if percent >= 92 else "")
                bar.setValue(round(percent))
        for letter, used, total in drives[:1]:
            self._gauge("disk", 100 * used / total, size_text(total - used), "free")
        apps = answer.get("apps") or []
        for i, row in enumerate(self.apps):
            row.set(f"{apps[i][1]:.0f}%   {size_text(apps[i][2])}" if i < len(apps) else None)
            if i < len(apps):
                name = apps[i][0]
                row.name.setText(name if len(name) <= 18 else name[:17] + "\u2026")
        net = answer.get("internet") or {}
        self.net["down"].set(speed_text(net["down"]) if net.get("down") is not None else "\u2014")
        self.net["up"].set(speed_text(net["up"]) if net.get("up") is not None else "\u2014")
        ping = net.get("ping")
        self.net["ping"].set(f"{ping} ms" if ping else "No answer", "" if ping and ping < 100 else "bad")
        battery = answer.get("battery")
        if battery:
            state = "charging" if battery.is_charging else "plugged in" if battery.power_plugged else ""
            if not state and battery.time_remaining and 0 < battery.time_remaining < 48 * 3600:
                state = time_text(battery.time_remaining) + " left"
            low = battery.percent <= 20 and not battery.power_plugged
            self.devices["battery"].set(f"{battery.percent}%" + (f", {state}" if state else ""), "bad" if low else "")
        else:
            self.devices["battery"].set(None)
        try:
            self._show_network_name()
        except Exception:
            logging.debug("Status panel: no network name", exc_info=True)
        self._summarise()

    def _others(self, name: str) -> list[Any]:
        """Other widgets on the bar, which know some of the answers already."""
        return [w for w in QApplication.allWidgets() if type(w).__name__ == name]

    def _show_network_name(self) -> None:
        name = None
        for widget in self._others("WifiWidget")[:1]:
            wifi = getattr(widget, "_cached_wifi_info", None)
            name = "Cable" if getattr(widget, "_ethernet_active", False) else getattr(wifi, "name", None)
        self.net["name"].set(name or None)
        from core.widgets.services.traffic.traffic_manager import TrafficDataManager

        up, down = TrafficDataManager.get_today_totals("auto")
        self.net["today"].set(f"{size_text(down)} down" if self._others("TrafficWidget") else None)

    def _show_sound(self) -> None:
        from core.widgets.services.microphone.service import AudioInputService
        from core.widgets.services.volume.service import AudioOutputService

        for key, service, get, device in (
            ("volume", AudioOutputService(), "get_volume_interface", "get_speakers"),
            ("mic", AudioInputService(), "get_microphone_interface", None),
        ):
            level = getattr(service, get)()
            if level is None:
                self.devices[key].set("None")
                continue
            muted = level.GetMute() != 0
            self.devices[key].set("Muted" if muted else f"{round(level.GetMasterVolumeLevelScalar() * 100)}%", "bad" if muted else "")
            if device:
                current = getattr(service, device)()
                name = next((n for i, n in service.get_all_devices() if n and i == getattr(current, "id", None)), None)
                self.devices["output"].set(re.sub(r"\s*\(.*\)$", "", name) if name else None)

    def _show_bluetooth(self) -> None:
        row = self.devices["bluetooth"]
        if not self._others("BluetoothWidget"):
            row.set(None)
            return
        from core.widgets.services.bluetooth.bluetooth_managers import BluetoothManager

        manager = BluetoothManager._instance
        if manager is None or not manager.is_radio_on():
            row.set("Off")
            return
        names = [d.name for d in manager.devices() if d.connected]
        row.set("Nothing connected" if not names else names[0] if len(names) == 1 else f"{len(names)} connected")

    def _show_music(self) -> None:
        from core.widgets.services.media.media import WindowsMedia

        session = WindowsMedia().current_session if self._others("MediaWidget") else None
        self.devices["music"].set((session.title or None) if session and session.is_playing else None)

    def _file(self, name: str) -> list[Any]:
        try:
            with open(os.path.join(get_config_dir(), name), encoding="utf-8") as file:
                return list(json.load(file))
        except OSError, ValueError:
            return []

    def _show_day(self) -> None:
        weather = next((getattr(w, "_weather_data", None) for w in self._others("OpenMeteoWidget")), None)
        self.day["weather"].set(f"{weather['{temp}']}, {weather['{condition_text}']}" if weather and weather.get("{condition_text}") else None)
        notices = [getattr(w, "_notification_count", 0) for w in self._others("NotificationsWidget")]
        self.day["notices"].set((f"{notices[0]} new" if notices[0] else "None") if notices else None)
        tasks = [t for t in self._file("todo.json") if not t.get("completed")]
        self.day["todo"].set(f"{len(tasks)} to do" if tasks else "All done")
        self.day["notes"].set(str(len(self._file("notes.json"))))
        from core.widgets.services.update_check.service import UpdateCheckService
        from core.widgets.yasb.pomodoro import PomodoroWidget

        state = PomodoroWidget._shared_state
        if state["is_running"] and not state["is_paused"]:
            left = state["remaining_time"] or 0
            self.day["focus"].set(f"{'Break' if state['is_break'] else 'Work'}, {left // 60}:{left % 60:02d} left")
        else:
            self.day["focus"].set("Paused" if state["is_paused"] else "Not running")
        found = UpdateCheckService._instance._results if UpdateCheckService._instance else {}
        count = sum(int(r.get("count", 0)) for r in found.values())
        self.day["updates"].set((f"{count} waiting" if count else "Up to date") if found else None)
        bins = [getattr(w, "_bin_info", None) for w in self._others("RecycleBinWidget")]
        info = bins[0] if bins else None
        self.day["bin"].set((f"{info['num_items']} items, {size_text(info['size_bytes'])}" if info["num_items"] else "Empty") if info else None)

    def _show_switches(self) -> None:
        now = read_opacity()
        nearest = min(range(len(CLEARNESS)), key=lambda i: abs(CLEARNESS[i][0] - now))
        for i, button in enumerate(self.looks):
            set_class(button, "ns-tint on" if i == nearest else "ns-tint")
        for key, (button, default) in self.toggles.items():
            on = is_on(key, default)
            button.setText("On" if on else "Off")
            set_class(button, "ns-toggle on" if on else "ns-toggle")

    def _summarise(self) -> None:
        """One line on top that says whether something needs attention."""
        words = {
            1: "The last 5 minutes, also from before you opened this",
            2: "Copy it with the button on the right, for when someone asks for your specs",
            3: "They work in every app. Change the middle ones in shortcuts.txt",
            4: "Everything that changed in this taskbar",
        }.get(self.pages.currentIndex())
        if words:
            self.summary.setText(words)
            set_class(self.summary, "ns-summary")
            return
        wrong = problems(self.live)
        self.owner.show_alert(wrong)
        uptime = self.live.get("uptime")
        text = ".  ".join(wrong[:3]) if wrong else "Everything looks good"
        if uptime:
            text += f".  On for {time_text(uptime)}"
        self.summary.setText(text)
        set_class(self.summary, "ns-summary bad" if wrong else "ns-summary")


class MenuConfig(CustomBaseModel):
    blur: bool = True
    round_corners: bool = True
    round_corners_type: str = "normal"
    border_color: str = "None"
    alignment: str = "left"
    direction: str = "up"
    offset_top: int = 10
    offset_left: int = 0
    pin_icon: str = "\ue718"
    unpin_icon: str = "\ue77a"


class NebulaStatusCallbacks(CallbacksConfig):
    on_left: str = "toggle_menu"
    on_right: str = "toggle_shortcuts"


class NebulaStatusConfig(CustomBaseModel):
    label: str = "<span>\ue95e</span>"
    menu: MenuConfig = MenuConfig()
    callbacks: NebulaStatusCallbacks = NebulaStatusCallbacks()
    keybindings: list[KeybindingConfig] = []


class NebulaStatusWidget(BaseWidget):
    validation_schema = NebulaStatusConfig
    _checked = pyqtSignal(dict)

    def __init__(self, config: NebulaStatusConfig):
        super().__init__(class_name="status-widget")
        self.config = config
        self.live: dict[str, Any] = {}
        self.probe = Probe()
        # The same graphics card and the same degrees as the rest of the bar
        others = dict(reversed(on_the_bar()))
        self.gpu_index = int(others.get("gpu", {}).get("gpu_index", 0))
        self.metric = others.get("open_meteo", {}).get("units") == "metric"
        self.history: dict[str, deque[float]] = {k: deque(maxlen=POINTS) for k in ("cpu", "gpu", "memory", "heat", "down", "up")}
        self._net: tuple[float, int, int] | None = None
        self._checking = False
        self._popup: StatusPopup | None = None
        self._init_container()
        self.build_widget_label(config.label)
        self.register_callback("toggle_menu", lambda: self._toggle(0))
        self.register_callback("toggle_history", lambda: self._toggle(1))
        self.register_callback("toggle_shortcuts", lambda: self._toggle(3))
        self.callback_left = config.callbacks.on_left
        self.callback_right = config.callbacks.on_right
        self.callback_middle = config.callbacks.on_middle
        # After the other widgets, which share the same measurements
        QTimer.singleShot(1500, self._listen)
        self._checked.connect(self._on_check)
        self._sampler, self._checker = QTimer(self), QTimer(self)
        self._sampler.timeout.connect(self._sample)
        self._sampler.start(STEP * 1000)
        self._checker.timeout.connect(self._check)
        self._checker.start(60_000)
        QTimer.singleShot(12_000, self._check)

    def heat_text(self, celsius: float) -> str:
        return f"{celsius:.0f}\u00b0C" if self.metric else f"{celsius * 9 / 5 + 32:.0f}\u00b0F"

    def _sample(self) -> None:
        """One more point for every graph. Only reads what the rest of the bar has measured already."""
        cpu, memory, gpu = (self.live.get(k) for k in ("cpu", "memory", "gpu"))
        if cpu:
            self.history["cpu"].append(cpu.percent)
        if memory:
            self.history["memory"].append((memory.virtual if hasattr(memory, "virtual") else memory[0]).percent)
        if gpu:
            self.history["gpu"].append(gpu.utilization)
            if gpu.temp:
                self.history["heat"].append(gpu.temp)
        try:
            now, before = self.probe._net_now(), self._net
            self._net = now
            if before and now[0] > before[0]:
                for key, i in (("down", 1), ("up", 2)):
                    self.history[key].append(max(0, now[i] - before[i]) / (now[0] - before[0]))
        except Exception:
            logging.debug("Status panel: no internet numbers", exc_info=True)
        popup = self._popup
        if popup is not None and is_valid_qobject(popup) and popup.isVisible() and popup.pages.currentIndex() == 1:
            popup.show_history()

    def _check(self) -> None:
        """Once a minute, so the heart can turn red while the panel is closed."""
        if self._checking:
            return
        self._checking = True

        def run() -> None:
            try:
                answer = self.probe.ask(("drives", "battery"))
            finally:
                self._checking = False
            try:
                self._checked.emit(answer)
            except RuntimeError:
                pass  # the bar was reloaded in the meantime

        threading.Thread(target=run, name="NebulaCheck", daemon=True).start()

    def _on_check(self, answer: dict[str, Any]) -> None:
        self.live |= answer
        self.show_alert(problems(self.live))

    def show_alert(self, wrong: list[str]) -> None:
        for label in self._widgets:
            set_class(label, "icon alert" if wrong else "icon")
        set_tooltip(self, "\n".join(wrong) if wrong else "Status of your PC")

    def _listen(self) -> None:
        from core.widgets.services.cpu.cpu_api import CpuWorker
        from core.widgets.services.gpu.gpu_api import GpuWorker
        from core.widgets.services.memory.memory_api import MemoryWorker

        for key, kind in (("cpu", CpuWorker), ("memory", MemoryWorker), ("gpu", GpuWorker)):
            try:
                worker = kind.get_instance(2000)
                if key == "gpu":
                    worker.add_index(self.gpu_index)
                worker.data_ready.connect(getattr(self, "_on_" + key))
                if not worker.isRunning():
                    worker.start()
            except Exception:
                logging.exception("Status panel could not follow the %s", key)

    def _on_cpu(self, data: Any) -> None:
        self._keep("cpu", data)

    def _on_memory(self, data: Any) -> None:
        self._keep("memory", data)

    def _on_gpu(self, data: list[Any]) -> None:
        wanted = [g for g in data if g.gpu_index == self.gpu_index] or data
        if wanted:
            self._keep("gpu", wanted[0])

    def _keep(self, key: str, data: Any) -> None:
        self.live[key] = data
        if self._popup is not None and is_valid_qobject(self._popup) and self._popup.isVisible():
            self._popup.show_live()

    def _toggle(self, page: int) -> None:
        popup = self._popup if self._popup is not None and is_valid_qobject(self._popup) else None
        if popup is not None and popup.isVisible() and not popup._is_closing:
            if popup.pages.currentIndex() != page:
                popup.flip(page)
                return
            if popup.is_pinned:
                popup.pin()
            popup.hide_animated()
            return
        if popup is not None:
            popup.deleteLater()
        menu = self.config.menu
        self._popup = popup = StatusPopup(self, menu)
        if page:
            popup.flip(page)
        popup.adjustSize()
        popup.setPosition(alignment=menu.alignment, direction=menu.direction, offset_left=menu.offset_left, offset_top=menu.offset_top)
        popup.show()
        popup.activateWindow()
