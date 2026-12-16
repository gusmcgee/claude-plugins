import json
import random
import time
import unittest
from typing import List

from tests.support.harness import GWTestCase
from gooder import charset
from gooder.formats import Charset

EM = "\u2014"
LDQ, RDQ = "\u201c", "\u201d"
LSQ, RSQ = "\u2018", "\u2019"
ELLIPSIS = "\u2026"
NBSP = "\u00a0"

TEMPLATE: Charset = {"banned": [EM, LDQ, RDQ, LSQ, RSQ, ELLIPSIS, NBSP], "warned": [], "exempt_quoted": True}


class SentenceTest(unittest.TestCase):
    def index(self, text: str, needle: str) -> int:
        return charset.sentence_index(charset.sentence_starts(text), text.index(needle))

    def test_terminal_punctuation(self) -> None:
        text = "First one. Second one? Third one! Fourth."
        self.assertEqual([self.index(text, w) for w in ("First", "Second", "Third", "Fourth")], [1, 2, 3, 4])

    def test_abbreviations_and_initials_do_not_split(self) -> None:
        text = "We met Dr. Patel and J. Ortiz, e.g. at lunch. Then we left."
        self.assertEqual(self.index(text, "lunch"), 1)
        self.assertEqual(self.index(text, "Then"), 2)

    def test_closing_quote_after_period(self) -> None:
        text = 'She said "go home." Then she did.'
        self.assertEqual(self.index(text, "Then"), 2)

    def test_greeting_signoff_and_paragraphs(self) -> None:
        text = "Hi Sam,\nThe roof is leaking again and the\nfix from June did not hold\n\nThanks,\nGus\n"
        self.assertEqual(self.index(text, "Hi"), 1)
        self.assertEqual(self.index(text, "The roof"), 2)
        self.assertEqual(self.index(text, "fix from"), 2)
        self.assertEqual(self.index(text, "Thanks"), 3)
        self.assertEqual(self.index(text, "Gus"), 4)

    def test_list_items(self) -> None:
        text = "Bring these\n- a tent and\n- two chairs\n"
        self.assertEqual(self.index(text, "a tent"), 2)
        self.assertEqual(self.index(text, "two chairs"), 3)


class CheckTest(unittest.TestCase):
    def test_finds_banned_with_position(self) -> None:
        text = f"Line one is fine.\nThe plan{EM}such as it is{EM}works. Done."
        out = charset.check(text, TEMPLATE)
        self.assertFalse(out["pass"])
        self.assertEqual(len(out["banned"]), 2)
        first = out["banned"][0]
        self.assertEqual(first["char"], EM)
        self.assertEqual(first["codepoint"], "U+2014")
        self.assertEqual((first["line"], first["col"]), (2, 9))
        self.assertEqual(first["sentence"], 2)
        self.assertFalse(first["person_authored"])
        self.assertEqual(out["banned"][1]["col"], 23)

    def test_clean_text_passes(self) -> None:
        out = charset.check("Plain text, with 'straight' quotes - and a hyphen...", TEMPLATE)
        self.assertEqual(out, {"pass": True, "banned": [], "warned": 0})

    def test_nbsp_and_ellipsis(self) -> None:
        out = charset.check(f"Wait{ELLIPSIS} what? It costs 5{NBSP}dollars.", TEMPLATE)
        self.assertEqual([b["codepoint"] for b in out["banned"]], ["U+2026", "U+00A0"])
        self.assertEqual([b["sentence"] for b in out["banned"]], [1, 3])

    def test_warned_counted_not_listed(self) -> None:
        rules: Charset = {"banned": [EM], "warned": [LDQ, RDQ], "exempt_quoted": True}
        out = charset.check(f"He said {LDQ}fine{RDQ} and left.", rules)
        self.assertEqual(out, {"pass": True, "banned": [], "warned": 2})

    def test_crlf_counts_lines_like_lf(self) -> None:
        out = charset.check(f"one\r\ntwo{EM}three", TEMPLATE)
        self.assertEqual((out["banned"][0]["line"], out["banned"][0]["col"]), (2, 4))


