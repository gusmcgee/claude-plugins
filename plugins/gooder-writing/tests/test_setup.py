import base64
import json
import os
import subprocess
from pathlib import Path
from typing import List

from tests.support.harness import GWTestCase
from tests.support.sample_fixtures import prose, write_json


class SetupTestCase(GWTestCase):
    def init(self) -> None:
        self.assert_ok(self.state("setup", "init"))

    def git_log(self) -> List[str]:
        out = subprocess.run(["git", "-C", str(self.profile), "log", "--format=%s"], capture_output=True, text=True,
                             stdin=subprocess.DEVNULL)
        return out.stdout.strip().splitlines()

    def setup_state(self) -> dict:
        return json.loads((self.profile / ".setup-state").read_text())


class InitTest(SetupTestCase):
    def test_fresh_init_builds_the_skeleton(self) -> None:
        data = self.assert_ok(self.state("setup", "init"))
        self.assertEqual(data["profile"], str(self.profile))
        self.assertTrue((self.profile / ".git").is_dir())
        self.assertEqual((self.profile / ".gitignore").read_text().split()[:2], ["drafts/", ".intake/"])
        self.assertFalse((self.profile / "gitignore").exists())
        self.assertTrue((self.profile / "voice.md").read_text().startswith("# Voice"))
        self.assertTrue((self.profile / "presets.md").exists())
        self.assertFalse((self.profile / "charset.json").exists())
        self.assertEqual(self.setup_state(), {"step": 0, "run": None, "data": {}, "format": 2})
        self.assertEqual(self.git_log(), ["Start setup"])
        self.assertFalse(self.profile.with_name(self.profile.name + ".tmp").exists())
        status = subprocess.run(["git", "-C", str(self.profile), "status", "--porcelain"], capture_output=True,
                                text=True, stdin=subprocess.DEVNULL).stdout
        self.assertEqual(status, "")
        detect = self.assert_ok(self.state("detect"))
        self.assertEqual((detect["state"], detect["resume_step"]), ("resume", 0))

    def test_empty_folder_is_reused(self) -> None:
        self.profile.mkdir(parents=True)
        (self.profile / ".DS_Store").write_text("x")
        (self.profile / "desktop.ini").write_text("x")
        self.init()
        self.assertFalse((self.profile / ".DS_Store").exists())
        self.assertTrue((self.profile / ".setup-state").exists())

    def test_folder_with_other_files_is_refused(self) -> None:
        for extra in ("notes.txt", ".git"):
            with self.subTest(extra=extra):
                self.profile.mkdir(parents=True, exist_ok=True)
                (self.profile / extra).write_text("mine")
                data = self.assert_error(self.state("setup", "init"), "refused")
                self.assertIn(extra, data["error"]["message"])
                self.assertEqual((self.profile / extra).read_text(), "mine")
                (self.profile / extra).unlink()

    def test_existing_profile_and_running_setup_are_refused(self) -> None:
        self.init()
        self.assertIn("resume", self.assert_error(self.state("setup", "init"), "refused")["error"]["message"])
        (self.profile / ".setup-state").unlink()
        self.assertIn("already holds", self.assert_error(self.state("setup", "init"), "refused")["error"]["message"])

    def test_symlinked_folder_is_refused(self) -> None:
        target = self.root / "elsewhere"
        target.mkdir()
        self.profile.parent.mkdir(parents=True)
        self.profile.symlink_to(target)
        self.assertIn("link", self.assert_error(self.state("setup", "init"), "refused")["error"]["message"])
        self.profile.unlink()
        self.profile.symlink_to(self.root / "missing")
        self.assert_error(self.state("setup", "init"), "refused")

    def test_os_errors_come_back_as_one_json_line(self) -> None:
        (self.home / ".claude").write_text("a file where a folder should be")
        data = self.assert_error(self.state("setup", "init"), "refused")
        self.assertIn(str(self.profile.parent), data["error"]["message"])

    def test_leftover_tmp_from_an_interrupted_init_is_replaced(self) -> None:
        tmp = self.profile.with_name(self.profile.name + ".tmp")
        (tmp / "samples").mkdir(parents=True)
        (tmp / "voice.md").write_text("half written")
        self.init()
        self.assertFalse(tmp.exists())
        self.assertTrue((self.profile / "voice.md").read_text().startswith("# Voice"))

    def test_failed_init_leaves_no_profile(self) -> None:
        bad = self.root / "bad.gitconfig"
        bad.write_text("[broken\n")
        self.assert_error(self.state("setup", "init", env={"GIT_CONFIG_GLOBAL": str(bad)}), "git-failed")
        self.assertFalse(self.profile.exists())
        self.assertFalse(self.profile.with_name(self.profile.name + ".tmp").exists())
        self.assertEqual(self.assert_ok(self.state("detect"))["state"], "fresh")


