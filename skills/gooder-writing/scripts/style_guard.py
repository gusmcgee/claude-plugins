#!/usr/bin/env python3
"""Fidelity guard against profile/style.json (v1: no range rejections). Contract: docs/contracts.md."""
import argparse
import os
import sys
from pathlib import Path
from typing import List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gooder import formats, paths, pieces, style  # noqa: E402
from gooder.errors import GWError, emit, run_main  # noqa: E402
from gooder.inputs import file_arg, take_stdin  # noqa: E402
from gooder.textutil import normalize  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="style_guard.py")
    modes = p.add_subparsers(dest="mode", required=True, metavar="mode")
    compute = modes.add_parser("compute")
    check = modes.add_parser("check")
    check.add_argument("--text", required=True, type=file_arg)
    check.add_argument("--source", required=True)
    fixes = modes.add_parser("fixes")
    fixes.add_argument("--text", required=True, type=file_arg)
    fixes.add_argument("--source", required=True)
    fixes.add_argument("--fixes", required=True, type=file_arg)
    fixes.add_argument("--piece", help="append this run's range_log to the piece state")
    for sub in (compute, check, fixes):
        sub.add_argument("--profile", required=True)
    for sub in (check, fixes):
        sub.add_argument("--genre")
        sub.add_argument("--audience", choices=["self", "friend", "peer", "superior", "public", "unknown"])
        sub.add_argument("--register", choices=["casual", "neutral", "formal"])
        sub.add_argument("--preset", help="the preset whose avoid items apply, when --source isn't it")
    return p


def read_text(path: Path) -> str:
    try:
        return normalize(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise GWError("not-found", f"{path} doesn't exist") from None
    except UnicodeDecodeError:
        raise GWError("invalid-file", f"{path} isn't UTF-8 text") from None
    except OSError as e:
        raise GWError("invalid-file", f"can't read {path}: {e}") from None


def main(argv: List[str]) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    take_stdin(parser, args, ["text", "fixes"])
    profile = paths.resolve_profile(args.profile)
    if args.mode == "compute":
        emit(style.compute(profile))
        return
    data = style.load_style(profile)
    text = read_text(args.text)
    request = {"genre": args.genre, "audience": args.audience, "register": args.register}
    if args.mode == "check":
        emit(style.check(data, args.source, text, request, args.preset))
    else:
        piece = pieces.load(profile, args.piece) if args.piece is not None else None
        result = style.check_fixes(data, args.source, text, style.load_fixes(args.fixes), request,
                                    args.preset)
        if piece is not None and result["range_log"]:
            piece["range_log"] = list(piece.get("range_log") or []) + result["range_log"]
            formats.save_piece(profile, piece)
        emit(result)


if __name__ == "__main__":
    run_main(main)
