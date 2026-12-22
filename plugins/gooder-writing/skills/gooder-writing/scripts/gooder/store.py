"""The one write path for the profile (DESIGN.md: every profile write goes through state.py)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TypedDict

from . import structured
from .errors import GWError
from .textutil import normalize


class Pair(TypedDict):
    old: str
    new: str


def inside(profile: Path, rel: str | Path) -> Path:
    target = (profile / rel).resolve()
    root = profile.resolve()
    if target != root and root not in target.parents:
        raise GWError("outside-profile", f"{rel} is outside the profile")
    return target


def write_text(profile: Path, rel: str | Path, text: str) -> Path:
    target = inside(profile, rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".tmp-", suffix=target.suffix)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(normalize(text))
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return target


def write_json(profile: Path, rel: str | Path, data: Any) -> Path:
    return write_text(profile, rel, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def read_text(profile: Path, rel: str | Path) -> str:
    target = inside(profile, rel)
    try:
        return normalize(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise GWError("not-found", f"{rel} doesn't exist in the profile") from None
    except UnicodeDecodeError:
        raise GWError("invalid-file", f"{rel} isn't UTF-8 text") from None


def read_json(profile: Path, rel: str | Path) -> Any:
    try:
        return json.loads(read_text(profile, rel))
    except ValueError as e:
        raise GWError("invalid-file", f"{rel} isn't valid JSON: {e}") from None


def remove(profile: Path, rel: str | Path) -> None:
    target = inside(profile, rel)
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink(missing_ok=True)


def load_pairs(path: Path) -> list[Pair]:
    try:
        data = structured.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise GWError("invalid-file", f"can't read pairs from {path}: {e}") from None
    if not isinstance(data, list):
        raise GWError("invalid-file", "pairs file must be a JSON list of {old, new}")
    pairs: list[Pair] = []
    for i, item in enumerate(data):
        if not isinstance(item, dict) or not isinstance(item.get("old"), str) or not isinstance(item.get("new"), str):
            raise GWError("invalid-file", f"pair {i} must be an object with string old and new")
        pairs.append({"old": item["old"], "new": item["new"]})
    return pairs


class PairFailure(TypedDict):
    index: int
    code: str


def apply_pairs(text: str, pairs: Sequence[Pair]) -> tuple[str, int, list[PairFailure]]:
    """Apply each pair whose old occurs exactly once, in order; report the rest without stopping."""
    applied = 0
    failed: list[PairFailure] = []
    for i, pair in enumerate(pairs):
        old = normalize(pair["old"])
        count = text.count(old) if old else 0
        if count == 1:
            text = text.replace(old, normalize(pair["new"]), 1)
            applied += 1
        else:
            failed.append({"index": i, "code": "pair-not-found" if count == 0 else "pair-ambiguous"})
    return text, applied, failed


def git(profile: Path, *args: str, check: bool = True) -> str:
    try:
        proc = subprocess.run(["git", "-C", str(profile), *args], stdin=subprocess.DEVNULL, capture_output=True,
                              text=True)
    except FileNotFoundError:
        raise GWError("missing-tool", "git isn't installed") from None
    if check and proc.returncode != 0:
        raise GWError("git-failed", f"git {args[0]} failed: {proc.stderr.strip()[:300]}")
    return proc.stdout


def init_repo(path: Path) -> None:
    git(path, "init", "-q")
    # A signing setup can open a passphrase prompt mid-request; profile commits are local undo points.
    git(path, "config", "commit.gpgsign", "false")


def commit(profile: Path, message: str) -> bool:
    """Stage and commit every change inside the profile folder; False when there was nothing to commit."""
    if "\n" in message:
        raise ValueError("commit messages are one line")
    # The profile can live inside a larger repo (a dotfiles repo, say), so every step is limited to its
    # folder: a profile commit must never take that repo's other changes with it.
    git(profile, "add", "-A", "--", ".")
    if not git(profile, "status", "--porcelain", "--", "."):
        return False
    identity: list[str] = []
    if not git(profile, "config", "user.email", check=False).strip():
        identity = ["-c", "user.name=gooder-writing", "-c", "user.email=gooder-writing@localhost"]
    git(profile, *identity, "commit", "-q", "-m", message, "--", ".")
    return True
