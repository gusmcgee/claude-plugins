import json
import os
import unittest
from pathlib import Path

from tests.support.drafts import DraftsCase, made_up
from gooder.errors import GWError
from gooder.pieces import make_pair, rewritten_share
from gooder.textutil import text_hash


class PieceNewTest(DraftsCase):
    def test_ghostwrite_piece_state(self) -> None:
        data = self.assert_ok(self.state(
            "piece", "new", "--posture", "ghostwrite", "--genre", "Cover  Letter", "--register", "formal",
            "--audience", "superior", "--context-key", "acme hiring", "--primary-preset", "email",
            "--voice-source", "register:formal", "--low-confidence", "true", "--d5-ids", "s-03, s-11",
            "--named-file", "letter.md"))
        piece = self.assert_ok(self.state("piece", "show", data["piece"]))
        self.assertRegex(piece["id"], r"^p-\d{8}-\d{6}-[0-9a-f]{4}$")
        self.assertEqual(piece["genre"], "cover letter")
        self.assertEqual(piece["voice_source"], {"kind": "register", "id": "formal"})
        self.assertEqual(piece["d5_ids"], ["s-03", "s-11"])
        self.assertTrue(piece["low_confidence"])
        self.assertEqual(piece["named_file"], str(self.project.resolve() / "letter.md"))
        self.assertEqual((piece["versions"], piece["lineup"], piece["offers"]), ([], None, {}))
        self.assertEqual(piece["judge"]["calls"], 0)
        self.assertFalse((self.profile / "drafts" / "index.json").exists())

    def test_show_hides_lineup_text(self) -> None:
        data = self.assert_ok(self.state(
            "piece", "new", "--posture", "ghostwrite", "--genre", "email", "--register", "neutral",
            "--audience", "peer", "--context-key", "garden"))
        state_file = self.profile / "drafts" / data["piece"] / "state.json"
        state = json.loads(state_file.read_text())
        state["lineup"] = {"human_control": {"id": "s-01", "text": "the hoses go out on saturday"},
                           "negative": {"id": "shared", "text": "Hoses will be distributed Saturday."},
                           "excerpt": None}
        state_file.write_text(json.dumps(state))
        shown = self.assert_ok(self.state("piece", "show", data["piece"]))
        self.assertEqual(shown["lineup"]["human_control"], {"id": "s-01", "words": 6})
        self.assertEqual(shown["lineup"]["negative"], {"id": "shared", "words": 5})
        self.assertIn("saturday", state_file.read_text())

    def test_refine_needs_input_and_stores_it(self) -> None:
        result = self.state("piece", "new", "--posture", "refine", "--genre", "email", "--register", "casual",
                            "--audience", "friend", "--context-key", "sam")
        self.assertEqual((result.code, result.stdout), (2, ""))
        original = made_up(1, 40)
        pid = self.new_piece("refine", input_text=original)
        self.assertEqual((self.profile / "drafts" / pid / "input.md").read_text(), original)
        e = self.entry(f"{pid}-input")
        self.assertEqual((e["kind"], e["hash"], e["path"], e["length_target"]),
                         ("refine-input", text_hash(original), f"{pid}/input.md", 0.8))

    def test_input_from_stdin(self) -> None:
        original = made_up(2, 40)
        pid = self.assert_ok(self.state(
            "piece", "new", "--posture", "refine", "--genre", "email", "--register", "casual", "--audience",
            "friend", "--context-key", "sam", "--input", "-", "--pasted", stdin=original))["piece"]
        self.assertEqual((self.profile / "drafts" / pid / "input.md").read_text(), original)

    def test_no_profile(self) -> None:
        (self.profile / "voice.md").unlink()
        self.assert_error(self.state("piece", "show", "p-x"), "no-profile")

    def test_unknown_piece(self) -> None:
        self.assert_error(self.state("piece", "show", "p-20260101-000000-abcd"), "not-found")
        self.assert_error(self.state("piece", "show", "../samples"), "not-found")


