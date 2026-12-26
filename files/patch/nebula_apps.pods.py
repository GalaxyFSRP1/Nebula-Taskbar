"""Pods: AirPods battery, listening modes and ear detection, using the librepods status file and librepods-ctl.

The status file is the one the Omarchy AirPods daemon (librepods) writes:
  $XDG_STATE_HOME/librepods/status.json (or ~/.local/state/librepods/status.json)
An absent file means the daemon is not running. Everything here is our own Python: the JSON schema is read
directly and actions call librepods-ctl when it is installed.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
from typing import Any

from PyQt6.QtCore import QFileSystemWatcher, QObject, QSize, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath
from PyQt6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLabel, QSlider, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import NebulaWindow, art, button, glyph_icon, label, look, mark, read_json, write_json, Switch

# ---- the librepods status model (same values as the Omarchy AirPods panel)

NOISE_OFF = 0
NOISE_ANC = 1
NOISE_TRANSPARENCY = 2
NOISE_ADAPTIVE = 3
NOISE_UNKNOWN = -1

LID_OPEN = 0
LID_CLOSED = 1
LID_UNKNOWN = 2

EAR_PAUSE_ONE_OUT = 0
EAR_PAUSE_BOTH_OUT = 1
EAR_DISABLED = 2
EAR_BEHAVIOR_COUNT = 3

SUPPORTED_SCHEMA = 1
LEVEL_UNKNOWN = -1
MAX_ERROR_CHARS = 140
ELIDED_ERROR_CHARS = 137
SETTLE_HOLD_MS = 4000
ACTION_STATUS_MS = 2400

DATA = "pods.json"
GLYPH_CHECK = "\ue73e"


def default_pod() -> dict[str, Any]:
    return {"level": LEVEL_UNKNOWN, "charging": False, "in_ear": False}


def default_status() -> dict[str, Any]:
    return {
        "ok": False,
        "last_error": "",
        "schema_version": 0,
        "schema_too_new": False,
        "connected": False,
        "device_name": "",
        "model_name": "",
        "is_pro_series": False,
        "is_headset": False,
        "supports_noise_off": True,
        "supports_noise_control": True,
        "supports_adaptive": False,
        "supports_conversational_awareness": False,
        "supports_one_bud_anc": False,
        "noise_mode": NOISE_UNKNOWN,
        "adaptive_noise_level": 0,
        "one_bud_anc": False,
        "conversational_awareness": False,
        "ear_detection_behavior": EAR_PAUSE_ONE_OUT,
        "lid_state": LID_UNKNOWN,
        "left": default_pod(),
        "right": default_pod(),
        "case_battery": {"level": LEVEL_UNKNOWN, "charging": False},
        "headset": {"level": LEVEL_UNKNOWN, "charging": False},
    }


def int_or(value: Any, fallback: int) -> int:
    """Like parseInt(value, 10), with a fallback instead of NaN."""
    if isinstance(value, bool):
        return fallback
    if isinstance(value, (int, float)):
        return int(value) if value == value and abs(value) != float("inf") else fallback
    if isinstance(value, str):
        found = re.match(r"^\s*([+-]?\d+)", value)
        if found:
            return int(found.group(1))
    return fallback


def bool_or(value: Any, fallback: bool, present: bool = True) -> bool:
    """An older daemon omits a key; that is not the same as false."""
    if not present:
        return fallback
    return value is True


def pod_from(raw: Any) -> dict[str, Any]:
    pod = default_pod()
    if not isinstance(raw, dict):
        return pod
    # available:false means the daemon has stopped hearing from this pod, so its details are stale too.
    if raw.get("available") is not True:
        return pod
    pod["level"] = int_or(raw.get("level"), LEVEL_UNKNOWN)
    pod["charging"] = raw.get("charging") is True
    pod["in_ear"] = raw.get("in_ear") is True
    return pod


def parse_status(raw: Any) -> dict[str, Any]:
    """Reads status.json text into the full shape, never throwing on bad or future files."""
    status = default_status()
    text = str(raw or "").strip()
    if text == "":
        status["last_error"] = "The librepods status file is empty"
        return status
    try:
        parsed = json.loads(text)
    except (ValueError, TypeError):
        status["last_error"] = "Could not read the librepods status file"
        return status
    if not isinstance(parsed, dict) or "schema_version" not in parsed:
        status["last_error"] = "The librepods status file carried no schema_version"
        return status

    status["schema_version"] = int_or(parsed.get("schema_version"), 0)
    if status["schema_version"] > SUPPORTED_SCHEMA:
        status["schema_too_new"] = True
        status["last_error"] = f"librepods speaks status schema {status['schema_version']}, this panel reads {SUPPORTED_SCHEMA}"
        return status

    status["ok"] = True
    status["connected"] = parsed.get("connected") is True
    status["device_name"] = str(parsed.get("device_name") or "")
    status["model_name"] = str(parsed.get("model_name") or "")
    status["is_pro_series"] = parsed.get("is_pro_series") is True
    # Older daemons send neither key, so this stays false and the pod rows keep drawing.
    status["is_headset"] = parsed.get("is_headset") is True
    # Older daemons omit this; every model before the Pro 3 had Off.
    status["supports_noise_off"] = parsed.get("supports_noise_off") is not False
    status["supports_noise_control"] = bool_or(parsed.get("supports_noise_control"), True, "supports_noise_control" in parsed)
    status["supports_adaptive"] = bool_or(parsed.get("supports_adaptive"), status["is_pro_series"], "supports_adaptive" in parsed)
    status["supports_conversational_awareness"] = bool_or(
        parsed.get("supports_conversational_awareness"), status["is_pro_series"], "supports_conversational_awareness" in parsed
    )
    status["supports_one_bud_anc"] = bool_or(parsed.get("supports_one_bud_anc"), status["is_pro_series"], "supports_one_bud_anc" in parsed)
    status["noise_mode"] = int_or(parsed.get("noise_mode"), NOISE_UNKNOWN)
    status["adaptive_noise_level"] = int_or(parsed.get("adaptive_noise_level"), 0)
    status["one_bud_anc"] = parsed.get("one_bud_anc_mode") is True
    status["conversational_awareness"] = parsed.get("conversational_awareness") is True
    status["ear_detection_behavior"] = int_or(parsed.get("ear_detection_behavior"), EAR_PAUSE_ONE_OUT)
    status["lid_state"] = int_or(parsed.get("lid_state"), LID_UNKNOWN)
    status["left"] = pod_from(parsed.get("left"))
    status["right"] = pod_from(parsed.get("right"))
    case_raw = pod_from(parsed.get("case"))
    status["case_battery"] = {"level": case_raw["level"], "charging": case_raw["charging"]}
    headset_raw = pod_from(parsed.get("headset"))
    status["headset"] = {"level": headset_raw["level"], "charging": headset_raw["charging"]}
    return status


def available_modes(has_noise_control: bool, has_off: bool, has_adaptive: bool) -> list[int]:
    """In the order the panel draws and the right-click cycle moves: Off, Transparency, Adaptive, ANC."""
    if not has_noise_control:
        return []
    modes: list[int] = []
    if has_off:
        modes.append(NOISE_OFF)
    modes.append(NOISE_TRANSPARENCY)
    if has_adaptive:
        modes.append(NOISE_ADAPTIVE)
    modes.append(NOISE_ANC)
    return modes


def noise_mode_name(mode: int) -> str:
    return {NOISE_OFF: "Off", NOISE_ANC: "Noise Cancellation", NOISE_TRANSPARENCY: "Transparency", NOISE_ADAPTIVE: "Adaptive"}.get(mode, "Unknown")


def noise_mode_verb(mode: int) -> str:
    verbs = ["noise:off", "noise:anc", "noise:transparency", "noise:adaptive"]
    return verbs[mode] if 0 <= mode < len(verbs) else ""


def ear_detection_verb(behavior: int) -> str:
    verbs = ["ear:one", "ear:both", "ear:off"]
    return verbs[behavior] if 0 <= behavior < len(verbs) else ""


def ear_detection_name(behavior: int) -> str:
    return {EAR_PAUSE_ONE_OUT: "Pause when one is out", EAR_PAUSE_BOTH_OUT: "Pause when both are out", EAR_DISABLED: "Never pause"}.get(behavior, "Unknown")


def level_text(level: int) -> str:
    return "--" if level == LEVEL_UNKNOWN else f"{level}%"


def level_fraction(level: int) -> float:
    if level == LEVEL_UNKNOWN:
        return 0.0
    return max(0, min(100, level)) / 100.0


def lid_text(lid_state: int) -> str:
    if lid_state == LID_OPEN:
        return "Open"
    if lid_state == LID_CLOSED:
        return "Closed"
    return ""


def pod_meta(pod: dict[str, Any], extra: str = "") -> str:
    if pod.get("charging"):
        return "Charging"
    if pod.get("in_ear"):
        return "In ear"
    return extra


def elide_error(text: Any) -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    return value[:ELIDED_ERROR_CHARS] + "…" if len(value) > MAX_ERROR_CHARS else value


# ---- where the status file is and how commands are run


def status_path() -> str:
    """$XDG_STATE_HOME/librepods/status.json, or ~/.local/state/librepods/status.json."""
    override = os.environ.get("NEBULA_PODS_STATUS")
    if override:
        return os.path.expanduser(override)
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(os.path.expanduser(base), "librepods", "status.json")


def find_ctl(configured: str = "") -> str:
    """The command used for librepods-ctl: a chosen command, NEBULA_PODS_CTL, PATH, or ~/.local/bin."""
    wanted = (configured or os.environ.get("NEBULA_PODS_CTL") or "").strip()
    if wanted:
        return wanted
    for name in ("librepods-ctl", "librepods-ctl.exe"):
        found = shutil.which(name)
        if found:
            return found
    local = os.path.expanduser("~/.local/bin/librepods-ctl")
    if os.path.isfile(local) and os.access(local, os.X_OK):
        return local
    return ""


def elapsed_hint(text: str) -> str:
    return elide_error(text) or "librepods-ctl rejected the command"


def run_control(verb: str, ctl: str = "") -> tuple[bool, str]:
    """Runs librepods-ctl <verb> and returns (ok, message). Safe to call from a worker thread."""
    command = find_ctl(ctl)
    if not command:
        return False, "librepods-ctl was not found. Install the Omarchy AirPods daemon (librepods) to change settings."
    try:
        parts = shlex.split(command, posix=(os.name != "nt"))
    except ValueError:
        parts = command.split()
    if not parts:
        return False, "librepods-ctl was not found. Install the Omarchy AirPods daemon (librepods) to change settings."
    extra: dict[str, Any] = {}
    if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        extra["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        done = subprocess.run([*parts, verb], capture_output=True, text=True, timeout=7, **extra)
    except FileNotFoundError:
        return False, f"{parts[0]} was not found. Check the librepods-ctl path."
    except subprocess.TimeoutExpired:
        return False, "librepods-ctl took too long to answer."
    except OSError as error:
        return False, f"Could not run librepods-ctl: {error}"
    if done.returncode != 0:
        return False, elapsed_hint(done.stderr or done.stdout or "librepods-ctl rejected the command")
    return True, ""


# ---- live state shared by the bar popup and the Pods app


class PodsState(QObject):
    """Watches status.json, holds the parsed status and runs librepods-ctl actions with optimistic holds."""

    changed = pyqtSignal()
    _ran = pyqtSignal(object)

    def __init__(self, parent: QObject | None = None, path: str = "", ctl: str = ""):
        super().__init__(parent)
        self._configured_path = path
        self.path = os.path.abspath(os.path.expanduser(path)) if path else status_path()
        self.ctl = ctl or os.environ.get("NEBULA_PODS_CTL") or ""
        self._ran.connect(self._after_run)
        self._busy = False
        self._queued: tuple[str, str, Any] | None = None
        self._pending_field = ""
        self._pending_value: Any = None
        self._missing = None
        self._signature: tuple[int, int] | None = None
        self._snap: tuple[Any, ...] | None = None
        self._reset()
        self._watcher = QFileSystemWatcher(self)
        self._watcher.fileChanged.connect(self._watched)
        self._watcher.directoryChanged.connect(self._watched)
        self._poll = QTimer(self)
        self._poll.setInterval(1400)
        self._poll.timeout.connect(self._polled)
        self._settle_timer = QTimer(self)
        self._settle_timer.setSingleShot(True)
        self._settle_timer.setInterval(SETTLE_HOLD_MS)
        self._settle_timer.timeout.connect(self._settled)
        self._action_timer = QTimer(self)
        self._action_timer.setSingleShot(True)
        self._action_timer.setInterval(ACTION_STATUS_MS)
        self._action_timer.timeout.connect(self._clear_action)
        self._rewatch()
        self.refresh(force=True)
        self._poll.start()

    # ---- status fields

    def _reset(self) -> None:
        status = default_status()
        self.daemon_reachable = False
        self.connected = False
        self.schema_unsupported = False
        self.last_error = ""
        self.action_status = ""
        self.device_name = ""
        self.model_name = ""
        self.is_pro_series = False
        self.is_headset = False
        self.supports_noise_off = True
        self.supports_noise_control = True
        self.supports_adaptive = False
        self.supports_conversational_awareness = False
        self.supports_one_bud_anc = False
        self.noise_mode = NOISE_UNKNOWN
        self.adaptive_noise_level = 0
        self.one_bud_anc = False
        self.conversational_awareness = False
        self.ear_detection_behavior = EAR_PAUSE_ONE_OUT
        self.lid_state = LID_UNKNOWN
        self.left = dict(status["left"])
        self.right = dict(status["right"])
        self.case_battery = dict(status["case_battery"])
        self.headset = dict(status["headset"])
        self._signature = None

    def _snapshot(self) -> tuple[Any, ...]:
        return (
            self.daemon_reachable, self.connected, self.schema_unsupported, self.last_error, self.action_status,
            self.device_name, self.model_name, self.is_pro_series, self.is_headset,
            self.supports_noise_off, self.supports_noise_control, self.supports_adaptive,
            self.supports_conversational_awareness, self.supports_one_bud_anc,
            self.noise_mode, self.adaptive_noise_level, self.one_bud_anc, self.conversational_awareness,
            self.ear_detection_behavior, self.lid_state,
            tuple(sorted(self.left.items())), tuple(sorted(self.right.items())),
            tuple(sorted(self.case_battery.items())), tuple(sorted(self.headset.items())),
        )  # fmt: skip

    def _notify(self) -> None:
        snap = self._snapshot()
        if snap == self._snap:
            return
        self._snap = snap
        self.changed.emit()

    @property
    def has_airpods(self) -> bool:
        return self.daemon_reachable and self.connected

    @property
    def has_battery(self) -> bool:
        if not self.daemon_reachable:
            return False
        if self.is_headset:
            return int(self.headset.get("level", LEVEL_UNKNOWN)) != LEVEL_UNKNOWN
        return any(int(pod.get("level", LEVEL_UNKNOWN)) != LEVEL_UNKNOWN for pod in (self.left, self.right, self.case_battery))

    def available_modes(self) -> list[int]:
        return available_modes(self.supports_noise_control, self.supports_noise_off, self.supports_adaptive)

    # ---- watching the file

    def set_path(self, path: str) -> None:
        self._configured_path = path
        wanted = os.path.abspath(os.path.expanduser(path)) if path else status_path()
        if wanted == self.path:
            self.refresh(force=True)
            return
        self._clear_pending()
        self.path = wanted
        self._missing = None
        self._snap = None
        self._reset()
        self._rewatch()
        self.refresh(force=True)
        self._notify()

    def _reset_path(self) -> None:
        self.set_path("")

    def _watch_files(self) -> None:
        folder = os.path.dirname(self.path) or "."
        try:
            if os.path.isdir(folder) and folder not in self._watcher.directories():
                self._watcher.addPath(folder)
            if os.path.isfile(self.path):
                if self.path not in self._watcher.files():
                    self._watcher.addPath(self.path)
            elif self.path in self._watcher.files():
                self._watcher.removePath(self.path)
        except (OSError, RuntimeError):
            pass

    def _rewatch(self) -> None:
        try:
            for old in [*self._watcher.files(), *self._watcher.directories()]:
                self._watcher.removePath(old)
        except (OSError, RuntimeError):
            pass
        self._watch_files()

    def _watched(self, *_: Any) -> None:
        # Editors and daemons replace the file, which drops it from the watcher.
        self._rewatch()
        self.refresh(force=True)

    def _polled(self) -> None:
        self.refresh()

    def refresh(self, force: bool = False) -> None:
        path = self.path
        try:
            info = os.stat(path)
            if not os.path.isfile(path):
                raise FileNotFoundError(path)
            signature = (int(info.st_mtime_ns), int(info.st_size))
        except OSError:
            self._signature = None
            if self._missing is not True:
                self._missing = True
                self._state_gone()
            else:
                self._rewatch()
            return
        self._missing = False
        if not force and signature == self._signature:
            return
        self._signature = signature
        try:
            with open(path, encoding="utf-8-sig") as file:
                raw = file.read()
        except OSError:
            self._missing = None
            self.refresh(force=True)
            return
        self.apply_line(raw)

    def apply_line(self, raw: str) -> None:
        status = parse_status(raw)
        if not status["ok"]:
            # A file we cannot read still proves the daemon is running and writing.
            self.daemon_reachable = True
            self.connected = False
            self.schema_unsupported = bool(status["schema_too_new"])
            self.last_error = str(status["last_error"])
            self._notify()
            return
        self.daemon_reachable = True
        self.schema_unsupported = False
        self.last_error = ""
        self.connected = status["connected"]
        self.device_name = status["device_name"]
        self.model_name = status["model_name"]
        self.is_pro_series = status["is_pro_series"]
        self.is_headset = status["is_headset"]
        self.supports_noise_off = status["supports_noise_off"]
        self.supports_noise_control = status["supports_noise_control"]
        self.supports_adaptive = status["supports_adaptive"]
        self.supports_conversational_awareness = status["supports_conversational_awareness"]
        self.supports_one_bud_anc = status["supports_one_bud_anc"]
        self.left = dict(status["left"])
        self.right = dict(status["right"])
        self.case_battery = dict(status["case_battery"])
        self.headset = dict(status["headset"])
        self.lid_state = status["lid_state"]
        self.noise_mode = self._settle("noise_mode", status["noise_mode"])
        self.adaptive_noise_level = self._settle("adaptive_noise_level", status["adaptive_noise_level"])
        self.one_bud_anc = self._settle("one_bud_anc", status["one_bud_anc"])
        self.conversational_awareness = self._settle("conversational_awareness", status["conversational_awareness"])
        self.ear_detection_behavior = self._settle("ear_detection_behavior", status["ear_detection_behavior"])
        self._notify()

    def _state_gone(self) -> None:
        self.daemon_reachable = False
        self.connected = False
        self.schema_unsupported = False
        self.last_error = ""
        self._clear_pending()
        self._notify()

    # ---- optimistic actions

    def _settle(self, field: str, reported: Any) -> Any:
        if self._pending_field != field:
            return reported
        if reported == self._pending_value:
            self._clear_pending()
            return reported
        return self._pending_value

    def _clear_pending(self) -> None:
        self._pending_field = ""
        self._pending_value = None
        self._settle_timer.stop()

    def _settled(self) -> None:
        self._clear_pending()
        self.refresh(force=True)

    def _clear_action(self) -> None:
        if self.action_status:
            self.action_status = ""
            self._notify()

    def _send(self, verb: str, field: str, optimistic: Any) -> None:
        if not verb:
            return
        if field:
            self._pending_field = field
            self._pending_value = optimistic
            setattr(self, field, optimistic)
            self._settle_timer.start()
        if self._busy:
            self._queued = (verb, field, optimistic)
            self._notify()
            return
        self._busy = True
        self._notify()
        ctl = self.ctl
        win.in_background(lambda: self._ran.emit(run_control(verb, ctl)))

    def _after_run(self, result: Any) -> None:
        ok, message = result if isinstance(result, tuple) and len(result) == 2 else (False, "librepods-ctl rejected the command")
        self._busy = False
        if not ok:
            self._clear_pending()
            self.refresh(force=True)
            self._queued = None
            self.action_status = elide_error(message) or "librepods-ctl rejected the command"
            self._action_timer.start()
        if self._queued is not None:
            verb, field, optimistic = self._queued
            self._queued = None
            self._send(verb, field, optimistic)
        else:
            self._notify()

    def set_noise_mode(self, mode: int) -> None:
        if mode not in self.available_modes():
            return
        self._send(noise_mode_verb(mode), "noise_mode", mode)

    def cycle_noise_mode(self) -> None:
        self.step_noise_mode(1)

    def step_noise_mode(self, step: int) -> None:
        if not self.has_airpods or not step:
            return
        modes = self.available_modes()
        if not modes:
            return
        if self.noise_mode in modes:
            at = modes.index(self.noise_mode)
            self.set_noise_mode(modes[(at + (1 if step > 0 else -1)) % len(modes)])
        else:
            # An unknown current mode has no next one, so start at the matching end instead of past it.
            self.set_noise_mode(modes[0] if step > 0 else modes[-1])

    def set_adaptive(self, level: Any) -> None:
        clamped = max(0, min(100, round(float(level))))
        self._send(f"adaptive:{clamped}", "adaptive_noise_level", clamped)

    def set_conversational_awareness(self, on: bool) -> None:
        self._send("ca:on" if on else "ca:off", "conversational_awareness", bool(on))

    def set_one_bud_anc(self, on: bool) -> None:
        self._send("onebud:on" if on else "onebud:off", "one_bud_anc", bool(on))

    def set_ear_detection(self, behavior: int) -> None:
        self._send(ear_detection_verb(behavior), "ear_detection_behavior", behavior)

    def cycle_ear_detection(self) -> None:
        self.set_ear_detection((self.ear_detection_behavior + 1) % EAR_BEHAVIOR_COUNT)

    def bar_level(self) -> int | None:
        """The battery number shown on the bar: headset, average of the pods, or the case."""
        if not self.daemon_reachable:
            return None
        if self.is_headset:
            level = int(self.headset.get("level", LEVEL_UNKNOWN))
            return level if level != LEVEL_UNKNOWN else None
        levels = [int(pod.get("level", LEVEL_UNKNOWN)) for pod in (self.left, self.right)]
        known = [level for level in levels if level != LEVEL_UNKNOWN]
        if known:
            return round(sum(known) / len(known))
        case = int(self.case_battery.get("level", LEVEL_UNKNOWN))
        return case if case != LEVEL_UNKNOWN else None


# ---- drawing pieces


class Meter(QWidget):
    """A small rounded battery track with a gradient fill."""

    def __init__(self, height: int = 9):
        super().__init__()
        self.level = LEVEL_UNKNOWN
        self.charging = False
        self.setFixedHeight(height)
        from PyQt6.QtWidgets import QSizePolicy

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_value(self, level: int, charging: bool) -> None:
        if level != self.level or charging != self.charging:
            self.level, self.charging = level, charging
            self.update()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        room = self.rect()
        radius = room.height() / 2
        track = QPainterPath()
        track.addRoundedRect(float(room.x()), float(room.y()), float(room.width()), float(room.height()), radius, radius)
        paint.fillPath(track, QColor(150, 175, 230, 62))
        fraction = level_fraction(self.level)
        if fraction <= 0:
            return
        wide = max(room.height(), room.width() * fraction)
        fill = QPainterPath()
        fill.addRoundedRect(float(room.x()), float(room.y()), wide, float(room.height()), radius, radius)
        if self.level != LEVEL_UNKNOWN and self.level <= 20 and not self.charging:
            paint.fillPath(fill, QColor("#ff6b81"))
        else:
            paint.fillPath(fill, look.gradient(room.x(), 0, room.x() + room.width(), 0))


class PodRow(QWidget):
    """One battery line: Left / Right / Case / Headphones."""

    def __init__(self, title: str):
        super().__init__()
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(10)
        words = QVBoxLayout()
        words.setSpacing(0)
        self.name = label(title, "title")
        self.note = label("", "dim")
        words.addWidget(self.name)
        words.addWidget(self.note)
        line.addLayout(words)
        self.meter = Meter()
        line.addWidget(self.meter, 1)
        self.level = label("--", "title")
        self.level.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.level.setFixedWidth(44)
        line.addWidget(self.level)

    def set_value(self, level: int, charging: bool, note: str) -> None:
        self.level.setText(level_text(level))
        self.note.setText(note)
        self.meter.set_value(level, charging)


def view_style() -> str:
    a = QColor(look.colors[0])
    soft = f"rgba({a.red()}, {a.green()}, {a.blue()}, "
    return f"""
