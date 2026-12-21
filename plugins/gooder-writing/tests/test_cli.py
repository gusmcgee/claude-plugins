import json

from tests.support.harness import GWTestCase


class StateCliTest(GWTestCase):
    def test_detect_fresh(self) -> None:
        data = self.assert_ok(self.state("detect"))
        self.assertEqual(data["state"], "fresh")
        self.assertEqual(data["missing_tools"], [])

    def test_an_eval_profile_overrides_the_option(self) -> None:
        self.write(".setup-state", json.dumps({"step": 4, "run": None, "data": {}}), base=self.home / "eval-profile")
        data = self.assert_ok(self.state("detect", env={"EVAL_GOODER_PROFILE": "~/eval-profile"}))
        self.assertEqual(data["state"], "resume")
        self.assertEqual(self.assert_ok(self.state("detect"))["state"], "fresh")

    def test_detect_cleans_interrupted_init(self) -> None:
        tmp = self.profile.with_name(self.profile.name + ".tmp")
        (tmp / "samples").mkdir(parents=True)
        data = self.assert_ok(self.state("detect"))
        self.assertTrue(data["cleaned_tmp"])
        self.assertFalse(tmp.exists())
        self.assertEqual(data["state"], "fresh")

    def test_detect_resume(self) -> None:
        self.write(".setup-state", json.dumps({"step": 4, "run": None, "data": {}}), base=self.profile)
        data = self.assert_ok(self.state("detect"))
        self.assertEqual((data["state"], data["resume_step"]), ("resume", 4))

    def test_detect_ready_reports_selftest_and_rule(self) -> None:
        self.write("voice.md", "# Voice\n\n## Base voice\n", base=self.profile)
        self.write("settings.json", json.dumps({"permissions": {"allow": ["Skill(gooder-writing:gooder-writing)"]}}),
                   base=self.home / ".claude")
        data = self.assert_ok(self.state("detect"))
        self.assertEqual(data["state"], "ready")
        self.assertTrue(data["self_test_due"])
        self.assertTrue(data["allow_rule"])
        self.write("judge.json", json.dumps({"cli_version": "2.1.345", "result": "pass"}), base=self.profile)
        self.assertFalse(self.assert_ok(self.state("detect"))["self_test_due"])
        self.assertTrue(self.assert_ok(self.state("detect", env={"FAKE_CLAUDE_VERSION": "2.1.346 (Claude Code)"}))
                        ["self_test_due"])

    def test_unbuilt_command_reports_not_implemented(self) -> None:
        from gooder import cli
        from gooder.errors import GWError

        self.assertIsNone(cli.resolve("no_such_module:run"))
        cli.COMMANDS[("unbuilt",)] = ("no_such_module:run", [])
        self.addCleanup(cli.COMMANDS.pop, ("unbuilt",))
        with self.assertRaises(GWError) as ctx:
            cli.main(["unbuilt", "--profile", str(self.profile)])
        self.assertEqual(ctx.exception.code, "not-implemented")

    def test_bad_arguments_exit_2(self) -> None:
        result = self.state("pick", "--genre", "email")
        self.assertEqual(result.code, 2)
        self.assertEqual(result.stdout, "")

    def test_allow_rule(self) -> None:
        self.assertFalse(self.assert_ok(self.state("settings", "allow-rule"))["allowed"])

    def test_profile_tilde_is_expanded(self) -> None:
        result = self.run_script("state.py", "detect", "--profile", "~/.claude/gooder-writing")
        self.assertEqual(self.assert_ok(result)["state"], "fresh")


class EntryPointsTest(GWTestCase):
    def test_guard_stubs_follow_the_error_contract(self) -> None:
        f = self.write("t.txt", "hello")
        for name, args in (("charset_guard.py", ["--profile", str(self.profile), str(f)]), ("scan_injection.py", [str(f)]),
                           ("style_guard.py", ["compute", "--profile", str(self.profile)]),
                           ("judge.sh", ["selftest", "--profile", str(self.profile)])):
            with self.subTest(script=name):
                result = self.run_script(name, *args)
                if result.json["ok"]:
                    continue
                self.assertIn(result.json["error"]["code"], {"not-implemented", "not-found", "no-profile"})
