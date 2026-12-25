"""What the bar is running on, straight from the source. `nebula doctor` and Settings > About this PC use this."""

import json
import os
import shutil
import socket
import struct
from typing import Any

from nebula_bar import native


def _version() -> str:
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "version.txt"), encoding="utf-8") as file:
            return file.read().strip()
    except OSError:
        return "?"


def niri_version() -> str:
    path = os.environ.get("NIRI_SOCKET")
    if not path:
        return ""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
            line.settimeout(2)
            line.connect(path)
            line.sendall(b'"Version"\n')
            data = b""
            while not data.endswith(b"\n") and (part := line.recv(4096)):
                data += part
        said = json.loads(data)
        ok = said.get("Ok", {})
        if isinstance(ok, dict):
            return str(ok.get("Version") or ok.get("version") or "")
        return str(ok)
    except (OSError, ValueError, TypeError):
        return ""


def wayland_globals() -> dict[str, int]:
    """The interfaces the running compositor offers, without loading Qt."""
    place = os.environ.get("WAYLAND_DISPLAY") or "wayland-0"
    path = place if place.startswith("/") else os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", place)
    line = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    line.settimeout(3)
    line.connect(path)
    rest = b""
    found: dict[str, int] = {}
    registry, sync = 2, 3

    def say(who: int, op: int, kinds: str = "", *values: Any) -> None:
        body = b""
        for kind, value in zip(kinds, values, strict=True):
            if kind == "s":
                text = str(value).encode() + b"\0"
                body += struct.pack("=I", len(text)) + text + b"\0" * (-len(text) % 4)
            else:
                body += struct.pack("=I", int(value))
        line.sendall(struct.pack("=II", who, (len(body) + 8) << 16 | op) + body)

    say(1, 1, "u", registry)  # wl_display.get_registry
    say(1, 0, "u", sync)  # wl_display.sync
    done = False
    while not done:
        part = line.recv(65536)
        if not part:
            break
        rest += part
        while len(rest) >= 8:
            who, much = struct.unpack_from("=II", rest)
            size, op = much >> 16, much & 0xFFFF
            if size < 8 or len(rest) < size:
                break
            body, rest = rest[8:size], rest[size:]
            if who == registry and op == 0:
                name = struct.unpack_from("=I", body, 0)[0]
                at = 4
                ln = struct.unpack_from("=I", body, at)[0]
                at += 4
                iface = body[at : at + ln].rstrip(b"\0").decode("utf-8", "replace")
                at += (ln + 3) & ~3
                ver = struct.unpack_from("=I", body, at)[0]
                found[iface] = ver
            elif who == sync and op == 0:
                done = True
    line.close()
    return found


def _niri_outputs() -> dict[str, Any]:
    path = os.environ.get("NIRI_SOCKET")
    if not path:
        return {}
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
            line.settimeout(2)
            line.connect(path)
            line.sendall(b'"Outputs"\n')
            data = b""
            while not data.endswith(b"\n") and (part := line.recv(65536)):
                data += part
        return dict(json.loads(data).get("Ok", {}).get("Outputs", {}))
    except (OSError, ValueError, TypeError):
        return {}


def _platform() -> str:
    from PyQt6.QtGui import QGuiApplication
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is not None:
        return str(QGuiApplication.platformName())
    return os.environ.get("QT_QPA_PLATFORM") or "auto"


def summary() -> list[tuple[str, str]]:
    """Short lines for Settings > About this PC."""
    from nebula_bar.desk import desk, session_name

    here = desk().name
    wire = getattr(desk(), "wire", None)
    errors = list(getattr(wire, "errors", []) or [])
    state = native.STATE
    layer = "yes" if getattr(desk(), "native_bar", False) else "no"
    if here == "niri":
        layer += f" ({state.get('surfaces', 0)} surface{'s' if state.get('surfaces') != 1 else ''})"
    if state.get("last_error"):
        layer += " - " + str(state["last_error"])
    elif errors:
        layer += " - " + errors[-1]
    renderer = state.get("renderer") if getattr(desk(), "native_bar", False) else _platform()
    popups = state.get("popup_renderer") if getattr(desk(), "native_bar", False) else _platform()
    return [
        ("Compositor", f"{session_name() or os.environ.get('XDG_CURRENT_DESKTOP') or here}" + (f" {niri_version()}" if niri_version() else "")),
        ("Bar renderer", str(renderer or "Qt Widgets")),
        ("Popups", str(popups or _platform())),
        ("Layer shell", layer),
    ]


