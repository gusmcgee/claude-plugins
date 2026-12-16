"""Excerpts, control cutting and placeholders for the judge lineup (DESIGN.md "Lineup")."""
from __future__ import annotations

import difflib
import re
from typing import List, Optional, Sequence, Tuple

from ..textutil import word_count

Span = Tuple[int, int]

_PARA_BREAK = re.compile(r"\n[ \t]*\n")
_WORD = re.compile(r"\S+")
_SENTENCE_END = re.compile(r"[.!?][\"')\]]*(?=\s|$)")
# A D4 marker like [the date]: not a Markdown link, checkbox or footnote.
_PLACEHOLDER = re.compile(r"\[([^\[\]\n]{2,80})\](?!\()")


def paragraphs(text: str) -> List[Span]:
    spans: List[Span] = []
    pos = 0
    for m in _PARA_BREAK.finditer(text):
        if text[pos:m.start()].strip():
            spans.append(_trim(text, pos, m.start()))
        pos = m.end()
    if text[pos:].strip():
        spans.append(_trim(text, pos, len(text)))
    return spans


def _trim(text: str, start: int, end: int) -> Span:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _cut_words(text: str, start: int, end: int, limit: int) -> int:
    """Where to end a span holding more than `limit` words: the last sentence end within the
    limit when that keeps at least half of it, else the limit-th word."""
    words = list(_WORD.finditer(text, start, end))
    if len(words) <= limit:
        return end
    hard = words[max(limit, 1) - 1].end()
    floor = words[max(limit // 2, 1) - 1].end()
    best = None
    for m in _SENTENCE_END.finditer(text, start, hard):
        if m.end() >= floor:
            best = m.end()
    return best if best is not None else hard


def pick_excerpt(text: str, limit: int, prefer: Sequence[Span] = ()) -> Span:
    """A run of whole paragraphs of at most `limit` words, covering as much of `prefer` as it can
    (the earliest such run on a tie); the whole text when it fits."""
    if word_count(text) <= limit:
        return 0, len(text)
    paras = paragraphs(text)
    counts = [word_count(text[s:e]) for s, e in paras]
    best: Optional[Tuple[int, Span]] = None
    for i in range(len(paras)):
        total = 0
        end = paras[i][1]
        for j in range(i, len(paras)):
            if total + counts[j] > limit:
                if j == i:
                    end = _cut_words(text, paras[i][0], paras[i][1], limit)
                break
            total += counts[j]
            end = paras[j][1]
        window = (paras[i][0], end)
        score = sum(max(0, min(e, window[1]) - max(s, window[0])) for s, e in prefer)
        if best is None or score > best[0]:
            best = (score, window)
        if not prefer:
            break
    assert best is not None
    return best[1]


def cut_to_length(text: str, target: int) -> str:
    """About `target` words from the start of a control, on paragraph boundaries."""
    paras = paragraphs(text)
    if not paras:
        return text.strip()
    total = 0
    choice: Optional[Tuple[int, int]] = None
    for s, e in paras:
        total += word_count(text[s:e])
        if choice is None or abs(total - target) < choice[0]:
            choice = (abs(total - target), e)
    assert choice is not None
    first_words = word_count(text[paras[0][0]:paras[0][1]])
    if first_words > target * 1.5:
        return text[paras[0][0]:_cut_words(text, paras[0][0], paras[0][1], target)].strip()
    return text[paras[0][0]:choice[1]].strip()


def changed_spans(old: str, new: str) -> List[Span]:
    """Spans of `new` that differ from `old`, at word level."""
    old_words = [m.group() for m in _WORD.finditer(old)]
    new_tokens = list(_WORD.finditer(new))
    matcher = difflib.SequenceMatcher(None, old_words, [m.group() for m in new_tokens], autojunk=False)
    spans: List[Span] = []
    for tag, _, _, j1, j2 in matcher.get_opcodes():
        if tag == "equal" or not new_tokens:
            continue
        if j1 == j2:
            k = min(j1, len(new_tokens) - 1)
            spans.append((new_tokens[k].start(), new_tokens[k].end()))
        else:
            spans.append((new_tokens[j1].start(), new_tokens[j2 - 1].end()))
    return spans


def relocate(old: str, span: Span, new: str) -> Optional[Span]:
    """The same excerpt in a version whose changes all fall inside it, or None if they don't."""
    prefix, suffix = old[:span[0]], old[span[1]:]
    if len(prefix) + len(suffix) <= len(new) and new.startswith(prefix) and new.endswith(suffix):
        return len(prefix), len(new) - len(suffix)
    return None


def neutral_phrase(marker: str) -> str:
    m = marker.lower()
    if re.search(r"date|day|time|when|deadline|week|month|year", m):
        return "soon"
    if re.search(r"name|who|person|contact|manager|recipient", m):
        return "them"
    if re.search(r"number|amount|cost|price|count|total|figure|percent|%|\$|how many|how much", m):
        return "a few"
    if re.search(r"link|url|website|site", m):
        return "the link"
    if re.search(r"place|where|location|address|city|room", m):
        return "there"
    return "the details"


class Placeholders:
    """The judge's copy of a draft, with each D4 [placeholder] turned into a neutral generic phrase,
    and the record of each substitution so phrases from that copy map back to the shown text."""

    def __init__(self, original: str) -> None:
        self.original = original
        parts: List[str] = []
        self.subs: List[Tuple[int, int, int, int]] = []
        last = 0
        size = 0
        for m in _PLACEHOLDER.finditer(original):
            parts.append(original[last:m.start()])
            size += m.start() - last
            neutral = neutral_phrase(m.group(1))
            self.subs.append((size, size + len(neutral), m.start(), m.end()))
            parts.append(neutral)
            size += len(neutral)
            last = m.end()
        parts.append(original[last:])
        self.text = "".join(parts)

    def _to_original(self, pos: int, end: bool) -> int:
        delta = 0
        for js, je, os_, oe in self.subs:
            if pos < js or (end and pos == js):
                break
            if pos < je or (end and pos == je):
                return oe if end else os_
            delta = oe - je
        return pos + delta

    def restore(self, phrase: str) -> Optional[str]:
        """The shown text a phrase of the judge's copy came from, widened to whole placeholders;
        None when the phrase isn't found verbatim but might hold a substituted phrase."""
        at = self.text.find(phrase) if phrase else -1
        if at < 0:
            touched = any(self.text[js:je] in phrase for js, je, _, _ in self.subs)
            return None if touched else phrase
        return self.original[self._to_original(at, False):self._to_original(at + len(phrase), True)]


def replace_placeholders(text: str) -> str:
    """The judge's copy of a draft: each D4 [placeholder] becomes a neutral generic phrase."""
    return Placeholders(text).text
