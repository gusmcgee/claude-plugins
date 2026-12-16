import unittest

from tests.support import harness  # noqa: F401  (puts scripts/ on sys.path)
from gooder import frontmatter
from gooder.errors import GWError


class FrontMatterTest(unittest.TestCase):
    def test_round_trip(self) -> None:
        meta = {"id": "s-01", "date": "2026-03-04", "converts": False, "why": "how they open a cold email",
                "count": 3, "source": "Gmail", "note": None, "genre": "work email", "num_like": "12"}
        text = frontmatter.dump(meta, "Hi Sam,\nThanks.\n")
        parsed, body = frontmatter.parse(text)
        self.assertEqual(parsed, meta)
        self.assertEqual(body, "Hi Sam,\nThanks.\n")

    def test_bare_words_and_dates_are_strings(self) -> None:
        meta, _ = frontmatter.parse("---\nregister: formal\ndate: 2026-03\nid: s-9\n---\nx")
        self.assertEqual(meta, {"register": "formal", "date": "2026-03", "id": "s-9"})

    def test_body_may_hold_dashes(self) -> None:
        _, body = frontmatter.parse("---\nid: a\n---\nline\n---\nmore\n")
        self.assertEqual(body, "line\n---\nmore\n")

    def test_rejects(self) -> None:
        bad = [
            "id: a\n",                              # no opening fence
            "---\nid: a\n",                         # never closed
            "---\nid: [1, 2]\n---\n",               # list
            "---\nid: two words\n---\n",            # unquoted spaces
            "---\nid: a\nid: b\n---\n",             # duplicate
            "---\nId: a\n---\n",                    # bad key
        ]
        for text in bad:
            with self.subTest(text=text), self.assertRaises(GWError) as ctx:
                frontmatter.parse(text)
            self.assertEqual(ctx.exception.code, "invalid-file")


if __name__ == "__main__":
    unittest.main()