def report() -> str:
    """The whole picture, for a terminal or a bug report."""
    from PyQt6.QtCore import PYQT_VERSION_STR, QT_VERSION_STR

    from nebula_bar import waybar
    from nebula_bar.desk import desk, session_name, wayland

    state = native.STATE
    app_running = False
    try:
        from PyQt6.QtWidgets import QApplication

        app_running = QApplication.instance() is not None
    except ImportError:
        pass
    here = desk() if app_running else None
    wire = getattr(here, "wire", None) if here is not None else None
    lines = [
        f"NebulaMapper Taskbar {_version()} - doctor",
        "",
        "Session",
        f"  Desktop: {session_name() or os.environ.get('XDG_CURRENT_DESKTOP') or 'unknown'}",
        f"  Session type: {os.environ.get('XDG_SESSION_TYPE') or ('wayland' if wayland() else 'x11')}",
        f"  niri: {niri_version() or ('socket ' + str(os.environ.get('NIRI_SOCKET', 'none')) if os.environ.get('NIRI_SOCKET') else 'not detected')}",
        f"  Wayland display: {os.environ.get('WAYLAND_DISPLAY') or 'none'}",
        f"  X11 display: {os.environ.get('DISPLAY') or 'none'}",
        f"  Qt: {QT_VERSION_STR} (PyQt {PYQT_VERSION_STR}), platform: {_platform()}",
        "",
        "Bar",
    ]
    if here is not None:
        lines.extend([
            f"  Our bar sees windows with: {here.name}",
            f"  Standalone bar on this desktop: {'yes' if here.own_bar else 'no'}",
            f"  Native layer-shell host: {'active' if state.get('active') else 'not active'}",
            f"  Renderer: {state.get('renderer') or ('Qt Widgets on ' + _platform())}",
            f"  Popups: {state.get('popup_renderer') if getattr(here, 'native_bar', False) else 'Qt windows on ' + _platform()}",
            f"  Layer-shell surfaces: {state.get('surfaces', 0)} (+ {state.get('popups', 0)} popup)",
            f"  Popup keyboard: {state.get('keyboard') or ('not needed' if not getattr(here, 'native_bar', False) else 'not ready')}",
        ])
        if getattr(here, "native_bar", False):
            lines.append("  Pointer forwarding: active")
        if state.get("last_error"):
            lines.append(f"  Last layer-shell error: {state['last_error']}")
        if wire is not None:
            connection = "closed" if getattr(wire, "closed", False) else "open"
            if getattr(wire, "closing", False):
                connection += " (bar closing)"
            reason = getattr(wire, "lost", "") or getattr(here, "lost_reason", "")
            lines.append(f"  Wayland connection: {connection}" + (f" - {reason}" if reason and connection != "open" else ""))
            reconnects = int(getattr(here, "reconnects", 0) or 0)
            if reconnects:
                lines.append(f"  Wayland reconnects: {reconnects}" + (f" (last loss: {getattr(here, 'lost_reason', '')})" if getattr(here, "lost_reason", "") else ""))
        errors = list(getattr(wire, "errors", []) or [])
        if errors:
            lines.append("  Protocol errors:")
            lines.extend("    " + one for one in errors[-5:])
        else:
            lines.append("  Protocol errors: none")
        fatal = getattr(wire, "fatal", "") if wire is not None else ""
        if fatal:
            lines.append(f"  Last protocol refusal: {fatal}")
        last_request = getattr(wire, "last_request", "") if wire is not None else ""
        if last_request and wire is not None and getattr(wire, "closed", False):
            lines.append(f"  Last request sent: {last_request}")
    else:
        lines.extend([
            "  (doctor is running on its own, not inside the bar; the live surface state is only known to the bar process)",
            f"  Native layer-shell host: {'active' if state.get('active') else 'starting on niri when the bar runs'}",
            "  Renderer: Qt Widgets into a Wayland wl_shm layer surface (niri); Qt Widgets on X11 elsewhere",
            f"  Last layer-shell error: {state.get('last_error') or 'none'}",
        ])
    if here is None:
        mode = "only Waybar" if waybar.in_use() else "our bar (when running)"
    else:
        mode = "only Waybar" if waybar.alone() else "our bar" if here.own_bar else "Waybar fallback"
    lines.extend([
        "",
        "Waybar (optional)",
        f"  Installed: {'yes' if waybar.there() else 'no'}",
        f"  Running: {'yes' if waybar.running(True) else 'no'}",
        f"  Our buttons on it: {'yes' if waybar.in_use() else 'no'}",
        f"  Bar mode: {mode}",
        "",
        "Wayland",
    ])  # fmt: skip
    try:
        globs = wayland_globals()
        want = (
            "wl_compositor", "wl_shm", "wl_seat", "wl_output", "zwlr_layer_shell_v1", "wp_viewporter",
            "wp_fractional_scale_manager_v1", "ext_workspace_manager_v1", "ext_foreign_toplevel_list_v1",
            "zwlr_foreign_toplevel_manager_v1",
        )  # fmt: skip
        for name in want:
            lines.append(f"  {name}: {'version ' + str(globs[name]) if name in globs else 'missing'}")
    except OSError as error:
        lines.append(f"  Cannot talk to Wayland: {error}")
    outputs = _niri_outputs()
    if outputs:
        lines.append("")
        lines.append("niri outputs")
        for name, one in outputs.items():
            logical = one.get("logical") or {}
            layers = [s.get("namespace") for s in one.get("layer_shell_surfaces") or []]
            lines.append(
                f"  {name}: {logical.get('width', '?')}x{logical.get('height', '?')} at {logical.get('x', '?')},{logical.get('y', '?')}"
                f" scale {one.get('scale', '?')} transform {one.get('transform', '?')} layers {layers or 'none'}"
            )
    lines.append("")
    lines.append("Helpers")
    for name in ("Xwayland", "xwayland-satellite", "grim", "wtype", "wl-copy", "wl-paste"):
        lines.append(f"  {name}: {'yes' if shutil.which(name) else 'no'}")
    return "\n".join(lines)
