"""Tests for run.py, each in a throwaway git repo.

Run from the repo root:
    python3 -m unittest discover -s plugins/skill-workshop/tests -t plugins/skill-workshop
"""
from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUN = Path(__file__).resolve().parent.parent / "skills" / "skill-workshop" / "scripts" / "run.py"


def git(*args: str, cwd: Path) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve() / "repo"
        self.root.mkdir()
        git("init", "-q", cwd=self.root)
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty",
            "-m", "init", cwd=self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_py(self, *args: str, cwd: Path | None = None,
               project: Path | None | bool = True) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env.pop("CLAUDE_PROJECT_DIR", None)
        if project is True:
            env["CLAUDE_PROJECT_DIR"] = str(self.root)
        elif isinstance(project, Path):
            env["CLAUDE_PROJECT_DIR"] = str(project)
        return subprocess.run([sys.executable, str(RUN), *args], cwd=cwd or self.root, env=env,
                              capture_output=True, text=True)

    def ok(self, *args: str) -> dict:
        r = self.run_py(*args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def write(self, rel: str, text: str) -> Path:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def init(self, mode: str = "fix", *extra: str) -> str:
        out = self.ok("init", "demo", "--task", "Do the thing", "--mode", mode, *extra)
        return out["id"]

    def run_json(self) -> dict:
        rid = (self.root / ".dev-runs" / "ACTIVE").read_text().strip()
        return json.loads((self.root / ".dev-runs" / rid / "run.json").read_text())

    def record(self, blocker: int = 0, major: int = 0, minor: int = 0, cold: int = 0) -> dict:
        return self.ok("record-pass", "--blocker", str(blocker), "--major", str(major),
                       "--minor", str(minor), "--cold-run-failures", str(cold))


class InitTests(Base):
    def test_init_creates_run_and_active(self) -> None:
        rid = self.init("new", "--budget", "4")
        self.assertEqual(rid, f"{datetime.date.today().isoformat()}-demo")
        self.assertEqual((self.root / ".dev-runs" / "ACTIVE").read_text().strip(), rid)
        run = self.run_json()
        self.assertEqual(run["mode"], "new")
        self.assertEqual(run["step"], "plan")
        self.assertEqual(run["budget_passes"], 4)
        self.assertEqual(run["task"], "Do the thing")
        self.assertIsNone(run["closed"])
        for key in ("gates", "passes", "decisions"):
            self.assertEqual(run[key], [])
        self.assertEqual(run["word_limits"], {})

    def test_first_step_per_mode(self) -> None:
        self.init("fix")
        self.assertEqual(self.run_json()["step"], "reproduce")

    def test_init_refuses_when_run_open(self) -> None:
        self.init()
        r = self.run_py("init", "other", "--task", "x", "--mode", "fix")
        self.assertEqual(r.returncode, 1)
        self.assertFalse(any(p.name.endswith("-other") for p in (self.root / ".dev-runs").iterdir()))

    def test_init_allowed_after_close(self) -> None:
        self.init()
        self.ok("close")
        self.ok("init", "other", "--task", "x", "--mode", "improve")
        self.assertEqual(self.run_json()["step"], "plan")

    def test_empty_active_means_none(self) -> None:
        (self.root / ".dev-runs").mkdir()
        (self.root / ".dev-runs" / "ACTIVE").write_text("\n")
        self.init()

    def test_bad_mode_is_usage_error(self) -> None:
        r = self.run_py("init", "demo", "--task", "x", "--mode", "nope")
        self.assertEqual(r.returncode, 2)

    def test_plugin_default_word_limits(self) -> None:
        self.write("plugins/p/skills/p/SKILL.md", "one two")
        self.write("plugins/p/skills/p/references/loop.md", "a")
        self.write("plugins/p/skills/p/references/briefs.md", "b")
        self.write("plugins/p/README.md", "not limited")
        self.init("improve", "--plugin", "plugins/p")
        self.assertEqual(self.run_json()["word_limits"], {
            "plugins/p/skills/p/SKILL.md": 1000,
            "plugins/p/skills/p/references/briefs.md": 800,
            "plugins/p/skills/p/references/loop.md": 800,
        })

    def test_plugin_limits_never_below_current_size(self) -> None:
        self.write("plugins/p/skills/p/SKILL.md", "w " * 1200)
        self.write("plugins/p/skills/p/references/big.md", "w " * 900)
        self.init("improve", "--plugin", "plugins/p")
        self.assertEqual(self.run_json()["word_limits"], {
            "plugins/p/skills/p/SKILL.md": 1200,
            "plugins/p/skills/p/references/big.md": 900,
        })


class RootTests(Base):
    def test_project_dir_wins_over_cwd(self) -> None:
        other = Path(self._tmp.name).resolve() / "elsewhere"
        other.mkdir()
        r = self.run_py("init", "demo", "--task", "x", "--mode", "fix", cwd=other)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.root / ".dev-runs" / "ACTIVE").exists())

    def test_git_toplevel_from_subdir(self) -> None:
        sub = self.root / "a" / "b"
        sub.mkdir(parents=True)
        r = self.run_py("init", "demo", "--task", "x", "--mode", "fix", cwd=sub, project=None)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.root / ".dev-runs" / "ACTIVE").exists())

    def test_linked_worktree_uses_main_checkout(self) -> None:
        wt = Path(self._tmp.name).resolve() / "wt"
        git("worktree", "add", "-q", str(wt), cwd=self.root)
        r = self.run_py("init", "demo", "--task", "x", "--mode", "fix", cwd=wt, project=None)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.root / ".dev-runs" / "ACTIVE").exists())
        self.assertFalse((wt / ".dev-runs").exists())

    def test_project_dir_in_linked_worktree_uses_main_checkout(self) -> None:
        wt = Path(self._tmp.name).resolve() / "wt"
        git("worktree", "add", "-q", str(wt), cwd=self.root)
        r = self.run_py("init", "demo", "--task", "x", "--mode", "fix", cwd=wt, project=wt)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.root / ".dev-runs" / "ACTIVE").exists())
        self.assertFalse((wt / ".dev-runs").exists())

    def test_record_pass_counts_the_worktree_being_edited(self) -> None:
        self.write("plugins/demo/skills/demo/SKILL.md", "short\n")
        git("add", "-A", cwd=self.root)
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "demo", cwd=self.root)
        self.init("fix", "--plugin", "plugins/demo")
        wt = Path(self._tmp.name).resolve() / "wt"
        git("worktree", "add", "-q", str(wt), cwd=self.root)
        (wt / "plugins/demo/skills/demo/SKILL.md").write_text("word " * 1500, encoding="utf-8")
        r = self.run_py("record-pass", "--blocker", "0", "--major", "0", "--minor", "0",
                        cwd=wt, project=wt)
        self.assertEqual(r.returncode, 0, r.stderr)
        row = json.loads(r.stdout)
        self.assertEqual(row["docs_words"], 1500)
        self.assertEqual(row["over_limit"], ["plugins/demo/skills/demo/SKILL.md"])

    def test_outside_git_without_project_dir_fails(self) -> None:
        bare = Path(self._tmp.name).resolve() / "plain"
        bare.mkdir()
        r = self.run_py("status", cwd=bare, project=None)
        self.assertEqual(r.returncode, 2)


