from __future__ import annotations

import argparse
import json
import os
import signal
import sys
from types import FrameType
from typing import Any, Dict, List, Optional

from .. import paths
from ..inputs import file_arg, take_stdin
from ..errors import emit, run_main


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="judge.sh", description="gooder-writing isolated model calls")
    modes = parser.add_subparsers(dest="mode", required=True, metavar="mode")
    judge = modes.add_parser("judge")
    judge.add_argument("--piece", required=True)
    judge.add_argument("--version", required=True)
    judge.add_argument("--revision", action="store_true")
    audit = modes.add_parser("audit")
    audit.add_argument("--piece", required=True)
    audit.add_argument("--version", required=True)
    audit.add_argument("--claims", type=file_arg)
    audit.add_argument("--revision", action="store_true")
    rewrite = modes.add_parser("rewrite")
    rewrite.add_argument("--source")
    selftest = modes.add_parser("selftest")
    selftest.add_argument("--force", action="store_true")
    for p in (judge, audit, rewrite, selftest):
        p.add_argument("--profile", required=True)
    return parser


def dispatch(args: argparse.Namespace) -> Dict[str, Any]:
    profile = paths.resolve_profile(args.profile)
    if args.mode == "judge":
        from .judging import run_judge

        return run_judge(profile, args.piece, args.version, args.revision)
    if args.mode == "audit":
        from .audit import run_audit

        return run_audit(profile, args.piece, args.version, args.claims, args.revision)
    if args.mode == "rewrite":
        from .rewrite import run_rewrite

        return run_rewrite(profile, args.source)
    from .selftest import selftest

    return selftest(profile, args.force)


def on_signal(signum: int, frame: Optional[FrameType]) -> None:
    """Stop live calls, remove their folders and print the one JSON line before exiting. Calls a
    round already spent were saved to the piece's ledger before they started."""
    from .runner import stop_all

    stop_all()
    body = {"ok": False, "error": {"code": "interrupted",
                                   "message": f"judge.sh was stopped by {signal.Signals(signum).name}"}}
    sys.stdout.write(json.dumps(body, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    # os._exit, since worker threads blocked on a child must not keep the process alive.
    os._exit(1)


def main(argv: List[str]) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    take_stdin(parser, args, ["claims"])
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, on_signal)
    emit(dispatch(args))


if __name__ == "__main__":
    run_main(main)
