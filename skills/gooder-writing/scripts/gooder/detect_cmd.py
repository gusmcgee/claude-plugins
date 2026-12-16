from __future__ import annotations

import argparse
from pathlib import Path

from .detect import detect
from .errors import emit


def run(profile: Path, args: argparse.Namespace) -> None:
    emit(detect(profile))
