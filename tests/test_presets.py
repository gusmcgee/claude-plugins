from typing import Any, Dict, List, Tuple

from tests.support.harness import GWTestCase, Result
from tests.support.sample_fixtures import write_json, write_sample
from gooder import presets_md


class PresetsTestCase(GWTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.assert_ok(self.state("setup", "init"))

    def derive(self) -> Dict[str, Dict[str, Any]]:
        return {p["id"]: p for p in self.assert_ok(self.state("presets", "derive"))["presets"]}

    def write_presets(self, presets: List[Dict[str, Any]]) -> Result:
        return self.state("presets", "write", "--file", str(write_json(self.root / "presets.json", presets)))


class DeriveTest(PresetsTestCase):
    def test_genres_become_presets_and_small_ones_merge(self) -> None:
        for i in range(4):
            write_sample(self.profile, f"s-0{i}", "email", register="formal" if i < 3 else "neutral",
                         audience="superior", signoff="Best,\nSam" if i < 2 else None)
        write_sample(self.profile, "s-10", "essay", register="formal", audience="public", source="Google Docs")
        write_sample(self.profile, "s-11", "essay", register="formal", audience="public", source="Google Docs")
        write_sample(self.profile, "s-20", "message", register="casual", audience="friend", source="iMessage")
        write_sample(self.profile, "s-21", "message", register="casual", audience="friend", source="iMessage",
                     signoff="x")
        write_sample(self.profile, "s-30", "cover letter", register="formal", audience="superior")
        write_sample(self.profile, "s-40", "text", register="casual", audience="friend", source="iMessage")
        write_sample(self.profile, "s-50", "report", provenance="assisted")
        write_sample(self.profile, "s-51", "report", provenance="assisted")
        presets = self.derive()
        self.assertEqual(set(presets), {"email", "essay", "message"})
        email = presets["email"]
        self.assertEqual((email["cells"], email["originals"], email["thin"]), (["email", "cover letter"], 5, False))
        self.assertEqual(email["registers"], ["neutral", "formal"])
        self.assertEqual(email["observed_signoffs"], {"formal": "Best,\nSam"})
        self.assertEqual(email["name"], "Email")
        self.assertTrue(email["new"])
        self.assertEqual(presets["message"]["cells"], ["message", "text"])
        self.assertEqual((email["folded"], presets["message"]["folded"], presets["essay"]["folded"]),
                         (["cover letter"], ["text"], []))
        self.assertEqual(presets["message"]["observed_signoffs"], {"casual": "x"})
        self.assertEqual((presets["essay"]["originals"], presets["essay"]["thin"]), (2, True))

    def test_all_small_genres_share_one_preset(self) -> None:
        write_sample(self.profile, "s-01", "email")
        write_sample(self.profile, "s-02", "notes")
        presets = self.derive()
        self.assertEqual(list(presets), ["email"])
        self.assertEqual((presets["email"]["cells"], presets["email"]["originals"]), (["email", "notes"], 2))
        self.assertEqual(presets["email"]["folded"], ["notes"])
        self.assertTrue(presets["email"]["thin"])

    def test_no_originals(self) -> None:
        self.assertEqual(self.derive(), {})

    def test_existing_presets_keep_names_and_take_new_cells(self) -> None:
        for i in range(3):
            write_sample(self.profile, f"s-0{i}", "email", audience="superior")
        presets = [{"id": "work", "name": "Work email", "cells": ["email"], "signoffs": {"neutral": "Thanks,\nSam"},
                    "structure": ["opens with the ask"], "length_target": 0.8}]
        (self.profile / "presets.md").write_text(presets_md.dump(presets))  # type: ignore[arg-type]
        write_sample(self.profile, "s-10", "memo", audience="superior")
        write_sample(self.profile, "s-20", "post", audience="public", register="casual", source="web")
        write_sample(self.profile, "s-21", "post", audience="public", register="casual", source="web")
        derived = self.derive()
        self.assertEqual(derived["work"]["name"], "Work email")
        self.assertFalse(derived["work"]["new"])
        self.assertEqual((derived["work"]["cells"], derived["work"]["new_cells"]), (["email", "memo"], ["memo"]))
        self.assertEqual(derived["work"]["folded"], ["memo"])
        self.assertTrue(derived["post"]["new"])

    def test_nearest_counts_shared_tags(self) -> None:
        for sid, genre, reg, aud, src in (("s-01", "email", "formal", "superior", "Gmail"),
                                          ("s-02", "email", "formal", "superior", "Gmail"),
                                          ("s-03", "message", "casual", "friend", "iMessage"),
                                          ("s-04", "message", "casual", "friend", "iMessage"),
                                          ("s-05", "toast", "casual", "friend", "Notes")):
            write_sample(self.profile, sid, genre, register=reg, audience=aud, source=src)
        self.assertIn("toast", self.derive()["message"]["cells"])


class WriteTest(PresetsTestCase):
    def setUp(self) -> None:
        super().setUp()
        for i in range(3):
            write_sample(self.profile, f"s-0{i}", "email")
        write_sample(self.profile, "s-10", "essay")
        write_sample(self.profile, "s-11", "essay")
        write_sample(self.profile, "s-20", "notes")

    def test_write_round_trips(self) -> None:
        data = self.assert_ok(self.write_presets([
            {"id": "email", "name": "Work email", "cells": ["email", "notes"],
             "signoffs": {"neutral": "Thanks,\nSam"}, "structure": ["opens with the ask"]},
            {"id": "essay", "name": "Essays", "cells": ["Essay"], "signoffs": {}}]))
        self.assertEqual(data["presets"], ["email", "essay"])
        parsed = presets_md.parse((self.profile / "presets.md").read_text())
        self.assertEqual(parsed[0]["signoffs"], {"neutral": "Thanks,\nSam"})
        self.assertEqual(parsed[1]["cells"], ["essay"])
        self.assertIsNone(parsed[1]["length_target"])

    def test_omitted_fields_keep_their_current_values(self) -> None:
        self.assert_ok(self.write_presets([
            {"id": "email", "name": "Email", "cells": ["email", "notes"], "structure": ["short"],
             "length_target": 0.9},
            {"id": "essay", "name": "Essays", "cells": ["essay"]}]))
        self.assert_ok(self.write_presets([
            {"id": "email", "name": "Mail", "cells": ["email", "notes"]},
            {"id": "essay", "name": "Essays", "cells": ["essay"]}]))
        email = presets_md.parse((self.profile / "presets.md").read_text())[0]
        self.assertEqual((email["name"], email["structure"], email["length_target"]), ("Mail", ["short"], 0.9))

    def test_every_cell_needs_exactly_one_owner(self) -> None:
        data = self.assert_error(self.write_presets([
            {"id": "email", "name": "Email", "cells": ["email", "essay"]},
            {"id": "essay", "name": "Essay", "cells": ["essay"]}]), "invalid-file")
        self.assertIn("'essay' belongs to more than one preset", data["error"]["message"])
        self.assertIn("'notes' has originals but no preset", data["error"]["message"])

    def test_field_validation(self) -> None:
        data = self.assert_error(self.write_presets([
            {"id": "Email!", "name": "two\nlines", "cells": [], "signoffs": {"loud": "Hi"}, "length_target": -1,
             "colour": "red"}]), "invalid-file")
        for expected in ("id must be", "name must be one line", "cells must be", "signoffs must map",
                         "length_target must be", "unknown key colour"):
            self.assertIn(expected, data["error"]["message"])

    def test_small_preset_is_refused_unless_it_is_the_only_one(self) -> None:
        data = self.assert_error(self.write_presets([
            {"id": "email", "name": "Email", "cells": ["email", "essay"]},
            {"id": "notes", "name": "Notes", "cells": ["notes"]}]), "refused")
        self.assertIn("notes", data["error"]["message"])
        self.assert_ok(self.write_presets([{"id": "all", "name": "Everything", "cells": ["email", "essay", "notes"]}]))


class WriteAfterSetupTest(PresetsTestCase):
    def setUp(self) -> None:
        super().setUp()
        for i in range(3):
            write_sample(self.profile, f"s-0{i}", "email")
        write_sample(self.profile, "s-10", "essay", register="formal")
        write_sample(self.profile, "s-11", "essay", register="formal")
        self.assert_ok(self.write_presets([
            {"id": "email", "name": "Email", "cells": ["email"], "signoffs": {"neutral": "Thanks,\nSam"}},
            {"id": "essay", "name": "Essays", "cells": ["essay"]}]))
        self.assert_ok(self.state("setup", "finish"))

    def test_new_cells_and_presets_are_allowed(self) -> None:
        write_sample(self.profile, "s-20", "memo")
        write_sample(self.profile, "s-30", "post", register="casual")
        write_sample(self.profile, "s-31", "post", register="casual")
        self.assert_ok(self.write_presets([
            {"id": "email", "name": "Email", "cells": ["email", "memo"], "structure": ["opens with the ask"]},
            {"id": "essay", "name": "Essays", "cells": ["essay"], "signoffs": {"formal": "Best,\nSam"}},
            {"id": "post", "name": "Posts", "cells": ["post"], "signoffs": {"casual": "-S"}}]))

    def test_changes_to_existing_presets_are_refused(self) -> None:
        for presets in (
                [{"id": "email", "name": "Mail", "cells": ["email"]}, {"id": "essay", "name": "Essays", "cells": ["essay"]}],
                [{"id": "email", "name": "Email", "cells": ["email", "essay"]}],
                [{"id": "email", "name": "Email", "cells": ["email"]}, {"id": "extra", "name": "Extra", "cells": ["essay"]}],
                [{"id": "email", "name": "Email", "cells": ["email"], "signoffs": {"neutral": "Cheers"}},
                 {"id": "essay", "name": "Essays", "cells": ["essay"]}]):
            with self.subTest(presets=presets):
                self.assertIn("isn't available yet",
                              self.assert_error(self.write_presets(presets), "refused")["error"]["message"])

    def test_signoffs_only_for_registers_with_originals(self) -> None:
        data = self.assert_error(self.write_presets([
            {"id": "email", "name": "Email", "cells": ["email"]},
            {"id": "essay", "name": "Essays", "cells": ["essay"], "signoffs": {"casual": "later"}}]), "invalid-file")
        self.assertIn("no casual originals", data["error"]["message"])


class ShowTest(PresetsTestCase):
    def test_show(self) -> None:
        self.assertEqual(self.state("presets", "show").stdout, "No presets yet.\n")
        for i in range(2):
            write_sample(self.profile, f"s-0{i}", "email", register="formal")
        write_sample(self.profile, "s-02", "email", register="neutral")
        presets = [{"id": "email", "name": "Work email", "cells": ["email"],
                    "signoffs": {"formal": "Best,\nSam", "neutral": "Thanks,\nSam"},
                    "structure": ["opens with the ask"], "length_target": 0.8},
                   {"id": "essay", "name": "Essays", "cells": ["essay"], "signoffs": {}, "structure": [],
                    "length_target": None}]
        (self.profile / "presets.md").write_text(presets_md.dump(presets))  # type: ignore[arg-type]
        text = self.state("presets", "show").stdout
        self.assertIn("Work email (id: email)", text)
        self.assertIn("Original samples: 3 (neutral 1, formal 2)", text)
        self.assertIn("Sign-off (formal): Best, / Sam", text)
        self.assertIn("Structure: opens with the ask", text)
        self.assertIn("about 80% of the usual length", text)
        self.assertIn("Essays (id: essay)", text)
        self.assertIn("Thin: fewer than 3", text)
        self.assertNotIn("{", text)
