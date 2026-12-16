from __future__ import annotations

import argparse
from pathlib import Path

from .errors import emit
from .settings import allow_rule_present, user_settings_path


def allow_rule(profile: Path, args: argparse.Namespace) -> None:
    emit({"allowed": allow_rule_present(), "path": str(user_settings_path())})
