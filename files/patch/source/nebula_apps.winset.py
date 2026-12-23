"""What the settings of Windows do, without the Settings app of Windows. nebula_bar/sets.py is the same for Linux.

Everything here may take a moment, so it is always called from a thread. Functions that change something give back an
empty text when it worked, and else what went wrong."""

import base64
import ctypes
import json
import logging
import os
import re
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from ctypes import wintypes
from typing import Any

from nebula_apps import win

log = logging.getLogger("nebula")

HKLM = 0x80000002
_SHELL = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
REFUSED = "It did not work. This needs an administrator."


# ------------------------------------------------ asking Windows


def quoted(text: Any) -> str:
    """A text for PowerShell that can't become a command."""
    return "'" + re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", str(text)) + "'"


def _packed(script: str) -> str:
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")


def ps(script: str, timeout: float = 60) -> str:
    """What a few lines of PowerShell say. No window."""
    whole = "$ProgressPreference='SilentlyContinue';[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + script
    try:
        done = subprocess.run([_SHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", _packed(whole)], capture_output=True, timeout=timeout, creationflags=0x08000000, stdin=subprocess.DEVNULL)
        return done.stdout.decode("utf-8", "replace").lstrip("\ufeff").strip()
    except (OSError, subprocess.SubprocessError) as error:
        log.warning("PowerShell did not answer: %s", error)
        return ""


def table(script: str, timeout: float = 60) -> list[dict[str, Any]]:
    """The answer as a list. One thing on its own is a list too."""
    text = ps(f"ConvertTo-Json -Compress -Depth 4 -InputObject @({script})", timeout)
    try:
        found = json.loads(text) if text else []
    except ValueError:
        log.warning("Not the answer that was expected: %s", text[:200])
        return []
    return [one for one in (found if isinstance(found, list) else [found]) if isinstance(one, dict)]


def said(script: str, timeout: float = 90) -> str:
    """Does something without extra rights. Empty when it worked."""
    answer = ps("$ErrorActionPreference='Stop';try{" + script + ";'nebula-ok'}catch{$_.Exception.Message}", timeout)
    if answer.endswith("nebula-ok"):
        return ""
    return answer.split("\n")[0][:200] or "It did not answer."


def admin(script: str, timeout: float = 1800) -> str:
    """The same, after Windows asked you whether that is all right."""
    inner = _packed("$ErrorActionPreference='Stop';$ProgressPreference='SilentlyContinue';try{" + script + ";exit 0}catch{exit 1}")
    outer = f"try{{$p=Start-Process -FilePath {quoted(_SHELL)} -Verb RunAs -Wait -PassThru -WindowStyle Hidden -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand','{inner}';'code '+$p.ExitCode}}catch{{'code 9'}}"
    answer = ps(outer, timeout)
    if answer.endswith("code 0"):
        return ""
    return "Nothing was changed, because Windows was not allowed to." if answer.endswith("code 9") else "Windows could not do that."


def machine(path: str, name: str, default: Any = None) -> Any:
    return win.reg_get(path, name, default, HKLM)


def set_machine(*values: tuple[str, str, int | str]) -> str:
    lines = []
    for path, name, value in values:
        kind = "REG_DWORD" if isinstance(value, int) else "REG_SZ"
        lines.append(f"& reg.exe add {quoted('HKLM' + chr(92) + path)} /v {quoted(name)} /t {kind} /d {quoted(value)} /f /reg:64 | Out-Null;if($LASTEXITCODE){{throw 'reg'}}")
    return admin(";".join(lines))


def drop_machine(*names: tuple[str, str]) -> str:
    return admin(";".join(f"& reg.exe delete {quoted('HKLM' + chr(92) + path)} /v {quoted(name)} /f /reg:64 2>&1 | Out-Null" for path, name in names) + ";$global:LASTEXITCODE=0")


# Windows PowerShell can talk to the newer half of Windows, but has to be told how to wait for it
_WAIT = """
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$waits=[System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1}
$one=($waits|?{$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
$none=($waits|?{$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction'})[0]
function Get-It($job,$kind){$t=$one.MakeGenericMethod($kind).Invoke($null,@($job));[void]$t.Wait(30000);$t.Result}
function Wait-It($job){[void]$none.Invoke($null,@($job)).Wait(30000)}
"""


# ------------------------------------------------ Wi-Fi


class _Air:
    """The Wi-Fi of the bar, asked from a thread."""

    def __enter__(self) -> "_Air":
        from PyQt6.QtCore import Qt

        from core.widgets.services.wifi.wifi_managers import WiFiManager

        self.manager = WiFiManager()
        self.found: list[Any] = []
        self.ready = threading.Event()

        def take(state: Any, networks: list[Any]) -> None:
            self.state, self.found = str(state), list(networks)
            self.ready.set()

        self._take = take
        self.state = ""
        self.manager.wifi_scan_completed.connect(take, Qt.ConnectionType.DirectConnection)
        return self

    def __exit__(self, *_: Any) -> None:
        self.manager.wifi_updates_enabled = False
        self.manager.uninit_wlan()


_last_scan = 0.0


def wifi_list(again: bool = False) -> tuple[list[dict[str, Any]], str]:
    """The networks near you, the strongest first, and why there are none."""
    global _last_scan
    with _Air() as air:
        if again or time.monotonic() - _last_scan > 30:
            air.manager.wifi_updates_enabled = True
            air.manager.scan_available_networks()
            air.ready.wait(6)
            _last_scan = time.monotonic()
        if not air.found and air.state in ("", "Success"):
            try:
                air.manager.init_wlan()
                air.manager.get_available_networks()
            except OSError:
                return [], "There is no Wi-Fi in this PC."
        why = {"Access Denied": "Windows only shows networks when apps may see your location. Turn that on under Privacy.", "Power State Invalid": "Wi-Fi is off.", "Service Unavailable": "There is no Wi-Fi in this PC."}.get(air.state, "")
        found = []
        for one in air.found:
            state = int(one.state)
            found.append({"name": one.ssid, "strength": int(one.quality), "locked": bool(state & 2), "on": bool(state & 1), "known": bool(one.profile_exists), "auto": bool(one.auto_connect), "company": int(one.auth_alg) in (3, 6, 8, 10), "hidden": one.ssid == "<Hidden Network>"})
        return sorted(found, key=lambda n: (not n["on"], not n["known"], -n["strength"])), why


def wifi_join(name: str, password: str = "", known: bool = False, hidden: bool = False) -> str:
    from core.widgets.services.wifi.wifi_managers import NetworkInfo, WiFiConnectWorker

    try:
        answer = WiFiConnectWorker(NetworkInfo(ssid=name, auto_connect=True), name, password, hidden)._connect()
    except Exception as error:
        log.info("Wi-Fi: %s", error)
        return "It could not connect. Is it still near?"
    word = getattr(answer, "name", str(answer))
    return {"SUCCESS": "", "INVALID_CREDENTIAL": "The password is not right.", "NETWORK_NOT_AVAILABLE": "It is too far away now.", "TIMEOUT": "It did not answer in time."}.get(word, "It could not connect.")


def wifi_leave(_name: str) -> None:
    from core.widgets.services.wifi.wifi_managers import WifiDisconnectWorker

    WifiDisconnectWorker().run()


def wifi_forget(name: str) -> None:
    with _Air() as air:
        air.manager.init_wlan()
        air.manager.forget_network(name)


def wifi_auto(name: str, on: bool) -> None:
    with _Air() as air:
        air.manager.init_wlan()
        air.manager.change_auto_connect(name, on)


def _profiles() -> dict[str, dict[str, str]]:
    """The saved networks, from the files Windows itself writes about them. The words of netsh are different in every language."""
    found: dict[str, dict[str, str]] = {}
    with tempfile.TemporaryDirectory(prefix="nebula") as folder:
        win.quiet("netsh", "wlan", "export", "profile", f"folder={folder}", "key=clear")
        for file in os.listdir(folder):
            with open(os.path.join(folder, file), encoding="utf-8", errors="replace") as text:
                words = text.read()

            def part(name: str, words: str = words) -> str:
                match = re.search(rf"<{name}>(.*?)</{name}>", words, re.S)
                return _plain(match[1]) if match else ""

            found[part("name")] = {"password": part("keyMaterial") if part("protected") != "true" else "", "auto": part("connectionMode"), "kind": part("authentication")}
    return found


def _plain(text: str) -> str:
    for code, sign in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&amp;", "&")):
        text = text.replace(code, sign)
    return text


def wifi_saved() -> list[str]:
    return sorted((name for name in _profiles() if name), key=str.lower)


def wifi_password(name: str) -> str | None:
    """None when Windows does not tell it, and nothing for an open network."""
    one = _profiles().get(name)
    if one is None or not one["password"] and one["kind"].lower() != "open":
        return None
    return one["password"]


# ------------------------------------------------ Bluetooth


def _tell(title: str, text: str) -> None:
    from nebula_apps import hub

    hub.card.emit(title, text)


async def _blue_list(new: bool) -> list[dict[str, Any]]:
    from winrt.windows.devices.bluetooth import BluetoothDevice, BluetoothLEDevice
    from winrt.windows.devices.enumeration import DeviceInformation

    if new:
        found: dict[str, dict[str, Any]] = {}
        for kind in (BluetoothDevice, BluetoothLEDevice):
            try:
                for one in await DeviceInformation.find_all_async_aqs_filter(kind.get_device_selector_from_pairing_state(False)):
                    if one.name and one.pairing and one.pairing.can_pair:
                        found.setdefault(one.name, {"name": one.name, "id": one.id, "paired": False, "on": False, "battery": None, "kind": "", "audio": False, "address": 0})
            except Exception:
                log.warning("No new Bluetooth devices", exc_info=True)
        return sorted(found.values(), key=lambda d: d["name"].lower())
    from core.widgets.services.bluetooth.bluetooth_api import BluetoothNativeApi, list_devices

    try:
        native = BluetoothNativeApi()
    except RuntimeError:
        native = None
    devices, _ = await list_devices(native, refresh_le=True)
    found_ = [{"name": d.name or d.address, "id": d.device_id, "paired": True, "on": d.connected, "battery": d.battery, "kind": d.device_type.name.lower(), "audio": d.supports_connect, "address": d.address_int, "le": d.is_le} for d in devices if d.paired or d.remembered]
    return sorted(found_, key=lambda d: (not d["on"], d["name"].lower()))


def blue_list(new: bool = False) -> list[dict[str, Any]]:
    import asyncio

    return asyncio.run(_blue_list(new))


async def _pair(key: str) -> str:
    from winrt.windows.devices.enumeration import DeviceInformation, DevicePairingKinds as Kinds

    one = await DeviceInformation.create_from_id_async(key)
    way = one.pairing.custom

    def asked(_who: Any, question: Any) -> None:
        kind = int(question.pairing_kind)
        if kind == int(Kinds.DISPLAY_PIN):
            _tell("Type this on the device", question.pin + "   and then Enter")
            question.accept()
        elif kind == int(Kinds.CONFIRM_PIN_MATCH):
            _tell("The device should show this too", question.pin)
            question.accept()
        elif kind == int(Kinds.PROVIDE_PIN):
            question.accept_with_pin("0000")
        else:
            question.accept()

    token = way.add_pairing_requested(asked)
    try:
        answer = await way.pair_async(Kinds.CONFIRM_ONLY | Kinds.DISPLAY_PIN | Kinds.PROVIDE_PIN | Kinds.CONFIRM_PIN_MATCH)
    finally:
        way.remove_pairing_requested(token)
    return "" if int(answer.status) in (0, 3) else "It did not connect. Is it still in pairing mode?"


async def _unpair(one: dict[str, Any]) -> str:
    from winrt.windows.devices.bluetooth import BluetoothDevice, BluetoothLEDevice

    device = await (BluetoothLEDevice if one.get("le") else BluetoothDevice).from_bluetooth_address_async(one["address"])
    if device is None:
        return "Windows does not find it any more."
    answer = await device.device_information.pairing.unpair_async()
    return "" if int(answer.status) in (0, 1) else "Windows could not remove it."


def blue_do(one: dict[str, Any], what: str) -> str:
    """Pair, Remove, Connect or Disconnect."""
    import asyncio

    try:
        if what == "Pair":
            return asyncio.run(_pair(one["id"]))
        if what == "Remove":
            return asyncio.run(_unpair(one))
        from core.widgets.services.bluetooth.bluetooth_audio import set_audio_connection

        return "It did not answer. Is it on, and near enough?" if set_audio_connection(one["address"], connect=what == "Connect", device_name=one["name"]) else ""
    except Exception:
        log.warning("Bluetooth: %s did not work", what, exc_info=True)
        return "It did not answer. Is it on, and near enough?"


# ------------------------------------------------ printers


def printers() -> list[dict[str, Any]]:
    found = table("Get-CimInstance Win32_Printer|select Name,Default,DriverName,PortName,WorkOffline,@{n='Jobs';e={@(Get-CimInstance Win32_PrintJob -Filter \"Name LIKE '$($_.Name.Replace('\\','\\\\').Replace(\"'\",\"\\'\"))%'\" -ErrorAction SilentlyContinue).Count}}")
    return [{"name": str(p.get("Name")), "on": bool(p.get("Default")), "text": "   ".join(str(t) for t in (p.get("DriverName"), "not connected" if p.get("WorkOffline") else "", f"{p['Jobs']} waiting" if p.get("Jobs") else "") if t)} for p in found if p.get("Name")]


def printer_do(name: str, what: str) -> str:
    one = f"$p=Get-CimInstance Win32_Printer|?{{$_.Name -eq {quoted(name)}}}"
    if what == "use":
        win.reg_set(r"Software\Microsoft\Windows NT\CurrentVersion\Windows", "LegacyDefaultPrinterMode", 1)  # else Windows picks the last used one again
        return said(f"{one};[void]($p|Invoke-CimMethod -MethodName SetDefaultPrinter)")
    if what == "test":
        return said(f"{one};[void]($p|Invoke-CimMethod -MethodName PrintTestPage)")
    if what == "clear":
        return said(f"Get-PrintJob -PrinterName {quoted(name)}|Remove-PrintJob")
    if what == "remove":
        return said(f"Remove-Printer -Name {quoted(name)}")
    return ""


def add_printer() -> None:
    win.open_it("rundll32.exe", "printui.dll,PrintUIEntry /il")


# ------------------------------------------------ the network


DNS = [("Automatic", ""), ("Cloudflare, fast", "1.1.1.1 1.0.0.1"), ("Google", "8.8.8.8 8.8.4.4"), ("Quad9, blocks bad sites", "9.9.9.9 149.112.112.112"), ("AdGuard, blocks ads", "94.140.14.14 94.140.15.15"), ("Cloudflare for families", "1.1.1.3 1.0.0.3")]


def adapters() -> list[dict[str, Any]]:
    script = """Get-NetAdapter|?{$_.HardwareInterface -or $_.Status -eq 'Up'}|%{
$d=(Get-DnsClientServerAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue).ServerAddresses
$fix=(Get-ItemProperty "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces\\$($_.InterfaceGuid)" -ErrorAction SilentlyContinue).NameServer
$n=Get-NetConnectionProfile -InterfaceIndex $_.ifIndex -ErrorAction SilentlyContinue|select -First 1
$a=(Get-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue|select -First 1).IPAddress
[pscustomobject]@{name=$_.Name;title=$_.InterfaceDescription;state="$($_.Status)";speed="$($_.LinkSpeed)";mac="$($_.MacAddress)";dns="$d";fixed="$fix";address="$a";trust="$($n.NetworkCategory)";net="$($n.Name)"}}"""
    found = []
    for one in table(script):
        fixed = " ".join(re.split(r"[ ,]+", str(one.get("fixed") or "").strip()))
        found.append({"name": str(one["name"]), "title": str(one.get("title") or ""), "up": one.get("state") == "Up", "off": one.get("state") == "Disabled", "speed": str(one.get("speed") or ""), "mac": str(one.get("mac") or ""), "address": str(one.get("address") or ""), "dns": fixed, "now": str(one.get("dns") or ""), "trust": {"Private": True, "Public": False}.get(str(one.get("trust"))), "net": str(one.get("net") or "")})
    return sorted(found, key=lambda a: (not a["up"], a["name"].lower()))


def set_dns(name: str, servers: str) -> str:
    many = ",".join(quoted(s) for s in re.split(r"[ ,;]+", servers.strip()) if re.fullmatch(r"[0-9a-fA-F.:]+", s))
    if servers.strip() and not many:
        return "Write the numbers of the server, like 1.1.1.1"
    way = f"-ServerAddresses @({many})" if many else "-ResetServerAddresses"
    return admin(f"Set-DnsClientServerAddress -InterfaceAlias {quoted(name)} {way};Clear-DnsClientCache")


def set_adapter(name: str, on: bool) -> str:
    return admin(f"{'Enable' if on else 'Disable'}-NetAdapter -Name {quoted(name)} -Confirm:$false")


def set_trust(name: str, on: bool) -> str:
    return admin(f"Set-NetConnectionProfile -InterfaceAlias {quoted(name)} -NetworkCategory {'Private' if on else 'Public'}")


def new_address() -> str:
    win.quiet("ipconfig", "/release", timeout=40)
    win.quiet("ipconfig", "/renew", timeout=60)
    return ""


def reset_network() -> str:
    return admin("& netsh.exe winsock reset|Out-Null;& netsh.exe int ip reset|Out-Null;& ipconfig.exe /flushdns|Out-Null;$global:LASTEXITCODE=0")


VPN_KINDS = [("Automatic", "Automatic"), ("IKEv2", "Ikev2"), ("L2TP", "L2tp"), ("SSTP", "Sstp"), ("PPTP, old", "Pptp")]


def vpns() -> list[dict[str, Any]]:
    return [{"name": str(v.get("Name")), "server": str(v.get("ServerAddress") or ""), "kind": str(v.get("T") or ""), "on": v.get("S") == "Connected"} for v in table("Get-VpnConnection|select Name,ServerAddress,@{n='T';e={\"$($_.TunnelType)\"}},@{n='S';e={\"$($_.ConnectionStatus)\"}}") if v.get("Name")]


def vpn_do(name: str, what: str) -> str:
    if what == "on":
        win.open_it("rasphone.exe", f'-d "{name}"')  # it asks for your name and password the first time
        return ""
    if what == "off":
        win.quiet("rasdial", name, "/disconnect")
        return ""
    return said(f"Remove-VpnConnection -Name {quoted(name)} -Force")


def vpn_add(name: str, server: str, kind: str, secret: str = "") -> str:
    extra = f" -L2tpPsk {quoted(secret)} -AuthenticationMethod MSChapv2" if kind == "L2tp" and secret else ""
    return said(f"Add-VpnConnection -Name {quoted(name)} -ServerAddress {quoted(server)} -TunnelType {quoted(kind)}{extra} -RememberCredential -Force")


_INTERNET = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"


def proxy() -> dict[str, str]:
    script = str(win.reg_get(_INTERNET, "AutoConfigURL", "") or "")
    on = bool(win.reg_get(_INTERNET, "ProxyEnable", 0))
    return {"mode": "manual" if on else "script" if script else "off", "server": str(win.reg_get(_INTERNET, "ProxyServer", "") or ""), "script": script, "not": str(win.reg_get(_INTERNET, "ProxyOverride", "") or "")}


def set_proxy(mode: str, server: str = "", script: str = "", but: str = "") -> str:
    win.reg_set(_INTERNET, "ProxyEnable", int(mode == "manual"))
    if server:
        win.reg_set(_INTERNET, "ProxyServer", server)
    if but:
        win.reg_set(_INTERNET, "ProxyOverride", but)
    if mode == "script" and script:
        win.reg_set(_INTERNET, "AutoConfigURL", script)
    else:
        win.reg_delete(_INTERNET, "AutoConfigURL")
    for what in (39, 37):  # programs that are open read it again
        ctypes.WinDLL("wininet").InternetSetOptionW(None, what, None, 0)
    return ""


_SPOT = _WAIT + """
$line=[Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]::GetInternetConnectionProfile()
if(-not $line){'none';return}
$spot=[Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager,Windows.Networking.NetworkOperators,ContentType=WindowsRuntime]::CreateFromConnectionProfile($line)
"""


def hotspot() -> dict[str, Any] | None:
    text = ps(_SPOT + "$c=$spot.GetCurrentAccessPointConfiguration();[pscustomobject]@{on=[int]$spot.TetheringOperationalState;name=$c.Ssid;password=$c.Passphrase;many=$spot.ClientCount}|ConvertTo-Json -Compress")
    try:
        found = json.loads(text)
        return {"on": found["on"] == 1, "name": found["name"], "password": found["password"], "many": int(found.get("many") or 0)}
    except (ValueError, KeyError, TypeError):
        return None


def set_hotspot(on: bool) -> str:
    text = ps(_SPOT + f"$r=Get-It ($spot.{'Start' if on else 'Stop'}TetheringAsync()) ([Windows.Networking.NetworkOperators.NetworkOperatorTetheringOperationResult]);\"nebula $([int]$r.Status)\"")
    return "" if text.endswith("nebula 0") else "Windows could not do that. It needs Wi-Fi, and internet to share."


def name_hotspot(name: str, password: str) -> str:
    if len(password) < 8:
        return "The password needs at least 8 letters."
    return said(_SPOT + f"$c=$spot.GetCurrentAccessPointConfiguration();$c.Ssid={quoted(name)};$c.Passphrase={quoted(password)};Wait-It ($spot.ConfigureAccessPointAsync($c))")


# ------------------------------------------------ time and language


def zones() -> list[tuple[str, str]]:
    return [(str(z["DisplayName"]), str(z["Id"])) for z in table("Get-TimeZone -ListAvailable|select Id,DisplayName")]


def zone() -> str:
    return win.quiet("tzutil", "/g").strip()


def set_zone(key: str) -> str:
    win.quiet("tzutil", "/s", key)
    return "" if zone() == key else "Windows did not take that time zone."


_TIME = r"SYSTEM\CurrentControlSet\Services\W32Time\Parameters"


def auto_time() -> bool:
    return machine(_TIME, "Type", "NTP") != "NoSync"


def set_auto_time(on: bool) -> str:
    start = "Set-Service w32time -StartupType Automatic;Start-Service w32time;& w32tm.exe /config /update|Out-Null;& w32tm.exe /resync /force|Out-Null;$global:LASTEXITCODE=0" if on else "Restart-Service w32time -ErrorAction SilentlyContinue"
    return admin(f"& reg.exe add {quoted('HKLM' + chr(92) + _TIME)} /v Type /t REG_SZ /d {'NTP' if on else 'NoSync'} /f|Out-Null;{start}")


def sync_time() -> str:
    return admin("Start-Service w32time;& w32tm.exe /resync /force|Out-Null;$global:LASTEXITCODE=0")


def set_clock(text: str) -> str:
    """2026-12-31 23:59"""
    return admin(f"Set-Date -Date ([datetime]::ParseExact({quoted(text)},'yyyy-MM-dd HH:mm',[Globalization.CultureInfo]::InvariantCulture))|Out-Null")


_REGION = r"Control Panel\International"


def _region(**values: str) -> None:
    for name, value in values.items():
        win.reg_set(_REGION, name, value)
    win.tell("intl")


def clock24() -> bool:
    return str(win.reg_get(_REGION, "iTime", "0")) == "1"


def set_clock24(on: bool) -> None:
    _region(iTime="1" if on else "0", sShortTime="HH:mm" if on else "h:mm tt", sTimeFormat="HH:mm:ss" if on else "h:mm:ss tt")


def languages() -> list[dict[str, str]]:
    return [{"tag": str(one["LanguageTag"]), "name": str(one["LocalizedName"])} for one in table("Get-WinUserLanguageList|select LanguageTag,LocalizedName")]


def add_language(tag: str) -> str:
    return said(f"$l=Get-WinUserLanguageList;$l.Add({quoted(tag)});Set-WinUserLanguageList $l -Force")


def drop_language(tag: str) -> str:
    return said(f"$l=Get-WinUserLanguageList;$n=New-Object 'Collections.Generic.List[Microsoft.InternationalSettings.Commands.WinUserLanguage]';$l|?{{$_.LanguageTag -ne {quoted(tag)}}}|%{{$n.Add($_)}};if($n.Count){{Set-WinUserLanguageList $n -Force}}")


# ------------------------------------------------ power


def plan(part: str, name: str, battery: bool = False) -> int | None:
    """A number of the power plan. powercfg writes the one for battery last."""
    found = re.findall(r"0x([0-9a-fA-F]{8})", win.quiet("powercfg", "/q", "SCHEME_CURRENT", part, name))
    return int(found[-1 if battery else -2], 16) if len(found) > 1 else None


def set_plan(part: str, name: str, value: int, battery: bool = False) -> None:
    win.quiet("powercfg", f"/set{'dc' if battery else 'ac'}valueindex", "SCHEME_CURRENT", part, name, str(value))
    win.quiet("powercfg", "/setactive", "SCHEME_CURRENT")


def has_battery() -> bool:
    import psutil

    return psutil.sensors_battery() is not None


def battery() -> list[tuple[str, str]]:
    """How much of the battery is left after all these years."""
    from nebula_apps.set_page import battery_words

    script = "[pscustomobject]@{full=(Get-CimInstance -Namespace root/wmi BatteryFullChargedCapacity -EA SilentlyContinue|measure FullChargedCapacity -Sum).Sum;first=(Get-CimInstance -Namespace root/wmi BatteryStaticData -EA SilentlyContinue|measure DesignedCapacity -Sum).Sum;times=(Get-CimInstance -Namespace root/wmi BatteryCycleCount -EA SilentlyContinue|select -First 1).CycleCount;name=(Get-CimInstance Win32_Battery|select -First 1).Name}"
    found = (table(script) or [{}])[0]
    return battery_words(float(found.get("full") or 0) / 1000, float(found.get("first") or 0) / 1000, int(found.get("times") or 0), str(found.get("name") or ""))


# ------------------------------------------------ screens: size of things, HDR, turned, where they are


class _Head(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int32), ("size", ctypes.c_uint32), ("adapter", ctypes.c_int64), ("id", ctypes.c_uint32)]
    _pack_, _layout_ = 4, "ms"


class _Dpi(ctypes.Structure):
    _fields_ = [("head", _Head), ("low", ctypes.c_int32), ("now", ctypes.c_int32), ("high", ctypes.c_int32)]
    _pack_, _layout_ = 4, "ms"


class _SetNumber(ctypes.Structure):
    _fields_ = [("head", _Head), ("value", ctypes.c_int32)]
    _pack_, _layout_ = 4, "ms"


class _Color(ctypes.Structure):
    _fields_ = [("head", _Head), ("bits", ctypes.c_uint32), ("coding", ctypes.c_uint32), ("depth", ctypes.c_uint32)]
    _pack_, _layout_ = 4, "ms"


class _Source(ctypes.Structure):
    _fields_ = [("head", _Head), ("name", wintypes.WCHAR * 32)]
    _pack_, _layout_ = 4, "ms"


SCALES = (100, 125, 150, 175, 200, 225, 250, 300, 350, 400, 450, 500)


def _paths() -> list[tuple[str, tuple[int, int], tuple[int, int]]]:
    """For each screen that is on: its name, and the numbers of its two ends."""
    user32 = ctypes.windll.user32
    paths, modes = ctypes.c_uint32(0), ctypes.c_uint32(0)
    if user32.GetDisplayConfigBufferSizes(2, ctypes.byref(paths), ctypes.byref(modes)):
        return []
    path_room, mode_room = (ctypes.c_ubyte * (72 * paths.value))(), (ctypes.c_ubyte * (64 * modes.value))()
    if user32.QueryDisplayConfig(2, ctypes.byref(paths), path_room, ctypes.byref(modes), mode_room, None):
        return []
    found = []
    for i in range(paths.value):
        part = bytes(path_room[72 * i : 72 * (i + 1)])
        source = (int.from_bytes(part[0:8], "little", signed=True), int.from_bytes(part[8:12], "little"))
        target = (int.from_bytes(part[20:28], "little", signed=True), int.from_bytes(part[28:32], "little"))
        name = _Source()
        name.head = _Head(1, ctypes.sizeof(_Source), *source)
        if user32.DisplayConfigGetDeviceInfo(ctypes.byref(name)) == 0:
            found.append((name.name, source, target))
    return found


def scale(device: str) -> tuple[int, list[int], int] | None:
    """How big things are on a screen in percent, what is possible, and what Windows would take."""
    for name, source, _ in _paths():
        if name == device:
            data = _Dpi()
            data.head = _Head(-3, ctypes.sizeof(_Dpi), *source)
            if ctypes.windll.user32.DisplayConfigGetDeviceInfo(ctypes.byref(data)) == 0:
                usual = min(len(SCALES) - 1, max(0, -data.low))
                last = min(len(SCALES) - 1, usual + data.high)
                return SCALES[min(last, max(0, usual + data.now))], list(SCALES[: last + 1]), SCALES[usual]
    return None


def set_scale(device: str, percent: int) -> bool:
    now = scale(device)
    for name, source, _ in _paths():
        if now and name == device and percent in now[1]:
            data = _SetNumber()
            data.head = _Head(-4, ctypes.sizeof(_SetNumber), *source)
            data.value = SCALES.index(percent) - SCALES.index(now[2])
            return ctypes.windll.user32.DisplayConfigSetDeviceInfo(ctypes.byref(data)) == 0
    return False


def hdr(device: str) -> bool | None:
    """None when the screen can't do it."""
    for name, _, target in _paths():
        if name == device:
            data = _Color()
            data.head = _Head(9, ctypes.sizeof(_Color), *target)
            if ctypes.windll.user32.DisplayConfigGetDeviceInfo(ctypes.byref(data)) == 0 and data.bits & 1:
                return bool(data.bits & 2)
    return None


def set_hdr(device: str, on: bool) -> bool:
    for name, _, target in _paths():
        if name == device:
            data = _SetNumber()
            data.head = _Head(10, ctypes.sizeof(_SetNumber), *target)
            data.value = int(on)
            return ctypes.windll.user32.DisplayConfigSetDeviceInfo(ctypes.byref(data)) == 0
    return False


def _mode(device: str) -> Any:
    mode = win.DEVMODE()
    mode.dmSize = ctypes.sizeof(win.DEVMODE)
    win.user32.EnumDisplaySettingsW(device, 0xFFFFFFFF, ctypes.byref(mode))
    return mode


def turned(device: str) -> int:
    return _mode(device).dmDisplayOrientation


def turn(device: str, way: int) -> bool:
    mode = _mode(device)
    if (mode.dmDisplayOrientation - way) % 2:
        mode.dmPelsWidth, mode.dmPelsHeight = mode.dmPelsHeight, mode.dmPelsWidth
    mode.dmDisplayOrientation = way
    mode.dmFields = 0x80 | 0x80000 | 0x100000
    return win.user32.ChangeDisplaySettingsExW(device, ctypes.byref(mode), None, 1, None) == 0


def places() -> list[dict[str, Any]]:
    """Where each screen is. The main one is at 0, 0."""
    found = []
    for name, _, _ in _paths():
        mode = _mode(name)
        found.append({"device": name, "x": mode.dmPositionX, "y": mode.dmPositionY, "w": mode.dmPelsWidth, "h": mode.dmPelsHeight, "main": mode.dmPositionX == 0 and mode.dmPositionY == 0})
    return found


def put(screens: list[dict[str, Any]]) -> bool:
    """Puts all screens somewhere else at once. The main one becomes 0, 0."""
    main = next((s for s in screens if s["main"]), screens[0])
    good = True
    for one in screens:
        mode = _mode(one["device"])
        mode.dmPositionX, mode.dmPositionY, mode.dmFields = one["x"] - main["x"], one["y"] - main["y"], 0x20
        good &= win.user32.ChangeDisplaySettingsExW(one["device"], ctypes.byref(mode), None, 0x10000001 | (0x10 if one is main else 0), None) == 0
    return win.user32.ChangeDisplaySettingsExW(None, None, None, 0, None) == 0 and good


def together(way: str) -> bool:
    """extend, clone, internal or external"""
    kind = {"internal": 1, "clone": 2, "extend": 4, "external": 8}[way]
    return ctypes.windll.user32.SetDisplayConfig(0, None, 0, None, 0x80 | kind) == 0


# ------------------------------------------------ apps


# What people open, a file that stands for it
OPENS = [("Pictures", ".jpg"), ("PNG pictures", ".png"), ("Films", ".mp4"), ("Music", ".mp3"), ("PDF", ".pdf"), ("Text", ".txt"), ("Web pages on this PC", ".html"), ("ZIP folders", ".zip"), ("Word files", ".docx")]


def opens_with(what: str) -> str:
    """The name of the program for .pdf or http."""
    room, size = ctypes.create_unicode_buffer(300), wintypes.DWORD(300)
    ctypes.WinDLL("shlwapi").AssocQueryStringW(0, 4, what, None, room, ctypes.byref(size))
    return room.value


class _Asked(ctypes.Structure):
    _fields_ = [("file", ctypes.c_wchar_p), ("kind", ctypes.c_wchar_p), ("flags", ctypes.c_int)]


def choose_program(ending: str) -> str:
    """The small list of programs from Windows, with its Always button. No other program may write that down."""
    if not ending.startswith("."):
        ctypes.windll.ole32.CoInitialize(None)
        answer = ctypes.windll.shell32.SHOpenWithDialog(None, ctypes.byref(_Asked(ending, None, 0x45)))
        # -2147023673 is Cancel
        return "" if answer in (0, -2147023673) else "Open the browser you want. In its own settings it has a button to make it the standard one."
    path = os.path.join(tempfile.gettempdir(), "Pick a program" + ending)
    if not os.path.exists(path):
        with open(path, "wb"):
            pass
    win.open_it("openwith.exe", f'"{path}"')
    return ""


def defaults() -> list[tuple[str, str, str, None]]:
    return [(title, ending, opens_with(ending) or "Nothing yet", None) for title, ending in OPENS] + [("Browser", "http", opens_with("http") or "Nothing yet", None)]


def store_apps() -> list[dict[str, str]]:
    script = "$n=@{};Get-StartApps|?{$_.AppID -like '*!*'}|%{$n[$_.AppID.Split('!')[0]]=$_.Name};Get-AppxPackage|?{-not $_.IsFramework -and -not $_.NonRemovable -and $n[$_.PackageFamilyName]}|select @{n='name';e={$n[$_.PackageFamilyName]}},@{n='full';e={$_.PackageFullName}},@{n='version';e={\"$($_.Version)\"}},@{n='maker';e={$_.PublisherId}}"
    return sorted(({"name": str(a["name"]), "full": str(a["full"]), "version": str(a["version"])} for a in table(script)), key=lambda a: a["name"].lower())


def store_do(full: str, what: str) -> str:
    if what == "reset":
        return said(f"Get-AppxPackage|?{{$_.PackageFullName -eq {quoted(full)}}}|Reset-AppxPackage", 180)
    return said(f"Remove-AppxPackage -Package {quoted(full)}", 180)


_TASKS = r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData"


def store_startup() -> list[dict[str, Any]]:
    """Apps from the Store that start when you sign in."""
    import winreg

    names = {str(a["AppID"]).split("!")[0]: str(a["Name"]) for a in table("Get-StartApps|?{$_.AppID -like '*!*'}|select Name,AppID")}
    found = []
    for family, _ in win.reg_children(_TASKS, winreg.HKEY_CURRENT_USER):
        for task, facts in win.reg_children(_TASKS + "\\" + family, winreg.HKEY_CURRENT_USER):
            if isinstance(facts.get("State"), int):
                found.append({"name": names.get(family, family.split("_")[0].split(".")[-1]), "path": f"{_TASKS}\\{family}\\{task}", "on": facts["State"] in (2, 4), "fixed": facts["State"] in (3, 4)})
    return sorted(found, key=lambda a: a["name"].lower())


def set_store_startup(path: str, on: bool) -> None:
    win.reg_set(path, "State", 2 if on else 1)


FEATURES = {
    "Microsoft-Windows-Subsystem-Linux": ("Linux inside Windows", "WSL. The Linux itself comes from the Store."),
    "VirtualMachinePlatform": ("Virtual machine platform", "WSL and some emulators need it."),
    "Microsoft-Hyper-V-All": ("Hyper-V", "Runs other systems in a window."),
    "Containers-DisposableClientVM": ("Windows Sandbox", "A throwaway Windows to try things in."),
    "HypervisorPlatform": ("Hypervisor platform", "For VirtualBox, VMware and Android emulators."),
    "NetFx3": (".NET 3.5", "For older programs and games."),
    "DirectPlay": ("DirectPlay", "For very old games."),
    "TelnetClient": ("Telnet", ""),
    "Printing-PrintToPDFServices-Features": ("Print to PDF", "The printer that makes a PDF."),
    "WindowsMediaPlayer": ("Windows Media Player, the old one", ""),
    "SMB1Protocol": ("SMB 1", "For very old network drives. Not safe."),
}


def features() -> list[dict[str, Any]]:
    many = " or ".join(f"Name='{name}'" for name in FEATURES)
    state = {str(f["Name"]): f.get("InstallState") for f in table(f'Get-CimInstance Win32_OptionalFeature -Filter "{many}"|select Name,InstallState')}
    return [{"key": key, "name": name, "text": text, "on": state[key] == 1} for key, (name, text) in FEATURES.items() if key in state]


def set_feature(key: str, on: bool) -> str:
    return admin(f"[void](Enable-WindowsOptionalFeature -Online -FeatureName {quoted(key)} -All -NoRestart)" if on else f"[void](Disable-WindowsOptionalFeature -Online -FeatureName {quoted(key)} -NoRestart)")


_GPU = r"Software\Microsoft\DirectX\UserGpuPreferences"


def gpu_apps() -> list[tuple[str, int]]:
    found = []
    for path, text in win.reg_values(_GPU):
        if path != "DirectXUserGlobalSettings" and (match := re.search(r"GpuPreference=(\d)", str(text))):
            found.append((path, int(match[1])))
    return found


def set_gpu(path: str, way: int | None) -> None:
    if way is None:
        win.reg_delete(_GPU, path)
        return
    before = re.sub(r"GpuPreference=\d;?", "", str(win.reg_get(_GPU, path, "") or ""))
    win.reg_set(_GPU, path, f"GpuPreference={way};{before}")


def gpu_switch(name: str, start: bool = False) -> bool:
    match = re.search(rf"{name}=(\d)", str(win.reg_get(_GPU, "DirectXUserGlobalSettings", "") or ""))
    return match[1] == "1" if match else start


def set_gpu_switch(name: str, on: bool) -> None:
    before = re.sub(rf"{name}=\d;?", "", str(win.reg_get(_GPU, "DirectXUserGlobalSettings", "") or ""))
    win.reg_set(_GPU, "DirectXUserGlobalSettings", f"{before}{name}={int(on)};")


_POSTS = r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings"


def senders() -> list[dict[str, Any]]:
    """Programs that may show messages."""
    import winreg

    names = {str(a["AppID"]): str(a["Name"]) for a in table("Get-StartApps|select Name,AppID")}
    found = []
    for key, facts in win.reg_children(_POSTS, winreg.HKEY_CURRENT_USER):
        name = names.get(key) or (key.split("!")[0].split("_")[0].split(".")[-1] if "!" in key else key.split("\\")[-1].removesuffix(".exe"))
        if name and not name.startswith(("Windows.SystemToast.", "{")):
            found.append({"key": key, "name": name[:1].upper() + name[1:], "on": facts.get("Enabled", 1) != 0, "loud": facts.get("SoundFile") != "", "known": key in names})
    return sorted(found, key=lambda s: (not s["known"], s["name"].lower()))


def set_sender(key: str, on: bool) -> None:
    win.reg_set(_POSTS + "\\" + key, "Enabled", int(on))


# ------------------------------------------------ Windows Update


_WU = r"SOFTWARE\Microsoft\WindowsUpdate\UX\Settings"


def wait_restart() -> bool:
    import winreg

    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired"))
        return True
    except OSError:
        return False


def updates() -> list[dict[str, Any]] | None:
    """What Windows has ready. None when it could not look."""
    script = "$ErrorActionPreference='Stop';try{$u=(New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher().Search('IsInstalled=0 and IsHidden=0').Updates;ConvertTo-Json -Compress -Depth 3 -InputObject @($u|%{[pscustomobject]@{id=$_.Identity.UpdateID;title=$_.Title;size=[long]$_.MaxDownloadSize;extra=[bool]$_.BrowseOnly;driver=($_.Type -eq 2);kb=\"$(@($_.KBArticleIDs)|select -First 1)\"}})}catch{'nebula-bad'}"
    text = ps(script, 400)
    if not text or text.endswith("nebula-bad"):
        return None
    found = json.loads(text)
    return [one for one in found if isinstance(one, dict)]


def progress_file() -> str:
    from nebula_apps.look import art

    return art("update-now.json")


def install_updates(ids: list[str]) -> str:
    """One after the other. How far it is stands in a small file, because only another program may do this."""
    path = progress_file()
    many = ",".join(quoted(i) for i in ids if re.fullmatch(r"[0-9a-fA-F-]{36}", i))
    script = f"""$path={quoted(path)};$want=@({many})
function Tell($n,$all,$text,$end){{[IO.File]::WriteAllText($path,(ConvertTo-Json -Compress @{{n=$n;all=$all;text=$text;end=$end}}))}}
$s=New-Object -ComObject Microsoft.Update.Session
$found=@($s.CreateUpdateSearcher().Search('IsInstalled=0 and IsHidden=0').Updates|?{{$want -contains $_.Identity.UpdateID}})
$n=0;$bad=0;$again=$false
foreach($u in $found){{
$n++;Tell $n $found.Count $u.Title ''
if(-not $u.EulaAccepted){{$u.AcceptEula()}}
$c=New-Object -ComObject Microsoft.Update.UpdateColl;[void]$c.Add($u)
$ok=$false
try{{$d=$s.CreateUpdateDownloader();$d.Updates=$c;[void]$d.Download();$i=$s.CreateUpdateInstaller();$i.Updates=$c;$r=$i.Install();$ok=$r.ResultCode -in 2,3;$again=$again -or $r.RebootRequired}}catch{{}}
if(-not $ok){{$bad++}}
}}
Tell $n $found.Count '' $(if($bad){{"$bad did not install."}}elseif($again){{'restart'}}else{{'done'}})"""
    if os.path.exists(path):
        os.remove(path)
    return admin(script, 7200)


def update_history() -> list[dict[str, Any]]:
    script = "$s=(New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher();$n=[Math]::Min(60,$s.GetTotalHistoryCount());if($n){$s.QueryHistory(0,$n)|?{$_.Title}|%{[pscustomobject]@{title=$_.Title;day=$_.Date.ToLocalTime().ToString('yyyy-MM-dd');good=($_.ResultCode -in 2,3)}}}"
    return table(script, 120)


def paused() -> str:
    """Until which day, or nothing."""
    text = str(machine(_WU, "PauseUpdatesExpiryTime", "") or "")
    return text[:10] if text[:10] > time.strftime("%Y-%m-%d") else ""


def pause(days: int) -> str:
    names = ("PauseUpdatesStartTime", "PauseFeatureUpdatesStartTime", "PauseQualityUpdatesStartTime", "PauseUpdatesExpiryTime", "PauseFeatureUpdatesEndTime", "PauseQualityUpdatesEndTime")
    if not days:
        return drop_machine(*((_WU, name) for name in names))
    now = time.time()
    start, end = (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t)) for t in (now, now + 86400 * days))
    return set_machine(*((_WU, name, start if "Start" in name else end) for name in names))


