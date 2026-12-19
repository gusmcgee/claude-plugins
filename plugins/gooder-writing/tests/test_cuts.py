import unittest
from typing import Any, List

from tests.support import harness  # noqa: F401
from gooder import cuts
from gooder.cuts import Cut, CutError

REPLY = ("Sounds good, I'll bring the folding chairs and the cooler.\n"
         "\n"
         "Thanks,\n"
         "Dana\n"
         "Dana Whitlow | Events Coordinator\n"
         "555-0142\n"
         "\n"
         "From: Lee Park\n"
         "Sent: Tuesday, March 3, 2026 9:14 AM\n"
         "Subject: picnic\n"
         "\n"
         "Can you bring chairs?\n")


def cut(start: Any, end: Any, reason: str = "quoted") -> Any:
    return {"from": start, "to": end, "reason": reason}


def parsed(raw: List[Any], text: str = REPLY) -> List[Cut]:
    found, problems = cuts.parse(raw, len(cuts.split_lines(text)))
    if problems:
        raise AssertionError(problems)
    return found


class SplitTest(unittest.TestCase):
    def test_lines_join_back_exactly(self) -> None:
        for text in (REPLY, REPLY.rstrip("\n"), "", "\n", "a\n\n\nb", "form\x0cfeed\u2028line\nnext"):
            with self.subTest(text=text):
                self.assertEqual("".join(cuts.split_lines(text)), text)

    def test_only_newlines_split(self) -> None:
        self.assertEqual(cuts.split_lines("a\x0cb\u2028c\nd"), ["a\x0cb\u2028c\n", "d"])

    def test_numbered_lines_match_the_split(self) -> None:
        text = "one\n\ntwo  \nthree"
        self.assertEqual(cuts.number_lines(text), "1| one\n2|\n3| two  \n4| three")
        ten = "".join(f"line {i}\n" for i in range(1, 11))
        self.assertTrue(cuts.number_lines(ten).startswith(" 1| line 1\n"))
        self.assertIn("\n10| line 10\n", cuts.number_lines(ten))


class ApplyTest(unittest.TestCase):
    def test_kept_text_is_the_other_lines_byte_for_byte(self) -> None:
        out = cuts.apply(REPLY, parsed([cut(8, 12), cut(5, 7, "signature")]))
        lines = REPLY.split("\n")
        self.assertEqual(out.text, "\n".join(lines[:4]) + "\n")
        self.assertEqual(out.removed, {"quoted": {"lines": 5, "words": 17},
                                       "signature": {"lines": 3, "words": 6}})
        self.assertEqual(out.words_before, out.words_after + 17 + 6)

    def test_keeps_odd_characters_and_spacing(self) -> None:
        text = "caf\u00e9 \u2014 \u201cyes\u201d\u00a0ok  \n\t indented\nx\x0cy\nquote line\n"
        out = cuts.apply(text, parsed([cut(4, 4)], text))
        self.assertEqual(out.text, "caf\u00e9 \u2014 \u201cyes\u201d\u00a0ok  \n\t indented\nx\x0cy\n")

    def test_cuts_are_whole_lines_even_without_a_final_newline(self) -> None:
        text = "first line kept here\nsecond\nthird"
        self.assertEqual(cuts.apply(text, parsed([cut(3, 3)], text)).text, "first line kept here\nsecond\n")
        self.assertEqual(cuts.apply(text, parsed([cut(2, 2)], text)).text, "first line kept here\nthird")

    def test_no_cuts_changes_nothing(self) -> None:
        out = cuts.apply("Hi.", [])
        self.assertEqual((out.text, out.removed, out.share), ("Hi.", {}, 0.0))

    def test_reasons_are_tallied_separately(self) -> None:
        text = "".join(f"word{i} more words here\n" for i in range(1, 13))
        out = cuts.apply(text, parsed([cut(1, 1, "prompt"), cut(2, 3, "template"), cut(12, 12, "other"),
                                       cut(10, 11, "forwarded")], text))
        self.assertEqual({r: v["lines"] for r, v in out.removed.items()},
                         {"forwarded": 2, "prompt": 1, "template": 2, "other": 1})
        self.assertEqual(out.removed["template"]["words"], 8)

    def test_refuses_to_leave_a_file_empty_or_nearly_empty(self) -> None:
        for raw in ([cut(1, 12)], [cut(1, 1), cut(3, 12)], [cut(1, 2), cut(5, 12)]):
            with self.subTest(raw=raw), self.assertRaises(CutError):
                cuts.apply(REPLY, parsed(raw))
        self.assertEqual(cuts.apply("Sounds good\n\nDana\n> old\n", parsed([cut(4, 4)], "a\nb\nc\nd\n")).text,
                         "Sounds good\n\nDana\n")


