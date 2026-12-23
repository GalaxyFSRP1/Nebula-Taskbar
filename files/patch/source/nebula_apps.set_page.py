"""What the settings do themselves instead of sending you to the settings of the system: networks, Bluetooth, printers,
the clock, people, the battery and the screens. set_more.py has the rest."""

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QApplication, QLineEdit, QMenu, QVBoxLayout, QWidget

from nebula_apps import warm, win
from nebula_apps.look import Ask, NebulaWindow, Switch, button, label, look, style, toast
from nebula_apps.pages import Row
from nebula_apps.routine_page import _line

if TYPE_CHECKING:
    from nebula_apps.settings import Settings

log = logging.getLogger("nebula")
BAD = object()  # the answer when it did not work


def side() -> Any:
    """What really does it: winset on Windows, sets on Linux."""
    if win.LINUX:
        from nebula_bar import sets

        return sets
    from nebula_apps import winset

    return winset


def battery_words(full: float, first: float, times: int, name: str = "") -> list[tuple[str, str]]:
    import psutil

    lines: list[tuple[str, str]] = []
    if now := psutil.sensors_battery():
        lines.append(("Now", f"{now.percent:.0f}%" + (", charging" if now.power_plugged else f", {now.secsleft // 3600} h {now.secsleft // 60 % 60} min left" if now.secsleft and 0 < now.secsleft < 200000 else "")))
    if full and first:
        share = min(100, round(100 * full / first))
        lines.append(("Health", f"{share}% of what it was" + (". Good" if share >= 80 else ". Getting old" if share >= 60 else ". Think about a new one")))
        lines.append(("It holds", f"{full:.1f} Wh now, {first:.1f} Wh when it was new"))
    if times:
        lines.append(("Charged", f"{times} times"))
    if name:
        lines.append(("Name", name))
    return lines or [("Battery", "It tells nothing about itself.")]


def wifi_code(name: str, password: str) -> str:
    """What a phone reads to join this Wi-Fi."""

    def plain(text: str) -> str:
        return "".join("\\" + c if c in '\\;,:"' else c for c in text)

    return f"WIFI:T:{'WPA' if password else 'nopass'};S:{plain(name)};" + (f"P:{plain(password)};" if password else "") + ";"


class Place(QWidget):
    """A part of a page that asks in the background, and can ask again. show makes the cards for an answer."""

    def __init__(self, work: Callable[[], Any], show: Callable[[Any], list[QWidget]], words: str = "One moment...", now: bool = True):
        super().__init__()
        self.work, self.make, self.words = work, show, words
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(6)
        self.turn = 0  # only the newest answer counts
        if now:
            self.look()

    def fill(self, parts: list[QWidget]) -> None:
        while item := self.column.takeAt(0):
            if old := item.widget():
                old.hide()
                old.deleteLater()
        for part in parts:
            self.column.addWidget(part)

    def look(self, work: Callable[[], Any] | None = None) -> None:
        from nebula_apps.settings import Later, card

        self.turn += 1
        turn, job = self.turn, work or self.work
        if not self.column.count():
            self.fill([card(self.words)])

        def ask() -> Any:
            try:
                return job()
            except Exception:
                log.warning("A part of the settings got no answer", exc_info=True)
                return BAD

        def give(answer: Any) -> None:
            if turn != self.turn:
                return
            try:
                self.fill([card(f"{win.SYSTEM} did not answer", "", button("Try again", self.look))] if answer is BAD else self.make(answer))
            except RuntimeError:
                raise
            except Exception:
                log.warning("A part of the settings could not be shown", exc_info=True)

        Later(self, ask, give)


