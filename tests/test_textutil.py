import unittest

from tests.support import harness  # noqa: F401
from gooder import textutil


class TextUtilTest(unittest.TestCase):
    def test_words_keep_contractions(self) -> None:
        self.assertEqual(textutil.words("I don't know, it's fine."), ["I", "don't", "know", "it's", "fine"])

    def test_dashes_and_curly_quotes_split_words(self) -> None:
        self.assertEqual(textutil.words("word\u2014word \u201cquoted\u201d it\u2019s caf\u00e9"),
                         ["word", "word", "quoted", "it\u2019s", "caf\u00e9"])

    def test_hash_ignores_line_endings_and_trailing_whitespace(self) -> None:
        self.assertEqual(textutil.text_hash("a\r\nb"), textutil.text_hash("a\nb"))
        self.assertEqual(textutil.text_hash("a\nb"), textutil.text_hash("a\nb\n\n"))
        self.assertNotEqual(textutil.text_hash("a\nb"), textutil.text_hash("a\nb."))

    def test_scratch_root_is_private(self) -> None:
        import os
        import stat
        import tempfile
        from unittest import mock

        from gooder import paths
        from gooder.errors import GWError

        base = tempfile.mkdtemp()
        with mock.patch.dict(os.environ, {"GOODER_SCRATCH": base}):
            root = paths.scratch_root()
            self.assertEqual(stat.S_IMODE(root.stat().st_mode), 0o700)
            root.chmod(0o755)
            with self.assertRaises(GWError):
                paths.scratch_root()

    def test_length_bucket(self) -> None:
        self.assertEqual(textutil.length_bucket("word " * 149), "short")
        self.assertEqual(textutil.length_bucket("word " * 150), "medium")
        self.assertEqual(textutil.length_bucket("word " * 601), "long")

    def test_fingerprint_matches_trigram_overlap(self) -> None:
        a = textutil.fingerprint("the quick brown fox jumps over the lazy dog")
        b = textutil.fingerprint("The quick brown fox jumps over a sleepy cat")
        self.assertEqual(a, sorted(a))
        self.assertTrue(all(len(h) == 8 for h in a))
        shared = textutil.overlap(set(a), set(b))
        self.assertGreater(shared, 0.3)
        self.assertLess(shared, 1.0)

    def test_overlap_of_empty_is_zero(self) -> None:
        self.assertEqual(textutil.overlap(set(), {"a"}), 0.0)


if __name__ == "__main__":
    unittest.main()