class CheckpointTest(SetupTestCase):
    def test_checkpoints_commit_and_resume(self) -> None:
        self.init()
        data_file = write_json(self.root / "d.json", {"presets": [{"id": "email"}]})
        self.assertEqual(self.assert_ok(self.state("setup", "checkpoint", "--step", "4", "--data", str(data_file))),
                         {"ok": True, "step": 4})
        write_json(data_file, {"charset": {"banned": []}})
        self.assert_ok(self.state("setup", "checkpoint", "--step", "5", "--data", str(data_file)))
        state = self.setup_state()
        self.assertEqual(state["step"], 5)
        self.assertEqual(set(state["data"]), {"presets", "charset"})
        self.assertEqual(self.git_log()[:2], ["Setup step 5: presets", "Setup step 4: tag"])
        detect = self.assert_ok(self.state("detect"))
        self.assertEqual((detect["state"], detect["resume_step"]), ("resume", 5))

    def test_checkpoint_needs_running_setup(self) -> None:
        self.assert_error(self.state("setup", "checkpoint", "--step", "1"), "no-profile")
        self.init()
        self.assert_ok(self.state("setup", "finish"))
        self.assert_error(self.state("setup", "checkpoint", "--step", "1"), "refused")

    def test_bad_step_and_data(self) -> None:
        self.init()
        self.assertEqual(self.state("setup", "checkpoint", "--step", "12").code, 2)
        bad = self.root / "bad.json"
        bad.write_text("[1]")
        self.assert_error(self.state("setup", "checkpoint", "--step", "2", "--data", str(bad)), "invalid-file")

    def test_finish(self) -> None:
        self.init()
        self.write("a.txt", prose(30, 1), base=self.root / "in")
        self.assert_ok(self.state("setup", "collect", "--folder", str(self.root / "in")))
        self.assertEqual(self.assert_ok(self.state("setup", "finish")), {"ok": True})
        self.assertFalse((self.profile / ".setup-state").exists())
        self.assertFalse((self.profile / ".intake").exists())
        self.assertEqual(self.git_log()[0], "Finish setup")
        self.assertEqual(self.assert_ok(self.state("detect"))["state"], "ready")


class CharsetTest(SetupTestCase):
    def test_write_and_validate(self) -> None:
        self.init()
        rules = write_json(self.root / "c.json", {"banned": ["\u2014", "\u2014"], "warned": ["\u201c"],
                                                  "exempt_quoted": True})
        self.assert_ok(self.state("charset", "write", "--file", str(rules)))
        saved = json.loads((self.profile / "charset.json").read_text())
        self.assertEqual(saved, {"banned": ["\u2014"], "warned": ["\u201c"], "exempt_quoted": True})
        self.assertEqual(self.git_log()[0], "Write character rules")
        for bad in ({"banned": ["ab"], "warned": [], "exempt_quoted": True},
                    {"banned": ["x"], "warned": ["x"], "exempt_quoted": True},
                    {"banned": [], "warned": []}):
            with self.subTest(bad=bad):
                write_json(rules, bad)
                self.assert_error(self.state("charset", "write", "--file", str(rules)), "invalid-file")

    def test_codepoint_names_and_yaml(self) -> None:
        self.init()
        rules = self.root / "c.yaml"
        rules.write_text('banned: ["U+2026", "\\u00a0"]\nwarned: ["u+201C"]\nexempt_quoted: true\n', encoding="utf-8")
        self.assert_ok(self.state("charset", "write", "--file", str(rules)))
        saved = json.loads((self.profile / "charset.json").read_text())
        self.assertEqual(saved, {"banned": ["\u2026", "\u00a0"], "warned": ["\u201c"], "exempt_quoted": True})


