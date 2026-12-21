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
    # claude plugin eval's sandbox refuses writes under ~/.claude, where the default lives, and a
    # case can't set userConfig; EVAL_* variables are the only thing it can pass in.
    return Path(os.path.expanduser(os.environ.get("EVAL_GOODER_PROFILE") or arg)).absolute()


def tmp_profile(profile: Path) -> Path:
    """Where setup step 0 builds the profile before its one atomic rename."""
    return profile.with_name(profile.name + ".tmp")


def claude_bin() -> str:
    return os.environ.get("GOODER_CLAUDE", "claude")


def scratch_root() -> Path:
    """Working copies and audit dirs live here, outside the profile and the project.

    Created private to this user. A shared /tmp could hold a folder another user made first, who
    could then read or swap a working copy, so anything not owned by us with private mode is refused.
    """
    base = os.environ.get("GOODER_SCRATCH") or os.environ.get("TMPDIR") or "/tmp"
    root = Path(base) / f"gooder-writing-{os.getuid()}"
    root.mkdir(mode=0o700, exist_ok=True)
    st = root.lstat()
    if root.is_symlink() or st.st_uid != os.getuid() or st.st_mode & 0o077:
        from .errors import GWError

        raise GWError("refused", f"{root} isn't a private folder owned by you; remove it and try again")
    return root
