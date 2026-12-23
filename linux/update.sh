#!/usr/bin/env bash
# Gets the newest version and installs it. Your settings stay. The bar runs this by itself with "auto check" and "auto install".
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
python="${XDG_DATA_HOME:-$HOME/.local/share}/nebula-taskbar/python/bin/python3"
[ -x "$python" ] || python=python3
exec "$python" "$here/manage.py" update "$@"
