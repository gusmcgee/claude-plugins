#!/usr/bin/env python3
"""Profile and draft state for gooder-writing. Commands: docs/contracts.md "state.py"."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gooder.cli import main  # noqa: E402
from gooder.errors import run_main  # noqa: E402

if __name__ == "__main__":
    run_main(main)
