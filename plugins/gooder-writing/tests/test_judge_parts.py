"""The judge module's pure parts: scoring, excerpts, control cuts, placeholders, masking, commands."""
import json
import os
import unittest
from unittest import mock

from tests.judge_support import words

from gooder.judge import config, lineup, runner, scoring
from gooder.judge.masking import Masker, find_names
from gooder.textutil import word_count


class ScoringTest(unittest.TestCase):
    def test_validity_gap_and_verdict(self) -> None:
        valid, gap, verdict = scoring.score_round([
            {"draft": 40, "human": 20, "negative": 80},
            {"draft": 30, "human": 20, "negative": 39},
            {"draft": 25, "human": 20, "negative": 40},
        ])
        self.assertEqual(valid, [True, False, True])
        self.assertEqual((gap, verdict), (12.5, "pass"))

    def test_threshold_edges(self) -> None:
        self.assertEqual(scoring.score_round([{"draft": 35, "human": 20, "negative": 40}])[1:], (15.0, "pass"))
        self.assertEqual(scoring.score_round([{"draft": 36, "human": 20, "negative": 40}])[2], "fail")
        self.assertEqual(scoring.score_round([{"draft": 0, "human": 20, "negative": 39}])[1:], (None, "invalid"))
        self.assertEqual(scoring.score_round([]), ([], None, "invalid"))

    def test_budget_constants(self) -> None:
        self.assertEqual((config.max_calls("standard"), config.max_calls("extended")), (3, 5))
        self.assertEqual((config.JUDGE_MODEL, config.PROBE_MODEL), ("sonnet", "haiku"))


class ExcerptTest(unittest.TestCase):
    def test_short_text_is_judged_whole(self) -> None:
        text = words(100)
        self.assertEqual(lineup.pick_excerpt(text, 800), (0, len(text)))

    def test_whole_paragraphs_within_the_cap(self) -> None:
        paras = [words(300, i, f"P{i}") for i in range(4)]
        text = "\n\n".join(paras)
        start, end = lineup.pick_excerpt(text, 800)
        self.assertEqual(text[start:end], "\n\n".join(paras[:2]))
        self.assertLessEqual(word_count(text[start:end]), 800)

    def test_prefers_changed_spans(self) -> None:
        paras = [words(300, i, f"P{i}") for i in range(4)]
        text = "\n\n".join(paras)
        at = text.index("P3")
        start, end = lineup.pick_excerpt(text, 800, [(at, at + 5)])
        self.assertTrue(text[start:end].startswith("P2"))
        self.assertTrue(text[start:end].endswith(paras[3]))

    def test_one_huge_paragraph_is_cut_at_a_sentence(self) -> None:
        text = words(2000, 1)
        start, end = lineup.pick_excerpt(text, 800)
        self.assertEqual(start, 0)
        self.assertTrue(text[start:end].endswith("."))
        self.assertLessEqual(word_count(text[start:end]), 800)
        self.assertGreater(word_count(text[start:end]), 400)

    def test_relocate(self) -> None:
        old = "AAA\n\nBBB CCC\n\nDDD"
        span = (5, 12)
        new = "AAA\n\nBBB new CCC\n\nDDD"
        self.assertEqual(lineup.relocate(old, span, new), (5, 16))
        self.assertIsNone(lineup.relocate(old, span, "AAX\n\nBBB\n\nDDD"))

    def test_changed_spans(self) -> None:
        old = "one two three four five"
        new = "one two THREE four five six"
        spans = lineup.changed_spans(old, new)
        self.assertEqual([new[s:e] for s, e in spans], ["THREE", "six"])


class ControlCutTest(unittest.TestCase):
    def test_nearest_paragraph_boundary(self) -> None:
        paras = [words(100, i, f"Q{i}") for i in range(5)]
        text = "\n\n".join(paras)
        self.assertEqual(lineup.cut_to_length(text, 230), "\n\n".join(paras[:2]))
        self.assertEqual(lineup.cut_to_length(text, 260), "\n\n".join(paras[:3]))
        self.assertEqual(lineup.cut_to_length(text, 5000), text)

    def test_long_first_paragraph_is_cut(self) -> None:
        text = words(900, 2)
        cut = lineup.cut_to_length(text, 200)
        self.assertLessEqual(word_count(cut), 200)
        self.assertGreater(word_count(cut), 100)