class StatusTests(Base):
    def test_hook_with_no_run_prints_nothing(self) -> None:
        r = self.run_py("status", "--hook")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_status_without_run_fails(self) -> None:
        self.assertEqual(self.run_py("status").returncode, 1)

    def test_status_text_and_file(self) -> None:
        rid = self.init("new", "--budget", "5")
        self.ok("gate", "add", "tests", "Tests pass")
        self.ok("gate", "add", "docs", "Docs fit")
        self.ok("gate", "tests", "pass", "--evidence", "12 ok")
        self.ok("decide", "Ship it?", "--owner")
        self.record()
        r = self.run_py("status")
        self.assertEqual(r.returncode, 0)
        text = r.stdout
        self.assertTrue(text.startswith(f"An open skill-workshop run: {rid}"), text)
        for part in ("new", "plan", "1/5", "1/2", "first", "Ship it?",
                     "If the owner asks to continue it, read skill-workshop's SKILL.md, then "
                     "run.py next."):
            self.assertIn(part, text)
        self.assertNotIn("Resuming?", text)
        self.assertEqual((self.root / ".dev-runs" / rid / "STATUS.md").read_text(), text)

    def test_hook_wraps_status_as_additional_context(self) -> None:
        self.init()
        text = self.run_py("status").stdout
        r = self.run_py("status", "--hook")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), {"hookSpecificOutput": {
            "hookEventName": "SessionStart", "additionalContext": text}})

    def test_hook_after_close_prints_nothing(self) -> None:
        self.init()
        self.ok("close")
        r = self.run_py("status", "--hook")
        self.assertEqual((r.returncode, r.stdout), (0, ""))