class QuotedSpanTest(unittest.TestCase):
    SOURCE = f"Sam wrote: I can{RSQ}t make it Friday{EM}my car is in the shop.\nSee you soon."

    def test_quote_from_source_is_exempt(self) -> None:
        text = f'Sam said "I can{RSQ}t make it Friday{EM}my car is in the shop." So we moved it.'
        self.assertFalse(charset.check(text, TEMPLATE)["pass"])
        out = charset.check(text, TEMPLATE, quoted_sources=[self.SOURCE])
        self.assertEqual(out, {"pass": True, "banned": [], "warned": 0})

    def test_exemption_off_when_rules_say_so(self) -> None:
        text = f'Sam said "I can{RSQ}t make it Friday{EM}my car is in the shop."'
        rules: Charset = {"banned": TEMPLATE["banned"], "warned": [], "exempt_quoted": False}
        self.assertEqual(len(charset.check(text, rules, quoted_sources=[self.SOURCE])["banned"]), 2)

    def test_composed_quote_is_gated(self) -> None:
        text = f'The note said "we{RSQ}ll sort it out{EM}promise."'
        out = charset.check(text, TEMPLATE, quoted_sources=[self.SOURCE])
        self.assertEqual(len(out["banned"]), 2)

    def test_curly_delimiters_only_exempt_when_source_has_them(self) -> None:
        text = f"He wrote {LDQ}see you soon.{RDQ} and left."
        out = charset.check(text, TEMPLATE, quoted_sources=[self.SOURCE])
        self.assertEqual([b["codepoint"] for b in out["banned"]], ["U+201C", "U+201D"])
        source = f"He wrote {LDQ}see you soon.{RDQ}"
        self.assertTrue(charset.check(text, TEMPLATE, quoted_sources=[source])["pass"])

    def test_single_quotes_with_apostrophes_inside(self) -> None:
        source = f"we don{RSQ}t do refunds"
        text = f"The sign says {LSQ}we don{RSQ}t do refunds{RSQ}, so no."
        out = charset.check(text, TEMPLATE, quoted_sources=[source])
        self.assertEqual([b["codepoint"] for b in out["banned"]], ["U+2018", "U+2019"])
        self.assertEqual([b["col"] for b in out["banned"]], [15, 35])

    def test_rewrapped_quote_still_matches(self) -> None:
        text = f'Sam said "I can{RSQ}t make it\nFriday{EM}my car is in the shop."'
        self.assertTrue(charset.check(text, TEMPLATE, quoted_sources=[self.SOURCE])["pass"])

    def test_blockquote_lines(self) -> None:
        text = f"Replying below.\n\n> I can{RSQ}t make it Friday{EM}my car is in the shop.\n\nNo problem{EM}Monday?"
        out = charset.check(text, TEMPLATE, quoted_sources=[self.SOURCE])
        self.assertEqual(len(out["banned"]), 1)
        self.assertEqual(out["banned"][0]["line"], 5)

    def test_blockquote_matches_quoted_source_lines(self) -> None:
        source = f"> I can{RSQ}t make it Friday{EM}my car\n> is in the shop."
        text = f"> I can{RSQ}t make it Friday{EM}my car is in the shop.\n\nOk."
        self.assertTrue(charset.check(text, TEMPLATE, quoted_sources=[source])["pass"])

    def test_code_spans(self) -> None:
        source = f"run it with the {EM}fast flag"
        text = f"Use `{EM}fast` here.\n\n```\nx = '{EM}fast'\n```\nAnd {EM} not here."
        out = charset.check(text, TEMPLATE, quoted_sources=[source])
        self.assertEqual(len(out["banned"]), 1)
        self.assertEqual(out["banned"][0]["line"], 6)

    def test_punctuation_only_quote_is_not_exempt(self) -> None:
        out = charset.check(f'Use "{EM}" sparingly.', TEMPLATE, quoted_sources=[f"a {EM} b"])
        self.assertEqual(len(out["banned"]), 1)


