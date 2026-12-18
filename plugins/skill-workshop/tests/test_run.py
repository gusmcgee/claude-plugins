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
        (self.root / ".git" / "info" / "exclude").write_text(".dev-runs/\n")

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

    def record(self, *extra: str) -> dict:
        return self.ok("record-pass", *extra)

    def commit(self) -> str:
        git("add", "-A", cwd=self.root)
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty",
            "-m", "c", cwd=self.root)
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.root, check=True,
                              capture_output=True, text=True).stdout.strip()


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

    def test_plugin_folder_may_not_exist_yet(self) -> None:
        self.init("new", "--plugin", "plugins/later")
        run = self.run_json()
        self.assertEqual((run["plugin"], run["word_limits"]), ("plugins/later", {}))
        self.write("plugins/later/skills/later/SKILL.md", "w " * 1100)
        self.write("plugins/later/skills/later/references/r.md", "w " * 10)
        row = self.record()
        self.assertEqual(self.run_json()["word_limits"], {
            "plugins/later/skills/later/SKILL.md": 1000,
            "plugins/later/skills/later/references/r.md": 800,
        })
        self.assertEqual(row["docs_words"], 1110)
        self.assertEqual(row["over_limit"], ["plugins/later/skills/later/SKILL.md"])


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
        r = self.run_py("record-pass", cwd=wt, project=wt)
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
        self.ok("gate", "add", "lint", "Lint is clean", "--cmd", "exit 1")
        self.run_py("gate", "run", "lint")
        self.ok("decide", "Ship it?", "--owner")
        self.write("references/doc.md", "one two")
        self.ok("limit", "references/doc.md", "100")
        self.commit()
        self.record()
        self.write("references/doc.md", "one two three")
        self.record()
        r = self.run_py("status")
        self.assertEqual(r.returncode, 0)
        text = r.stdout
        self.assertTrue(text.startswith(f"An open skill-workshop run: {rid}"), text)
        for part in ("new", "plan", "2/5", "1/3", "failing: lint", "improved", "net words +1",
                     "files changed 1",
                     "flags: no_gate_progress, words_grew_no_gate", "Ship it?",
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
                           "evidence": "all green", "cmd": None}])

    def test_duplicate_and_unknown(self) -> None:
        self.init()
        self.ok("gate", "add", "g1", "x")
        self.assertEqual(self.run_py("gate", "add", "g1", "y").returncode, 2)
        self.assertEqual(self.run_py("gate", "nope", "pass", "--evidence", "e").returncode, 2)
        self.assertEqual(self.run_py("gate", "g1", "maybe", "--evidence", "e").returncode, 2)
        self.assertEqual(self.run_py("gate", "g1", "pass").returncode, 2)

    def test_run_records_exit_code_and_output_tail(self) -> None:
        self.init()
        self.ok("gate", "add", "t", "Tests pass", "--cmd",
                "for i in $(seq 1 30); do echo line$i; done; echo oops >&2; exit 3")
        r = self.run_py("gate", "run", "t")
        self.assertEqual(r.returncode, 1, r.stderr)
        gate = json.loads(r.stdout)["gates"][0]
        self.assertEqual((gate["status"], gate["exit"]), ("fail", 3))
        lines = gate["evidence"].splitlines()
        self.assertEqual(len(lines), 20)
        self.assertEqual((lines[0], lines[-1]), ("line12", "oops"))
        self.assertEqual(self.run_json()["gates"][0], gate)

    def test_run_passes_on_exit_zero(self) -> None:
        self.init()
        self.ok("gate", "add", "t", "Tests pass", "--cmd", "echo 5 ok")
        gate = self.ok("gate", "run")["gates"][0]
        self.assertEqual((gate["status"], gate["exit"], gate["evidence"]), ("pass", 0, "5 ok"))

    def test_run_all_skips_manual_gates(self) -> None:
        self.init()
        self.ok("gate", "add", "a", "x", "--cmd", "true")
        self.ok("gate", "add", "owner", "Owner checks it")
        self.ok("gate", "add", "b", "y", "--cmd", "false")
        r = self.run_py("gate", "run")
        self.assertEqual(r.returncode, 1)
        self.assertEqual([(g["id"], g["status"]) for g in json.loads(r.stdout)["gates"]],
                         [("a", "pass"), ("b", "fail")])
        self.assertEqual(self.run_json()["gates"][1]["status"], "open")

    def test_run_needs_a_command_gate(self) -> None:
        self.init()
        self.ok("gate", "add", "owner", "Owner checks it")
        self.assertEqual(self.run_py("gate", "run", "owner").returncode, 2)
        self.assertEqual(self.run_py("gate", "run", "nope").returncode, 2)

    def test_command_gate_is_not_set_by_hand(self) -> None:
        self.init()
        self.ok("gate", "add", "t", "x", "--cmd", "false")
        self.assertEqual(self.run_py("gate", "t", "pass", "--evidence", "trust me").returncode, 2)
        self.assertEqual(self.run_json()["gates"][0]["status"], "open")

    def test_run_uses_the_checkout_being_edited(self) -> None:
        self.init()
        self.ok("gate", "add", "m", "Marker exists", "--cmd", "test -f marker")
        wt = Path(self._tmp.name).resolve() / "wt"
        git("worktree", "add", "-q", str(wt), cwd=self.root)
        (wt / "marker").write_text("")
        r = self.run_py("gate", "run", "m", cwd=wt, project=wt)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.run_py("gate", "run", "m").returncode, 1)

    def test_verify_reruns_command_gates(self) -> None:
        self.init()
        self.write("flag", "")
        self.ok("gate", "add", "a", "x", "--cmd", "test -f flag")
        self.ok("gate", "add", "b", "y", "--cmd", "true")
        self.ok("gate", "add", "owner", "Owner checks it")
        self.assertEqual(self.ok("verify"),
                         {"passing": ["a", "b"], "failing": [], "manual": {"owner": "open"}})
        (self.root / "flag").unlink()
        r = self.run_py("verify")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(json.loads(r.stdout)["failing"], ["a"])
        self.assertEqual(self.run_json()["gates"][0]["status"], "fail")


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

    def test_resolve_logs_the_answer(self) -> None:
        self.init()
        self.ok("decide", "Budget?", "--owner")
        out = self.ok("decide", "--resolve", "0", "Five passes")
        self.assertEqual((out["open"], out["answer"]), (False, "Five passes"))
        self.assertEqual(len(self.run_json()["decisions"]), 1)
        self.assertIn("Five passes", (self.root / self.ok("report")["path"]).read_text())

    def test_decide_needs_kind(self) -> None:
        self.init()
        self.assertEqual(self.run_py("decide", "x").returncode, 2)


