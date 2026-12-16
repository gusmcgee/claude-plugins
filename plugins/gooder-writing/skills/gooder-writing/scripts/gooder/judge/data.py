"""Profile reads the judge needs: samples, presets, the shared negative and version text."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import frontmatter, paths, presets_md, store
from ..errors import GWError
from ..formats import PieceState
from ..textutil import word_count

NEGATIVE_ID = "shared"
NEGATIVE_REL = f"{paths.NEGATIVES}/{NEGATIVE_ID}.md"


class Sample:
    def __init__(self, sample_id: str, meta: Dict[str, Any], body: str) -> None:
        self.id = sample_id
        self.meta = meta
        self.body = body
        self.words = word_count(body)

    @property
    def original(self) -> bool:
        return self.meta.get("provenance") == "original"


def require_profile(profile: Path) -> None:
    if not profile.is_dir():
        raise GWError("no-profile", f"no profile at {profile}")


def load_samples(profile: Path) -> List[Sample]:
    folder = profile / paths.SAMPLES
    if not folder.is_dir():
        return []
    out: List[Sample] = []
    for path in sorted(folder.glob("*.md")):
        rel = f"{paths.SAMPLES}/{path.name}"
        meta, body = frontmatter.parse(store.read_text(profile, rel), rel)
        out.append(Sample(str(meta.get("id") or path.stem), dict(meta), body.strip("\n")))
    return out


def preset_cells(profile: Path, preset_id: str) -> List[str]:
    try:
        presets = presets_md.parse(store.read_text(profile, paths.PRESETS))
    except GWError as e:
        if e.code == "not-found":
            return []
        raise
    for p in presets:
        if p["id"] == preset_id:
            return list(p["cells"])
    return []


def load_negative(profile: Path) -> Optional[Dict[str, Any]]:
    try:
        text = store.read_text(profile, NEGATIVE_REL)
    except GWError as e:
        if e.code == "not-found":
            return None
        raise
    meta, body = frontmatter.parse(text, NEGATIVE_REL)
    return {"meta": dict(meta), "text": body.strip("\n")}


def version_number(piece: PieceState, version_id: str) -> int:
    for v in piece["versions"]:
        if v["id"] == version_id:
            return v["n"]
    raise GWError("not-found", f"piece {piece['id']} has no version {version_id}")


def version_text(profile: Path, piece: PieceState, version_id: str) -> str:
    """The version as saved: state.py's private copy, which the person never edits, else the clean copy."""
    n = version_number(piece, version_id)
    base = f"{paths.DRAFTS}/{piece['id']}"
    try:
        return store.read_text(profile, f"{base}/.private/v{n}.md")
    except GWError as e:
        if e.code != "not-found":
            raise
    return store.read_text(profile, f"{base}/v{n}.md")


def version_parent(piece: PieceState, version_id: str) -> Optional[str]:
    for v in piece["versions"]:
        if v["id"] == version_id:
            return v["parent"]
    return None


def refine_input(profile: Path, piece: PieceState) -> Optional[str]:
    if piece["posture"] != "refine":
        return None
    try:
        return store.read_text(profile, f"{paths.DRAFTS}/{piece['id']}/input.md")
    except GWError as e:
        if e.code == "not-found":
            return None
        raise


def sources_dir(profile: Path, piece_id: str) -> Path:
    return store.inside(profile, f"{paths.DRAFTS}/{piece_id}/sources")
