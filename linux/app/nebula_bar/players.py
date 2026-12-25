"""What is playing: browsers, Spotify, VLC and everything else that says so over D-Bus (MPRIS)."""

import logging
import threading
import time
import urllib.request
from typing import Any
from urllib.parse import unquote, urlparse

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtGui import QImage

from nebula_bar import bus

log = logging.getLogger("nebula")
FRONT, PATH, FACE = "org.mpris.MediaPlayer2.", "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player"


class Players(QObject):
    changed = pyqtSignal()
    _news = pyqtSignal(object)

    def __init__(self) -> None:
        super().__init__()
        self.now: dict[str, Any] = {}  # title artist album playing spot since long cover name can_next can_back
        self._news.connect(self._take)
        self._wake = threading.Event()
        self._covers: dict[str, QImage] = {}
        self._last = ""
        threading.Thread(target=self._run, daemon=True).start()

    def _take(self, news: dict[str, Any]) -> None:
        self.now = news
        self.changed.emit()

    def _run(self) -> None:
        while True:
            try:
                line = bus.session()
                line.hear(lambda *_: self._wake.set(), PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged")
                line.hear(lambda *_: self._wake.set(), PATH, FACE, "Seeked")
                line.hear(lambda _s, _p, _n, body: self._wake.set() if str(body[0]).startswith(FRONT) else None, "", "org.freedesktop.DBus", "NameOwnerChanged")
                break
            except (bus.Gone, OSError):
                time.sleep(20)
        while True:
            try:
                self._look()
            except (bus.Gone, OSError):
                pass
            except Exception:
                log.warning("Could not see what is playing", exc_info=True)
            self._wake.wait()
            time.sleep(0.12)  # a new song comes in several messages
            self._wake.clear()

    def _look(self) -> None:
        line = bus.session()
        found = []
        for name in line.names():
            if name.startswith(FRONT) and "playerctld" not in name:
                facts = line.all(name, PATH, FACE, timeout=2)
                if facts and facts.get("Metadata") is not None:
                    found.append((name, facts))
        if not found:
            self._last = ""
            self._news.emit({})
            return
        # The one that plays goes first, then the one that did
        found.sort(key=lambda f: (f[1].get("PlaybackStatus") != "Playing", f[0] != self._last))
        name, facts = found[0]
        self._last = name
        data = facts["Metadata"] if isinstance(facts["Metadata"], dict) else {}
        artist = data.get("xesam:artist") or ""
        title = str(data.get("xesam:title") or "")
        if not title and data.get("xesam:url"):
            title = unquote(str(data["xesam:url"]).rsplit("/", 1)[-1])
        new = {
            "name": name,
            "app": name[len(FRONT) :].split(".")[0],
            "title": title,
            "artist": ", ".join(artist) if isinstance(artist, list) else str(artist),
            "album": str(data.get("xesam:album") or ""),
            "playing": facts.get("PlaybackStatus") == "Playing",
            "spot": (line.get(name, PATH, FACE, "Position", 0) or 0) / 1e6,
            "since": time.time(),
            "long": (data.get("mpris:length") or 0) / 1e6 if isinstance(data.get("mpris:length") or 0, (int, float)) else 0.0,
            "track": str(data.get("mpris:trackid") or ""),
            "can_next": bool(facts.get("CanGoNext", True)),
            "can_back": bool(facts.get("CanGoPrevious", True)),
            "can_seek": bool(facts.get("CanSeek", False)),
            "cover": self._covers.get(art := str(data.get("mpris:artUrl") or ""), QImage()),
        }
        self._news.emit(new)
        if art and art not in self._covers:
            cover = self._cover(art)
            if len(self._covers) > 12:
                self._covers.clear()
            self._covers[art] = cover
            self._news.emit(new | {"cover": cover})

    @staticmethod
    def _cover(address: str) -> QImage:
        try:
            if address.startswith("file:"):
                image = QImage(unquote(urlparse(address).path))
            elif address.startswith(("http://", "https://")):
                with urllib.request.urlopen(urllib.request.Request(address, headers={"User-Agent": "NebulaMapper-Taskbar"}), timeout=8) as answer:
                    image = QImage.fromData(answer.read(6_000_000))
            elif address.startswith("data:image") and "," in address:
                import base64

                image = QImage.fromData(base64.b64decode(address.split(",", 1)[1]))
            else:
                return QImage()
            return image.scaled(240, 240, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation) if not image.isNull() else image
        except Exception:
            log.info("No cover", exc_info=True)
            return QImage()

    def do(self, what: str) -> None:
        """play, next, back"""
        name = self.now.get("name")
        if not name:
            return

        def work() -> None:
            try:
                bus.session().call(name, PATH, FACE, {"play": "PlayPause", "next": "Next", "back": "Previous"}[what])
            except (bus.Gone, OSError):
                log.info("%s did not listen", name)
            self._wake.set()

        threading.Thread(target=work, daemon=True).start()

    def seek(self, spot: float) -> None:
        name, track = self.now.get("name"), self.now.get("track")
        if name and track:

            def work() -> None:
                try:
                    bus.session().call(name, PATH, FACE, "SetPosition", "ox", track, int(spot * 1e6))
                except (bus.Gone, OSError):
                    pass
                self._wake.set()

            threading.Thread(target=work, daemon=True).start()

    def spot(self) -> float:
        now = self.now
        return (now.get("spot", 0.0) + (time.time() - now["since"] if now.get("playing") else 0.0)) if now else 0.0


_players: Players | None = None


def forget_covers() -> None:
    if _players is not None:
        _players._covers.clear()


def players() -> Players:
    global _players
    if _players is None:
        _players = Players()
    return _players