class BudgetAndParkTests(Base):
    def test_budget(self) -> None:
        self.init()
        self.assertEqual(self.ok("budget", "9"), {"budget_passes": 9})
        self.assertEqual(self.run_json()["budget_passes"], 9)
        self.assertEqual(self.run_py("budget", "0").returncode, 2)

    def test_park_then_init_another_then_resume(self) -> None:
        first = self.init()
        self.assertEqual(self.ok("park"), {"id": first, "parked": True})
        self.assertFalse((self.root / ".dev-runs" / "ACTIVE").read_text().strip())
        self.assertEqual(self.run_py("status", "--hook").stdout, "")
        second = self.ok("init", "other", "--task", "x", "--mode", "fix")["id"]
        self.assertEqual(self.run_py("resume", first).returncode, 1)
        self.ok("park")
        self.assertEqual(self.ok("resume", first), {"id": first, "parked": False})
        self.assertEqual(self.run_json()["id"], first)
        self.assertTrue(json.loads(
            (self.root / ".dev-runs" / second / "run.json").read_text())["parked"])

    def test_resume_a_run_parked_by_hand(self) -> None:
        rid = self.init()
        (self.root / ".dev-runs" / "ACTIVE").write_text("")
        self.ok("resume", rid)
        self.assertEqual(self.ok("next")["step"], "reproduce")

    def test_resume_refuses_closed_or_unknown(self) -> None:
        rid = self.init()
        self.ok("close")
        self.assertEqual(self.run_py("resume", rid).returncode, 1)
        self.assertEqual(self.run_py("resume", "2020-01-01-nope").returncode, 2)