class Arrange(QWidget):
    """The screens as they stand on your desk. Drag one to where it is."""

    moved = pyqtSignal()

    def __init__(self, screens: list[dict[str, Any]]):
        super().__init__()
        self.screens = screens
        self.held = -1
        self.at = QPointF()
        self.setFixedHeight(230)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._fix()

    def _fix(self) -> None:
        s = self.screens
        self.left, self.top = min(o["x"] for o in s), min(o["y"] for o in s)
        self.wide, self.high = max(o["x"] + o["w"] for o in s) - self.left, max(o["y"] + o["h"] for o in s) - self.top

    def scale(self) -> float:
        return min((self.width() - 60) / max(1, self.wide), (self.height() - 50) / max(1, self.high)) * 0.82

    def rect_of(self, one: dict[str, Any]) -> QRectF:
        much = self.scale()
        x, y = (self.width() - self.wide * much) / 2, (self.height() - self.high * much) / 2
        return QRectF(x + (one["x"] - self.left) * much, y + (one["y"] - self.top) * much, one["w"] * much, one["h"] * much)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i, one in enumerate(self.screens):
            box = self.rect_of(one).adjusted(2, 2, -2, -2)
            color = QColor(look.colors[0])
            color.setAlpha(120 if i == self.held else 62)
            paint.setBrush(color)
            paint.setPen(QColor(look.colors[0]))
            paint.drawRoundedRect(box, 7, 7)
            paint.setPen(QColor("white"))
            paint.drawText(box, Qt.AlignmentFlag.AlignCenter, f"{i + 1}\n{one['w']} x {one['h']}" + ("\nMain" if one["main"] else ""))

    def mousePressEvent(self, a0: Any) -> None:
        self.at = a0.position()
        self.held = next((i for i, one in enumerate(self.screens) if self.rect_of(one).contains(self.at)), -1)
        self.update()

    def mouseMoveEvent(self, a0: Any) -> None:
        if self.held < 0:
            return
        one, much = self.screens[self.held], self.scale()
        step = a0.position() - self.at
        one["x"] += round(step.x() / much)
        one["y"] += round(step.y() / much)
        self.at = a0.position()
        self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        if self.held < 0:
            return
        one, others = self.screens[self.held], [o for i, o in enumerate(self.screens) if i != self.held]
        self.held = -1
        if others:
            snap(one, others)
        self._fix()
        self.update()
        self.moved.emit()


