from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict, List

from .. import paths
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
    audit.add_argument("--claims", type=Path)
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


def main(argv: List[str]) -> None:
    emit(dispatch(build_parser().parse_args(argv)))


if __name__ == "__main__":
    run_main(main)
