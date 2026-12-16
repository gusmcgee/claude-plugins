import unittest

from tests.support import harness  # noqa: F401
from gooder import formats, presets_md, voice_md
from gooder.errors import GWError

PRESETS = """# Presets

## Work email
- id: "email"
- cells: ["email"]
- signoffs: {"neutral": "Thanks,\\nG", "formal": "Best,\\nGus"}
- structure: ["opens with the ask"]
- length_target: null

## Notes
- id: "notes"
- cells: ["notes", "journal"]
- signoffs: {}
- structure: []
- length_target: 0.8
"""


class PresetsTest(unittest.TestCase):
    def test_round_trip(self) -> None:
        presets = presets_md.parse(PRESETS)
        self.assertEqual([p["id"] for p in presets], ["email", "notes"])
        self.assertEqual(presets[0]["signoffs"]["neutral"], "Thanks,\nG")
        self.assertEqual(presets_md.parse(presets_md.dump(presets)), presets)

    def test_errors(self) -> None:
        for text in (PRESETS.replace('- id: "notes"', '- id: "email"'),
                     PRESETS.replace("- cells", "- cellz"),
                     PRESETS.replace("length_target: 0.8", "length_target: soon"),
                     "## X\n- cells: []\n"):
            with self.subTest(text=text[:40]), self.assertRaises(GWError):
                presets_md.parse(text)


VOICE = """# Voice

## Base voice
- Uses contractions everywhere. {"kind": "derived", "key": null, "evidence": 12, "sources": ["s-03"]}
- Never says "circle back". {"kind": "stated", "key": "avoid:circle back", "evidence": 1, "sources": [], "qualifier": {"register": "formal"}, "at": "2026-12-15T20:41:07Z"}

## Preset: email
- Opens with a question. {"kind": "stated", "key": null, "evidence": 1, "sources": [], "not": true}
"""


class VoiceTest(unittest.TestCase):
    def test_round_trip(self) -> None:
        sections = voice_md.parse(VOICE)
        self.assertEqual(list(sections), ["Base voice", "Preset: email"])
        self.assertEqual(sections["Base voice"][1].get("qualifier"), {"register": "formal"})
        self.assertTrue(sections["Preset: email"][0].get("negated"))
        self.assertEqual(voice_md.parse(voice_md.dump(sections)), sections)

    def test_plain(self) -> None:
        text = voice_md.plain(voice_md.parse(VOICE), ["Base voice", voice_md.section_for_preset("email")])
        self.assertIn('- Never says "circle back". (only for register formal)', text)
        self.assertIn("- Not this: Opens with a question.", text)
        self.assertNotIn("{", text)

    def test_trait_with_braces(self) -> None:
        sections = voice_md.parse('## Base voice\n- Writes {name} placeholders. {"kind": "derived", "key": null, "evidence": 2, "sources": []}\n')
        self.assertEqual(sections["Base voice"][0]["trait"], "Writes {name} placeholders.")

    def test_entry_without_metadata(self) -> None:
        with self.assertRaises(GWError):
            voice_md.parse("## Base voice\n- just a trait\n")


class JsonFilesTest(unittest.TestCase):
    def test_template_charset(self) -> None:
        charset = formats.load_charset(None)
        self.assertIn("\u2014", charset["banned"])
        self.assertTrue(charset["exempt_quoted"])

    def test_judge_state_defaults(self) -> None:
        import tempfile
        from pathlib import Path

        state = formats.load_judge_state(Path(tempfile.mkdtemp()))
        self.assertIsNone(state["result"])
        self.assertEqual(state["disabled_plugins"], [])


if __name__ == "__main__":
    unittest.main()