class RecordPassTests(Base):
    def test_word_and_line_counts(self) -> None:
        self.write("plugins/p/skills/p/SKILL.md", "---\nname: p\n---\n# Title\n\nOne, two  three.\n")
        self.write("plugins/p/skills/p/references/a.md", "alpha\tbeta\n\ngamma")
        self.write("plugins/p/skills/p/scripts/x.py", "a = 1\nb = 2\n\nc = 3\n")
        self.write("plugins/p/tests/t.py", "pass\n")
        self.init("improve", "--plugin", "plugins/p")
        row = self.record()
        self.assertEqual(row["words"], {"plugins/p/skills/p/SKILL.md": 9,
                                        "plugins/p/skills/p/references/a.md": 3})
        self.assertEqual(row["docs_words"], 9 + 3)
        self.assertEqual(row["script_lines"], 5)
        self.assertEqual(row["over_limit"], [])
        self.assertEqual(row["n"], 1)
        self.assertIsNone(row["eval_pass_rate"])
        self.assertIsNone(row["words_delta"])
        self.assertIsNone(row["files_changed"])

    def test_missing_limited_file_counts_zero(self) -> None:
        self.init()
        self.ok("limit", "nope.md", "10")
        row = self.record()
        self.assertEqual((row["docs_words"], row["script_lines"], row["over_limit"]), (0, 0, []))
        self.assertEqual(self.run_json()["word_limits"], {"nope.md": 10})

    def test_row_fields(self) -> None:
        self.init()
        self.ok("gate", "add", "g", "x")
        self.ok("gate", "g", "pass", "--evidence", "e")
        head = self.commit()
        row = self.ok("record-pass", "--blocker", "1", "--major", "2", "--minor", "3",
                      "--eval-pass-rate", "0.75", "--cold-run-failures", "4")
        self.assertEqual(row["findings"], {"blocker": 1, "major": 2, "minor": 3})
        self.assertEqual((row["passing"], row["eval_pass_rate"], row["cold_run_failures"]),
                         (["g"], 0.75, 4))
        self.assertEqual(row["commit"], head)
        self.assertEqual(row["verdict"], "first")
        self.assertEqual(self.run_json()["passes"], [row])

    def test_findings_default_to_zero(self) -> None:
        self.init()
        self.assertEqual(self.record()["findings"], {"blocker": 0, "major": 0, "minor": 0})

    def test_words_delta_and_files_changed(self) -> None:
        self.write("doc.md", "one two three")
        self.write("other.txt", "x")
        self.init()
        self.ok("limit", "doc.md", "100")
        self.commit()
        self.record()
        self.write("doc.md", "one")
        self.write("other.txt", "y")
        self.commit()
        self.write("new.txt", "z")
        git("add", "new.txt", cwd=self.root)
        row = self.record()
        self.assertEqual(row["words_delta"], -2)
        self.assertEqual(row["files_changed"], ["doc.md", "new.txt", "other.txt"])

    def eval_file(self, name: str, cost: float) -> str:
        runs = [{"turns": 4, "costUsd": cost, "durationSeconds": 30},
                {"turns": 6, "costUsd": cost * 3, "durationSeconds": 50}]
        doc = {"aggregates": {"overallPassRate": 0.8},
               "cases": [{"arms": {"with": runs[:1], "without": [{"turns": 99}]}},
                         {"arms": {"with": runs[1:]}}]}
        return str(self.write(name, json.dumps(doc)))

    def test_eval_json(self) -> None:
        self.init()
        row = self.record("--eval-json", self.eval_file("eval.json", 0.5))
        self.assertEqual((row["eval_pass_rate"], row["eval_turns"], row["eval_cost_usd"],
                          row["eval_seconds"]), (0.8, 5.0, 1.0, 40.0))
        row = self.record("--eval-json", self.eval_file("dearer.json", 1.0))
        self.assertIn("cost_up", row["flags"])
        self.assertNotIn("eval_rate_down", row["flags"])
        path = self.write("eval.json", json.dumps({"aggregates": {"overallPassRate": 0.8}}))
        self.assertIsNone(self.record("--eval-json", str(path))["eval_cost_usd"])
        self.write("bad.json", json.dumps({"cases": []}))
        self.assertEqual(self.run_py("record-pass", "--eval-json", "bad.json").returncode, 2)
        self.assertEqual(self.run_py("record-pass", "--eval-json", "missing.json").returncode, 2)
        r = self.run_py("record-pass", "--eval-json", str(path), "--eval-pass-rate", "0.5")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(len(self.run_json()["passes"]), 3)


