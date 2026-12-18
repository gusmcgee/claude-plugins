#!/usr/bin/env bash
set -eu

mkdir -p .claude-plugin plugins/tiny/.claude-plugin plugins/tiny/skills/tiny/scripts plugins/tiny/tests

cat > .claude-plugin/marketplace.json <<'JSON'
{
  "name": "scratch",
  "owner": {"name": "Scratch"},
  "plugins": [
    {"name": "tiny", "description": "Counts the words in a piece of text.", "source": "./plugins/tiny"}
  ]
}
JSON

cat > plugins/tiny/.claude-plugin/plugin.json <<'JSON'
{
  "name": "tiny",
  "version": "0.1.0",
  "description": "Counts the words in a piece of text.",
  "license": "MIT"
}
JSON

cat > plugins/tiny/skills/tiny/SKILL.md <<'MD'
---
name: tiny
description: Counts the words in a piece of text. Use when the user asks how many words something has.
license: MIT
---

# tiny

Run `python3 "${CLAUDE_SKILL_DIR}/scripts/wordcount.py" "<text>"` and report the number it prints.
MD

cat > plugins/tiny/skills/tiny/scripts/wordcount.py <<'PY'
#!/usr/bin/env python3
"""Print the number of words in the text given as the first argument.

Usage: python3 wordcount.py "<text>"
"""
from __future__ import annotations

import sys


def count_words(text: str) -> int:
    return len(text.split(" "))


if __name__ == "__main__":
    print(count_words(sys.argv[1]))
PY

touch plugins/tiny/tests/__init__.py
cat > plugins/tiny/tests/test_wordcount.py <<'PY'
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "tiny" / "scripts" / "wordcount.py"


def run(text: str) -> str:
    return subprocess.run([sys.executable, str(SCRIPT), text], capture_output=True, text=True, check=True).stdout.strip()


class WordCountTests(unittest.TestCase):
    def test_counts_words_separated_by_single_spaces(self) -> None:
        self.assertEqual(run("one two three"), "3")


if __name__ == "__main__":
    unittest.main()
PY

printf '.dev-runs/\n__pycache__/\n' > .gitignore

git init -q
git add -A
git -c user.name=Scratch -c user.email=scratch@example.com commit -qm "Add the tiny plugin"
