"""Temp profile, project and fake claude for script tests. See docs/contracts.md "Tests"."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO / "skills" / "gooder-writing" / "scripts"
FAKE_CLAUDE = Path(__file__).resolve().parent / "fake_claude.py"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


class Result:
    def __init__(self, proc: "subprocess.CompletedProcess[bytes]") -> None:
        self.code = proc.returncode
        self.stdout = proc.stdout.decode("utf-8", "replace")
        self.stderr = proc.stderr.decode("utf-8", "replace")

    @property
    def json(self) -> Dict[str, Any]:
        lines = self.stdout.strip().splitlines()
        if len(lines) != 1:
            raise AssertionError(f"expected one line of JSON, got {len(lines)}:\n{self.stdout}\n{self.stderr}")
        return json.loads(lines[0])


class GWTestCase(unittest.TestCase):
    """Each test gets its own home, profile path, project folder, scratch folder and fake claude."""

    def setUp(self) -> None:
        # In-process tests read os.environ, and an override left set in the developer's shell
        # would point them at a real profile.
        if "EVAL_GOODER_PROFILE" in os.environ:
            saved = os.environ.pop("EVAL_GOODER_PROFILE")
            self.addCleanup(os.environ.__setitem__, "EVAL_GOODER_PROFILE", saved)
        self.root = Path(tempfile.mkdtemp(prefix="gw-test-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.home = self.root / "home"
        self.home.mkdir()
        self.profile = self.home / ".claude" / "gooder-writing"
        self.project = self.root / "project"
        self.project.mkdir()
        self.scratch = self.root / "scratch"
        self.scratch.mkdir()
        self.fake_log = self.root / "fake-claude.log"
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        wrapper = bin_dir / "claude"
        wrapper.write_text(f"#!/bin/sh\nexec {sys.executable} {FAKE_CLAUDE} \"$@\"\n")
        wrapper.chmod(0o755)
        self.env: Dict[str, str] = {
            "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
            "HOME": str(self.home),
            "CLAUDE_CONFIG_DIR": str(self.home / ".claude"),
            "GOODER_CLAUDE": str(wrapper),
            "GOODER_SCRATCH": str(self.scratch),
            "TMPDIR": str(self.scratch),
            "FAKE_CLAUDE_LOG": str(self.fake_log),
            "LANG": "en_US.UTF-8",
        }

    def run_script(self, name: str, *args: str, stdin: Union[str, bytes, None] = None,
                   env: Optional[Dict[str, str]] = None) -> Result:
        """Run a script from scripts/ the way SKILL.md does: python3 <script> ... --profile <dir>.

        `stdin` (text as UTF-8, or exact bytes) is what a quoted heredoc would feed a `-` argument.
        """
        path = SCRIPTS / name
        cmd: List[str] = [str(path), *args] if name.endswith(".sh") else [sys.executable, str(path), *args]
        full_env = {**self.env, **(env or {})}
        # Never inherit the runner's stdin: a script or the fake claude reading it can hang or get stray input.
        data = stdin.encode("utf-8") if isinstance(stdin, str) else (stdin or b"")
        proc = subprocess.run(cmd, input=data, capture_output=True, cwd=self.project, env=full_env)
        return Result(proc)

    def state(self, *args: str, **kw: Any) -> Result:
        return self.run_script("state.py", *args, "--profile", str(self.profile), **kw)

    def script_responses(self, items: List[Any]) -> Path:
        """Have the fake claude return these responses for successive -p calls."""
        path = self.root / f"fake-script-{len(list(self.root.glob('fake-script-*')))}.json"
        path.write_text(json.dumps(items))
        self.env["FAKE_CLAUDE_SCRIPT"] = str(path)
        return path

    def fake_calls(self) -> List[Dict[str, Any]]:
        if not self.fake_log.exists():
            return []
        return [json.loads(line) for line in self.fake_log.read_text().splitlines()]

    def write(self, rel: str, text: str, base: Optional[Path] = None) -> Path:
        path = (base or self.project) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def assert_ok(self, result: Result) -> Dict[str, Any]:
        data = result.json
        self.assertTrue(data.get("ok"), f"expected ok, got {data}\nstderr: {result.stderr}")
        self.assertEqual(result.code, 0)
        return data

    def assert_error(self, result: Result, code: str) -> Dict[str, Any]:
        data = result.json
        self.assertFalse(data.get("ok"), f"expected error {code}, got {data}")
        self.assertEqual(data["error"]["code"], code)
        self.assertEqual(result.code, 1)
        return data