class OriginalTest(unittest.TestCase):
    ORIGINAL = f"I think{EM}honestly{EM}it works. Its cheap and we can start monday."

    def test_person_authored_does_not_fail(self) -> None:
        text = f"I think{EM}honestly{EM}it works. It is cheap, and we can start Monday."
        out = charset.check(text, TEMPLATE, original=self.ORIGINAL)
        self.assertTrue(out["pass"])
        self.assertEqual([b["person_authored"] for b in out["banned"]], [True, True])

    def test_introduced_character_fails(self) -> None:
        text = f"I think{EM}honestly{EM}it works. It{RSQ}s cheap{EM}and we can start Monday."
        out = charset.check(text, TEMPLATE, original=self.ORIGINAL)
        self.assertFalse(out["pass"])
        self.assertEqual([b["person_authored"] for b in out["banned"]], [True, True, False, False])

    def test_kept_character_inside_rewritten_sentence(self) -> None:
        original = f"The venue{EM}which is big{EM}was booked by Dana last week for us."
        text = f"Dana booked the venue{EM}which is big{EM}last week."
        out = charset.check(text, TEMPLATE, original=original)
        self.assertTrue(out["pass"], out)

    def test_moved_dash_in_new_words_is_introduced(self) -> None:
        original = f"Short note{EM}call me."
        text = f"Short note{EM}call me. Also{EM}bring the forms."
        out = charset.check(text, TEMPLATE, original=original)
        self.assertEqual([b["person_authored"] for b in out["banned"]], [True, False])

    def test_fifty_thousand_words_with_original_is_fast(self) -> None:
        rng = random.Random(7)
        vocab = ["plan", "ship", "Friday", "team", "we", "think", "so", "meeting", "notes", "send", "it's",
                 f"well{EM}", f"{LDQ}quote{RDQ}", "the", "a", "ok", "Dr.", "review", "budget", "later"]
        paragraphs: List[str] = []
        words = 0
        while words < 50000:
            sentences = [" ".join(rng.choice(vocab) for _ in range(rng.randint(6, 18))).capitalize() + "."
                         for _ in range(rng.randint(2, 6))]
            paragraphs.append(" ".join(sentences))
            words += sum(len(x.split()) for x in sentences)
        original = "\n\n".join(paragraphs) + "\n"
        text = original.replace("plan", "idea")
        start = time.monotonic()
        out = charset.check(text, TEMPLATE, original=original)
        self.assertLess(time.monotonic() - start, 2)
        self.assertTrue(out["pass"])

    def test_one_huge_repetitive_paragraph_finishes(self) -> None:
        original = " ".join(["we ship on Friday" + EM + " ok"] * 12000)
        start = time.monotonic()
        charset.check(original.replace("Friday", "Monday", 50), TEMPLATE, original=original)
        self.assertLess(time.monotonic() - start, 10)

    def test_long_text_is_fast(self) -> None:
        original = "".join(f"Sentence {i} here{EM}more or less{EM}repeats the same words over again. "
                           for i in range(300))
        text = original.replace("again.", "again, sadly.", 50)
        start = time.monotonic()
        out = charset.check(text, TEMPLATE, original=original)
        self.assertLess(time.monotonic() - start, 10)
        self.assertTrue(out["pass"])


