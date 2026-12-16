"""The strict front matter subset in docs/contracts.md: flat `key: value`, JSON scalars or bare words."""
from __future__ import annotations

import json
import re
from typing import Union

from .errors import GWError

Scalar = Union[str, int, float, bool, None]

_KEY = re.compile(r"^[a-z_][a-z0-9_]*$")
_BARE = re.compile(r"^[A-Za-z0-9_.-]+$")
_RESERVED = {"true", "false", "null"}


def parse(text: str, where: str = "file") -> tuple[dict[str, Scalar], str]:
    if not text.startswith("---\n"):
        raise GWError("invalid-file", f"{where} has no front matter")
    end = text.find("\n---\n", 3)
    if end == -1:
        if text.endswith("\n---"):
            end = len(text) - 4
        else:
            raise GWError("invalid-file", f"{where} front matter isn't closed")
    head = text[4:end]
    body = text[end + 5:]
    meta: dict[str, Scalar] = {}
    for n, line in enumerate(head.split("\n"), start=2):
        if not line.strip():
            continue
        key, sep, raw = line.partition(":")
        key = key.strip()
        raw = raw.strip()
        if not sep or not _KEY.match(key):
            raise GWError("invalid-file", f"{where} line {n}: expected 'key: value'")
        if key in meta:
            raise GWError("invalid-file", f"{where} line {n}: duplicate key {key!r}")
        meta[key] = _value(raw, f"{where} line {n}")
    return meta, body


def _value(raw: str, where: str) -> Scalar:
    if raw and (raw[0] in '"-0123456789' or raw in _RESERVED):
        try:
            value = json.loads(raw)
        except ValueError:
            value = None if not _BARE.match(raw) else raw
            if value is None:
                raise GWError("invalid-file", f"{where}: bad value {raw!r}") from None
            return value
        if isinstance(value, (list, dict)):
            raise GWError("invalid-file", f"{where}: lists and objects aren't allowed")
        return value
    if _BARE.match(raw):
        return raw
    raise GWError("invalid-file", f"{where}: bad value {raw!r} (quote strings with spaces)")


def dump(meta: dict[str, Scalar], body: str) -> str:
    lines = ["---"]
    for key, value in meta.items():
        if not _KEY.match(key):
            raise ValueError(f"bad key {key!r}")
        if isinstance(value, str) and _BARE.match(value) and value not in _RESERVED and not _numeric(value):
            lines.append(f"{key}: {value}")
        else:
            lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
    lines.append("---")
    return "\n".join(lines) + "\n" + body


def _numeric(s: str) -> bool:
    try:
        float(s)
    except ValueError:
        return False
    return True
