"""A ready profile, made-up text and in-process state.py calls for the draft and learning tests."""
from __future__ import annotations

import contextlib
import io
import json
import os
import random
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional
from unittest import mock

from tests.support.harness import GWTestCase
from gooder import cli

VOCAB = (
    "maple river lantern copper orbit velvet harbor tundra quartz meadow signal pepper garnet willow "
    "cobalt ember falcon glacier hollow island jasper kettle lemon marble nectar oyster pebble quiver "
    "raven saffron timber umber violet walnut yonder zephyr anchor basil cedar dune fern grove heron "
    "ivory juniper kelp lilac moss nutmeg olive plum quince rust sage thistle"
).split()


def made_up(seed: int, n_words: int, per_line: int = 12) -> str:
    """Nonsense prose from a fixed word list, one line per per_line words."""
    rng = random.Random(seed)
    picked = [rng.choice(VOCAB) for _ in range(n_words)]
    lines = [" ".join(picked[i:i + per_line]) + "." for i in range(0, n_words, per_line)]
    return "\n".join(lines) + "\n"


class Clock:
    """Distinct, increasing timestamps, so pruning order doesn't hang on same-second ties."""

    def __init__(self) -> None:
        self.t = 0

    def __call__(self) -> str:
        self.t += 1
        return f"2026-01-01T{self.t // 3600:02d}:{self.t // 60 % 60:02d}:{self.t % 60:02d}Z"


class DraftsCase(GWTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.write("voice.md", "# Voice\n\n## Base voice\n", base=self.profile)
        self.write("presets.md", "# Presets\n\n## Work email\n- id: \"email\"\n- cells: [\"email\"]\n"
                   "- signoffs: {}\n- structure: []\n- length_target: 0.8\n", base=self.profile)
        self.clock = Clock()

    @contextlib.contextmanager
    def _env(self, extra: Optional[Dict[str, str]] = None) -> Iterator[None]:
        env = {"GOODER_SCRATCH": str(self.scratch), **(extra or {})}
        with mock.patch.dict(os.environ, env), mock.patch("gooder.pieces.now", self.clock), \
                mock.patch("gooder.learn.now", self.clock):
            yield

    def call(self, *argv: str, env: Optional[Dict[str, str]] = None) -> Any:
        """Run a state.py command in this process; returns the JSON payload or the printed text."""
        out = io.StringIO()
        with self._env(env), contextlib.redirect_stdout(out):
            cli.main([*argv, "--profile", str(self.profile)])
        text = out.getvalue()
        try:
            return json.loads(text)
        except ValueError:
            return text

    def new_piece(self, posture: str = "ghostwrite", key: str = "landlord", genre: str = "email",
                  input_text: Optional[str] = None, pasted: bool = True) -> str:
        args = ["piece", "new", "--posture", posture, "--genre", genre, "--register", "neutral",
                "--audience", "peer", "--context-key", key, "--primary-preset", "email",
                "--voice-source", "preset:email", "--d5-ids", "s-01,s-02"]
        if input_text is not None:
            args += ["--input", str(self.write(f"input-{self.clock.t}.md", input_text))]
            args += ["--pasted"] if pasted else []
        return self.call(*args)["piece"]

    def save(self, piece: str, text: str, parent: Optional[str] = None) -> Dict[str, Any]:
        src = self.write(f"draft-{piece}.md", text)
        self.call("working", "new", "--piece", piece, "--from-file", str(src))
        return self.call("version", "save", "--piece", piece, *(["--parent", parent] if parent else []))

    def index(self) -> Dict[str, Any]:
        return json.loads((self.profile / "drafts" / "index.json").read_text())

    def entry(self, version_id: str) -> Dict[str, Any]:
        for e in self.index()["entries"]:
            if e["version_id"] == version_id:
                return e
        raise AssertionError(f"{version_id} not in the index")

    def text_file(self, text: str, name: str = "pasted.md") -> str:
        return str(self.write(name, text))

    def pairs_file(self, pairs: List[Dict[str, str]]) -> str:
        return str(self.write("pairs.json", json.dumps(pairs)))
