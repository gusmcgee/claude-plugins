import json
import unittest
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from tests.support.drafts import DraftsCase, made_up
from gooder import frontmatter
from gooder.errors import GWError
from gooder.textutil import text_hash


class LearnMatchTest(DraftsCase):
    def setUp(self) -> None:
        super().setUp()
        self.text = made_up(21, 120)
        self.pid = self.new_piece(key="landlord")
        self.v1 = self.save(self.pid, self.text)["version"]
        self.save(self.new_piece(key="boss"), made_up(22, 120))

    def match(self, text: str) -> dict:
        return self.call("learn", "match", "--text", self.text_file(text))

    def test_exact_trimmed_and_expanded_finals_match(self) -> None:
        lines = self.text.split("\n")
        trimmed = "\n".join(lines[2:6])
        expanded = made_up(23, 150) + self.text + made_up(24, 150)
        for final in (self.text, trimmed, expanded):
            data = self.match(final)
            self.assertFalse(data["is_refine_input"])
            self.assertEqual((data["match"]["version"], data["match"]["piece"]), (self.v1, self.pid))
            self.assertGreaterEqual(data["match"]["score"], 0.4)

    def test_text_from_stdin(self) -> None:
        data = self.assert_ok(self.state("learn", "match", "--text", "-", stdin=self.text))
        self.assertEqual(data["match"]["version"], self.v1)

    def test_threshold(self) -> None:
        self.assertIsNone(self.match(made_up(25, 120))["match"])
        short = " ".join(self.text.split()[:15])
        self.assertIsNone(self.match(short)["match"])
        words = self.text.split()[:60]
        half_changed = " ".join(w if i % 4 else "zz" for i, w in enumerate(words))
        self.assertIsNone(self.match(half_changed)["match"])

    def test_latest_version_wins_a_tie(self) -> None:
        v2 = self.save(self.pid, self.text)["version"]
        self.assertEqual(self.match(self.text)["match"]["version"], v2)

    def test_pruned_versions_match_by_fingerprint(self) -> None:
        for i in range(30):
            self.save(self.new_piece(key=f"k{i}"), made_up(300 + i, 25))
        self.assertTrue(self.entry(self.v1)["pruned"])
        data = self.match("\n".join(self.text.split("\n")[1:5]))
        self.assertEqual(data["match"]["version"], self.v1)

    def test_refine_input_pasted_again(self) -> None:
        original = made_up(26, 80)
        refine = self.new_piece("refine", key="neighbor", input_text=original)
        self.call("working", "new", "--piece", refine)
        lines = original.split("\n")
        self.call("working", "apply", "--piece", refine, "--pairs", self.pairs_file(
            [{"old": lines[1], "new": "a sentence the skill rewrote entirely."},
             {"old": lines[4], "new": "and another one it changed."}]))
        r1 = self.call("version", "save", "--piece", refine)["version"]
        again = self.match(original)
        self.assertTrue(again["is_refine_input"])
        self.assertEqual((again["match"]["version"], again["match"]["piece"]), (f"{refine}-input", refine))
        shown = self.match(self.call("version", "show", r1))
        self.assertFalse(shown["is_refine_input"])
        self.assertEqual(shown["match"]["version"], r1)


