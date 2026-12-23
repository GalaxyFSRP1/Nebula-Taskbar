"""Notifications: keeps the ones that came by, and shows them itself when the desktop has nothing that does."""

import logging
import re
import threading
import time
from typing import Any

from jeepney import DBusAddress, HeaderFields, MatchRule, MessageType, new_method_call
from jeepney.io.blocking import open_dbus_connection
from PyQt6.QtCore import QObject, pyqtSignal

from nebula_bar import bus

log = logging.getLogger("nebula")
NAME, PATH = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"


def _clean(text: str) -> str:
    import html

    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


class Notices(QObject):
    changed = pyqtSignal()
    _came = pyqtSignal(object)
    _show = pyqtSignal(object)

    def __init__(self) -> None:
        super().__init__()
        self.all: list[dict[str, Any]] = []  # app icon title text when key, the newest first
        self.new = 0
        self.ours = False
        self._number = 0
        self._came.connect(self._take)
        self._show.connect(self._card)
        threading.Thread(target=self._watch, daemon=True).start()
        threading.Thread(target=self._serve, daemon=True).start()

    def _take(self, one: dict[str, Any]) -> None:
        self.all = [o for o in self.all if not (one["key"] and o["key"] == one["key"] and o["app"] == one["app"])]
        self.all.insert(0, one)
        del self.all[60:]
        self.new += 1
        self.changed.emit()

    def seen(self) -> None:
        if self.new:
            self.new = 0
            self.changed.emit()

    def drop(self, one: dict[str, Any] | None = None) -> None:
        self.all = [o for o in self.all if o is not one] if one else []
        self.changed.emit()

    @staticmethod
    def _read(body: Any) -> dict[str, Any]:
        app, replaces, icon, title, text, _actions, hints = body[:7]
        hints = bus.plain(hints) if isinstance(hints, dict) else {}
        return {"app": str(app) or "Notification", "icon": str(icon or hints.get("image-path") or ""), "entry": str(hints.get("desktop-entry") or ""), "title": _clean(str(title)), "text": _clean(str(text)), "when": time.time(), "key": int(replaces or 0), "transient": bool(hints.get("transient"))}

    def _watch(self) -> None:
        """A connection that only listens. The desktop still shows them as always."""
        while True:
            try:
                line = open_dbus_connection("SESSION")
                rule = MatchRule(type="method_call", interface=NAME, member="Notify", path=PATH).serialise()
                line.send_and_get_reply(new_method_call(DBusAddress("/org/freedesktop/DBus", "org.freedesktop.DBus", "org.freedesktop.DBus.Monitoring"), "BecomeMonitor", "asu", ([rule], 0)))
                while True:
                    message = line.receive()
                    fields = message.header.fields
                    if message.header.message_type == MessageType.method_call and fields.get(HeaderFields.member) == "Notify" and len(message.body) >= 7:
                        one = self._read(message.body)
                        if not one["transient"]:
                            self._came.emit(one)
            except RuntimeError:
                return
            except Exception:
                log.info("Notifications can't be followed now", exc_info=True)
                time.sleep(30)

    # ---- when nobody else shows them

    def _serve(self) -> None:
        time.sleep(4)  # the desktop's own one may still be starting
        try:
            line = bus.session()
            if line.has(NAME) or NAME in line.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListActivatableNames")[0] or not line.own(NAME):
                return
        except (bus.Gone, OSError):
            return

        def notify(_who: str, *body: Any) -> tuple[str, tuple[int]]:
            self._number += 1
            number = int(body[1]) or self._number
            self._show.emit(self._read(body))
            return "u", (number,)

        line.serve(
            PATH,
            NAME,
            Notify=notify,
            CloseNotification=lambda _w, _n: None,
            GetCapabilities=lambda _w: ("as", (["body"],)),
            GetServerInformation=lambda _w: ("ssss", ("NebulaMapper Taskbar", "NebulaMapper", "1", "1.2")),
        )
        self.ours = True

    def _card(self, one: dict[str, Any]) -> None:
        from nebula_apps import hub
        from nebula_bar import power

        if not power.quiet():
            hub.card.emit(one["title"] or one["app"], one["text"][:300])


_notices: Notices | None = None


def notices() -> Notices:
    global _notices
    if _notices is None:
        _notices = Notices()
    return _notices
