import json
import subprocess
import unittest
from typing import Any, Dict, List, Optional

from tests.support.harness import GWTestCase
from gooder import frontmatter, presets_md, store, voice_md
from gooder.voice import Request, avoid_lists, normalize_label, resolve, resolve_signoff

PRESETS = [
    {"id": "email", "name": "Work email", "cells": ["email"],
     "signoffs": {"neutral": "Thanks,\nGus", "formal": "Best regards,\nGus"},
     "structure": ["opens with the ask"], "length_target": None},
    {"id": "message", "name": "Texts", "cells": ["message"], "signoffs": {}, "structure": [],
     "length_target": None},
]


def words(n: int, seed: str = "plum") -> str:
    base = f"The {seed} committee moved the picnic to the north lawn again."
    out: List[str] = []
    while sum(len(s.split()) for s in out) < n:
        out.append(base)
    return " ".join(out)


class ProfileCase(GWTestCase):
    """A ready profile with a git repo, presets and an empty voice.md."""

    def make_profile(self, presets: Optional[List[Dict[str, Any]]] = None, voice: str = "# Voice\n\n## Base voice\n") -> None:
        self.profile.mkdir(parents=True)
        store.init_repo(self.profile)
        store.write_text(self.profile, "voice.md", voice)
        store.write_text(self.profile, "presets.md", presets_md.dump(PRESETS if presets is None else presets))  # type: ignore[arg-type]
        store.commit(self.profile, "Start")

    def add_sample(self, sid: str, genre: str = "email", register: str = "neutral", audience: str = "peer",
                   n: int = 100, date: Optional[str] = "2026-01-01", provenance: str = "original",
                   body: Optional[str] = None, **extra: Any) -> None:
        text = body if body is not None else words(n, sid) + "\n"
        length = "short" if n < 150 else "medium" if n <= 600 else "long"
        meta: Dict[str, Any] = {"id": sid, "date": date, "provenance": provenance, "source": "plain text",
                                "converts": False, "register": register, "audience": audience,
                                "length": length, "genre": genre, "why": "made-up test text", **extra}
        store.write_text(self.profile, f"samples/{sid}.md", frontmatter.dump(meta, text))

    def entry_file(self, data: Dict[str, Any]) -> str:
        path = self.root / f"entry-{len(list(self.root.glob('entry-*')))}.json"
        path.write_text(json.dumps(data))
        return str(path)

    def stated(self, **data: Any) -> Dict[str, Any]:
        return self.assert_ok(self.state("voice", "state", "--file", self.entry_file(data)))

    def sections(self) -> voice_md.Sections:
        return voice_md.parse((self.profile / "voice.md").read_text())

    def commits(self) -> List[str]:
        out = subprocess.run(["git", "-C", str(self.profile), "log", "--format=%s"], capture_output=True,
                             text=True, stdin=subprocess.DEVNULL).stdout
        return out.splitlines()


def entry(trait: str, kind: str = "stated", key: Optional[str] = None, at: Optional[str] = None,
          qualifier: Optional[Dict[str, str]] = None, negated: bool = False) -> voice_md.Entry:
    e: voice_md.Entry = {"trait": trait, "kind": kind, "key": key, "evidence": 1, "sources": []}  # type: ignore[typeddict-item]
    if qualifier:
        e["qualifier"] = qualifier
    if at:
        e["at"] = at
    if negated:
        e["negated"] = True
    return e


def req(preset: Optional[str] = "email", genre: str = "email", register: str = "neutral",
        audience: str = "peer") -> Request:
    return Request(preset, genre, register, audience)