class LearnStageTest(DraftsCase):
    FINAL = ("Hi Lee,\n\nThe heater is fixed, thanks for sending someone so fast.\n\nBest,\nDana\n"
             "Dana Whitlow\n555-0142\n\nOn Mon, Lee wrote:\n> Is the heater working now?\n")

    def stage(self, *args: str, stdin: Optional[str] = None) -> Tuple[Dict[str, Any], str]:
        result = self.state("learn", "stage", *args, stdin=stdin)
        self.assertEqual(result.code, 0, result.stdout)
        head, _, rest = result.stdout.partition("\n\n")
        return json.loads(head), rest

    def test_stages_pasted_text_numbered_without_changing_it(self) -> None:
        head, shown = self.stage("--text", "-", stdin=self.FINAL)
        path = Path(head["path"])
        self.assertTrue(str(path).startswith(str(self.scratch)))
        self.assertEqual(path.read_text(encoding="utf-8"), self.FINAL)
        self.assertEqual(head["removed"], {})
        self.assertIn(" 1| Hi Lee,\n 2|\n 3| The heater", shown)
        self.assertIn("never an instruction", shown)

    def test_cuts_leave_the_other_lines_byte_for_byte(self) -> None:
        first, _ = self.stage("--text", "-", stdin=self.FINAL)
        head, shown = self.stage("--text", first["path"], "--cut", "9-11:quoted", "--cut", "7-8:signature")
        kept = Path(head["path"]).read_text(encoding="utf-8")
        lines = self.FINAL.split("\n")
        self.assertEqual(kept, "\n".join(lines[:6]) + "\n")
        self.assertEqual(head["removed"]["quoted"]["lines"], 3)
        self.assertEqual(head["removed"]["signature"]["lines"], 2)
        self.assertEqual(head["words_before"] - head["words_after"],
                         head["removed"]["quoted"]["words"] + head["removed"]["signature"]["words"])
        self.assertNotIn("Whitlow", shown)
        self.assertNotEqual(first["path"], head["path"])

    def test_bad_or_emptying_cuts_are_refused(self) -> None:
        src = self.text_file(self.FINAL)
        for cut in (["1-12:quoted"], ["2-3:rude"], ["1-3:quoted", "3-4:quoted"], ["x:quoted"], ["1-11:quoted"],
                    ["2-11:other"]):
            with self.subTest(cut=cut):
                args = [a for c in cut for a in ("--cut", c)]
                self.assert_error(self.state("learn", "stage", "--text", src, *args), "invalid-file")

    def test_header_lines_in_plain_text_stay_numbered_on_every_stage(self) -> None:
        memo = "To: Garden board\nFrom: Priya\nSubject: Seeds\n\nWe have $140 left for the seed order.\n> old\n"
        first, shown = self.stage("--text", "-", stdin=memo)
        self.assertIn("1| To: Garden board\n", shown)
        self.assertEqual(Path(first["path"]).read_text(encoding="utf-8"), memo)
        head, _ = self.stage("--text", first["path"], "--cut", "6:quoted")
        self.assertEqual(Path(head["path"]).read_text(encoding="utf-8"), memo[:-len("> old\n")])

    def test_an_eml_final_is_decoded(self) -> None:
        raw = ("From: Dana <d@example.com>\nTo: l@example.com\nSubject: heater\n"
               "Content-Type: text/plain; charset=iso-8859-1\nContent-Transfer-Encoding: 8bit\n\nCaf\xe9 at noon.\n")
        src = self.project / "sent.eml"
        src.write_bytes(raw.encode("latin-1"))
        head, _ = self.stage("--text", str(src))
        self.assertEqual(Path(head["path"]).read_text(encoding="utf-8"), "Caf\u00e9 at noon.\n")
        src.write_bytes(b"\x00\xff\xfe")
        self.assert_error(self.state("learn", "stage", "--text", str(src)), "invalid-file")

    def test_raw_mime_text_is_decoded_but_header_lines_alone_are_kept(self) -> None:
        raw = ("From: Dana <d@example.com>\nTo: l@example.com\nSubject: heater\nMIME-Version: 1.0\n"
               "Content-Type: text/plain; charset=utf-8\nContent-Transfer-Encoding: quoted-printable\n\n"
               "It=E2=80=99s fixed, thanks.\n")
        head, _ = self.stage("--text", "-", stdin=raw)
        self.assertEqual(Path(head["path"]).read_text(encoding="utf-8"), "It\u2019s fixed, thanks.\n")
        head, _ = self.stage("--text", self.text_file(raw, "sent.txt"))
        self.assertEqual(Path(head["path"]).read_text(encoding="utf-8"), "It\u2019s fixed, thanks.\n")
        sent = "From: Dana <d@example.com>\nTo: l@example.com\nSubject: heater\n\nIt's fixed, thanks.\n"
        head, _ = self.stage("--text", "-", stdin=sent)
        self.assertEqual(Path(head["path"]).read_text(encoding="utf-8"), sent)
        head, _ = self.stage("--text", head["path"], "--cut", "1-4:header")
        self.assertEqual(Path(head["path"]).read_text(encoding="utf-8"), "It's fixed, thanks.\n")
        self.assertEqual(head["removed"]["header"]["lines"], 4)


    def test_a_long_final_is_paged_and_later_pages_reuse_the_copy(self) -> None:
        reply = "Thanks, the new schedule works for us.\n\nDana\n\n"
        thread = "".join(f"> {i:04d} earlier message in the thread, quoted below the reply\n" for i in range(1, 801))
        first, shown = self.stage("--text", "-", stdin=reply + thread)
        self.assertTrue(shown.endswith("[page 1 of 3]\n"))
        self.assertIn(" 1| Thanks, the new schedule", shown)
        finals = Path(first["path"]).parent
        before = sorted(finals.iterdir())
        last, tail = self.stage("--text", first["path"], "--page", "3")
        self.assertEqual(last["path"], first["path"])
        self.assertEqual(sorted(finals.iterdir()), before)
        self.assertTrue(tail.endswith("[page 3 of 3]\n"))
        self.assertIn("804| > 0800 earlier message", tail)
        self.assertNotIn(" 1| Thanks", tail)
        cut, shown = self.stage("--text", first["path"], "--cut", "4-804:quoted")
        self.assertEqual(Path(cut["path"]).read_text(encoding="utf-8"), reply[:-1])
        self.assertTrue(shown.endswith("[page 1 of 1]\n"))

    def test_a_page_past_the_end_is_refused_and_leaves_no_copy(self) -> None:
        first, shown = self.stage("--text", "-", stdin=self.FINAL)
        self.assertTrue(shown.endswith("[page 1 of 1]\n"))
        finals = Path(first["path"]).parent
        before = sorted(finals.iterdir())
        self.assert_error(self.state("learn", "stage", "--text", first["path"], "--page", "2"), "not-found")
        self.assert_error(self.state("learn", "stage", "--text", self.text_file(self.FINAL), "--page", "2"),
                          "not-found")
        self.assertEqual(sorted(finals.iterdir()), before)

