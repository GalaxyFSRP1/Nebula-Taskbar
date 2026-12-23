"""Wi-Fi and cable through NetworkManager, Bluetooth through BlueZ."""

import logging
import re
import subprocess
import threading
import time
from typing import Any

from nebula_apps import win
from nebula_bar import bus

log = logging.getLogger("nebula")

# ------------------------------------------------ the network

NM, NM_PATH = "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager"


def _split(line: str) -> list[str]:
    """nmcli puts a backslash before a colon that belongs to a name."""
    return [p.replace("\\:", ":").replace("\\\\", "\\") for p in re.split(r"(?<!\\):", line)]


def has_wifi() -> bool:
    return any(_split(line)[1:2] == ["wifi"] for line in win.quiet("nmcli", "-t", "-f", "DEVICE,TYPE", "device", timeout=5).splitlines())


def wifi_on() -> bool:
    return win.quiet("nmcli", "-t", "radio", "wifi", timeout=5).strip() == "enabled"


def set_wifi(on: bool) -> None:
    win.works("nmcli", "radio", "wifi", "on" if on else "off", timeout=8)


def state() -> dict[str, Any]:
    """kind is wifi, cable, vpn or nothing. Fast, because the bar asks for it often."""
    try:
        line = bus.system()
        if not line.has(NM):
            return _plain_state()
        main = line.get(NM, NM_PATH, NM, "PrimaryConnection", "/")
        if main in ("/", None):
            return {"kind": "", "name": "", "strength": 0}
        facts = line.all(NM, main, NM + ".Connection.Active")
        kind = str(facts.get("Type", ""))
        found = {"kind": "wifi" if "wireless" in kind else "vpn" if "vpn" in kind or "wireguard" in kind else "cable", "name": str(facts.get("Id", "")), "strength": 100}
        if found["kind"] == "wifi" and facts.get("SpecificObject") not in (None, "/"):
            found["strength"] = int(line.get(NM, facts["SpecificObject"], NM + ".AccessPoint", "Strength", 60) or 0)
        return found
    except (bus.Gone, OSError):
        return _plain_state()


def _plain_state() -> dict[str, Any]:
    """Without NetworkManager: the card that has the way to the internet."""
    try:
        with open("/proc/net/route", encoding="utf-8") as file:
            for line in file.readlines()[1:]:
                parts = line.split()
                if parts[1] == "00000000":
                    import os

                    wifi = os.path.isdir(f"/sys/class/net/{parts[0]}/wireless")
                    return {"kind": "wifi" if wifi else "cable", "name": parts[0], "strength": 80}
    except OSError:
        pass
    return {"kind": "", "name": "", "strength": 0}


