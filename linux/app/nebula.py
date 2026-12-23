#!/usr/bin/env python3
"""NebulaMapper Taskbar for Linux. Without words it starts the bar, with some it asks the bar for them: nebula settings"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "vendor")]


def _quick(words: list) -> bool:
    """A click on Waybar or a shortcut of the desktop: said to the bar that runs, without loading anything."""
    import re
    import socket

    if not words or words[0] not in ("bar", "press", "do", "play", "focus"):
        return False
    screen = re.sub(r"[^\w]", "-", os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY", ""))
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
            line.settimeout(3)
            line.connect(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", f"nebula-{os.getuid()}{screen}.sock"))
            line.sendall(" ".join(words).encode())
            line.shutdown(socket.SHUT_WR)
            return line.recv(8) == b"ok"
    except OSError:
        return False


if __name__ == "__main__":
    if _quick(sys.argv[1:]):
        sys.exit(0)
    from nebula_bar.start import main

    sys.exit(main(sys.argv[1:]))