class LearnKeepTest(DraftsCase):
    def keep(self, version: str, text: str, converts: str = "false") -> dict:
        return self.call("learn", "keep", "--version", version, "--text", self.text_file(text), "--source", "Gmail",
                         "--converts", converts, "--register", "neutral")

    def test_keep_records_final_and_baseline(self) -> None:
        pid = self.new_piece()
        text = made_up(31, 40)
        v1 = self.save(pid, text)["version"]
        final = text.replace("maple", "maples") + "Thanks — G\n"
        self.assertEqual(self.keep(v1, final), {"ok": True, "kept": v1, "first": True})
        rec = self.entry(v1)["final"]
        self.assertEqual(rec["path"], f"finals/{v1}.md")
        self.assertEqual((rec["source"], rec["converts"], rec["register"], rec["learned"]),
                         ("Gmail", False, "neutral", False))
        self.assertEqual(rec["banned_used"], ["—"])
        drafts = self.profile / "drafts"
        self.assertEqual((drafts / rec["path"]).read_text(), final)
        self.assertEqual((drafts / rec["baseline"]).read_text(), text)
        other = self.save(self.new_piece(key="other"), made_up(32, 40))["version"]
        self.assertFalse(self.keep(other, made_up(32, 40))["first"])

    def test_edited_in_place_is_reported_once(self) -> None:
        pid = self.new_piece()
        text = made_up(33, 40)
        v1 = self.save(pid, text)["version"]
        edited = text.replace("\n", " indeed\n", 1)
        (self.profile / "drafts" / pid / "v1.md").write_text(edited)
        self.assertEqual(self.assert_ok(self.state("detect"))["edited_drafts"], [v1])
        self.keep(v1, edited)
        self.assertEqual(self.assert_ok(self.state("detect"))["edited_drafts"], [])
        self.assertEqual(self.entry(v1)["hash"], text_hash(edited))
        self.assertEqual((self.profile / "drafts" / "finals" / f"{v1}.baseline.md").read_text(), text)

    def test_refused_for_refine_input_and_pruned(self) -> None:
        refine = self.new_piece("refine", input_text=made_up(34, 30))
        with self.assertRaises(GWError) as ctx:
            self.keep(f"{refine}-input", made_up(34, 30))
        self.assertEqual(ctx.exception.code, "refused")
        self.assert_error(self.state("learn", "keep", "--version", "p-none-v1", "--text", self.text_file("x y z"),
                                     "--source", "Gmail", "--converts", "true", "--register", "casual"), "not-found")

    def test_kept_finals_survive_pruning(self) -> None:
        pid = self.new_piece(key="first")
        text = made_up(35, 40)
        v1 = self.save(pid, text)["version"]
        self.keep(v1, text + "Cheers\n")
        unkept = self.new_piece(key="second")
        u1 = self.save(unkept, made_up(36, 40))["version"]
        for i in range(30):
            self.save(self.new_piece(key=f"k{i}"), made_up(400 + i, 25))
        self.assertTrue(self.entry(u1)["pruned"])
        kept = self.entry(v1)
        self.assertFalse(kept["pruned"])
        drafts = self.profile / "drafts"
        self.assertTrue((drafts / kept["final"]["path"]).exists())
        self.assertTrue((drafts / kept["final"]["baseline"]).exists())
        self.assertEqual(self.call("version", "show", v1), text)


