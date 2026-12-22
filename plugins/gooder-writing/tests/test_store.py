import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.support import harness  # noqa: F401
from gooder import store
from gooder.errors import GWError


class StoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = Path(tempfile.mkdtemp(prefix="gw-store-"))

    def test_write_is_atomic_and_normalized(self) -> None:
        path = store.write_text(self.profile, "samples/a.md", "one\r\ntwo")
        self.assertEqual(path.read_text(), "one\ntwo")
        self.assertEqual([p.name for p in path.parent.iterdir()], ["a.md"])

    def test_refuses_paths_outside(self) -> None:
        for rel in ("../escape.md", "/etc/passwd", "samples/../../x"):
            with self.subTest(rel=rel), self.assertRaises(GWError) as ctx:
                store.write_text(self.profile, rel, "x")
            self.assertEqual(ctx.exception.code, "outside-profile")

    def test_refuses_symlink_out(self) -> None:
        outside = Path(tempfile.mkdtemp(prefix="gw-out-"))
        (self.profile / "link").symlink_to(outside)
        with self.assertRaises(GWError):
            store.write_text(self.profile, "link/x.md", "x")

    def test_read_missing(self) -> None:
        with self.assertRaises(GWError) as ctx:
            store.read_text(self.profile, "nope.md")
        self.assertEqual(ctx.exception.code, "not-found")

    def test_apply_pairs(self) -> None:
        text, applied, failed = store.apply_pairs("a b a c", [
            {"old": "b", "new": "B"}, {"old": "a", "new": "x"}, {"old": "zz", "new": "y"}, {"old": "c", "new": "C"}])
        self.assertEqual(text, "a B a C")
        self.assertEqual(applied, 2)
        self.assertEqual(failed, [{"index": 1, "code": "pair-ambiguous"}, {"index": 2, "code": "pair-not-found"}])

    def test_pairs_apply_in_order(self) -> None:
        text, applied, _ = store.apply_pairs("one", [{"old": "one", "new": "two"}, {"old": "two", "new": "three"}])
        self.assertEqual((text, applied), ("three", 2))

    def test_load_pairs_validates(self) -> None:
        f = self.profile / "p.json"
        f.write_text('[{"old": "a"}]')
        with self.assertRaises(GWError):
            store.load_pairs(f)

    def test_commit(self) -> None:
        store.init_repo(self.profile)
        store.write_text(self.profile, "voice.md", "# Voice\n")
        self.assertTrue(store.commit(self.profile, "Start the profile"))
        self.assertFalse(store.commit(self.profile, "Nothing new"))
        log = subprocess.run(["git", "-C", str(self.profile), "log", "--format=%s"], capture_output=True, text=True)
        self.assertEqual(log.stdout.strip(), "Start the profile")
        with self.assertRaises(ValueError):
            store.commit(self.profile, "two\nlines")

    def test_commit_inside_another_repo_leaves_its_other_changes(self) -> None:
        def git(*args: str) -> str:
            return subprocess.run(["git", "-C", str(self.profile), *args], capture_output=True, text=True,
                                  check=True).stdout

        store.init_repo(self.profile)
        store.write_text(self.profile, "other.md", "old\n")
        git("add", "other.md")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "Outer repo")
        profile = self.profile / "gooder-writing"
        store.write_text(self.profile, "other.md", "staged\n")
        git("add", "other.md")
        store.write_text(self.profile, "loose.md", "untracked\n")
        store.write_text(profile, "voice.md", "# Voice\n")
        self.assertTrue(store.commit(profile, "Start the profile"))
        self.assertEqual(git("show", "--name-only", "--format=", "HEAD").split(), ["gooder-writing/voice.md"])
        self.assertEqual(git("status", "--porcelain").splitlines(), ["M  other.md", "?? loose.md"])
        self.assertFalse(store.commit(profile, "Nothing new"))


if __name__ == "__main__":
    unittest.main()