class PrecedenceTest(unittest.TestCase):
    def winner(self, sections: voice_md.Sections, family: str, r: Request) -> Optional[str]:
        row = resolve(sections, r).get(family)
        return row.entry["trait"] if row else None

    def test_stated_beats_learned_beats_derived(self) -> None:
        sections: voice_md.Sections = {
            "Base voice": [entry("stated", key="opener:hi"), entry("derived", "derived", key="opener:hi")],
            "Preset: email": [entry("learned", "learned", key="opener:hi")],
        }
        self.assertEqual(self.winner(sections, "opener:hi", req()), "stated")
        sections["Base voice"].pop(0)
        self.assertEqual(self.winner(sections, "opener:hi", req()), "learned")

    def test_narrowest_wins_within_a_kind(self) -> None:
        sections: voice_md.Sections = {
            "Base voice": [entry("base", key="length:short", at="2026-12-03T00:00:00Z"),
                           entry("boss", key="length:long", at="2026-12-01T00:00:00Z",
                                 qualifier={"audience": "superior"}),
                           entry("formal", key="length:medium", at="2026-12-04T00:00:00Z",
                                 qualifier={"register": "formal"})],
            "Preset: email": [entry("email", key="length:tiny", at="2026-12-02T00:00:00Z")],
        }
        self.assertEqual(self.winner(sections, "length", req()), "email")
        self.assertEqual(self.winner(sections, "length", req(audience="superior")), "boss")
        self.assertEqual(self.winner(sections, "length", req(preset="message", genre="message")), "base")
        # A register qualifier ranks below a preset's section, as a register section would.
        self.assertEqual(self.winner(sections, "length", req(register="formal")), "email")
        self.assertEqual(self.winner(sections, "length", req(preset="message", register="formal")), "formal")

    def test_most_recent_stated_wins_at_the_same_scope(self) -> None:
        sections: voice_md.Sections = {"Base voice": [
            entry("newer", key="length:a", at="2026-12-05T00:00:00Z"),
            entry("older", key="length:b", at="2026-12-01T00:00:00Z")]}
        self.assertEqual(self.winner(sections, "length", req()), "newer")

    def test_qualifier_matching(self) -> None:
        sections: voice_md.Sections = {"Base voice": [
            entry("posts", key="avoid:synergy", qualifier={"genre": "LinkedIn-posts"}),
            entry("boss formal", key="avoid:hey", qualifier={"audience": "superior", "register": "formal"})]}
        self.assertIsNotNone(self.winner(sections, "avoid:synergy", req(genre="linkedin post")))
        self.assertIsNone(self.winner(sections, "avoid:synergy", req(genre="email")))
        self.assertIsNotNone(self.winner(sections, "avoid:hey", req(audience="superior", register="formal")))
        self.assertIsNone(self.winner(sections, "avoid:hey", req(audience="superior", register="neutral")))

    def test_not_entry_drops_the_family(self) -> None:
        sections: voice_md.Sections = {"Base voice": [
            entry("Avoids 'circle back'", key="avoid:circle back", at="2026-12-01T00:00:00Z"),
            entry("Avoids 'circle back'", key="avoid:circle back", at="2026-12-02T00:00:00Z",
                  qualifier={"audience": "friend"}, negated=True)]}
        self.assertIsNotNone(self.winner(sections, "avoid:circle back", req()))
        self.assertIsNone(self.winner(sections, "avoid:circle back", req(audience="friend")))

    def test_labels(self) -> None:
        self.assertEqual(normalize_label("E-mails"), "email")
        self.assertEqual(normalize_label("Meeting  Notes"), "meetingnote")
        self.assertEqual(normalize_label("LinkedIn-posts"), normalize_label("linkedin post"))
        self.assertEqual(normalize_label("speeches"), "speech")
        self.assertEqual(normalize_label("class"), "class")


def read_avoid(avoid: Dict[str, Any], r: Request) -> List[str]:
    """The style.json avoid resolution rule as docs/contracts.md states it."""
    items = [(i, False) for i in avoid["base"]] + [(i, True) for i in avoid["presets"].get(r.preset, [])]
    best: Dict[str, Any] = {}
    for item, in_preset in items:
        q = item["qualifier"] or {}
        if any((normalize_label(v) != normalize_label(getattr(r, k)) if k == "genre" else v != getattr(r, k))
               for k, v in q.items()):
            continue
        rank = (int("genre" in q or "audience" in q), int(in_preset), int("register" in q), item["at"])
        if item["phrase"] not in best or rank > best[item["phrase"]][0]:
            best[item["phrase"]] = (rank, item)
    return sorted(p for p, (_, item) in best.items() if not item.get("lift"))


