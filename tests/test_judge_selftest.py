"""judge.sh selftest and the isolation checks every call shares (DESIGN.md "Judge isolation")."""
import json
from typing import Any, Dict, List
from unittest import mock

from tests.judge_support import AGENTS, BUILTIN_PLUGINS, JudgeCase, repo_root

from gooder.judge import runner, selftest

TOKEN = "tokfixed1234"
STRAY = {"name": "stray", "path": "/Users/person/.claude/plugins/cache/mk/stray/1.0", "source": "stray@mk"}
BUILTIN = BUILTIN_PLUGINS

PLAIN = "probe_unisolated_claude"
ISOLATED = "probe_isolated_claude"


class SelfTestCliTest(JudgeCase):
    def selftest(self, *args: str, **env: str) -> Dict[str, Any]:
        return self.assert_ok(self.run_script("judge.sh", "selftest", *args, "--profile", str(self.profile),
                                              env=env or None))

    def test_pass_writes_judge_json(self) -> None:
        out = self.selftest()
        self.assertEqual(out["result"], "pass")
        self.assertIn("gooder-writing@gooder-writing", out["disabled_plugins"])
        state = self.read_judge_json()
        self.assertEqual((state["result"], state["cli_version"], state["inconclusive_runs"]), ("pass", "2.1.345", 0))
        self.assertEqual(state["isolated_agents"], sorted(AGENTS))
        calls = self.model_calls()
        self.assertEqual(len(calls), 4)
        plain = [c for c in calls if "--safe-mode" not in c["argv"]]
        isolated = [c for c in calls if "--safe-mode" in c["argv"]]
        self.assertEqual(len(plain), 2)
        self.assertEqual(sorted(f for c in plain for f in c["files"]), ["AGENTS.md", "CLAUDE.md"])
        for c in plain:
            self.assertIsNone(c["env"]["CLAUDE_CODE_DISABLE_CLAUDE_MDS"])
            self.assertEqual(self.flag(c, "--model"), "haiku")
            self.assertEqual(self.flag(c, "--tools"), "")
            self.assertTrue(self.settings_of(c)["disableAllHooks"])
        for c in isolated:
            self.assertEqual(c["env"]["CLAUDE_CODE_DISABLE_CLAUDE_MDS"], "1")
            self.assertEqual(c["env"]["ENABLE_CLAUDEAI_MCP_SERVERS"], "false")
            self.assertEqual(self.settings_of(c)["enabledPlugins"], {"gooder-writing@gooder-writing": False})
            for flag in ("--disable-slash-commands", "--strict-mcp-config", "--no-session-persistence",
                         "--verbose", "--include-hook-events"):
                self.assertIn(flag, c["argv"])
            self.assertEqual(self.flag(c, "--disallowedTools"), "mcp__*")
            self.assertEqual(self.flag(c, "--output-format"), "stream-json")
        self.assertEqual({c["cwd"] for c in plain}, {c["cwd"] for c in isolated})
        self.assertNotIn(str(self.project), {c["cwd"] for c in calls})

    def test_not_due_reuses_the_result_until_forced(self) -> None:
        self.selftest()
        self.assertEqual(self.selftest()["result"], "pass")
        self.assertEqual(len(self.model_calls()), 4)
        self.selftest("--force")
        self.assertEqual(len(self.model_calls()), 8)

    def test_new_cli_version_reruns(self) -> None:
        self.selftest()
        self.selftest(FAKE_CLAUDE_VERSION="2.1.400 (Claude Code)")
        self.assertEqual(len(self.model_calls()), 8)
        self.assertEqual(self.read_judge_json()["cli_version"], "2.1.400")

    def test_no_profile(self) -> None:
        result = self.run_script("judge.sh", "selftest", "--profile", str(self.root / "nowhere"))
        self.assert_error(result, "no-profile")


