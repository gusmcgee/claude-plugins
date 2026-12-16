from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone

_WORD = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")


def normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def text_hash(text: str) -> str:
    """Ignores trailing whitespace, which editors add on save without the person changing anything."""
    return hashlib.sha256(normalize(text).rstrip().encode("utf-8")).hexdigest()


def words(text: str) -> list[str]:
    return _WORD.findall(text)


def word_count(text: str) -> int:
    return len(words(text))


def length_bucket(text: str) -> str:
    n = word_count(text)
    return "short" if n < 150 else "medium" if n <= 600 else "long"


def trigrams(text: str) -> set[tuple[str, str, str]]:
    w = [x.lower() for x in words(text)]
    return {(w[i], w[i + 1], w[i + 2]) for i in range(len(w) - 2)}


def fingerprint(text: str) -> list[str]:
    """Sorted 8-hex-digit hashes of each lowercased word 3-gram: what a pruned version keeps."""
    return sorted({hashlib.sha256(" ".join(g).encode("utf-8")).hexdigest()[:8] for g in trigrams(text)})


def overlap(a: set[str], b: set[str]) -> float:
    """Share of the smaller set found in the other, as the learn match threshold measures it."""
    if not a or not b:
        return 0.0
    small, big = (a, b) if len(a) <= len(b) else (b, a)
    return len(small & big) / len(small)


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
