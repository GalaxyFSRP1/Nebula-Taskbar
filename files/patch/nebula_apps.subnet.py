"""Subnet lab: work out an IPv4 network, its hosts and smaller subnets without doing binary by hand."""

import ipaddress
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QPlainTextEdit, QVBoxLayout

from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "subnetlab.json"
PRESETS: tuple[tuple[str, str], ...] = (
    ("Home network 192.168.1.10/24", "192.168.1.10/24"),
    ("Office 10.0.0.0/8", "10.0.0.0/8"),
    ("Small office 172.16.5.0/28", "172.16.5.0/28"),
    ("Point to point 10.0.0.0/30", "10.0.0.0/30"),
    ("One PC 8.8.8.8/32", "8.8.8.8/32"),
    ("Public web server 93.184.216.34/24", "93.184.216.34/24"),
)


def _host_bits(network: ipaddress.IPv4Network) -> tuple[ipaddress.IPv4Address, ipaddress.IPv4Address, int]:
    """First host, last host and how many hosts can be used."""
    if network.prefixlen == 32:
        return network.network_address, network.network_address, 1
    if network.prefixlen == 31:
        return network.network_address, network.broadcast_address, 2
    return network.network_address + 1, network.broadcast_address - 1, network.num_addresses - 2


def _class_of(address: ipaddress.IPv4Address) -> str:
    first = int(address) >> 24
    if first < 128:
        return "A"
    if first < 192:
        return "B"
    if first < 224:
        return "C"
    if first < 240:
        return "D (multicast)"
    return "E (reserved)"


def _kind_of(address: ipaddress.IPv4Address) -> str:
    first = int(address) >> 24
    if address.is_loopback:
        return "Loopback"
    if address.is_link_local:
        return "Link-local"
    if address.is_multicast:
        return "Multicast"
    if first == 0 or first >= 240:
        return "Reserved"
    if address.is_private:
        return "Private"
    if address.is_reserved:
        return "Reserved"
    return "Public"


def parse_network(text: str) -> dict[str, Any]:
    """Read '192.168.1.10/24', '192.168.1.10 255.255.255.0' or a bare IPv4 address and describe the network."""
    raw = " ".join((text or "").strip().split())
    if not raw:
        raise ValueError("Type an IPv4 address like 192.168.1.10/24.")
    if " " in raw:
        pieces = raw.split(" ")
        if len(pieces) != 2:
            raise ValueError("Use one address with /prefix, like 192.168.1.10/24, or an address and a netmask.")
        address, mask = pieces
        try:
            prefix = ipaddress.IPv4Network(f"0.0.0.0/{mask}").prefixlen
        except ValueError:
            raise ValueError(f"'{mask}' is not a subnet mask (try 255.255.255.0 or /24).") from None
        raw = f"{address}/{prefix}"
    if "/" not in raw:
        raw += "/32"
    try:
        interface = ipaddress.IPv4Interface(raw)
    except ipaddress.AddressValueError:
        raise ValueError(f"'{raw}' is not an IPv4 address with a prefix (try 192.168.1.10/24).") from None
    except ValueError:
        raise ValueError(f"'{raw}' has a prefix that is not between /0 and /32.") from None
    network = interface.network
    first, last, usable = _host_bits(network)
    address = interface.ip
    return {
        "input": raw,
        "ip": str(address),
        "cidr": str(network),
        "network": str(network.network_address),
        "prefix": network.prefixlen,
        "netmask": str(network.netmask),
        "wildcard": str(network.hostmask),
        "broadcast": str(network.broadcast_address),
        "first": str(first),
        "last": str(last),
        "usable": usable,
        "total": network.num_addresses,
        "class": _class_of(address),
        "kind": _kind_of(address),
        "ip_int": int(address),
        "ip_hex": f"{int(address):08X}",
    }


def split_network(text: str, new_prefix: int, limit: int = 64) -> dict[str, Any]:
    """Split the network into equal smaller networks of new_prefix bits."""
    info = parse_network(text)
    prefix = info["prefix"]
    try:
        wanted = int(new_prefix)
    except (TypeError, ValueError):
        raise ValueError("Choose a number for the new prefix.") from None
    if wanted < prefix or wanted > 32:
        raise ValueError(f"Choose a prefix between /{prefix} and /32 for splitting {info['cidr']}.")
    network = ipaddress.IPv4Network(info["cidr"], strict=False)
    total = 1 << (wanted - prefix)
    cap = max(1, min(total, limit))
    parts: list[dict[str, Any]] = []
    for index, sub in enumerate(network.subnets(new_prefix=wanted)):
        if index >= cap:
            break
        first, last, usable = _host_bits(sub)
        parts.append({
            "cidr": str(sub),
            "prefix": wanted,
            "network": str(sub.network_address),
            "broadcast": str(sub.broadcast_address),
            "first": str(first),
            "last": str(last),
            "usable": usable,
            "total": sub.num_addresses,
        })
    return {"total": total, "new_prefix": wanted, "truncated": total > cap, "subnets": parts}


