"""Masks emails, URLs, phone numbers and names across a lineup with consistent placeholders."""
from __future__ import annotations

import re
from typing import Dict, List, Sequence, Tuple

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL = re.compile(r"(?:https?://|www\.)[^\s<>\"']+")
_PHONE = re.compile(r"(?<![\w+])(?:\+?\d{1,3}[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]?\d{3}[ .-]?\d{4}(?!\w)")

_CAP = r"[A-Z][a-z]+(?:[-'][A-Z][a-z]+)?"
_GREETING = re.compile(
    r"^[ \t]*(?:Hi|Hello|Hey|Dear|Morning|Good morning|Good afternoon|Good evening|Thanks|Thank you)"
    r"[ \t,]+(?:(?:Mr|Ms|Mrs|Dr|Prof)\.?[ \t]+)?(" + _CAP + r"(?:[ \t]+" + _CAP + r")?)[ \t]*(?=[,!:.\n]|$)",
    re.MULTILINE)
_HONORIFIC = re.compile(r"\b(?:Mr|Ms|Mrs|Dr|Prof)\.?[ \t]+(" + _CAP + r"(?:[ \t]+" + _CAP + r")?)")
_FULL_NAME = re.compile(r"(?<=[a-z,;:] )(" + _CAP + r" " + _CAP + r")\b")
_CLOSING = re.compile(r"[A-Za-z][A-Za-z ']{1,30},[ \t]*$")
_SIGNATURE = re.compile(r"^[-~ \t]*([A-Z][a-z]*\.?(?:[ \t]+[A-Z][a-z]*\.?){0,2})[ \t]*$")

# Capitalized words that open greetings or sit mid-sentence without being anyone's name.
_NOT_NAMES = frozenset("""
all everyone everybody team folks there guys friends you both again so much
i im monday tuesday wednesday thursday friday saturday sunday january february march april may june
july august september october november december english spanish french german american british
god internet
""".split())


class Masker:
    def __init__(self) -> None:
        self._by_value: Dict[str, str] = {}
        self._counts: Dict[str, int] = {}

    def _placeholder(self, kind: str, value: str) -> str:
        if value not in self._by_value:
            self._counts[kind] = self._counts.get(kind, 0) + 1
            self._by_value[value] = f"[{kind} {self._counts[kind]}]"
        return self._by_value[value]

    def mask_all(self, texts: Sequence[str]) -> List[str]:
        out = list(texts)
        for kind, pattern in (("email", _EMAIL), ("link", _URL), ("phone", _PHONE)):
            out = [pattern.sub(lambda m, k=kind: self._sub(k, m.group()), t) for t in out]
        names = sorted({n for t in out for n in find_names(t)}, key=lambda n: (-len(n), n))
        for name in names:
            rx = re.compile(r"(?<![\w\[])" + re.escape(name) + r"(?![\w\]])")
            out = [rx.sub(lambda m: self._placeholder("name", m.group()), t) for t in out]
        return out

    def _sub(self, kind: str, value: str) -> str:
        trail = ""
        if kind == "link":
            while value and value[-1] in ".,;:!?)]}":
                trail = value[-1] + trail
                value = value[:-1]
        return self._placeholder(kind, value) + trail

    def unmask(self, text: str) -> str:
        for value, placeholder in sorted(self._by_value.items(), key=lambda kv: len(kv[1]), reverse=True):
            text = text.replace(placeholder, value)
        return text

    @property
    def mapping(self) -> List[Tuple[str, str]]:
        return [(p, v) for v, p in self._by_value.items()]


def _is_name(candidate: str) -> bool:
    words = candidate.replace(".", "").split()
    return bool(words) and not any(w.lower() in _NOT_NAMES for w in words)


def find_names(text: str) -> List[str]:
    found: List[str] = []
    for rx in (_GREETING, _HONORIFIC, _FULL_NAME):
        found += [m.group(1) for m in rx.finditer(text) if _is_name(m.group(1))]
    lines = [ln for ln in text.rstrip().split("\n")]
    if len(lines) >= 2 and _CLOSING.search(lines[-2].strip()):
        m = _SIGNATURE.match(lines[-1])
        if m and _is_name(m.group(1)):
            found.append(m.group(1).rstrip("."))
    return [n for n in found if len(n) >= 2]
