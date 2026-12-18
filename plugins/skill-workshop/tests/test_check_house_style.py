from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
SCRIPT = PLUGIN / "skills" / "skill-workshop" / "scripts" / "check_house_style.py"
EXCEPTIONS = SCRIPT.parent.parent / "house-style-exceptions.json"

SKILL_MD = """---
name: demo
description: A demo skill.
license: MIT
---

# demo

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/tool.py" run
bash "${CLAUDE_PLUGIN_ROOT}/skills/demo/scripts/other.sh"
```
"""

README = """# demo

## Install

```text
/plugin install demo@gusmcgee
```

## License

MIT. See [LICENSE](LICENSE).
"""


class HouseStyleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.exceptions = self.root / "exceptions.json"
        self.exceptions.write_text("{}")
        self.make_plugin("demo")
        self.write(".claude-plugin/marketplace.json", json.dumps(
            {"plugins": [{"name": "demo", "description": "Demo plugin."}]}))
        self.write("pyrightconfig.json", json.dumps({"include": ["plugins/demo"]}))
        self.write(".gitignore", "*.pyc\nplugins/*/skills/*-workspace/\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write(self, rel: str, text: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def make_plugin(self, name: str) -> None:
        base = f"plugins/{name}"
        self.write(f"{base}/.claude-plugin/plugin.json", json.dumps(
            {"name": name, "description": "Demo plugin.", "license": "MIT"}))
        self.write(f"{base}/LICENSE", "MIT License\n")
        self.write(f"{base}/README.md", README)
        self.write(f"{base}/skills/demo/SKILL.md", SKILL_MD)
        self.write(f"{base}/skills/demo/scripts/tool.py",
                   '"""Tool."""\nfrom __future__ import annotations\n')
        self.write(f"{base}/skills/demo/scripts/pkg/mod.py",
                   "from __future__ import annotations\n")
        self.write(f"{base}/evals/basic/prompt.md", "Do the thing.\n")

    def run_check(self, *args: str) -> tuple[int, dict]:
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.root),
             "--exceptions", str(self.exceptions), *args],
            capture_output=True, text=True)
        lines = proc.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1, proc.stdout + proc.stderr)
        return proc.returncode, json.loads(lines[0])

    def assert_fails(self, check: str) -> list[dict]:
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertFalse(out["ok"])
        self.assertEqual({f["check"] for f in out["failures"]}, {check}, out)
        for failure in out["failures"]:
            self.assertEqual(failure["plugin"], "demo")
            self.assertTrue(failure["detail"])
        return out["failures"]

    def test_clean_plugin_passes(self) -> None:
        code, out = self.run_check()
        self.assertEqual((code, out), (0, {"ok": True, "failures": [], "excepted": []}))

    def test_desc_match(self) -> None:
        self.write(".claude-plugin/marketplace.json", json.dumps(
            {"plugins": [{"name": "demo", "description": "Something else."}]}))
        self.assert_fails("desc-match")

    def test_desc_match_missing_entry(self) -> None:
        self.write(".claude-plugin/marketplace.json", json.dumps({"plugins": []}))
        self.assert_fails("desc-match")

    def test_license_file_missing(self) -> None:
        (self.root / "plugins/demo/LICENSE").unlink()
        self.assert_fails("license")

    def test_license_field(self) -> None:
        self.write("plugins/demo/.claude-plugin/plugin.json", json.dumps(
            {"name": "demo", "description": "Demo plugin.", "license": "Apache-2.0"}))
        self.assert_fails("license")

    def test_license_frontmatter(self) -> None:
        self.write("plugins/demo/skills/demo/SKILL.md", SKILL_MD.replace("license: MIT\n", ""))
        self.assert_fails("license")

    def test_license_in_body_does_not_count(self) -> None:
        text = SKILL_MD.replace("license: MIT\n", "") + "\nlicense: MIT\n"
        self.write("plugins/demo/skills/demo/SKILL.md", text)
        self.assert_fails("license")

    def test_script_path_unquoted(self) -> None:
        self.write("plugins/demo/skills/demo/SKILL.md", SKILL_MD.replace(
            '"${CLAUDE_SKILL_DIR}/scripts/tool.py"', "${CLAUDE_SKILL_DIR}/scripts/tool.py"))
        self.assert_fails("script-paths")

    def test_script_path_bare(self) -> None:
        self.write("plugins/demo/skills/demo/SKILL.md",
                   SKILL_MD + "\nRun `python3 scripts/tool.py check`.\n")
        failures = self.assert_fails("script-paths")
        self.assertIn("scripts/tool.py", failures[0]["detail"])

    def test_script_path_other_variable(self) -> None:
        self.write("plugins/demo/skills/demo/SKILL.md",
                   SKILL_MD + '\npython3 "${HOME}/scripts/tool.py"\n')
        self.assert_fails("script-paths")

    def test_script_path_in_frontmatter_allowed_tools_is_fine(self) -> None:
        text = SKILL_MD.replace("license: MIT\n", "license: MIT\nallowed-tools: "
                                "Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py *)\n", 1)
        self.write("plugins/demo/skills/demo/SKILL.md", text)
        self.assertEqual(self.run_check()[0], 0)

    def test_script_path_prose_mention_is_fine(self) -> None:
        self.write("plugins/demo/skills/demo/SKILL.md",
                   SKILL_MD + "\nSee `scripts/tool.py` for details.\n")
        self.assertEqual(self.run_check()[0], 0)

    def test_future_annotations_top_level(self) -> None:
        self.write("plugins/demo/skills/demo/scripts/tool.py", '"""Tool."""\n')
        self.assert_fails("future-annotations")

    def test_future_annotations_nested(self) -> None:
        self.write("plugins/demo/skills/demo/scripts/pkg/mod.py", "import os\n")
        failures = self.assert_fails("future-annotations")
        self.assertIn("pkg/mod.py", failures[0]["detail"])

    def test_readme_missing_install(self) -> None:
        self.write("plugins/demo/README.md", README.replace("## Install", "## Setup"))
        self.assert_fails("readme-sections")

    def test_readme_missing_license(self) -> None:
        self.write("plugins/demo/README.md", README.split("## License")[0])
        self.assert_fails("readme-sections")

    def test_readme_license_wording(self) -> None:
        self.write("plugins/demo/README.md",
                   README.replace("MIT. See [LICENSE](LICENSE).", "MIT"))
        self.assert_fails("readme-sections")

    def test_evals_missing(self) -> None:
        (self.root / "plugins/demo/evals/basic/prompt.md").unlink()
        self.assert_fails("evals")

    def test_evals_case_yaml_counts(self) -> None:
        (self.root / "plugins/demo/evals/basic/prompt.md").unlink()
        self.write("plugins/demo/evals/basic/case.yaml", 'schema_version: "1.0"\n')
        self.assertEqual(self.run_check()[0], 0)

    def test_pyright_include_inside_plugin(self) -> None:
        self.write("pyrightconfig.json", json.dumps({"include": ["plugins/demo/tests"]}))
        self.assertEqual(self.run_check()[0], 0)

    def test_pyright_include_missing(self) -> None:
        self.write("pyrightconfig.json", json.dumps({"include": ["plugins/demo-two"]}))
        self.assert_fails("pyright-include")

    def test_gitignore(self) -> None:
        self.write(".gitignore", "*.pyc\n")
        self.assert_fails("gitignore")

    def test_exceptions(self) -> None:
        self.write(".gitignore", "*.pyc\n")
        (self.root / "plugins/demo/LICENSE").unlink()
        self.exceptions.write_text(json.dumps({"demo": {"gitignore": "until converted"}}))
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([f["check"] for f in out["failures"]], ["license"])
        self.assertEqual(out["excepted"], [{"plugin": "demo", "check": "gitignore"}])
        self.exceptions.write_text(json.dumps(
            {"demo": {"gitignore": "until converted", "license": "until converted"}}))
        code, out = self.run_check()
        self.assertEqual((code, out["ok"], out["failures"]), (0, True, []))
        self.assertEqual(len(out["excepted"]), 2)

    def test_default_checks_every_plugin(self) -> None:
        self.make_plugin("second")
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual({f["plugin"] for f in out["failures"]}, {"second"})
        code, out = self.run_check("plugins/demo")
        self.assertEqual(code, 0, out)

    def test_unknown_plugin_is_usage_error(self) -> None:
        code, out = self.run_check("plugins/nope")
        self.assertEqual(code, 2)
        self.assertFalse(out["ok"])
        self.assertIn("error", out)


class SeededExceptionsTest(unittest.TestCase):
    def test_exceptions_file_shape(self) -> None:
        data = json.loads(EXCEPTIONS.read_text())
        self.assertIsInstance(data, dict)
        for checks in data.values():
            for check, reason in checks.items():
                self.assertIsInstance(check, str)
                self.assertIsInstance(reason, str)
                self.assertTrue(reason)


if __name__ == "__main__":
    unittest.main()