class VersionTest(DraftsCase):
    def test_chain_and_parents(self) -> None:
        pid = self.new_piece()
        v1 = self.save(pid, made_up(2, 30))
        self.assertEqual(v1["version"], f"{pid}-v1")
        self.assertEqual(v1["path"], str(self.profile / "drafts" / pid / "v1.md"))
        self.call("working", "new", "--piece", pid, "--from-version", v1["version"])
        first_line = made_up(2, 30).split("\n")[0]
        res = self.call("working", "apply", "--piece", pid,
                        "--pairs", self.pairs_file([{"old": first_line, "new": "a brand new opening."}]))
        self.assertEqual(res, {"ok": True, "applied": 1, "failed": []})
        v2 = self.call("version", "save", "--piece", pid)
        v3 = self.call("version", "save", "--piece", pid, "--parent", v1["version"])
        piece = self.call("piece", "show", pid)
        self.assertEqual([(v["id"], v["n"], v["parent"]) for v in piece["versions"]],
                         [(f"{pid}-v1", 1, None), (f"{pid}-v2", 2, f"{pid}-v1"), (f"{pid}-v3", 3, f"{pid}-v1")])
        self.assertEqual(self.entry(v2["version"])["parent_id"], v1["version"])
        self.assertTrue(self.call("version", "show", v2["version"]).startswith("a brand new opening."))
        with self.assertRaises(GWError) as ctx:
            self.call("version", "save", "--piece", pid, "--parent", "p-other-v1")
        self.assertEqual(ctx.exception.code, "not-found")
        e = self.entry(v3["version"])
        self.assertEqual((e["cell"], e["voice_source"], e["posture"], e["context_key"], e["kind"]),
                         ("email", "preset:email", "ghostwrite", "landlord", "version"))

    def test_private_copy_and_in_place_edits(self) -> None:
        pid = self.new_piece()
        text = made_up(3, 30)
        v1 = self.save(pid, text)["version"]
        private = self.profile / "drafts" / pid / ".private" / "v1.md"
        clean = self.profile / "drafts" / pid / "v1.md"
        self.assertEqual(private.read_text(), clean.read_text())
        self.assertEqual(self.assert_ok(self.state("detect"))["edited_drafts"], [])
        clean.write_text("the person rewrote this in their editor\n")
        self.assertEqual(self.assert_ok(self.state("detect"))["edited_drafts"], [v1])
        self.assertEqual(self.call("version", "show", v1), text)
        self.call("working", "new", "--piece", pid, "--from-version", v1)
        self.assertEqual(self.call("working", "show", "--piece", pid), "the person rewrote this in their editor\n")
        v2 = self.call("version", "save", "--piece", pid)["version"]
        self.assertEqual(self.assert_ok(self.state("detect"))["edited_drafts"], [v1])
        self.assertEqual(self.entry(v2)["hash"], text_hash("the person rewrote this in their editor\n"))
        self.assertEqual(private.read_text(), text)

    def test_crlf_saves_stay_unedited(self) -> None:
        pid = self.new_piece()
        self.save(pid, "line one\r\nline two\r\n")
        self.assertEqual(self.assert_ok(self.state("detect"))["edited_drafts"], [])

    def test_tier(self) -> None:
        long_piece = self.new_piece()
        self.save(long_piece, made_up(4, 320))
        short_piece = self.new_piece()
        self.save(short_piece, made_up(5, 100))
        refine = self.new_piece("refine", input_text=made_up(6, 320))
        self.call("working", "new", "--piece", refine)
        self.call("version", "save", "--piece", refine)
        tiers = [self.call("piece", "show", p)["tier"] for p in (long_piece, short_piece, refine)]
        self.assertEqual(tiers, ["extended", "standard", "standard"])

    def test_empty_working_copy_refused(self) -> None:
        pid = self.new_piece()
        path = self.call("working", "new", "--piece", pid)["path"]
        self.assertEqual(Path(path).read_text(), "")
        with self.assertRaises(GWError) as ctx:
            self.call("version", "save", "--piece", pid)
        self.assertEqual(ctx.exception.code, "refused")


