#!/usr/bin/env python3
"""Compatibility entry point; the implementation lives in han_grid.ttf."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from han_grid.ttf import *  # noqa: E402,F403
from han_grid.ttf import main  # noqa: E402

if __name__ == "__main__":
    main()
