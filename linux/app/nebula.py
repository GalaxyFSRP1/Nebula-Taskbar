#!/usr/bin/env python3
"""NebulaMapper Taskbar for Linux. Without words it starts the bar, with some it asks the bar for them: nebula settings"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "vendor")]

if __name__ == "__main__":
    from nebula_bar.start import main

    sys.exit(main(sys.argv[1:]))
