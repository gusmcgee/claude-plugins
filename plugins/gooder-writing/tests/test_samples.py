import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from tests.support.harness import GWTestCase, Result
from tests.support.sample_fixtures import prose, tags, write_json, write_sample
from gooder import cuts
from gooder.textutil import text_hash, word_count
from gooder import frontmatter
from gooder.samples import label_hints, likely_duplicate, split_text


def cut(start: int, end: int, reason: str = "quoted") -> Dict[str, Any]:
    return {"from": start, "to": end, "reason": reason}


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

    def add(self, run: str, entries: List[Dict[str, Any]], check: bool = False) -> Result:
        return self.state("samples", "add", "--run", run, "--tags", str(write_json(self.root / "tags.json", entries)),
                          *(["--check"] if check else []))

    def sample(self, sid: str) -> Tuple[Dict[str, Any], str]:
        return frontmatter.parse((self.profile / "samples" / f"{sid}.md").read_text())


class RecollectTest(SamplesTestCase):
    def test_a_new_collect_in_setup_replaces_the_last_runs_samples(self) -> None:
        files = {"a.txt": prose(40, 1), "b.txt": prose(40, 2)}
        run = self.collect(dict(files))["run"]
        self.assert_ok(self.add(run, [tags("a.txt"), tags("b.txt")]))
        self.assertEqual(sorted(p.name for p in (self.profile / "samples").iterdir()), ["s-01.md", "s-02.md"])
        data = self.collect(dict(files))
        self.assertEqual([f["status"] for f in data["files"]], ["ok", "ok"])
        self.assertEqual(list((self.profile / "samples").iterdir()), [])
        self.assertEqual(self.assert_ok(self.add(data["run"], [tags("a.txt"), tags("b.txt")]))["added"],
                         ["s-01", "s-02"])

    def test_collect_outside_setup_keeps_every_sample(self) -> None:
        run = self.collect({"a.txt": prose(40, 1)})["run"]
        self.assert_ok(self.add(run, [tags("a.txt")]))
        self.assert_ok(self.state("setup", "finish"))
        self.collect({"b.txt": prose(40, 2)})
        self.assertTrue((self.profile / "samples" / "s-01.md").exists())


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
                                      "length", "genre", "why", "signoff", "staged_hash"])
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

    def test_duplicates_after_the_cuts_are_skipped(self) -> None:
        base = prose(40, 10)
        write_sample(self.profile, "s-01", "email")
        existing = self.sample("s-01")[1]
        run = self.collect({"a.txt": base + "> quoted reply\n", "b.txt": base, "c.txt": existing + "-- \nsig\n"})
        after = {name: len(text.split("\n")) for name, text in (("a.txt", base), ("c.txt", existing))}
        data = self.assert_ok(self.add(run["run"], [
            tags("a.txt", cut=[cut(after["a.txt"], after["a.txt"])]), tags("b.txt"),
            tags("c.txt", cut=[cut(after["c.txt"], after["c.txt"] + 1, "signature")])]))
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


QUOTE = "".join(f"> {line}\n" for line in prose(60, 40).split("\n"))


