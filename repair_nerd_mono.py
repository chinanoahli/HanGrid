#!/usr/bin/env python3
"""Compatibility entry point; the implementation lives in han_grid.repair."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from han_grid.repair import *  # noqa: E402,F403
from han_grid.repair import main  # noqa: E402

if __name__ == "__main__":
    main()
