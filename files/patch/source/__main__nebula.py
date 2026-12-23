"""Start of nebula.exe, the NebulaMapper apps. YASB's own launcher runs the part that carries its file name."""

import sys

from nebula_apps.hub import main

sys.exit(main(sys.argv[1:]))
