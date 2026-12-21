#!/usr/bin/env python3
"""Flags instruction-like text in untrusted input. Contract: docs/contracts.md "Guard scripts"."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gooder import scan  # noqa: E402
from gooder.errors import emit, run_main  # noqa: E402
from gooder.inputs import read_text_file, take_stdin  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="scan_injection.py")
    p.add_argument("--no-excerpt", action="store_true")
    p.add_argument("files", nargs="+")
    return p


def main(argv: List[str]) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    names: List[str] = list(args.files)
    take_stdin(parser, args, ["files"])
    texts = [(name, read_text_file(Path(path))) for name, path in zip(names, args.files)]
    flags: List[Dict[str, Any]] = []
    for name, text in texts:
        for flag in scan.scan_text(text):
            if args.no_excerpt:
                del flag["excerpt"]
            flags.append({"file": name, **flag})
    emit({"flags": flags})


if __name__ == "__main__":
    run_main(main)