class VerdictTests(Base):
    def setUp(self) -> None:
        super().setUp()
        self.write("references/doc.md", "w " * 10)
        self.write("a.txt", "0")
        self.write("b.txt", "0")
        self.init()
        self.ok("limit", "references/doc.md", "100")
        self.ok("gate", "add", "g1", "x")
        self.ok("gate", "add", "g2", "y")
        self.commit()
        row = self.record()
        self.assertEqual((row["verdict"], row["flags"]), ("first", []))

    def edit_pass(self, words: int, *files: str, extra: tuple[str, ...] = ()) -> dict:
        self.write("references/doc.md", "w " * words)
        for f in files:
            self.write(f, str(len(self.run_json()["passes"])))
        self.commit()
        return self.record(*extra)

    def test_second_pass_is_improved_but_flagged(self) -> None:
        row = self.edit_pass(20, "a.txt")
        self.assertEqual(row["verdict"], "improved")
        self.assertEqual(row["flags"], ["no_gate_progress", "words_grew_no_gate"])

    def test_same_files_churning_is_a_flag(self) -> None:
        self.ok("gate", "g1", "pass", "--evidence", "e")
        self.edit_pass(10, "a.txt")
        self.ok("gate", "g2", "pass", "--evidence", "e")
        row = self.edit_pass(10, "a.txt")
        self.assertEqual((row["verdict"], row["flags"]), ("improved", ["same_files_churned"]))

    def test_two_passes_without_progress_stall(self) -> None:
        self.assertEqual(self.edit_pass(9, "a.txt")["verdict"], "improved")
        row = self.edit_pass(9, "b.txt")
        self.assertEqual((row["verdict"], row["flags"]), ("stalled", ["no_gate_progress"]))

    def test_a_newly_passing_gate_is_progress(self) -> None:
        self.assertEqual(self.edit_pass(11, "a.txt")["verdict"], "improved")
        self.ok("gate", "g1", "pass", "--evidence", "e")
        self.assertEqual(self.edit_pass(12, "a.txt")["verdict"], "improved")
        self.assertEqual(self.edit_pass(13, "a.txt")["verdict"], "improved")
        self.assertEqual(self.edit_pass(14, "a.txt")["verdict"], "stalled")

    def test_an_eval_gain_is_progress(self) -> None:
        self.edit_pass(10, "a.txt", extra=("--eval-pass-rate", "0.5"))
        row = self.edit_pass(10, "b.txt", extra=("--eval-pass-rate", "0.75"))
        self.assertEqual(row["verdict"], "improved")
        row = self.edit_pass(10, "a.txt", extra=("--eval-pass-rate", "0.5"))
        self.assertEqual(row["verdict"], "improved")
        self.assertIn("eval_rate_down", row["flags"])
        self.assertEqual(self.edit_pass(10, "b.txt")["verdict"], "stalled")

    def test_findings_no_longer_decide(self) -> None:
        self.edit_pass(10, "a.txt")
        self.assertEqual(self.edit_pass(10, "b.txt", extra=("--blocker", "0"))["verdict"],
                         "stalled")

    def test_over_limit_is_a_flag_not_a_stall(self) -> None:
        self.ok("limit", "references/doc.md", "10")
        self.write("references/doc.md", "w " * 11)
        row = self.record()
        self.assertEqual(row["over_limit"], ["references/doc.md"])
        self.assertNotEqual(row["verdict"], "stalled")
        self.assertIn("over_limit", row["flags"])


