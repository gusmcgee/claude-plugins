"""Structured input from the skill: JSON, or the small YAML subset SKILL.md asks for.

Claude Code's shell safety check asks before any command whose text has an opening brace followed by
a quote, even inside a quoted heredoc, so a JSON object on stdin prompts every time however the
skill's commands are pre-approved. Block-style YAML has no such brace, so the skill sends that.

The subset: block mappings and sequences by indentation (spaces only), `#` comment lines, scalars
double-quoted (JSON escapes), single-quoted or plain (null, true, false, numbers, else a string),
`|` and `|-` block scalars, and flow `[]`, `{}` and one-line lists of scalars like `[a, "b"]`.
"""
from __future__ import annotations

import json
import re
from typing import Any, List, Optional, Tuple

_INT = re.compile(r"-?(0|[1-9][0-9]*)$")
_FLOAT = re.compile(r"-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][-+]?[0-9]+)?$")


class StructuredError(ValueError):
    pass


def loads(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        if text.lstrip().startswith("{"):
            raise
    lines = _lines(text)
    if not lines:
        raise StructuredError("no data")
    value, i = _block(lines, 0, lines[0][0])
    if i != len(lines):
        raise StructuredError(f"line {lines[i][2]}: unexpected indentation")
    return value


# (indent, text, line number, is a comment); a blank line has indent -1. A `#` line is only a
# comment outside a `|` block, so it keeps its indent for the block reader to judge.
Line = Tuple[int, str, int, bool]


def _lines(text: str) -> List[Line]:
    out: List[Line] = []
    for n, raw in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        if "\t" in raw[:len(raw) - len(raw.lstrip())]:
            raise StructuredError(f"line {n}: indent with spaces, not tabs")
        body = raw.strip()
        if not body:
            out.append((-1, raw, n, False))
            continue
        out.append((len(raw) - len(raw.lstrip(" ")), raw.rstrip(), n, body.startswith("#")))
    while out and out[-1][0] < 0:
        out.pop()
    return out


def _skip(lines: List[Line], i: int) -> int:
    while i < len(lines) and (lines[i][0] < 0 or lines[i][3]):
        i += 1
    return i


def _block(lines: List[Line], i: int, indent: int) -> Tuple[Any, int]:
    i = _skip(lines, i)
    if i >= len(lines) or lines[i][0] < indent:
        return None, i
    content = lines[i][1].strip()
    if content == "-" or content.startswith("- "):
        return _sequence(lines, i, lines[i][0])
    if _split_key(content) is not None:
        return _mapping(lines, i, lines[i][0])
    if lines[i][0] != indent:
        raise StructuredError(f"line {lines[i][2]}: unexpected indentation")
    return _scalar(content, lines[i][2]), i + 1


def _sequence(lines: List[Line], i: int, indent: int) -> Tuple[List[Any], int]:
    out: List[Any] = []
    while True:
        i = _skip(lines, i)
        if i >= len(lines) or lines[i][0] != indent:
            break
        content = lines[i][1].strip()
        if not (content == "-" or content.startswith("- ")):
            break
        rest = content[1:].lstrip(" ")
        if not rest:
            value, i = _block(lines, i + 1, indent + 1)
            out.append(value)
            continue
        col = indent + len(content) - len(rest)
        if _split_key(rest) is not None:
            # The item's first key sits on the dash line; its siblings line up under it.
            lines[i] = (col, " " * col + rest, lines[i][2], False)
            value, i = _mapping(lines, i, col)
        else:
            value, i = _value(rest, lines, i, indent)
        out.append(value)
    return out, i


def _mapping(lines: List[Line], i: int, indent: int) -> Tuple[dict, int]:
    out: dict = {}
    while True:
        i = _skip(lines, i)
        if i >= len(lines) or lines[i][0] != indent:
            break
        content = lines[i][1].strip()
        split = _split_key(content)
        if split is None:
            if content == "-" or content.startswith("- "):
                break
            raise StructuredError(f"line {lines[i][2]}: expected `key: value`")
        key, rest = split
        if key in out:
            raise StructuredError(f"line {lines[i][2]}: key {key!r} appears twice")
        if rest:
            out[key], i = _value(rest, lines, i, indent)
            continue
        nxt = _skip(lines, i + 1)
        if nxt < len(lines) and lines[nxt][0] == indent and lines[nxt][1].strip().startswith("-"):
            out[key], i = _sequence(lines, nxt, indent)
        else:
            out[key], i = _block(lines, i + 1, indent + 1)
    return out, i


def _value(rest: str, lines: List[Line], i: int, indent: int) -> Tuple[Any, int]:
    if rest in ("|", "|-"):
        return _literal(lines, i + 1, indent, keep=rest == "|")
    return _scalar(rest, lines[i][2]), i + 1


def _literal(lines: List[Line], i: int, indent: int, keep: bool) -> Tuple[str, int]:
    body: List[Tuple[int, str]] = []
    while i < len(lines):
        ind, raw, _, _ = lines[i]
        if ind >= 0 and ind <= indent:
            break
        body.append((ind, raw))
        i += 1
    while body and body[-1][0] < 0:
        body.pop()
    depth = min((ind for ind, _ in body if ind >= 0), default=0)
    text = "\n".join(raw[depth:] if ind >= 0 else "" for ind, raw in body)
    return (text + "\n" if keep and text else text), i


def _split_key(content: str) -> Optional[Tuple[str, str]]:
    if content.startswith('"'):
        end = _quoted_end(content)
        if end is None or not content[end + 1:].startswith(":"):
            return None
        after = content[end + 2:]
        if after and not after.startswith(" "):
            return None
        return json.loads(content[:end + 1]), after.strip()
    m = re.match(r"([^\s:\"'\[\]{},#-][^:]*?):( |$)", content)
    if not m:
        return None
    return m.group(1).strip(), content[m.end():].strip()


def _quoted_end(s: str) -> Optional[int]:
    i = 1
    while i < len(s):
        if s[i] == "\\":
            i += 2
            continue
        if s[i] == '"':
            return i
        i += 1
    return None


def _scalar(s: str, n: int) -> Any:
    s = s.strip()
    if s.startswith('"'):
        end = _quoted_end(s)
        if end is None or s[end + 1:].strip():
            raise StructuredError(f"line {n}: unclosed or trailing text after a quoted string")
        try:
            return json.loads(s)
        except ValueError as e:
            raise StructuredError(f"line {n}: bad string escape ({e})") from None
    if s.startswith("'"):
        if not s.endswith("'") or len(s) < 2:
            raise StructuredError(f"line {n}: unclosed single-quoted string")
        return s[1:-1].replace("''", "'")
    if s == "[]":
        return []
    if s == "{}":
        return {}
    if s.startswith("[") and s.endswith("]"):
        return [_scalar(part, n) for part in _flow_items(s[1:-1], n)]
    if s.startswith("{"):
        raise StructuredError(f"line {n}: write mappings one key per line, not in braces")
    s = re.split(r"\s#", s, maxsplit=1)[0].rstrip()
    if s in ("null", "~"):
        return None
    if s == "true":
        return True
    if s == "false":
        return False
    if _INT.match(s):
        return int(s)
    if _FLOAT.match(s):
        return float(s)
    return s


def _flow_items(inner: str, n: int) -> List[str]:
    items: List[str] = []
    cur = ""
    quote = ""
    i = 0
    while i < len(inner):
        ch = inner[i]
        if quote:
            cur += ch
            if ch == "\\" and quote == '"' and i + 1 < len(inner):
                cur += inner[i + 1]
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
            cur += ch
        elif ch == ",":
            items.append(cur)
            cur = ""
        elif ch in "[]{}":
            raise StructuredError(f"line {n}: nested lists or mappings go on their own lines")
        else:
            cur += ch
        i += 1
    if quote:
        raise StructuredError(f"line {n}: unclosed quote in a list")
    if cur.strip():
        items.append(cur)
    return [it.strip() for it in items]
