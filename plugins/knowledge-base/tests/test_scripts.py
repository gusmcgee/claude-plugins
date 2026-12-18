"""Regression tests for the skill's scripts, built from cases the cold runs hit.

Run from the plugin folder:  python3 -m unittest
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

SCRIPTS = Path(os.environ.get("KB_SCRIPTS") or Path(__file__).resolve().parent.parent / "skills" / "knowledge-base" / "scripts")


def run(script: str, *args: str, cwd: Path) -> str:
    r = subprocess.run([sys.executable, str(SCRIPTS / script), *args], cwd=cwd,
                       capture_output=True, text=True)
    return r.stdout + r.stderr


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.pile = self.tmp / "pile"
        self.pile.mkdir()

    def tearDown(self) -> None:
        for p in self.tmp.rglob("*"):
            if not p.is_symlink():
                p.chmod(0o755 if p.is_dir() else 0o644)
        self._tmp.cleanup()

    def write(self, rel: str, text: str, base: Path | None = None) -> Path:
        p = (base or self.pile) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def scan(self, mode: str = "path", name: str = "scan.json") -> list[dict]:
        out = self.tmp / name
        run("kb_scan.py", str(self.pile), "--id", mode, "--all", "--out", str(out), cwd=self.tmp)
        return json.loads(out.read_text())

    def make_kb(self, layout: str = "project", scheme: str = "file") -> Path:
        run("kb_init.py", "kb", "--name", "T", "--layout", layout, "--source-scheme", scheme,
            cwd=self.tmp)
        self.kb = self.tmp / "kb"
        self.cat = self.manifest()["categories"][0]
        return self.kb

    def manifest(self) -> dict:
        return json.loads((self.kb / "sources" / "manifest.json").read_text())

    def item(self, id_: str) -> dict:
        return next(i for i in self.manifest()["items"] if i["id"] == id_)

    def m(self, *args: str) -> str:
        return run("manifest.py", *args, cwd=self.kb)

    def capture(self, id_: str, doc: str, version: str, *extra: str, body: str = "",
                title: str = "") -> str:
        folder = doc.split("/")[0]
        self.write(doc, f'---\nid: "{id_}"\ntitle: {title or id_}\ntype: doc\nsource: "sources/x"\n'
                        f'version: "{version}"\ncovers: about {id_}\n---\n# {id_}\n{body}',
                   base=self.kb)
        (self.kb / folder).mkdir(exist_ok=True)
        return self.m("status", id_, "captured", "--file", doc, "--version", version,
                      "--name", id_, "--type", "doc", "--category", self.cat, *extra)

    def audit(self) -> str:
        run("kb_index.py", "--apply", cwd=self.kb)
        return run("kb_audit.py", cwd=self.kb)


class ScanTests(Base):
    def test_nfd_folder_names_give_nfc_ids(self) -> None:
        self.write(unicodedata.normalize("NFD", "Fotos de México/a.txt"), "x")
        path = self.scan()[0]["path"]
        self.assertTrue(unicodedata.is_normalized("NFC", path))

    def test_skips_autosaves_unzip_leftovers_and_lock_files(self) -> None:
        self.write("nb/.ipynb_checkpoints/a.txt", "autosave")
        self.write("__MACOSX/b.txt", "junk")
        self.write("~$draft.docx", "lock")
        self.write("real.txt", "real")
        self.assertEqual([i["path"] for i in self.scan()], ["real.txt"])

    @unittest.skipIf(os.geteuid() == 0, "root reads everything")
    def test_spreadsheets_slides_audio_and_archives_are_listed_by_default(self) -> None:
        for f in ("budget.xlsx", "talk.pptx", "memo.m4a", "papers.zip", "refs.bib", "photo.jpg"):
            self.write(f, "x")
        out = self.tmp / "default.json"
        run("kb_scan.py", str(self.pile), "--out", str(out), cwd=self.tmp)
        names = {s["path"] for s in json.loads(out.read_text())}
        self.assertEqual(names, {"budget.xlsx", "talk.pptx", "memo.m4a", "papers.zip", "refs.bib"})

    def test_an_old_keynote_package_is_one_source(self) -> None:
        self.write("talk.key/Index.zip", "z")
        self.write("talk.key/Data/clip-1.mov", "m")
        self.write("notes.txt", "n")
        out = self.tmp / "pkg.json"
        run("kb_scan.py", str(self.pile), "--out", str(out), cwd=self.tmp)
        items = {s["path"]: s for s in json.loads(out.read_text())}
        self.assertEqual(set(items), {"talk.key", "notes.txt"})
        self.assertEqual(items["talk.key"]["bytes"], 2)
        self.write("talk.key/.DS_Store", "finder")
        self.write("talk.key/Data/._clip-1.mov", "appledouble")
        run("kb_scan.py", str(self.pile), "--out", str(out), cwd=self.tmp)
        again = {s["path"]: s for s in json.loads(out.read_text())}
        self.assertEqual(again["talk.key"]["version"].split("+", 1)[1],
                         items["talk.key"]["version"].split("+", 1)[1])

    def test_unreadable_file_is_reported_not_fatal(self) -> None:
        self.write("ok.txt", "ok")
        self.write("locked.txt", "no").chmod(0)
        out = self.tmp / "s.json"
        msg = run("kb_scan.py", str(self.pile), "--all", "--out", str(out), cwd=self.tmp)
        self.assertIn("locked.txt", msg)
        self.assertEqual([i["path"] for i in json.loads(out.read_text())], ["ok.txt"])

    def test_notion_page_ids_dropped_from_names(self) -> None:
        self.write("RFC 001 Auth 8b1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f.md", "x")
        self.assertEqual(self.scan()[0]["name"], "RFC 001 Auth")


class ManifestTests(Base):
    def test_import_keeps_path_and_url(self) -> None:
        self.make_kb()
        e = self.tmp / "e.json"
        e.write_text(json.dumps([{"id": "abc", "name": "A", "path": "dir/a.txt",
                                  "url": "https://x/a"}]))
        self.m("import", str(e), "--category", self.cat)
        self.assertEqual((self.item("abc")["path"], self.item("abc")["url"]),
                         ("dir/a.txt", "https://x/a"))

    def test_hash_ids_report_moves_and_edits(self) -> None:
        self.write("memo.txt", "memo")
        self.write("spec.txt", "spec v1")
        self.make_kb()
        self.scan("hash")
        self.m("import", str(self.tmp / "scan.json"), "--category", self.cat)
        for i in self.manifest()["items"]:
            self.capture(i["id"], f"docs/{i['name']}.md", i["version"])
        (self.pile / "moved").mkdir()
        (self.pile / "memo.txt").rename(self.pile / "moved" / "memo.txt")
        self.write("old/spec-backup.txt", "spec v1")
        self.write("spec.txt", "spec v2")
        self.scan("hash", "s2.json")
        out = self.m("diff", str(self.tmp / "s2.json"))
        self.assertIn("memo.txt  ->  moved/memo.txt", out)
        self.assertIn("edited under hash ids?", out)

    def hash_kb(self, *files: str) -> None:
        for f in files:
            self.write(f, f + " v1")
        self.make_kb()
        self.scan("hash")
        self.m("import", str(self.tmp / "scan.json"), "--category", self.cat)
        for i in self.manifest()["items"]:
            self.capture(i["id"], f"docs/{i['name']}.md", i["version"])

    def test_edit_with_a_surviving_backup_is_not_a_move(self) -> None:
        self.hash_kb("notes.txt")
        self.write("old/notes-backup.txt", "notes.txt v1")
        self.write("notes.txt", "notes v2")
        self.scan("hash", "s2.json")
        out = self.m("diff", str(self.tmp / "s2.json"))
        self.assertNotIn("MOVED", out)
        self.assertIn("old bytes survive at old/notes-backup.txt", out)

    def test_revert_to_a_skipped_version_is_named(self) -> None:
        self.hash_kb("min.txt")
        old = self.manifest()["items"][0]["id"]
        self.write("min.txt", "min v2")
        self.scan("hash", "s2.json")
        new = next(s for s in json.loads((self.tmp / "s2.json").read_text()))
        self.capture(new["id"], "docs/min.md", new["version"], "--path", "min.txt")
        self.m("status", old, "skip", "--notes", "replaced")
        self.write("min.txt", "min.txt v1")
        self.scan("hash", "s3.json")
        out = self.m("diff", str(self.tmp / "s3.json"))
        self.assertIn(f"its path now holds tracked id={old} (skip)", out)

    def test_ids_without_paths_get_no_revert_hint(self) -> None:
        self.make_kb()
        for i in ("drive1", "drive2", "drive3"):
            self.capture(i, f"docs/{i}.md", "v1")
        ids = self.write("ids.txt", "drive1\ndrive2\n", base=self.tmp)
        out = self.m("diff", "--ids", str(ids))
        self.assertIn("id=drive3", out)
        self.assertNotIn("reverted", out)

    def test_third_edit_with_a_backup_is_not_called_a_revert(self) -> None:
        self.hash_kb("notes.txt")
        first = self.manifest()["items"][0]
        old, doc = first["id"], first["file"]
        self.write("old/notes-backup.txt", "notes.txt v1")
        self.write("notes.txt", "notes v2")
        new = next(s for s in self.scan("hash", "s2.json") if s["path"] == "notes.txt")
        self.capture(new["id"], doc, new["version"], "--path", "notes.txt")
        self.m("status", old, "skip", "--notes", "replaced")
        self.write("notes.txt", "notes v3")
        self.scan("hash", "s3.json")
        out = self.m("diff", str(self.tmp / "s3.json"))
        self.assertIn("edited under hash ids?", out)
        self.assertNotIn("reverted", out)

    def test_second_edit_keeps_its_hint_and_a_restore_is_named(self) -> None:
        self.hash_kb("min.txt")
        ids = [self.manifest()["items"][0]["id"]]
        for n, text in ((2, "min v2"), (3, "min v3")):
            self.write("min.txt", text)
            self.scan("hash", f"s{n}.json")
            new = json.loads((self.tmp / f"s{n}.json").read_text())[0]
            out = self.m("diff", str(self.tmp / f"s{n}.json"))
            self.assertIn("edited under hash ids?", out)
            self.capture(new["id"], "docs/min.md", new["version"], "--path", "min.txt")
            self.m("status", ids[-1], "skip", "--notes", "replaced")
            ids.append(new["id"])
        self.write("min.txt", "min v2")
        self.scan("hash", "s4.json")
        self.assertIn(f"tracked id={ids[1]} (skip)", self.m("diff", str(self.tmp / "s4.json")))

    def test_path_ids_restore_of_a_replaced_file_is_named(self) -> None:
        self.write("ps2.txt", "v1")
        self.make_kb()
        self.scan()
        self.m("import", str(self.tmp / "scan.json"), "--category", self.cat)
        self.capture("ps2.txt", "docs/ps2.md", self.item("ps2.txt")["version"])
        (self.pile / "ps2.txt").unlink()
        self.write("ps2-corrected.txt", "v2")
        self.capture("ps2-corrected.txt", "docs/ps2.md", "x+y+sha256:v2")
        self.m("status", "ps2.txt", "skip", "--notes", "replaced")
        (self.pile / "ps2-corrected.txt").unlink()
        self.write("ps2.txt", "v1")
        self.scan(name="s2.json")
        self.assertIn("tracked id=ps2.txt (skip)", self.m("diff", str(self.tmp / "s2.json")))

    def test_path_ids_pair_a_rename(self) -> None:
        self.write("Eng/RFC.md", "rfc")
        self.make_kb()
        self.scan()
        self.m("import", str(self.tmp / "scan.json"), "--category", self.cat)
        self.capture("Eng/RFC.md", "docs/rfc.md", self.item("Eng/RFC.md")["version"])
        (self.pile / "Eng").rename(self.pile / "Eng2")
        self.scan(name="s2.json")
        self.assertIn("same bytes as NEW id=Eng2/RFC.md", self.m("diff", str(self.tmp / "s2.json")))

    def cite(self, doc: str) -> None:
        self.write("connections/c.md", f"---\ntype: builds-on\n---\n[a](../{doc}) [b](../x.md)\n",
                   base=self.kb)

    def test_new_id_joining_a_cited_doc_asks_for_a_reread(self) -> None:
        self.make_kb()
        self.capture("day1", "docs/chan.md", "v1")
        self.capture("day2", "docs/chan.md", "v2")
        self.assertNotIn("recaptured", self.item("day2"))  # nothing cites it yet
        self.cite("docs/chan.md")
        self.capture("day3", "docs/chan.md", "v3")
        self.capture("day4", "docs/chan.md", "v4")
        self.assertIn("recaptured", self.item("day3"))
        self.assertIn("id=day3 day4", self.audit())

    def test_native_docs_count_as_readers(self) -> None:
        self.make_kb(layout="archive")
        self.capture("a", "documents/a.md", "v1")
        self.write("people/kenji.md", "# Kenji\n[letter](../documents/a.md)\n", base=self.kb)
        self.capture("a", "documents/a.md", "v2")
        self.assertIn("people/kenji.md cites documents/a.md", self.audit())

    def test_mark_stale_remembers_a_missing_source(self) -> None:
        self.write("a.txt", "a")
        self.make_kb()
        self.scan()
        self.m("import", str(self.tmp / "scan.json"), "--category", self.cat)
        self.capture("a.txt", "docs/a.md", self.item("a.txt")["version"])
        (self.pile / "a.txt").unlink()
        self.write("b.txt", "b")
        self.scan(name="s2.json")
        self.m("diff", str(self.tmp / "s2.json"), "--mark-stale")
        self.assertEqual(self.item("a.txt").get("stale"), "missing")
        self.m("status", "a.txt", "captured", "--withdrawn", "2026-12-16")
        self.assertNotIn("stale", self.item("a.txt"))

    def test_a_duplicate_sorting_first_is_not_a_move(self) -> None:
        self.write("report.pdf", "r")
        self.make_kb()
        self.scan("hash")
        self.m("import", str(self.tmp / "scan.json"), "--category", self.cat)
        i = self.manifest()["items"][0]
        self.capture(i["id"], "docs/r.md", i["version"])
        self.write("report (1).pdf", "r")
        self.scan("hash", "s2.json")
        self.assertNotIn("MOVED", self.m("diff", str(self.tmp / "s2.json")))

    def test_rename_onto_the_same_doc_is_not_new_material(self) -> None:
        self.make_kb()
        self.capture("old/a.md", "docs/a.md", "1+2+sha256:abc")
        self.cite("docs/a.md")
        self.capture("new/a.md", "docs/a.md", "3+2+sha256:abc")
        self.assertNotIn("recaptured", self.item("new/a.md"))


    def test_rename_onto_a_doc_fed_by_two_ids_is_not_new_material(self) -> None:
        self.make_kb()
        self.capture("talk.pptx", "docs/talk.md", "1+2+sha256:aaa")
        self.capture("abstract.txt", "docs/talk.md", "1+2+sha256:bbb")
        self.cite("docs/talk.md")
        self.capture("renamed/talk.pptx", "docs/talk.md", "5+2+sha256:aaa")
        self.assertNotIn("recaptured", self.item("renamed/talk.pptx"))


class FactsTests(Base):
    def test_a_map_fact_citing_a_recaptured_doc_is_flagged(self) -> None:
        self.make_kb()
        self.capture("a", "docs/a.md", "v1", title="Billing Spec (2026)")
        cm = self.kb / "CLAUDE.md"
        text = cm.read_text()
        head = next(l for l in text.splitlines() if l.startswith("## ") and "acts" in l)
        cm.write_text(text.replace(head, head + "\n\n- owner is Marco *(Billing → Body)*\n", 1))
        self.capture("a", "docs/a.md", "v2", title="Billing Spec (2026)")
        self.assertIn("cites docs/a.md, re-captured", self.audit())


    def test_a_fact_citing_a_similar_title_is_left_alone(self) -> None:
        self.make_kb()
        self.capture("l1", "docs/lecture-1.md", "v1", title="Lecture 1")
        self.capture("l12", "docs/lecture-12.md", "v1", title="Lecture 12")
        cm = self.kb / "CLAUDE.md"
        text = cm.read_text()
        head = next(l for l in text.splitlines() if l.startswith("## ") and "acts" in l)
        cm.write_text(text.replace(head, head + "\n\n- exam covers caches *(Lecture 12 -> Caches)*\n", 1))
        self.capture("l1", "docs/lecture-1.md", "v2", title="Lecture 1")
        self.assertNotIn("cites docs/lecture-1.md", self.audit())

    def test_a_fact_only_doc_edited_under_hash_ids_is_flagged(self) -> None:
        self.write("spec.txt", "limit 5")
        self.make_kb()
        self.scan("hash")
        self.m("import", str(self.tmp / "scan.json"), "--category", self.cat)
        old = self.manifest()["items"][0]
        self.capture(old["id"], "docs/spec.md", old["version"], title="Spec")
        cm = self.kb / "CLAUDE.md"
        text = cm.read_text()
        head = next(l for l in text.splitlines() if l.startswith("## ") and "acts" in l)
        cm.write_text(text.replace(head, head + "\n\n- limit is 5 *(Spec → Limits)*\n", 1))
        self.write("spec.txt", "limit 9")
        self.scan("hash", "s2.json")
        new = json.loads((self.tmp / "s2.json").read_text())[0]
        self.capture(new["id"], "docs/spec.md", new["version"], title="Spec")
        self.m("status", old["id"], "skip", "--notes", "replaced")
        self.assertIn("cites docs/spec.md, re-captured", self.audit())


class IndexTests(Base):
    def test_a_summary_mentioning_todo_is_not_a_placeholder(self) -> None:
        self.make_kb()
        self.write("docs/plan.md", '---\nid: "p"\ntitle: Plan\ntype: doc\ncovers: "her TODO list '
                   'for chapter 4"\n---\n# Plan\n', base=self.kb)
        self.write("docs/blank.md", '---\nid: "b"\ntitle: Blank\ntype: doc\ncovers: "TODO"\n'
                   '---\n# Blank\n', base=self.kb)
        out = run("kb_index.py", cwd=self.kb)
        self.assertIn("docs/blank.md", out)
        self.assertNotIn("docs/plan.md: no", out.replace("  ", " "))
        self.assertEqual(out.count("no 'covers"), 1)


class SyncTests(Base):
    def test_template_change_without_a_version_bump_is_reported(self) -> None:
        self.make_kb()
        skill = SCRIPTS.parent
        quiet = run("kb_sync.py", "--skill-dir", str(skill), cwd=self.kb)
        self.assertNotIn("predate", quiet)
        d = self.manifest()
        d["kb_templates"] = "000000000000"
        (self.kb / "sources" / "manifest.json").write_text(json.dumps(d))
        self.assertIn("predate the skill's templates",
                      run("kb_sync.py", "--skill-dir", str(skill), cwd=self.kb))


class LinkTests(Base):
    def test_images_fences_and_inline_data(self) -> None:
        self.make_kb()
        self.write("docs/a.md", "# A\n\n![x](../sources/nope.png)\n![y](data:image/png;base64,iVBOR)\n"
                   "![z](//cdn.example.com/a.png)\n[f](b.md#raw-heading)\n[ok](b.md#real)\n"
                   "[g](b.md#nested)\n[h](b.md#issues)\n",
                   base=self.kb)
        self.write("docs/b.md", "# B\n## [Issues](./docs/ISSUES.md)\n## Real\n```\n## Raw heading\n```\n"
                   "````\n```\n## Nested\n````\n", base=self.kb)
        out = run("check_links.py", ".", cwd=self.kb)
        self.assertIn("nope.png", out)
        self.assertIn("b.md#raw-heading", out)
        self.assertIn("b.md#nested", out)
        self.assertNotIn("b.md#real", out)
        self.assertNotIn("b.md#issues", out)
        self.assertNotIn("data:image", out)
        self.assertNotIn("cdn.example.com", out)


class AuditTests(Base):
    def test_provenance_catches_drift_but_reads_escaped_etags(self) -> None:
        self.make_kb(scheme="http")
        self.capture("https://x/a", "docs/a.md", '"80c7:0"')
        doc = self.kb / "docs" / "a.md"
        doc.write_text(doc.read_text().replace('version: ""80c7:0""', 'version: "\\"80c7:0\\""'))
        self.assertNotIn("says version", self.audit())
        doc.write_text(doc.read_text().replace('"\\"80c7:0\\""', '"old"'))
        self.assertIn("says version: 'old'", self.audit())

    def test_every_captured_doc_needs_a_sources_row(self) -> None:
        self.make_kb()
        self.capture("src-a1", "docs/a.md", "v1")
        self.assertIn("docs/a.md has no row in sources/SOURCES.md", self.audit())
        srcs = self.kb / "sources" / "SOURCES.md"
        srcs.write_text(srcs.read_text() + "\n| [docs/a.md](../docs/a.md) | doc | zz | x | none |\n")
        self.assertIn("doesn't name its source id", self.audit())
        srcs.write_text(srcs.read_text().replace("| zz |", "| src-a1 |"))
        out = self.audit()
        self.assertNotIn("docs/a.md has no row", out)
        self.assertNotIn("doesn't name its source id", out)
        self.capture("src-b2", "docs/notes.md", "v1")
        srcs.write_text(srcs.read_text() + "| [docs/meeting-notes.md](../docs/meeting-notes.md) | doc | m | x | none |\n")
        self.assertIn("docs/notes.md has no row", self.audit())

    def test_summary_counts_the_stale_queue(self) -> None:
        self.make_kb()
        self.capture("a", "docs/a.md", "v1")
        d = self.manifest()
        d["items"][0]["stale"] = "v2"
        (self.kb / "sources" / "manifest.json").write_text(json.dumps(d))
        self.assertIn("stale=1", self.audit().splitlines()[-1])

    def test_a_skipped_id_no_longer_claims_its_doc(self) -> None:
        self.make_kb()
        self.capture("a", "docs/a.md", "v1")
        self.m("status", "a", "skip", "--notes", "replaced")
        self.assertIn("docs/a.md is not pointed at", self.audit())



class ShippedScriptTests(unittest.TestCase):
    def test_every_script_with_a_shebang_is_executable(self) -> None:
        for script in sorted(SCRIPTS.glob("*.py")):
            if script.read_text(encoding="utf-8").startswith("#!"):
                with self.subTest(script=script.name):
                    self.assertTrue(os.access(script, os.X_OK))

if __name__ == "__main__":
    unittest.main()
