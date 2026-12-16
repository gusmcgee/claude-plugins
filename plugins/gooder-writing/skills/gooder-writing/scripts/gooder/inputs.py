"""Reading text files the model or the person hands to a script."""
from __future__ import annotations

import argparse
import atexit
import os
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Sequence

from . import paths
from .errors import GWError
from .textutil import normalize

STDIN = "-"


def file_arg(value: str) -> Path:
    """argparse type for an input file; `-` stays `Path("-")` until take_stdin swaps it."""
    return Path(value)


def read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
        raise GWError("not-found", f"{path} doesn't exist") from None


def read_text_file(path: Path) -> str:
    """UTF-8 text with line endings normalized to \\n, so offsets agree across scripts."""
    try:
        return normalize(read_bytes(path).decode("utf-8"))
    except UnicodeDecodeError:
        raise GWError("invalid-file", f"{path} isn't UTF-8 text") from None


def _remove(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def take_stdin(parser: argparse.ArgumentParser, args: argparse.Namespace, dests: Sequence[str]) -> Optional[str]:
    """Swap the one `-` among these file arguments for a private scratch copy of stdin's exact bytes.

    The skill can't write files without a permission prompt, so it pipes text through a quoted
    heredoc. A copy on disk lets every reader treat it as the file it would otherwise have been.
    Returns the dest that read stdin, or None.
    """
    hits: List[str] = []
    for dest in dests:
        value = getattr(args, dest, None)
        for item in value if isinstance(value, list) else [value]:
            if item is not None and str(item) == STDIN:
                hits.append(dest)
    if not hits:
        return None
    if len(hits) > 1:
        parser.error("only one file argument can be - (stdin)")
    data = sys.stdin.buffer.read()
    fd, tmp = tempfile.mkstemp(dir=paths.scratch_root(), prefix="stdin-", suffix=".txt")
    atexit.register(_remove, tmp)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    dest = hits[0]
    value = getattr(args, dest)
    copy = Path(tmp)
    if isinstance(value, list):
        setattr(args, dest, [copy if str(v) == STDIN else v for v in value])
    else:
        setattr(args, dest, copy)
    return dest