def details_text(info: dict[str, Any]) -> str:
    """The network facts as a plain aligned report."""
    rows = (
        ("Address", info["ip"]),
        ("Network", info["cidr"]),
        ("Netmask", info["netmask"]),
        ("Wildcard", info["wildcard"]),
        ("Broadcast", info["broadcast"]),
        ("First host", info["first"]),
        ("Last host", info["last"]),
        ("Usable hosts", f"{info['usable']:,}"),
        ("All addresses", f"{info['total']:,}"),
        ("Class", info["class"]),
        ("Type", info["kind"]),
        ("As a number", f"{info['ip_int']:,}"),
        ("As hex", info["ip_hex"]),
    )
    return "\n".join(f"{name:<15}{value}" for name, value in rows)


def subnets_text(result: dict[str, Any], most: int = 32) -> str:
    """Up to 'most' subnets in a compact list, plus a note when there are more."""
    lines: list[str] = []
    for part in result["subnets"][:most]:
        if part["prefix"] == 32:
            hosts = "one address"
        elif part["prefix"] == 31:
            hosts = "2 point-to-point addresses"
        else:
            hosts = f"{part['usable']:,} hosts"
        lines.append(f"{part['cidr']:<19} {part['first']} - {part['last']}   {hosts}")
    if result["total"] > len(result["subnets"]) or result["total"] > most:
        lines.append(f"... and {result['total'] - min(most, len(result['subnets'])):,} more subnets in all.")
    return "\n".join(lines)


