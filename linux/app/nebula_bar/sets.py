"""What the settings do on Linux: the same names as in nebula_apps/winset.py, with the tools every distro has."""

import json
import os
import re
import shutil
import subprocess
from typing import Any

from nebula_apps import win
from nebula_bar import net

REFUSED = "It did not work. This needs your password."
wifi_leave, wifi_forget = net.leave, net.forget


def said(*command: str, timeout: float = 60, text: str | None = None) -> str:
    """Runs something. Empty when it worked, else its last words."""
    try:
        done = subprocess.run(command, input=text, capture_output=True, text=True, errors="replace", timeout=timeout, env=os.environ | {"LC_ALL": "C.UTF-8"}, **({} if text is not None else {"stdin": subprocess.DEVNULL}))
    except FileNotFoundError:
        return f"{command[0]} is not installed."
    except (OSError, subprocess.SubprocessError):
        return "It did not answer in time."
    if done.returncode == 0:
        return ""
    words = (done.stderr or done.stdout).strip().split("\n")[-1]
    return "Nothing was changed, because you did not allow it." if "not authorized" in words.lower() or "dismissed" in words.lower() else words[:200] or "It did not work."


def admin(*command: str, timeout: float = 600) -> str:
    """The same as root. The desktop asks for your password."""
    return said("pkexec", *command, timeout=timeout) if shutil.which("pkexec") else "pkexec is not installed, so nobody can ask for your password."


# ------------------------------------------------ Wi-Fi


def wifi_list(again: bool = False) -> tuple[list[dict[str, Any]], str]:
    if not shutil.which("nmcli"):
        return [], "This needs NetworkManager."
    if not net.has_wifi():
        return [], "There is no Wi-Fi in this PC."
    if not net.wifi_on():
        return [], "Wi-Fi is off."
    auto = {net._split(line)[0]: net._split(line)[-1] == "yes" for line in win.quiet("nmcli", "-t", "-f", "NAME,AUTOCONNECT", "connection", timeout=6).splitlines()}
    return [n | {"auto": auto.get(n["name"], True), "hidden": False} for n in net.networks(again)], ""


def wifi_join(name: str, password: str = "", known: bool = False, hidden: bool = False) -> str:
    if hidden:
        extra = ["password", password] if password else []
        return said("nmcli", "device", "wifi", "connect", name, *extra, "hidden", "yes")
    return net.join(name, password, known)


def wifi_auto(name: str, on: bool) -> None:
    said("nmcli", "connection", "modify", "id", name, "connection.autoconnect", "yes" if on else "no")


def wifi_saved() -> list[str]:
    return sorted((net._split(line)[0] for line in win.quiet("nmcli", "-t", "-f", "NAME,TYPE", "connection", timeout=6).splitlines() if "wireless" in line), key=str.lower)


def wifi_password(name: str) -> str | None:
    kind = win.quiet("nmcli", "-g", "802-11-wireless-security.key-mgmt", "connection", "show", "id", name, timeout=8).strip()
    if not kind:
        return ""
    return win.quiet("nmcli", "-s", "-g", "802-11-wireless-security.psk", "connection", "show", "id", name, timeout=20).strip() or None


# ------------------------------------------------ Bluetooth


def blue_list(new: bool = False) -> list[dict[str, Any]]:
    if new:
        import time

        net.look_for(12)
        time.sleep(8)
    return [d | {"id": d["path"], "audio": True, "kind": d["kind"]} for d in net.blue_devices() if d["paired"] != new]


def blue_do(one: dict[str, Any], what: str) -> str:
    return net.blue_do(one["path"], what)


# ------------------------------------------------ printers


