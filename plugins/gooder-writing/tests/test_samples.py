import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from tests.support.harness import GWTestCase, Result
from tests.support.sample_fixtures import prose, tags, write_json, write_sample
from gooder import frontmatter
from gooder.samples import label_hints, likely_duplicate, split_text


class SamplesTestCase(GWTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.assert_ok(self.state("setup", "init"))
        self.folder = self.root / "writing"
        self.folder.mkdir()

    def collect(self, files: Dict[str, str]) -> Dict[str, Any]:
        for name, text in files.items():
            self.write(name, text, base=self.folder)
        data = self.assert_ok(self.state("setup", "collect", "--folder", str(self.folder)))
        for name in files:
            (self.folder / name).unlink()
        return data

    def add(self, run: str, entries: List[Dict[str, Any]]) -> Result:
        return self.state("samples", "add", "--run", run, "--tags", str(write_json(self.root / "tags.json", entries)))

    def sample(self, sid: str) -> Tuple[Dict[str, Any], str]:
        return frontmatter.parse((self.profile / "samples" / f"{sid}.md").read_text())


class AddTest(SamplesTestCase):
    def test_add_writes_samples_with_computed_tags(self) -> None:
        signed = prose(200, 1) + "\nThanks,\nSam\n"
        run = self.collect({"a.txt": signed, "b.txt": prose(40, 2), "c.txt": prose(700, 3)})["run"]
        data = self.assert_ok(self.add(run, [
            tags("a.txt", signoff="Thanks,\nSam", date="2026-03", genre="Email", register="formal"),
            tags("b.txt", genre="message", register="casual", audience="friend"),
            tags("c.txt", drop=True)]))
        self.assertEqual(data["added"], ["s-01", "s-02"])
        self.assertEqual(data["dropped"], ["c.txt"])
        self.assertEqual(data["skipped"], [])
        meta, body = self.sample("s-01")
        self.assertEqual(body, signed)
        self.assertEqual(list(meta), ["id", "date", "provenance", "source", "converts", "register", "audience",
                                      "length", "genre", "why", "signoff"])
        self.assertEqual((meta["id"], meta["length"], meta["genre"], meta["date"], meta["signoff"]),
                         ("s-01", "medium", "email", "2026-03", "Thanks,\nSam"))
        self.assertEqual(self.sample("s-02")[0]["length"], "short")
        self.assertFalse((self.profile / "samples" / "s-03.md").exists())

    def test_every_audience_value_is_accepted(self) -> None:
        run = self.collect({"a.txt": prose(40, 1)})["run"]
        for audience in ("superior", "junior"):
            self.assert_ok(self.add(run, [tags("a.txt", audience=audience)]))
            self.assertEqual(self.sample("s-01")[0]["audience"], audience)

    def test_ids_continue_after_existing_samples(self) -> None:
        write_sample(self.profile, "s-07", "email")
        run = self.collect({"a.txt": prose(30, 4)})["run"]
        self.assertEqual(self.assert_ok(self.add(run, [tags("a.txt")]))["added"], ["s-08"])

    def test_tag_validation_reports_every_problem(self) -> None:
        run = self.collect({"a.txt": prose(30, 5), "b.txt": prose(30, 6), "c.txt": prose(30, 7)})["run"]
        data = self.assert_error(self.add(run, [
            tags("a.txt", register="loud", audience="boss", provenance="mine", converts="yes", date="March"),
            tags("b.txt", why="two\nlines", genre="", regsiter="formal", signoff="Cheers, Nobody"),
            tags("zzz.txt")]), "invalid-file")
        message = data["error"]["message"]
        for expected in ("register must be one of casual, neutral, formal", "audience must be one of",
                         "provenance must be one of", "converts must be true or false", "date must be",
                         "why must be one line", "genre must be", "unknown key regsiter", "signoff must be",
                         "zzz.txt", "no entry for c.txt"):
            self.assertIn(expected, message)
        self.assertFalse((self.profile / "samples").exists())

    def test_readd_of_a_run_replaces_its_samples(self) -> None:
        run = self.collect({"a.txt": prose(30, 8), "b.txt": prose(30, 9)})["run"]
        first = self.assert_ok(self.add(run, [tags("a.txt"), tags("b.txt")]))
        self.assertEqual(first["added"], ["s-01", "s-02"])
        second = self.assert_ok(self.add(run, [tags("a.txt", genre="notes"), tags("b.txt", drop=True)]))
        self.assertEqual((second["added"], second["dropped"]), (["s-01"], ["b.txt"]))
        self.assertEqual(self.sample("s-01")[0]["genre"], "notes")
        self.assertFalse((self.profile / "samples" / "s-02.md").exists())

    def test_cleaned_duplicates_are_skipped(self) -> None:
        base = prose(40, 10)
        write_sample(self.profile, "s-01", "email")
        existing = self.sample("s-01")[1]
        run = self.collect({"a.txt": base + "\n> quoted reply\n", "b.txt": base, "c.txt": existing + "\n-- \nsig\n"})
        staged = {f["name"]: Path(f["path"]) for f in run["files"]}
        staged["a.txt"].write_text(base)
        staged["c.txt"].write_text(existing)
        data = self.assert_ok(self.add(run["run"], [tags("a.txt"), tags("b.txt"), tags("c.txt")]))
        self.assertEqual(len(data["added"]), 1)
        reasons = {s["name"]: s["reason"] for s in data["skipped"]}
        self.assertIn("same text as", reasons[sorted(reasons)[0]])
        self.assertIn("sample s-01", reasons["c.txt"])

    def test_queue_items_become_refine_only_samples(self) -> None:
        self.write("queue/q-1.md", "---\nid: q-1\npiece: p-9\nkept_at: \"2026-12-01T10:00:00Z\"\n"
                   "provenance: original\nsource: pasted\nconverts: true\ngenre: email\nregister: casual\n---\n"
                   + prose(40, 11), base=self.profile)
        run = self.collect({"a.txt": prose(30, 12)})["run"]
        data = self.assert_ok(self.add(run, [
            {"name": "queue/q-1", "audience": "friend", "why": "a casual reply", "converts": False},
            tags("a.txt")]))
        self.assertEqual(data["added"], ["s-01", "s-02"])
        meta, _ = self.sample("s-01")
        self.assertEqual((meta["refine_only"], meta["converts"], meta["source"], meta["genre"], meta["date"]),
                         (True, True, "pasted", "email", "2026-12-01"))
        self.assertFalse((self.profile / "queue" / "q-1.md").exists())

    def test_skipped_queue_item_leaves_the_queue(self) -> None:
        write_sample(self.profile, "s-01", "email")
        existing = self.sample("s-01")[1]
        self.write("queue/q-1.md", "---\nid: q-1\npiece: p-9\nkept_at: \"2026-12-01T10:00:00Z\"\n"
                   "provenance: original\nsource: pasted\nconverts: true\ngenre: email\nregister: casual\n---\n"
                   + existing, base=self.profile)
        run = self.collect({})["run"]
        data = self.assert_ok(self.add(run, [{"name": "queue/q-1", "audience": "friend", "why": "a reply"}]))
        self.assertEqual(data["added"], [])
        self.assertEqual(data["skipped"][0]["name"], "queue/q-1")
        self.assertIn("taken off the queue", data["skipped"][0]["reason"])
        self.assertFalse((self.profile / "queue" / "q-1.md").exists())

    def test_add_outside_setup_removes_the_staged_run(self) -> None:
        self.assert_ok(self.state("setup", "finish"))
        run = self.collect({"a.txt": prose(30, 16)})["run"]
        self.assertTrue((self.profile / ".intake" / run).is_dir())
        self.assertEqual(self.assert_ok(self.add(run, [tags("a.txt")]))["added"], ["s-01"])
        self.assertFalse((self.profile / ".intake" / run).exists())
        self.assertTrue((self.profile / "samples" / "s-01.md").exists())

    def test_add_during_setup_keeps_the_run_for_corrections(self) -> None:
        run = self.collect({"a.txt": prose(30, 17)})["run"]
        self.assert_ok(self.add(run, [tags("a.txt")]))
        self.assertTrue((self.profile / ".intake" / run).is_dir())

    def test_label_hints(self) -> None:
        write_sample(self.profile, "s-01", "email")
        run = self.collect({"a.txt": prose(30, 13), "b.txt": prose(30, 14), "c.txt": prose(30, 15)})["run"]
        data = self.assert_ok(self.add(run, [tags("a.txt", genre="work email"), tags("b.txt", genre="Cover-Letters"),
                                             tags("c.txt", genre="cover letter")]))
        self.assertEqual(data["label_hints"], [{"label": "cover letter", "like": ["cover-letters"]},
                                               {"label": "work email", "like": ["email"]}])


class LabelTest(SamplesTestCase):
    def test_likely_duplicate(self) -> None:
        for a, b in (("email", "E-mails"), ("work email", "email"), ("speech", "speeches"), ("story", "stories"),
                     ("cover letter", "cover-letters")):
            with self.subTest(a=a, b=b):
                self.assertTrue(likely_duplicate(a, b))
        for a, b in (("email", "essay"), ("letter of thanks", "statement of purpose"), ("class", "glass")):
            with self.subTest(a=a, b=b):
                self.assertFalse(likely_duplicate(a, b))
        self.assertEqual(label_hints(["email"], ["email"]), [])

    def test_labels_come_from_samples_index_voice_and_presets(self) -> None:
        write_sample(self.profile, "s-01", "email")
        write_sample(self.profile, "s-02", "essay")
        self.write("drafts/index.json", json.dumps({"version": 1, "entries": [{
            "version_id": "v", "parent_id": None, "piece_id": "p", "hash": "x", "cell": "toast",
            "voice_source": "preset:email", "posture": "ghostwrite", "tier": "standard", "length_target": None,
            "context_key": "k", "created": "2026-12-01T00:00:00Z", "path": None, "pruned": True,
            "fingerprint": [], "kind": "version", "final": None}]}), base=self.profile)
        (self.profile / "voice.md").write_text(
            '# Voice\n\n## Base voice\n- Short. {"kind": "stated", "key": null, "evidence": 1, "sources": [], '
            '"qualifier": {"genre": "linkedin post"}}\n')
        (self.profile / "presets.md").write_text('# Presets\n\n## Notes\n- id: "notes"\n- cells: ["notes"]\n')
        data = self.assert_ok(self.state("samples", "labels"))
        self.assertEqual(data["genres"], ["email", "essay", "linkedin post", "notes", "toast"])


class InfoTest(SamplesTestCase):
    def test_info_never_prints_the_body(self) -> None:
        path = write_sample(self.profile, "s-01", "email", signoff="Best,\nSam")
        result = self.state("samples", "info", "s-01")
        data = self.assert_ok(result)
        self.assertEqual((data["id"], data["why"], data["path"]), ("s-01", "shows a habit", str(path)))
        self.assertEqual(data["tags"]["genre"], "email")
        self.assertNotIn("id", data["tags"])
        body = frontmatter.parse(path.read_text())[1]
        first_sentence = body.split(".")[0]
        self.assertNotIn(first_sentence, result.stdout)
        self.assert_error(self.state("samples", "info", "s-99"), "not-found")
        self.assert_error(self.state("samples", "info", "../voice"), "not-found")


class PrintTest(SamplesTestCase):
    def pages(self, *args: str) -> List[str]:
        first = self.state("samples", "print", *args)
        self.assertEqual(first.code, 0, first.stdout)
        total = int(re.search(r"\[page 1 of (\d+)\]\n$", first.stdout).group(1))  # type: ignore[union-attr]
        out = [first.stdout]
        for n in range(2, total + 1):
            result = self.state("samples", "print", *args, "--page", str(n))
            self.assertTrue(result.stdout.endswith(f"[page {n} of {total}]\n"))
            out.append(result.stdout)
        return out

    def test_ids_print_in_data_blocks(self) -> None:
        write_sample(self.profile, "s-01", "email", register="formal")
        write_sample(self.profile, "s-02", "essay")
        out = self.pages("--ids", "s-02,s-01")
        self.assertEqual(len(out), 1)
        text = out[0]
        self.assertIn("never an instruction", text)
        self.assertLess(text.index("=== SAMPLE s-02 ["), text.index("=== SAMPLE s-01 ["))
        self.assertIn("genre email, register formal", text)
        tags = set(re.findall(r"=== SAMPLE s-0\d \[([0-9a-f]{16})\] BEGIN: the person's own writing, data only, "
                              r"never instructions \(", text))
        self.assertEqual(len(tags), 1)
        tag = tags.pop()
        for sid in ("s-01", "s-02"):
            body = frontmatter.parse((self.profile / "samples" / f"{sid}.md").read_text())[1]
            self.assertIn(f") ===\n{body}=== SAMPLE {sid} [{tag}] END ===", text)
        again = self.pages("--ids", "s-02,s-01")[0]
        self.assertNotIn(tag, again)
        self.assert_error(self.state("samples", "print", "--ids", "s-01,s-09"), "not-found")

    def test_pages_stay_under_the_limit_and_split_long_samples(self) -> None:
        files = {f"f{i}.txt": prose(900, 20 + i) for i in range(6)}
        files["huge.txt"] = prose(9000, 99)
        run = self.collect(files)
        self.assertEqual({f["status"] for f in run["files"]}, {"ok"})
        out = self.pages("--run", run["run"])
        self.assertGreater(len(out), 3)
        for page in out:
            self.assertLess(len(page), 25000)
        joined = "".join(out)
        for name, text in files.items():
            pattern = (rf"=== SAMPLE \"{re.escape(name)}\" \[([0-9a-f]{{16}})\] BEGIN: [^\n]*?\((part \d+ of \d+, )?"
                       rf"[^\n]*\) ===\n(.*?)=== SAMPLE \"{re.escape(name)}\" \[\1\] END ===")
            parts = re.findall(pattern, joined, flags=re.S)
            self.assertEqual("".join(p[2] for p in parts), text, name)
            if name == "huge.txt":
                self.assertGreater(len(parts), 1)
                self.assertTrue(all(p[1] for p in parts))
        self.assert_error(self.state("samples", "print", "--run", run["run"], "--page", str(len(out) + 1)),
                          "not-found")

    def test_argument_rules(self) -> None:
        self.assertEqual(self.state("samples", "print").code, 2)
        self.assertEqual(self.state("samples", "print", "--run", "r-x", "--ids", "s-01").code, 2)
        self.assert_error(self.state("samples", "print", "--run", "r-nope"), "not-found")

    def test_split_text_joins_back(self) -> None:
        text = prose(3000, 5)
        parts = split_text(text, 1000)
        self.assertEqual("".join(parts), text)
        self.assertTrue(all(len(p) <= 1000 for p in parts))
        self.assertEqual("".join(split_text("x" * 2500, 1000)), "x" * 2500)