class WorkingCopyTest(DraftsCase):
    def test_working_copy_lives_in_scratch(self) -> None:
        data = self.assert_ok(self.state("working", "new", "--piece", self.new_piece()))
        path = data["path"]
        self.assertTrue(path.startswith(str(self.scratch)))
        self.assertNotIn(str(self.profile), path)
        self.assertNotIn(str(self.project), path)

    def test_refine_working_copy_starts_from_input(self) -> None:
        original = made_up(7, 25)
        pid = self.new_piece("refine", input_text=original)
        self.call("working", "new", "--piece", pid)
        self.assertEqual(self.call("working", "show", "--piece", pid), original)

    def test_pair_failures(self) -> None:
        pid = self.new_piece()
        self.save(pid, "alpha beta\ngamma delta\nalpha beta\n")
        self.call("working", "new", "--piece", pid, "--from-version", f"{pid}-v1")
        result = self.assert_ok(self.state("working", "apply", "--piece", pid, "--pairs", self.pairs_file([
            {"old": "alpha beta", "new": "x"},
            {"old": "not there", "new": "y"},
            {"old": "", "new": "z"},
            {"old": "gamma", "new": "GAMMA"},
            {"old": "GAMMA delta\nalpha", "new": "joined"},
        ])))
        self.assertEqual(result["applied"], 2)
        self.assertEqual(result["failed"], [{"index": 0, "code": "pair-ambiguous"},
                                            {"index": 1, "code": "pair-not-found"},
                                            {"index": 2, "code": "pair-not-found"}])
        self.assertEqual(self.call("working", "show", "--piece", pid), "alpha beta\njoined beta\n")
        self.assertEqual(self.call("version", "show", f"{pid}-v1"), "alpha beta\ngamma delta\nalpha beta\n")

    def test_pairs_from_stdin(self) -> None:
        pid = self.new_piece()
        self.save(pid, "alpha beta\ngamma delta\n")
        self.call("working", "new", "--piece", pid, "--from-version", f"{pid}-v1")
        result = self.assert_ok(self.state("working", "apply", "--piece", pid, "--pairs", "-",
                                           stdin=json.dumps([{"old": "gamma", "new": "GAMMA"}])))
        self.assertEqual(result["applied"], 1)
        self.assertEqual(self.call("working", "show", "--piece", pid), "alpha beta\nGAMMA delta\n")

    def test_bad_pairs_file_and_missing_copy(self) -> None:
        pid = self.new_piece()
        self.assert_error(self.state("working", "apply", "--piece", pid, "--pairs", self.pairs_file([])),
                          "not-found")
        self.assert_error(self.state("working", "show", "--piece", pid), "not-found")
        self.call("working", "new", "--piece", pid)
        bad = str(self.write("bad.json", json.dumps({"old": "a"})))
        self.assert_error(self.state("working", "apply", "--piece", pid, "--pairs", bad), "invalid-file")

    def test_from_version_of_another_piece(self) -> None:
        a, b = self.new_piece(), self.new_piece()
        self.save(a, made_up(8, 25))
        self.assert_error(self.state("working", "new", "--piece", b, "--from-version", f"{a}-v1"), "not-found")


