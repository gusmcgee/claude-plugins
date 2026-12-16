"""judge.sh judge: lineup, validity, replacement, budgets and best version (DESIGN.md "Humanize")."""
import json
import os
import signal
import subprocess
import time
from typing import Any, Dict
from unittest import mock

from tests.judge_support import BUILTIN_PLUGINS, JudgeCase, scores, words
from tests.support.harness import SCRIPTS

from gooder.judge import config, judging, runner

DRAFT = "Hi Sam,\n\n" + words(90, 11, "DRAFTTEXT") + " Write to sam.lee@example.com.\n\nThanks,\nGus"

VALID_PASS = {"fixture": "judge", "structured_output": scores(30, 20, 80, [{"phrase": "kettle porch", "problem": "flat"}])}
VALID_FAIL = {"fixture": "judge", "structured_output": scores(70, 20, 80, [{"phrase": "lamp cart", "problem": "stock"}])}
INVALID = {"fixture": "judge", "structured_output": scores(50, 40, 50)}


def gap_response(gap: int) -> Dict[str, Any]:
    return {"fixture": "judge", "structured_output": scores(20 + gap, 20, 90)}


class JudgeRoundTest(JudgeCase):
    def setUp(self) -> None:
        super().setUp()
        self.standard_profile()

    def test_recorded_judge_run(self) -> None:
        self.piece([DRAFT])
        out = self.judge("p-1-v1", order="HDN")
        self.assertEqual((out["verdict"], out["gap"], out["valid"], out["round"]), ("fail", 74.0, 1, 1))
        self.assertEqual(out["calls_left"], 2)
        self.assertEqual(len(out["fixes"]), 3)
        self.assertEqual(out["best_version"], "p-1-v1")
        call = self.model_calls()[0]
        self.assertEqual(self.flag(call, "--model"), "sonnet")
        self.assertIn("--safe-mode", call["argv"])
        state = self.piece_state()
        judge = state["judge"]
        self.assertEqual((judge["calls"], judge["replacements"], judge["best"]), (1, 0, "p-1-v1"))
        self.assertEqual(judge["rounds"][0]["judges"][0]["order"], "HDN")
        self.assertEqual(judge["rounds"][0]["judges"][0]["p_ai"], {"human": 6, "draft": 80, "negative": 90})

    def test_pass(self) -> None:
        self.piece([DRAFT])
        self.script_responses([VALID_PASS])
        out = self.judge("p-1-v1")
        self.assertEqual((out["verdict"], out["gap"]), ("pass", 10.0))
        self.assertEqual(out["fixes"], [{"phrase": "kettle porch", "problem": "flat"}])

    def test_lineup_choice_and_masking(self) -> None:
        self.piece([DRAFT])
        self.script_responses([{"fixture": "judge", "structured_output": scores(
            70, 20, 80, [{"phrase": "write to [email 1]", "problem": "x"}, {"phrase": "Thanks, [name 1]", "problem": "y"}])}])
        out = self.judge("p-1-v1")
        lineup = self.piece_state()["lineup"]
        # s-d5 was loaded by D5, s-neg is the negative's source, s-assist isn't original, s-kept is a
        # kept refine original and s-post is outside the voice source: s-mid is nearest in length.
        self.assertEqual(lineup["human_control"]["id"], "s-mid")
        self.assertEqual(lineup["negative"]["id"], "shared")
        prompt = self.model_calls()[0]["stdin"]
        self.assertIn("MIDHUMAN", prompt)
        self.assertIn("NEGCONTROL", prompt)
        self.assertNotIn("sam.lee@example.com", prompt)
        self.assertNotIn("Sam", prompt)
        self.assertNotIn("Gus", prompt)
        self.assertIn("[email 1]", prompt)
        self.assertEqual([f["phrase"] for f in out["fixes"]], ["write to sam.lee@example.com", "Thanks, Gus"])
        for label in "ABC":
            self.assertIn(f'<sample id="{label}">', prompt)

    def test_corpus_fallback_and_no_control(self) -> None:
        self.piece([DRAFT], voice_source={"kind": "register", "id": "formal"})
        self.script_responses([VALID_PASS])
        self.judge("p-1-v1")
        self.assertEqual(self.piece_state()["lineup"]["human_control"]["id"], "s-mid")
        self.piece([DRAFT], piece_id="p-2", d5_ids=["s-short", "s-mid", "s-d5", "s-post"])
        out = self.judge("p-2-v1")
        self.assertEqual(out["verdict"], "skipped")
        self.assertIn("human control", out["reason"])

    def test_no_negative_skips(self) -> None:
        (self.profile / "negatives" / "shared.md").unlink()
        self.piece([DRAFT])
        out = self.judge("p-1-v1")
        self.assertEqual(out["verdict"], "skipped")
        self.assertIn("rewrite", out["reason"])
        self.assertEqual(self.model_calls(), [])

    def test_placeholders_become_neutral_in_the_judges_copy(self) -> None:
        self.piece(["We meet on [the date] at [place] to fix the fence. " + words(40, 3)])
        self.script_responses([VALID_PASS])
        self.judge("p-1-v1")
        prompt = self.model_calls()[0]["stdin"]
        self.assertIn("We meet on soon at there", prompt)
        self.assertNotIn("[the date]", prompt)

    def test_invalid_judge_is_replaced_once_per_piece(self) -> None:
        self.piece([DRAFT, DRAFT + " More."])
        self.script_responses([INVALID, VALID_FAIL, INVALID])
        out = self.judge("p-1-v1")
        self.assertEqual((out["verdict"], out["gap"], out["valid"]), ("fail", 50.0, 1))
        judge = self.piece_state()["judge"]
        self.assertEqual((judge["calls"], judge["replacements"]), (2, 1))
        self.assertEqual([j["valid"] for j in judge["rounds"][0]["judges"]], [False, True])
        out = self.judge("p-1-v2")
        self.assertEqual((out["verdict"], out["gap"], out["valid"]), ("invalid", None, 0))
        self.assertIn("couldn't be checked", out["reason"])
        self.assertEqual(out["best_version"], "p-1-v1")
        self.assertEqual(len(self.model_calls()), 3)
        self.assertEqual(self.piece_state()["judge"]["calls"], 3)

    def test_no_valid_judge(self) -> None:
        self.piece([DRAFT])
        self.script_responses([INVALID, INVALID])
        out = self.judge("p-1-v1")
        self.assertEqual((out["verdict"], out["gap"], out["best_version"]), ("invalid", None, None))
        self.assertEqual(out["fixes"], [])

    def test_init_check_failures_make_a_judge_invalid(self) -> None:
        bad: Dict[str, Dict[str, Any]] = {
            "tools": {"init": {"tools": ["Bash", "StructuredOutput"]}},
            "mcp": {"init": {"mcp_servers": [{"name": "x", "status": "connected"}]}},
            "skills": {"init": {"skills": ["gooder-writing"]}},
            "skill command": {"init": {"slash_commands": ["gooder-writing:gooder-writing"]}},
            "memory": {"init": {"memory_paths": {"auto": "/x"}}},
            "model": {"init": {"model": "claude-haiku-5-5"}},
            "agents": {"init": {"agents": ["claude", "my-custom-agent"]}},
            "hook": {"extra_events": [{"type": "system", "subtype": "hook_response", "hook_name": "x"}]},
            "result": {"result": {"subtype": "error_during_execution", "is_error": True}},
            "no output": {"structured_output": None},
            "bad answer": {"structured_output": {"samples": [{"sample": "A", "p_ai": 5, "fixes": []}]}},
        }
        for i, (name, override) in enumerate(bad.items()):
            with self.subTest(check=name):
                piece = self.piece([DRAFT], piece_id=f"p-{i + 10}")
                self.script_responses([{"fixture": "judge", **override}, VALID_PASS])
                out = self.judge(f"{piece}-v1")
                self.assertEqual(out["verdict"], "pass")
                first = self.piece_state(piece)["judge"]["rounds"][0]["judges"][0]
                self.assertFalse(first["valid"])
                self.assertTrue(first["error"])
                self.assertEqual(self.piece_state(piece)["judge"]["replacements"], 1)

    def test_stray_plugin_reruns_selftest_before_the_replacement(self) -> None:
        self.piece([DRAFT])
        stray = {"name": "stray", "path": "/x/stray", "source": "stray@mk"}
        self.script_responses([{"fixture": "judge", "init": {"plugins": [stray, *BUILTIN_PLUGINS]}},
                               "probe_unisolated_claude", "probe_unisolated_claude",
                               "probe_isolated_claude", "probe_isolated_claude", VALID_PASS])
        out = self.judge("p-1-v1")
        self.assertEqual(out["verdict"], "pass")
        calls = self.model_calls()
        self.assertEqual(len(calls), 6)
        self.assertFalse(self.settings_of(calls[-1])["enabledPlugins"]["stray@mk"])
        self.assertIn("stray@mk", self.read_judge_json()["disabled_plugins"])
        self.assertEqual(self.piece_state()["judge"]["calls"], 2)

    def test_standard_budget_across_rounds(self) -> None:
        self.piece([DRAFT, DRAFT + " Two.", DRAFT + " Three."])
        self.script_responses([VALID_FAIL, VALID_FAIL])
        self.assertEqual(self.judge("p-1-v1")["calls_left"], 2)
        out = self.judge("p-1-v2")
        self.assertEqual((out["round"], out["calls_left"]), (2, 0))
        out = self.judge("p-1-v3")
        self.assertEqual(out["verdict"], "budget-spent")
        self.assertEqual(len(self.model_calls()), 2)

    def test_extended_budget_runs_two_judges_in_parallel(self) -> None:
        self.piece([DRAFT, DRAFT + " Two.", DRAFT + " Three."], tier="extended")
        self.script_responses([gap_response(10), gap_response(30), gap_response(40), INVALID, gap_response(20)])
        out = self.judge("p-1-v1")
        self.assertEqual((out["verdict"], out["gap"], out["valid"], out["calls_left"]), ("fail", 20.0, 2, 3))
        out = self.judge("p-1-v2")
        self.assertEqual(out["valid"], 2)
        self.assertEqual(out["gap"], 30.0)
        self.assertEqual(out["calls_left"], 0)
        judge = self.piece_state()["judge"]
        self.assertEqual((judge["calls"], judge["replacements"]), (5, 1))
        self.assertEqual(self.judge("p-1-v3")["verdict"], "budget-spent")
        self.assertEqual(len(self.model_calls()), 5)

    def test_replacement_counts_against_the_call_cap(self) -> None:
        self.piece([DRAFT, DRAFT + " Two.", DRAFT + " Three."])
        self.script_responses([INVALID, VALID_FAIL, VALID_FAIL])
        self.judge("p-1-v1")
        out = self.judge("p-1-v2")
        self.assertEqual(out["calls_left"], 0)
        self.assertEqual(self.judge("p-1-v3")["verdict"], "budget-spent")
        self.assertEqual(self.piece_state()["judge"]["calls"], 3)

    def test_revision_gets_one_call_and_no_replacement(self) -> None:
        self.piece([DRAFT, words(95, 21, "REVISED") + "\n\nThanks,\nGus", "x"])
        self.script_responses([VALID_FAIL, INVALID, VALID_PASS])
        self.judge("p-1-v1")
        out = self.judge("p-1-v2", revision=True)
        self.assertEqual((out["verdict"], out["calls_left"]), ("invalid", 0))
        self.assertEqual(out["best_version"], "p-1-v2")
        again = self.judge("p-1-v2", revision=True)
        self.assertEqual(again["verdict"], "budget-spent")
        judge = self.piece_state()["judge"]
        self.assertEqual((judge["calls"], judge["revision_calls"], judge["replacements"]), (1, 1, 0))
        self.assertTrue(judge["rounds"][1]["revision"])
        self.assertEqual(len(self.model_calls()), 2)

    def test_a_judged_revision_closes_the_budget(self) -> None:
        self.piece([DRAFT, words(95, 21, "REVISED"), words(95, 22, "FIXED"), words(95, 23, "AGAIN")])
        self.script_responses([VALID_FAIL, VALID_FAIL, VALID_FAIL])
        self.judge("p-1-v1")
        out = self.judge("p-1-v2", revision=True)
        self.assertEqual((out["verdict"], out["fixes"], out["calls_left"]), ("fail", [], 0))
        fix_round = self.judge("p-1-v3")
        self.assertEqual(fix_round["verdict"], "budget-spent")
        self.assertIn("revision", fix_round["reason"])
        self.assertEqual(fix_round["calls_left"], 0)
        second = self.judge("p-1-v4", revision=True)
        self.assertEqual((second["verdict"], second["fixes"]), ("fail", []))
        self.assertEqual(self.judge("p-1-v4", revision=True)["verdict"], "budget-spent")
        self.assertEqual(len(self.model_calls()), 3)
        self.assertEqual(self.piece_state()["judge"]["revision_calls"], 2)

    def test_fix_on_a_placeholder_maps_back_to_the_marker(self) -> None:
        self.piece(["We meet on [the date] at the porch. " + words(40, 3)])
        self.script_responses([{"fixture": "judge", "structured_output": scores(70, 20, 80, [
            {"phrase": "meet on soon at the porch", "problem": "vague"},
            {"phrase": "meeting soon by the porch", "problem": "paraphrased"},
            {"phrase": "at the porch", "problem": "plain"}])}])
        out = self.judge("p-1-v1")
        self.assertEqual([f["phrase"] for f in out["fixes"]], ["meet on [the date] at the porch", "at the porch"])
        stored = self.piece_state()["judge"]["rounds"][0]["judges"][0]["fixes"]
        self.assertEqual(stored, out["fixes"])

    def test_calls_are_booked_before_they_run(self) -> None:
        self.piece([DRAFT])
        seen = []
        real = judging.run_calls

        def spy(*args: Any) -> Any:
            seen.append(self.piece_state()["judge"]["calls"])
            return real(*args)

        self.script_responses([VALID_PASS])
        with mock.patch.object(judging, "run_calls", side_effect=spy):
            self.judge("p-1-v1")
        self.assertEqual(seen, [1])
        self.assertEqual(self.piece_state()["judge"]["calls"], 1)

    def test_folder_error_skips_without_spending(self) -> None:
        self.piece([DRAFT])
        with mock.patch.object(runner, "fresh_dir", side_effect=OSError(13, "Permission denied")):
            out = self.judge("p-1-v1")
        self.assertEqual(out["verdict"], "skipped")
        self.assertIn("Permission denied", out["reason"])
        self.assertEqual(self.piece_state()["judge"]["calls"], 0)
        self.assertEqual(self.model_calls(), [])

    def test_best_version_is_the_lowest_gap(self) -> None:
        self.piece([DRAFT, DRAFT + " Two."])
        self.script_responses([gap_response(30), gap_response(40)])
        self.judge("p-1-v1")
        out = self.judge("p-1-v2")
        self.assertEqual((out["gap"], out["best_version"]), (40.0, "p-1-v1"))
        self.assertEqual(self.piece_state()["judge"]["best"], "p-1-v1")

    def test_lineup_is_reused_and_the_excerpt_follows_fixes(self) -> None:
        paras = [words(300, i, f"PARA{i}") for i in range(4)]
        first = "\n\n".join(paras)
        self.piece([first])
        self.script_responses([VALID_FAIL, VALID_FAIL])
        self.judge("p-1-v1")
        state = self.piece_state()
        lineup = state["lineup"]
        self.assertEqual(lineup["excerpt"], {"version": "p-1-v1", "start": 0, "end": len(paras[0]) + len(paras[1]) + 2})
        # a new sample nearer the draft's length must not change the human control
        self.sample("s-better", words(1000, 9, "BETTERFIT"))
        fixed = first.replace(paras[1][:20], "Fixed phrase here " + paras[1][:20], 1)
        v2 = self.add_version("p-1", fixed)
        self.judge(v2)
        state = self.piece_state()
        self.assertEqual(state["lineup"]["human_control"]["id"], "s-mid")
        self.assertEqual(state["lineup"]["excerpt"]["end"], lineup["excerpt"]["end"] + len("Fixed phrase here "))
        prompts = [c["stdin"] for c in self.model_calls()]
        self.assertIn("Fixed phrase here", prompts[1])
        self.assertNotIn("PARA2", prompts[1])
        self.assertNotIn("BETTERFIT", prompts[1])
        human = [p for p in prompts if "MIDHUMAN" in p]
        self.assertEqual(len(human), 2)

    def test_revision_repicks_the_excerpt_toward_what_changed(self) -> None:
        paras = [words(300, i, f"PARA{i}") for i in range(4)]
        self.piece(["\n\n".join(paras)])
        self.script_responses([VALID_FAIL, VALID_FAIL])
        self.judge("p-1-v1")
        revised = "\n\n".join(paras[:3] + ["REWROTE " + paras[3]])
        v2 = self.add_version("p-1", revised)
        self.judge(v2, revision=True)
        prompt = self.model_calls()[1]["stdin"]
        self.assertIn("REWROTE", prompt)
        self.assertNotIn("PARA0", prompt)

    def test_refine_excerpt_prefers_rewritten_spans(self) -> None:
        paras = [words(300, i, f"PARA{i}") for i in range(4)]
        original = "\n\n".join(paras)
        rewritten = "\n\n".join(paras[:2] + ["CHANGED " + paras[2], paras[3]])
        self.piece([rewritten], posture="refine", refine_input=original)
        self.script_responses([VALID_FAIL])
        self.judge("p-1-v1")
        prompt = self.model_calls()[0]["stdin"]
        self.assertIn("CHANGED", prompt)
        self.assertNotIn("PARA0", prompt)

    def test_unknown_version(self) -> None:
        self.piece([DRAFT])
        result = self.run_script("judge.sh", "judge", "--piece", "p-1", "--version", "p-1-v9",
                                 "--profile", str(self.profile))
        self.assert_error(result, "not-found")

    def test_cli_round_trip(self) -> None:
        self.piece([DRAFT])
        self.script_responses([VALID_PASS])
        out = self.assert_ok(self.run_script("judge.sh", "judge", "--piece", "p-1", "--version", "p-1-v1",
                                             "--profile", str(self.profile)))
        self.assertIn(out["verdict"], ("pass", "fail", "invalid"))
        self.assertEqual(set(out), {"ok", "verdict", "gap", "round", "valid", "calls_left", "fixes",
                                    "best_version", "reason"})
        json.dumps(out)


