"""`state.py profile commit`: the skill's commit, since its allowed-tools can't pre-approve git in the profile."""
from __future__ import annotations

import argparse
from pathlib import Path

from . import store
from .errors import emit
from .setup import require_profile, usage_error


def commit(profile: Path, args: argparse.Namespace) -> None:
    message: str = args.message
    if "\n" in message or "\r" in message or not message.strip():
        usage_error("--message must be one non-empty line")
    require_profile(profile)
    if not store.commit(profile, message.strip()):
        emit({"committed": False, "commit": None})
        return
    emit({"committed": True, "commit": store.git(profile, "rev-parse", "--short", "HEAD").strip()})