def active_hours() -> tuple[int, int]:
    return int(machine(_WU, "ActiveHoursStart", 8)), int(machine(_WU, "ActiveHoursEnd", 17))


def set_active_hours(start: int, end: int) -> str:
    if start == end or (end - start) % 24 > 18:
        return "That can be 18 hours at most."
    return set_machine((_WU, "ActiveHoursStart", start), (_WU, "ActiveHoursEnd", end), (_WU, "SmartActiveHoursState", 2))


def programs_to_update() -> list[dict[str, str]] | None:
    """Newer versions of your programs, from winget. None without winget."""
    import shutil

    if not shutil.which("winget"):
        return None
    from core.widgets.services.update_check import winget

    return [{"id": u["id"], "name": u["name"], "text": f"{u.get('version', '')} to {u.get('available', '')}"} for u in winget.check_updates()]


def update_program(key: str) -> str:
    try:
        done = subprocess.run(["winget", "upgrade", "--id", key, "--exact", "--silent", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"], capture_output=True, timeout=1800, creationflags=0x08000000, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return "It did not finish."
    return "" if done.returncode == 0 else "Its installer did not finish."


# ------------------------------------------------ people


def users() -> list[dict[str, Any]]:
    script = "$a=@(Get-LocalGroupMember -SID S-1-5-32-544 -EA SilentlyContinue|%{\"$($_.SID)\"});Get-LocalUser|?{$_.Enabled}|%{[pscustomobject]@{name=$_.Name;full=\"$($_.FullName)\";admin=($a -contains \"$($_.SID)\");last=$(if($_.LastLogon){$_.LastLogon.ToString('yyyy-MM-dd')}else{''})}}"
    me = os.environ.get("USERNAME", "").lower()
    return [{"name": str(u["name"]), "full": str(u.get("full") or ""), "admin": bool(u.get("admin")), "last": str(u.get("last") or ""), "me": str(u["name"]).lower() == me} for u in table(script)]


def add_user(name: str) -> str:
    if re.search(r'["/\\\[\]:;|=,+*?<>@]', name) or not 0 < len(name.strip()) <= 20:
        return "Up to 20 letters, without special signs."
    return admin(f"New-LocalUser -Name {quoted(name.strip())} -NoPassword|Set-LocalUser -PasswordNeverExpires $true;Add-LocalGroupMember -SID S-1-5-32-545 -Member {quoted(name.strip())}")


def user_do(name: str, what: str) -> str:
    who = quoted(name)
    return admin({"admin": f"Add-LocalGroupMember -SID S-1-5-32-544 -Member {who}", "plain": f"Remove-LocalGroupMember -SID S-1-5-32-544 -Member {who}", "remove": f"Remove-LocalUser -Name {who}"}[what])


def rename_user(name: str, new: str) -> str:
    return admin(f"Set-LocalUser -Name {quoted(name)} -FullName {quoted(new)}")


# ------------------------------------------------ this PC


def rename_pc(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,13}[A-Za-z0-9])?", name) or name.isdigit():
        return "Up to 15 letters, numbers and dashes."
    return admin(f"Rename-Computer -NewName {quoted(name)} -Force")


def activated() -> list[tuple[str, str]]:
    found = (table("Get-CimInstance SoftwareLicensingProduct -Filter \"ApplicationID='55c92734-d682-4d71-983e-d6ec3f16059f' AND PartialProductKey IS NOT NULL\"|select Name,LicenseStatus,PartialProductKey") or [{}])[0]
    return [("Windows", "Activated" if found.get("LicenseStatus") == 1 else "Not activated"), ("Edition", str(found.get("Name") or "?").split(",")[0].replace("(R)", "")), ("Key ends with", str(found.get("PartialProductKey") or "?"))]


def disks() -> list[dict[str, str]]:
    found = []
    for one in table("Get-PhysicalDisk|select FriendlyName,@{n='M';e={\"$($_.MediaType)\"}},@{n='H';e={\"$($_.HealthStatus)\"}},Size,@{n='B';e={\"$($_.BusType)\"}}"):
        kind = str(one.get("M") or "")
        found.append({"name": str(one.get("FriendlyName") or "Drive"), "text": "   ".join(t for t in (kind if kind != "Unspecified" else "", str(one.get("B") or ""), f"{float(one.get('Size') or 0) / 1000**3:.0f} GB") if t), "good": str(one.get("H")) == "Healthy", "state": {"Healthy": "Healthy", "Warning": "Getting old. Save your files", "Unhealthy": "Broken. Save your files now"}.get(str(one.get("H")), str(one.get("H")))})
    return found


def encrypted() -> list[tuple[str, str]]:
    script = "$s=New-Object -ComObject Shell.Application;Get-PSDrive -PSProvider FileSystem|?{$_.Root -match '^[A-Z]:\\\\$'}|%{[pscustomobject]@{d=$_.Name;v=[int]$s.NameSpace($_.Root).Self.ExtendedProperty('System.Volume.BitLockerProtection')}}"
    return [(f"Drive {one['d']}:", {1: "Encrypted", 3: "Being encrypted", 6: "Locked"}.get(one["v"], "Not encrypted")) for one in table(script)]


def ill_devices() -> list[dict[str, str]]:
    return [{"name": str(d.get("FriendlyName") or d.get("InstanceId")), "text": str(d.get("P") or "")} for d in table("Get-PnpDevice -PresentOnly|?{$_.Status -ne 'OK'}|select FriendlyName,InstanceId,@{n='P';e={\"$($_.Problem)\".Replace('CM_PROB_','').Replace('_',' ').ToLower()}}")]


def services() -> list[dict[str, Any]]:
    return [{"name": str(s["Name"]), "title": str(s["DisplayName"]), "on": s.get("State") == "Running", "start": str(s.get("StartMode") or "")} for s in table("Get-CimInstance Win32_Service|sort DisplayName|select Name,DisplayName,State,StartMode")]


def service_do(name: str, what: str) -> str:
    who = quoted(name)
    return admin({"start": f"Start-Service -Name {who}", "stop": f"Stop-Service -Name {who} -Force", "again": f"Restart-Service -Name {who} -Force", "Auto": f"Set-Service -Name {who} -StartupType Automatic", "Manual": f"Set-Service -Name {who} -StartupType Manual", "Disabled": f"Set-Service -Name {who} -StartupType Disabled"}[what])


def problems() -> list[dict[str, str]]:
    """What went wrong in the last three days, each only once."""
    script = "Get-WinEvent -FilterHashtable @{LogName='System','Application';Level=1,2;StartTime=(Get-Date).AddDays(-3)} -MaxEvents 300 -EA SilentlyContinue|group ProviderName,Id|sort Count -Descending|select -First 25 @{n='n';e={$_.Count}},@{n='who';e={$_.Group[0].ProviderName}},@{n='when';e={$_.Group[0].TimeCreated.ToString('yyyy-MM-dd HH:mm')}},@{n='text';e={\"$($_.Group[0].Message)\".Split([char]10)[0].Trim()}}"
    return [{"name": str(e.get("who") or "").removeprefix("Microsoft-Windows-"), "many": str(e.get("n") or 1), "when": str(e.get("when") or ""), "text": str(e.get("text") or "")[:260]} for e in table(script, 120)]


def guard() -> list[tuple[str, str]]:
    found = (table("Get-MpComputerStatus|select RealTimeProtectionEnabled,AntivirusSignatureAge,@{n='Q';e={if($_.QuickScanEndTime){$_.QuickScanEndTime.ToString('yyyy-MM-dd HH:mm')}else{''}}},AMRunningMode") or [{}])[0]
    if not found:
        return [("Virus protection", "Another program does it, or it is off")]
    age = int(found.get("AntivirusSignatureAge") or 0)
    lines = [("Virus protection", "On" if found.get("RealTimeProtectionEnabled") else "Off"), ("Knows new viruses since", "today" if age == 0 else "yesterday" if age == 1 else f"{age} days ago"), ("Last look", str(found.get("Q") or "Never"))]
    lines += [("Found", f"{t['T']}   {t['D']}") for t in table("Get-MpThreatDetection -EA SilentlyContinue|sort InitialDetectionTime -Descending|select -First 5 @{n='T';e={(Get-MpThreat -ThreatID $_.ThreatID -EA SilentlyContinue).ThreatName}},@{n='D';e={$_.InitialDetectionTime.ToString('yyyy-MM-dd')}}")]
    return lines


def scan() -> str:
    tool = os.path.join(os.environ.get("PROGRAMFILES", r"C:\Program Files"), "Windows Defender", "MpCmdRun.exe")
    if not os.path.exists(tool):
        return "Windows Defender is not here."
    try:
        subprocess.run([tool, "-SignatureUpdate"], capture_output=True, timeout=600, creationflags=0x08000000)
        done = subprocess.run([tool, "-Scan", "-ScanType", "1"], capture_output=True, timeout=5400, creationflags=0x08000000)
    except (OSError, subprocess.SubprocessError):
        return "It did not finish."
    return "" if done.returncode == 0 else "It found something. Open Windows Security to see what."


def firewall() -> list[tuple[str, bool]]:
    return [(str(p["Name"]), str(p["E"]) in ("True", "1")) for p in table("Get-NetFirewallProfile|select Name,@{n='E';e={\"$($_.Enabled)\"}}")]


def set_firewall(name: str, on: bool) -> str:
    return admin(f"Set-NetFirewallProfile -Name {quoted(name)} -Enabled {'True' if on else 'False'}")


def restore_point() -> str:
    return admin("Enable-ComputerRestore -Drive \"$env:SystemDrive\\\";Checkpoint-Computer -Description 'NebulaMapper' -RestorePointType MODIFY_SETTINGS")


def who_used(kind: str) -> list[tuple[str, str]]:
    """Which programs used the camera (webcam) or the microphone last."""
    import winreg

    base = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore" + "\\" + kind
    found = []
    for path in (base, base + "\\NonPackaged"):
        for name, facts in win.reg_children(path, winreg.HKEY_CURRENT_USER):
            start, stop = int(facts.get("LastUsedTimeStart") or 0), int(facts.get("LastUsedTimeStop") or 0)
            if start:
                title = name.split("#")[-1].removesuffix(".exe") if "#" in name else name.split("_")[0].split(".")[-1]
                found.append((start, title[:1].upper() + title[1:], stop == 0))
    from nebula_apps.look import when

    return [(title, "Now" if now else when(start / 10_000_000 - 11644473600)) for start, title, now in sorted(found, reverse=True)[:12]]


def variables() -> list[tuple[str, str]]:
    return sorted(((n, str(v)) for n, v in win.reg_values("Environment")), key=lambda v: v[0].lower())


def set_variable(name: str, text: str | None) -> None:
    import winreg

    if text is None:
        win.reg_delete("Environment", name)
    else:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_EXPAND_SZ if "%" in text else winreg.REG_SZ, text)
    win.tell("Environment")


