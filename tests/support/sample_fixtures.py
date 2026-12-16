"""Made-up writing and sample files for the setup, samples and presets tests."""
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any, Dict, List, Optional

from tests.support import harness  # noqa: F401
from gooder import frontmatter

WORDS = ("garden fence rain tuesday parcel kettle bicycle lantern meadow ticket orchard harbor pencil window "
         "blanket ladder violin pepper canyon marble saddle teacup puzzle anchor walnut ribbon cobalt thimble "
         "glacier sparrow").split()


def prose(n_words: int, seed: int) -> str:
    """Nonsense sentences of exactly n_words words, different for each seed."""
    rng = random.Random(seed)
    out: List[str] = []
    sentence: List[str] = []
    for i in range(n_words):
        sentence.append(rng.choice(WORDS) + (str(seed) if i == 0 else ""))
        if len(sentence) >= rng.randint(6, 14) or i == n_words - 1:
            out.append(" ".join(sentence).capitalize() + ".")
            sentence = []
    paragraphs = [" ".join(out[i:i + 4]) for i in range(0, len(out), 4)]
    return "\n\n".join(paragraphs) + "\n"


def write_sample(profile: Path, sid: str, genre: str, register: str = "neutral", audience: str = "peer",
                 provenance: str = "original", source: str = "Gmail", signoff: Optional[str] = None,
                 words: int = 80, seed: int = 0, **extra: Any) -> Path:
    meta: Dict[str, frontmatter.Scalar] = {
        "id": sid, "date": None, "provenance": provenance, "source": source, "converts": False,
        "register": register, "audience": audience, "length": "short", "genre": genre, "why": "shows a habit"}
    body = prose(words, seed or sum(ord(c) * (i + 1) for i, c in enumerate(sid)))
    if signoff:
        body += "\n" + signoff + "\n"
        meta["signoff"] = signoff
    meta.update(extra)
    path = profile / "samples" / f"{sid}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(frontmatter.dump(meta, body), encoding="utf-8")
    return path


def tags(name: str, **over: Any) -> Dict[str, Any]:
    entry: Dict[str, Any] = {"name": name, "provenance": "original", "source": "plain text", "converts": False,
                             "register": "neutral", "audience": "peer", "genre": "email", "why": "how they open"}
    entry.update(over)
    return entry


def write_json(path: Path, data: Any) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path
