"""One-line offers and notes that show at most once per session, per piece or per preset or genre.

Scopes: `session`; `piece:<id>` (kept in that piece's state file); anything else (`preset:<id>`,
`genre:<label>`, ...) is kept for good in drafts/offers.json. Claude Code sets CLAUDE_CODE_SESSION_ID
in the Bash tool's environment (seen on 2.1.345); without it a session record counts as this session
for SESSION_HOURS, a stand-in short enough not to hide an offer for days.
"""
from __future__ import annotations

import argparse
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from . import paths, store
from .detect import require_ready
from .errors import emit
from .formats import load_json_or, save_piece
from .pieces import load, usage
from .textutil import now

OFFERS = f"{paths.DRAFTS}/offers.json"
SESSION_HOURS = 4
SESSION_ENV = ("CLAUDE_CODE_SESSION_ID", "CLAUDE_SESSION_ID")


def session_id() -> Optional[str]:
    for name in SESSION_ENV:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


def _load(profile: Path) -> Dict[str, Any]:
    data = load_json_or(profile, OFFERS, None)
    if not isinstance(data, dict):
        data = {}
    data.setdefault("version", 1)
    if not isinstance(data.get("persistent"), dict):
        data["persistent"] = {}
    if not isinstance(data.get("session"), dict):
        data["session"] = {}
    return data


def _check_args(args: argparse.Namespace) -> tuple[str, str]:
    kind, scope = args.kind.strip(), args.scope.strip()
    if not kind or not scope:
        usage("--kind and --scope can't be empty")
    return kind, scope


def _session_shown(record: Any) -> bool:
    if not isinstance(record, dict):
        return False
    current = session_id()
    if current is not None:
        return record.get("session") == current
    try:
        at = datetime.strptime(str(record.get("at")), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return datetime.now(timezone.utc) - at < timedelta(hours=SESSION_HOURS)


def shown(profile: Path, kind: str, scope: str) -> bool:
    if scope.startswith("piece:"):
        return bool(load(profile, scope[len("piece:"):])["offers"].get(kind))
    data = _load(profile)
    if scope == "session":
        return _session_shown(data["session"].get(kind))
    return scope in data["persistent"].get(kind, [])


def record(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    kind, scope = _check_args(args)
    if scope.startswith("piece:"):
        piece = load(profile, scope[len("piece:"):])
        piece["offers"][kind] = True
        save_piece(profile, piece)
    else:
        data = _load(profile)
        if scope == "session":
            data["session"][kind] = {"session": session_id(), "at": now()}
        else:
            scopes = data["persistent"].setdefault(kind, [])
            if scope not in scopes:
                scopes.append(scope)
        store.write_json(profile, OFFERS, data)
    emit({"shown": True})


def check(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    kind, scope = _check_args(args)
    emit({"shown": shown(profile, kind, scope)})