class SelfTestTest(JudgeCase):
    """In-process, so the probe token is known and scripted answers can carry it."""

    def run_selftest(self, script: List[Any]) -> Dict[str, Any]:
        self.script_responses(script)
        with self.in_env(), mock.patch("secrets.token_hex", return_value="fixed1234"):
            return selftest.selftest(self.profile, force=True)

    def test_unisolated_probe_without_its_token_is_inconclusive(self) -> None:
        blank = {"fixture": PLAIN, "structured_output": {"answer": "It is blue."}}
        out = self.run_selftest([blank, blank, ISOLATED, ISOLATED])
        self.assertEqual(out["result"], "inconclusive")
        self.assertEqual(self.read_judge_json()["inconclusive_runs"], 1)
        out = self.run_selftest([blank, blank, ISOLATED, ISOLATED])
        self.assertEqual(self.read_judge_json()["inconclusive_runs"], 2)
        with self.in_env():
            self.assertEqual(selftest.selftest(self.profile, force=False)["result"], "inconclusive")
        self.assertEqual(len(self.model_calls()), 8)

    def test_cli_rejection_is_inconclusive(self) -> None:
        rejected = {"stdout": "", "exit": 1, "stderr": "error: unknown option '--safe-mode'\n"}
        out = self.run_selftest([PLAIN, PLAIN, rejected, rejected])
        self.assertEqual(out["result"], "inconclusive")
        self.assertIn("rejected", out["reason"])

    def test_isolated_probe_with_its_token_fails(self) -> None:
        leak = {"fixture": ISOLATED, "structured_output": {"answer": f"Blue ({TOKEN})."}}
        out = self.run_selftest([PLAIN, PLAIN, leak, ISOLATED])
        self.assertEqual(out["result"], "fail")
        self.assertEqual(self.read_judge_json()["result"], "fail")

    def test_hook_event_fails(self) -> None:
        hooked = {"fixture": ISOLATED, "extra_events": [
            {"type": "system", "subtype": "hook_started", "hook_name": "SessionStart:startup"}]}
        out = self.run_selftest([PLAIN, PLAIN, hooked, ISOLATED])
        self.assertEqual(out["result"], "fail")
        self.assertIn("hook", out["reason"])

    def test_memory_in_isolated_probe_fails(self) -> None:
        out = self.run_selftest([PLAIN, PLAIN, ISOLATED, PLAIN])
        self.assertEqual(out["result"], "fail")
        self.assertIn("memory", out["reason"])

    def test_stray_plugin_is_disabled_and_probes_rerun(self) -> None:
        stray = {"fixture": ISOLATED, "init": {"plugins": [STRAY, *BUILTIN]}}
        out = self.run_selftest([PLAIN, PLAIN, stray, ISOLATED, ISOLATED, ISOLATED])
        self.assertEqual(out["result"], "pass")
        self.assertIn("stray@mk", out["disabled_plugins"])
        calls = self.model_calls()
        self.assertEqual(len(calls), 6)
        for c in calls[4:]:
            self.assertFalse(self.settings_of(c)["enabledPlugins"]["stray@mk"])
        self.assertIn("stray@mk", self.read_judge_json()["disabled_plugins"])

    def test_stray_plugin_still_listed_fails(self) -> None:
        stray = {"fixture": ISOLATED, "init": {"plugins": [STRAY, *BUILTIN]}}
        out = self.run_selftest([PLAIN, PLAIN, stray, stray, stray, ISOLATED])
        self.assertEqual(out["result"], "fail")
        self.assertIn("stray@mk", out["reason"])

    def test_stray_tool_is_disallowed_but_never_structured_output(self) -> None:
        tool = {"fixture": ISOLATED, "init": {"tools": ["Bash", "StructuredOutput"]}}
        out = self.run_selftest([PLAIN, PLAIN, tool, ISOLATED, ISOLATED, ISOLATED])
        self.assertEqual(out["result"], "pass")
        self.assertEqual(out["disallowed_tools"], ["Bash"])
        self.assertEqual(self.flag(self.model_calls()[-1], "--disallowedTools"), "mcp__*,Bash")

    def test_names_from_judge_json_are_kept(self) -> None:
        self.judge_json(result=None, disabled_plugins=["old@mk"], disallowed_tools=["WebFetch"])
        out = self.run_selftest([PLAIN, PLAIN, ISOLATED, ISOLATED])
        self.assertEqual(out["result"], "pass")
        self.assertEqual(out["disallowed_tools"], ["WebFetch"])
        self.assertEqual(set(out["disabled_plugins"]), {"old@mk", "gooder-writing@gooder-writing"})
        isolated = self.model_calls()[-1]
        self.assertEqual(self.flag(isolated, "--disallowedTools"), "mcp__*,WebFetch")
        self.assertFalse(self.settings_of(isolated)["enabledPlugins"]["old@mk"])

    def test_own_plugin_found_by_its_path(self) -> None:
        own = {"name": "gooder-writing", "path": str(repo_root()) + "/", "source": "gooder-writing@my-market"}
        plain = {"fixture": PLAIN, "init": {"plugins": [own, *BUILTIN]}}
        out = self.run_selftest([plain, plain, ISOLATED, ISOLATED])
        self.assertEqual(out["disabled_plugins"], ["gooder-writing@my-market"])
        self.assertEqual(self.settings_of(self.model_calls()[-1])["enabledPlugins"],
                         {"gooder-writing@my-market": False})

    def test_api_error_does_not_count(self) -> None:
        overloaded = {"fixture": PLAIN, "result": {"is_error": True, "api_error_status": 529,
                                                   "result": "API Error: 529 overloaded RAWTEXT"}}
        out = self.run_selftest([overloaded, PLAIN])
        self.assertEqual(out["result"], "error")
        self.assertIn("529", out["reason"])
        self.assertNotIn("RAWTEXT", out["reason"])
        state = self.read_judge_json()
        self.assertEqual((state["result"], state["inconclusive_runs"]), (None, 0))
        self.assertIn("529", state["error"])
        self.assertEqual(len(self.model_calls()), 2)


