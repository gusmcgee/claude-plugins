"""presets.md: `## <name>` sections of `- key: <JSON>` lines (docs/contracts.md)."""
from __future__ import annotations

import json
from typing import Any, TypedDict

from .errors import GWError


class Preset(TypedDict):
    id: str
    name: str
    cells: list[str]
    signoffs: dict[str, str]
    structure: list[str]
    length_target: float | None


_FIELDS = ("id", "cells", "signoffs", "structure", "length_target")


def parse(text: str) -> list[Preset]:
    presets: list[Preset] = []
    current: dict[str, Any] | None = None
    for n, line in enumerate(text.split("\n"), start=1):
        if line.startswith("## "):
            if current is not None:
                presets.append(_finish(current))
            current = {"name": line[3:].strip()}
        elif line.startswith("- ") and current is not None:
            key, sep, raw = line[2:].partition(":")
            key = key.strip()
            if not sep or key not in _FIELDS:
                raise GWError("invalid-file", f"presets.md line {n}: unknown field {key!r}")
            try:
                current[key] = json.loads(raw)
            except ValueError:
                raise GWError("invalid-file", f"presets.md line {n}: value isn't JSON") from None
        elif line.strip() and not line.startswith("# ") and current is not None:
            raise GWError("invalid-file", f"presets.md line {n}: expected '- key: value'")
    if current is not None:
        presets.append(_finish(current))
    ids = [p["id"] for p in presets]
    if len(set(ids)) != len(ids):
        raise GWError("invalid-file", "presets.md has duplicate preset ids")
    return presets


def _finish(raw: dict[str, Any]) -> Preset:
    name = raw.get("name", "")
    if not isinstance(raw.get("id"), str) or not raw["id"]:
        raise GWError("invalid-file", f"preset {name!r} has no id")
    cells = raw.get("cells", [])
    signoffs = raw.get("signoffs", {})
    structure = raw.get("structure", [])
    target = raw.get("length_target")
    if (not isinstance(cells, list) or not all(isinstance(c, str) for c in cells)
            or not isinstance(signoffs, dict) or not isinstance(structure, list)
            or not (target is None or isinstance(target, (int, float)))):
        raise GWError("invalid-file", f"preset {name!r} has a field of the wrong type")
    return {"id": raw["id"], "name": name, "cells": cells, "signoffs": signoffs,
            "structure": structure, "length_target": target}


def dump(presets: list[Preset]) -> str:
    out = ["# Presets", ""]
    for p in presets:
        out.append(f"## {p['name']}")
        for key in _FIELDS:
            out.append(f"- {key}: {json.dumps(p[key], ensure_ascii=False)}")  # type: ignore[literal-required]
        out.append("")
    return "\n".join(out)
