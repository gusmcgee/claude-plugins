import json
import unittest
from typing import Any, Dict, List, Optional

from tests.support.harness import GWTestCase
from tests.support.sample_fixtures import prose
from gooder import frontmatter, style, textutil

# Made-up text. GARDEN is exactly 75 words, so every 150-word window over repeated GARDEN paragraphs
# measures the same, which makes the ranges predictable.
GARDEN = (
    "I don't think the garden needs more water this week, and it's been raining since Tuesday. "
    "Maybe the tomatoes will split again? I'm actually not worried about them. The beans are really "
    "doing well, so we'll pick some on Friday. My neighbor Ruth says the soil is too sandy here, but I "
    "can't tell the difference yet. We're going to try the new compost next spring and see what "
    "happens with the peppers and squash."
)
REPORT = (
    "The committee did not approve the budget. It is unclear when they will meet again; the deadline "
    "is not fixed. We are waiting for the treasurer, and it is not clear why the vote was not held."
)
EMAIL = (
    "Hi Sam,\n\nPerhaps we could meet on Thursday! I do not have the report yet, but it is nearly "
    "done.\n\nThanks,\nG"
)
AVOID: Dict[str, Any] = {
    "base": [
        {"phrase": "circle back", "qualifier": None},
        {"phrase": "touch base", "qualifier": {"audience": "superior"}},
        {"phrase": "cheers", "qualifier": None, "lift": True},
    ],
    "presets": {
        "email": [
            {"phrase": "per my last email", "qualifier": None},
            {"phrase": "circle back", "qualifier": {"audience": "friend"}, "lift": True},
            {"phrase": "hey", "qualifier": {"audience": "superior", "register": "formal"}},
        ],
        "essay": [{"phrase": "cheers", "qualifier": None}],
    },
}
ASSISTED = "Basically the plan is extremely simple \u2014 we wait."


def paragraphs(n: int, text: str = GARDEN) -> str:
    return "\n\n".join([text] * n)


