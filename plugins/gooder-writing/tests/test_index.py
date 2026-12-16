import tempfile
import unittest
from pathlib import Path

from tests.support import harness  # noqa: F401
from gooder import index, store
from gooder.formats import IndexEntry
from gooder.textutil import text_hash


def entry(piece: int, created: str, path: str, text_hash_: str) -> IndexEntry:
    return {
        "version_id": f"p{piece}-v1", "parent_id": None, "piece_id": f"p{piece}", "hash": text_hash_,
        "cell": "email", "voice_source": "preset:email", "posture": "ghostwrite", "tier": "standard",
        "length_target": None, "context_key": f"key{piece}", "created": created, "path": path,
        "pruned": False, "fingerprint": None, "kind": "version", "final": None,
    }


class IndexTest(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = Path(tempfile.mkdtemp(prefix="gw-index-"))

    def add_piece(self, n: int, text: str = "one two three four five") -> IndexEntry:
        rel = f"p{n}/v1.md"
        store.write_text(self.profile, f"drafts/{rel}", text)
        store.write_text(self.profile, f"drafts/p{n}/.private/v1.md", text)
        e = entry(n, f"2026-01-01T00:00:{n:02d}Z", rel, text_hash(text))
        index.add(self.profile, e)
        return e

    def test_prunes_beyond_thirty_pieces_but_keeps_finals(self) -> None:
        for n in range(32):
            self.add_piece(n)
        idx = index.load(self.profile)
        first = index.find(idx, "p0-v1")
        assert first is not None
        self.assertTrue(first["pruned"])
        self.assertIsNone(first["path"])
        self.assertTrue(first["fingerprint"])
        self.assertFalse((self.profile / "drafts" / "p0").exists())
        latest = index.find(idx, "p31-v1")
        assert latest is not None
        self.assertFalse(latest["pruned"])

    def test_same_second_pieces_keep_the_newest(self) -> None:
        for n in range(31):
            rel = f"p{n}/v1.md"
            store.write_text(self.profile, f"drafts/{rel}", "one two three four")
            index.add(self.profile, entry(n, "2026-01-01T00:00:00Z", rel, text_hash("one two three four")))
        idx = index.load(self.profile)
        newest = index.find(idx, "p30-v1")
        oldest = index.find(idx, "p0-v1")
        assert newest is not None and oldest is not None
        self.assertFalse(newest["pruned"])
        self.assertTrue(oldest["pruned"])

    def test_final_survives_pruning(self) -> None:
        self.add_piece(0)
        idx = index.load(self.profile)
        e = index.find(idx, "p0-v1")
        assert e is not None
        e["final"] = {"path": "finals/p0-v1.md", "baseline": "finals/p0-v1.baseline.md", "source": "Gmail",
                      "converts": True, "register": "neutral", "banned_used": [], "kept_at": "x", "learned": False}
        index.save(self.profile, idx)
        for n in range(1, 32):
            self.add_piece(n)
        e = index.find(index.load(self.profile), "p0-v1")
        assert e is not None
        self.assertFalse(e["pruned"])

    def test_edited_in_place(self) -> None:
        self.add_piece(1)
        self.assertEqual(index.edited_in_place(self.profile, index.load(self.profile)), [])
        (self.profile / "drafts" / "p1" / "v1.md").write_text("changed by the person")
        self.assertEqual(index.edited_in_place(self.profile, index.load(self.profile)), ["p1-v1"])

    def test_duplicate_version_rejected(self) -> None:
        self.add_piece(1)
        with self.assertRaises(ValueError):
            index.add(self.profile, entry(1, "x", "p1/v1.md", "h"))


if __name__ == "__main__":
    unittest.main()
