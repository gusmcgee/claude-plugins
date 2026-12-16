"""Sources the person gave for a piece, and the scratch directory the auditor reads (DESIGN.md "Verify")."""
from __future__ import annotations

import argparse
import re
import shutil
import tempfile
from pathlib import Path
from typing import List

from . import paths, store
from . import index as draft_index
from .detect import require_ready
from .errors import GWError, emit
from .pieces import entry_for, load, read_input, stored_text, usage, write_scratch

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
_URL = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:/")
TEXT_SUFFIXES = (".txt", ".md", ".eml")


def _source_names(profile: Path, piece_id: str) -> List[str]:
    folder = profile / paths.DRAFTS / piece_id / "sources"
    return sorted(p.name for p in folder.iterdir() if p.is_file()) if folder.is_dir() else []


def _safe_name(raw: str) -> str:
    name = _UNSAFE.sub("-", raw.strip()).strip(".-") or "source"
    if Path(name).suffix.lower() not in TEXT_SUFFIXES:
        name += ".txt"
    return name


def add(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    if (args.file is None) == (args.text is None):
        usage("give exactly one of --file or --text")
    piece = load(profile, args.piece)
    pid = piece["id"]
    existing = _source_names(profile, pid)
    if args.file is not None:
        if _URL.match(str(args.file)) or str(args.file).lower().startswith("www."):
            raise GWError("refused", "links aren't read in this version; paste the page's text instead")
        text = read_input(args.file)
        default = f"pasted-{len(existing) + 1}.txt" if args.stdin_dest == "file" else Path(args.file).name
    else:
        text = read_input(args.text)
        default = f"pasted-{len(existing) + 1}.txt"
    if not text.strip():
        raise GWError("invalid-file", "that source is empty")
    name = _safe_name(args.name or default)
    stem, suffix = Path(name).stem, Path(name).suffix
    n = 2
    while name in existing:
        name = f"{stem}-{n}{suffix}"
        n += 1
    store.write_text(profile, f"{paths.DRAFTS}/{pid}/sources/{name}", text)
    emit({"sources": _source_names(profile, pid)})


def audit_dir(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    piece = load(profile, args.piece)
    pid = piece["id"]
    names = _source_names(profile, pid)
    if not names:
        raise GWError("not-found", f"piece {pid} has no sources to audit against")
    draft = stored_text(profile, entry_for(draft_index.load(profile), args.version, pid))
    root = paths.scratch_root() / "audit"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    for old in root.glob(f"{pid}-*"):
        shutil.rmtree(old, ignore_errors=True)
    folder = Path(tempfile.mkdtemp(prefix=f"{pid}-", dir=root))
    write_scratch(folder / "draft.md", draft)
    for name in names:
        write_scratch(folder / "sources" / name, store.read_text(profile, f"{paths.DRAFTS}/{pid}/sources/{name}"))
    emit({"dir": str(folder)})