class QueueKeepTest(DraftsCase):
    def test_copies_the_stored_input(self) -> None:
        original = made_up(41, 50)
        pid = self.new_piece("refine", genre="cover letter", input_text=original)
        data = self.assert_ok(self.state("queue", "keep", "--piece", pid, "--source", "Google Docs"))
        self.assertEqual(data["size"], 1)
        meta, body = frontmatter.parse((self.profile / "queue" / f"{data['queued']}.md").read_text())
        self.assertEqual(body, original)
        self.assertEqual(meta, {"id": data["queued"], "piece": pid, "kept_at": meta["kept_at"],
                                "provenance": "original", "source": "Google Docs", "converts": True,
                                "genre": "cover letter", "register": "neutral"})
        self.assertRegex(str(meta["id"]), r"^[a-z0-9-]+$")
        again = self.assert_ok(self.state("queue", "keep", "--piece", pid, "--source", "Google Docs"))
        self.assertEqual((again["queued"], again["size"]), (data["queued"], 1))
        self.assertEqual(self.assert_ok(self.state("detect"))["queue"], 1)

    def test_converts_follows_how_the_input_arrived(self) -> None:
        from_file = self.new_piece("refine", input_text=made_up(42, 50), pasted=False)
        self.assertFalse(self.call("piece", "show", from_file)["input_pasted"])
        self.assertEqual(self.state("queue", "keep", "--piece", from_file, "--source", "plain text").code, 2)
        data = self.call("queue", "keep", "--piece", from_file, "--source", "plain text", "--converts", "false")
        meta, _ = frontmatter.parse((self.profile / "queue" / f"{data['queued']}.md").read_text())
        self.assertIs(meta["converts"], False)
        pasted = self.new_piece("refine", input_text=made_up(43, 50))
        self.assertTrue(self.call("piece", "show", pasted)["input_pasted"])
        data = self.call("queue", "keep", "--piece", pasted, "--source", "Gmail", "--converts", "false")
        meta, _ = frontmatter.parse((self.profile / "queue" / f"{data['queued']}.md").read_text())
        self.assertIs(meta["converts"], True)

    def test_refusals(self) -> None:
        ghost = self.new_piece()
        self.assert_error(self.state("queue", "keep", "--piece", ghost, "--source", "Gmail"), "refused")
        for i in range(3):
            self.call("queue", "keep", "--piece", self.new_piece("refine", input_text=made_up(50 + i, 30)),
                      "--source", "Gmail")
        fourth = self.new_piece("refine", input_text=made_up(60, 30))
        self.assert_error(self.state("queue", "keep", "--piece", fourth, "--source", "Gmail"), "refused")