class ParagraphBreakTest(unittest.TestCase):
    TEXT = "First answer here.\n\nQuestion two?\n\nSecond answer here.\n"

    def kept(self, text: str, *ranges: Any) -> str:
        return cuts.apply(text, parsed([cut(a, b, "prompt") for a, b in ranges], text)).text

    def test_an_interior_cut_leaves_one_blank_line(self) -> None:
        out = cuts.apply(self.TEXT, parsed([cut(2, 4, "prompt")], self.TEXT))
        self.assertEqual(out.text, "First answer here.\n\nSecond answer here.\n")
        self.assertEqual(out.removed, {"prompt": {"lines": 2, "words": 2}})

    def test_cuts_at_the_ends_take_their_blank_lines(self) -> None:
        text = "Question one?\n\nAnswer text goes here.\n\nFrom: Lee\n"
        self.assertEqual(self.kept(text, (1, 2)), "Answer text goes here.\n\nFrom: Lee\n")
        self.assertEqual(self.kept(text, (4, 5)), "Question one?\n\nAnswer text goes here.\n")

    def test_only_runs_with_blank_lines_on_both_edges_change(self) -> None:
        text = "First answer here.\n\nQuestion two?\nSecond answer here.\n"
        self.assertEqual(self.kept(text, (2, 3)), "First answer here.\nSecond answer here.\n")
        text = "First answer here.\n\n\nQuestion two?\n\nSecond answer here.\n"
        self.assertEqual(self.kept(text, (3, 5)), "First answer here.\n\nSecond answer here.\n")

    def test_adjacent_cuts_count_as_one_run(self) -> None:
        text = "First answer here.\n\nQuestion two?\n\nQuestion three?\n\nSecond answer here.\n"
        out = cuts.apply(text, parsed([cut(2, 4, "prompt"), cut(5, 6, "template")], text))
        self.assertEqual(out.text, "First answer here.\n\nSecond answer here.\n")
        self.assertEqual(set(out.removed), {"prompt", "template"})

    def test_a_lone_blank_line_cut_between_paragraphs_is_dropped(self) -> None:
        out = cuts.apply(self.TEXT, parsed([cut(2, 2, "other")], self.TEXT))
        self.assertEqual(out.text, self.TEXT)
        self.assertEqual(out.removed, {})

    def test_kept_text_is_still_original_lines(self) -> None:
        text = "A one two.\n \nQ\n\t\nA three four.\n"
        out = self.kept(text, (2, 4))
        self.assertEqual(out, "A one two.\n \nA three four.\n")


class ParseTest(unittest.TestCase):
    def problems(self, raw: Any, lines: int = 12) -> List[str]:
        return cuts.parse(raw, lines)[1]

    def test_sorted_and_validated(self) -> None:
        self.assertEqual(parsed([cut(8, 12), cut(5, 7, "signature")]),
                         [Cut(5, 7, "signature"), Cut(8, 12, "quoted")])
        self.assertEqual(cuts.parse(None, 3), ([], []))

    def test_errors(self) -> None:
        cases = {
            "out of range": [cut(0, 2)], "past the end": [cut(11, 13)], "backwards": [cut(5, 4)],
            "overlap": [cut(1, 5), cut(5, 6)], "bad reason": [cut(1, 2, "rude")], "not numbers": [cut("1", 2)],
            "bool": [cut(True, 2)], "float": [{"from": 1.0, "to": 2, "reason": "quoted"}],
            "extra key": [{"from": 1, "to": 2, "reason": "quoted", "text": "x"}], "not a dict": ["1-2"],
        }
        for name, raw in cases.items():
            with self.subTest(name):
                self.assertTrue(self.problems(raw))
        self.assertTrue(self.problems({"from": 1}))

    def test_command_line_form(self) -> None:
        self.assertEqual(cuts.parse_arg("12-30:quoted"), cut(12, 30))
        self.assertEqual(cuts.parse_arg("7:signature"), cut(7, 7, "signature"))
        for bad in ("12-30", "a-b:quoted", "12 - 30:quoted", "-3:quoted"):
            with self.subTest(bad=bad), self.assertRaises(CutError):
                cuts.parse_arg(bad)


class HoldTest(unittest.TestCase):
    def test_a_cut_over_the_share_is_held_until_confirmed(self) -> None:
        big = cuts.apply(REPLY, parsed([cut(5, 12)]))
        self.assertGreater(big.share, cuts.HOLD_SHARE)
        self.assertTrue(big.held(confirmed=False))
        self.assertFalse(big.held(confirmed=True))

    def test_small_cuts_and_no_cuts_are_never_held(self) -> None:
        self.assertFalse(cuts.apply(REPLY, parsed([cut(5, 6, "signature")])).held(confirmed=False))
        self.assertFalse(cuts.apply("one two three\n", []).held(confirmed=False))

    def test_share_counts_words_not_lines(self) -> None:
        text = "a b c d e f\nx\ny\nz\n"
        out = cuts.apply(text, parsed([cut(2, 4)], text))
        self.assertAlmostEqual(out.share, 3 / 9)
        self.assertFalse(out.held(confirmed=False))


if __name__ == "__main__":
    unittest.main()
