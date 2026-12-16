#!/usr/bin/env python3
"""Strips quoted replies, forwards and signature blocks. Contract: docs/contracts.md "Guard scripts"."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gooder import clean, paths, store  # noqa: E402
from gooder.errors import GWError, emit, run_main  # noqa: E402
from gooder.inputs import file_arg, read_bytes, take_stdin  # noqa: E402
from gooder.textutil import word_count  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="clean_sample.py")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--in", dest="infile", type=file_arg)
    # Setup cleans every staged file in one call instead of one Bash call per file.
    mode.add_argument("--in-place", dest="inplace", type=file_arg, nargs="+", metavar="FILE")
    p.add_argument("--out", dest="outfile", type=Path)
    return p


def _cleaned(src: Path) -> Tuple[str, Dict[str, Any]]:
    text = clean.read_sample(read_bytes(src))
    result = clean.clean(text)
    return result.text, {"removed": {"quoted": result.quoted, "forwarded": result.forwarded,
                                     "signature": result.signature},
                         "words_before": word_count(text), "words_after": word_count(result.text)}


def _write(out: Path, text: str) -> None:
    # The output often lands in the profile's .intake/, so it takes the profile's atomic write path.
    store.write_text(out.parent, out.name, text)


def _staged(path: Path) -> bool:
    # Rewriting in place is only for setup's staged copies, never the person's own files.
    real = path.resolve()
    return paths.INTAKE in real.parts[:-1] or paths.scratch_root().resolve() in real.parents


def main(argv: List[str]) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.inplace is not None:
        if args.outfile is not None:
            parser.error("--out goes with --in, not --in-place")
        targets = [Path(src).absolute() for src in args.inplace]
        outside = [str(t) for t in targets if not _staged(t)]
        if outside:
            raise GWError("refused", f"--in-place only rewrites staged copies under {paths.INTAKE}/ or the "
                                     f"scratch folder, not {', '.join(outside)}")
        done = [(t, *_cleaned(t)) for t in targets]
        for target, text, _ in done:
            _write(target, text)
        emit({"files": [{"path": str(t), **counts} for t, _, counts in done]})
        return
    take_stdin(parser, args, ["infile"])
    if args.outfile is not None:
        out = args.outfile.absolute()
    else:
        folder = paths.scratch_root() / "clean"
        folder.mkdir(mode=0o700, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=folder, prefix="sample-", suffix=".md")
        os.close(fd)
        out = Path(name)
    text, counts = _cleaned(args.infile)
    _write(out, text)
    emit({"out": str(out), **counts})


if __name__ == "__main__":
    run_main(main)
