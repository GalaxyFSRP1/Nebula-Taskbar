#!/usr/bin/env bash
# Takes NebulaMapper Taskbar away and gives you the panel of your desktop back. With --all your settings go too.
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec python3 "$here/manage.py" uninstall "$@"
