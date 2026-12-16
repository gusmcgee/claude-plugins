#!/usr/bin/env python3
"""Strips quoted replies, forwards and signature blocks. Contract: docs/contracts.md "Guard scripts"."""
import argparse
import os
import sys
from typing import List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gooder.errors import GWError, run_main  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="clean_sample.py")
    p.add_argument("--in", dest="infile", required=True)
    p.add_argument("--out", dest="outfile", required=True)
    return p


def main(argv: List[str]) -> None:
    build_parser().parse_args(argv)
    raise GWError("not-implemented", "clean_sample.py isn't built yet")


if __name__ == "__main__":
    run_main(main)
