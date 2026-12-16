"""The draft index (drafts/index.json): every version shown, pruning, and fingerprints."""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional, cast

from . import paths, store
from .formats import Index, IndexEntry, load_json_or
from .textutil import fingerprint, text_hash

KEEP_PIECES = 30


def load(profile: Path) -> Index:
    data = load_json_or(profile, paths.INDEX, None)
    if data is None:
        return {"version": 1, "entries": []}
    return cast(Index, data)


def save(profile: Path, index: Index) -> None:
    store.write_json(profile, paths.INDEX, index)


def find(index: Index, version_id: str) -> Optional[IndexEntry]:
    for e in index["entries"]:
        if e["version_id"] == version_id:
            return e
    return None


def add(profile: Path, entry: IndexEntry) -> Index:
    index = load(profile)
    if find(index, entry["version_id"]) is not None:
        raise ValueError(f"version {entry['version_id']} is already indexed")
    index["entries"].append(entry)
    prune(profile, index)
    save(profile, index)
    return index


def prune(profile: Path, index: Index) -> List[str]:
    """Keep files for the last KEEP_PIECES pieces and for kept finals; fingerprint the rest."""
    # Entries are appended in creation order, so position breaks ties between same-second timestamps.
    first_seen: dict[str, tuple[str, int]] = {}
    for pos, e in enumerate(index["entries"]):
        if e["piece_id"] not in first_seen:
            first_seen[e["piece_id"]] = (e["created"], pos)
    keep = set(sorted(first_seen, key=lambda p: first_seen[p], reverse=True)[:KEEP_PIECES])
    pruned: list[str] = []
    for e in index["entries"]:
        if e["pruned"] or e["piece_id"] in keep or e["final"] is not None or e["path"] is None:
            continue
        rel = f"{paths.DRAFTS}/{e['path']}"
        try:
            e["fingerprint"] = fingerprint(store.read_text(profile, rel))
        except Exception:
            e["fingerprint"] = []
        store.remove(profile, rel)
        private = Path(e["path"]).parent / ".private" / Path(e["path"]).name
        store.remove(profile, f"{paths.DRAFTS}/{private}")
        e["path"] = None
        e["pruned"] = True
        pruned.append(e["version_id"])
    for piece in {e["piece_id"] for e in index["entries"]} - keep:
        piece_dir = profile / paths.DRAFTS / piece
        if piece_dir.is_dir() and not any(
                x["piece_id"] == piece and not x["pruned"] for x in index["entries"]):
            store.remove(profile, f"{paths.DRAFTS}/{piece}")
    return pruned


def edited_in_place(profile: Path, index: Index) -> List[str]:
    """Versions whose clean copy no longer matches its stored hash, oldest first."""
    changed: list[str] = []
    for e in index["entries"]:
        if e["pruned"] or e["path"] is None or e["kind"] != "version":
            continue
        try:
            current = store.read_text(profile, f"{paths.DRAFTS}/{e['path']}")
        except Exception:
            continue
        if text_hash(current) != e["hash"]:
            changed.append(e["version_id"])
    return changed
