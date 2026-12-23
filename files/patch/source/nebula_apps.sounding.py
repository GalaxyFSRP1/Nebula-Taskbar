"""Plays and records. On Windows with the parts Windows has for it, on Linux with Qt's own, or with mpv."""

import ctypes
import json
import logging
import os
import shutil
import signal
import subprocess
import tempfile
import time
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QWidget

from nebula_apps import win

log = logging.getLogger("nebula")
SOUNDS = set("mp3 m4a aac wav wma flac ogg opus oga aif aiff".split())
FILMS = set("mp4 mkv mov avi webm wmv m4v mpg mpeg 3gp ts".split())


class Screen(QWidget):
    """The window a film plays in. Space pauses, a double click fills the screen."""

    def __init__(self, player: Any):
        super().__init__(None, Qt.WindowType.Window)
        self.player = player
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WidgetAttribute.WA_PaintOnScreen, not win.LINUX)
        self.setWindowTitle("Video")
        self.setMinimumSize(320, 180)
        self.resize(960, 540)

    def paintEngine(self) -> Any:
        return super().paintEngine() if win.LINUX else None  # Windows draws the film itself

    def paintEvent(self, a0: Any) -> None:
        if self.player.engine:
            self.player.engine.redraw()

    def resizeEvent(self, a0: Any) -> None:
        super().resizeEvent(a0)
        if self.player.engine:
            self.player.engine.redraw()

    def full(self) -> None:
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def mouseDoubleClickEvent(self, a0: Any) -> None:
        self.full()

    def keyPressEvent(self, a0: Any) -> None:
        K = Qt.Key
        if a0.key() == K.Key_Space:
            self.player.flip()
        elif a0.key() in (K.Key_F, K.Key_F11):
            self.full()
        elif a0.key() == K.Key_Escape and self.isFullScreen():
            self.full()
        elif a0.key() in (K.Key_Left, K.Key_Right):
            self.player.jump(-10 if a0.key() == K.Key_Left else 10)

    def closeEvent(self, a0: Any) -> None:
        self.player.stop()
        super().closeEvent(a0)


class _Value(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_ushort), ("a", ctypes.c_ushort), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("number", ctypes.c_longlong), ("more", ctypes.c_longlong)]