class CutTest(SamplesTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.own = prose(120, 41) + "\nThanks,\nDana\n"
        self.text = self.own + "\n" + "On Mon, Lee wrote:\n" + QUOTE
        self.first_cut = len(cuts.split_lines(self.own)) + 1
        self.last = len(cuts.split_lines(self.text))

    def test_cut_lines_are_left_out_and_counted(self) -> None:
        run = self.collect({"a.txt": self.text, "b.txt": prose(40, 42)})
        data = self.assert_ok(self.add(run["run"], [
            tags("a.txt", signoff="Thanks,\nDana", cut=[cut(self.first_cut, self.last)]), tags("b.txt")]))
        self.assertEqual(self.sample("s-01")[1], self.own)
        self.assertEqual(data["held"], [])
        quoted = self.text[len(self.own):]
        before, after = word_count(self.text), word_count(self.own)
        self.assertEqual(data["cuts"], [{
            "name": "a.txt", "words_before": before, "words_after": after, "share": round(1 - after / before, 2),
            "held": False,
            "removed": {"quoted": {"lines": self.last - self.first_cut + 1, "words": word_count(quoted)}}}])
        staged = Path(next(f["path"] for f in run["files"] if f["name"] == "a.txt"))
        self.assertEqual(staged.read_text(encoding="utf-8"), self.text)

    def test_signoff_must_survive_the_cuts(self) -> None:
        run = self.collect({"a.txt": self.text})["run"]
        message = self.assert_error(self.add(run, [tags("a.txt", signoff="Thanks,\nDana",
                                                        cut=[cut(self.first_cut - 2, self.last, "signature")])]),
                                    "invalid-file")["error"]["message"]
        self.assertIn("signoff must be", message)

    def test_a_signoff_with_a_gap_names_the_rule(self) -> None:
        text = prose(60, 47) + "\nThanks, all. The shed looks great.\n\nPriya\n"
        run = self.collect({"a.txt": text})["run"]
        message = self.assert_error(self.add(run, [tags("a.txt", signoff="Thanks, all.\n\nPriya")]),
                                    "invalid-file")["error"]["message"]
        self.assertIn("one unbroken stretch", message)
        self.assert_ok(self.add(run, [tags("a.txt", signoff="Priya")]))

    def test_a_file_added_with_cuts_is_not_collected_again(self) -> None:
        run = self.collect({"a.txt": self.text})["run"]
        self.assert_ok(self.add(run, [tags("a.txt", cut=[cut(self.first_cut, self.last)])]))
        self.assertEqual(self.sample("s-01")[0]["staged_hash"], text_hash(self.text.strip()))
        self.assert_ok(self.state("setup", "finish"))
        again = self.collect({"a.txt": self.text, "b.txt": prose(40, 48)})
        by_name = {f["name"]: f for f in again["files"]}
        self.assertEqual((by_name["a.txt"]["status"], by_name["b.txt"]["status"]), ("rejected", "ok"))

    def test_kept_lines_with_quote_markers_are_flagged(self) -> None:
        run = self.collect({"a.txt": self.text})["run"]
        data = self.assert_ok(self.add(run, [tags("a.txt")], check=True))
        self.assertEqual(data["marks"], [{"name": "a.txt", "lines": list(range(self.first_cut + 2, self.last + 1))}])
        data = self.assert_ok(self.add(run, [tags("a.txt", cut=[cut(self.first_cut, self.last)])], check=True))
        self.assertEqual(data["marks"], [])

    def test_mail_separators_are_flagged(self) -> None:
        text = prose(40, 50) + "\n\n" + "\n".join([
            "________________________________", "From: Lee <lee@example.com>", "Sent: Monday, May 4, 2026 9:01 AM",
            "---------- Forwarded message ---------", "Begin forwarded message:", "From: a memo line stays unmarked"])
        run = self.collect({"a.txt": text})["run"]
        data = self.assert_ok(self.add(run, [tags("a.txt")], check=True))
        first = [line.startswith("___") for line in cuts.split_lines(text)].index(True) + 1
        self.assertEqual(data["marks"], [{"name": "a.txt", "lines": [first, first + 2, first + 3, first + 4]}])

    def test_nested_and_unspaced_quotes_are_flagged(self) -> None:
        text = prose(40, 56) + "\n>> I can bring the tables.\n>I can bring chairs.\n"
        run = self.collect({"a.txt": text})["run"]
        last = len(cuts.split_lines(text))
        self.assertEqual(self.assert_ok(self.add(run, [tags("a.txt")], check=True))["marks"],
                         [{"name": "a.txt", "lines": [last - 1, last]}])

    def test_ordinary_lines_are_not_flagged(self) -> None:
        text = prose(40, 55) + "\nSent: the invoice, on Tuesday\nOn Monday this is what I wrote:\n>>> 2 + 2\n"
        run = self.collect({"a.txt": text})["run"]
        self.assertEqual(self.assert_ok(self.add(run, [tags("a.txt")], check=True))["marks"], [])

    def test_a_held_duplicate_of_an_older_sample_is_skipped_not_refused(self) -> None:
        self.assert_ok(self.state("setup", "finish"))
        self.own = prose(20, 44) + "\nThanks,\nDana\n"
        self.text = self.own + "\n" + "On Mon, Lee wrote:\n" + QUOTE
        self.last = len(cuts.split_lines(self.text))
        write_sample(self.profile, "s-01", "email", words=20, seed=44)
        run = self.collect({"a.txt": self.text})["run"]
        data = self.assert_ok(self.add(run, [self.big_cut()]))
        self.assertEqual((data["held"], data["added"]), ([], []))
        self.assertIn("same text as sample s-01", data["skipped"][0]["reason"])

    def test_a_collect_after_setup_clears_earlier_runs(self) -> None:
        self.assert_ok(self.state("setup", "finish"))
        first = self.collect({"a.txt": prose(40, 57)})["run"]
        second = self.collect({"a.txt": prose(40, 57)})["run"]
        self.assertEqual([p.name for p in (self.profile / ".intake").iterdir()], [second])
        self.assertNotEqual(first, second)

    def test_a_file_left_out_is_not_offered_again(self) -> None:
        self.assert_ok(self.state("setup", "finish"))
        run = self.collect({"a.txt": prose(40, 51), "b.txt": prose(40, 52), "d.txt": prose(40, 54)})["run"]
        self.assert_ok(self.add(run, [{"name": "a.txt", "drop": True}, tags("b.txt"), {"name": "d.txt", "drop": True}]))
        again = self.collect({"a.txt": prose(40, 51), "c.txt": prose(40, 53)})
        by_name = {f["name"]: f["status"] for f in again["files"]}
        self.assertEqual(by_name, {"a.txt": "rejected", "c.txt": "ok"})
        self.write("old/a.txt", prose(40, 51), base=self.folder)
        self.write("d.txt", prose(40, 54), base=self.folder)
        retaken = self.assert_ok(self.state("setup", "collect", "--folder", str(self.folder), "--retake", "old/a.txt"))
        by_name = {f["name"]: f["status"] for f in retaken["files"]}
        self.assertEqual((by_name["old/a.txt"], by_name["d.txt"]), ("ok", "rejected"))

    def test_setup_keeps_the_tags_for_a_resume(self) -> None:
        run = self.collect({"a.txt": prose(40, 54)})["run"]
        entry = tags("a.txt", unsure="register is a guess")
        self.assert_ok(self.add(run, [entry]))
        intake = self.assert_ok(self.state("setup", "status"))["intake"]
        self.assertEqual(intake["tags"], [entry])

    def test_the_taggers_notes_pass_through(self) -> None:
        run = self.collect({"a.txt": prose(40, 49)})["run"]
        self.assert_ok(self.add(run, [tags("a.txt", unsure="audience may be superior", codepoints=["U+2014"])]))
        self.assertNotIn("unsure", self.sample("s-01")[0])

    def test_bad_cuts_fail_the_add_with_the_other_problems(self) -> None:
        run = self.collect({"a.txt": self.text, "b.txt": prose(40, 43)})["run"]
        message = self.assert_error(self.add(run, [
            tags("a.txt", cut=[cut(3, 9), cut(9, 12, "rude"), cut(1, self.last + 1)], confirm_cut="yes"),
            tags("b.txt", register="loud")]), "invalid-file")["error"]["message"]
        for expected in ("reason must be one of", "within lines 1-", "overlap", "confirm_cut must be true or false",
                         "register must be"):
            self.assertIn(expected, message)
        self.assertFalse((self.profile / "samples").exists())

    def test_a_cut_that_leaves_almost_nothing_is_refused(self) -> None:
        run = self.collect({"a.txt": "FYI\n\n" + QUOTE})["run"]
        message = self.assert_error(self.add(run, [tags("a.txt", cut=[cut(2, 2 + QUOTE.count("\n"), "forwarded")])]),
                                    "invalid-file")["error"]["message"]
        self.assertIn("leave the file out", message)

    def big_cut(self) -> Dict[str, Any]:
        return tags("a.txt", cut=[cut(len(cuts.split_lines(self.own)) - 2, self.last)])

    def test_a_big_cut_is_held_during_setup_until_confirmed(self) -> None:
        self.own = prose(20, 44) + "\nThanks,\nDana\n"
        self.text = self.own + "\n" + "On Mon, Lee wrote:\n" + QUOTE
        self.last = len(cuts.split_lines(self.text))
        run = self.collect({"a.txt": self.text, "b.txt": prose(40, 45)})["run"]
        data = self.assert_ok(self.add(run, [self.big_cut(), tags("b.txt")]))
        self.assertEqual(data["added"], ["s-01"])
        self.assertEqual(data["held"], ["a.txt"])
        self.assertEqual([(c["name"], c["held"]) for c in data["cuts"]], [("a.txt", True)])
        self.assertGreater(data["cuts"][0]["share"], cuts.HOLD_SHARE)
        self.assertEqual(self.sample("s-01")[1], prose(40, 45))
        data = self.assert_ok(self.add(run, [{**self.big_cut(), "confirm_cut": True}, tags("b.txt")]))
        self.assertEqual((data["added"], data["held"]), (["s-02", "s-01"], []))
        self.assertEqual(self.sample("s-02")[1], prose(20, 44))
        self.assertEqual([(c["name"], c["held"]) for c in data["cuts"]], [("a.txt", False)])

    def test_a_held_cut_after_setup_is_refused_and_check_writes_nothing(self) -> None:
        self.assert_ok(self.state("setup", "finish"))
        run = self.collect({"a.txt": self.text, "b.txt": prose(40, 46)})["run"]
        big = tags("a.txt", cut=[cut(3, self.last)])
        self.assert_error(self.add(run, [big, tags("b.txt")]), "refused")
        self.assertFalse((self.profile / "samples").exists())
        result = self.state("samples", "add", "--run", run, "--check",
                            "--tags", str(write_json(self.root / "tags.json", [big, tags("b.txt")])))
        data = self.assert_ok(result)
        self.assertEqual((data["added"], data["held"]), (["b.txt"], ["a.txt"]))
        self.assertEqual([(c["name"], c["held"]) for c in data["cuts"]], [("a.txt", True)])
        self.assertFalse((self.profile / "samples").exists())
        self.assertTrue((self.profile / ".intake" / run).is_dir())
        confirmed = self.assert_ok(self.add(run, [{**big, "confirm_cut": True}, tags("b.txt")]))
        self.assertEqual((confirmed["added"], confirmed["held"]), (["s-01", "s-02"], []))
        self.assertFalse((self.profile / ".intake" / run).exists())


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

    def test_numbered_lines_for_the_tagger(self) -> None:
        text = "Hi Lee,\n\nSee you at noon.\n"
        run = self.collect({"a.txt": text})["run"]
        page = self.pages("--run", run, "--numbered")[0]
        self.assertIn("line number", page)
        self.assertIn(") ===\n1| Hi Lee,\n2|\n3| See you at noon.\n=== SAMPLE", page)
        self.assertIn("(6 words; ", page)
        self.assertNotIn("1| ", self.pages("--run", run)[0])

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
