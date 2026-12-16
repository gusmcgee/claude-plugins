import unittest

from tests.support.drafts import DraftsCase
from gooder import structured


class StructuredTest(unittest.TestCase):
    def test_json_still_works(self) -> None:
        self.assertEqual(structured.loads('[{"old": "a", "new": "b"}]'), [{"old": "a", "new": "b"}])
        self.assertEqual(structured.loads('{"answers": {"folder": "x"}}'), {"answers": {"folder": "x"}})

    def test_broken_json_object_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            structured.loads('{"answers": ')

    def test_nested_mapping_and_scalars(self) -> None:
        doc = ('# a comment\n'
               'answers:\n'
               '  folder: "/tmp/my folder"\n'
               '  ai_help: none\n'
               '  notes: "said: go with it"\n'
               'count: 3\n'
               'ratio: 0.8\n'
               'ok: true\n'
               'missing: null\n')
        self.assertEqual(structured.loads(doc), {
            "answers": {"folder": "/tmp/my folder", "ai_help": "none", "notes": "said: go with it"},
            "count": 3, "ratio": 0.8, "ok": True, "missing": None})

    def test_sequence_of_mappings_with_flow_values(self) -> None:
        doc = ('- id: work\n'
               '  name: "Work email"\n'
               '  cells: [email, "cover letter"]\n'
               '  signoffs:\n'
               '    formal: "Best,\\nGus"\n'
               '  structure: []\n'
               '  length_target: null\n'
               '- id: post\n'
               '  name: Post\n'
               '  cells: [post]\n'
               '  signoffs: {}\n'
               '  structure: []\n'
               '  length_target: null\n')
        self.assertEqual(structured.loads(doc), [
            {"id": "work", "name": "Work email", "cells": ["email", "cover letter"],
             "signoffs": {"formal": "Best,\nGus"}, "structure": [], "length_target": None},
            {"id": "post", "name": "Post", "cells": ["post"], "signoffs": {}, "structure": [],
             "length_target": None}])

    def test_list_under_a_key_at_the_same_indent(self) -> None:
        self.assertEqual(structured.loads("banned:\n- \"\\u2014\"\n- x\nwarned: []\n"),
                         {"banned": ["\u2014", "x"], "warned": []})

    def test_block_scalars(self) -> None:
        doc = ('- old: "one line"\n'
               '  new: |\n'
               '    first\n'
               '      indented\n'
               '\n'
               '    after a blank\n'
               '- old: x\n'
               '  new: |-\n'
               '    no trailing newline\n')
        self.assertEqual(structured.loads(doc), [
            {"old": "one line", "new": "first\n  indented\n\nafter a blank\n"},
            {"old": "x", "new": "no trailing newline"}])

    def test_hash_lines_inside_a_block_are_text(self) -> None:
        doc = ('# a comment\n'
               '- old: |-\n'
               '    # Heading\n'
               '    body\n'
               '  new: |-\n'
               '    ## New\n'
               '    #tag at start\n'
               '# trailing comment\n')
        self.assertEqual(structured.loads(doc), [{"old": "# Heading\nbody", "new": "## New\n#tag at start"}])

    def test_block_as_a_list_item(self) -> None:
        self.assertEqual(structured.loads("- |-\n  first claim\n- \"second\"\n"), ["first claim", "second"])

    def test_comment_after_a_plain_value_and_trailing_comma(self) -> None:
        self.assertEqual(structured.loads("genre: email # the label\ncells: [\"x\",]\n"),
                         {"genre": "email", "cells": ["x"]})

    def test_single_quotes_and_quoted_keys(self) -> None:
        self.assertEqual(structured.loads("\"cover letter\": 'it''s fine'\n"), {"cover letter": "it's fine"})

    def test_errors_name_the_line(self) -> None:
        for doc, words in (("a: 1\na: 2\n", "twice"), ("a: {b: 1}\n", "one key per line"),
                           ("a: \"open\n", "unclosed"), ("a: [x, [y]]\n", "own lines"),
                           ("a:\n\tb: 1\n", "tabs")):
            with self.assertRaises(ValueError) as caught:
                structured.loads(doc)
            self.assertIn(words, str(caught.exception))


class StructuredPairsTest(DraftsCase):
    def test_pairs_written_as_yaml(self) -> None:
        pid = self.new_piece()
        self.save(pid, "The quick fox ran home.\n")
        res = self.call("working", "apply", "--piece", pid,
                        "--pairs", str(self.write("pairs.yaml", '- old: "quick"\n  new: "slow"\n')))
        self.assertEqual(res, {"ok": True, "applied": 1, "failed": []})


if __name__ == "__main__":
    unittest.main()