class RatchetTests(Base):
    def test_limits_fall_with_the_file_but_not_below_default(self) -> None:
        self.write("plugins/p/skills/p/SKILL.md", "w " * 1500)
        self.write("plugins/p/skills/p/references/r.md", "w " * 900)
        self.write("README.md", "w " * 50)
        self.init("improve", "--plugin", "plugins/p")
        self.ok("limit", "README.md", "300")
        self.ok("limit", "gone.md", "40")
        self.write("plugins/p/skills/p/SKILL.md", "w " * 1200)
        self.write("plugins/p/skills/p/references/r.md", "w " * 500)
        self.record()
        self.assertEqual(self.run_json()["word_limits"], {
            "plugins/p/skills/p/SKILL.md": 1200,
            "plugins/p/skills/p/references/r.md": 800,
            "README.md": 50,
            "gone.md": 40,
        })
        self.write("plugins/p/skills/p/SKILL.md", "w " * 1300)
        row = self.record()
        self.assertEqual(row["over_limit"], ["plugins/p/skills/p/SKILL.md"])
        self.assertEqual(self.run_json()["word_limits"]["plugins/p/skills/p/SKILL.md"], 1200)

    def test_never_raises_a_limit(self) -> None:
        self.write("plugins/p/skills/p/SKILL.md", "w " * 10)
        self.init("improve", "--plugin", "plugins/p")
        self.ok("limit", "plugins/p/skills/p/SKILL.md", "400")
        self.record()
        self.assertEqual(self.run_json()["word_limits"]["plugins/p/skills/p/SKILL.md"], 400)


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

    def test_close_refuses_while_a_command_gate_is_not_passing(self) -> None:
        self.init()
        self.ok("gate", "add", "owner", "Owner checks it")
        self.ok("gate", "add", "t", "Tests pass", "--cmd", "test -f ok")
        r = self.run_py("close")
        self.assertEqual(r.returncode, 1)
        self.assertIn("t", r.stderr)
        self.run_py("gate", "run")
        self.assertEqual(self.run_py("close").returncode, 1)
        self.write("ok", "")
        self.ok("verify")
        self.ok("close")

    def test_abandon_closes_with_failing_gates(self) -> None:
        self.init()
        self.ok("gate", "add", "t", "Tests pass", "--cmd", "false")
        self.run_py("gate", "run")
        self.assertTrue(self.ok("close", "--abandon")["abandoned"])

    def test_report_order(self) -> None:
        rid = self.init()
        self.ok("decide", "old provisional", "--provisional")
        self.ok("decide", "owner question", "--owner")
        self.ok("decide", "new provisional", "--provisional")
        self.ok("gate", "add", "g1", "Tests pass")
        self.ok("gate", "g1", "pass", "--evidence", "ran 12 tests")
        self.record()
        out = self.ok("report")
        path = self.root / ".dev-runs" / rid / "REPORT.md"
        self.assertEqual(Path(out["path"]), path)
        text = path.read_text()
        marks = ["owner question", "new provisional", "old provisional", "ran 12 tests", "| 1 |"]
        positions = [text.index(m) for m in marks]
        self.assertEqual(positions, sorted(positions), text)

    def test_report_shows_commands_and_measures(self) -> None:
        self.write("doc.md", "one two")
        self.init()
        self.ok("limit", "doc.md", "100")
        self.ok("gate", "add", "t", "Tests pass", "--cmd", "echo all 7 ok")
        self.ok("verify")
        head = self.commit()
        self.record()
        self.write("doc.md", "one two three four")
        runs = [{"turns": 5, "costUsd": 0.25, "durationSeconds": 40}]
        path = self.write("e.json", json.dumps({"aggregates": {"overallPassRate": 1},
                                                "cases": [{"arms": {"with": runs}}]}))
        self.record("--eval-json", str(path))
        text = (self.root / self.ok("report")["path"]).read_text()
        for part in ("Command: `echo all 7 ok` (exit 0)", "all 7 ok", head[:7], "| +2 |",
                     "| 1 |", "no_gate_progress", "| 5 / 0.25 / 40 |"):
            self.assertIn(part, text)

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
