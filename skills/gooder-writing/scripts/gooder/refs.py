from __future__ import annotations

import argparse
from pathlib import Path

from . import paths
from .errors import GWError, emit_text


def print_ref(profile: Path, args: argparse.Namespace) -> None:
    path = paths.REFERENCES_DIR / f"{args.name}.md"
    try:
        emit_text(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise GWError("not-found", f"reference {args.name}.md is missing from the plugin") from None
