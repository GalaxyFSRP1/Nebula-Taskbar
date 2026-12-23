"""D-Bus, the way programs on Linux talk to each other: the desktop, the network, Bluetooth, players, tray icons."""

import logging
import queue
import threading
import time
from collections.abc import Callable
from typing import Any

from jeepney import DBusAddress, HeaderFields, MatchRule, MessageType, message_bus, new_error, new_method_call, new_method_return, new_signal
from jeepney.io.threading import open_dbus_connection

log = logging.getLogger("nebula")


class Gone(Exception):
    """Nobody answered, or the answer was no."""


def plain(value: Any) -> Any:
    """Values without the type written next to them: ("s", "text") becomes "text"."""
    if isinstance(value, tuple) and len(value) == 2 and isinstance(value[0], str) and _is_type(value[0]):
        return plain(value[1])
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


_TYPES = frozenset("ybnqiuxtdsoghva({")


def _is_type(text: str) -> bool:
    return bool(text) and text[0] in _TYPES and set(text) <= frozenset("ybnqiuxtdsoghva(){}")


class Bus:
    """One connection. A thread reads what comes in, so nobody else ever has to wait for it."""

    def __init__(self, kind: str):
        self.kind = kind
        self.link = open_dbus_connection(kind)
        self.name = self.link.unique_name
        self._answers: dict[int, queue.Queue[Any]] = {}
        self._ears: list[tuple[str, str, str, Callable[..., None]]] = []
        self._served: dict[tuple[str, str], dict[str, Callable[..., Any]]] = {}
        self._lock = threading.Lock()
        self.alive = True
        threading.Thread(target=self._read, daemon=True, name=f"bus-{kind}").start()

    def _read(self) -> None:
        while True:
            try:
                message = self.link.receive()
            except Exception:
                self.alive = False
                log.info("The %s bus is gone", self.kind)
                for waiting in list(self._answers.values()):
                    waiting.put(None)
                return
            try:
                self._take(message)
            except Exception:
                log.warning("A message on the bus could not be read", exc_info=True)

    def _take(self, message: Any) -> None:
        kind, fields = message.header.message_type, message.header.fields
        if kind in (MessageType.method_return, MessageType.error):
            if waiting := self._answers.pop(fields.get(HeaderFields.reply_serial), None):
                waiting.put(message)
        elif kind == MessageType.signal:
            path, face, name = (str(fields.get(f, "")) for f in (HeaderFields.path, HeaderFields.interface, HeaderFields.member))
            for path2, face2, name2, call in list(self._ears):
                if (not path2 or path.startswith(path2)) and (not face2 or face == face2) and (not name2 or name == name2):
                    call(str(fields.get(HeaderFields.sender, "")), path, name, message.body)
        elif kind == MessageType.method_call:
            threading.Thread(target=self._answer, args=(message,), daemon=True).start()

    def _answer(self, message: Any) -> None:
        fields = message.header.fields
        path, face, name = (str(fields.get(f, "")) for f in (HeaderFields.path, HeaderFields.interface, HeaderFields.member))
        served = self._served.get((path, face)) or next((v for (p, _), v in self._served.items() if p == path and not face), None)
        call = served.get(name) if served else None
        if call is None:
            self._send(new_error(message, "org.freedesktop.DBus.Error.UnknownMethod"))
            return
        try:
            sign, body = call(str(fields.get(HeaderFields.sender, "")), *message.body) or (None, ())
            self._send(new_method_return(message, sign, body) if sign else new_method_return(message))
        except Exception as error:
            log.warning("%s.%s did not work", face, name, exc_info=True)
            self._send(new_error(message, "org.freedesktop.DBus.Error.Failed", "s", (str(error),)))

    def _send(self, message: Any) -> int:
        with self._lock:
            serial = next(self.link.outgoing_serial)
            self.link.send(message, serial=serial)
        return serial

    def _ask(self, message: Any, timeout: float) -> Any:
        waiting: queue.Queue[Any] = queue.Queue()
        with self._lock:
            serial = next(self.link.outgoing_serial)
            self._answers[serial] = waiting
            self.link.send(message, serial=serial)
        try:
            answer = waiting.get(timeout=timeout)
        except queue.Empty:
            self._answers.pop(serial, None)
            raise Gone("no answer") from None
        if answer is None or answer.header.message_type == MessageType.error:
            raise Gone(str(answer.header.fields.get(HeaderFields.error_name, "")) + " " + str(answer.body[:1]) if answer is not None else "gone")
        return answer.body

    # ---- asking

    def call(self, who: str, path: str, face: str, what: str, sign: str = "", *body: Any, timeout: float = 4) -> tuple[Any, ...]:
        return self._ask(new_method_call(DBusAddress(path, who, face), what, sign or None, body), timeout)

    def get(self, who: str, path: str, face: str, name: str, otherwise: Any = None, timeout: float = 4) -> Any:
        try:
            return plain(self.call(who, path, "org.freedesktop.DBus.Properties", "Get", "ss", face, name, timeout=timeout)[0])
        except (Gone, OSError):
            return otherwise

    def all(self, who: str, path: str, face: str, timeout: float = 4) -> dict[str, Any]:
        try:
            return plain(self.call(who, path, "org.freedesktop.DBus.Properties", "GetAll", "s", face, timeout=timeout)[0])
        except (Gone, OSError):
            return {}

    def set(self, who: str, path: str, face: str, name: str, sign: str, value: Any) -> None:
        self.call(who, path, "org.freedesktop.DBus.Properties", "Set", "ssv", face, name, (sign, value))

    def names(self) -> list[str]:
        return list(self._ask(message_bus.ListNames(), 4)[0])

    def has(self, name: str) -> bool:
        try:
            return bool(self._ask(message_bus.NameHasOwner(name), 4)[0])
        except (Gone, OSError):
            return False

    def pid(self, name: str) -> int:
        try:
            return int(self.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetConnectionUnixProcessID", "s", name)[0])
        except (Gone, OSError):
            return 0

    # ---- listening

    def hear(self, call: Callable[..., None], path: str = "", face: str = "", name: str = "", sender: str = "") -> None:
        """call(sender, path, name, body), in the thread that reads. path also means everything below it."""
        rule = MatchRule(type="signal", interface=face or None, member=name or None, sender=sender or None)
        if path:
            rule = MatchRule(type="signal", interface=face or None, member=name or None, sender=sender or None, path_namespace=path)
        self._ears.append((path, face, name, call))
        self._ask(message_bus.AddMatch(rule), 4)

    # ---- being asked

    def own(self, name: str) -> bool:
        """True when the name is ours now."""
        return self._ask(message_bus.RequestName(name, 4), 4)[0] in (1, 4)

    def serve(self, path: str, face: str, **calls: Callable[..., Any]) -> None:
        """Each is called with who asked and the values, and gives back the types and the values of the answer."""
        self._served[(path, face)] = calls

    def tell(self, path: str, face: str, name: str, sign: str = "", *body: Any) -> None:
        self._send(new_signal(DBusAddress(path, interface=face), name, sign or None, body))


_buses: dict[str, tuple[Bus | None, float]] = {}
_lock = threading.Lock()


def _bus(kind: str) -> Bus:
    with _lock:
        bus, tried = _buses.get(kind, (None, 0.0))
        if bus and bus.alive:
            return bus
        if not bus and time.monotonic() - tried < 20 and tried:
            raise Gone(f"no {kind} bus")
        try:
            bus = Bus(kind)
        except Exception as error:
            _buses[kind] = (None, time.monotonic())
            raise Gone(f"no {kind} bus: {error}") from None
        _buses[kind] = (bus, time.monotonic())
        return bus


def session() -> Bus:
    """The bus of whoever is signed in."""
    return _bus("SESSION")


def system() -> Bus:
    """The bus of the whole computer."""
    return _bus("SYSTEM")