class AvoidListTest(unittest.TestCase):
    def test_qualified_items_and_lifts_match_resolve(self) -> None:
        sections: voice_md.Sections = {
            "Base voice": [
                entry("Avoids circle back", key="avoid:circle back", at="2026-12-01T00:00:00Z"),
                entry("Avoids circle back", key="avoid:circle back", at="2026-12-02T00:00:00Z",
                      qualifier={"audience": "friend"}, negated=True),
                entry("Avoids hey with the boss", key="avoid:hey", at="2026-12-01T00:00:00Z",
                      qualifier={"audience": "superior"}),
                entry("Avoids synergy formally", key="avoid:synergy", at="2026-12-01T00:00:00Z",
                      qualifier={"register": "formal"}),
                entry("Avoids gonna in emails", key="avoid:gonna", at="2026-12-01T00:00:00Z",
                      qualifier={"genre": "email"}),
                entry("Avoids gonna with the boss", key="avoid:gonna", at="2026-12-03T00:00:00Z",
                      qualifier={"audience": "superior"}, negated=True),
                entry("Avoids old", key="avoid:old", at="2026-12-01T00:00:00Z"),
                entry("Avoids old", key="avoid:old", at="2026-12-04T00:00:00Z", negated=True)],
            "Preset: email": [
                entry("Avoids per my last", key="avoid:per my last", at="2026-12-01T00:00:00Z"),
                entry("Avoids synergy", key="avoid:synergy", at="2026-11-01T00:00:00Z", negated=True)],
        }
        avoid = avoid_lists(sections)
        base = {(i["phrase"], json.dumps(i["qualifier"]), bool(i.get("lift"))) for i in avoid["base"]}
        self.assertIn(("hey", '{"audience": "superior"}', False), base)
        self.assertIn(("circle back", '{"audience": "friend"}', True), base)
        self.assertFalse(any(p == "old" for p, _, _ in base))
        self.assertEqual([(i["phrase"], bool(i.get("lift"))) for i in avoid["presets"]["email"]],
                         [("per my last", False), ("synergy", True)])
        for preset in ("email", "message"):
            for genre in ("email", "message"):
                for register in ("casual", "neutral", "formal"):
                    for audience in ("friend", "peer", "superior"):
                        r = Request(preset, genre, register, audience)
                        want = sorted(f.split(":", 1)[1] for f in resolve(sections, r) if f.startswith("avoid:"))
                        with self.subTest(r=r):
                            self.assertEqual(read_avoid(avoid, r), want)


class SignoffTest(unittest.TestCase):
    preset = presets_md.parse(presets_md.dump(PRESETS))[0]  # type: ignore[arg-type]

    def test_preset_signoff_by_register(self) -> None:
        got = resolve_signoff({}, req(register="formal"), self.preset, ["neutral"])
        self.assertEqual((got["text"], got["from"]), ("Best regards,\nGus", "preset"))
        got = resolve_signoff({}, req(register="casual"), self.preset, ["formal", "formal", "neutral"])
        self.assertEqual(got["text"], "Best regards,\nGus")

    def test_stated_full_and_partial(self) -> None:
        sections: voice_md.Sections = {"Base voice": [
            entry("I sign off with G", key="signoff-name:G", at="2026-12-02T00:00:00Z")]}
        got = resolve_signoff(sections, req(), self.preset, [])
        self.assertEqual((got["text"], got["name"], got["closing"]), ("Thanks,\nGus", "G", None))
        sections["Preset: email"] = [entry("Emails end Cheers, Gus", key="signoff:Cheers,\nGus",
                                           at="2026-12-01T00:00:00Z")]
        got = resolve_signoff(sections, req(), self.preset, [])
        # A narrower stated full sign-off wins over the broader name-only rule.
        self.assertEqual((got["text"], got["from"], got["name"]), ("Cheers,\nGus", "stated", None))
        got = resolve_signoff(sections, req(preset="message", genre="message"), None, [])
        self.assertEqual((got["text"], got["name"]), (None, "G"))


