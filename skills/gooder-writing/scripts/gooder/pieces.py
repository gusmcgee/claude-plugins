"""Pieces, versions and working copies (DESIGN.md "Pieces", "Save draft", "Revisions", "Named files")."""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import secrets
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, NoReturn, Optional, Set, Tuple, cast

from . import index as draft_index
from . import paths, store
from .detect import require_ready
from .errors import GWError, emit, emit_text
from .formats import Index, IndexEntry, PieceState, VersionRef, load_piece, save_piece
from .textutil import fingerprint, normalize, now, overlap, text_hash, word_count, words

_PIECE_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
EXTENDED_WORDS = 300
LEARN_MIN_WORDS = 20
LEARN_MIN_OVERLAP = 0.4


def usage(message: str) -> NoReturn:
    sys.stderr.write(f"state.py: error: {message}\n")
    raise SystemExit(2)


def read_input(path: Path) -> str:
    """A text file the model or the person handed over (in the project or the scratch area)."""
    try:
        return normalize(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise GWError("not-found", f"{path} doesn't exist") from None
    except UnicodeDecodeError:
        raise GWError("invalid-file", f"{path} isn't UTF-8 text; save it as plain text first") from None
    except OSError as e:
        raise GWError("invalid-file", f"can't read {path}: {e.strerror}") from None


def write_scratch(path: Path, text: str) -> Path:
    """Atomic write outside the profile, in a folder only this user can read."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=path.suffix)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(normalize(text))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return path


def piece_dir(piece_id: str) -> str:
    if not _PIECE_ID.match(piece_id):
        raise GWError("not-found", f"no piece {piece_id!r}")
    return f"{paths.DRAFTS}/{piece_id}"


def load(profile: Path, piece_id: str) -> PieceState:
    rel = f"{piece_dir(piece_id)}/state.json"
    if not (profile / rel).exists():
        raise GWError("not-found", f"no piece {piece_id} (it may have been pruned)")
    return load_piece(profile, piece_id)


def entry_for(index: Index, version_id: str, piece_id: Optional[str] = None) -> IndexEntry:
    entry = draft_index.find(index, version_id)
    if entry is None or (piece_id is not None and entry["piece_id"] != piece_id):
        where = f" in piece {piece_id}" if piece_id else ""
        raise GWError("not-found", f"no version {version_id}{where}")
    return entry


def private_rel(entry_path: str) -> str:
    p = Path(entry_path)
    return f"{paths.DRAFTS}/{p.parent}/.private/{p.name}"


def stored_text(profile: Path, entry: IndexEntry) -> str:
    """The text as the skill saved it: the private copy, which the person never edits."""
    if entry["path"] is None:
        raise GWError("not-found", f"{entry['version_id']} was pruned; only its fingerprint is left")
    private = private_rel(entry["path"])
    if (profile / private).exists():
        return store.read_text(profile, private)
    return store.read_text(profile, f"{paths.DRAFTS}/{entry['path']}")


def current_text(profile: Path, entry: IndexEntry) -> str:
    """The clean copy as it is now, edits in place included."""
    if entry["path"] is None:
        raise GWError("not-found", f"{entry['version_id']} was pruned; only its fingerprint is left")
    rel = f"{paths.DRAFTS}/{entry['path']}"
    if (profile / rel).exists():
        return store.read_text(profile, rel)
    return stored_text(profile, entry)


def entry_fingerprint(profile: Path, entry: IndexEntry) -> Set[str]:
    if entry["pruned"] or entry["path"] is None:
        return set(entry["fingerprint"] or [])
    try:
        return set(fingerprint(stored_text(profile, entry)))
    except GWError:
        return set()


def match_score(text_fp: Set[str], entry_fp: Set[str]) -> float:
    """The learn match measure; below LEARN_MIN_OVERLAP counts as no match (0.0)."""
    score = overlap(text_fp, entry_fp)
    return score if score >= LEARN_MIN_OVERLAP else 0.0


def working_path(piece_id: str) -> Path:
    piece_dir(piece_id)
    return paths.scratch_root() / "working" / f"{piece_id}.md"


def working_base_path(piece_id: str) -> Path:
    """The text the working copy started from, so a rewrite share counts only the skill's changes."""
    return working_path(piece_id).with_suffix(".base.md")


def version_base_path(version_id: str) -> Path:
    """The working base a saved version was made from."""
    return paths.scratch_root() / "working" / f"{version_id}.base.md"


def _voice_source_label(piece: PieceState) -> str:
    vs = piece["voice_source"]
    return f"{vs['kind']}:{vs['id']}" if vs else "none"


def _length_target(profile: Path, preset_id: Optional[str]) -> Optional[float]:
    if preset_id is None or not (profile / paths.PRESETS).exists():
        return None
    from .presets_md import parse

    try:
        presets = parse(store.read_text(profile, paths.PRESETS))
    except GWError:
        return None
    for p in presets:
        if p["id"] == preset_id:
            return p["length_target"]
    return None


def _index_entry(profile: Path, piece: PieceState, version_id: str, parent: Optional[str], text: str,
                 created: str, rel_path: str, kind: str) -> IndexEntry:
    return {
        "version_id": version_id, "parent_id": parent, "piece_id": piece["id"], "hash": text_hash(text),
        "cell": piece["genre"], "voice_source": _voice_source_label(piece), "posture": piece["posture"],
        "tier": piece["tier"], "length_target": _length_target(profile, piece["primary_preset"]),
        "context_key": piece["context_key"], "created": created, "path": rel_path, "pruned": False,
        "fingerprint": None, "kind": "refine-input" if kind == "refine-input" else "version", "final": None,
    }


def _new_id(profile: Path, created: str) -> str:
    stamp = created.replace("-", "").replace(":", "").replace("T", "-").rstrip("Z")
    while True:
        piece_id = f"p-{stamp}-{secrets.token_hex(2)}"
        if not (profile / paths.DRAFTS / piece_id).exists():
            return piece_id


def _drop_abandoned(profile: Path, index: Index) -> None:
    """Remove piece folders never saved (no index entries) once they fall outside the kept pieces."""
    drafts = profile / paths.DRAFTS
    if not drafts.is_dir():
        return
    created: Dict[str, str] = {}
    for e in index["entries"]:
        created[e["piece_id"]] = min(created.get(e["piece_id"], e["created"]), e["created"])
    orphans: List[str] = []
    for state in drafts.glob("*/state.json"):
        pid = state.parent.name
        if pid in created:
            continue
        try:
            created[pid] = str(load_piece(profile, pid)["created"])
        except (GWError, KeyError, TypeError):
            continue
        orphans.append(pid)
    keep = set(sorted(created, key=lambda p: created[p], reverse=True)[:draft_index.KEEP_PIECES])
    for pid in orphans:
        if pid not in keep:
            store.remove(profile, f"{paths.DRAFTS}/{pid}")


def _parse_voice_source(raw: Optional[str]) -> Optional[Dict[str, str]]:
    if not raw:
        return None
    kind, sep, ident = raw.partition(":")
    if not sep or kind not in ("preset", "register") or not ident:
        usage("--voice-source must be preset:<id> or register:<register>")
    return {"kind": kind, "id": ident}


def new(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    if args.posture == "refine" and args.input is None:
        usage("a refine piece needs --input, the person's original text")
    if args.posture == "ghostwrite" and args.input is not None:
        usage("--input is only for refine pieces")
    if args.pasted and args.input is None:
        usage("--pasted describes --input")
    original = read_input(args.input) if args.input is not None else None
    created = now()
    piece_id = _new_id(profile, created)
    d5 = [x.strip() for x in (args.d5_ids or "").split(",") if x.strip()]
    piece: Dict[str, Any] = {
        "id": piece_id, "created": created, "posture": args.posture,
        "genre": " ".join(args.genre.lower().split()), "register": args.register, "audience": args.audience,
        "context_key": " ".join(args.context_key.split()),
        "primary_preset": args.primary_preset or None,
        "voice_source": _parse_voice_source(args.voice_source),
        "low_confidence": args.low_confidence,
        "named_file": str(Path(args.named_file).absolute()) if args.named_file else None,
        "tier": "standard", "d5_ids": d5, "versions": [], "lineup": None,
        "judge": {"calls": 0, "replacements": 0, "rounds": [], "best": None, "revision_calls": 0},
        "audit": {"audits": 0, "reaudits": 0, "claims": []},
        "range_log": [], "offers": {},
        "input_pasted": args.pasted if original is not None else None,
    }
    state = cast(PieceState, piece)
    save_piece(profile, state)
    if original is not None:
        store.write_text(profile, f"{paths.DRAFTS}/{piece_id}/input.md", original)
        entry = _index_entry(profile, state, f"{piece_id}-input", None, original, created,
                             f"{piece_id}/input.md", "refine-input")
        idx = draft_index.add(profile, entry)
    else:
        idx = draft_index.load(profile)
    _drop_abandoned(profile, idx)
    emit({"piece": piece_id})


def show(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    state: Dict[str, Any] = json.loads(json.dumps(load(profile, args.id)))
    # The lineup holds sample and negative text, which reaches the model only inside samples
    # print's data markers (DESIGN.md "Firewall"), so show its ids and lengths instead.
    lineup = state.get("lineup")
    if isinstance(lineup, dict):
        for slot in ("human_control", "negative"):
            entry = lineup.get(slot)
            if isinstance(entry, dict) and "text" in entry:
                entry["words"] = word_count(str(entry.pop("text")))
    emit(state)


def _key_words(key: str) -> Set[str]:
    return {w.lower() for w in words(key)}


def find(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    idx = draft_index.load(profile)
    text_fp: Optional[Set[str]] = None
    if args.text is not None:
        text = read_input(args.text)
        text_fp = set(fingerprint(text)) if word_count(text) >= LEARN_MIN_WORDS else set()
    key = _key_words(args.context_key) if args.context_key else None
    by_piece: Dict[str, List[IndexEntry]] = {}
    for e in idx["entries"]:
        by_piece.setdefault(e["piece_id"], []).append(e)
    found: List[Tuple[float, str, Dict[str, Any]]] = []
    for pid, entries in by_piece.items():
        if not (profile / paths.DRAFTS / pid / "state.json").exists():
            continue
        context_key = entries[0]["context_key"]
        created = min(e["created"] for e in entries)
        if key is None and text_fp is None:
            found.append((0.0, created, {"piece": pid, "context_key": context_key, "score": None}))
            continue
        score = 0.0
        if key:
            theirs = _key_words(context_key)
            union = key | theirs
            score = len(key & theirs) / len(union) if union else 0.0
        if text_fp:
            for e in entries:
                score = max(score, match_score(text_fp, entry_fingerprint(profile, e)))
        if score > 0:
            found.append((score, created, {"piece": pid, "context_key": context_key, "score": round(score, 4)}))
    found.sort(key=lambda t: (t[0], t[1]), reverse=True)
    emit({"candidates": [c for _, _, c in found]})


def working_new(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    if args.from_version and args.from_file:
        usage("give --from-version or --from-file, not both")
    piece = load(profile, args.piece)
    if args.from_version:
        text = current_text(profile, entry_for(draft_index.load(profile), args.from_version, piece["id"]))
    elif args.from_file:
        text = read_input(args.from_file)
    elif (profile / paths.DRAFTS / piece["id"] / "input.md").exists():
        text = store.read_text(profile, f"{paths.DRAFTS}/{piece['id']}/input.md")
    else:
        text = ""
    write_scratch(working_base_path(piece["id"]), text)
    emit({"path": str(write_scratch(working_path(piece["id"]), text))})


def _working_text(piece_id: str) -> Tuple[Path, str]:
    path = working_path(piece_id)
    if not path.exists():
        raise GWError("not-found", f"piece {piece_id} has no working copy; run working new first")
    return path, read_input(path)


def working_apply(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    piece = load(profile, args.piece)
    path, text = _working_text(piece["id"])
    pairs = store.load_pairs(args.pairs)
    text, applied, failed = store.apply_pairs(text, pairs)
    if applied:
        write_scratch(path, text)
    emit({"applied": applied, "failed": failed})


def working_show(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    piece = load(profile, args.piece)
    emit_text(_working_text(piece["id"])[1])


def version_save(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    piece = load(profile, args.piece)
    pid = piece["id"]
    _, text = _working_text(pid)
    if not text.strip():
        raise GWError("refused", "the working copy is empty; there is nothing to save")
    versions = piece["versions"]
    if args.parent:
        if args.parent not in {v["id"] for v in versions}:
            raise GWError("not-found", f"no version {args.parent} in piece {pid}")
        parent: Optional[str] = args.parent
    else:
        parent = versions[-1]["id"] if versions else None
    n = max((v["n"] for v in versions), default=0) + 1
    version_id = f"{pid}-v{n}"
    created = now()
    if not versions:
        extended = piece["posture"] == "ghostwrite" and word_count(text) >= EXTENDED_WORDS
        piece["tier"] = "extended" if extended else "standard"
    rel = f"{pid}/v{n}.md"
    store.write_text(profile, private_rel(rel), text)
    store.write_text(profile, f"{paths.DRAFTS}/{rel}", text)
    base_file = working_base_path(pid)
    if base_file.exists():
        write_scratch(version_base_path(version_id), read_input(base_file))
    write_scratch(base_file, text)
    ref: VersionRef = {"id": version_id, "n": n, "parent": parent, "hash": text_hash(text), "created": created}
    versions.append(ref)
    save_piece(profile, piece)
    draft_index.add(profile, _index_entry(profile, piece, version_id, parent, text, created, rel, "version"))
    emit({"version": version_id, "path": str(profile / paths.DRAFTS / rel)})


def version_show(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    emit_text(stored_text(profile, entry_for(draft_index.load(profile), args.version)))


def _occurs_once(haystack: str, needle: str) -> bool:
    first = haystack.find(needle)
    return first != -1 and haystack.find(needle, first + 1) == -1


def make_pair(current: str, new_text: str) -> Dict[str, Any]:
    """One {old, new} pair turning current into new_text, or the whole text when it covers most of it."""
    if current == new_text:
        return {"mode": "unchanged"}
    if not current.strip():
        return {"mode": "write", "text": new_text}
    a = current.splitlines(keepends=True)
    b = new_text.splitlines(keepends=True)
    prefix = 0
    while prefix < min(len(a), len(b)) and a[prefix] == b[prefix]:
        prefix += 1
    suffix = 0
    while suffix < min(len(a), len(b)) - prefix and a[-1 - suffix] == b[-1 - suffix]:
        suffix += 1
    lo, hi_a, hi_b = prefix, len(a) - suffix, len(b) - suffix
    upward = True
    while True:
        old = "".join(a[lo:hi_a])
        if (old and _occurs_once(current, old)) or (lo == 0 and hi_a == len(a)):
            break
        if (upward and lo > 0) or hi_a == len(a):
            lo -= 1
        else:
            hi_a += 1
            hi_b += 1
        upward = not upward
    old = "".join(a[lo:hi_a])
    if len(old) * 2 > len(current):
        return {"mode": "write", "text": new_text}
    return {"mode": "edit", "old": old, "new": "".join(b[lo:hi_b])}


def version_pair(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    text = stored_text(profile, entry_for(draft_index.load(profile), args.version))
    target: Path = args.file
    current = read_input(target) if target.exists() else ""
    emit(make_pair(current, text))


def rewritten_share(base: str, revised: str) -> float:
    """Share of words not carried over unchanged, against the longer of the two texts."""
    a, b = words(base), words(revised)
    longest = max(len(a), len(b))
    if longest == 0:
        return 0.0
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    kept = sum(block.size for block in matcher.get_matching_blocks())
    return round(1 - kept / longest, 4)


def share(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    piece = load(profile, args.piece)
    idx = draft_index.load(profile)
    entry = entry_for(idx, args.version, piece["id"])
    if entry["kind"] != "version":
        raise GWError("not-found", f"{args.version} isn't a version")
    if args.against == "parent":
        if entry["parent_id"] is None:
            raise GWError("not-found", f"{args.version} has no parent version")
        base_file = version_base_path(entry["version_id"])
        if base_file.exists():
            base = read_input(base_file)
        else:
            base = current_text(profile, entry_for(idx, entry["parent_id"]))
    else:
        rel = f"{paths.DRAFTS}/{piece['id']}/input.md"
        if not (profile / rel).exists():
            raise GWError("not-found", f"piece {piece['id']} has no refine input")
        base = store.read_text(profile, rel)
    emit({"rewritten_share": rewritten_share(base, stored_text(profile, entry))})