# ------------------------------------------------ looks


def set_lock_picture(path: str) -> str:
    return said(_WAIT + f"[void][Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime];[void][Windows.System.UserProfile.LockScreen,Windows.System.UserProfile,ContentType=WindowsRuntime];$f=Get-It ([Windows.Storage.StorageFile]::GetFileFromPathAsync({quoted(path)})) ([Windows.Storage.StorageFile]);Wait-It ([Windows.System.UserProfile.LockScreen]::SetImageFileAsync($f))")


FITS = [("Fill", "10"), ("Fit", "6"), ("Stretch", "2"), ("Tile", "0t"), ("Middle", "0"), ("Over all screens", "22")]


def fit() -> str:
    style = str(win.reg_get(r"Control Panel\Desktop", "WallpaperStyle", "10"))
    return "0t" if style == "0" and str(win.reg_get(r"Control Panel\Desktop", "TileWallpaper", "0")) == "1" else style


def set_fit(way: str) -> None:
    win.reg_set(r"Control Panel\Desktop", "WallpaperStyle", way.rstrip("t"))
    win.reg_set(r"Control Panel\Desktop", "TileWallpaper", "1" if way.endswith("t") else "0")
    win.set_wallpaper(win.wallpaper())


def savers() -> list[tuple[str, str]]:
    folder = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32")
    names = {"scrnsave.scr": "Black", "ssText3d.scr": "3D text", "Mystify.scr": "Mystify", "Ribbons.scr": "Ribbons", "Bubbles.scr": "Bubbles", "PhotoScreensaver.scr": "Photos"}
    try:
        return [("None", "")] + sorted((names.get(f, f[:-4]), os.path.join(folder, f)) for f in os.listdir(folder) if f.lower().endswith(".scr"))
    except OSError:
        return [("None", "")]


