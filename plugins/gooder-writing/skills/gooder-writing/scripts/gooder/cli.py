"""state.py's dispatcher. Argument shapes here are the contract (docs/contracts.md "state.py").

Each command names its handler as "module:function" inside this package. A handler takes the
resolved profile path and the parsed arguments and prints its result with errors.emit or
errors.emit_text. A missing handler reports not-implemented, so builders add functions without
touching this table.
"""
from __future__ import annotations

import argparse
import importlib
from collections.abc import Callable
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, cast

from . import formats, inputs, paths
from .errors import GWError

Handler = Callable[[Path, argparse.Namespace], None]
Arg = Tuple[Tuple[str, ...], Dict[str, Any]]


def _a(*flags: str, **kw: Any) -> Arg:
    return (flags, kw)


def _bool(value: str) -> bool:
    if value.lower() in ("true", "yes", "1"):
        return True
    if value.lower() in ("false", "no", "0"):
        return False
    raise argparse.ArgumentTypeError("expected true or false")


FILE = {"type": inputs.file_arg}
REGISTER = {"choices": list(formats.REGISTERS)}
AUDIENCE = {"choices": list(formats.AUDIENCES)}

# command path -> (handler, arguments)
COMMANDS: Dict[Tuple[str, ...], Tuple[str, List[Arg]]] = {
    ("detect",): ("detect_cmd:run", []),
    ("refs", "print"): ("refs:print_ref", [_a("name", choices=["pipeline", "humanize", "verify", "setup", "learn", "rules"])]),
    ("setup", "init"): ("setup:init", []),
    ("setup", "checkpoint"): ("setup:checkpoint", [_a("--step", type=int, required=True), _a("--data", **FILE)]),
    ("setup", "finish"): ("setup:finish", []),
    ("setup", "status"): ("setup:status", []),
    ("setup", "collect"): ("setup:collect", [
        _a("--folder", type=Path, required=True), _a("--max-files", type=int, default=100),
        _a("--max-words", type=int, default=30000), _a("--retake", action="append", default=[], metavar="NAME")]),
    ("samples", "print"): ("samples:print_samples", [
        _a("--run"), _a("--ids"), _a("--page", type=int, default=1), _a("--numbered", action="store_true")]),
    ("samples", "add"): ("samples:add", [
        _a("--run", required=True), _a("--tags", required=True, **FILE), _a("--check", action="store_true")]),
    ("samples", "labels"): ("samples:labels", []),
    ("samples", "info"): ("samples:info", [_a("id")]),
    ("samples", "list"): ("samples:list_samples", []),
    ("negatives", "show"): ("samples:show_negative", [_a("--id", default="shared")]),
    ("presets", "derive"): ("presets:derive", []),
    ("presets", "write"): ("presets:write", [_a("--file", required=True, **FILE)]),
    ("presets", "show"): ("presets:show", []),
    ("voice", "show"): ("voice:show", [_a("--preset"), _a("--no-derived", action="store_true")]),
    ("voice", "write-derived"): ("voice:write_derived", [_a("--file", required=True, **FILE)]),
    ("voice", "state"): ("voice:state", [_a("--file", required=True, **FILE)]),
    ("voice", "forget"): ("voice:forget", [_a("--key"), _a("--trait")]),
    ("voice", "dump"): ("voice:dump", []),
    ("charset", "write"): ("setup:charset_write", [_a("--file", required=True, **FILE)]),
    ("charset", "show"): ("setup:charset_show", []),
    ("profile", "commit"): ("profile_cmd:commit", [_a("--message", required=True)]),
    ("pick",): ("pick:run", [
        _a("--genre", required=True), _a("--register", required=True, **REGISTER),
        _a("--audience", required=True, **AUDIENCE), _a("--words", type=int, required=True)]),
    ("piece", "new"): ("pieces:new", [
        _a("--posture", required=True, choices=["ghostwrite", "refine"]), _a("--genre", required=True),
        _a("--register", required=True, **REGISTER), _a("--audience", required=True, **AUDIENCE),
        _a("--context-key", required=True), _a("--named-file"), _a("--input", **FILE),
        _a("--primary-preset"), _a("--voice-source"), _a("--low-confidence", type=_bool, default=False),
        _a("--d5-ids"), _a("--pasted", action="store_true")]),
    ("piece", "show"): ("pieces:show", [_a("id")]),
    ("piece", "find"): ("pieces:find", [_a("--context-key"), _a("--text", **FILE)]),
    ("working", "new"): ("pieces:working_new", [
        _a("--piece", required=True), _a("--from-version"), _a("--from-file", **FILE)]),
    ("working", "apply"): ("pieces:working_apply", [_a("--piece", required=True), _a("--pairs", required=True, **FILE)]),
    ("working", "show"): ("pieces:working_show", [_a("--piece", required=True)]),
    ("version", "save"): ("pieces:version_save", [_a("--piece", required=True), _a("--parent")]),
    ("version", "show"): ("pieces:version_show", [_a("version")]),
    ("version", "pair"): ("pieces:version_pair", [_a("version"), _a("--file", required=True, **FILE)]),
    ("share",): ("pieces:share", [
        _a("--piece", required=True), _a("--version", required=True),
        _a("--against", choices=["input", "parent"], default="input")]),
    ("learn", "stage"): ("learn:stage", [
        _a("--text", required=True, **FILE), _a("--cut", action="append", default=[]),
        _a("--page", type=int, default=1)]),
    ("learn", "match"): ("learn:match", [_a("--text", required=True, **FILE)]),
    ("learn", "keep"): ("learn:keep", [
        _a("--version", required=True), _a("--text", required=True, **FILE), _a("--source", required=True),
        _a("--converts", required=True, type=_bool), _a("--register", required=True, **REGISTER)]),
    ("queue", "keep"): ("learn:queue_keep", [
        _a("--piece", required=True), _a("--source", required=True), _a("--converts", type=_bool)]),
    ("sources", "add"): ("sources:add", [
        _a("--piece", required=True), _a("--file", **FILE), _a("--text", **FILE), _a("--name")]),
    ("sources", "audit-dir"): ("sources:audit_dir", [_a("--piece", required=True), _a("--version", required=True)]),
    ("offers", "record"): ("offers:record", [_a("--kind", required=True), _a("--scope", required=True)]),
    ("offers", "check"): ("offers:check", [_a("--kind", required=True), _a("--scope", required=True)]),
    ("settings", "allow-rule"): ("settings_cmd:allow_rule", []),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="state.py", description="gooder-writing profile and draft state")
    groups = parser.add_subparsers(dest="cmd0", required=True, metavar="command")
    subs: Dict[str, argparse._SubParsersAction] = {}  # pyright: ignore[reportPrivateUsage]
    for path, (handler, args) in COMMANDS.items():
        if len(path) == 1:
            p = groups.add_parser(path[0])
        else:
            if path[0] not in subs:
                g = groups.add_parser(path[0])
                subs[path[0]] = g.add_subparsers(dest="cmd1", required=True, metavar="subcommand")
            p = subs[path[0]].add_parser(path[1])
        p.add_argument("--profile", required=True)
        file_dests: List[str] = []
        for flags, kw in args:
            action = p.add_argument(*flags, **kw)
            if kw.get("type") is inputs.file_arg:
                file_dests.append(action.dest)
        p.set_defaults(handler=handler, file_dests=file_dests, stdin_dest=None)
    return parser


def resolve(handler: str) -> Optional[Handler]:
    module_name, func_name = handler.split(":")
    try:
        module = importlib.import_module(f"{__package__}.{module_name}")
    except ModuleNotFoundError as e:
        if e.name == f"{__package__}.{module_name}":
            return None
        raise
    func = getattr(module, func_name, None)
    return cast(Handler, func) if callable(func) else None


def main(argv: List[str]) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.stdin_dest = inputs.take_stdin(parser, args, args.file_dests)
    func = resolve(args.handler)
    if func is None:
        raise GWError("not-implemented", f"{args.handler} isn't built yet")
    func(paths.resolve_profile(args.profile), args)
