from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Optional

from .. import paths
from . import config
from ..formats import load_judge_state
from ..settings import agents_md_config_hash

SELF_TEST_RETRIES = config.SELF_TEST_RETRIES


def cli_version() -> Optional[str]:
    try:
        proc = subprocess.run([paths.claude_bin(), "--version"], stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = proc.stdout.strip().split()
    return out[0] if proc.returncode == 0 and out else None


def selftest_due(profile: Path) -> bool:
    """Whether the next request that makes an isolated call must run the self-test first."""
    state = load_judge_state(profile)
    version = cli_version()
    if state["result"] is None or version is None or state["cli_version"] != version:
        return True
    if state["agents_md_config_hash"] != agents_md_config_hash():
        return True
    return state["result"] == "inconclusive" and state["inconclusive_runs"] < SELF_TEST_RETRIES