class StyleGuardTest(GWTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.add_sample("e1", paragraphs(5), genre="essay")
        self.add_sample("e2", paragraphs(5), genre="essay")
        self.add_sample("e3", paragraphs(5), genre="essay")
        self.add_sample("e4", paragraphs(2, GARDEN.replace("actually", "honestly")), genre="essay",
                        refine_only=True)
        self.add_sample("e5", ASSISTED * 3, genre="essay", provenance="assisted")
        self.add_sample("m1", EMAIL, genre="email")
        self.add_sample("m2", EMAIL, genre="email")
        for i in range(3):
            self.add_sample(f"r{i}", REPORT, genre="report")
        self.write("presets.md", "\n".join([
            "# Presets", "",
            "## Essays", '- id: "essay"', '- cells: ["essay"]', "",
            "## Email", '- id: "email"', '- cells: ["email"]', "",
            "## Reports", '- id: "report"', '- cells: ["report"]', "",
        ]), base=self.profile)
        self.write("style.json", json.dumps({"version": 1, "corpus": {}, "presets": {}, "avoid": AVOID}),
                   base=self.profile)

    def add_sample(self, sid: str, body: str, genre: str, provenance: str = "original",
                   refine_only: Optional[bool] = None) -> None:
        meta: Dict[str, Any] = {"id": sid, "date": None, "provenance": provenance, "source": "notes",
                                "converts": False, "register": "neutral", "audience": "peer",
                                "length": "medium", "genre": genre, "why": "test"}
        if refine_only is not None:
            meta["refine_only"] = refine_only
        self.write(f"samples/{sid}.md", frontmatter.dump(meta, body), base=self.profile)

    def compute(self) -> Dict[str, Any]:
        return self.assert_ok(self.run_script("style_guard.py", "compute", "--profile", str(self.profile)))

    def style_json(self) -> Dict[str, Any]:
        return json.loads((self.profile / "style.json").read_text())

    def check(self, text: str, source: str, *request: str) -> Dict[str, Any]:
        path = self.write("draft.md", text)
        return self.assert_ok(self.run_script("style_guard.py", "check", "--profile", str(self.profile),
                                              "--text", str(path), "--source", source, *request))

    def fixes(self, text: str, source: str, fixes: List[Dict[str, str]], *request: str) -> Dict[str, Any]:
        path = self.write("draft.md", text)
        fixes_path = self.write("fixes.json", json.dumps(fixes))
        return self.assert_ok(self.run_script("style_guard.py", "fixes", "--profile", str(self.profile),
                                              "--text", str(path), "--source", source,
                                              "--fixes", str(fixes_path), *request))

    def one(self, text: str, source: str, phrase: str, replacement: str, *request: str) -> Optional[str]:
        """The rule a single fix is rejected for, or None when it's accepted."""
        out = self.fixes(text, source, [{"phrase": phrase, "replacement": replacement}], *request)
        if out["accepted"] == [0]:
            return None
        return out["rejected"][0]["rule"]

    # compute

    def test_text_or_fixes_from_stdin(self) -> None:
        self.compute()
        text = "We should circle back on the garden plan next week."
        draft = self.write("draft.md", text)
        fixes = json.dumps([{"phrase": "plan", "replacement": "circle back"},
                            {"phrase": "next week", "replacement": "soon"}])
        fixes_path = self.write("fixes.json", fixes)
        base = ["--profile", str(self.profile), "--source", "essay"]
        hits = self.assert_ok(self.run_script("style_guard.py", "check", *base, "--text", "-", stdin=text))
        self.assertEqual([h["phrase"] for h in hits["avoid_hits"]], ["circle back"])
        for args, stdin in ((["--text", "-", "--fixes", str(fixes_path)], text),
                            (["--text", str(draft), "--fixes", "-"], fixes)):
            out = self.assert_ok(self.run_script("style_guard.py", "fixes", *base, *args, stdin=stdin))
            self.assertEqual(out["accepted"], [1])
        both = self.run_script("style_guard.py", "fixes", *base, "--text", "-", "--fixes", "-", stdin=text)
        self.assertEqual(both.code, 2)

    def test_compute_writes_style_json(self) -> None:
        out = self.compute()
        self.assertEqual(out["presets"], ["essay", "email", "report"])
        # 3 samples of 5 paragraphs give 4 windows each, the refine_only one gives 1; the assisted
        # sample and the short ones give none.
        self.assertEqual(out["windows"], {"corpus": 13, "essay": 13, "email": 0, "report": 0})
        data = self.style_json()
        self.assertEqual(data["version"], 1)
        essay = data["presets"]["essay"]
        self.assertFalse(essay["thin"])
        self.assertTrue(data["presets"]["email"]["thin"])
        self.assertFalse(data["presets"]["report"]["thin"])
        self.assertEqual(essay["contraction_habit"], "contracted")
        self.assertEqual(data["presets"]["report"]["contraction_habit"], "expanded")
        self.assertIsNone(data["presets"]["email"]["contraction_habit"])  # 4 spots: too few to call
        self.assertEqual(essay["vocab"]["fillers"], ["actually", "honestly"])
        self.assertEqual(essay["vocab"]["intensifiers"], ["really"])
        self.assertEqual(essay["vocab"]["hedges"], ["maybe"])
        self.assertEqual(essay["vocab"]["punct"], ["comma", "period", "question"])
        self.assertIn("perhaps", data["corpus"]["vocab"]["hedges"])
        self.assertNotIn("basically", data["corpus"]["vocab"]["fillers"])
        self.assertEqual(essay["ranges"]["paragraph_length"], [75, 75])
        self.assertEqual(essay["ranges"]["sentence_length"], [12.5, 12.5])
        self.assertIsNone(data["presets"]["email"]["ranges"])
        self.assertEqual(data["avoid"], AVOID)

    def test_compute_without_style_json_starts_an_empty_avoid_block(self) -> None:
        (self.profile / "style.json").unlink()
        self.compute()
        self.assertEqual(self.style_json()["avoid"], {"base": [], "presets": {}})

    def test_compute_needs_a_profile(self) -> None:
        self.assert_error(self.run_script("style_guard.py", "compute", "--profile", str(self.root / "nope")),
                          "no-profile")

    # check

    def test_check_in_range_long_draft_has_no_hints(self) -> None:
        self.compute()
        self.assertEqual(self.check(paragraphs(2), "essay"), {"ok": True, "words": 150, "hints": [], "avoid_hits": []})

    def test_check_reports_out_of_range_features(self) -> None:
        self.compute()
        draft = ("We walked to the market and back, " * 40).strip() + "."
        out = self.check(draft, "essay")
        features = {h["feature"] for h in out["hints"]}
        self.assertIn("sentence_length", features)
        self.assertIn("punct_per_1000.comma", features)
        hint = next(h for h in out["hints"] if h["feature"] == "sentence_length")
        self.assertEqual(hint["range"], [12.5, 12.5])
        self.assertGreater(hint["value"], 200)

    def test_short_drafts_skip_ranges(self) -> None:
        self.compute()
        draft = ("We walked to the market and back, " * 15).strip() + "."
        self.assertLess(textutil.word_count(draft), 150)
        self.assertEqual(self.check(draft, "essay")["hints"], [])

    def test_thin_preset_takes_corpus_ranges(self) -> None:
        self.compute()
        draft = ("We walked to the market and back, " * 40).strip() + "."
        self.assertTrue(self.check(draft, "email")["hints"])

    def test_check_reports_avoid_hits_with_sentence(self) -> None:
        self.compute()
        draft = "Thanks for the notes. Let's circle back on Monday.\n\nPer my last email, the room is booked."
        self.assertEqual(self.check(draft, "corpus")["avoid_hits"],
                         [{"phrase": "circle back", "sentence": "Let's circle back on Monday."}])
        hits = self.check(draft, "email")["avoid_hits"]
        self.assertEqual([h["phrase"] for h in hits], ["circle back", "per my last email"])
        self.assertEqual(hits[1]["sentence"], "Per my last email, the room is booked.")

    def test_preset_avoid_items_with_corpus_vocabulary(self) -> None:
        self.compute()
        draft = "Per my last email, the room is booked. Basically it is done."
        hits = self.check(draft, "corpus", "--preset", "email")["avoid_hits"]
        self.assertEqual([h["phrase"] for h in hits], ["per my last email"])
        circle = "Let's circle back on Monday."
        self.assertEqual(self.check(circle, "corpus", "--preset", "email", "--audience", "friend")["avoid_hits"], [])
        fixes = [{"phrase": "booked", "replacement": "booked, per my last email"},
                 {"phrase": "done", "replacement": "basically done"}]
        self.assertEqual(self.fixes(draft, "corpus", fixes)["accepted"], [0])
        out = self.fixes(draft, "corpus", fixes, "--preset", "email")
        self.assertEqual(out["rejected"], [{"index": 0, "rule": "avoid"}, {"index": 1, "rule": "filler"}])

    def test_preset_missing_from_style_json_uses_corpus(self) -> None:
        self.compute()
        self.assertIsNone(self.one(GARDEN, "poems", "Maybe the", "Perhaps the"))
        self.assertEqual(self.one(GARDEN, "poems", "I'm actually not", "I'm basically not"), "filler")

    def test_check_without_style_json(self) -> None:
        (self.profile / "style.json").unlink()
        path = self.write("draft.md", "Hello there.")
        self.assert_error(self.run_script("style_guard.py", "check", "--profile", str(self.profile),
                                          "--text", str(path), "--source", "corpus"), "not-found")

    # fixes: one rule at a time

    def test_each_rejection_rule(self) -> None:
        self.compute()
        cases = [
            ("filler", "essay", "I'm actually not worried", "I'm basically not worried"),
            ("intensifier", "essay", "doing well", "doing extremely well"),
            ("hedge", "essay", "The beans are", "Perhaps the beans are"),
            ("punct", "essay", "split again?", "split again!"),
            ("punct", "essay", "too sandy here, but", "too sandy here; but"),
            ("punct", "essay", "this week, and", "this week \u2014 and"),
            ("avoid", "essay", "see what happens", "circle back and see what happens"),
            ("contraction", "essay", "I don't think", "I do not think"),
            ("contraction", "report", "It is unclear", "It's unclear"),
            ("not-found", "essay", "purple elephants", "grey elephants"),
            ("ambiguous", "essay", "the", "a"),
        ]
        for rule, source, phrase, replacement in cases:
            text = REPORT if source == "report" else GARDEN
            with self.subTest(rule=rule, phrase=phrase):
                self.assertEqual(self.one(text, source, phrase, replacement), rule)

    def test_avoid_list_applies_at_any_length_and_per_preset(self) -> None:
        self.compute()
        self.assertEqual(self.one("See you soon.", "email", "See you soon.", "Per my last email, see you."),
                         "avoid")
        self.assertIsNone(self.one("See you soon.", "corpus", "See you soon.", "Per my last email, see you."))

    def test_qualified_avoid_applies_only_to_matching_requests(self) -> None:
        self.compute()
        draft = "Let's touch base soon."
        self.assertEqual(self.check(draft, "corpus")["avoid_hits"], [])
        self.assertEqual(self.check(draft, "corpus", "--audience", "friend")["avoid_hits"], [])
        self.assertEqual(self.check(draft, "corpus", "--audience", "superior")["avoid_hits"],
                         [{"phrase": "touch base", "sentence": "Let's touch base soon."}])
        # Every key of a qualifier has to match.
        fix = ("See you.", "Hey, see you.")
        self.assertIsNone(self.one("See you.", "email", *fix, "--audience", "superior"))
        self.assertEqual(self.one("See you.", "email", *fix, "--audience", "superior", "--register", "formal"),
                         "avoid")

    def test_lift_cancels_avoid_at_its_scope_or_broader(self) -> None:
        self.compute()
        fix = ("See you.", "Let's circle back.")
        self.assertEqual(self.one("See you.", "email", *fix), "avoid")
        self.assertIsNone(self.one("See you.", "email", *fix, "--audience", "friend"))
        self.assertEqual(self.one("See you.", "corpus", *fix, "--audience", "friend"), "avoid")
        # A base lift doesn't cancel a preset's own avoid.
        self.assertEqual(self.one("See you.", "essay", "See you.", "Cheers."), "avoid")

    def test_neutral_fix_passes(self) -> None:
        self.compute()
        out = self.fixes(GARDEN, "essay", [
            {"phrase": "Maybe the tomatoes", "replacement": "Maybe the plums"},
            {"phrase": "doing well", "replacement": "really doing fine"},
            {"phrase": "I'm actually not", "replacement": "I'm honestly not"},
        ])
        self.assertEqual(out, {"ok": True, "accepted": [0, 1, 2], "rejected": [], "range_log": []})

    def test_refine_only_originals_count_and_assisted_do_not(self) -> None:
        self.compute()
        self.assertIsNone(self.one(GARDEN, "corpus", "I'm actually not", "I'm honestly not"))
        self.assertEqual(self.one(GARDEN, "corpus", "I'm actually not", "I'm basically not"), "filler")

    def test_thin_preset_falls_back_to_corpus(self) -> None:
        self.compute()
        # The email samples never say "maybe", but the corpus does; email is thin, so it uses the corpus.
        self.assertIsNone(self.one(EMAIL, "email", "Perhaps we could", "Maybe we could"))
        # Its own 4 spots set no habit, the corpus's contracted habit applies.
        self.assertEqual(self.one("We won't go.", "email", "won't", "will not"), "contraction")
        # A non-thin preset uses its own sets: essays never say "perhaps", though the corpus does.
        self.assertEqual(self.one(GARDEN, "essay", "Maybe the", "Perhaps the"), "hedge")
        self.assertIsNone(self.one(GARDEN, "corpus", "Maybe the", "Perhaps the"))

    # fixes: together

    def test_order_independence(self) -> None:
        self.compute()
        fixes = [
            {"phrase": "Maybe the tomatoes", "replacement": "Maybe the plums"},
            {"phrase": "I don't think", "replacement": "I do not think"},
            {"phrase": "doing well", "replacement": "doing extremely well"},
            {"phrase": "next spring", "replacement": "next autumn"},
            {"phrase": "split again?", "replacement": "split again!"},
            {"phrase": "the", "replacement": "a"},
        ]

        def outcome(items: List[Dict[str, str]]) -> Any:
            out = self.fixes(GARDEN, "essay", items)
            accepted = sorted((items[i]["phrase"], items[i]["replacement"]) for i in out["accepted"])
            rejected = sorted((items[r["index"]]["phrase"], r["rule"]) for r in out["rejected"])
            return accepted, rejected

        forward = outcome(fixes)
        self.assertEqual(forward, outcome(list(reversed(fixes))))
        self.assertEqual(forward, outcome(fixes[3:] + fixes[:3]))
        self.assertEqual(forward[0], [("Maybe the tomatoes", "Maybe the plums"), ("next spring", "next autumn")])

    def test_accepted_set_together_drops_largest_shift_first(self) -> None:
        self.compute()
        text = "We should loop around soon."
        fixes = [
            {"phrase": "loop", "replacement": "circle"},
            {"phrase": "around soon", "replacement": "back soon"},
        ]
        for items in (fixes, list(reversed(fixes))):
            out = self.fixes(text, "corpus", items)
            kept = [items[i]["phrase"] for i in out["accepted"]]
            dropped = [(items[r["index"]]["phrase"], r["rule"]) for r in out["rejected"]]
            self.assertEqual(kept, ["loop"])
            self.assertEqual(dropped, [("around soon", "together")])

    def test_overlapping_fixes_keep_the_smaller(self) -> None:
        self.compute()
        out = self.fixes(GARDEN, "essay", [
            {"phrase": "new compost next spring", "replacement": "old compost next autumn"},
            {"phrase": "compost", "replacement": "mulch"},
        ])
        self.assertEqual(out["accepted"], [1])
        self.assertEqual(out["rejected"], [{"index": 0, "rule": "overlap"}])

    # fixes: range log

    def test_range_log_for_accepted_fix_out_of_range(self) -> None:
        self.compute()
        fix = {"phrase": "it's been raining since", "replacement": "it's been raining, on and off, since"}
        draft = GARDEN + "\n\n" + GARDEN.replace("raining", "drizzling")
        out = self.fixes(draft, "essay", [fix])
        self.assertEqual(out["accepted"], [0])
        self.assertEqual(len(out["range_log"]), 1)
        entry = out["range_log"][0]
        self.assertEqual((entry["index"], entry["phrase"], entry["source"]), (0, fix["phrase"], "essay"))
        comma = next(f for f in entry["features"] if f["feature"] == "punct_per_1000.comma")
        self.assertEqual(comma["range"], [40.0, 40.0])
        self.assertGreater(comma["after"], comma["before"])

    def test_range_log_appends_to_the_piece(self) -> None:
        self.compute()
        earlier = {"index": 2, "phrase": "a", "replacement": "b", "source": "essay", "features": []}
        state = self.write("drafts/p-1/state.json", json.dumps({"id": "p-1", "range_log": [earlier]}),
                           base=self.profile)
        fix = {"phrase": "it's been raining since", "replacement": "it's been raining, on and off, since"}
        draft = GARDEN + "\n\n" + GARDEN.replace("raining", "drizzling")
        out = self.fixes(draft, "essay", [fix], "--piece", "p-1")
        self.assertEqual(json.loads(state.read_text())["range_log"], [earlier] + out["range_log"])
        self.fixes(GARDEN, "essay", [fix], "--piece", "p-1")
        self.assertEqual(len(json.loads(state.read_text())["range_log"]), 2)
        path, fixes_path = self.write("draft.md", draft), self.write("fixes.json", json.dumps([fix]))
        self.assert_error(self.run_script("style_guard.py", "fixes", "--profile", str(self.profile), "--text",
                                          str(path), "--source", "essay", "--fixes", str(fixes_path),
                                          "--piece", "p-gone"), "not-found")

    def test_short_draft_logs_no_ranges(self) -> None:
        self.compute()
        fix = {"phrase": "it's been raining since", "replacement": "it's been raining, on and off, since"}
        self.assertEqual(self.fixes(GARDEN, "essay", [fix])["range_log"], [])

    def test_bad_fixes_file(self) -> None:
        self.compute()
        path = self.write("draft.md", GARDEN)
        bad = self.write("fixes.json", json.dumps([{"phrase": "x"}]))
        self.assert_error(self.run_script("style_guard.py", "fixes", "--profile", str(self.profile),
                                          "--text", str(path), "--source", "essay", "--fixes", str(bad)),
                          "invalid-file")


class ParagraphLengthTest(unittest.TestCase):
    def test_greeting_and_sign_off_lines_dont_count(self) -> None:
        body = "\n\n".join(" ".join(prose(60, seed).split()) for seed in range(1, 4))
        email = f"Hi Rosa,\n\n{body}\n\nBest,\nSam\n"
        self.assertEqual(style.draft_features(email)["paragraph_length"], 60)

    def test_a_window_of_only_short_paragraphs_still_counts_them(self) -> None:
        lines = "\n\n".join("Sounds good." if i % 2 else "See you then." for i in range(60))
        self.assertEqual(style.draft_features(lines)["paragraph_length"], 2.5)


class MeasureTest(unittest.TestCase):
    def test_contractions(self) -> None:
        self.assertEqual(style.contraction_counts("I don\u2019t know. It's fine, isn't it?"), (3, 0))
        self.assertEqual(style.contraction_counts("I do not know. It is fine. Yes, I am."), (0, 2))
        self.assertEqual(style.contraction_counts("It is not here."), (0, 1))

    def test_phrases_match_whole_words(self) -> None:
        self.assertEqual(style.count_phrase("Justin just left. JUST now.", "just"), 2)
        self.assertEqual(style.count_phrase("I  think\nso, i think", "i think"), 2)

    def test_habit(self) -> None:
        self.assertEqual(style.habit(7, 3), "contracted")
        self.assertEqual(style.habit(3, 7), "expanded")
        self.assertIsNone(style.habit(6, 4))
        self.assertIsNone(style.habit(4, 0))

    def test_percentile(self) -> None:
        self.assertEqual(style.percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], 0.1), 2)
        self.assertAlmostEqual(style.percentile(list(range(10)), 0.9), 8.1)


if __name__ == "__main__":
    unittest.main()


class AvoidPrecedenceTest(unittest.TestCase):
    def test_follows_voice_precedence(self) -> None:
        from gooder.style import resolve_avoid

        block = {
            "base": [{"phrase": "circle back", "qualifier": {"audience": "friend"}, "at": "2026-01-01T00:00:00Z",
                      "lift": True}],
            "presets": {"email": [{"phrase": "circle back", "qualifier": None, "at": "2026-02-01T00:00:00Z"},
                                  {"phrase": "Hey", "qualifier": {"genre": "Emails"}, "at": "2026-01-01T00:00:00Z"}]},
        }
        friend = resolve_avoid(block, "email", {"audience": "friend", "genre": "email"})
        boss = resolve_avoid(block, "email", {"audience": "superior", "genre": "email"})
        self.assertNotIn("circle back", friend)
        self.assertIn("circle back", boss)
        self.assertIn("Hey", boss)
        self.assertEqual(resolve_avoid(block, "corpus", {}), [])
