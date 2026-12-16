from __future__ import annotations

import os
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
SKILL_DIR = SCRIPTS_DIR.parent
TEMPLATES_DIR = SKILL_DIR / "templates"
REFERENCES_DIR = SKILL_DIR / "references"

SAMPLES = "samples"
NEGATIVES = "negatives"
QUEUE = "queue"
DRAFTS = "drafts"
INTAKE = ".intake"
SETUP_STATE = ".setup-state"
VOICE = "voice.md"
PRESETS = "presets.md"
STYLE = "style.json"
CHARSET = "charset.json"
JUDGE = "judge.json"
INDEX = "drafts/index.json"
FINALS = "drafts/finals"

UNTRACKED = (DRAFTS + "/", INTAKE + "/")


def resolve_profile(arg: str) -> Path:
    """The profile folder from SKILL.md's ${user_config.profile_dir}, with a leading ~ expanded."""
    return Path(os.path.expanduser(arg)).absolute()


def tmp_profile(profile: Path) -> Path:
    """Where setup step 0 builds the profile before its one atomic rename."""
    return profile.with_name(profile.name + ".tmp")


def claude_bin() -> str:
    return os.environ.get("GOODER_CLAUDE", "claude")


def scratch_root() -> Path:
    """Working copies and audit dirs live here, outside the profile and the project."""
    base = os.environ.get("GOODER_SCRATCH") or os.environ.get("TMPDIR") or "/tmp"
    return Path(base) / "gooder-writing"
