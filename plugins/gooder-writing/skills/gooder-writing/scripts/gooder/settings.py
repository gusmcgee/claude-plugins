"""Read-only checks of Claude Code's own settings files (never written by scripts)."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, List, Optional

ALLOW_RULES = ("Skill(gooder-writing:gooder-writing)", "Skill(gooder-writing:*)")
AGENTS_MD_PLUGIN = "cc-plugin-agents-md@builtin"


def user_settings_path() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    return Path(base) / "settings.json"


def managed_settings_path() -> Path:
    if sys.platform == "darwin":
        return Path("/Library/Application Support/ClaudeCode/managed-settings.json")
    if sys.platform.startswith("win"):
        return Path(r"C:\Program Files\ClaudeCode\managed-settings.json")
    return Path("/etc/claude-code/managed-settings.json")


def _load(path: Path) -> Optional[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _settings() -> List[dict[str, Any]]:
    return [d for d in (_load(user_settings_path()), _load(managed_settings_path())) if d is not None]


def allow_rule_present() -> bool:
    for data in _settings():
        perms = data.get("permissions")
        allow = perms.get("allow") if isinstance(perms, dict) else None
        if isinstance(allow, list) and any(r in ALLOW_RULES for r in allow):
            return True
    return False


def agents_md_config_hash() -> Optional[str]:
    """Hash of the AGENTS.md reader plugin's config, which the judge's init check can't see."""
    found: list[Any] = []
    for data in _settings():
        configs = data.get("pluginConfigs")
        if isinstance(configs, dict) and AGENTS_MD_PLUGIN in configs:
            found.append(configs[AGENTS_MD_PLUGIN])
    if not found:
        return None
    blob = json.dumps(found, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()