class VersionPairTest(DraftsCase):
    def check_applies(self, current: str, new: str) -> dict:
        pair = make_pair(current, new)
        if pair["mode"] == "edit":
            self.assertTrue(pair["old"])
            self.assertEqual(current.count(pair["old"]), 1)
            self.assertEqual(current.replace(pair["old"], pair["new"], 1), new)
        elif pair["mode"] == "write":
            self.assertEqual(pair["text"], new)
        return pair

    def test_one_changed_line(self) -> None:
        current = "".join(f"line {i} of the readme\n" for i in range(10))
        new = current.replace("line 4 of", "line four of")
        pair = self.check_applies(current, new)
        self.assertEqual(pair, {"mode": "edit", "old": "line 4 of the readme\n", "new": "line four of the readme\n"})

    def test_widens_until_unique(self) -> None:
        current = "intro\n- item\nmiddle\n- item\nouter\nend one\nend two\nend three\n"
        new = current.replace("middle\n- item\n", "middle\n- thing\n")
        pair = self.check_applies(current, new)
        self.assertEqual(pair, {"mode": "edit", "old": "middle\n- item\n", "new": "middle\n- thing\n"})

    def test_insertion_and_deletion_get_context(self) -> None:
        current = "one\ntwo\nthree\nfour\nfive\nsix\n"
        inserted = self.check_applies(current, "one\ntwo\nthree\nthree and a half\nfour\nfive\nsix\n")
        self.assertEqual(inserted["mode"], "edit")
        deleted = self.check_applies(current, "one\ntwo\nfour\nfive\nsix\n")
        self.assertEqual(deleted["mode"], "edit")
        self.check_applies(current, "zero\n" + current)
        self.check_applies(current, current + "seven\n")
        self.check_applies(current, current.rstrip("\n"))

    def test_most_of_file_is_a_write(self) -> None:
        current = "keep\nold a\nold b\nold c\n"
        self.assertEqual(make_pair(current, "keep\nnew a\nnew b\nnew c\n"),
                         {"mode": "write", "text": "keep\nnew a\nnew b\nnew c\n"})

    def test_empty_unchanged_and_missing(self) -> None:
        self.assertEqual(make_pair("", "hello\n"), {"mode": "write", "text": "hello\n"})
        self.assertEqual(make_pair("same\n", "same\n"), {"mode": "unchanged"})
        pid = self.new_piece()
        v1 = self.save(pid, "a new readme\n")["version"]
        data = self.assert_ok(self.state("version", "pair", v1, "--file", str(self.project / "README.md")))
        self.assertEqual((data["mode"], data["text"]), ("write", "a new readme\n"))

    def test_cli_pair_against_named_file(self) -> None:
        body = "".join(f"paragraph {i} says something plain.\n\n" for i in range(8))
        readme = self.write("README.md", body)
        pid = self.new_piece()
        v1 = self.save(pid, body.replace("paragraph 5 says", "paragraph 5 now says"))["version"]
        data = self.assert_ok(self.state("version", "pair", v1, "--file", str(readme)))
        self.assertEqual((data["mode"], data["old"], data["new"]),
                         ("edit", "paragraph 5 says something plain.\n", "paragraph 5 now says something plain.\n"))

    def test_random_edits_always_apply(self) -> None:
        import random
        rng = random.Random(9)
        lines = [f"row {rng.choice('abc')}\n" for _ in range(12)]
        current = "".join(lines)
        for _ in range(200):
            changed = list(lines)
            for _ in range(rng.randint(1, 3)):
                op = rng.choice(("edit", "insert", "delete"))
                i = rng.randrange(len(changed)) if changed else 0
                if op == "edit" and changed:
                    changed[i] = f"row {rng.choice('abcd')}\n"
                elif op == "insert":
                    changed.insert(i, f"row {rng.choice('abcd')}\n")
                elif changed:
                    del changed[i]
            self.check_applies(current, "".join(changed))