def networks(again: bool = False) -> list[dict[str, Any]]:
    """The Wi-Fi networks near you, the strongest first."""
    text = win.quiet("nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "yes" if again else "auto", timeout=25)
    known = {_split(line)[0] for line in win.quiet("nmcli", "-t", "-f", "NAME,TYPE", "connection", timeout=6).splitlines() if "wireless" in line}
    found: dict[str, dict[str, Any]] = {}
    for line in text.splitlines():
        parts = _split(line)
        if len(parts) < 4 or not parts[1]:
            continue
        one = {"name": parts[1], "strength": int(parts[2] or 0), "locked": parts[3] not in ("", "--"), "on": parts[0] == "*", "known": parts[1] in known, "company": "802.1X" in parts[3]}
        old = found.get(parts[1])
        if not old or one["on"] or (one["strength"] > old["strength"] and not old["on"]):
            found[parts[1]] = one
    return sorted(found.values(), key=lambda n: (not n["on"], -n["strength"]))


def join(name: str, password: str = "", known: bool = False) -> str:
    """Nothing when it worked, else what went wrong."""
    command = ["nmcli", "connection", "up", "id", name] if known and not password else ["nmcli", "device", "wifi", "connect", name]
    if password:
        # Not on the command line, where every program could read it
        command = ["nmcli", "--ask", "device", "wifi", "connect", name]
    try:
        done = subprocess.run(command, input=(password + "\n") if password else None, capture_output=True, text=True, timeout=45)
    except (OSError, subprocess.SubprocessError):
        return "It did not answer in time."
    if done.returncode == 0:
        return ""
    text = (done.stderr or done.stdout).lower()
    return "The password is not right." if "secrets" in text or "password" in text or "802-11-wireless-security" in text else "It could not connect."


def leave(name: str) -> None:
    win.works("nmcli", "connection", "down", "id", name, timeout=15)


def forget(name: str) -> None:
    win.works("nmcli", "connection", "delete", "id", name, timeout=15)


# ------------------------------------------------ Bluetooth

BLUEZ = "org.bluez"


def _things() -> dict[str, dict[str, Any]]:
    line = bus.system()
    if not line.has(BLUEZ):
        return {}
    return bus.plain(line.call(BLUEZ, "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")[0])


def _adapter(things: dict[str, dict[str, Any]]) -> str:
    return next((path for path, faces in things.items() if BLUEZ + ".Adapter1" in faces), "")


def blue_on() -> bool | None:
    """None when there is no Bluetooth."""
    try:
        things = _things()
        path = _adapter(things)
        return bool(things[path][BLUEZ + ".Adapter1"].get("Powered")) if path else None
    except (bus.Gone, OSError):
        return None


def set_blue(on: bool) -> None:
    try:
        if path := _adapter(_things()):
            if on:
                win.works("rfkill", "unblock", "bluetooth", timeout=4)
            bus.system().set(BLUEZ, path, BLUEZ + ".Adapter1", "Powered", "b", on)
    except (bus.Gone, OSError):
        log.warning("Bluetooth did not listen", exc_info=True)


def blue_devices() -> list[dict[str, Any]]:
    """path name kind paired on battery"""
    try:
        things = _things()
    except (bus.Gone, OSError):
        return []
    found = []
    for path, faces in things.items():
        facts = faces.get(BLUEZ + ".Device1")
        if not facts or not (facts.get("Name") or facts.get("Paired")):
            continue
        found.append(
            {
                "path": path,
                "name": str(facts.get("Alias") or facts.get("Name") or facts.get("Address")),
                "kind": str(facts.get("Icon") or ""),
                "paired": bool(facts.get("Paired")),
                "on": bool(facts.get("Connected")),
                "battery": (faces.get(BLUEZ + ".Battery1") or {}).get("Percentage"),
            }
        )
    return sorted(found, key=lambda d: (not d["on"], not d["paired"], d["name"].lower()))


def blue_do(path: str, what: str) -> str:
    """Connect, Disconnect, Pair or Remove. Nothing when it worked."""
    try:
        line = bus.system()
        if what == "Remove":
            line.call(BLUEZ, path.rsplit("/", 1)[0], BLUEZ + ".Adapter1", "RemoveDevice", "o", path)
            return ""
        if what == "Pair":
            _agent(line)
            line.call(BLUEZ, path, BLUEZ + ".Device1", "Pair", timeout=40)
            line.set(BLUEZ, path, BLUEZ + ".Device1", "Trusted", "b", True)
            what = "Connect"
        line.call(BLUEZ, path, BLUEZ + ".Device1", what, timeout=30)
        return ""
    except (bus.Gone, OSError) as error:
        log.info("Bluetooth: %s %s", what, error)
        return "It did not answer. Is it on, and near enough?"


_have_agent = False


def _agent(line: bus.Bus) -> None:
    """Says yes for things without a screen, like headphones. BlueZ asks us because you clicked Pair."""
    global _have_agent
    if _have_agent:
        return
    line.serve("/org/nebula/agent", "org.bluez.Agent1", Release=lambda _w: None, Cancel=lambda _w: None, RequestConfirmation=lambda _w, *_a: None, RequestAuthorization=lambda _w, *_a: None, AuthorizeService=lambda _w, *_a: None, RequestPinCode=lambda _w, _d: ("s", ("0000",)))
    line.call(BLUEZ, "/org/bluez", "org.bluez.AgentManager1", "RegisterAgent", "os", "/org/nebula/agent", "NoInputNoOutput")
    _have_agent = True


_scan: threading.Timer | None = None


def look_for(seconds: float = 20) -> None:
    """New devices show up in blue_devices while this is on."""

    def work() -> None:
        try:
            path = _adapter(_things())
            if not path:
                return
            bus.system().call(BLUEZ, path, BLUEZ + ".Adapter1", "StartDiscovery")
            time.sleep(seconds)
            bus.system().call(BLUEZ, path, BLUEZ + ".Adapter1", "StopDiscovery")
        except (bus.Gone, OSError):
            pass

    threading.Thread(target=work, daemon=True).start()