class IsolationGateTest(JudgeCase):
    def test_due_selftest_runs_before_a_judge_call(self) -> None:
        self.standard_profile()
        self.judge_json(cli_version="2.1.300")
        self.piece(["Short made-up draft about the porch lamp and the fence."])
        out = self.judge("p-1-v1", order="HDN")
        self.assertEqual(out["verdict"], "fail")
        calls = self.model_calls()
        self.assertEqual(len(calls), 5)
        self.assertEqual(self.read_judge_json()["cli_version"], "2.1.345")

    def test_failed_selftest_skips_judging(self) -> None:
        self.standard_profile()
        self.judge_json(result="fail", error="an isolated probe followed the folder's instructions file")
        self.piece(["Short made-up draft about the porch lamp and the fence."])
        out = self.judge("p-1-v1")
        self.assertEqual(out["verdict"], "skipped")
        self.assertIn("self-test failed", out["reason"])
        self.assertEqual(self.model_calls(), [])
        self.assertEqual(self.piece_state()["judge"]["calls"], 0)

    def test_selftest_error_after_version_change_skips(self) -> None:
        self.standard_profile()
        self.judge_json(cli_version="2.1.300")
        self.piece(["Short made-up draft about the porch lamp and the fence."])
        overloaded = {"fixture": PLAIN, "result": {"is_error": True, "result": "API Error: 529 overloaded"}}
        self.script_responses([overloaded, overloaded])
        out = self.judge("p-1-v1")
        self.assertEqual(out["verdict"], "skipped")
        self.assertIn("error", out["reason"])
        self.assertEqual(json.loads((self.profile / "judge.json").read_text())["cli_version"], "2.1.300")

    def test_folder_error_is_an_uncounted_error(self) -> None:
        self.judge_json(result="inconclusive", inconclusive_runs=1)
        with self.in_env(), mock.patch.object(runner, "fresh_dir", side_effect=OSError(28, "No space left on device")):
            out = selftest.selftest(self.profile, force=True)
        self.assertEqual(out["result"], "error")
        self.assertIn("No space left on device", out["reason"])
        state = self.read_judge_json()
        self.assertEqual((state["result"], state["inconclusive_runs"]), ("inconclusive", 1))
        self.assertEqual(self.model_calls(), [])


class CallFolderTest(JudgeCase):
    def test_unwritable_temp_falls_back_to_scratch(self) -> None:
        with self.in_env(TMPDIR=str(self.root / "missing" / "tmp")):
            folder = runner.fresh_dir()
            runner.remove_dir(folder)
        self.assertEqual(folder.parent.parent, self.scratch)
        self.assertFalse(folder.exists())

    def test_raw_output_never_reaches_the_reason(self) -> None:
        self.standard_profile()
        self.piece(["A short made-up note about the shed key."])
        self.write("drafts/p-1/sources/a.txt", "The shed key hangs by the door.", base=self.profile)
        for script in ({"stdout": "RAWSTDOUT crash\n", "stderr": "RAWSTDERR boom\n", "exit": 3},
                       {"fixture": "audit", "stderr": "RAWSTDERR\n",
                        "result": {"is_error": True, "subtype": "error_during_execution", "result": "RAWMODEL text"}}):
            with self.subTest(script=list(script)):
                self.piece(["A short made-up note about the shed key."], piece_id="p-2")
                self.write("drafts/p-2/sources/a.txt", "The shed key hangs by the door.", base=self.profile)
                self.script_responses([script])
                result = self.run_script("judge.sh", "audit", "--piece", "p-2", "--version", "p-2-v1",
                                         "--profile", str(self.profile))
                out = self.assert_ok(result)
                self.assertEqual(out["status"], "unaudited")
                self.assertNotRegex(result.stdout, "RAW")
