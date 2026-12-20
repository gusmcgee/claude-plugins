"""Cuts: the whole lines of a sample or a final that the person didn't write (DESIGN.md "Setup", step 4).

A model decides which lines aren't the person's; only this module takes them out. A cut is a 1-based,
inclusive line range with a reason. Nothing is added or altered: the kept text is the original's
lines minus the cut ones, byte for byte.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, NamedTuple, Tuple

from .textutil import word_count

REASONS = ("quoted", "forwarded", "header", "signature", "prompt", "template", "other")
HOLD_SHARE = 0.4
MIN_KEPT_WORDS = 3
CUT_KEYS = frozenset({"from", "to", "reason"})
_ARG = re.compile(r"^(\d+)(?:-(\d+))?:([a-z]+)$")
# Lines no one types as their own writing: quote prefixes, mail clients' reply and forward
# separators, the signature delimiter and phone footers. Reported for the tagger to resolve, never cut.
# `>>>` is a Python prompt; an Outlook Sent: line always carries a clock time.
_MARKER = re.compile(r"^((?!>>>)>|-{2,} ?(Original|Forwarded) Message ?-{2,}|Begin forwarded message:|_{10,}$|-- $|"
                     r"Sent: .*\d{1,2}:\d\d|Sent from my |On .*\d.* wrote:$)", re.IGNORECASE)


class Cut(NamedTuple):
    start: int
    end: int
    reason: str


class Applied(NamedTuple):
    text: str
    removed: Dict[str, Dict[str, int]]
    words_before: int
    words_after: int
    marks: List[int]

    @property
    def share(self) -> float:
        """The share of the file's words the cuts take out."""
        return 1 - self.words_after / self.words_before if self.words_before else 0.0

    def held(self, confirmed: bool) -> bool:
        return bool(self.removed) and self.share > HOLD_SHARE and not confirmed

    def report(self) -> Dict[str, Any]:
        return {"removed": self.removed, "words_before": self.words_before, "words_after": self.words_after}


class CutError(ValueError):
    pass


def split_lines(text: str) -> List[str]:
    """Lines with their own newline, split on \\n alone (str.splitlines also splits on form feeds and
    other separators, which would shift every number after one), so the lines join back to text."""
    parts = text.split("\n")
    lines = [p + "\n" for p in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def number_lines(text: str) -> str:
    lines = split_lines(text)
    width = len(str(len(lines)))
    out: List[str] = []
    for n, line in enumerate(lines, start=1):
        content = line.rstrip("\n")
        out.append(f"{n:>{width}}|" + (" " + content if content else "") + line[len(content):])
    return "".join(out)


def parse_arg(value: str) -> Dict[str, Any]:
    """A command-line cut, `A-B:reason` or `A:reason`, as the entry parse() reads."""
    m = _ARG.match(value)
    if not m:
        raise CutError(f"cut {value!r} must look like 12-30:quoted")
    start = int(m.group(1))
    return {"from": start, "to": int(m.group(2)) if m.group(2) else start, "reason": m.group(3)}


def parse(raw: Any, line_count: int) -> Tuple[List[Cut], List[str]]:
    """Validated cuts in line order, and every problem found (cuts are only used when there are none)."""
    if raw is None:
        return [], []
    if not isinstance(raw, list):
        return [], ["cut must be a list of line ranges"]
    cuts: List[Cut] = []
    problems: List[str] = []
    for i, entry in enumerate(raw, start=1):
        where = f"cut {i}"
        if not isinstance(entry, dict):
            problems.append(f"{where} must have from, to and reason")
            continue
        unknown = sorted(set(entry) - CUT_KEYS)
        if unknown:
            problems.append(f"{where}: unknown key {', '.join(unknown)}")
        start, end, reason = entry.get("from"), entry.get("to"), entry.get("reason")
        if reason not in REASONS:
            problems.append(f"{where}: reason must be one of {', '.join(REASONS)}")
        if type(start) is not int or type(end) is not int:
            problems.append(f"{where}: from and to must be line numbers")
            continue
        if not 1 <= start <= end <= line_count:
            problems.append(f"{where}: lines {start}-{end} aren't within lines 1-{line_count} in order")
            continue
        cuts.append(Cut(start, end, str(reason)))
    cuts.sort()
    for a, b in zip(cuts, cuts[1:]):
        if b.start <= a.end:
            problems.append(f"cuts {a.start}-{a.end} and {b.start}-{b.end} overlap")
    return cuts, problems


def _blank(line: str) -> bool:
    return not line.strip()


def keep_paragraph_break(lines: List[str], cuts: List[Cut]) -> List[Cut]:
    """The cuts, minus one blank line wherever a run of cut lines would join two paragraphs.

    A cut takes in the blank lines around it, so one between two kept paragraphs takes both blank
    lines and the paragraphs would touch. Such a run gives back its first line; cuts at the start or
    end of the file keep their blank lines on both sides.
    """
    adjusted = list(cuts)
    i = 0
    while i < len(adjusted):
        j = i
        while j + 1 < len(adjusted) and adjusted[j + 1].start == adjusted[j].end + 1:
            j += 1
        first, last = adjusted[i].start, adjusted[j].end
        inside = first > 1 and last < len(lines)
        if (inside and _blank(lines[first - 1]) and _blank(lines[last - 1])
                and not _blank(lines[first - 2]) and not _blank(lines[last])):
            head = adjusted[i]
            if head.start == head.end:
                del adjusted[i]
                j -= 1
            else:
                adjusted[i] = Cut(head.start + 1, head.end, head.reason)
        i = j + 1
    return adjusted


def apply(text: str, cuts: List[Cut]) -> Applied:
    """The text with the cut lines left out. Raises CutError when too little would be left."""
    lines = split_lines(text)
    cuts = keep_paragraph_break(lines, cuts)
    reason_of: Dict[int, str] = {}
    for cut in cuts:
        for n in range(cut.start, cut.end + 1):
            reason_of[n] = cut.reason
    kept = "".join(line for n, line in enumerate(lines, start=1) if n not in reason_of)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    by_offsets = text
    for cut in reversed(cuts):
        by_offsets = by_offsets[:starts[cut.start - 1]] + by_offsets[starts[cut.end]:]
    assert kept == by_offsets, "kept text must be the original lines minus the cut ones"

    removed: Dict[str, Dict[str, int]] = {}
    for reason in REASONS:
        gone = [line for n, line in enumerate(lines, start=1) if reason_of.get(n) == reason]
        if gone:
            # Words only: the person is never told line counts (setup.md step 4), and one here gets repeated to them.
            removed[reason] = {"words": word_count("".join(gone))}
    words_after = word_count(kept)
    if cuts and words_after < MIN_KEPT_WORDS:
        raise CutError(f"the cuts would leave {words_after} words; leave the file out instead")
    return Applied(kept, removed, word_count(text), words_after, marks(text, cuts))


def marks(text: str, cuts: List[Cut]) -> List[int]:
    """Numbers of the kept lines that carry a marker of someone else's text."""
    cut_lines = {n for c in cuts for n in range(c.start, c.end + 1)}
    return [n for n, line in enumerate(split_lines(text), start=1)
            if n not in cut_lines and _MARKER.match(line.rstrip("\n"))]
