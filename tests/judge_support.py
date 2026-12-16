"""Shared setup for the judge.sh tests: a profile with samples, a negative and a passing self-test."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest import mock

from tests.support.harness import FAKE_CLAUDE, GWTestCase

from gooder import frontmatter
from gooder.judge import judging, runner

BUILTIN_PLUGINS = [{"name": n, "path": "builtin", "source": f"{n}@builtin"} for n in (
    "cc-plugin-agents-md", "cc-plugin-telemetry", "cc-plugin-privacy", "cc-plugin-plugin-authoring",
    "cc-plugin-verbs")]
AGENTS = ["claude", "Explore", "general-purpose", "Plan", "web-fetch"]
_WORDS = ("garden rain bus lunch fence ladder paint window kettle bike shelf porch coffee map note "
          "box rope lamp chair yard cart path dog bag bread clock door").split()

# Parallel judge calls each bump the fake's script counter; holding a lock for the whole fake
# process keeps every call on its own scripted response.
LOCKED_WRAPPER = """import fcntl, runpy, sys
lock = open({lock!r}, "w")
fcntl.flock(lock, fcntl.LOCK_EX)
sys.argv = [{fake!r}] + sys.argv[1:]
runpy.run_path({fake!r}, run_name="__main__")
"""


def words(n: int, seed: int = 0, tag: str = "") -> str:
    """n made-up words in short sentences; `tag` starts the text so tests can spot it in prompts."""
    out: List[str] = [tag] if tag else []
    i = seed
    while len(out) < n:
        sentence = [_WORDS[(i * 7 + k * 3) % len(_WORDS)] for k in range(6)]
        out += sentence[: n - len(out)]
        i += 1
    text = ""
    for k, w in enumerate(out):
        text += w if k == 0 else (". " + w.capitalize() if k % 6 == 0 else " " + w)
    return text + "."


def scores(draft: int, human: int, negative: int, fixes: Optional[List[Dict[str, str]]] = None,
           order: str = "DHN") -> Dict[str, Any]:
    by_role = {"D": draft, "H": human, "N": negative}
    return {"samples": [{"sample": "ABC"[i], "p_ai": by_role[r], "fixes": (fixes or []) if r == "D" else []}
                        for i, r in enumerate(order)]}


class JudgeCase(GWTestCase):
    def setUp(self) -> None:
        super().setUp()
        wrapper = self.root / "bin" / "claude-locked"
        wrapper.write_text(f"#!/bin/sh\nexec {sys.executable} {self.root / 'bin' / 'locked.py'} \"$@\"\n")
        wrapper.chmod(0o755)
        (self.root / "bin" / "locked.py").write_text(
            LOCKED_WRAPPER.format(lock=str(self.root / "fake.lock"), fake=str(FAKE_CLAUDE)))
        self.env["GOODER_CLAUDE"] = str(wrapper)
        runner._preflight_cache.clear()
        self.profile.mkdir(parents=True)

    # profile ---------------------------------------------------------------------------------

    def sample(self, sample_id: str, body: str, **meta: Any) -> None:
        tags: Dict[str, Any] = {"id": sample_id, "date": None, "provenance": "original", "source": "plain text",
                                "converts": False, "register": "neutral", "audience": "peer",
                                "length": "short", "genre": "email", "why": "a test sample"}
        tags.update(meta)
        self.write(f"samples/{sample_id}.md", frontmatter.dump(tags, body + "\n"), base=self.profile)

    def presets(self) -> None:
        self.write("presets.md", "# Presets\n\n## Email\n- id: \"email\"\n- cells: [\"email\"]\n- signoffs: {}\n"
                   "- structure: []\n- length_target: null\n", base=self.profile)

    def negative(self, body: str, source: str = "s-neg") -> None:
        meta: Dict[str, Any] = {"id": "shared", "provenance": "generated", "source_sample": source,
                                "model": "claude-opus-5-5", "cli_version": "2.1.345", "built_at": "2026-12-15T00:00:00Z"}
        self.write("negatives/shared.md", frontmatter.dump(meta, body + "\n"), base=self.profile)

    def judge_json(self, **over: Any) -> None:
        state: Dict[str, Any] = {"cli_version": "2.1.345", "result": "pass", "inconclusive_runs": 0,
                                 "tested_at": "2026-12-15T00:00:00Z", "disallowed_tools": [],
                                 "disabled_plugins": ["gooder-writing@gooder-writing"],
                                 "agents_md_config_hash": None, "rewrite_model": None, "error": None,
                                 "isolated_agents": AGENTS}
        state.update(over)
        self.write("judge.json", json.dumps(state), base=self.profile)

    def read_judge_json(self) -> Dict[str, Any]:
        return json.loads((self.profile / "judge.json").read_text())

    def standard_profile(self) -> None:
        self.presets()
        self.sample("s-short", words(40, 1, "SHORTHUMAN"))
        self.sample("s-mid", words(120, 2, "MIDHUMAN"))
        self.sample("s-d5", words(118, 3, "D5SAMPLE"))
        self.sample("s-neg", words(119, 4, "NEGSOURCE"))
        self.sample("s-assist", words(120, 5, "ASSISTED"), provenance="assisted")
        self.sample("s-kept", words(120, 6, "KEPTREFINE"), refine_only=True)
        self.sample("s-post", words(121, 7, "POSTHUMAN"), genre="post")
        self.negative(words(150, 8, "NEGCONTROL"))
        self.judge_json()

    def piece(self, texts: List[str], tier: str = "standard", posture: str = "ghostwrite",
              piece_id: str = "p-1", d5_ids: Optional[List[str]] = None, refine_input: Optional[str] = None,
              voice_source: Optional[Dict[str, str]] = None) -> str:
        versions = []
        for n, text in enumerate(texts, start=1):
            vid = f"{piece_id}-v{n}"
            versions.append({"id": vid, "n": n, "parent": f"{piece_id}-v{n - 1}" if n > 1 else None,
                             "hash": "x", "created": "2026-12-15T00:00:00Z"})
            self.write(f"drafts/{piece_id}/v{n}.md", text, base=self.profile)
            self.write(f"drafts/{piece_id}/.private/v{n}.md", text, base=self.profile)
        if refine_input is not None:
            self.write(f"drafts/{piece_id}/input.md", refine_input, base=self.profile)
        state = {
            "id": piece_id, "created": "2026-12-15T00:00:00Z", "posture": posture, "genre": "email",
            "register": "neutral", "audience": "peer", "context_key": "test", "primary_preset": "email",
            "voice_source": voice_source or {"kind": "preset", "id": "email"}, "low_confidence": False,
            "named_file": None, "tier": tier, "d5_ids": d5_ids if d5_ids is not None else ["s-d5"],
            "versions": versions, "lineup": None,
            "judge": {"calls": 0, "replacements": 0, "rounds": [], "best": None, "revision_calls": 0},
            "audit": {"audits": 0, "reaudits": 0, "claims": []}, "range_log": [], "offers": {},
        }
        self.write(f"drafts/{piece_id}/state.json", json.dumps(state), base=self.profile)
        return piece_id

    def add_version(self, piece_id: str, text: str) -> str:
        state = self.piece_state(piece_id)
        n = len(state["versions"]) + 1
        vid = f"{piece_id}-v{n}"
        state["versions"].append({"id": vid, "n": n, "parent": state["versions"][-1]["id"], "hash": "x",
                                  "created": "2026-12-15T00:00:00Z"})
        self.write(f"drafts/{piece_id}/.private/v{n}.md", text, base=self.profile)
        self.write(f"drafts/{piece_id}/state.json", json.dumps(state), base=self.profile)
        return vid

    def piece_state(self, piece_id: str = "p-1") -> Dict[str, Any]:
        return json.loads((self.profile / "drafts" / piece_id / "state.json").read_text())

    # running ---------------------------------------------------------------------------------

    def in_env(self, **extra: str) -> Any:
        return mock.patch.dict(os.environ, {**self.env, **extra}, clear=True)

    def judge(self, version: str, revision: bool = False, order: str = "DHN", **env: str) -> Dict[str, Any]:
        piece_id = version.rsplit("-v", 1)[0]
        with self.in_env(**env), mock.patch.object(judging, "draw_order", return_value=order):
            return judging.run_judge(self.profile, piece_id, version, revision)

    def model_calls(self) -> List[Dict[str, Any]]:
        return [c for c in self.fake_calls() if "-p" in c["argv"]]

    @staticmethod
    def flag(call: Dict[str, Any], name: str) -> Optional[str]:
        argv = call["argv"]
        for i, a in enumerate(argv):
            if a == name and i + 1 < len(argv):
                return argv[i + 1]
            if a.startswith(name + "="):
                return a.split("=", 1)[1]
        return None

    def settings_of(self, call: Dict[str, Any]) -> Dict[str, Any]:
        return json.loads(self.flag(call, "--settings") or "{}")


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]
