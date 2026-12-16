from __future__ import annotations

import argparse
from typing import List

from ..errors import GWError, run_main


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
    audit.add_argument("--claims")
    rewrite = modes.add_parser("rewrite")
    rewrite.add_argument("--source")
    selftest = modes.add_parser("selftest")
    selftest.add_argument("--force", action="store_true")
    for p in (judge, audit, rewrite, selftest):
        p.add_argument("--profile", required=True)
    return parser


def main(argv: List[str]) -> None:
    args = build_parser().parse_args(argv)
    raise GWError("not-implemented", f"judge.sh {args.mode} isn't built yet")


if __name__ == "__main__":
    run_main(main)
