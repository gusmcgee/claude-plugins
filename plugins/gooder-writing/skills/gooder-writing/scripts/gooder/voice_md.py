"""voice.md: sections of `- <trait> <JSON>` entries (docs/contracts.md)."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Literal, TypedDict

from .errors import GWError

BASE = "Base voice"


class _EntryRequired(TypedDict):
    trait: str
    kind: Literal["derived", "learned", "stated"]
    key: "str | None"
    evidence: int
    sources: List[str]


class Entry(_EntryRequired, total=False):
    qualifier: Dict[str, str]
    at: str
    # A stated "not this" entry: suppresses a sample-derived trait on step 8 reruns.
    # Spelled "not" in the file; renamed here because `not` is a keyword.
    negated: bool


Sections = Dict[str, List[Entry]]


def section_for_preset(preset_id: str) -> str:
    return f"Preset: {preset_id}"


def parse(text: str) -> Sections:
    sections: Sections = {}
    current: str | None = None
    for n, line in enumerate(text.split("\n"), start=1):
        if line.startswith("## "):
            current = line[3:].strip()
            sections.setdefault(current, [])
        elif line.startswith("- ") and current is not None:
            sections[current].append(_entry(line[2:], n))
        elif line.strip() and not line.startswith("# ") and current is not None:
            raise GWError("invalid-file", f"voice.md line {n}: expected '- <trait> <JSON>'")
    return sections


def _entry(body: str, n: int) -> Entry:
    if not body.endswith("}"):
        raise GWError("invalid-file", f"voice.md line {n}: entry has no metadata")
    meta: dict[str, Any] | None = None
    start = body.find(" {")
    while start != -1:
        try:
            parsed = json.loads(body[start + 1:])
        except ValueError:
            parsed = None
        if isinstance(parsed, dict) and "kind" in parsed:
            meta = parsed
            break
        start = body.find(" {", start + 1)
    if meta is None:
        raise GWError("invalid-file", f"voice.md line {n}: metadata isn't JSON")
    if meta.get("kind") not in ("derived", "learned", "stated"):
        raise GWError("invalid-file", f"voice.md line {n}: bad kind")
    entry: Entry = {
        "trait": body[:start].strip(), "kind": meta["kind"], "key": meta.get("key"),
        "evidence": int(meta.get("evidence", 0)), "sources": list(meta.get("sources", [])),
    }
    if isinstance(meta.get("qualifier"), dict):
        entry["qualifier"] = meta["qualifier"]
    if isinstance(meta.get("at"), str):
        entry["at"] = meta["at"]
    if meta.get("not") is True:
        entry["negated"] = True
    return entry


def dump(sections: Sections) -> str:
    out = ["# Voice", ""]
    order = [BASE] + sorted(k for k in sections if k != BASE)
    for name in order:
        if name not in sections:
            continue
        out.append(f"## {name}")
        for e in sections[name]:
            meta: dict[str, Any] = {"kind": e["kind"], "key": e["key"], "evidence": e["evidence"],
                                    "sources": e["sources"]}
            if "qualifier" in e:
                meta["qualifier"] = e["qualifier"]
            if "at" in e:
                meta["at"] = e["at"]
            if e.get("negated"):
                meta["not"] = True
            out.append(f"- {e['trait']} {json.dumps(meta, ensure_ascii=False)}")
        out.append("")
    return "\n".join(out)


def plain(sections: Sections, names: list[str]) -> str:
    """What `state.py voice show` prints: traits, qualifiers in words, "not this" entries marked, and
    how many samples a derived trait was seen in, so a drafter can use it about as often."""
    out: list[str] = []
    for name in names:
        entries = sections.get(name)
        if not entries:
            continue
        out.append(f"{name}:")
        for e in entries:
            q = e.get("qualifier") or {}
            when = ", ".join(f"{k} {v}" for k, v in q.items())
            prefix = "Not this: " if e.get("negated") else ""
            seen = e.get("evidence") if e.get("kind") == "derived" else None
            notes = ([f"only for {when}"] if when else []) + ([f"seen in {seen} sample{'s' if seen != 1 else ''}"] if seen else [])
            out.append(f"- {prefix}{e['trait']}" + (f" ({'; '.join(notes)})" if notes else ""))
        out.append("")
    return "\n".join(out).rstrip() + "\n" if out else ""