class CharsetGuardCliTest(GWTestCase):
    def test_template_fallback_without_profile(self) -> None:
        text = self.write("draft.md", f"All good{EM}mostly.\n")
        data = self.assert_ok(self.run_script("charset_guard.py", "--profile", str(self.profile), str(text)))
        self.assertFalse(data["pass"])
        self.assertEqual(data["banned"][0]["codepoint"], "U+2014")
        self.assertEqual(data["warned"], 0)

    def test_each_checks_every_file_in_one_call(self) -> None:
        a = self.write("a.txt", f"All good{EM}mostly.\n")
        b = self.write("b.txt", "Plain text.\n")
        data = self.assert_ok(self.run_script("charset_guard.py", "--profile", str(self.profile), "--each", str(a), str(b)))
        self.assertEqual([f["path"] for f in data["files"]], [str(a), str(b)])
        self.assertEqual(data["files"][0]["banned"][0]["codepoint"], "U+2014")
        self.assertTrue(data["files"][1]["pass"])
        self.assertEqual(self.run_script("charset_guard.py", "--profile", str(self.profile), "--each", str(a), str(b),
                                         "--original", str(b)).code, 2)

    def test_profile_rules(self) -> None:
        self.write("charset.json", json.dumps({"banned": [ELLIPSIS], "warned": [EM], "exempt_quoted": True}),
                   base=self.profile)
        text = self.write("draft.md", f"All good{EM}mostly.\n")
        data = self.assert_ok(self.run_script("charset_guard.py", "--profile", str(self.profile), str(text)))
        self.assertEqual((data["pass"], data["banned"], data["warned"]), (True, [], 1))

    def test_tilde_profile(self) -> None:
        self.write("charset.json", json.dumps({"banned": [], "warned": [], "exempt_quoted": True}), base=self.profile)
        text = self.write("draft.md", f"All good{EM}mostly.\n")
        data = self.assert_ok(self.run_script("charset_guard.py", "--profile", "~/.claude/gooder-writing", str(text)))
        self.assertTrue(data["pass"])

    def test_original_and_quoted_sources(self) -> None:
        original = self.write("input.md", f"We could{EM}maybe{EM}push it.\n")
        source = self.write("thread.md", f"Dana: Friday{EM}final answer.\n")
        source2 = self.write("other.md", "Nothing here.\n")
        text = self.write("draft.md", f'We could{EM}maybe{EM}push it. Dana said "Friday{EM}final answer."\n')
        args = ["--profile", str(self.profile), "--original", str(original),
                "--quoted-source", str(source2), "--quoted-source", str(source), str(text)]
        data = self.assert_ok(self.run_script("charset_guard.py", *args))
        self.assertTrue(data["pass"])
        self.assertEqual([b["person_authored"] for b in data["banned"]], [True, True])

    def test_stdin_for_any_one_file(self) -> None:
        mine = f"We could{EM}maybe{EM}push it.\n"
        quote = f"Dana: Friday{EM}final answer.\n"
        draft = f'We could{EM}maybe{EM}push it. Dana said "Friday{EM}final answer."\n'
        files = {"original": self.write("input.md", mine), "source": self.write("thread.md", quote),
                 "text": self.write("draft.md", draft)}
        for which, stdin in (("text", draft), ("original", mine), ("source", quote)):
            arg = {k: "-" if k == which else str(v) for k, v in files.items()}
            data = self.assert_ok(self.run_script(
                "charset_guard.py", "--profile", str(self.profile), "--original", arg["original"],
                "--quoted-source", arg["source"], arg["text"], stdin=stdin))
            self.assertTrue(data["pass"], which)
        two = self.run_script("charset_guard.py", "--profile", str(self.profile), "--original", "-", "-", stdin=draft)
        self.assertEqual(two.code, 2)
        self.assertIn("only one", two.stderr)
        self.assertEqual(list(self.scratch.rglob("stdin-*")), [])

    def test_missing_text_file(self) -> None:
        result = self.run_script("charset_guard.py", "--profile", str(self.profile), str(self.project / "nope.md"))
        self.assert_error(result, "not-found")

    def test_invalid_charset_json(self) -> None:
        self.write("charset.json", json.dumps({"banned": "x"}), base=self.profile)
        text = self.write("draft.md", "ok\n")
        result = self.run_script("charset_guard.py", "--profile", str(self.profile), str(text))
        self.assert_error(result, "invalid-file")

    def test_profile_is_required(self) -> None:
        text = self.write("draft.md", "ok\n")
        self.assertEqual(self.run_script("charset_guard.py", str(text)).code, 2)


if __name__ == "__main__":
    unittest.main()
