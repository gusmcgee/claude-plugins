"""Presets: deriving them from the samples, writing presets.md, and showing it.

v1 (DESIGN.md "Build plan" > "Stages", "Presets by genre"): a cell is a genre alone, so the preset
merge and thin preset thresholds count originals per genre.
"""
from __future__ import annotations

import argparse
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from . import paths, presets_md, store
from .errors import GWError, emit, emit_text
from .formats import REGISTERS
from .presets_md import Preset
from .samples import Meta, load_samples, normalize_genre
from .setup import read_json_file, require_profile

MERGE_BELOW = 2
THIN_BELOW = 3
NEAREST_TAGS = ("register", "audience", "source", "length")
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def load_presets(profile: Path) -> List[Preset]:
    if not (profile / paths.PRESETS).exists():
        return []
    return presets_md.parse(store.read_text(profile, paths.PRESETS))


def originals_by_genre(profile: Path) -> Dict[str, List[Meta]]:
    """Original samples grouped by genre label, newest id first within each genre."""
    groups: Dict[str, List[Meta]] = {}
    for meta, _ in load_samples(profile).values():
        if meta.get("provenance") == "original" and isinstance(meta.get("genre"), str):
            groups.setdefault(normalize_genre(str(meta["genre"])), []).append(meta)
    return groups


