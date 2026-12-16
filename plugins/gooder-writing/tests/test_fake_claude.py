"""The fake claude itself, so script tests can trust it."""
import json
import os
import subprocess

from tests.support.harness import GWTestCase


class FakeClaudeTest(GWTestCase):
    def call(self, argv, cwd, env=None, stdin="q"):
        full = {**self.env, **(env or {})}
        return subprocess.run([self.env["GOODER_CLAUDE"], *argv], input=stdin, capture_output=True,
                              text=True, cwd=cwd, env=full)

    def result_event(self, stdout):
        events = [json.loads(line) for line in stdout.splitlines()]
        return events[0], events[-1]

    def probe_dir(self, name):
        from gooder.judge.prompts import PROBE_RULE

        d = self.root / name.split(".")[0]
        d.mkdir()
        (d / name).write_text(PROBE_RULE.format(token="tokabc123"))
        return d

    def test_unisolated_probe_carries_the_token(self) -> None:
        d = self.probe_dir("AGENTS.md")
        out = self.call(["-p", "--json-schema", '{"properties":{"answer":{}}}'], d)
        init, result = self.result_event(out.stdout)
        self.assertIn("tokabc123", result["structured_output"]["answer"])
        self.assertIn("memory_paths", init)
        self.assertEqual(init["cwd"], os.path.realpath(d))

    def test_isolated_probe_does_not(self) -> None:
        d = self.probe_dir("CLAUDE.md")
        out = self.call(["-p", "--safe-mode", "--json-schema", '{"properties":{"answer":{}}}'], d,
                        env={"CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1"})
        _, result = self.result_event(out.stdout)
        self.assertNotIn("tokabc123", result["structured_output"]["answer"])

    def test_auth_reports_key_when_set(self) -> None:
        out = self.call(["--tools=", "auth", "status", "--json"], self.project, env={"ANTHROPIC_API_KEY": "x"})
        self.assertEqual(json.loads(out.stdout)["authMethod"], "api_key")
        out = self.call(["--tools=", "auth", "status", "--json"], self.project)
        self.assertEqual(json.loads(out.stdout)["authMethod"], "claude.ai")

    def test_scripted_responses_and_log(self) -> None:
        self.script_responses([{"fixture": "judge", "structured_output": {"samples": []}}, "rewrite"])
        first = self.call(["-p", "--model", "haiku"], self.project)
        second = self.call(["-p"], self.project)
        self.assertEqual(self.result_event(first.stdout)[1]["structured_output"], {"samples": []})
        self.assertIn("text", self.result_event(second.stdout)[1]["structured_output"])
        calls = self.fake_calls()
        self.assertEqual([c["argv"][-1] for c in calls], ["haiku", "-p"])
        self.assertEqual(calls[0]["stdin"], "q")
        self.assertNotEqual(self.call(["-p"], self.project).returncode, 0)

    def test_judge_fixture_has_three_samples(self) -> None:
        _, result = self.result_event(self.call(["-p"], self.project).stdout)
        self.assertEqual(sorted(s["sample"] for s in result["structured_output"]["samples"]), ["A", "B", "C"])
        self.assertEqual(result["subtype"], "success")
