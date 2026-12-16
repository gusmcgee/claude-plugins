"""judge.sh audit and rewrite, and the auth preflight every call shares."""
import json
from typing import Any, Dict

from tests.judge_support import JudgeCase, words

from unittest import mock

from gooder import frontmatter
from gooder.judge import audit

DRAFT = "The garden added 12 new raised beds in 2025, which doubled its growing space."
SOURCE = "Newsletter: this spring volunteers built 12 new raised beds, taking the total from 15 to 27."


class AuditTest(JudgeCase):
    def setUp(self) -> None:
        super().setUp()
        self.standard_profile()
        self.piece([DRAFT, DRAFT + " Come help.", DRAFT + " Bring gloves."])
        self.write("drafts/p-1/sources/newsletter.txt", SOURCE, base=self.profile)

    def audit(self, version: str = "p-1-v1", *args: str, **env: str) -> Dict[str, Any]:
        return self.assert_ok(self.run_script("judge.sh", "audit", "--piece", "p-1", "--version", version, *args,
                                              "--profile", str(self.profile), env=env or None))

    def claims_file(self, claims: Any) -> str:
        return str(self.write("claims.json", json.dumps(claims)))

    def test_audit(self) -> None:
        out = self.audit()
        self.assertEqual(out["status"], "audited")
        self.assertEqual([c["supported"] for c in out["claims"]], ["partial", "no"])
        self.assertEqual(out["reaudits_left"], 1)
        call = self.model_calls()[0]
        self.assertIn("--restricted", call["argv"])
        self.assertEqual(self.flag(call, "--tools"), "Read,Grep,Glob")
        self.assertEqual(self.flag(call, "--max-turns"), "6")
        self.assertEqual(call["files"], ["draft.md", "sources"])
        self.assertEqual(call["env"]["CLAUDE_CODE_DISABLE_CLAUDE_MDS"], "1")
        audit = self.piece_state()["audit"]
        self.assertEqual((audit["audits"], len(audit["claims"])), (1, 2))
        again = self.audit()
        self.assertEqual(again["status"], "unaudited")
        self.assertIn("had its audit", again["reason"])
        self.assertEqual(len(self.model_calls()), 1)

    def test_claims_from_stdin(self) -> None:
        self.audit()
        out = self.assert_ok(self.run_script(
            "judge.sh", "audit", "--piece", "p-1", "--version", "p-1-v2", "--claims", "-",
            "--profile", str(self.profile), stdin=json.dumps(["The garden added 12 new raised beds in 2025"])))
        self.assertEqual(out["status"], "audited")
        self.assertIn("The garden added 12 new raised beds in 2025", self.model_calls()[1]["stdin"])

    def test_batched_reaudit_and_its_caps(self) -> None:
        self.audit()
        claims = self.claims_file(["The garden added 12 new raised beds in 2025"])
        out = self.audit("p-1-v2", "--claims", claims)
        self.assertEqual((out["status"], out["reaudits_left"]), ("audited", 0))
        self.assertIn("The garden added 12 new raised beds in 2025", self.model_calls()[1]["stdin"])
        spent = self.audit("p-1-v2", "--claims", claims)
        self.assertEqual((spent["status"], spent["reaudits_left"]), ("unaudited", 0))
        self.assertIn("re-audit budget", spent["reason"])
        revision = self.audit("p-1-v3", "--claims", claims, "--revision")
        self.assertEqual((revision["status"], revision["reaudits_left"]), ("audited", 0))
        self.assertEqual(self.audit("p-1-v3", "--claims", claims, "--revision")["status"], "unaudited")
        self.assertEqual(len(self.model_calls()), 3)
        self.assertEqual(self.piece_state()["audit"]["reaudits"], 2)

    def test_no_sources_is_unaudited_without_a_call(self) -> None:
        (self.profile / "drafts" / "p-1" / "sources" / "newsletter.txt").unlink()
        out = self.audit()
        self.assertEqual(out["status"], "unaudited")
        self.assertEqual(self.model_calls(), [])
        self.assertEqual(self.piece_state()["audit"]["audits"], 0)

    def test_failed_call_counts_and_goes_unaudited(self) -> None:
        self.script_responses([{"fixture": "audit", "result": {"subtype": "error_max_turns", "is_error": True}}])
        out = self.audit()
        self.assertEqual(out["status"], "unaudited")
        self.assertIn("error_max_turns", out["reason"])
        self.assertEqual(self.piece_state()["audit"]["audits"], 1)

    def test_extra_tool_fails_the_audit_init_check(self) -> None:
        self.script_responses([{"fixture": "audit", "init": {"tools": ["Bash", "Glob", "Grep", "Read", "StructuredOutput"]}}])
        out = self.audit()
        self.assertEqual(out["status"], "unaudited")
        self.assertIn("Bash", out["reason"])

    def test_copy_error_is_unaudited_and_not_counted(self) -> None:
        with self.in_env(), mock.patch("shutil.copytree", side_effect=OSError(28, "No space left on device")):
            out = audit.run_audit(self.profile, "p-1", "p-1-v1", None)
        self.assertEqual(out["status"], "unaudited")
        self.assertIn("No space left on device", out["reason"])
        self.assertEqual(self.piece_state()["audit"]["audits"], 0)
        self.assertEqual(self.model_calls(), [])
        self.assertEqual(list(self.scratch.glob("gw-audit-*")), [])

    def test_bad_claims_file(self) -> None:
        result = self.run_script("judge.sh", "audit", "--piece", "p-1", "--version", "p-1-v1", "--claims",
                                 self.claims_file({"claim": "x"}), "--profile", str(self.profile))
        self.assert_error(result, "invalid-file")


