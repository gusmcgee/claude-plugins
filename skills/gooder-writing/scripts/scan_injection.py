#!/usr/bin/env python3
"""Flags instruction-like text in untrusted input. Contract: docs/contracts.md "Guard scripts"."""
import argparse
import os
import sys
from typing import List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gooder.errors import GWError, run_main  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="scan_injection.py")
    p.add_argument("files", nargs="+")
    return p


def main(argv: List[str]) -> None:
    build_parser().parse_args(argv)
    raise GWError("not-implemented", "scan_injection.py isn't built yet")


if __name__ == "__main__":
    run_main(main)