class WindowsEngine:
    """MFPlay, the player inside Windows. It knows everything Windows can play, films too. One for each file."""

    def __init__(self, path: str, screen: Screen, volume: float):
        self.it = ctypes.c_void_p()
        self.began = False
        make = ctypes.WinDLL("mfplay").MFPCreateMediaPlayer
        make.argtypes = [ctypes.c_wchar_p, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        make.restype = ctypes.c_long
        if (code := make(path, 1, 0, None, int(screen.winId()), ctypes.byref(self.it))) < 0 or not self.it.value:
            raise OSError(f"code {code & 0xFFFFFFFF:08x}")
        self.volume(volume)

    def _ask(self, place: int, kinds: list[Any], *values: Any) -> int:
        if not self.it.value:
            return -1
        table = ctypes.cast(self.it, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *kinds)(table[place])(self.it, *values)

    def _time(self, place: int) -> float:
        value = _Value()
        zero = (ctypes.c_byte * 16)()
        good = self._ask(place, [ctypes.c_void_p, ctypes.c_void_p], ctypes.byref(zero), ctypes.byref(value))
        return max(0.0, value.number / 1e7) if good >= 0 else 0.0

    def play(self) -> None:
        self._ask(3, [])

    def pause(self) -> None:
        self._ask(4, [])

    def seek(self, seconds: float) -> None:
        zero = (ctypes.c_byte * 16)()
        value = _Value(kind=20, number=int(seconds * 1e7))  # VT_I8
        self._ask(7, [ctypes.c_void_p, ctypes.c_void_p], ctypes.byref(zero), ctypes.byref(value))

    def at(self) -> float:
        return self._time(8)

    def length(self) -> float:
        return self._time(9)

    def speed(self, much: float) -> None:
        self._ask(10, [ctypes.c_float], much)

    def state(self) -> str:
        now = ctypes.c_int()
        self._ask(13, [ctypes.c_void_p], ctypes.byref(now))
        if now.value == 2:
            self.began = True
        return "play" if now.value == 2 else "pause" if now.value == 3 else "end" if self.began else "wait"

    def volume(self, much: float) -> None:
        self._ask(20, [ctypes.c_float], much)

    def film(self) -> bool:
        size, shape = (ctypes.c_long * 2)(), (ctypes.c_long * 2)()
        return self._ask(25, [ctypes.c_void_p, ctypes.c_void_p], ctypes.byref(size), ctypes.byref(shape)) >= 0 and size[0] > 0

    def redraw(self) -> None:
        self._ask(32, [])

    def close(self) -> None:
        if self.it.value:
            self._ask(38, [])
            self._ask(2, [])
            self.it = ctypes.c_void_p()


class QtEngine:
    """On Linux, where Qt brings a player along."""

    def __init__(self, path: str, screen: Screen, volume: float):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

        self.kinds = QMediaPlayer
        self.it, self.out, self.screen = QMediaPlayer(), QAudioOutput(), screen
        self.it.setAudioOutput(self.out)
        self.picture: Any = None
        if path.lower().rsplit(".", 1)[-1] in FILMS:
            from PyQt6.QtMultimediaWidgets import QVideoWidget
            from PyQt6.QtWidgets import QVBoxLayout

            if not screen.layout():
                room = QVBoxLayout(screen)
                room.setContentsMargins(0, 0, 0, 0)
            self.picture = QVideoWidget()
            self.picture.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            screen.layout().addWidget(self.picture)  # type: ignore[union-attr]
            self.it.setVideoOutput(self.picture)
        self.volume(volume)
        self.it.setSource(QUrl.fromLocalFile(path))
        self.it.play()

    def play(self) -> None:
        self.it.play()

    def pause(self) -> None:
        self.it.pause()

    def seek(self, seconds: float) -> None:
        self.it.setPosition(int(seconds * 1000))

    def at(self) -> float:
        return self.it.position() / 1000

    def length(self) -> float:
        return self.it.duration() / 1000

    def speed(self, much: float) -> None:
        self.it.setPlaybackRate(much)

    def state(self) -> str:
        status, kinds = self.it.mediaStatus(), self.kinds.MediaStatus
        if status == kinds.InvalidMedia:
            return "bad"
        if status == kinds.EndOfMedia:
            return "end"
        now = self.it.playbackState()
        return "play" if now == self.kinds.PlaybackState.PlayingState else "pause" if now == self.kinds.PlaybackState.PausedState else "wait"

    def volume(self, much: float) -> None:
        self.out.setVolume(much)

    def film(self) -> bool:
        return self.picture is not None

    def redraw(self) -> None: ...

    def close(self) -> None:
        self.it.stop()
        if self.picture:
            self.picture.deleteLater()
        self.it.deleteLater()


class MpvEngine:
    """On Linux without Qt's player. A film gets mpv's own window."""

    def __init__(self, path: str, screen: Screen, volume: float):
        self.place = os.path.join(tempfile.gettempdir(), f"nebula-player-{os.getpid()}-{time.monotonic_ns()}")
        self.job = subprocess.Popen(["mpv", "--no-terminal", "--audio-display=no", f"--volume={round(volume * 100)}", "--input-ipc-server=" + self.place, "--", path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _ask(self, *words: Any) -> Any:
        import socket

        try:
            with socket.socket(socket.AF_UNIX) as line:
                line.settimeout(0.3)
                line.connect(self.place)
                line.sendall(json.dumps({"command": words}).encode() + b"\n")
                for part in line.makefile():
                    if "error" in (answer := json.loads(part)):
                        return answer.get("data")
        except (OSError, ValueError):
            pass
        return None

    def play(self) -> None:
        self._ask("set_property", "pause", False)

    def pause(self) -> None:
        self._ask("set_property", "pause", True)

    def seek(self, seconds: float) -> None:
        self._ask("seek", seconds, "absolute")

    def at(self) -> float:
        return float(self._ask("get_property", "time-pos") or 0)

    def length(self) -> float:
        return float(self._ask("get_property", "duration") or 0)

    def speed(self, much: float) -> None:
        self._ask("set_property", "speed", much)

    def state(self) -> str:
        if self.job.poll() is not None:
            return "end" if self.job.returncode == 0 else "bad"
        now = self._ask("get_property", "pause")
        return "wait" if now is None else "pause" if now else "play"

    def volume(self, much: float) -> None:
        self._ask("set_property", "volume", round(much * 100))

    def film(self) -> bool:
        return False

    def redraw(self) -> None: ...

    def close(self) -> None:
        self.job.terminate()


def make(path: str, screen: Screen, volume: float) -> Any:
    """Starts a file. Raises OSError with a sentence for people."""
    if not os.path.isfile(path):
        raise OSError("The file is gone.")
    if not win.LINUX:
        try:
            return WindowsEngine(path, screen, volume)
        except OSError as error:
            log.warning("%s can't be played: %s", path, error)
            raise OSError("Windows can't play this file.") from error
    try:
        return QtEngine(path, screen, volume)
    except ImportError:
        if shutil.which("mpv"):
            return MpvEngine(path, screen, volume)
        raise OSError("Install mpv first, or Qt's own player (python3-pyqt6.qtmultimedia).") from None


class Recorder:
    """The microphone into a .wav file."""

    def __init__(self) -> None:
        self.began = self.total = 0.0
        self.paused = False
        self.job: Any = None
        self.path = ""

    @staticmethod
    def _say(line: str) -> None:
        words = ctypes.create_unicode_buffer(256)
        winmm = ctypes.WinDLL("winmm")
        if code := winmm.mciSendStringW(line, words, 255, None):
            winmm.mciGetErrorStringW(code, words, 255)
            raise OSError(words.value or f"code {code}")

    def start(self, path: str) -> None:
        self.path = path
        if win.LINUX:
            tool = next((t for t in ("pw-record", "parecord", "arecord") if shutil.which(t)), None)
            if not tool:
                raise OSError("Install pipewire, pulseaudio-utils or alsa-utils first.")
            how = {"pw-record": ["--rate=48000", "--channels=1"], "parecord": ["--file-format=wav", "--rate=48000", "--channels=1"], "arecord": ["-q", "-f", "S16_LE", "-r", "48000", "-c", "1"]}[tool]
            self.job = subprocess.Popen([tool, *how, path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            self._say("open new type waveaudio alias nebularecorder")
            try:
                self._say("set nebularecorder time format ms format tag pcm channels 1 samplespersec 48000 bitspersample 16 alignment 2 bytespersec 96000")
                self._say("record nebularecorder")
            except OSError:
                self._say("close nebularecorder")
                raise
            self.job = True
        self.began, self.total, self.paused = time.monotonic(), 0.0, False

    def length(self) -> float:
        return self.total + (0 if self.paused or not self.job else time.monotonic() - self.began)

    def pause(self) -> None:
        self.total = self.length()
        self.paused = not self.paused
        self.began = time.monotonic()
        if win.LINUX:
            self.job.send_signal(signal.SIGSTOP if self.paused else signal.SIGCONT)
        else:
            self._say("pause nebularecorder" if self.paused else "record nebularecorder")

    def alive(self) -> bool:
        return bool(self.job) and (not win.LINUX or self.job.poll() is None)

    def stop(self) -> None:
        job, self.job = self.job, None
        if not job:
            return
        if win.LINUX:
            job.send_signal(signal.SIGCONT)
            job.send_signal(signal.SIGINT)
            try:
                job.wait(3)
            except subprocess.TimeoutExpired:
                job.kill()
        else:
            try:
                self._say("stop nebularecorder")
                self._say(f'save nebularecorder "{self.path}"')
            finally:
                self._say("close nebularecorder")


def facts(path: str) -> dict[str, Any]:
    """Title, artist and cover, when the file is an MP3 that has them."""
    found: dict[str, Any] = {}
    try:
        with open(path, "rb") as file:
            head = file.read(10)
            if head[:3] != b"ID3" or head[3] not in (3, 4):
                return found
            size = head[6] << 21 | head[7] << 14 | head[8] << 7 | head[9]
            data = file.read(min(size, 12_000_000))
    except OSError:
        return found
    at = 0
    while at + 10 < len(data) and data[at : at + 4].strip(b"\0"):
        name, raw = data[at : at + 4], data[at + 4 : at + 8]
        size = raw[0] << 21 | raw[1] << 14 | raw[2] << 7 | raw[3] if head[3] == 4 else int.from_bytes(raw, "big")
        part = data[at + 10 : at + 10 + size]
        at += 10 + size
        if not part or size <= 0:
            break
        if name in (b"TIT2", b"TPE1", b"TALB"):
            code = {0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}.get(part[0], "latin-1")
            text = part[1:].decode(code, "replace").strip("\0 \ufeff")
            found[{b"TIT2": "title", b"TPE1": "artist", b"TALB": "album"}[name]] = text.replace("\0", ", ")
        elif name == b"APIC" and "cover" not in found:
            start = part.find(b"\0", 1) + 2  # the kind of file, then what is on it
            end = b"\0\0" if part[0] in (1, 2) else b"\0"
            stop = part.find(end, start)
            for sign in (b"\xff\xd8\xff", b"\x89PNG"):
                spot = part.find(sign, max(0, start - 1), max(stop, 0) + 200)
                if spot >= 0:
                    found["cover"] = part[spot:]
                    break
    return found


def paint_wave(widget: QWidget, color: QColor, levels: list[float]) -> None:
    paint = QPainter(widget)
    paint.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint.setPen(Qt.PenStyle.NoPen)
    paint.setBrush(color)
    wide = widget.width() / max(1, len(levels))
    for i, level in enumerate(levels):
        tall = max(3.0, level * widget.height())
        paint.drawRoundedRect(round(i * wide + wide * 0.2), round((widget.height() - tall) / 2), max(2, round(wide * 0.6)), round(tall), 2, 2)