def saver() -> str:
    now = str(win.reg_get(r"Control Panel\Desktop", "SCRNSAVE.EXE", "") or "")
    return next((path for _, path in savers() if path.lower() == now.lower()), now)


def set_saver(path: str) -> None:
    if path:
        win.reg_set(r"Control Panel\Desktop", "SCRNSAVE.EXE", path)
    else:
        win.reg_delete(r"Control Panel\Desktop", "SCRNSAVE.EXE")
    win.spi_param(0x11, int(bool(path)))


def pointer_size() -> int:
    return int(win.reg_get(r"Software\Microsoft\Accessibility", "CursorSize", 1) or 1)


def set_pointer_size(size: int) -> None:
    win.reg_set(r"Software\Microsoft\Accessibility", "CursorSize", size)
    win.reg_set(r"Control Panel\Cursors", "CursorBaseSize", 16 + 16 * size)
    win.user32.SystemParametersInfoW(0x2029, 0, ctypes.c_void_p(16 + 16 * size), 1)


FILTERS = [("Off", -1), ("Gray", 0), ("Turned around", 1), ("Gray and turned around", 2), ("Red and green, weak green", 3), ("Red and green, weak red", 4), ("Blue and yellow", 5)]
_FILTER = r"Software\Microsoft\ColorFiltering"