class StepTests(Base):
    def test_next_and_advance_through_fix(self) -> None:
        self.init("fix")
        self.assertEqual(self.ok("next"), {"step": "reproduce", "read": "references/loop.md#reproduce"})
        seen = []
        while True:
            out = self.ok("advance")
            if out["step"] is None:
                break
            self.assertEqual(out["read"], f"references/loop.md#{out['step']}")
            seen.append(out["step"])
        self.assertEqual(seen, ["fix", "review", "report"])
        self.assertEqual(self.ok("next"), {"step": None})
        self.assertEqual(self.run_py("advance").returncode, 1)

    def test_goto_moves_to_a_step_of_the_mode(self) -> None:
        self.init("improve")
        for _ in range(5):
            self.ok("advance")
        self.assertEqual(self.ok("next")["step"], "stop")
        self.assertEqual(self.ok("goto", "review"), {"step": "review", "read": "references/loop.md#review"})
        self.assertEqual(self.ok("next")["step"], "review")
        self.assertEqual(self.run_py("goto", "reproduce").returncode, 2)

    def test_new_mode_steps(self) -> None:
        self.init("new")
        steps = ["plan"]
        while True:
            step = self.ok("advance")["step"]
            if step is None:
                break
            steps.append(step)
        self.assertEqual(steps, ["plan", "touchpoint-1", "spikes", "implement", "review", "test",
                                 "stop", "ship", "report"])

    def test_commands_need_open_run(self) -> None:
        self.assertEqual(self.run_py("next").returncode, 1)


class GateTests(Base):
    def test_add_and_set(self) -> None:
        self.init()
        self.ok("gate", "add", "g1", "Tests pass")
        self.ok("gate", "g1", "fail", "--evidence", "2 failures")
        self.ok("gate", "g1", "pass", "--evidence", "all green")
        self.assertEqual(self.run_json()["gates"],
                         [{"id": "g1", "text": "Tests pass", "status": "pass",
                           "evidence": "all green"}])

    def test_duplicate_and_unknown(self) -> None:
        self.init()
        self.ok("gate", "add", "g1", "x")
        self.assertEqual(self.run_py("gate", "add", "g1", "y").returncode, 2)
        self.assertEqual(self.run_py("gate", "nope", "pass", "--evidence", "e").returncode, 2)
        self.assertEqual(self.run_py("gate", "g1", "maybe", "--evidence", "e").returncode, 2)
        self.assertEqual(self.run_py("gate", "g1", "pass").returncode, 2)


class LimitAndDecideTests(Base):
    def test_limit(self) -> None:
        self.init()
        self.ok("limit", "plugins/p/README.md", "300")
        self.ok("limit", str(self.root / "plugins/p/x.md"), "50")
        self.assertEqual(self.run_json()["word_limits"],
                         {"plugins/p/README.md": 300, "plugins/p/x.md": 50})

    def test_decide_and_resolve(self) -> None:
        self.init()
        self.ok("decide", "Use JSON", "--provisional")
        out = self.ok("decide", "Drop v1?", "--owner")
        self.assertEqual(out["index"], 1)
        decisions = self.run_json()["decisions"]
        self.assertEqual([(d["text"], d["kind"], d["open"]) for d in decisions],
                         [("Use JSON", "provisional", False), ("Drop v1?", "owner", True)])
        self.ok("decide", "--resolve", "1")
        self.assertFalse(self.run_json()["decisions"][1]["open"])
        self.assertEqual(self.run_py("decide", "--resolve", "1").returncode, 1)
        self.assertEqual(self.run_py("decide", "--resolve", "0").returncode, 2)
        self.assertEqual(self.run_py("decide", "--resolve", "9").returncode, 2)

    def test_decide_needs_kind(self) -> None:
        self.init()
        self.assertEqual(self.run_py("decide", "x").returncode, 2)


