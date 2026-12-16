#!/usr/bin/env python3
"""Strips quoted replies, forwards and signature blocks. Contract: docs/contracts.md "Guard scripts"."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path
from typing import List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gooder import clean, paths, store  # noqa: E402
from gooder.errors import emit, run_main  # noqa: E402
from gooder.inputs import file_arg, read_bytes, take_stdin  # noqa: E402
from gooder.textutil import word_count  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="clean_sample.py")
    p.add_argument("--in", dest="infile", type=file_arg, required=True)
    p.add_argument("--out", dest="outfile", type=Path)
    return p


def main(argv: List[str]) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    take_stdin(parser, args, ["infile"])
    text = clean.read_sample(read_bytes(args.infile))
    result = clean.clean(text)
    if args.outfile is not None:
        out = args.outfile.absolute()
    else:
        folder = paths.scratch_root() / "clean"
        folder.mkdir(mode=0o700, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=folder, prefix="sample-", suffix=".md")
        os.close(fd)
        out = Path(name)
    # The output often lands in the profile's .intake/, so it takes the profile's atomic write path.
    store.write_text(out.parent, out.name, result.text)
    emit({"out": str(out), "removed": {"quoted": result.quoted, "forwarded": result.forwarded, "signature": result.signature},
          "words_before": word_count(text), "words_after": word_count(result.text)})


if __name__ == "__main__":
    run_main(main)
