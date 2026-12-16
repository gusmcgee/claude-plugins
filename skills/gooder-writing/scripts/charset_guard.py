#!/usr/bin/env python3
"""Character rules gate (DESIGN.md "Charset gate"). Contract: docs/contracts.md "Guard scripts"."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gooder import charset, formats, paths  # noqa: E402
from gooder.errors import emit, run_main  # noqa: E402
from gooder.inputs import read_text_file  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="charset_guard.py")
    p.add_argument("--profile", required=True)
    p.add_argument("--original", type=Path, help="the person's original text (refine posture)")
    p.add_argument("--quoted-source", type=Path, action="append", default=[],
                   help="input or source text quotes may come from")
    p.add_argument("text_file", type=Path)
    return p


def main(argv: List[str]) -> None:
    args = build_parser().parse_args(argv)
    text = read_text_file(args.text_file)
    original = read_text_file(args.original) if args.original is not None else None
    sources = [read_text_file(p) for p in args.quoted_source]
    rules = formats.load_charset(paths.resolve_profile(args.profile))
    emit(charset.check(text, rules, original=original, quoted_sources=sources))


if __name__ == "__main__":
    run_main(main)
