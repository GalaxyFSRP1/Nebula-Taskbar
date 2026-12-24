"""Reads a text to you, with the voice your system has."""

import logging
import shutil
import subprocess
import threading
from typing import Any

from nebula_apps import win

log = logging.getLogger("nebula")
_now: "subprocess.Popen[bytes] | None" = None
# The text goes in over a pipe and never into the command, so nothing in it can become one
SCRIPT = "Add-Type -AssemblyName System.Speech; $r = New-Object IO.StreamReader([Console]::OpenStandardInput(), [Text.Encoding]::UTF8); $t = $r.ReadToEnd(); $s = New-Object Speech.Synthesis.SpeechSynthesizer; $s.Speak($t)"


def _command() -> list[str]:
    if not win.LINUX:
        return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", SCRIPT]
    if shutil.which("spd-say"):
        return ["spd-say", "--wait", "--pipe-mode"]
    return next(([name, "--stdin"] for name in ("espeak-ng", "espeak") if shutil.which(name)), [])


def reading() -> bool:
    return _now is not None and _now.poll() is None


def stop() -> bool:
    global _now
    was, _now = _now, None
    if was is None or was.poll() is not None:
        return False
    was.kill()
    if win.LINUX and shutil.which("spd-say"):
        win.quiet("spd-say", "--cancel", timeout=5)
    return True


def read(text: str) -> str:
    """Nothing when it reads, or why it can't."""
    global _now
    stop()
    text = text.strip()[:100_000]
    if not text:
        return "Copy some text first"
    if not (command := _command()):
        return "This needs one more program. Install speech-dispatcher or espeak-ng"
    try:
        more: dict[str, Any] = {} if win.LINUX else {"creationflags": 0x08000000}
        started = _now = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **more)
    except OSError as error:
        log.warning("Can't read aloud: %s", error)
        return "The voice of your system did not start"

    def give() -> None:
        try:
            started.stdin.write(text.encode("utf-8"))  # type: ignore[union-attr]
            started.stdin.close()  # type: ignore[union-attr]
        except OSError:
            pass  # stopped already
        started.wait()

    threading.Thread(target=give, daemon=True).start()
    return ""
