"""State detection: the first thing SKILL.md runs on a new request (DESIGN.md "Setup")."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import index as draft_index
from . import paths
from .errors import GWError


def missing_tools() -> List[str]:
    return [t for t in ("git",) if shutil.which(t) is None] + (
        [] if shutil.which(paths.claude_bin()) else ["claude"])


def setup_step(profile: Path) -> Optional[int]:
    path = profile / paths.SETUP_STATE
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return int(data["step"])
    except (ValueError, KeyError, TypeError):
        raise GWError("invalid-file", ".setup-state is damaged; delete it to restart setup") from None


def detect(profile: Path) -> Dict[str, Any]:
    cleaned = False
    tmp = paths.tmp_profile(profile)
    if tmp.exists():
        shutil.rmtree(tmp)
        cleaned = True
    result: Dict[str, Any] = {
        "state": "fresh", "resume_step": None, "cleaned_tmp": cleaned, "edited_drafts": [],
        "missing_tools": missing_tools(), "self_test_due": False, "allow_rule": None, "queue": 0,
    }
    if not profile.is_dir():
        return result
    step = setup_step(profile)
    if step is not None:
        result.update(state="resume", resume_step=step)
        return result
    if not (profile / paths.VOICE).exists():
        return result
    result["state"] = "ready"
    result["edited_drafts"] = draft_index.edited_in_place(profile, draft_index.load(profile))
    queue = profile / paths.QUEUE
    result["queue"] = len(list(queue.glob("*.md"))) if queue.is_dir() else 0
    from .judge.status import selftest_due

    result["self_test_due"] = selftest_due(profile)
    from .settings import allow_rule_present

    result["allow_rule"] = allow_rule_present()
    return result


def require_ready(profile: Path) -> None:
    state = detect_light(profile)
    if state == "fresh":
        raise GWError("no-profile", f"no profile at {profile}")
    if state == "resume":
        raise GWError("setup-incomplete", "setup hasn't finished")


def detect_light(profile: Path) -> str:
    if not profile.is_dir() or not (profile / paths.VOICE).exists():
        return "resume" if (profile / paths.SETUP_STATE).exists() else "fresh"
    return "resume" if (profile / paths.SETUP_STATE).exists() else "ready"


