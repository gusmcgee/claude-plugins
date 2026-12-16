"""The charset gate (DESIGN.md "Charset gate"): where banned characters sit and who wrote them."""
from __future__ import annotations

import bisect
import re
from collections.abc import Iterable, Sequence
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple

from .formats import Charset
from .textutil import normalize

_TERMINAL = re.compile(r"[.!?\u2026]+[)\]\"'\u201d\u2019]*(?=\s)")
_WORD_BEFORE = re.compile(r"(\w+(?:\.\w+)*)$")
_ABBREVIATIONS = frozenset({"e.g", "i.e", "mr", "mrs", "ms", "dr", "st", "vs", "jr", "sr", "prof", "cf", "approx"})
_BLANK_LINE = re.compile(r"\n[ \t]*\n")
_MARKER_LINE = re.compile(r"\n(?=[ \t]*(?:[-*+][ \t]|\d+[.)][ \t]|#|>))")
_SHORT_LINE_WORDS = 4


def sentence_starts(text: str) -> List[int]:
    """Offsets where sentences start. Short lines (greetings, sign-offs, headings) stand alone."""
    ends: List[int] = []
    for m in _TERMINAL.finditer(text):
        before = _WORD_BEFORE.search(text, max(0, m.start() - 64), m.start())
        if m.group() == "." and before:
            word = before.group(1)
            if word.lower() in _ABBREVIATIONS or (len(word) == 1 and word.isalpha() and word.isupper()):
                continue
        ends.append(m.end())
    ends.extend(m.end() for m in _BLANK_LINE.finditer(text))
    ends.extend(m.end() for m in _MARKER_LINE.finditer(text))
    pos = 0
    for line in text.split("\n")[:-1]:
        pos += len(line) + 1
        if line.strip() and len(line.split()) <= _SHORT_LINE_WORDS:
            ends.append(pos)
    starts = {_skip_space(text, 0)}
    starts.update(_skip_space(text, e) for e in ends)
    return sorted(s for s in starts if s < len(text)) or [0]


def _skip_space(text: str, i: int) -> int:
    while i < len(text) and text[i].isspace():
        i += 1
    return i


def sentence_index(starts: Sequence[int], offset: int) -> int:
    """1-based index of the sentence holding offset."""
    return max(1, bisect.bisect_right(starts, offset))


def _norm_ws(s: str) -> str:
    return " ".join(s.split())


class _Sources:
    def __init__(self, sources: Iterable[str]) -> None:
        self.texts: List[str] = []
        for s in sources:
            s = normalize(s)
            self.texts.append(_norm_ws(s))
            self.texts.append(_norm_ws(re.sub(r"(?m)^[ \t]*(?:>[ \t]?)+", "", s)))

    def has(self, span: str) -> bool:
        n = _norm_ws(span)
        return bool(n) and any(n in t for t in self.texts)


_FENCED = re.compile(r"(?ms)^[ \t]*(```|~~~)[^\n]*\n(.*?)^[ \t]*\1[ \t]*$")
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_BLOCKQUOTE = re.compile(r"(?m)^[ \t]*>+[ \t]?(.*)$")
_NOT_BLANK_LINE = r"(?:[^{close}\n]|\n(?![ \t]*\n))"
_QUOTE_PAIRS = [
    re.compile('"(' + _NOT_BLANK_LINE.format(close='"') + '*?)"'),
    re.compile("\u201c(" + _NOT_BLANK_LINE.format(close="\u201c\u201d") + "*?)\u201d"),
    # Single quotes double as apostrophes, so a pair needs non-word characters outside it.
    re.compile("(?<!\\w)\u2018(" + _NOT_BLANK_LINE.format(close="\u2018") + "*?)\u2019(?!\\w)"),
    re.compile("(?<!\\w)'(" + _NOT_BLANK_LINE.format(close="'") + "*?)'(?!\\w)"),
]


def _quoted_candidates(text: str) -> List[Tuple[int, int, int, int]]:
    """(inner start, inner end, outer start, outer end) of every quoted span or code span."""
    out: List[Tuple[int, int, int, int]] = []
    for m in _FENCED.finditer(text):
        out.append((m.start(2), m.end(2), m.start(), m.end()))
    for rx in (_INLINE_CODE, _BLOCKQUOTE, *_QUOTE_PAIRS):
        for m in rx.finditer(text):
            out.append((m.start(1), m.end(1), m.start(), m.end()))
    return out


def _exempt_mask(text: str, sources: _Sources) -> bytearray:
    mask = bytearray(len(text))
    for inner_s, inner_e, outer_s, outer_e in _quoted_candidates(text):
        inner = text[inner_s:inner_e]
        if not re.search(r"\w", inner) or not sources.has(inner):
            continue
        s, e = (outer_s, outer_e) if sources.has(text[outer_s:outer_e]) else (inner_s, inner_e)
        mask[s:e] = b"\x01" * (e - s)
    return mask


_TOKEN = re.compile(r"\w+|\s+|[^\w\s]")