class VoiceCommandTest(ProfileCase):
    def test_state_scope_overrides_and_commit(self) -> None:
        self.make_profile()
        out = self.stated(trait="No exclamation marks with my boss", key="punct:!->.",
                          qualifier={"audience": "superior"})
        self.assertEqual(out["scope"], {"preset": None, "qualifier": {"audience": "superior"}})
        self.assertEqual(out["overrides"], [])
        out = self.stated(trait="No exclamation marks", key="punct:!->.")
        self.assertEqual([o["trait"] for o in out["overrides"]], ["No exclamation marks with my boss"])
        self.assertEqual(out["replaced"], 0)
        self.assertEqual(self.commits()[0], "State a voice rule: No exclamation marks")
        out = self.stated(trait="Exclamation marks are fine", key="punct:!->.")
        self.assertEqual(out["replaced"], 1)
        base = self.sections()["Base voice"]
        self.assertEqual([e["trait"] for e in base], ["No exclamation marks with my boss", "Exclamation marks are fine"])
        self.assertTrue(all(e["kind"] == "stated" and "at" in e for e in base))

    def test_override_skips_other_presets(self) -> None:
        self.make_profile()
        self.stated(trait="Short texts", key="length:short", preset="message")
        out = self.stated(trait="Long emails", key="length:long", preset="email")
        self.assertEqual(out["overrides"], [])
        out = self.stated(trait="Medium everywhere", key="length:medium")
        self.assertEqual(sorted(o["preset"] for o in out["overrides"]), ["email", "message"])

    def test_genre_qualifier_mapping(self) -> None:
        self.make_profile()
        self.add_sample("s-01", genre="meeting notes")
        out = self.stated(trait="Keep emails short", key="length:short", qualifier={"genre": "E-mails"})
        self.assertEqual(out["scope"]["qualifier"], {"genre": "email"})
        self.assertFalse(out["scope"]["genre_new"])
        out = self.stated(trait="Bullets in notes", key="structure:bullets", qualifier={"genre": "Notes"})
        self.assertEqual(out["scope"]["qualifier"], {"genre": "notes"})
        self.assertTrue(out["scope"]["genre_new"])
        self.assertEqual(out["scope"]["similar_labels"], ["meeting notes"])

    def test_state_rejects_bad_entries(self) -> None:
        self.make_profile()
        for data in ({"trait": "x"}, {"trait": "x", "key": "k", "preset": "nope"},
                     {"trait": "x", "key": "k", "qualifier": {"register": "loud"}},
                     {"trait": "two\nlines", "key": "k"}, {"trait": "x", "key": "k", "extra": 1},
                     {"trait": "x", "key": "k", "qualifier": {"genre": "email", "audience": "superior"}}):
            with self.subTest(data=data):
                result = self.state("voice", "state", "--file", self.entry_file(data))
                self.assertIn(result.json["error"]["code"], ("invalid-file", "not-found"))

    def test_avoid_list_follows_stated_and_forget(self) -> None:
        self.make_profile()
        store.write_json(self.profile, "style.json", {"version": 1, "corpus": {"x": 1}, "avoid": {"base": [], "presets": {}}})
        self.stated(trait="Never says circle back", key="avoid:Circle Back")
        self.stated(trait="No per my last email in work email", key="avoid:per my last email", preset="email")
        style = json.loads((self.profile / "style.json").read_text())
        strip = {"base": [{k: v for k, v in i.items() if k != "at"} for i in style["avoid"]["base"]],
                 "presets": {p: [{k: v for k, v in i.items() if k != "at"} for i in items]
                             for p, items in style["avoid"]["presets"].items()}}
        self.assertEqual(strip, {"base": [{"phrase": "circle back", "qualifier": None}],
                                 "presets": {"email": [{"phrase": "per my last email", "qualifier": None}]}})
        self.assertEqual(style["corpus"], {"x": 1})
        out = self.assert_ok(self.state("voice", "forget", "--key", "AVOID:  circle back"))
        self.assertEqual(out, {"ok": True, "removed": 1, "not_entry": False})
        style = json.loads((self.profile / "style.json").read_text())
        self.assertEqual(style["avoid"]["base"], [])
        self.assertTrue(self.commits()[0].startswith("Forget a voice entry"))
        self.assertEqual([e["trait"] for e in self.sections()["Base voice"]], [])

    def test_forget_key_matching(self) -> None:
        self.make_profile()
        self.stated(trait="Emails end Thanks, G", key="signoff:Thanks,\nG", preset="email")
        self.stated(trait="Keep posts Short", key="length:Short", preset="email")
        self.assert_error(self.state("voice", "forget", "--key", "signoff:thanks,\ng"), "not-found")
        self.assert_error(self.state("voice", "forget", "--key", "length: Short"), "not-found")
        self.assert_ok(self.state("voice", "forget", "--key", "length:Short"))
        self.assert_ok(self.state("voice", "forget", "--key", "signoff:Thanks,\nG"))

    def test_forget_derived_records_not_this_and_rerun_respects_it(self) -> None:
        self.make_profile()
        derived = self.root / "derived.json"
        derived.write_text(json.dumps({"base": [
            {"trait": "Uses semicolons often", "key": None, "evidence": 5, "sources": ["s-01"]},
            {"trait": "Short paragraphs", "key": "shorten:paragraphs", "evidence": 4, "sources": []}]}))
        self.assertEqual(self.assert_ok(self.state("voice", "write-derived", "--file", str(derived)))["entries"], 2)
        out = self.assert_ok(self.state("voice", "forget", "--trait", "uses semicolons  OFTEN"))
        self.assertEqual((out["removed"], out["not_entry"]), (1, True))
        base = self.sections()["Base voice"]
        nots = [e for e in base if e.get("negated")]
        self.assertEqual([(e["trait"], e["kind"]) for e in nots], [("Uses semicolons often", "stated")])
        out = self.assert_ok(self.state("voice", "write-derived", "--file", str(derived)))
        self.assertEqual((out["entries"], out["suppressed"]), (1, 1))
        traits = [(e["trait"], e["kind"], bool(e.get("negated"))) for e in self.sections()["Base voice"]]
        self.assertEqual(traits, [("Short paragraphs", "derived", False), ("Uses semicolons often", "stated", True)])
        shown = self.state("voice", "show").stdout
        self.assertIn("- Not this: Uses semicolons often", shown)

    def test_forget_unknown_and_bad_args(self) -> None:
        self.make_profile()
        self.assert_error(self.state("voice", "forget", "--key", "avoid:nothing"), "not-found")
        self.assertEqual(self.state("voice", "forget").code, 2)
        self.assertEqual(self.state("voice", "forget", "--key", "a", "--trait", "b").code, 2)

    def test_write_derived_keeps_learned_stated_and_untouched_sections(self) -> None:
        self.make_profile()
        sections: voice_md.Sections = {
            "Base voice": [entry("old derived", "derived"), entry("learned one", "learned", key="cut:opener"),
                           entry("stated one", key="avoid:synergy", at="2026-12-01T00:00:00Z")],
            "Preset: email": [entry("email derived", "derived")],
            "Preset: message": [entry("message derived", "derived"), entry("message stated", key="length:short",
                                                                          at="2026-12-01T00:00:00Z")],
        }
        store.write_text(self.profile, "voice.md", voice_md.dump(sections))
        derived = self.root / "derived.json"
        derived.write_text(json.dumps({"base": [{"trait": "new derived", "evidence": 3, "sources": ["s-02"]}],
                                       "presets": {"message": []}}))
        self.assertEqual(self.assert_ok(self.state("voice", "write-derived", "--file", str(derived)))["entries"], 1)
        got = {k: [e["trait"] for e in v] for k, v in self.sections().items()}
        self.assertEqual(got, {"Base voice": ["new derived", "learned one", "stated one"],
                               "Preset: email": ["email derived"], "Preset: message": ["message stated"]})
        derived.write_text(json.dumps({"presets": {"ghost": []}}))
        self.assert_error(self.state("voice", "write-derived", "--file", str(derived)), "not-found")
        derived.write_text(json.dumps({"base": [{"trait": "  "}]}))
        self.assert_error(self.state("voice", "write-derived", "--file", str(derived)), "invalid-file")

    def test_show_base_plus_preset_hides_overridden(self) -> None:
        self.make_profile()
        sections: voice_md.Sections = {
            "Base voice": [entry("Contractions everywhere", "derived"),
                           entry("Keep it under 200 words", key="length:under 200 words", at="2026-12-01T00:00:00Z"),
                           entry("No exclamation marks", key="punct:!->.", at="2026-12-01T00:00:00Z",
                                 qualifier={"audience": "superior"})],
            "Preset: email": [entry("Emails can run long", key="length:long", at="2026-12-02T00:00:00Z")],
            "Preset: message": [entry("Lowercase starts", "derived")],
        }
        store.write_text(self.profile, "voice.md", voice_md.dump(sections))
        text = self.state("voice", "show", "--preset", "email").stdout
        self.assertIn("Base voice:\n- Contractions everywhere (seen in 1 sample)\n", text)
        self.assertIn("- Keep it under 200 words\n", text)
        self.assertIn("- No exclamation marks (only for audience superior)", text)
        self.assertIn("Preset: email:\n- Emails can run long", text)
        self.assertNotIn("Lowercase starts", text)
        self.assertNotIn("{", text)
        # An older stated rule at the same scope never wins again, so it isn't shown.
        sections["Base voice"].append(entry("Keep it under 50 words", key="length:under 50 words",
                                            at="2026-12-05T00:00:00Z"))
        store.write_text(self.profile, "voice.md", voice_md.dump(sections))
        text = self.state("voice", "show").stdout
        self.assertNotIn("under 200", text)
        self.assertIn("Lowercase starts", text)
        self.assert_error(self.state("voice", "show", "--preset", "ghost"), "not-found")
        text = self.state("voice", "show", "--no-derived").stdout
        self.assertNotIn("Contractions everywhere", text)
        self.assertNotIn("Lowercase starts", text)
        self.assertIn("- Keep it under 50 words\n", text)
        self.assertIn("Preset: email:\n- Emails can run long", text)
        store.write_text(self.profile, "voice.md", voice_md.dump({"Base voice": [entry("Short lines", "derived")]}))
        self.assertEqual(self.state("voice", "show", "--no-derived").stdout, "No stated or learned voice entries yet.\n")

    def test_dump(self) -> None:
        self.make_profile()
        self.stated(trait="Never says circle back", key="avoid:circle back", preset="email",
                    qualifier={"register": "formal"})
        entries = self.assert_ok(self.state("voice", "dump"))["entries"]
        self.assertEqual(len(entries), 1)
        e = entries[0]
        self.assertEqual((e["section"], e["preset"], e["kind"], e["key"], e["qualifier"]),
                         ("Preset: email", "email", "stated", "avoid:circle back", {"register": "formal"}))

    def test_no_profile(self) -> None:
        self.assert_error(self.state("voice", "dump"), "no-profile")


if __name__ == "__main__":
    unittest.main()