def snap(one: dict[str, Any], others: list[dict[str, Any]]) -> None:
    """Screens must touch and never lie over each other, so it goes to the nearest side of another one."""

    def keep(value: int, low: int, high: int) -> int:
        return max(low, min(high, value))

    spots = []
    for o in others:
        y, x = keep(one["y"], o["y"] - one["h"] + 40, o["y"] + o["h"] - 40), keep(one["x"], o["x"] - one["w"] + 40, o["x"] + o["w"] - 40)
        for edge in (o["y"], o["y"] + o["h"] - one["h"], o["y"] + (o["h"] - one["h"]) // 2):
            if abs(y - edge) < 160:
                y = edge
                break
        for edge in (o["x"], o["x"] + o["w"] - one["w"], o["x"] + (o["w"] - one["w"]) // 2):
            if abs(x - edge) < 160:
                x = edge
                break
        spots += [(o["x"] - one["w"], y), (o["x"] + o["w"], y), (x, o["y"] - one["h"]), (x, o["y"] + o["h"])]

    def lies_over(spot: tuple[int, int]) -> bool:
        return any(spot[0] < o["x"] + o["w"] and o["x"] < spot[0] + one["w"] and spot[1] < o["y"] + o["h"] and o["y"] < spot[1] + one["h"] for o in others)

    free = [s for s in spots if not lies_over(s)] or spots
    one["x"], one["y"] = min(free, key=lambda s: (s[0] - one["x"]) ** 2 + (s[1] - one["y"]) ** 2)


class SetParts(NebulaWindow):
    # ------------------------------------------------ helpers

    def _do(self, work: Callable[[], Any], after: Callable[[], Any] | None = None, words: str = "Done", busy: str = "One moment...") -> None:
        """Changes something in the background. The work gives back what went wrong, or nothing."""
        from nebula_apps.settings import Later

        toast(self, busy)

        def go() -> Any:
            try:
                return work()
            except Exception:
                log.warning("A setting could not be changed", exc_info=True)
                return f"{win.SYSTEM} did not answer."

        def done(wrong: Any) -> None:
            if isinstance(wrong, str) and wrong:
                Ask(self, "That did not work", wrong, [("OK", None)])
            elif words:
                toast(self, words)
            if after:
                after()

        Later(self, go, done)

    def _fold(self, title: str, hint: str, work: Callable[[], Any], show: Callable[[Any], list[QWidget]], name: str = "Show", sign: str = "", words: str = "One moment...") -> list[QWidget]:
        """A card with a button. Only a click asks the system, because some answers take a while."""
        from nebula_apps.settings import card

        place = Place(work, show, words, False)
        place.hide()

        def press() -> None:
            if place.isVisible():
                place.hide()
                place.turn += 1
                go.setText(name)
            else:
                place.fill([])
                place.show()
                place.look()
                go.setText("Hide")

        go = button(name, press)
        return [card(title, hint, go, sign), place]

    def _more(self, *things: tuple[str, Callable[[], Any]]) -> QWidget:
        """The small button with three dots."""

        def show() -> None:
            menu = QMenu(self)
            menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            menu.setStyleSheet(style())
            for name, call in things:
                if spot := menu.addAction(name):
                    spot.triggered.connect(lambda _=False, call=call: call())
            menu.popup(made.mapToGlobal(made.rect().bottomLeft()))

        made = button("\ue712", show, "tool", "More")
        return made

    def _sure(self, title: str, text: str, name: str, call: Callable[[], Any]) -> None:
        Ask(self, title, text, [(name, call), ("Cancel", None)])

    @staticmethod
    def _slow_switch(on: bool, call: Callable[[bool], Any]) -> Switch:
        made = Switch(on)
        made.changed.connect(call)
        return made

    # ------------------------------------------------ Wi-Fi

    def _part_wifi(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()

        def join(one: dict[str, Any]) -> None:
            name = one["name"]
            if one["known"] or not one["locked"]:
                self._do(lambda: do.wifi_join(name, known=one["known"]), place.look, f"Connected to {name}", f"Connecting to {name}...")
            elif one["company"]:
                self._company(name, place.look)
            else:
                ask(name)

        def ask(name: str, hidden: bool = False) -> None:
            question = Ask(self, name, "The password is on the back of most routers.", [("Connect", lambda text: self._do(lambda: do.wifi_join(name, text, hidden=hidden), place.look, f"Connected to {name}", f"Connecting to {name}...")), ("Cancel", None)], "")
            if question.field:
                question.field.setEchoMode(QLineEdit.EchoMode.Password)
                question.field.setPlaceholderText("Password")

        def show(answer: tuple[list[dict[str, Any]], str]) -> list[QWidget]:
            networks, why = answer
            again = button("\ue72c", lambda: place.look(lambda: do.wifi_list(True)), "tool", "Look again")
            hidden = lambda: Ask(self, "What is it called?", "A network that hides its name.", [("Next", lambda name: ask(name, True) if name.strip() else None), ("Cancel", None)], "")  # noqa: E731
            parts: list[QWidget] = [card("Networks near you", why, _line(button("Hidden network", hidden), again), "\ue701")]
            for one in networks[:30]:
                if one["hidden"]:
                    continue
                name = one["name"]
                state = ["Connected"] if one["on"] else []
                state += [f"{one['strength']}%", "locked" if one["locked"] else "open to everybody"] + (["saved"] if one["known"] and not one["on"] else [])
                things: list[tuple[str, Callable[[], Any]]] = []
                if one["known"]:
                    things = [
                        ("Show the password", lambda name=name: self._wifi_password(name)),
                        ("Don't connect by itself" if one["auto"] else "Connect by itself", lambda name=name, on=not one["auto"]: self._do(lambda: do.wifi_auto(name, on), place.look)),
                        ("Forget it", lambda name=name: self._do(lambda: do.wifi_forget(name), place.look, "Forgotten")),
                    ]
                go = button("Disconnect", lambda name=name: self._do(lambda: do.wifi_leave(name), lambda: QTimer.singleShot(1200, place.look))) if one["on"] else button("Connect", lambda one=one: join(one))
                sign = ("\ue871", "\ue872", "\ue873", "\ue874", "\ue701")[min(4, one["strength"] // 20)]
                parts.append(card(name, ", ".join(state), _line(go, *([self._more(*things)] if things else [])), sign))
            return parts

        place = Place(do.wifi_list, show, "Looking for networks...")
        clock = QTimer(place)
        clock.timeout.connect(lambda: place.look() if place.isVisible() and not QApplication.activePopupWidget() else None)
        clock.start(15000)

        def saved(names: list[str]) -> list[QWidget]:
            return [card(n, "", self._more(("Show the password", lambda n=n: self._wifi_password(n)), ("Forget it", lambda n=n: self._do(lambda: do.wifi_forget(n), self.again, "Forgotten")))) for n in names] or [card("None yet")]

        return [place, *self._fold("Saved networks", "Also the ones that are far away now.", do.wifi_saved, saved)]

    def _company(self, name: str, after: Callable[[], Any]) -> None:
        """A network of a school or a company, with a name and a password."""
        if not win.LINUX:
            win.open_it("ms-availablenetworks:")  # the small list next to the clock. Only it can ask for these
            toast(self, "Pick it in the list. Windows asks for your name and password there.")
            return
        do = side()

        def second(user: str) -> None:
            question = Ask(self, name, "And your password?", [("Connect", lambda text: self._do(lambda: do.wifi_company(name, user, text), after, f"Connected to {name}")), ("Cancel", None)], "")
            if question.field:
                question.field.setEchoMode(QLineEdit.EchoMode.Password)

        Ask(self, name, "Your name there, often the same as your email.", [("Next", second), ("Cancel", None)], "")

    def _wifi_password(self, name: str) -> None:
        from nebula_apps.settings import Later

        def show(text: str | None) -> None:
            if text is None:
                Ask(self, name, f"{win.SYSTEM} does not tell the password of this one.", [("OK", None)])
                return

            def code() -> None:
                from nebula_apps import qr

                qr.Card(wifi_code(name, text)).come()

            def copy() -> None:
                if board := QApplication.clipboard():
                    board.setText(text)
                toast(self, "Copied")

            Ask(self, name, text or "It has no password.", [("QR code for a phone", code), ("Copy", copy), ("Close", None)])

        Later(self, lambda: side().wifi_password(name), show)

    # ------------------------------------------------ Bluetooth and printers

    def _part_bluetooth(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()

        def act(one: dict[str, Any], what: str) -> None:
            words = {"Pair": "Added", "Remove": "Removed", "Connect": "Connected", "Disconnect": "Disconnected"}[what]
            self._do(lambda: do.blue_do(one, what), lambda: (place.look(), near.hide() if what == "Pair" else None), words)

        def show(devices: list[dict[str, Any]]) -> list[QWidget]:
            parts = []
            for one in devices:
                state = ("Connected" if one["on"] else "Not connected") + (f", battery {one['battery']}%" if one.get("battery") is not None else "")
                go = [button("Disconnect" if one["on"] else "Connect", lambda one=one: act(one, "Disconnect" if one["on"] else "Connect"))] if one["audio"] else []
                ask = lambda one=one: self._sure(f"Remove {one['name']}?", "To use it again you have to add it again.", "Remove", lambda: act(one, "Remove"))  # noqa: E731
                parts.append(card(one["name"], state, _line(*go, button("Remove", ask)), "\ue702"))
            return parts or [card("No devices yet", "Turn on pairing on the device and press Add.")]

        def found(devices: list[dict[str, Any]]) -> list[QWidget]:
            return [card(one["name"], "New", button("Add", lambda one=one: act(one, "Pair"), "main"), "\ue702") for one in devices] or [card("Nothing new found", "Put the device in pairing mode, often by holding its Bluetooth button until a light blinks.", button("Look again", near.look))]

        place = Place(do.blue_list, show, "Looking for your devices...")
        near = Place(lambda: do.blue_list(True), found, "Looking around, about 12 seconds...", False)
        near.hide()

        def add() -> None:
            near.fill([])
            near.show()
            near.look()

        return [card("Add a device", "Headphones, a controller, a keyboard, a phone.", button("Add", add, "main"), "\ue702"), near, place]

    def _part_printers(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()

        def show(all_: list[dict[str, Any]]) -> list[QWidget]:
            parts: list[QWidget] = [card("Add a printer", "Most show up by themselves in the same network.", button("Add", lambda: self._do(do.add_printer, None, "")), "\ue749")]
            for one in all_:
                name = one["name"]
                act = lambda what, name=name, words="Done": self._do(lambda: do.printer_do(name, what), place.look, words)  # noqa: E731
                more = self._more(("Print a test page", lambda act=act: act("test", words="Sent")), ("Empty its list", lambda act=act: act("clear", words="Empty")), ("Remove it", lambda act=act, name=name: self._sure(f"Remove {name}?", "", "Remove", lambda: act("remove", words="Removed"))))
                go = [label("Standard", "dim")] if one["on"] else [button("Make standard", lambda act=act: act("use"))]
                parts.append(card(name, one["text"], _line(*go, more), "\ue749"))
            return parts

        place = Place(do.printers, show, "Looking for printers...")
        return [place]

    # ------------------------------------------------ the network

    def _part_adapters(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        do = side()

        def show(all_: list[dict[str, Any]]) -> list[QWidget]:
            parts: list[QWidget] = []
            for one in all_:
                name = one["name"]
                facts = [one["title"], "Connected" if one["up"] else "Off" if one["off"] else "Not connected", one["speed"], one["address"], "MAC " + one["mac"] if one["mac"] else ""]
                on = self._slow_switch(not one["off"], lambda now, name=name: self._do(lambda: do.set_adapter(name, now), place.look))
                parts.append(card(name, "   ".join(f for f in facts if f), on, "\ue839"))
                if not one["up"]:
                    continue
                known = [value for _, value in do.DNS]
                choices = do.DNS + ([(one["dns"], one["dns"])] if one["dns"] not in known else []) + [("My own...", "own")]

                def dns(value: str, name: str = name, now: str = one["dns"]) -> None:
                    if value == "own":
                        Ask(self, "Your DNS server", "One or two, with a space between them. Like 1.1.1.1 1.0.0.1", [("Use it", lambda text: self._do(lambda: do.set_dns(name, text), place.look)), ("Cancel", place.look)], now)
                    else:
                        self._do(lambda: do.set_dns(name, value), place.look)

                parts.append(card("DNS", f"It finds the address of websites. Now {one['now']}" if one["now"] else "It finds the address of websites.", Pick(choices, one["dns"], dns)))
                if one["trust"] is not None:
                    parts.append(card("Other devices may see this PC", "On at home, off in a cafe or a hotel.", self._slow_switch(one["trust"], lambda now, one=one: self._do(lambda: do.set_trust(one["name"], now), place.look))))
            return parts or [card("No network adapters found")]

        place = Place(do.adapters, show)
        parts: list[QWidget] = [place, card("Get a new address", "Helps when the internet is stuck.", button("Do it", lambda: self._do(do.new_address, lambda: QTimer.singleShot(1500, place.look), busy="Asking the router...")))]
        if hasattr(do, "reset_network"):
            parts.append(card("Start over with the network", "Puts all of it back to how it was when the PC was new. Restart it afterwards.", button("Reset", lambda: self._sure("Reset the network?", "Saved Wi-Fi stays. VPN programs may have to be installed again.", "Reset", lambda: self._do(do.reset_network, None, "Now restart your PC")))))
        return parts

    def _part_vpn(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        do = side()

        def add() -> None:
            if win.LINUX:
                from PyQt6.QtWidgets import QFileDialog

                path, _kind = QFileDialog.getOpenFileName(self, "The file from your VPN", win.known_folder("Downloads"), "VPN (*.ovpn *.conf)")
                if path:
                    self._do(lambda: do.vpn_add("", path, "openvpn" if path.endswith(".ovpn") else "wireguard"), place.look, "Added")
                return
            name, server, secret = QLineEdit(), QLineEdit(), QLineEdit()
            for field, words, wide in ((name, "Name", 150), (server, "Server", 190), (secret, "Key, if there is one", 160)):
                field.setPlaceholderText(words)
                field.setFixedWidth(wide)
            kind = Pick(do.VPN_KINDS, "Automatic", lambda _: None)
            go = button("Add", lambda: self._do(lambda: do.vpn_add(name.text().strip(), server.text().strip(), kind.currentData(), secret.text()), place.look, "Added") if name.text().strip() and server.text().strip() else toast(self, "It needs a name and a server"), "main")
            place.column.addWidget(card("New VPN", "Your name and password come when you connect.", _line(name, server)))
            place.column.addWidget(card("", "", _line(secret, kind, go)))
            name.setFocus()

        def show(all_: list[dict[str, Any]]) -> list[QWidget]:
            parts: list[QWidget] = [card("Add a VPN", "From the file you got: .ovpn or .conf." if win.LINUX else "For the kinds Windows knows. Most VPNs have their own program.", button("Add", add), "\ue705")]
            for one in all_:
                name = one["name"]
                on = self._slow_switch(one["on"], lambda now, name=name: self._do(lambda: do.vpn_do(name, "on" if now else "off"), place.look))
                parts.append(card(name, "   ".join(t for t in (one["server"], one["kind"]) if t), _line(self._more(("Remove it", lambda name=name: self._do(lambda: do.vpn_do(name, "remove"), place.look, "Removed"))), on)))
            return parts

        place = Place(do.vpns, show)
        return [place]

    def _part_proxy(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        do = side()

        def show(now: dict[str, str] | None) -> list[QWidget]:
            if now is None:
                return [card("Proxy", "This desktop has no setting for it.")]
            parts: list[QWidget] = []

            def choose(mode: str) -> None:
                if mode == "off":
                    self._do(lambda: do.set_proxy("off"), place.look)
                    return
                text = "Write it like 192.168.0.1:8080" if mode == "manual" else "The address of the script."
                Ask(self, "Proxy", text, [("Use it", lambda typed: self._do(lambda: do.set_proxy(mode, typed.strip() if mode == "manual" else now["server"], typed.strip() if mode == "script" else "", now["not"]), place.look)), ("Cancel", place.look)], now["server"] if mode == "manual" else now["script"])

            parts.append(card("Proxy", {"manual": now["server"], "script": now["script"]}.get(now["mode"], "Most people don't need one."), Pick([("Off", "off"), ("One server", "manual"), ("A script", "script")], now["mode"], choose), "\ue774"))
            return parts

        place = Place(do.proxy, show)
        return [place]

    def _part_hotspot(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()

        def show(now: dict[str, Any] | None) -> list[QWidget]:
            if now is None:
                return [card("Mobile hotspot", "This PC can't do it. It needs Wi-Fi and a connection to share.", None, "\ue88a")]

            def change() -> None:
                def second(name: str) -> None:
                    if name.strip():
                        Ask(self, "And the password?", "8 letters or more.", [("Save", lambda text: self._do(lambda: do.name_hotspot(name.strip(), text), place.look, "Saved")), ("Cancel", None)], now["password"])

                Ask(self, "What should it be called?", "", [("Next", second), ("Cancel", None)], now["name"])

            def code() -> None:
                from nebula_apps import qr

                qr.Card(wifi_code(now["name"], now["password"])).come()

            on = self._slow_switch(now["on"], lambda go: self._do(lambda: do.set_hotspot(go), lambda: QTimer.singleShot(1200, place.look), "On" if go else "Off"))
            state = now["name"] + (f"   password {now['password']}" if now["password"] else "") + (f"   {now['many']} connected" if now["many"] else "")
            return [card("Mobile hotspot", state, _line(self._more(("Name and password", change), *([("QR code for a phone", code)] if now["password"] else [])), on), "\ue88a")]

        place = Place(do.hotspot, show)
        return [place]

    # ------------------------------------------------ time and language

    def _part_zone(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        do = side()

        def show(answer: tuple[list[tuple[str, str]], str, bool]) -> list[QWidget]:
            zones, now, auto = answer
            pick = Pick(zones, now, lambda key: self._do(lambda: do.set_zone(key), place.look))
            pick.setMaximumWidth(330)
            parts: list[QWidget] = [card("Time zone", "", pick, "\ue774"), card("Set the clock by itself", "From the internet.", self._slow_switch(auto, lambda on: self._do(lambda: do.set_auto_time(on), place.look)))]
            if auto and hasattr(do, "sync_time"):
                parts.append(card("Is the clock wrong?", "", button("Set it now", lambda: self._do(do.sync_time, None, "The clock is right again"))))
            if not auto:
                from datetime import datetime

                ask = lambda: Ask(self, "Set the clock", "Year-month-day hour:minute", [("Set", lambda text: self._do(lambda: do.set_clock(text.strip()), None) if _is_time(text.strip()) else toast(self, "Write it like 2026-12-31 23:59")), ("Cancel", None)], datetime.now().strftime("%Y-%m-%d %H:%M"))  # noqa: E731
                parts.append(card("Set the clock by hand", "", button("Set", ask)))
            return parts

        place = Place(lambda: (do.zones(), do.zone(), do.auto_time()), show)
        return [place]

    def _part_languages(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        do = side()
        common = [("Add one...", ""), ("English (US)", "en-US"), ("English (UK)", "en-GB"), ("Español", "es-ES"), ("Español (México)", "es-MX"), ("Français", "fr-FR"), ("Deutsch", "de-DE"), ("Italiano", "it-IT"), ("Português (Brasil)", "pt-BR"), ("Português", "pt-PT"), ("Nederlands", "nl-NL"), ("Polski", "pl-PL"), ("Svenska", "sv-SE"), ("Norsk", "nb-NO"), ("Dansk", "da-DK"), ("Suomi", "fi-FI"), ("Čeština", "cs-CZ"), ("Magyar", "hu-HU"), ("Română", "ro-RO"), ("Ελληνικά", "el-GR"), ("Türkçe", "tr-TR"), ("Українська", "uk-UA"), ("Русский", "ru-RU"), ("العربية", "ar-SA"), ("עברית", "he-IL"), ("हिन्दी", "hi-IN"), ("ไทย", "th-TH"), ("Tiếng Việt", "vi-VN"), ("Bahasa Indonesia", "id-ID"), ("日本語", "ja-JP"), ("한국어", "ko-KR"), ("简体中文", "zh-Hans-CN"), ("繁體中文", "zh-Hant-TW")]

        def show(all_: list[dict[str, str]]) -> list[QWidget]:
            there = {one["tag"] for one in all_}
            add = Pick([c for c in common if c[1] not in there], "", lambda tag: self._do(lambda: do.add_language(tag), place.look, "Added. Win+Space changes between them") if tag else None)
            parts: list[QWidget] = [card("Keyboards and languages", "Win+Space changes between them.", add, "\ue765")]
            for i, one in enumerate(all_):
                parts.append(card(one["name"], "The first one" if i == 0 else "", button("Remove", lambda one=one: self._do(lambda: do.drop_language(one["tag"]), place.look, "Removed")) if len(all_) > 1 else None))
            return parts

        place = Place(do.languages, show)
        return [place]

    # ------------------------------------------------ people

    def _part_users(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()

        def show(all_: list[dict[str, Any]]) -> list[QWidget]:
            new = lambda: Ask(self, "What is the new user called?", "It gets its own desktop and files on this PC. No email needed.", [("Add", lambda name: self._do(lambda: do.add_user(name.strip()), place.look, "Added") if name.strip() else None), ("Cancel", None)], "")  # noqa: E731
            parts: list[QWidget] = [card("Add a user", "For somebody else on this PC.", button("Add", new), "\ue77b")]
            for one in all_:
                name = one["name"]
                facts = ["You" if one["me"] else "", "administrator" if one["admin"] else "normal user", f"last here {one['last']}" if one["last"] else ""]
                act = lambda what, name=name, words="Done": self._do(lambda: do.user_do(name, what), place.look, words)  # noqa: E731
                things: list[tuple[str, Callable[[], Any]]] = [("Another name to show", lambda one=one: Ask(self, "Name to show", "", [("Save", lambda text: self._do(lambda: do.rename_user(one["name"], text.strip()), place.look, "Saved") if text.strip() else None), ("Cancel", None)], one["full"] or one["name"]))]
                if one["me"]:
                    things.append(("Change my password", self._password))
                else:
                    things += [("Make a normal user" if one["admin"] else "Make an administrator", lambda act=act, one=one: act("plain" if one["admin"] else "admin")), ("Remove", lambda act=act, name=name: self._sure(f"Remove {name}?", "This user can't sign in any more. The files stay in the folder of users.", "Remove", lambda: act("remove", words="Removed")))]
                parts.append(card(one["full"] or name, ", ".join(f for f in facts if f), self._more(*things), "\ue77b"))
            return parts

        place = Place(do.users, show)
        return [place]

    def _password(self) -> None:
        if win.LINUX:
            side().new_password()
            return
        # Nobody else may ask for a password of Windows, so this is the screen it has for that
        Ask(self, "Change my password", "Press Ctrl+Alt+Delete and pick Change a password. Windows lets no program do this for you.", [("OK", None)])

    # ------------------------------------------------ battery and power

    def _part_battery(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        do = side()
        return self._later_pairs(do.battery) if do.has_battery() else []

    def _part_plan(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        do = side()
        laptop = do.has_battery()
        acts = [("Nothing", 0), ("Sleep", 1), ("Hibernate", 2), ("Shut down", 3)]
        steps = [(f"{m} minutes" if 1 < m < 60 else "1 minute" if m == 1 else "1 hour" if m == 60 else f"{m // 60} hours", m * 60) for m in (1, 2, 3, 5, 10, 15, 20, 30, 45, 60, 120, 180, 300)] + [("Never", 0)]
        rows: list[tuple[str, str, str, str, bool, list[tuple[str, int]]]] = [("The power button", "", "SUB_BUTTONS", "PBUTTONACTION", False, acts)]
        if laptop:
            rows = [
                ("Screen off on battery after", "", "SUB_VIDEO", "VIDEOIDLE", True, steps),
                ("Sleep on battery after", "", "SUB_SLEEP", "STANDBYIDLE", True, steps),
                ("Closing the lid", "On battery.", "SUB_BUTTONS", "LIDACTION", True, acts),
                ("Closing the lid", "When it is plugged in.", "SUB_BUTTONS", "LIDACTION", False, acts),
                *rows,
            ]
        rows.append(("USB devices may sleep", "Off helps when a mouse or a sound card stops working for a moment.", "2a737441-1930-4402-8d77-b2bebba308a3", "48e6b7a6-50f5-4782-a5d4-53bb8f07e226", False, [("Yes", 1), ("No", 0)]))

        def show(found: list[int | None]) -> list[QWidget]:
            parts: list[QWidget] = []
            for (title, hint, part, name, battery, choices), now in zip(rows, found, strict=True):
                if now is not None:
                    there = choices if now in [c[1] for c in choices] else [*choices, (f"{now // 60} minutes" if choices is steps else str(now), now)]
                    parts.append(card(title, hint, Pick(there, now, lambda v, part=part, name=name, battery=battery: self._do(lambda: do.set_plan(part, name, int(v), battery), None))))
            return parts

        return [Place(lambda: [do.plan(part, name, battery) for _, _, part, name, battery, _ in rows], show)]

    # ------------------------------------------------ night light

    def _part_night(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, Slide, card

        def put(way: str) -> None:
            if not warm.put(way) and way != "off":
                toast(self, "This screen or desktop does not let us do that")
            self.again()

        parts: list[QWidget] = [card("Night light", "Less blue light in the evening, easier on your eyes." + (" It is on now." if warm.is_on() else ""), Pick([("Off", "off"), ("In the evening", "auto"), ("Always", "on")], warm.mode(), put), "\ue708")]
        if warm.mode() == "off":
            return parts
        if warm.mode() == "auto":
            start, end = warm.hours()
            clock = [(f"{h}:00", h) for h in range(24)]

            def change(name: str, hour: int) -> None:
                win.reg_set(win.OWN_KEY, name, int(hour))
                warm.look(True)

            parts.append(card("From and until", "It comes slowly, over 40 minutes.", _line(Pick(clock, start, lambda h: change("NightFrom", h)), Pick(clock, end, lambda h: change("NightTo", h)))))
        wait = QTimer(parts[0])
        wait.setSingleShot(True)
        wait.setInterval(120)
        wait.timeout.connect(lambda: warm.look(True))
        parts.append(card("How warm", "", Slide(1, 100, "%", warm.strength(), lambda v: (win.reg_set(win.OWN_KEY, "NightWarm", int(v)), wait.start()))))
        return parts

    # ------------------------------------------------ screens

    def _part_scale(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        """Windows only: how big things are, HDR, turned, and how the screens stand."""
        from nebula_apps.settings import Pick, card

        do = side()

        def ask() -> list[tuple[dict[str, Any], Any, Any, int]]:
            return [(one, do.scale(one["device"]), do.hdr(one["device"]), do.turned(one["device"])) for one in do.places()]

        def soon() -> None:
            QTimer.singleShot(900, place.look)

        def show(found: list[tuple[dict[str, Any], Any, Any, int]]) -> list[QWidget]:
            parts: list[QWidget] = []
            for i, (one, big, hdr, way) in enumerate(found):
                device, name = one["device"], f"Screen {i + 1}: " if len(found) > 1 else ""
                if big:
                    now, sizes, usual = big
                    parts.append(card(f"{name}size of text and apps", "", Pick([(f"{s}%" + (" (fits best)" if s == usual else ""), s) for s in sizes], now, lambda s, device=device: self._do(lambda: "" if do.set_scale(device, s) else "This screen does not take it.", soon)), "\ue8e9"))
                parts.append(card(f"{name}turned", "", Pick([("Normal", 0), ("Upright", 1), ("Upside down", 2), ("Upright, other side", 3)], way, lambda w, device=device, before=way: self._turn(device, int(w), before, soon))))
                if hdr is not None:
                    parts.append(card(f"{name}HDR", "Brighter and more colorful films and games.", self._slow_switch(hdr, lambda on, device=device: self._do(lambda: "" if do.set_hdr(device, on) else "This screen does not take it.", soon))))
            if len(found) > 1:
                drawn = Arrange([one for one, *_ in found])
                drawn.moved.connect(lambda: save.setEnabled(True))
                save = button("Use it", lambda: self._do(lambda: "" if do.put(drawn.screens) else "Windows did not take it.", soon), "main")
                save.setEnabled(False)
                main = Pick([(f"Screen {i + 1}", i) for i in range(len(found))], next((i for i, f in enumerate(found) if f[0]["main"]), 0), lambda chosen: ([one.update(main=i == chosen) for i, one in enumerate(drawn.screens)], drawn.update(), save.setEnabled(True)))
                parts += [card("Where your screens are", "Drag them the way they stand on your desk.", save), drawn, card("Main screen", "The one with the bar and the first window.", main)]
            return parts

        place = Place(ask, show)
        ways = _line(*(button(name, lambda way=way: self._do(lambda: "" if do.together(way) else "That needs another screen.", soon)) for name, way in (("Only this one", "internal"), ("The same", "clone"), ("Side by side", "extend"), ("Only the other", "external"))))
        return [place, card("Another screen or a TV", "", ways, "\ue7f4")]

    def _turn(self, device: str, way: int, before: int, after: Callable[[], Any]) -> None:
        do, kept = side(), []

        def back() -> None:
            if not kept:
                kept.append(1)
                do.turn(device, before)
                after()
                try:
                    question.hide()
                    question.deleteLater()
                except RuntimeError:
                    pass  # closed already

        if not do.turn(device, way):
            toast(self, "This screen does not take it")
            after()
            return
        question = Ask(self, "Keep this?", "It goes back by itself in 12 seconds.", [("Keep it", lambda: kept.append(1)), ("Go back", back)])
        QTimer.singleShot(12000, back)


def _is_time(text: str) -> bool:
    from datetime import datetime

    try:
        datetime.strptime(text, "%Y-%m-%d %H:%M")
        return True
    except ValueError:
        return False