def color_filter() -> int:
    return int(win.reg_get(_FILTER, "FilterType", 0)) if win.reg_get(_FILTER, "Active", 0) else -1


def set_color_filter(kind: int) -> None:
    """Windows only looks at this when its own shortcut is pressed, so press it."""
    now = color_filter()
    if now == kind:
        return
    win.reg_set(_FILTER, "HotkeyEnabled", 1)
    if now >= 0:
        win.tap(0x5B, 0x11, 0x43)
        time.sleep(0.4)
    if kind >= 0:
        win.reg_set(_FILTER, "FilterType", kind)
        win.tap(0x5B, 0x11, 0x43)


class _Contrast(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("flags", wintypes.DWORD), ("scheme", wintypes.LPWSTR)]


def contrast() -> bool:
    data = _Contrast(ctypes.sizeof(_Contrast), 0, None)
    win.user32.SystemParametersInfoW(0x42, data.size, ctypes.byref(data), 0)
    return bool(data.flags & 1)


def set_contrast(on: bool) -> None:
    data = _Contrast(ctypes.sizeof(_Contrast), 0, None)
    win.user32.SystemParametersInfoW(0x42, data.size, ctypes.byref(data), 0)
    data.flags = data.flags | 1 if on else data.flags & ~1
    win.user32.SystemParametersInfoW(0x43, data.size, ctypes.byref(data), 3)


