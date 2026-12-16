#!/usr/bin/env python3
"""Fidelity guard against profile/style.json (v1: no range rejections). Contract: docs/contracts.md."""
import argparse
import os
import sys
from typing import List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gooder.errors import GWError, run_main  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="style_guard.py")
    modes = p.add_subparsers(dest="mode", required=True, metavar="mode")
    compute = modes.add_parser("compute")
    check = modes.add_parser("check")
    check.add_argument("--text", required=True)
    check.add_argument("--source", required=True)
    fixes = modes.add_parser("fixes")
    fixes.add_argument("--text", required=True)
    fixes.add_argument("--source", required=True)
    fixes.add_argument("--fixes", required=True)
    for sub in (compute, check, fixes):
        sub.add_argument("--profile", required=True)
    return p


def main(argv: List[str]) -> None:
    args = build_parser().parse_args(argv)
    raise GWError("not-implemented", f"style_guard.py {args.mode} isn't built yet")


if __name__ == "__main__":
    run_main(main)