class RewriteTest(JudgeCase):
    def setUp(self) -> None:
        super().setUp()
        self.presets()
        self.judge_json()
        self.paras = [words(400, 1, "OPENONE"), words(350, 2, "OPENTWO"), words(300, 3, "LATERTHREE")]
        self.sample("s-long", "\n\n".join(self.paras))
        self.sample("s-short", words(60, 4, "SHORTONE"))
        self.sample("s-ai", words(2000, 5, "ASSISTEDLONG"), provenance="assisted")

    def rewrite(self, *args: str, **env: str) -> Dict[str, Any]:
        return self.assert_ok(self.run_script("judge.sh", "rewrite", *args, "--profile", str(self.profile),
                                              env=env or None))

    def test_builds_the_shared_negative_from_the_longest_original(self) -> None:
        out = self.rewrite()
        self.assertEqual(out, {"ok": True, "negative": "shared", "model": "claude-opus-5-5"})
        meta, body = frontmatter.parse((self.profile / "negatives" / "shared.md").read_text())
        self.assertEqual((meta["id"], meta["provenance"], meta["source_sample"]), ("shared", "generated", "s-long"))
        self.assertEqual((meta["model"], meta["cli_version"]), ("claude-opus-5-5", "2.1.345"))
        self.assertIn("saturday garden meetup", body)
        self.assertEqual(self.read_judge_json()["rewrite_model"], "claude-opus-5-5")
        call = self.model_calls()[0]
        self.assertIsNone(self.flag(call, "--model"))
        self.assertIn("OPENONE", call["stdin"])
        self.assertIn("OPENTWO", call["stdin"])
        self.assertNotIn("LATERTHREE", call["stdin"])
        self.assertIn("--safe-mode", call["argv"])

    def test_named_source(self) -> None:
        self.rewrite("--source", "s-short")
        meta, _ = frontmatter.parse((self.profile / "negatives" / "shared.md").read_text())
        self.assertEqual(meta["source_sample"], "s-short")
        self.assert_error(self.run_script("judge.sh", "rewrite", "--source", "s-ai", "--profile", str(self.profile)),
                          "refused")

    def test_failed_selftest_refuses(self) -> None:
        self.judge_json(result="fail")
        result = self.run_script("judge.sh", "rewrite", "--profile", str(self.profile))
        self.assert_error(result, "self-test-failed")
        self.assertFalse((self.profile / "negatives" / "shared.md").exists())

    def test_failed_call(self) -> None:
        self.script_responses([{"fixture": "rewrite", "result": {"is_error": True, "subtype": "error_during_execution"}}])
        self.assert_error(self.run_script("judge.sh", "rewrite", "--profile", str(self.profile)), "claude-failed")

    def test_failed_build_waits_for_a_new_cli_version(self) -> None:
        self.script_responses([{"fixture": "rewrite", "result": {"is_error": True, "subtype": "error_during_execution"}}])
        self.assert_error(self.run_script("judge.sh", "rewrite", "--profile", str(self.profile)), "claude-failed")
        self.assertEqual(self.read_judge_json()["negative_failed_cli"], "2.1.345")
        calls = len(self.model_calls())
        self.assert_error(self.run_script("judge.sh", "rewrite", "--profile", str(self.profile)), "refused")
        self.assertEqual(len(self.model_calls()), calls)

    def test_new_cli_version_clears_a_failed_build(self) -> None:
        self.judge_json(negative_failed_cli="2.1.300")
        self.rewrite()
        self.assertIsNone(self.read_judge_json()["negative_failed_cli"])
        self.assertTrue((self.profile / "negatives" / "shared.md").exists())

    def test_stray_plugin_retries_after_the_selftest(self) -> None:
        stray = {"name": "stray", "path": "/x/stray", "source": "stray@mk"}
        self.script_responses([{"fixture": "rewrite", "init": {"plugins": [stray]}},
                               "probe_unisolated_claude", "probe_unisolated_claude",
                               "probe_isolated_claude", "probe_isolated_claude", "rewrite"])
        self.rewrite()
        calls = self.model_calls()
        self.assertEqual(len(calls), 6)
        self.assertFalse(self.settings_of(calls[-1])["enabledPlugins"]["stray@mk"])

    # auth preflight ---------------------------------------------------------------------------

    def test_preflight_drops_a_shell_key_for_a_subscription_login(self) -> None:
        self.rewrite(ANTHROPIC_API_KEY="sk-test", FAKE_CLAUDE_AUTH="claude_ai")
        calls = self.fake_calls()
        preflight = [c for c in calls if "auth" in c["argv"]]
        self.assertEqual(len(preflight), 1)
        argv = preflight[0]["argv"]
        self.assertNotIn("-p", argv)
        self.assertEqual(argv[-3:], ["auth", "status", "--json"])
        self.assertIn("--tools=", argv)
        self.assertIn("--disallowedTools=mcp__*", argv)
        self.assertIn("--safe-mode", argv)
        self.assertIsNone(preflight[0]["env"]["ANTHROPIC_API_KEY"])
        self.assertEqual(preflight[0]["env"]["CLAUDE_CODE_DISABLE_CLAUDE_MDS"], "1")
        self.assertIsNone(self.model_calls()[0]["env"]["ANTHROPIC_API_KEY"])

    def test_preflight_keeps_the_key_otherwise(self) -> None:
        cases = [({"FAKE_CLAUDE_AUTH": "api_key"}, "sk-test"),
                 ({"FAKE_CLAUDE_AUTH": "oauth_token", "ANTHROPIC_AUTH_TOKEN": "gw"}, "sk-test"),
                 ({"FAKE_CLAUDE_AUTH": "oauth_token"}, None),
                 ({"FAKE_CLAUDE_AUTH": "logged_out"}, "sk-test")]
        for env, expected in cases:
            with self.subTest(env=env):
                self.fake_log.unlink(missing_ok=True)
                self.rewrite(ANTHROPIC_API_KEY="sk-test", **env)
                self.assertEqual(self.model_calls()[0]["env"]["ANTHROPIC_API_KEY"], expected)

    def test_no_key_no_preflight(self) -> None:
        self.rewrite()
        self.assertEqual([c for c in self.fake_calls() if "auth" in c["argv"]], [])