class SubnetLab(NebulaWindow):
    app_name, app_code = "Subnet lab", "\ue774"

    def __init__(self, _: str = ""):
        super().__init__("Subnet lab", (880, 640), (640, 460))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.quiet = True
        self.info: dict[str, Any] | None = None
        self.split: dict[str, Any] | None = None
        self.want = 26
        try:
            self.want = max(1, min(32, int(saved.get("prefix") or 26)))
        except (TypeError, ValueError):
            self.want = 26
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(9)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Subnet lab", "h2"))
        top.addStretch(1)
        top.addWidget(label("Examples", "dim"))
        self.presets = Combo()
        self.presets.setAccessibleName("Network examples")
        self.presets.addItem("Choose one...")
        for name, _ in PRESETS:
            self.presets.addItem(name)
        self.presets.setMinimumWidth(210)
        self.presets.currentIndexChanged.connect(self._preset)
        top.addWidget(self.presets)
        room.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(label("Address", "dim"))
        self.pattern = QLineEdit()
        self.pattern.setPlaceholderText("192.168.1.10/24 or 192.168.1.10 255.255.255.0")
        self.pattern.setAccessibleName("IPv4 address and prefix")
        self.pattern.setClearButtonEnabled(True)
        self.pattern.setMinimumHeight(38)
        self.pattern.textChanged.connect(self._show)
        self.pattern.editingFinished.connect(self._save)
        row.addWidget(self.pattern, 1)
        room.addLayout(row)

        self.heading = label("", "h2", True)
        self.heading.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        room.addWidget(self.heading)

        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setMinimumHeight(190)
        self.details.setStyleSheet("QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 13px; }")
        room.addWidget(self.details, 1)

        split_row = QHBoxLayout()
        split_row.setSpacing(8)
        split_row.addWidget(label("Split into", "dim"))
        self.split_at = Combo()
        self.split_at.setAccessibleName("New prefix size")
        self.split_at.setMinimumWidth(90)
        self.split_at.currentIndexChanged.connect(self._picked_split)
        split_row.addWidget(self.split_at)
        self.split_note = label("", "dim", True)
        split_row.addWidget(self.split_note, 1)
        split_row.addWidget(button("Copy subnets", self._copy_split, "", "Copy the list of smaller subnets"))
        room.addLayout(split_row)

        self.parts = QPlainTextEdit()
        self.parts.setReadOnly(True)
        self.parts.setPlaceholderText("Smaller subnets appear here.")
        self.parts.setMinimumHeight(120)
        self.parts.setMaximumHeight(175)
        self.parts.setStyleSheet("QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 12px; }")
        room.addWidget(self.parts)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.said = label("Type an IPv4 address with a prefix, or choose an example.", "dim", True)
        foot.addWidget(self.said, 1)
        foot.addWidget(button("Copy network", self._copy_network, "", "Copy the network address with its prefix"))
        foot.addWidget(button("Copy details", self._copy_details, "main", "Copy all the network facts"))
        room.addLayout(foot)
        self.body.addLayout(room, 1)

        self.pattern.setText(str(saved.get("input") or "192.168.1.10/24"))
        self.quiet = False
        self._show()

    def _preset(self, index: int) -> None:
        if index <= 0 or index > len(PRESETS):
            return
        _, text = PRESETS[index - 1]
        self.pattern.setText(text)
        self.presets.blockSignals(True)
        self.presets.setCurrentIndex(0)
        self.presets.blockSignals(False)
        self.pattern.setFocus()

    def _show(self) -> None:
        text = self.pattern.text()
        self.info = None
        self.split = None
        try:
            info = parse_network(text)
        except ValueError as error:
            self.heading.setText("Check the address")
            self.details.setPlainText("")
            self.parts.setPlainText("")
            self.split_note.setText("")
            self.said.setText(str(error))
            self.said.setStyleSheet("color: #ff8da1;")
            return
        self.info = info
        self.heading.setText(f"{info['cidr']}  -  {info['usable']:,} usable hosts")
        self.details.setPlainText(details_text(info))
        self.said.setStyleSheet("")
        self.said.setText(f"{info['ip']} is in {info['cidr']} ({info['kind'].lower()}). Nothing leaves this PC.")
        choices = list(range(info["prefix"] + 1, 33))
        self.split_at.blockSignals(True)
        self.split_at.clear()
        if not choices:
            self.split_at.addItem("/32")
            self.split_at.setEnabled(False)
        else:
            self.split_at.setEnabled(True)
            for prefix in choices:
                self.split_at.addItem(f"/{prefix}")
            want = self.want if self.want in choices else (26 if 26 in choices else choices[0])
            self.split_at.setCurrentIndex(choices.index(want))
            self.want = want
        self.split_at.blockSignals(False)
        self._split()

    def _picked_split(self, _: int) -> None:
        if self.quiet or not self.info:
            return
        shown = self.split_at.currentText().lstrip("/")
        if shown.isdigit():
            self.want = int(shown)
            self._split()

    def _split(self) -> None:
        if self.quiet or not self.info:
            return
        choices = list(range(self.info["prefix"] + 1, 33))
        if not choices:
            self.split = None
            self.parts.setPlainText("")
            self.split_note.setText("A /32 is one address, so it cannot be split into smaller networks.")
            return
        new_prefix = self.want if self.want in choices else choices[0]
        try:
            result = split_network(self.pattern.text(), new_prefix, limit=64)
        except ValueError as error:
            self.split = None
            self.parts.setPlainText("")
            self.split_note.setText(str(error))
            return
        self.split = result
        count = result["total"]
        self.split_note.setText(f"{count:,} subnet{'s' if count != 1 else ''} of /{new_prefix}, {result['subnets'][0]['usable']:,} host{'s' if result['subnets'][0]['usable'] != 1 else ''} each" + (" (first 64 shown)" if result["truncated"] else ""))
        self.parts.setPlainText(subnets_text(result, 24))

    def _copy_network(self) -> None:
        if not self.info:
            toast(self, "There is no network to copy yet.")
            return
        QApplication.clipboard().setText(self.info["cidr"])
        toast(self, f"Copied {self.info['cidr']}.")

    def _copy_details(self) -> None:
        if not self.info:
            toast(self, "There is no network to copy yet.")
            return
        QApplication.clipboard().setText(details_text(self.info))
        toast(self, "Copied the network details.")

    def _copy_split(self) -> None:
        if not self.split:
            toast(self, "There are no subnets to copy yet.")
            return
        QApplication.clipboard().setText(subnets_text(self.split, 256))
        toast(self, f"Copied {len(self.split['subnets'])} subnets.")

    def _save(self) -> None:
        if self.quiet:
            return
        write_json(art(DATA), {"input": self.pattern.text().strip(), "prefix": self.want})

    def closeEvent(self, a0: Any) -> None:
        self._save()
        super().closeEvent(a0)