class RecordPassTests(Base):
    def test_word_and_line_counts(self) -> None:
        self.write("plugins/p/skills/p/SKILL.md", "---\nname: p\n---\n# Title\n\nOne, two  three.\n")
        self.write("plugins/p/skills/p/references/a.md", "alpha\tbeta\n\ngamma")
        self.write("plugins/p/skills/p/scripts/x.py", "a = 1\nb = 2\n\nc = 3\n")
        self.write("plugins/p/tests/t.py", "pass\n")
        self.init("improve", "--plugin", "plugins/p")
        row = self.record()
        self.assertEqual(row["docs_words"], 9 + 3)
        self.assertEqual(row["script_lines"], 5)
        self.assertEqual(row["over_limit"], [])
        self.assertEqual(row["n"], 1)
        self.assertIsNone(row["eval_pass_rate"])

    def test_missing_limited_file_counts_zero(self) -> None:
        self.init()
        self.ok("limit", "nope.md", "10")
        row = self.record()
        self.assertEqual((row["docs_words"], row["script_lines"], row["over_limit"]), (0, 0, []))

    def test_row_fields(self) -> None:
        self.init()
        self.ok("gate", "add", "g", "x")
        self.ok("gate", "g", "pass", "--evidence", "e")
        row = self.ok("record-pass", "--blocker", "1", "--major", "2", "--minor", "3",
                      "--eval-pass-rate", "0.75", "--cold-run-failures", "4")
        self.assertEqual(row["findings"], {"blocker": 1, "major": 2, "minor": 3})
        self.assertEqual((row["gates_passing"], row["eval_pass_rate"], row["cold_run_failures"]),
                         (1, 0.75, 4))
        self.assertEqual(row["verdict"], "first")
        self.assertEqual(self.run_json()["passes"], [row])

    def test_over_limit_stalls(self) -> None:
        self.write("doc.md", "one two three four")
        self.init()
        self.ok("limit", "doc.md", "3")
        first = self.record(blocker=3)
        self.assertEqual((first["over_limit"], first["verdict"]), (["doc.md"], "stalled"))
        row = self.record(blocker=0)
        self.assertEqual((row["over_limit"], row["verdict"]), (["doc.md"], "stalled"))
        self.ok("limit", "doc.md", "4")
        self.assertEqual(self.record()["verdict"], "improved")

    def test_second_pass_without_history_is_improved(self) -> None:
        self.init()
        self.record(major=2)
        self.assertEqual(self.record(major=2)["verdict"], "improved")

    def test_stall_after_two_flat_passes(self) -> None:
        self.init()
        self.record(blocker=1, major=1)
        self.record(blocker=1, major=1)
        self.assertEqual(self.record(blocker=1, major=1)["verdict"], "stalled")

    def test_circling_back_is_stalled(self) -> None:
        self.init()
        self.record(major=2)
        self.record(major=3)
        self.assertEqual(self.record(major=2)["verdict"], "stalled")

    def test_each_improvement_kind(self) -> None:
        for kind in ("gates", "findings", "cold"):
            with self.subTest(kind=kind):
                self.tearDown()
                self.setUp()
                self.init()
                self.ok("gate", "add", "g", "x")
                self.record(major=2, cold=2)
                self.record(major=2, cold=2)
                if kind == "gates":
                    self.ok("gate", "g", "pass", "--evidence", "e")
                    row = self.record(major=2, cold=2)
                elif kind == "findings":
                    row = self.record(major=1, cold=2)
                else:
                    row = self.record(major=2, cold=1)
                self.assertEqual(row["verdict"], "improved")

    def test_minor_only_is_not_improvement(self) -> None:
        self.init()
        self.record(minor=5)
        self.record(minor=3)
        self.assertEqual(self.record(minor=1)["verdict"], "stalled")


class CloseAndReportTests(Base):
    def test_close_clears_active(self) -> None:
        rid = self.init()
        out = self.ok("close", "--abandon")
        self.assertEqual(out["id"], rid)
        self.assertFalse((self.root / ".dev-runs" / "ACTIVE").read_text().strip())
        run = json.loads((self.root / ".dev-runs" / rid / "run.json").read_text())
        self.assertIsNotNone(run["closed"])
        self.assertTrue(run["abandoned"])
        self.assertEqual(self.run_py("close").returncode, 1)

    def test_report_order(self) -> None:
        rid = self.init()
        self.ok("decide", "old provisional", "--provisional")
        self.ok("decide", "owner question", "--owner")
        self.ok("decide", "new provisional", "--provisional")
        self.ok("gate", "add", "g1", "Tests pass")
        self.ok("gate", "g1", "pass", "--evidence", "ran 12 tests")
        self.record(major=1)
        out = self.ok("report")
        path = self.root / ".dev-runs" / rid / "REPORT.md"
        self.assertEqual(Path(out["path"]), path)
        text = path.read_text()
        marks = ["owner question", "new provisional", "old provisional", "ran 12 tests", "| 1 |"]
        positions = [text.index(m) for m in marks]
        self.assertEqual(positions, sorted(positions), text)

    def test_report_after_close_uses_latest_run(self) -> None:
        rid = self.init()
        self.ok("close")
        out = self.ok("report")
        self.assertEqual(Path(out["path"]), self.root / ".dev-runs" / rid / "REPORT.md")


class HooksTests(unittest.TestCase):
    def test_hooks_json(self) -> None:
        hooks = json.loads((RUN.parents[3] / "hooks" / "hooks.json").read_text())
        entry = hooks["hooks"]["SessionStart"][0]
        self.assertEqual(entry["matcher"], "startup|resume|clear|compact")
        self.assertEqual(entry["hooks"], [{
            "type": "command", "command": "python3",
            "args": ["${CLAUDE_PLUGIN_ROOT}/skills/skill-workshop/scripts/run.py", "status",
                     "--hook"]}])


if __name__ == "__main__":
    unittest.main()