QPushButton#line {{ background: transparent; border: 1px solid transparent; border-radius: 9px; text-align: left; padding: 7px 10px; font-weight: 400; font-size: 13px; }}
QPushButton#line:hover {{ background: {soft}0.18); }}
QPushButton#line[on="yes"] {{ background: {soft}0.26); border-color: {soft}0.50); font-weight: 700; }}
QPushButton#chip {{ background: transparent; border: 1px solid rgba({a.red()}, {a.green()}, {a.blue()}, 0.26); border-radius: 8px; padding: 5px 11px; font-weight: 400; font-size: 12px; }}
QPushButton#chip:hover {{ background: {soft}0.20); }}
"""


class PodsView(QWidget):
    """The battery, listening mode and ear-detection controls, used by both the bar popup and the app."""

    def __init__(self, state: PodsState, compact: bool = False, on_layout: Any = None, app_link: Any = None):
        super().__init__()
        self.state = state
        self.compact = compact
        self.on_layout = on_layout
        self._filling = False
        self.setStyleSheet(view_style())
        self._check_icon = glyph_icon(GLYPH_CHECK, 15, False)
        room = QVBoxLayout(self)
        room.setContentsMargins(0, 0, 0, 0)
        room.setSpacing(10)

        # ---- header
        hero = QWidget()
        top = QHBoxLayout(hero)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        self.big_icon = QLabel("\ue7f6")
        self.big_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.big_icon.setFixedWidth(46 if not compact else 38)
        top.addWidget(self.big_icon)
        names = QVBoxLayout()
        names.setSpacing(0)
        self.hero_title = label("AirPods", "big", True)
        self.hero_meta = label("", "dim", True)
        names.addWidget(self.hero_title)
        names.addWidget(self.hero_meta)
        top.addLayout(names, 1)
        self.refresh_button = button("Refresh", self.state.refresh, "", "Read the status file again")
        top.addWidget(self.refresh_button)
        room.addWidget(hero)

        self.notice = label("", "warn", True)
        self.notice.hide()
        room.addWidget(self.notice)

        # ---- battery
        self.battery_card = QFrame()
        self.battery_card.setObjectName("card")
        battery_box = QVBoxLayout(self.battery_card)
        battery_box.setContentsMargins(12, 10, 12, 10)
        battery_box.setSpacing(5)
        battery_box.addWidget(label("BATTERY", "dim"))
        self.rows = {
            "headset": PodRow("Headphones"),
            "left": PodRow("Left"),
            "right": PodRow("Right"),
            "case": PodRow("Case"),
        }
        for one in self.rows.values():
            one.hide()
            battery_box.addWidget(one)
        room.addWidget(self.battery_card)

        # ---- listening modes
        self.listen_card = QFrame()
        self.listen_card.setObjectName("card")
        listen_box = QVBoxLayout(self.listen_card)
        listen_box.setContentsMargins(12, 10, 12, 10)
        listen_box.setSpacing(4)
        listen_box.addWidget(label("LISTENING MODE", "dim"))
        self.mode_buttons: dict[int, Any] = {}
        order = (NOISE_OFF, NOISE_TRANSPARENCY, NOISE_ADAPTIVE, NOISE_ANC)
        for mode in order:
            made = button(noise_mode_name(mode), lambda m=mode: self.state.set_noise_mode(m), "line", noise_mode_name(mode))
            made.setIconSize(QSize(15, 15))
            made.hide()
            self.mode_buttons[mode] = made
            listen_box.addWidget(made)
        self.adapt_box = QWidget()
        adapt_line = QVBoxLayout(self.adapt_box)
        adapt_line.setContentsMargins(6, 4, 6, 2)
        adapt_line.setSpacing(2)
        adapt_head = QHBoxLayout()
        adapt_head.setSpacing(8)
        adapt_head.addWidget(label("Adaptive noise", "dim"))
        adapt_head.addStretch(1)
        self.adapt_value = label("0%", "title")
        adapt_head.addWidget(self.adapt_value)
        adapt_line.addLayout(adapt_head)
        self.adapt_slider = QSlider(Qt.Orientation.Horizontal)
        self.adapt_slider.setRange(0, 100)
        self.adapt_slider.setSingleStep(5)
        self.adapt_slider.setPageStep(5)
        self.adapt_slider.setTickInterval(25)
        self.adapt_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.adapt_slider.valueChanged.connect(self._adapt_moved)
        self.adapt_slider.sliderReleased.connect(self._adapt_released)
        adapt_line.addWidget(self.adapt_slider)
        self._adapt_wait = QTimer(self)
        self._adapt_wait.setSingleShot(True)
        self._adapt_wait.setInterval(230)
        self._adapt_wait.timeout.connect(self._adapt_send)
        self.adapt_box.hide()
        listen_box.addWidget(self.adapt_box)
        room.addWidget(self.listen_card)

        # ---- toggles
        self.options_card = QFrame()
        self.options_card.setObjectName("card")
        options_box = QVBoxLayout(self.options_card)
        options_box.setContentsMargins(12, 10, 12, 10)
        options_box.setSpacing(8)
        self.ca_row, self.ca_switch = self._toggle("Conversation Awareness", "Lower the volume when you start talking")
        self.onebud_row, self.onebud_switch = self._toggle("One-Bud ANC", "Keep noise cancellation on with one pod in")
        self.ca_switch.changed.connect(lambda on: self.state.set_conversational_awareness(on))
        self.onebud_switch.changed.connect(lambda on: self.state.set_one_bud_anc(on))
        options_box.addWidget(self.ca_row)
        options_box.addWidget(self.onebud_row)
        room.addWidget(self.options_card)

        # ---- ear detection
        self.ear_card = QFrame()
        self.ear_card.setObjectName("card")
        ear_line = QHBoxLayout(self.ear_card)
        ear_line.setContentsMargins(12, 9, 10, 9)
        ear_line.setSpacing(8)
        ear_line.addWidget(label("Ear detection", "title"))
        ear_line.addStretch(1)
        self.ear_button = button("", self.state.cycle_ear_detection, "chip", "Click to cycle ear detection")
        ear_line.addWidget(self.ear_button)
        room.addWidget(self.ear_card)

        # ---- guidance and footer
        self.guide = label("", "dim", True)
        self.guide.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.guide.hide()
        room.addWidget(self.guide)
        if app_link is not None:
            foot = QHBoxLayout()
            foot.addStretch(1)
            self.app_button = button("Open Pods app", app_link, "", "Battery and controls in their own window")
            foot.addWidget(self.app_button)
            foot.addStretch(1)
            room.addLayout(foot)
        self.state.changed.connect(self.look)
        self.look()

    def _toggle(self, title: str, caption: str) -> tuple[QWidget, Switch]:
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(10)
        words = QVBoxLayout()
        words.setSpacing(0)
        words.addWidget(label(title, "title"))
        words.addWidget(label(caption, "dim", True))
        line.addLayout(words, 1)
        flip = Switch(False)
        line.addWidget(flip)
        return row, flip

    def detach(self) -> None:
        try:
            self.state.changed.disconnect(self.look)
        except (TypeError, RuntimeError):
            pass

    def _adapt_moved(self, value: int) -> None:
        self.adapt_value.setText(f"{int(value)}%")
        if not self._filling:
            self._adapt_wait.start()

    def _adapt_released(self) -> None:
        if not self._filling:
            self._adapt_wait.stop()
            self._adapt_send()

    def _adapt_send(self) -> None:
        if not self._filling:
            self.state.set_adaptive(self.adapt_slider.value())

    def look(self) -> None:
        now = self.state
        self._filling = True
        try:
            reachable, airpods = now.daemon_reachable, now.has_airpods
            self.big_icon.setText("\ue95b" if now.is_headset else "\ue7f6")
            size = 34 if self.compact else 42
            tone = look.colors[0] if airpods else "rgba(147, 164, 200, 0.55)"
            self.big_icon.setStyleSheet(f"font-size: {size}px; color: {tone};")
            title = now.model_name or now.device_name or "AirPods"
            self.hero_title.setText(title)
            if now.schema_unsupported:
                meta = "Unsupported status schema"
            elif airpods:
                mode = noise_mode_name(now.noise_mode)
                meta = "Connected" + (f" · {mode}" if mode != "Unknown" else "")
            elif reachable:
                meta = "Not connected"
            else:
                meta = "librepods is not running"
            self.hero_meta.setText(meta)
            self.notice_text = now.action_status or (now.last_error if reachable else "")
            self.notice.setText(self.notice_text)
            self.notice.setVisible(bool(self.notice_text))

            # Battery card: a Max has one battery and no case.
            has_battery = now.has_battery
            self.battery_card.setVisible(has_battery)
            for key, row in self.rows.items():
                row.setVisible(False)
            if has_battery:
                if now.is_headset:
                    head = now.headset
                    row = self.rows["headset"]
                    row.setVisible(True)
                    row.set_value(int(head.get("level", LEVEL_UNKNOWN)), bool(head.get("charging")), pod_meta({"charging": head.get("charging")}))
                else:
                    for key, title_name in (("left", "Left"), ("right", "Right"), ("case", "Case")):
                        pod = now.case_battery if key == "case" else getattr(now, key)
                        row = self.rows[key]
                        row.setVisible(True)
                        extra = lid_text(now.lid_state) if key == "case" else ""
                        meta_note = pod_meta(pod, extra) if key != "case" else ("Charging" if pod.get("charging") else extra)
                        row.name.setText(title_name)
                        row.set_value(int(pod.get("level", LEVEL_UNKNOWN)), bool(pod.get("charging")), meta_note)

            # Listening modes: only the ones this model actually has.
            modes = now.available_modes() if airpods else []
            self.listen_card.setVisible(bool(modes))
            for mode, made in self.mode_buttons.items():
                on = mode in modes
                made.setVisible(on)
                current = on and now.noise_mode == mode
                made.setText(noise_mode_name(mode))
                made.setIcon(self._check_icon if current else QIcon())
                mark(made, current)
            adaptive_visible = airpods and now.supports_adaptive and now.noise_mode == NOISE_ADAPTIVE
            self.adapt_box.setVisible(adaptive_visible)
            if adaptive_visible:
                level = max(0, min(100, int(now.adaptive_noise_level)))
                self.adapt_slider.blockSignals(True)
                if not self.adapt_slider.isSliderDown():
                    self.adapt_slider.setValue(level)
                self.adapt_slider.blockSignals(False)
                self.adapt_value.setText(f"{level}%")

            # Conversation Awareness and One-Bud ANC are separate capabilities.
            ca_visible = airpods and now.supports_conversational_awareness
            one_visible = airpods and now.supports_one_bud_anc
            self.options_card.setVisible(ca_visible or one_visible)
            self.ca_row.setVisible(ca_visible)
            self.onebud_row.setVisible(one_visible)
            if ca_visible and self.ca_switch.on != now.conversational_awareness:
                self.ca_switch.set(now.conversational_awareness)
            if one_visible and self.onebud_switch.on != now.one_bud_anc:
                self.onebud_switch.set(now.one_bud_anc)

            self.ear_card.setVisible(airpods)
            self.ear_button.setText(ear_detection_name(now.ear_detection_behavior))

            guidance = (not airpods) and (not has_battery) and (not now.schema_unsupported)
            self.guide.setVisible(guidance)
            if guidance:
                self.guide.setText(
                    "Open the case or connect your AirPods to see battery and listening controls."
                    if reachable
                    else "Start the librepods daemon (the Omarchy AirPods daemon) to see battery and listening controls."
                )
            self.updateGeometry()
        finally:
            self._filling = False
        if callable(self.on_layout):
            self.on_layout()


# ---- the Pods app window (Windows and Linux)


class Pods(NebulaWindow):
    app_name, app_code = "Pods", "\ue7f6"

    def __init__(self, rest: str = ""):
        super().__init__("Pods", (760, 730), (560, 520))
        self.setAcceptDrops(True)
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        saved_path = str(saved.get("path") or "")
        saved_ctl = str(saved.get("ctl") or "")
        if rest and os.path.isfile(rest.strip()):
            saved_path = rest.strip()
        self.state = PodsState(self, path=saved_path, ctl=saved_ctl)
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Pods", "h2"))
        top.addWidget(label("AirPods battery and listening modes through librepods", "dim"))
        top.addStretch(1)
        top.addWidget(button("Choose status file", self._choose, "", "Read another librepods status.json"))
        top.addWidget(button("Auto", self._auto, "", "Use the default librepods status file"))
        room.addLayout(top)

        self.source = label("", "dim", True)
        room.addWidget(self.source)
        self.view = PodsView(self.state, compact=False, app_link=None)
        room.addWidget(self.view, 1)
        self.foot = label("", "dim", True)
        room.addWidget(self.foot)
        self.body.addLayout(room, 1)
        self.state.changed.connect(self._source_look)
        self._source_look()
        self.setAcceptDrops(True)

    def _source_look(self) -> None:
        ctl = find_ctl(self.state.ctl)
        reachable = "librepods is running" if self.state.daemon_reachable else "no status file yet"
        self.source.setText(f"Status file: {self.state.path}  ·  {reachable}")
        if ctl:
            self.foot.setText(f"Settings run through {ctl}. Changes show straight away, then settle with the daemon.")
        else:
            self.foot.setText(
                "Reading battery works as soon as that file exists. Changing settings needs librepods-ctl on PATH, "
                "or set NEBULA_PODS_CTL (for example: wsl librepods-ctl)."
            )

    def _save(self) -> None:
        write_json(art(DATA), {"path": self._configured(), "ctl": self.state.ctl})

    def _configured(self) -> str:
        return os.path.abspath(os.path.expanduser(self.state.path)) if self.state._configured_path else ""

    def _choose(self) -> None:
        start = os.path.dirname(self.state.path) if os.path.isdir(os.path.dirname(self.state.path)) else os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(self, "Choose the librepods status file", start, "JSON files (*.json);;All files (*)")
        if not path:
            return
        self.state.set_path(path)
        self._save()

    def _auto(self) -> None:
        self.state.set_path("")
        self._save()

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()

    def dropEvent(self, a0: Any) -> None:
        for url in a0.mimeData().urls():
            path = url.toLocalFile()
            if path and os.path.isfile(path):
                self.state.set_path(path)
                self._save()
                break
