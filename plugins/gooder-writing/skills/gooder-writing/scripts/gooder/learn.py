"""Learn matching, kept finals (v1 keeps them, v2 learns) and queueing refine originals.

DESIGN.md "Learning" > "Input", "Baseline", "Build plan" > "Stages" ("Finals are kept, not learned"),
"Adding samples" > "Keeping refine originals".
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from typing import Optional, Tuple

from . import cuts, eml, frontmatter, paths, store
from . import index as draft_index
from .detect import require_ready
from .errors import GWError, emit, emit_text
from .formats import FinalRecord, IndexEntry, load_charset
from .inputs import read_bytes
from .pieces import (LEARN_MIN_WORDS, current_text, entry_fingerprint, entry_for, load, match_score,
                     read_input, stored_text, usage, write_scratch)
from .samples import NUMBERED, PREAMBLE, staged_pages
from .textutil import fingerprint, now, text_hash, word_count

QUEUE_LIMIT = 3

Best = Optional[Tuple[float, str, IndexEntry]]


def _better(best: Best, score: float, entry: IndexEntry) -> Best:
    # Ties go to the later version: normally the last one shown is the baseline.
    if score <= 0:
        return best
    if best is None or (score, entry["created"]) > (best[0], best[1]):
        return (score, entry["created"], entry)
    return best


def _staged_copy(path: Path) -> bool:
    try:
        return path.resolve().parent == (paths.scratch_root() / "finals").resolve()
    except OSError:
        return False


def stage(profile: Path, args: argparse.Namespace) -> None:
    """A private copy of a final the person handed over, minus the lines the model cut, printed numbered."""
    data = read_bytes(args.text)
    text = eml.text_or_body(data, email=eml.is_email(data, args.text.name))
    try:
        planned, problems = cuts.parse([cuts.parse_arg(c) for c in args.cut], len(cuts.split_lines(text)))
        if problems:
            raise cuts.CutError("; ".join(problems))
        applied = cuts.apply(text, planned)
    except cuts.CutError as err:
        raise GWError("invalid-file", str(err)) from None
    # Reading a later page of a staged copy shows that copy again, so its path and numbers hold.
    fresh = bool(args.cut) or not _staged_copy(args.text)
    if fresh:
        folder = paths.scratch_root() / "finals"
        folder.mkdir(mode=0o700, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=folder, prefix="final-", suffix=".md")
        os.close(fd)
        write_scratch(Path(name), applied.text)
    else:
        name = str(args.text)
    head = json.dumps({"ok": True, "path": name, **applied.report()}, ensure_ascii=False, separators=(",", ":"))
    pages = staged_pages(head + "\n\n" + PREAMBLE + NUMBERED, "final", "as staged", applied.text)
    if not 1 <= args.page <= len(pages):
        if fresh:
            os.unlink(name)
        raise GWError("not-found", f"there is no page {args.page}; pages run 1-{len(pages)}")
    emit_text(pages[args.page - 1] + f"[page {args.page} of {len(pages)}]")


def match(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    text = read_input(args.text)
    if word_count(text) < LEARN_MIN_WORDS:
        emit({"match": None, "is_refine_input": False})
        return
    text_fp = set(fingerprint(text))
    best_version: Best = None
    best_input: Best = None
    for e in draft_index.load(profile)["entries"]:
        score = match_score(text_fp, entry_fingerprint(profile, e))
        if e["kind"] == "refine-input":
            best_input = _better(best_input, score, e)
        else:
            best_version = _better(best_version, score, e)
    is_input = best_input is not None and (best_version is None or best_input[0] >= best_version[0])
    best = best_input if is_input else best_version
    found = None
    if best is not None:
        found = {"version": best[2]["version_id"], "piece": best[2]["piece_id"], "score": round(best[0], 4)}
    emit({"match": found, "is_refine_input": is_input})


def keep(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    final = read_input(args.text)
    if not final.strip():
        raise GWError("invalid-file", f"{args.text} is empty")
    idx = draft_index.load(profile)
    entry = entry_for(idx, args.version)
    if entry["kind"] != "version":
        raise GWError("refused", f"{args.version} is a refine input, not a draft the skill showed")
    if entry["path"] is None:
        raise GWError("not-found", f"{args.version} was pruned, so there is no baseline to keep it with")
    baseline = stored_text(profile, entry)
    first = not any(e["final"] is not None for e in idx["entries"])
    vid = entry["version_id"]
    final_rel = f"finals/{vid}.md"
    baseline_rel = f"finals/{vid}.baseline.md"
    store.write_text(profile, f"{paths.DRAFTS}/{final_rel}", final)
    store.write_text(profile, f"{paths.DRAFTS}/{baseline_rel}", baseline)
    banned = load_charset(profile)["banned"]
    record: FinalRecord = {
        "path": final_rel, "baseline": baseline_rel, "source": args.source, "converts": args.converts,
        "register": args.register, "banned_used": sorted(c for c in banned if final.count(c) > baseline.count(c)),
        "kept_at": now(), "learned": False,
    }
    entry["final"] = record
    # An edited-in-place draft is now handled; store its new hash so detect stops reporting it.
    entry["hash"] = text_hash(current_text(profile, entry))
    draft_index.save(profile, idx)
    emit({"kept": vid, "first": first})


def _queue_size(profile: Path) -> int:
    queue = profile / paths.QUEUE
    return len(list(queue.glob("*.md"))) if queue.is_dir() else 0


def queue_keep(profile: Path, args: argparse.Namespace) -> None:
    require_ready(profile)
    piece = load(profile, args.piece)
    pid = piece["id"]
    if piece["posture"] != "refine":
        raise GWError("refused", f"piece {pid} isn't a refine piece, so it has no original of the person's")
    input_rel = f"{paths.DRAFTS}/{pid}/input.md"
    if not (profile / input_rel).exists():
        raise GWError("not-found", f"piece {pid} has no stored input")
    queue_id = "q-" + pid[2:] if pid.startswith("p-") else "q-" + pid
    rel = f"{paths.QUEUE}/{queue_id}.md"
    if (profile / rel).exists():
        emit({"queued": queue_id, "size": _queue_size(profile)})
        return
    if _queue_size(profile) >= QUEUE_LIMIT:
        raise GWError("refused", f"the queue already holds {QUEUE_LIMIT} originals; add samples first")
    pasted = piece.get("input_pasted")
    if pasted is False and args.converts is None:
        usage("an input read from the person's file needs --converts for its source")
    meta: dict[str, frontmatter.Scalar] = {
        "id": queue_id, "piece": pid, "kept_at": now(), "provenance": "original", "source": args.source,
        # A pasted input reached the store as the model's copy, so it never decides a character rule.
        "converts": True if pasted is not False else bool(args.converts),
        "genre": piece["genre"], "register": piece["register"],
    }
    store.write_text(profile, rel, frontmatter.dump(meta, store.read_text(profile, input_rel)))
    emit({"queued": queue_id, "size": _queue_size(profile)})