def _slug(label: str, taken: Set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-") or "preset"
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


def _tagset(samples: List[Meta]) -> Set[Tuple[str, Any]]:
    return {(key, s.get(key)) for s in samples for key in NEAREST_TAGS if s.get(key) is not None}


def _members(cells: List[str], groups: Dict[str, List[Meta]]) -> List[Meta]:
    return [s for c in cells for s in groups.get(c, [])]


def _nearest(genre: str, presets: Dict[str, Dict[str, Any]], groups: Dict[str, List[Meta]]) -> str:
    """The preset sharing the most tags with the genre's originals; ties go to the bigger, then by id."""
    mine = _tagset(groups[genre])

    def score(pid: str) -> Tuple[int, int, str]:
        theirs = _members(presets[pid]["cells"], groups)
        return (-len(mine & _tagset(theirs)), -len(theirs), pid)

    return min(presets, key=score)


def _observed_signoffs(members: List[Meta]) -> Dict[str, str]:
    """The most common sign-off per register among the preset's originals."""
    out: Dict[str, str] = {}
    for register in REGISTERS:
        seen = Counter(str(m["signoff"]) for m in members
                       if m.get("register") == register and isinstance(m.get("signoff"), str) and m["signoff"])
        if seen:
            best = max(seen.values())
            out[register] = min(s for s, n in seen.items() if n == best)
    return out


def _registers(members: List[Meta]) -> List[str]:
    present = {m.get("register") for m in members}
    return [r for r in REGISTERS if r in present]


def derive(profile: Path, args: argparse.Namespace) -> None:
    require_profile(profile)
    groups = originals_by_genre(profile)
    presets: Dict[str, Dict[str, Any]] = {}
    for p in load_presets(profile):
        presets[p["id"]] = {"id": p["id"], "name": p["name"], "cells": list(p["cells"]), "new": False,
                            "new_cells": [], "folded": []}
    owned = {c for p in presets.values() for c in p["cells"]}
    unowned = sorted((g for g in groups if g not in owned), key=lambda g: (-len(groups[g]), g))
    big = [g for g in unowned if len(groups[g]) >= MERGE_BELOW]
    small = [g for g in unowned if len(groups[g]) < MERGE_BELOW]
    # With every genre below the merge threshold, the largest one founds the only preset.
    founders = big if (big or presets) else small[:1]
    for g in founders:
        pid = _slug(g, set(presets))
        presets[pid] = {"id": pid, "name": g[:1].upper() + g[1:], "cells": [g], "new": True, "new_cells": [g],
                         "folded": []}
    for g in small:
        if g in founders:
            continue
        target = _nearest(g, presets, groups)
        presets[target]["cells"].append(g)
        presets[target]["new_cells"].append(g)
        presets[target]["folded"].append(g)
    out: List[Dict[str, Any]] = []
    for p in presets.values():
        members = _members(p["cells"], groups)
        out.append({"id": p["id"], "name": p["name"], "cells": p["cells"], "originals": len(members),
                    "thin": len(members) < THIN_BELOW, "registers": _registers(members),
                    "observed_signoffs": _observed_signoffs(members), "new": p["new"], "new_cells": p["new_cells"],
                    "folded": p["folded"]})
    emit({"presets": out})


def _one_line(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip()) and "\n" not in value


def _check_preset(i: int, raw: Any, current: Dict[str, Preset]) -> Tuple[Preset, List[str]]:
    where = f"preset {i + 1}"
    problems: List[str] = []
    if not isinstance(raw, dict):
        return {"id": "", "name": "", "cells": [], "signoffs": {}, "structure": [], "length_target": None}, [
            f"{where} must be an object"]
    unknown = sorted(set(raw) - {"id", "name", "cells", "signoffs", "structure", "length_target"})
    if unknown:
        problems.append(f"{where}: unknown key {', '.join(unknown)}")
    pid = raw.get("id")
    if not isinstance(pid, str) or not ID_PATTERN.match(pid):
        problems.append(f"{where}: id must be lowercase letters, digits and hyphens")
        pid = ""
    where = f"preset {pid or i + 1}"
    old = current.get(pid)
    name = raw.get("name")
    if not _one_line(name):
        problems.append(f"{where}: name must be one line")
    cells = raw.get("cells")
    if not isinstance(cells, list) or not cells or not all(_one_line(c) for c in cells):
        problems.append(f"{where}: cells must be a non-empty list of genre labels")
        cells = []
    signoffs = raw.get("signoffs", old["signoffs"] if old else {})
    if not isinstance(signoffs, dict) or not all(
            k in REGISTERS and isinstance(v, str) and v.strip() for k, v in signoffs.items()):
        problems.append(f"{where}: signoffs must map {', '.join(REGISTERS)} to sign-off text")
        signoffs = {}
    structure = raw.get("structure", old["structure"] if old else [])
    if not isinstance(structure, list) or not all(_one_line(s) for s in structure):
        problems.append(f"{where}: structure must be a list of one-line notes")
        structure = []
    target = raw.get("length_target", old["length_target"] if old else None)
    if target is not None and (isinstance(target, bool) or not isinstance(target, (int, float)) or target <= 0):
        problems.append(f"{where}: length_target must be a positive number or null")
        target = None
    preset: Preset = {"id": pid, "name": str(name).strip() if _one_line(name) else "",
                      "cells": [normalize_genre(str(c)) for c in cells], "signoffs": dict(signoffs),
                      "structure": [str(s).strip() for s in structure], "length_target": target}
    return preset, problems


def write(profile: Path, args: argparse.Namespace) -> None:
    require_profile(profile)
    data = read_json_file(args.file)
    if isinstance(data, dict) and isinstance(data.get("presets"), list):
        data = data["presets"]
    if not isinstance(data, list):
        raise GWError("invalid-file", "presets file must be a JSON list of presets")
    current = {p["id"]: p for p in load_presets(profile)}
    problems: List[str] = []
    presets: List[Preset] = []
    for i, raw in enumerate(data):
        preset, errs = _check_preset(i, raw, current)
        problems += errs
        presets.append(preset)
    ids = [p["id"] for p in presets if p["id"]]
    for dup in sorted({x for x in ids if ids.count(x) > 1}):
        problems.append(f"id {dup} is used twice")
    names = [p["name"].lower() for p in presets if p["name"]]
    for dup in sorted({x for x in names if names.count(x) > 1}):
        problems.append(f"name {dup!r} is used twice")
    owners: Dict[str, List[str]] = {}
    for p in presets:
        for c in p["cells"]:
            owners.setdefault(c, []).append(p["id"] or "?")
    for cell, who in sorted(owners.items()):
        if len(who) > 1:
            problems.append(f"genre {cell!r} belongs to more than one preset ({', '.join(who)})")
    groups = originals_by_genre(profile)
    for cell in sorted(set(groups) - set(owners)):
        problems.append(f"genre {cell!r} has originals but no preset")
    for p in presets:
        have = set(_registers(_members(p["cells"], groups)))
        for register in sorted(set(p["signoffs"]) - have):
            problems.append(f"preset {p['id']} has a {register} sign-off but no {register} originals")
    if not presets:
        problems.append("there must be at least one preset")
    if problems:
        raise GWError("invalid-file", "presets file: " + "; ".join(problems[:20]))
    if not (profile / paths.SETUP_STATE).exists():
        _refuse_changes(presets, list(current.values()))
    if len(presets) > 1:
        small = [p["id"] for p in presets if len(_members(p["cells"], groups)) < MERGE_BELOW]
        if small:
            raise GWError("refused", f"preset {', '.join(small)} would have fewer than {MERGE_BELOW} original "
                                     "samples; merge it into another preset")
    store.write_text(profile, paths.PRESETS, presets_md.dump(presets))
    emit({"presets": [p["id"] for p in presets]})


def _refuse_changes(new: List[Preset], old: List[Preset]) -> None:
    """v1 has no preset changes after setup: existing presets may only gain cells nobody owned."""
    by_id = {p["id"]: p for p in new}
    owned_before = {c for p in old for c in p["cells"]}
    changed: List[str] = []
    for p in old:
        q = by_id.get(p["id"])
        if q is None:
            changed.append(f"preset {p['id']} is missing")
            continue
        if q["name"] != p["name"]:
            changed.append(f"preset {p['id']} is renamed")
        if not set(p["cells"]) <= set(q["cells"]):
            changed.append(f"preset {p['id']} loses a genre")
        if any(q["signoffs"].get(r) != text for r, text in p["signoffs"].items()):
            changed.append(f"preset {p['id']} changes a sign-off")
    for q in new:
        before = next((p for p in old if p["id"] == q["id"]), None)
        moved = [c for c in q["cells"] if c in owned_before and (before is None or c not in before["cells"])]
        if moved:
            changed.append(f"preset {q['id']} takes {', '.join(moved)} from another preset")
    if changed:
        raise GWError("refused", "changing presets after setup isn't available yet (" + "; ".join(changed) + ")")


def _signoff_words(text: str) -> str:
    return " / ".join(line.strip() for line in text.split("\n") if line.strip())


def show(profile: Path, args: argparse.Namespace) -> None:
    require_profile(profile)
    presets = load_presets(profile)
    if not presets:
        emit_text("No presets yet.")
        return
    groups = originals_by_genre(profile)
    out: List[str] = []
    for p in presets:
        members = _members(p["cells"], groups)
        out.append(f"{p['name']} (id: {p['id']})")
        out.append(f"- Kinds of writing: {', '.join(p['cells'])}")
        by_register = Counter(str(m.get("register")) for m in members)
        detail = ", ".join(f"{r} {by_register[r]}" for r in REGISTERS if by_register[r])
        out.append(f"- Original samples: {len(members)}" + (f" ({detail})" if detail else ""))
        if len(members) < THIN_BELOW:
            out.append(f"- Thin: fewer than {THIN_BELOW} original samples, so drafts lean on the base voice")
        for register in REGISTERS:
            if register in p["signoffs"]:
                out.append(f"- Sign-off ({register}): {_signoff_words(p['signoffs'][register])}")
        for note in p["structure"]:
            out.append(f"- Structure: {note}")
        if p["length_target"] is not None:
            out.append(f"- Length: drafts aim for about {round(p['length_target'] * 100)}% of the usual length")
        out.append("")
    emit_text("\n".join(out).rstrip())