SLEEPER = """#!/bin/sh
case "$*" in *--version*) echo "2.1.345 (Claude Code)"; exit 0;; esac
echo "$$ $(pwd)" > {marker}
exec sleep 60
"""


class InterruptTest(JudgeCase):
    def test_timeout_is_short(self) -> None:
        self.assertEqual(config.CALL_TIMEOUT, 120)

    def test_sigterm_stops_calls_cleans_up_and_prints_one_line(self) -> None:
        self.standard_profile()
        self.piece([DRAFT])
        marker = self.root / "sleeper.txt"
        sleeper = self.root / "bin" / "sleeper"
        sleeper.write_text(SLEEPER.format(marker=marker))
        sleeper.chmod(0o755)
        env = {**self.env, "GOODER_CLAUDE": str(sleeper)}
        proc = subprocess.Popen([str(SCRIPTS / "judge.sh"), "judge", "--piece", "p-1", "--version", "p-1-v1",
                                 "--profile", str(self.profile)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, env=env, cwd=self.project)
        deadline = time.time() + 20
        while not (marker.exists() and marker.read_text().strip()) and time.time() < deadline:
            time.sleep(0.05)
        pid_text, cwd = marker.read_text().split(maxsplit=1)
        proc.send_signal(signal.SIGTERM)
        stdout, _ = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 1)
        lines = stdout.strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["error"]["code"], "interrupted")
        self.assertFalse(os.path.exists(cwd.strip()))
        self.assertEqual(self.piece_state()["judge"]["calls"], 1)
        deadline = time.time() + 5
        while time.time() < deadline:
            try:
                os.kill(int(pid_text), 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            self.fail("the call's process is still running")
