#!/usr/bin/env python3
"""Character rules gate (DESIGN.md "Charset gate"). Contract: docs/contracts.md "Guard scripts"."""
from __future__ import annotations

import argparse
import os
import sys
from typing import List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gooder import charset, formats, paths  # noqa: E402
from gooder.errors import emit, run_main  # noqa: E402
from gooder.inputs import file_arg, read_text_file, take_stdin  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="charset_guard.py")
    p.add_argument("--profile", required=True)
    p.add_argument("--original", type=file_arg, help="the person's original text (refine posture)")
    p.add_argument("--quoted-source", type=file_arg, action="append", default=[],
                   help="input or source text quotes may come from")
    # Setup's tagger checks every intake file; one call for all of them instead of one per file.
    p.add_argument("--each", type=file_arg, nargs="+", metavar="FILE", help="check each file on its own")
    p.add_argument("text_file", type=file_arg, nargs="?")
    return p


def main(argv: List[str]) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.each is not None:
        if args.text_file is not None or args.original is not None or args.quoted_source:
            parser.error("--each takes only --profile and the files")
        rules = formats.load_charset(paths.resolve_profile(args.profile))
        emit({"files": [{"path": str(f), **charset.check(read_text_file(f), rules)} for f in args.each]})
        return
    if args.text_file is None:
        parser.error("give TEXT_FILE or --each FILE...")
    take_stdin(parser, args, ["text_file", "original", "quoted_source"])
    text = read_text_file(args.text_file)
    original = read_text_file(args.original) if args.original is not None else None
    sources = [read_text_file(p) for p in args.quoted_source]
    rules = formats.load_charset(paths.resolve_profile(args.profile))
    emit(charset.check(text, rules, original=original, quoted_sources=sources))


if __name__ == "__main__":
    run_main(main)