class ShareTest(DraftsCase):
    def test_rewritten_share(self) -> None:
        base = " ".join(f"w{i}" for i in range(100))
        self.assertEqual(rewritten_share(base, base), 0.0)
        light = base.replace("w10 ", "x ").replace("w20 ", "y ").replace("w30 ", "z ")
        self.assertAlmostEqual(rewritten_share(base, light), 0.03)
        expanded = base + " " + " ".join(f"n{i}" for i in range(50))
        self.assertAlmostEqual(rewritten_share(base, expanded), round(1 - 100 / 150, 4))
        self.assertEqual(rewritten_share("", ""), 0.0)
        self.assertEqual(rewritten_share("", "new words"), 1.0)

    def test_share_against_input_and_parent(self) -> None:
        original = " ".join(f"w{i}" for i in range(40)) + "\n"
        pid = self.new_piece("refine", input_text=original)
        self.call("working", "new", "--piece", pid)
        self.call("working", "apply", "--piece", pid, "--pairs", self.pairs_file(
            [{"old": f"w{i} ", "new": f"r{i} "} for i in range(8)]))
        v1 = self.call("version", "save", "--piece", pid)["version"]
        self.assertEqual(self.assert_ok(self.state("share", "--piece", pid, "--version", v1))["rewritten_share"], 0.2)
        self.call("working", "apply", "--piece", pid, "--pairs", self.pairs_file([{"old": "w39", "new": "end"}]))
        v2 = self.call("version", "save", "--piece", pid)["version"]
        data = self.assert_ok(self.state("share", "--piece", pid, "--version", v2, "--against", "parent"))
        self.assertEqual(data["rewritten_share"], 0.025)
        self.assert_error(self.state("share", "--piece", pid, "--version", v1, "--against", "parent"), "not-found")
        ghost = self.new_piece()
        g1 = self.save(ghost, original)["version"]
        self.assertIsNone(self.call("piece", "show", ghost)["input_pasted"])
        self.assert_error(self.state("share", "--piece", ghost, "--version", g1), "not-found")


    def test_parent_share_ignores_edits_the_skill_did_not_make(self) -> None:
        pid = self.new_piece()
        text = " ".join(f"w{i}" for i in range(40)) + "\n"
        v1 = self.save(pid, text)["version"]
        clean = self.profile / "drafts" / pid / "v1.md"
        clean.write_text(text.replace("w1 w2 w3 w4 w5 w6 w7 w8 ", "the person typed these eight new words here "))
        self.call("working", "new", "--piece", pid, "--from-version", v1)
        self.call("working", "apply", "--piece", pid, "--pairs", self.pairs_file([{"old": "w39", "new": "end"}]))
        v2 = self.call("version", "save", "--piece", pid)["version"]
        share = self.call("share", "--piece", pid, "--version", v2, "--against", "parent")["rewritten_share"]
        self.assertEqual(share, 0.025)
        (self.scratch / f"gooder-writing-{os.getuid()}" / "working" / f"{v2}.base.md").unlink()
        fallback = self.call("share", "--piece", pid, "--version", v2, "--against", "parent")["rewritten_share"]
        self.assertEqual(fallback, 0.025)
        clean.write_text(text)
        self.assertEqual(self.call("share", "--piece", pid, "--version", v2, "--against", "parent")["rewritten_share"],
                         0.225)


class PruneAndFindTest(DraftsCase):
    def test_prunes_the_oldest_of_31_pieces(self) -> None:
        pieces = []
        for i in range(31):
            pieces.append(self.new_piece(key=f"key {i}"))
            self.save(pieces[-1], made_up(100 + i, 30))
        oldest = self.entry(f"{pieces[0]}-v1")
        self.assertTrue(oldest["pruned"])
        self.assertIsNone(oldest["path"])
        self.assertTrue(oldest["fingerprint"])
        self.assertFalse((self.profile / "drafts" / pieces[0]).exists())
        for pid in pieces[1:]:
            self.assertFalse(self.entry(f"{pid}-v1")["pruned"])
            self.assertTrue((self.profile / "drafts" / pid / "v1.md").exists())
        with self.assertRaises(GWError):
            self.call("version", "show", f"{pieces[0]}-v1")

    def test_abandoned_unsaved_pieces_are_dropped_past_thirty(self) -> None:
        abandoned = self.new_piece()
        for i in range(29):
            self.save(self.new_piece(key=f"k{i}"), made_up(200 + i, 25))
        self.assertTrue((self.profile / "drafts" / abandoned).exists())
        self.new_piece()
        self.assertFalse((self.profile / "drafts" / abandoned).exists())

    def test_find_by_key_and_text(self) -> None:
        landlord = self.new_piece(key="landlord")
        text = made_up(11, 60)
        self.save(landlord, text)
        boss = self.new_piece(key="boss quarterly report")
        self.save(boss, made_up(12, 60))
        self.assertEqual(len(self.call("piece", "find")["candidates"]), 2)
        by_key = self.call("piece", "find", "--context-key", "Landlord")["candidates"]
        self.assertEqual(by_key, [{"piece": landlord, "context_key": "landlord", "score": 1.0}])
        partial = self.call("piece", "find", "--context-key", "quarterly report")["candidates"]
        self.assertEqual([c["piece"] for c in partial], [boss])
        trimmed = "\n".join(text.split("\n")[1:4])
        by_text = self.call("piece", "find", "--text", self.text_file(trimmed))["candidates"]
        self.assertEqual([c["piece"] for c in by_text], [landlord])
        self.assertEqual(self.call("piece", "find", "--text", self.text_file("too short to match"))["candidates"], [])


if __name__ == "__main__":
    unittest.main()
