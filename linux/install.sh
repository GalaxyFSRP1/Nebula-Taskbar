#!/usr/bin/env bash
# Installs NebulaMapper Taskbar on Linux, for you only. Nothing of your system is changed, and uninstall.sh takes it away.
#   bash install.sh            asks before it adds programs that are missing
#   bash install.sh --yes      doesn't ask
#   bash install.sh --reset    puts your own settings of the bar back to the start
set -u
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
yes=0; auto=0; pass=()
for word in "$@"; do
    case "$word" in
        --yes|-y) yes=1 ;;
        --auto) auto=1; pass+=("$word") ;;
        -h|--help) sed -n '2,5p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) pass+=("$word") ;;
    esac
done
say() { printf '  %s\n' "$*"; }
stop() { printf '\n\033[31mStopped: %s\033[0m\n' "$*" >&2; exit 1; }

if [ "$(id -u)" = 0 ] && [ -z "${NEBULA_ROOT:-}" ]; then stop "run this without sudo. It asks for your password by itself if it needs it."; fi
[ "$auto" = 1 ] || printf '\n\033[35mNebulaMapper Taskbar for Linux\033[0m\n\n'

# ---- which Python

home="${XDG_DATA_HOME:-$HOME/.local/share}/nebula-taskbar"
modules='import sys
assert sys.version_info >= (3, 10)
import psutil, yaml, PIL
from PyQt6 import QtCore, QtWidgets, QtSvg, QtNetwork
assert QtCore.PYQT_VERSION >= 0x060400'
libraries='import ctypes
for name in ("libxcb-cursor.so.0", "libxkbcommon-x11.so.0"): ctypes.CDLL(name)'
pick() {
    for one in "$home/python/bin/python3" python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
        found=$(command -v "$one" 2>/dev/null) || continue
        "$found" -c "$1" >/dev/null 2>&1 && { echo "$found"; return 0; }
    done
    return 1
}
python=$(pick "$modules") || python=''
plain=$(pick 'import sys; assert sys.version_info >= (3, 10)') || plain=''
lib_ok=0; [ -n "$plain" ] && "$plain" -c "$libraries" >/dev/null 2>&1 && lib_ok=1

# ---- what is missing, from the shop of your distribution

need() {
    if   command -v apt-get >/dev/null; then echo "sudo apt-get install -y python3 python3-venv python3-psutil python3-yaml python3-pil libxcb-cursor0 libxkbcommon-x11-0"
        echo "sudo apt-get install -y python3-pyqt6 python3-pyqt6.qtsvg"
    elif command -v dnf     >/dev/null; then echo "sudo dnf install -y python3 python3-pyqt6 python3-psutil python3-pyyaml python3-pillow xcb-util-cursor libxkbcommon-x11"
    elif command -v pacman  >/dev/null; then echo "sudo pacman -S --needed --noconfirm python python-pyqt6 qt6-svg python-psutil python-yaml python-pillow xcb-util-cursor libxkbcommon-x11"
    elif command -v zypper  >/dev/null; then echo "sudo zypper --non-interactive install python3 python3-PyQt6 python3-psutil python3-PyYAML python3-Pillow libxcb-cursor0 libxkbcommon-x11-0"
    fi
}
# An update of one that works already doesn't ask for libraries again
[ "$auto" = 1 ] && lib_ok=1
if [ -z "$python" ] || [ "$lib_ok" = 0 ]; then
    # Without anybody there to give a password, an update waits
    [ "$auto" = 1 ] && exit 5
    command=$(need)
    if [ -n "$command" ]; then
        say "It needs Python with PyQt6. This adds what is missing:"
        printf '%s\n' "$command" | sed 's/^/    /'
        answer=''
        [ "$yes" = 1 ] || { [ -t 0 ] || exec </dev/tty || stop "nobody is here to answer. Add --yes."; read -rp '  Press Enter to do that, or type N: ' answer; }
        case "$answer" in [nN]*) say "Left out." ;; *)
            # One at a time, so that a package that your distribution doesn't have can't stop the others
            while IFS= read -r one <&3; do
                [ "$(id -u)" = 0 ] && one=${one#sudo }
                $one || say "That one did not work. Going on without it."
            done 3<<<"$command" ;;
        esac
    fi
    python=$(pick "$modules") || python=''
    plain=$(pick 'import sys; assert sys.version_info >= (3, 10)') || plain=''
    [ -n "$plain" ] || stop "Python 3.10 or newer is needed."
    if [ -z "$python" ]; then
        say "Your distribution doesn't have all of it, so the rest goes into a folder of its own..."
        mkdir -p "$home"
        "$plain" -m venv --system-site-packages "$home/python" || stop "Python can't make that folder. Install python3-venv, then run this again."
        "$home/python/bin/python3" -m pip install --quiet --disable-pip-version-check "PyQt6>=6.4" psutil PyYAML Pillow || stop "that did not work. The lines above say why: usually no internet, or a full disk."
        python=$(pick "$modules") || stop "PyQt6 does not work here."
    fi
    "$python" -c "$libraries" >/dev/null 2>&1 || say "Still missing: libxcb-cursor or libxkbcommon-x11. If the bar does not show up, install those."
fi

exec "$python" "$here/manage.py" install ${pass[@]+"${pass[@]}"}