class PlaceholderTest(unittest.TestCase):
    def test_markers_become_neutral_phrases(self) -> None:
        text = "See you [meeting date] at [the cafe address]; ask [manager's name] about [budget figure]."
        self.assertEqual(lineup.replace_placeholders(text), "See you soon at there; ask them about a few.")

    def test_links_and_checkboxes_stay(self) -> None:
        text = "Read [the guide](https://example.com) and tick [ ] or [x]. Then [something else]."
        self.assertEqual(lineup.replace_placeholders(text),
                         "Read [the guide](https://example.com) and tick [ ] or [x]. Then the details.")


class MaskingTest(unittest.TestCase):
    def test_consistent_placeholders_across_samples(self) -> None:
        masker = Masker()
        draft, human, negative = masker.mask_all([
            "Hi Sam,\n\nMail ada@example.com or call 555-123-4567. See https://example.com/a.\n\nThanks,\nGus",
            "Dear Ms. Rivera Lopez, I spoke with Sam about it. Email ada@example.com.",
            "Visit www.example.org/x, then tell Jordan Banks.",
        ])
        self.assertNotIn("ada@example.com", draft + human)
        self.assertEqual(draft.count("[email 1]") + human.count("[email 1]"), 2)
        self.assertIn("[phone 1]", draft)
        self.assertIn("[link 1].", draft)
        self.assertNotIn("Sam", draft + human)
        self.assertNotIn("Gus", draft)
        self.assertNotIn("Rivera Lopez", human)
        self.assertNotIn("Jordan Banks", negative)
        self.assertNotIn("www.example.org", negative)
        for placeholder, value in masker.mapping:
            self.assertEqual(masker.unmask(f"x {placeholder} y"), f"x {value} y")

    def test_ordinary_capitals_are_left_alone(self) -> None:
        self.assertEqual(find_names("Hi all,\n\nOn Monday we met. I think Tuesday works."), [])
        self.assertEqual(find_names("Hey team, the plan holds."), [])


class CommandTest(unittest.TestCase):
    def spec(self, **kw: object) -> runner.Spec:
        return runner.Spec(system_prompt="sys", schema={"type": "object"}, prompt="hi", model="haiku",
                           disabled_plugins=["a@b"], **kw)  # type: ignore[arg-type]

    def test_judge_command(self) -> None:
        with mock.patch.dict(os.environ, {"GOODER_CLAUDE": "claude"}):
            argv = self.spec().argv()
        self.assertEqual(argv[:3], ["claude", "-p", "--safe-mode"])
        self.assertEqual(json.loads(argv[argv.index("--settings") + 1]),
                         {"disableAllHooks": True, "enabledPlugins": {"a@b": False}})
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        self.assertEqual(argv[argv.index("--mcp-config") + 1], '{"mcpServers":{}}')

    def test_preflight_joins_list_values(self) -> None:
        with mock.patch.dict(os.environ, {"GOODER_CLAUDE": "claude"}):
            argv = self.spec(disallowed_tools=["Bash"]).preflight_argv()
        self.assertNotIn("-p", argv)
        self.assertIn("--tools=", argv)
        self.assertIn("--disallowedTools=mcp__*,Bash", argv)
        self.assertIn('--mcp-config={"mcpServers":{}}', argv)
        self.assertEqual(argv[argv.index("--model") + 1], "haiku")
        self.assertEqual(argv[-3:], ["auth", "status", "--json"])

    def test_call_folder_avoids_claude_session_temp(self) -> None:
        with mock.patch.dict(os.environ, {"TMPDIR": "/private/tmp/claude-501/s/abc"}):
            self.assertEqual(runner.call_root(), "/tmp")
        with mock.patch.dict(os.environ, {"TMPDIR": "/var/folders/x/T"}):
            self.assertEqual(runner.call_root(), "/var/folders/x/T")


if __name__ == "__main__":
    unittest.main()