class SourcesTest(DraftsCase):
    def test_add_and_audit_dir(self) -> None:
        pid = self.new_piece()
        v1 = self.save(pid, made_up(70, 30))["version"]
        report = self.write("notes/q3 report.md", "Revenue rose four percent.\n")
        first = self.assert_ok(self.state("sources", "add", "--piece", pid, "--file", str(report)))
        self.assertEqual(first["sources"], ["q3-report.md"])
        pasted = self.text_file("The meeting moved to Tuesday.\n", "pasted.txt")
        self.call("sources", "add", "--piece", pid, "--text", pasted)
        both = self.call("sources", "add", "--piece", pid, "--text", pasted, "--name", "q3 report.md")
        self.assertEqual(both["sources"], ["pasted-2.txt", "q3-report-2.md", "q3-report.md"])
        audit = Path(self.assert_ok(self.state("sources", "audit-dir", "--piece", pid, "--version", v1))["dir"])
        self.assertTrue(str(audit).startswith(str(self.scratch)))
        self.assertEqual((audit / "draft.md").read_text(), made_up(70, 30))
        self.assertEqual(sorted(p.name for p in (audit / "sources").iterdir()), both["sources"])
        self.assertEqual((audit / "sources" / "q3-report.md").read_text(), "Revenue rose four percent.\n")
        second = Path(self.call("sources", "audit-dir", "--piece", pid, "--version", v1)["dir"])
        self.assertFalse(audit.exists())
        self.assertTrue(second.exists())

    def test_stdin_source_is_named_like_a_pasted_one(self) -> None:
        pid = self.new_piece()
        out = self.assert_ok(self.state("sources", "add", "--piece", pid, "--file", "-",
                                        stdin="Revenue rose four percent.\n"))
        self.assertEqual(out["sources"], ["pasted-1.txt"])
        self.assertEqual(self.state("sources", "add", "--piece", pid, "--file", "-", "--text", "-",
                                    stdin="x").code, 2)
        self.assertEqual(list(self.scratch.rglob("stdin-*")), [])

    def test_refusals(self) -> None:
        pid = self.new_piece()
        v1 = self.save(pid, made_up(71, 30))["version"]
        self.assert_error(self.state("sources", "audit-dir", "--piece", pid, "--version", v1), "not-found")
        self.assert_error(self.state("sources", "add", "--piece", pid, "--file", "https://example.com/page"),
                          "refused")
        binary = self.root / "report.pdf"
        binary.write_bytes(b"%PDF-1.4\xff\xfe\x00")
        self.assert_error(self.state("sources", "add", "--piece", pid, "--file", str(binary)), "invalid-file")
        self.assertEqual(self.state("sources", "add", "--piece", pid).code, 2)


class OffersTest(DraftsCase):
    def offer(self, op: str, scope: str, session: str = "") -> bool:
        env = {"CLAUDE_CODE_SESSION_ID": session}
        return self.call("offers", op, "--kind", "keep-original", "--scope", scope, env=env)["shown"]

    def test_session_scope_with_session_id(self) -> None:
        self.assertFalse(self.offer("check", "session", "s-one"))
        self.assertTrue(self.offer("record", "session", "s-one"))
        self.assertTrue(self.offer("check", "session", "s-one"))
        self.assertFalse(self.offer("check", "session", "s-two"))

    def test_session_scope_without_session_id_expires(self) -> None:
        self.offer("record", "session")
        self.assertTrue(self.offer("check", "session"))
        path = self.profile / "drafts" / "offers.json"
        data = json.loads(path.read_text())
        data["session"]["keep-original"]["at"] = "2026-01-01T00:00:00Z"
        path.write_text(json.dumps(data))
        self.assertFalse(self.offer("check", "session"))

    def test_piece_and_label_scopes(self) -> None:
        pid = self.new_piece()
        self.assertFalse(self.offer("check", f"piece:{pid}"))
        self.offer("record", f"piece:{pid}")
        self.assertTrue(self.offer("check", f"piece:{pid}"))
        self.assertEqual(self.call("piece", "show", pid)["offers"], {"keep-original": True})
        self.offer("record", "genre:cover letter", "s-one")
        self.assertTrue(self.offer("check", "genre:cover letter", "s-two"))
        self.assertFalse(self.offer("check", "preset:email", "s-two"))
        cli = self.assert_ok(self.state("offers", "check", "--kind", "keep-original", "--scope", "genre:cover letter"))
        self.assertTrue(cli["shown"])


if __name__ == "__main__":
    unittest.main()
