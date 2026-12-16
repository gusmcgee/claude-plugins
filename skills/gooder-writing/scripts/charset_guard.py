#!/usr/bin/env python3
"""Character rules gate (DESIGN.md "Charset gate"). Contract: docs/contracts.md "Guard scripts"."""
import argparse
import os
import sys
from typing import List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gooder.errors import GWError, run_main  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="charset_guard.py")
    p.add_argument("--profile")
    p.add_argument("--original", help="the person's original text (refine posture)")
    p.add_argument("--quoted-source", action="append", default=[], help="input or source text quotes may come from")
    p.add_argument("text_file")
    return p


def main(argv: List[str]) -> None:
    build_parser().parse_args(argv)
    raise GWError("not-implemented", "charset_guard.py isn't built yet")


if __name__ == "__main__":
    run_main(main)