def set_sounds(on: bool) -> str:
    """The sounds of Windows itself. Off keeps the volume of everything else."""
    return said("Get-ChildItem 'HKCU:\\AppEvents\\Schemes\\Apps\\*\\*'|%{$v='';" + ("$d=Join-Path $_.PSPath '.Default';if(Test-Path $d){$v=(Get-ItemProperty $d).'(default)'};" if on else "") + "$c=Join-Path $_.PSPath '.Current';if(Test-Path $c){Set-Item -Path $c -Value \"$v\"}};Set-Item 'HKCU:\\AppEvents\\Schemes' -Value " + ("'.Default'" if on else "'.None'"))


def sounds() -> bool:
    return win.reg_get(r"AppEvents\Schemes", "", ".Default") != ".None"


def in_thread(work: Callable[[], Any]) -> None:
    win.in_background(work)


def set_accent(color: str) -> str:
    """The one color of Windows, and the lighter and darker ones it wants with it."""
    import winreg

    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))

    def shade(much: float) -> tuple[int, int, int]:
        end = 255 if much > 0 else 0
        return tuple(round(c + (end - c) * abs(much)) for c in (r, g, b))  # type: ignore[return-value]

    colors = [shade(m) for m in (0.6, 0.4, 0.2, 0, -0.2, -0.4, -0.6)]
    palette = b"".join(bytes((*c, 255)) for c in colors) + bytes((247, 99, 12, 0))

    def number(c: tuple[int, int, int], top: int = 255) -> int:
        return top << 24 | c[2] << 16 | c[1] << 8 | c[0]

    place = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent"
    win.reg_set(place, "AccentColorMenu", number(colors[3]))
    win.reg_set(place, "StartColorMenu", number(colors[4]))
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, place, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "AccentPalette", 0, winreg.REG_BINARY, palette)
    dwm = r"Software\Microsoft\Windows\DWM"
    win.reg_set(dwm, "AccentColor", number(colors[3]))
    for name in ("ColorizationColor", "ColorizationAfterglow"):
        win.reg_set(dwm, name, 0xC4000000 | r << 16 | g << 8 | b)
    win.reg_set(r"Control Panel\Desktop", "AutoColorization", 0)
    win.tell("ImmersiveColorSet")
    return ""


def use_key(key: str) -> str:
    """A product key. Windows asks Microsoft whether it is a good one."""
    if not re.fullmatch(r"(?:[A-Za-z0-9]{5}-){4}[A-Za-z0-9]{5}", key):
        return "Write it like XXXXX-XXXXX-XXXXX-XXXXX-XXXXX"
    return admin(f"$s=Get-CimInstance SoftwareLicensingService;[void]($s|Invoke-CimMethod -MethodName InstallProductKey -Arguments @{{ProductKey={quoted(key.upper())}}} -EA Stop);[void]($s|Invoke-CimMethod -MethodName RefreshLicenseStatus)")