def _chunks(text: str) -> List[Tuple[int, int]]:
    starts = sentence_starts(text)
    bounds = [0, *starts[1:], len(text)]
    return [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]


# Above this many element pairs, popular elements stop anchoring the diff (difflib's autojunk), so
# a long repetitive text can't make the comparison quadratic.
_EXACT_PAIRS = 4_000_000


def _matching(a: Sequence[str], b: Sequence[str]) -> List[Tuple[int, int, int]]:
    """(i, j, size) runs where a[i:i+size] == b[j:j+size], in order."""
    pre = 0
    while pre < len(a) and pre < len(b) and a[pre] == b[pre]:
        pre += 1
    suf = 0
    while suf < len(a) - pre and suf < len(b) - pre and a[len(a) - 1 - suf] == b[len(b) - 1 - suf]:
        suf += 1
    mid_a, mid_b = a[pre:len(a) - suf], b[pre:len(b) - suf]
    runs: List[Tuple[int, int, int]] = [(0, 0, pre)] if pre else []
    if mid_a and mid_b:
        sm = SequenceMatcher(None, mid_a, mid_b, autojunk=len(mid_a) * len(mid_b) > _EXACT_PAIRS)
        gi = gj = 0
        for blk in sm.get_matching_blocks():
            # Popular elements left out as junk still match when the gap around them is identical.
            if blk.a - gi == blk.b - gj and blk.a > gi and mid_a[gi:blk.a] == mid_b[gj:blk.b]:
                runs.append((pre + gi, pre + gj, blk.a - gi))
            if blk.size:
                runs.append((pre + blk.a, pre + blk.b, blk.size))
            gi, gj = blk.a + blk.size, blk.b + blk.size
    if suf:
        runs.append((len(a) - suf, len(b) - suf, suf))
    return runs


def _person_mask(original: str, text: str) -> bytearray:
    """Characters of text that a diff maps onto the same character in original.

    Diffs by sentence first and by token only between matched sentences, which keeps it fast on
    long pieces where most sentences are untouched.
    """
    mask = bytearray(len(text))
    a_chunks, b_chunks = _chunks(original), _chunks(text)
    a_strs = [original[s:e] for s, e in a_chunks]
    b_strs = [text[s:e] for s, e in b_chunks]
    gi = gj = 0
    for i, j, size in [*_matching(a_strs, b_strs), (len(a_strs), len(b_strs), 0)]:
        if i > gi and j > gj:
            a_s, a_e = a_chunks[gi][0], a_chunks[i - 1][1]
            b_s, b_e = b_chunks[gj][0], b_chunks[j - 1][1]
            _mark_tokens(original[a_s:a_e], text[b_s:b_e], b_s, mask)
        if size:
            b_s, b_e = b_chunks[j][0], b_chunks[j + size - 1][1]
            mask[b_s:b_e] = b"\x01" * (b_e - b_s)
        gi, gj = i + size, j + size
    return mask


def _mark_tokens(a: str, b: str, offset: int, mask: bytearray) -> None:
    a_tok = [m.group() for m in _TOKEN.finditer(a)]
    b_spans = [m.span() for m in _TOKEN.finditer(b)]
    b_tok = [b[s:e] for s, e in b_spans]
    for _, j, size in _matching(a_tok, b_tok):
        s, e = b_spans[j][0], b_spans[j + size - 1][1]
        mask[offset + s:offset + e] = b"\x01" * (e - s)


def _occurrences(text: str, needle: str) -> Iterable[int]:
    if not needle:
        return
    i = text.find(needle)
    while i != -1:
        yield i
        i = text.find(needle, i + len(needle))


def check(text: str, rules: Charset, original: Optional[str] = None,
          quoted_sources: Sequence[str] = ()) -> Dict[str, Any]:
    """The charset_guard.py result for text (docs/contracts.md "Guard scripts")."""
    text = normalize(text)
    exempt = (_exempt_mask(text, _Sources(quoted_sources))
              if rules["exempt_quoted"] and quoted_sources else bytearray(len(text)))
    person = _person_mask(normalize(original), text) if original is not None else bytearray(len(text))
    starts = sentence_starts(text)
    line_starts = [0] + [m.end() for m in re.finditer("\n", text)]

    found: List[Tuple[int, str]] = []
    for char in dict.fromkeys(rules["banned"]):
        found.extend((i, char) for i in _occurrences(text, char) if not exempt[i])
    found.sort()
    banned: List[Dict[str, Any]] = []
    for i, char in found:
        line = bisect.bisect_right(line_starts, i)
        banned.append({
            "char": char,
            "codepoint": " ".join(f"U+{ord(c):04X}" for c in char),
            "line": line,
            "col": i - line_starts[line - 1] + 1,
            "sentence": sentence_index(starts, i),
            "person_authored": all(person[i:i + len(char)]),
        })
    banned_set = set(rules["banned"])
    warned = sum(1 for char in dict.fromkeys(rules["warned"]) if char not in banned_set
                 for i in _occurrences(text, char) if not exempt[i])
    return {"pass": all(b["person_authored"] for b in banned), "banned": banned, "warned": warned}