class CollectTest(SetupTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.folder = self.root / "writing"
        self.folder.mkdir()

    def add_file(self, rel: str, text: str, age_days: float = 0) -> Path:
        path = self.write(rel, text, base=self.folder)
        t = 1_800_000_000 - age_days * 86400
        os.utime(path, (t, t))
        return path

    def collect(self, *extra: str) -> dict:
        return self.assert_ok(self.state("setup", "collect", "--folder", str(self.folder), *extra))

    def test_needs_a_profile(self) -> None:
        self.assert_error(self.state("setup", "collect", "--folder", str(self.folder)), "no-profile")

    def test_reads_text_markdown_and_names_unreadable_files(self) -> None:
        self.init()
        self.add_file("a.txt", prose(40, 1), 1)
        self.add_file("sub/b.md", prose(50, 2), 2)
        self.add_file("c.docx", "binary")
        self.add_file("d.pdf", "binary")
        self.add_file("e.png", "binary")
        (self.folder / "f.txt").write_bytes(b"caf\xe9 latin-1 text")
        self.add_file("g.txt", "  \n\n")
        self.add_file(".hidden.txt", prose(10, 3))
        data = self.collect()
        by_name = {f["name"]: f for f in data["files"]}
        self.assertNotIn(".hidden.txt", by_name)
        self.assertEqual([f["name"] for f in data["files"] if f["status"] == "ok"], ["a.txt", "sub/b.md"])
        self.assertEqual(by_name["a.txt"]["words"], 40)
        self.assertIn("export it as plain text", by_name["c.docx"]["reason"])
        self.assertIn("PDF", by_name["d.pdf"]["reason"])
        self.assertEqual(by_name["e.png"]["status"], "unreadable")
        self.assertIn("UTF-8", by_name["f.txt"]["reason"])
        self.assertIn("empty", by_name["g.txt"]["reason"])
        self.assertIsNone(by_name["c.docx"]["words"])
        staged = Path(by_name["a.txt"]["path"])
        self.assertTrue(staged.is_file())
        self.assertIn(str(self.profile / ".intake" / data["run"]), str(staged))
        self.assertEqual(staged.read_text(), prose(40, 1))
        self.assertEqual(self.setup_state()["run"], data["run"])

    def test_intake_caps_take_the_most_recent(self) -> None:
        self.init()
        for i in range(5):
            self.add_file(f"f{i}.txt", prose(100, i + 1), age_days=i)
        data = self.collect("--max-files", "3")
        self.assertEqual([(f["name"], f["status"]) for f in data["files"]],
                         [("f0.txt", "ok"), ("f1.txt", "ok"), ("f2.txt", "ok"),
                          ("f3.txt", "over-intake"), ("f4.txt", "over-intake")])
        self.assertIn("3-file", data["files"][3]["reason"])
        data = self.collect("--max-words", "250")
        self.assertEqual([f["name"] for f in data["files"] if f["status"] == "ok"], ["f0.txt", "f1.txt"])
        self.assertIn("250-word", data["files"][2]["reason"])

    def test_word_cap_still_fills_with_smaller_older_files(self) -> None:
        self.init()
        self.add_file("new-long.txt", prose(400, 1), age_days=0)
        self.add_file("old-short.txt", prose(50, 2), age_days=5)
        data = self.collect("--max-words", "300")
        status = {f["name"]: f["status"] for f in data["files"]}
        self.assertEqual(status, {"new-long.txt": "over-intake", "old-short.txt": "ok"})

    def test_eml_is_parsed_to_its_text_body(self) -> None:
        self.init()
        body = prose(30, 4)
        self.add_file("plain.eml", (
            "From: Someone <someone@example.com>\nTo: Friend <friend@example.com>\nSubject: Saturday\n"
            "Date: Tue, 03 Mar 2026 10:00:00 +0000\nMIME-Version: 1.0\n"
            "Content-Type: multipart/alternative; boundary=\"XX\"\n\n--XX\n"
            "Content-Type: text/plain; charset=\"utf-8\"\nContent-Transfer-Encoding: quoted-printable\n\n"
            + body.replace("\n", "\r\n") + "Caf=C3=A9 at noon.\n--XX\nContent-Type: text/html\n\n<p>html copy</p>\n"
            "--XX--\n"), age_days=30)
        self.add_file("html-only.eml", "From: a@example.com\nContent-Type: text/html\n\n<p>hi there</p>\n")
        data = self.collect()
        by_name = {f["name"]: f for f in data["files"]}
        self.assertEqual(by_name["plain.eml"]["status"], "ok")
        staged = Path(by_name["plain.eml"]["path"]).read_text()
        self.assertEqual(staged, body + "Caf\u00e9 at noon.")
        self.assertNotIn("Subject", staged)
        self.assertNotIn("html copy", staged)
        self.assertEqual(by_name["html-only.eml"]["status"], "unreadable")
        self.assertIn("HTML", by_name["html-only.eml"]["reason"])
        manifest = json.loads((self.profile / ".intake" / data["run"] / "manifest.json").read_text())
        self.assertEqual(manifest["files"][0]["date"], "2026-03-03")
        self.assertEqual(manifest["files"][0]["from"], "Someone <someone@example.com>")
        printed = self.state("samples", "print", "--run", data["run"]).stdout
        self.assertIn("email from Someone <someone@example.com>", printed)

    def test_raw_mime_text_is_decoded_but_a_memo_is_not(self) -> None:
        self.init()
        body = prose(30, 5)
        (self.folder / "sent.txt").write_bytes(
            b"From: Someone <someone@example.com>\nTo: friend@example.com\nSubject: Saturday\n"
            b"MIME-Version: 1.0\nContent-Type: text/plain; charset=utf-8\n"
            b"Content-Transfer-Encoding: quoted-printable\n\n" + body.encode("ascii") + b"Caf=C3=A9 at noon.\n")
        memo = "Memo No. 4 for Dec. 3, 2026\n\nTO: Garden board\nFROM: Priya\nSUBJECT: Seeds\n\n" + prose(30, 6)
        self.add_file("memo.txt", memo)
        export = "From: Someone <someone@example.com>\nSent: Tuesday, March 3, 2026\nTo: Lee\n\n" + prose(30, 7)
        self.add_file("export.txt", export)
        out = self.staged(self.collect())
        self.assertEqual(out["sent.txt"], body + "Caf\u00e9 at noon.\n")
        self.assertEqual(out["memo.txt"], memo)
        self.assertEqual(out["export.txt"], export)

    def eml(self, name: str, headers: str, body: bytes) -> str:
        path = self.folder / name
        path.write_bytes(headers.encode("ascii") + b"\n\n" + body)
        return name

    def staged(self, data: dict) -> dict:
        return {f["name"]: (Path(f["path"]).read_text(encoding="utf-8") if f["path"] else f["reason"])
                for f in data["files"]}

    def test_eml_charsets_decode_strictly(self) -> None:
        self.init()
        words = prose(25, 21).encode("ascii")
        self.eml("latin1.eml", "Content-Type: text/plain; charset=iso-8859-1\nContent-Transfer-Encoding: 8bit",
                 words + b"Caf\xe9 ok.\n")
        self.eml("ascii-cp1252.eml", "Content-Type: text/plain; charset=us-ascii\nContent-Transfer-Encoding: 8bit",
                 words + b"It\x92s \x93fine\x94.\n")
        self.eml("none-utf8.eml", "Content-Transfer-Encoding: 8bit", words + "Na\u00efve \u2014 ok.\n".encode("utf-8"))
        self.eml("declared-koi8.eml", "Content-Type: text/plain; charset=koi8-r\nContent-Transfer-Encoding: base64",
                 base64.b64encode(words + "\u043f\u0440\u0438\u0432\u0435\u0442\n".encode("koi8-r")))
        self.eml("bad-utf8.eml", "Content-Type: text/plain; charset=utf-8\nContent-Transfer-Encoding: 8bit",
                 words + b"broken \xff\xfe bytes\n")
        self.eml("unknown.eml", "Content-Type: text/plain; charset=x-made-up\nContent-Transfer-Encoding: 8bit",
                 words + b"\xe9\n")
        out = self.staged(self.collect())
        self.assertTrue(out["latin1.eml"].endswith("Caf\u00e9 ok.\n"))
        self.assertTrue(out["ascii-cp1252.eml"].endswith("It\u2019s \u201cfine\u201d.\n"))
        self.assertTrue(out["none-utf8.eml"].endswith("Na\u00efve \u2014 ok.\n"))
        self.assertTrue(out["declared-koi8.eml"].endswith("\u043f\u0440\u0438\u0432\u0435\u0442\n"))
        self.assertIn("encoding", out["bad-utf8.eml"])
        self.assertIn("encoding", out["unknown.eml"])
        for text in out.values():
            self.assertNotIn("\ufffd", text)

    def test_eml_keeps_a_replacement_character_the_source_had(self) -> None:
        self.init()
        self.eml("fffd.eml", "Content-Type: text/plain; charset=utf-8",
                 prose(25, 22).encode("ascii") + "odd \ufffd mark\n".encode("utf-8"))
        self.assertIn("\ufffd", self.staged(self.collect())["fffd.eml"])

    def test_format_flowed_is_unflowed(self) -> None:
        self.init()
        self.eml("flowed.eml", "Content-Type: text/plain; charset=utf-8; format=Flowed",
                 b"This line is long \r\nand flows on.\r\n \r\n From here, stuffed.\r\n>quoted \r\n>text\r\n"
                 b"-- \r\nSam\r\n" + prose(25, 23).encode("ascii"))
        self.eml("delsp.eml", "Content-Type: text/plain; format=flowed; delsp=yes",
                 b"Sup \r\nercalifragilistic word.\r\n" + prose(25, 24).encode("ascii"))
        self.eml("fixed.eml", "Content-Type: text/plain", b"Ends with a space \r\nstays.\r\n" + prose(25, 25).encode("ascii"))
        out = self.staged(self.collect())
        self.assertTrue(out["flowed.eml"].startswith(
            "This line is long and flows on.\n\nFrom here, stuffed.\n> quoted text\n-- \nSam\n"))
        self.assertTrue(out["delsp.eml"].startswith("Supercalifragilistic word.\n"))
        self.assertTrue(out["fixed.eml"].startswith("Ends with a space \nstays.\n"))

    def test_eml_date_orders_ahead_of_file_time(self) -> None:
        self.init()
        self.add_file("old-mail.eml", "Date: Tue, 03 Mar 2020 10:00:00 +0000\n\n" + prose(30, 1), age_days=0)
        self.add_file("note.txt", prose(30, 2), age_days=10)
        names = [f["name"] for f in self.collect()["files"]]
        self.assertEqual(names, ["note.txt", "old-mail.eml"])

    def test_duplicates_and_drafts_are_rejected(self) -> None:
        self.init()
        text = prose(60, 7)
        self.add_file("a.txt", text, 0)
        self.add_file("copy-of-a.txt", text, 1)
        draft = prose(60, 8)
        self.add_file("sent-draft.txt", draft, 2)
        self.write("drafts/p-1/v1.md", draft, base=self.profile)
        self.write("drafts/index.json", json.dumps({"version": 1, "entries": [{
            "version_id": "p-1-v1", "parent_id": None, "piece_id": "p-1", "hash": "x", "cell": "email",
            "voice_source": "preset:email", "posture": "ghostwrite", "tier": "standard", "length_target": None,
            "context_key": "k", "created": "2026-12-01T00:00:00Z", "path": "p-1/v1.md", "pruned": False,
            "fingerprint": None, "kind": "version", "final": None}]}), base=self.profile)
        by_name = {f["name"]: f for f in self.collect()["files"]}
        self.assertEqual(by_name["a.txt"]["status"], "ok")
        self.assertEqual(by_name["copy-of-a.txt"]["status"], "rejected")
        self.assertIn("a.txt", by_name["copy-of-a.txt"]["reason"])
        self.assertEqual(by_name["sent-draft.txt"]["status"], "rejected")
        self.assertIn("draft", by_name["sent-draft.txt"]["reason"])

    def test_refine_input_better_match_still_qualifies(self) -> None:
        self.init()
        mine = prose(60, 9)
        self.add_file("mine.txt", mine)
        entries = []
        for kind, rel, text in (("refine-input", "p-2/input.md", mine), ("version", "p-2/v1.md", prose(60, 10))):
            self.write(f"drafts/{rel}", text, base=self.profile)
            entries.append({"version_id": rel, "parent_id": None, "piece_id": "p-2", "hash": "x", "cell": "email",
                            "voice_source": "preset:email", "posture": "refine", "tier": "standard",
                            "length_target": None, "context_key": "k", "created": "2026-12-01T00:00:00Z",
                            "path": rel, "pruned": False, "fingerprint": None, "kind": kind, "final": None})
        self.write("drafts/index.json", json.dumps({"version": 1, "entries": entries}), base=self.profile)
        self.assertEqual(self.collect()["files"][0]["status"], "ok")

    def test_queue_items_come_first_outside_the_caps(self) -> None:
        self.init()
        self.write("queue/q-1.md", "---\nid: q-1\npiece: p-9\nkept_at: \"2026-12-01T10:00:00Z\"\n"
                   "provenance: original\nsource: \"pasted\"\nconverts: true\ngenre: email\nregister: casual\n---\n"
                   + prose(40, 11), base=self.profile)
        self.add_file("a.txt", prose(40, 12))
        self.add_file("b.txt", prose(40, 13), 1)
        data = self.collect("--max-files", "1")
        self.assertEqual([(f["name"], f["status"]) for f in data["files"]],
                         [("queue/q-1", "ok"), ("a.txt", "ok"), ("b.txt", "over-intake")])
        manifest = json.loads((self.profile / ".intake" / data["run"] / "manifest.json").read_text())
        self.assertEqual(manifest["files"][0]["queue"]["genre"], "email")
        self.assertEqual(manifest["files"][0]["date"], "2026-12-01")

    def test_missing_folder(self) -> None:
        self.init()
        self.assert_error(self.state("setup", "collect", "--folder", str(self.root / "nope")), "not-found")