def printers() -> list[dict[str, Any]]:
    if not shutil.which("lpstat"):
        return []
    first = win.quiet("lpstat", "-d", timeout=8).rsplit(":", 1)[-1].strip()
    waiting = win.quiet("lpstat", "-o", timeout=8).splitlines()
    found = []
    for line in win.quiet("lpstat", "-p", timeout=8).splitlines():
        if match := re.match(r"printer (\S+) (.*)", line):
            many = sum(job.startswith(match[1] + "-") for job in waiting)
            found.append({"name": match[1], "on": match[1] == first, "text": "   ".join(t for t in ("Off" if "disabled" in match[2] else "Ready" if "idle" in match[2] else "Printing", f"{many} waiting" if many else "") if t)})
    return found


def printer_do(name: str, what: str) -> str:
    if what == "use":
        return said("lpoptions", "-d", name)
    if what == "test":
        page = next((p for p in ("/usr/share/cups/data/testprint", "/usr/share/cups/data/default-testpage.pdf") if os.path.exists(p)), "")
        return said("lp", "-d", name, page) if page else said("lp", "-d", name, "-", text="NebulaMapper test page\n\nIt prints.\n")
    if what == "clear":
        return said("cancel", "-a", name)
    return said("lpadmin", "-x", name) and admin("lpadmin", "-x", name)


def add_printer() -> None:
    for name in ("system-config-printer", "hp-setup"):
        if shutil.which(name):
            win.start([name])
            return
    win.open_it("http://localhost:631/admin")  # CUPS has its own page for it, on this PC


# ------------------------------------------------ the network


DNS = [("Automatic", ""), ("Cloudflare, fast", "1.1.1.1 1.0.0.1"), ("Google", "8.8.8.8 8.8.4.4"), ("Quad9, blocks bad sites", "9.9.9.9 149.112.112.112"), ("AdGuard, blocks ads", "94.140.14.14 94.140.15.15"), ("Cloudflare for families", "1.1.1.3 1.0.0.3")]


def _active() -> dict[str, str]:
    """The connection of each device that has one."""
    rows = [net._split(line) for line in win.quiet("nmcli", "-t", "-f", "DEVICE,NAME", "connection", "show", "--active", timeout=6).splitlines()]
    return {r[0]: r[1] for r in rows if len(r) > 1}


