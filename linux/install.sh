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
    # Those whose system can't be changed while it runs: everything goes into our own folder below, and only one library is asked for
    if [ -e /run/ostree-booted ]; then
        [ "$lib_ok" = 1 ] || echo "sudo rpm-ostree install --idempotent --apply-live xcb-util-cursor libxkbcommon-x11"
        return
    elif [ -e /etc/NIXOS ] || [ -e /run/current-system/sw ]; then return
    elif command -v steamos-readonly >/dev/null; then return
    fi
    if   command -v apt-get >/dev/null; then echo "sudo apt-get install -y python3 python3-venv python3-psutil python3-yaml python3-pil libxcb-cursor0 libxkbcommon-x11-0"
        echo "sudo apt-get install -y python3-pyqt6 python3-pyqt6.qtsvg"
    elif command -v dnf     >/dev/null; then echo "sudo dnf install -y python3 python3-pyqt6 python3-psutil python3-pyyaml python3-pillow xcb-util-cursor libxkbcommon-x11"
    elif command -v pacman  >/dev/null; then
        arch_extra=()
        if { [ -n "${NIRI_SOCKET:-}" ] || printf '%s' "${XDG_CURRENT_DESKTOP:-}" | grep -qi niri; } && ! command -v Xwayland >/dev/null 2>&1 && ! command -v xwayland-satellite >/dev/null 2>&1; then
            arch_extra+=(xorg-xwayland)
        fi
        echo "sudo pacman -S --needed --noconfirm python python-pip python-pyqt6 qt6-svg qt6-wayland python-psutil python-yaml python-pillow xcb-util-cursor libxkbcommon-x11 ${arch_extra[*]}"
    elif command -v zypper  >/dev/null; then echo "sudo zypper --non-interactive install python3 python3-PyQt6 python3-psutil python3-PyYAML python3-Pillow libxcb-cursor0 libxkbcommon-x11-0"
    elif command -v apk     >/dev/null; then echo "sudo apk add python3 py3-pyqt6 py3-psutil py3-yaml py3-pillow qt6-qtsvg xcb-util-cursor libxkbcommon-x11 font-noto-emoji"
    elif command -v xbps-install >/dev/null; then echo "sudo xbps-install -y python3 python3-pip python3-PyQt6 python3-PyQt6-svg python3-psutil python3-yaml python3-Pillow xcb-util-cursor libxkbcommon-x11"
    elif command -v emerge  >/dev/null; then echo "sudo emerge --noreplace dev-python/pyqt6 dev-python/psutil dev-python/pyyaml dev-python/pillow x11-libs/xcb-util-cursor x11-libs/libxkbcommon"
    elif command -v eopkg   >/dev/null; then echo "sudo eopkg install -y python3 python-psutil python-yaml python-pillow xcb-util-cursor libxkbcommon"
    elif command -v urpmi   >/dev/null; then echo "sudo urpmi --auto python3 python3-qt6 python3-psutil python3-yaml python3-pillow lib64xcb-cursor0 lib64xkbcommon-x11_0"
    fi
}
# An update of one that works already doesn't ask for libraries again
[ "$auto" = 1 ] && lib_ok=1
asked=0
if [ -z "$python" ] || [ "$lib_ok" = 0 ]; then
    asked=1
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
    if [ -z "$plain" ] && [ -e /etc/NIXOS ]; then stop "on NixOS, run it like this: nix-shell -p 'python3.withPackages (p: [ p.pyqt6 p.psutil p.pyyaml p.pillow ])' --run 'bash linux/install.sh'"; fi
    [ -n "$plain" ] || stop "Python 3.10 or newer is needed."
    if [ -z "$python" ]; then
        if [ -e /etc/NIXOS ]; then stop "on NixOS, run it like this: nix-shell -p 'python3.withPackages (p: [ p.pyqt6 p.psutil p.pyyaml p.pillow ])' --run 'bash linux/install.sh'"; fi
        if ldd --version 2>&1 | grep -qi musl; then stop "PyQt6 has no ready package for this kind of system. Install it from your distribution (py3-pyqt6 or python3-PyQt6), then run this again."; fi
        say "Your distribution doesn't have all of it, so the rest goes into a folder of its own..."
        mkdir -p "$home"
        "$plain" -m venv --system-site-packages "$home/python" || stop "Python can't make that folder. Install python3-venv (on Arch: the python package has it), then run this again."
        "$home/python/bin/python3" -m pip --version >/dev/null 2>&1 || stop "pip is missing. On Arch: sudo pacman -S python-pip. Then run this again."
        "$home/python/bin/python3" -m pip install --quiet --disable-pip-version-check "PyQt6>=6.4" psutil PyYAML Pillow || stop "that did not work. The lines above say why: usually no internet, or a full disk."
        python=$(pick "$modules") || stop "PyQt6 does not work here."
    fi
    "$python" -c "$libraries" >/dev/null 2>&1 || say "Still missing: libxcb-cursor or libxkbcommon-x11. If the bar does not show up, install those."
fi

# Arch: make sure the Wayland pieces for the native niri bar and Qt Wayland are there too
arch_check() {
    command -v pacman >/dev/null 2>&1 || return 0
    [ -e /run/ostree-booted ] && return 0
    [ "$auto" = 1 ] && return 0
    packages=(python python-pip python-pyqt6 qt6-svg qt6-wayland python-psutil python-yaml python-pillow xcb-util-cursor libxkbcommon-x11)
    if { [ -n "${NIRI_SOCKET:-}" ] || printf '%s' "${XDG_CURRENT_DESKTOP:-}" | grep -qi niri; } && ! command -v Xwayland >/dev/null 2>&1 && ! command -v xwayland-satellite >/dev/null 2>&1; then
        packages+=(xorg-xwayland)
    fi
    missing=()
    for one in "${packages[@]}"; do
        pacman -Q "$one" >/dev/null 2>&1 || missing+=("$one")
    done
    [ ${#missing[@]} -eq 0 ] && return 0
    line="sudo pacman -S --needed --noconfirm ${missing[*]}"
    say "Arch Linux: these packages help Qt on Wayland and the native bar:"
    printf '    %s\n' "$line"
    answer=''
    [ "$yes" = 1 ] || { [ -t 0 ] || return 0; read -rp '  Press Enter to install them, or type N: ' answer; }
    case "$answer" in
        [nN]*) say "Left out. Run the line above when you want them." ;;
        *) $line || say "That did not work. Going on without them." ;;
    esac
}
[ "$asked" = 0 ] && arch_check

exec "$python" "$here/manage.py" install ${pass[@]+"${pass[@]}"}
