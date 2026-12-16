"""Reading text files the model or the person hands to a script."""
from __future__ import annotations

from pathlib import Path

from .errors import GWError
from .textutil import normalize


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