def adapters() -> list[dict[str, Any]]:
    found, active = [], _active()
    for line in win.quiet("nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "device", timeout=6).splitlines():
        name, kind, state = (net._split(line) + ["", ""])[:3]
        if kind not in ("wifi", "ethernet"):
            continue
        facts = dict(net._split(row)[:2] for row in win.quiet("nmcli", "-t", "-f", "GENERAL.HWADDR,IP4.ADDRESS,IP4.DNS", "device", "show", name, timeout=6).splitlines() if ":" in row)
        one = active.get(name, "")
        fixed = " ".join(re.split(r"[ ,]+", win.quiet("nmcli", "-g", "ipv4.dns", "connection", "show", "id", one, timeout=6).strip())) if one else ""
        try:
            with open(f"/sys/class/net/{name}/speed", encoding="utf-8") as file:
                speed = int(file.read())
        except (OSError, ValueError):
            speed = 0
        found.append({"name": name, "title": "Wi-Fi" if kind == "wifi" else "Cable", "up": state == "connected", "off": state == "disconnected", "speed": f"{speed} Mbps" if speed > 0 else "", "mac": facts.get("GENERAL.HWADDR", ""), "address": facts.get("IP4.ADDRESS[1]", "").split("/")[0], "dns": fixed, "now": facts.get("IP4.DNS[1]", ""), "trust": None, "net": one})
    return found


def set_dns(name: str, servers: str) -> str:
    one = _active().get(name)
    if not one:
        return "It is not connected."
    many = [s for s in re.split(r"[ ,;]+", servers.strip()) if re.fullmatch(r"[0-9.]+", s)]
    if servers.strip() and not many:
        return "Write the numbers of the server, like 1.1.1.1"
    return said("nmcli", "connection", "modify", "id", one, "ipv4.dns", " ".join(many), "ipv4.ignore-auto-dns", "yes" if many else "no") or said("nmcli", "connection", "up", "id", one)


def set_adapter(name: str, on: bool) -> str:
    return said("nmcli", "device", "connect" if on else "disconnect", name)


def new_address() -> str:
    bad = [said("nmcli", "connection", "up", "id", one) for one in _active().values() if one != "lo"]
    return next((b for b in bad if b), "")


VPN_KINDS = [("From a file: OpenVPN", "openvpn"), ("From a file: WireGuard", "wireguard")]


def vpns() -> list[dict[str, Any]]:
    rows = [net._split(line) for line in win.quiet("nmcli", "-t", "-f", "NAME,TYPE,ACTIVE", "connection", timeout=6).splitlines()]
    return [{"name": r[0], "server": "", "kind": r[1], "on": r[2] == "yes"} for r in rows if len(r) > 2 and r[1] in ("vpn", "wireguard")]


def vpn_do(name: str, what: str) -> str:
    return said("nmcli", "connection", {"on": "up", "off": "down"}.get(what, "delete"), "id", name)


def vpn_add(name: str, server: str, kind: str, secret: str = "") -> str:
    return said("nmcli", "connection", "import", "type", kind, "file", server)


_PROXY = "org.gnome.system.proxy"


def proxy() -> dict[str, str] | None:
    mode = win.setting(_PROXY, "mode")
    if mode is None:
        return None
    host, port = win.setting(_PROXY + ".http", "host") or "", win.setting(_PROXY + ".http", "port") or 0
    return {"mode": {"manual": "manual", "auto": "script"}.get(mode, "off"), "server": f"{host}:{port}" if host else "", "script": str(win.setting(_PROXY, "autoconfig-url") or ""), "not": ""}


def set_proxy(mode: str, server: str = "", script: str = "", but: str = "") -> str:
    host, _, port = server.rpartition(":") if ":" in server else (server, "", "8080")
    if mode == "manual":
        if not host or not port.isdigit():
            return "Write it like 192.168.0.1:8080"
        for kind in ("http", "https"):
            win.set_setting(f"{_PROXY}.{kind}", "host", host)
            win.set_setting(f"{_PROXY}.{kind}", "port", int(port))
    if script:
        win.set_setting(_PROXY, "autoconfig-url", script)
    win.set_setting(_PROXY, "mode", {"manual": "manual", "script": "auto"}.get(mode, "none"))
    return ""


def hotspot() -> dict[str, Any] | None:
    if not shutil.which("nmcli") or not net.has_wifi():
        return None
    there = "Hotspot" in wifi_saved()
    name = win.quiet("nmcli", "-g", "802-11-wireless.ssid", "connection", "show", "id", "Hotspot", timeout=6).strip() if there else os.uname().nodename
    return {"on": "Hotspot" in _active().values(), "name": name, "password": (wifi_password("Hotspot") or "") if there else "", "many": 0}


def set_hotspot(on: bool) -> str:
    if not on:
        return said("nmcli", "connection", "down", "id", "Hotspot")
    return said("nmcli", "connection", "up", "id", "Hotspot") if "Hotspot" in wifi_saved() else said("nmcli", "device", "wifi", "hotspot")


def name_hotspot(name: str, password: str) -> str:
    if len(password) < 8:
        return "The password needs at least 8 letters."
    if "Hotspot" not in wifi_saved():
        return said("nmcli", "device", "wifi", "hotspot", "ssid", name, "password", password)
    return said("nmcli", "connection", "modify", "id", "Hotspot", "802-11-wireless.ssid", name, "802-11-wireless-security.key-mgmt", "wpa-psk", "802-11-wireless-security.psk", password)


# ------------------------------------------------ time


def zones() -> list[tuple[str, str]]:
    return [(name.replace("_", " "), name) for name in win.quiet("timedatectl", "list-timezones", timeout=10).split()]


def zone() -> str:
    found = win.quiet("timedatectl", "show", "-p", "Timezone", "--value", timeout=6).strip()
    return found or os.path.realpath("/etc/localtime").split("zoneinfo/")[-1]


def set_zone(key: str) -> str:
    return said("timedatectl", "set-timezone", key, timeout=90)


def auto_time() -> bool:
    return win.quiet("timedatectl", "show", "-p", "NTP", "--value", timeout=6).strip() == "yes"


def set_auto_time(on: bool) -> str:
    return said("timedatectl", "set-ntp", "true" if on else "false", timeout=90)


def set_clock(text: str) -> str:
    return said("timedatectl", "set-time", text + ":00", timeout=90)


# ------------------------------------------------ battery, drives, this PC


def has_battery() -> bool:
    import psutil

    return psutil.sensors_battery() is not None


def battery() -> list[tuple[str, str]]:
    from nebula_apps.set_page import battery_words

    base = "/sys/class/power_supply"
    for name in sorted(os.listdir(base)) if os.path.isdir(base) else []:

        def read(what: str, name: str = name) -> str:
            try:
                with open(f"{base}/{name}/{what}", encoding="utf-8") as file:
                    return file.read().strip()
            except OSError:
                return ""

        if read("type") == "Battery" and read("scope") != "Device":
            volts = int(read("voltage_min_design") or 0) / 1e6
            full = int(read("energy_full") or 0) / 1e6 or int(read("charge_full") or 0) / 1e6 * volts
            first = int(read("energy_full_design") or 0) / 1e6 or int(read("charge_full_design") or 0) / 1e6 * volts
            return battery_words(full, first, int(read("cycle_count") or 0), f"{read('manufacturer')} {read('model_name')}".strip())
    return battery_words(0, 0, 0)


def disks() -> list[dict[str, str]]:
    try:
        found = json.loads(win.quiet("lsblk", "-J", "-d", "-b", "-o", "NAME,MODEL,SIZE,ROTA,TRAN,TYPE", timeout=8) or "{}").get("blockdevices", [])
    except ValueError:
        return []
    out = []
    for one in found:
        if one.get("type") == "disk" and not str(one.get("name")).startswith(("zram", "ram")):
            health = win.quiet("udisksctl", "info", "-b", f"/dev/{one['name']}", timeout=6) if shutil.which("udisksctl") else ""
            bad = "SmartFailing:           true" in health
            out.append({"name": str(one.get("model") or one["name"]).strip(), "text": "   ".join(t for t in ("Hard drive" if one.get("rota") in (True, "1") else "SSD", str(one.get("tran") or "").upper(), f"{int(one.get('size') or 0) / 1000**3:.0f} GB") if t), "good": not bad, "state": "Broken. Save your files now" if bad else ""})
    return out


def rename_pc(name: str) -> str:
    return said("hostnamectl", "set-hostname", name, timeout=90) if re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", name) else "Letters, numbers and dashes."


def services() -> list[dict[str, Any]]:
    on = {line.split()[0] for line in win.quiet("systemctl", "list-units", "--type=service", "--state=running", "--plain", "--no-legend", timeout=10).splitlines() if line.split()}
    found = []
    for line in win.quiet("systemctl", "list-unit-files", "--type=service", "--plain", "--no-legend", timeout=15).splitlines():
        parts = line.split()
        if len(parts) > 1 and "@" not in parts[0] and parts[1] in ("enabled", "disabled"):
            found.append({"name": parts[0], "title": parts[0].removesuffix(".service"), "on": parts[0] in on, "start": "Auto" if parts[1] == "enabled" else "Disabled"})
    return found


def service_do(name: str, what: str) -> str:
    return said("systemctl", {"start": "start", "stop": "stop", "again": "restart", "Auto": "enable", "Disabled": "disable", "Manual": "disable"}[what], name, timeout=120)


def problems() -> list[dict[str, str]]:
    seen: dict[tuple[str, str], dict[str, Any]] = {}
    for line in win.quiet("journalctl", "-p", "3", "--since", "-3 days", "-o", "json", "-n", "600", "--no-pager", timeout=20).splitlines():
        try:
            one = json.loads(line)
        except ValueError:
            continue
        text, who = one.get("MESSAGE"), str(one.get("SYSLOG_IDENTIFIER") or one.get("_COMM") or "System")
        if not isinstance(text, str):
            continue
        import time

        key = (who, re.sub(r"\d+", "", text)[:80])
        old = seen.setdefault(key, {"name": who, "many": 0, "text": text[:260]})
        old["many"] += 1
        old["when"] = time.strftime("%Y-%m-%d %H:%M", time.localtime(int(one.get("__REALTIME_TIMESTAMP") or 0) / 1e6))
    return [o | {"many": str(o["many"])} for o in sorted(seen.values(), key=lambda o: -o["many"])[:25]]


# ------------------------------------------------ which program opens what


_KINDS = [("Browser", "x-scheme-handler/https"), ("Email", "x-scheme-handler/mailto"), ("Pictures", "image/jpeg"), ("PNG pictures", "image/png"), ("Films", "video/mp4"), ("Music", "audio/mpeg"), ("PDF", "application/pdf"), ("Text", "text/plain"), ("Folders", "inode/directory"), ("ZIP files", "application/zip")]


def defaults() -> list[tuple[str, str, str, list[tuple[str, str]]]]:
    from nebula_bar import programs

    found = []
    for title, kind in _KINDS:
        now = win.quiet("xdg-mime", "query", "default", kind, timeout=6).strip()
        fits = sorted({p.name: p.id + ".desktop" for p in programs.every().values() if p.command and kind in p.kinds}.items(), key=lambda p: p[0].lower())
        if fits:
            found.append((title, kind, now, fits))
    return found


def set_default(kind: str, program: str) -> str:
    kinds = {"x-scheme-handler/https": ("x-scheme-handler/https", "x-scheme-handler/http", "text/html"), "image/jpeg": ("image/jpeg", "image/webp", "image/bmp"), "video/mp4": ("video/mp4", "video/x-matroska", "video/webm", "video/quicktime"), "audio/mpeg": ("audio/mpeg", "audio/flac", "audio/ogg", "audio/mp4", "audio/x-wav")}.get(kind, (kind,))
    return said("xdg-mime", "default", program, *kinds)


# ------------------------------------------------ people


def users() -> list[dict[str, Any]]:
    import grp
    import pwd

    chiefs = {name for group in ("sudo", "wheel", "admin") for name in (grp.getgrnam(group).gr_mem if group in {g.gr_name for g in grp.getgrall()} else [])}
    return [{"name": p.pw_name, "full": p.pw_gecos.split(",")[0], "admin": p.pw_name in chiefs, "last": "", "me": p.pw_uid == os.getuid()} for p in pwd.getpwall() if 1000 <= p.pw_uid < 60000 and not p.pw_shell.endswith(("nologin", "false"))]


def add_user(name: str) -> str:
    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", name.strip()):
        return "Small letters, numbers and dashes, starting with a letter."
    bad = admin("useradd", "-m", "-s", "/bin/bash", name.strip())
    if not bad:
        win.terminal("", f"sudo passwd {name.strip()}")
    return bad


def user_do(name: str, what: str) -> str:
    import grp

    group = "sudo" if any(g.gr_name == "sudo" for g in grp.getgrall()) else "wheel"
    return admin(*{"admin": ("usermod", "-aG", group, name), "plain": ("gpasswd", "-d", name, group), "remove": ("userdel", name)}[what])


def rename_user(name: str, new: str) -> str:
    return admin("usermod", "-c", new, name)


def new_password() -> None:
    win.terminal("", "passwd")


def wifi_company(name: str, user: str, password: str) -> str:
    """A network that wants a name and a password, as in schools and companies."""
    said("nmcli", "connection", "delete", "id", name)
    return said("nmcli", "connection", "add", "type", "wifi", "con-name", name, "ssid", name, "wifi-sec.key-mgmt", "wpa-eap", "802-1x.eap", "peap", "802-1x.phase2-auth", "mschapv2", "802-1x.identity", user, "802-1x.password", password) or said("nmcli", "connection", "up", "id", name)
