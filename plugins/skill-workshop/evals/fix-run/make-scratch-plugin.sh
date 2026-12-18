#!/usr/bin/env bash
# Builds a one-plugin marketplace repo that passes skill-workshop's checks, except for the
# planted bug: wordcount.py miscounts words separated by more than one space.
set -eu

mkdir -p .claude-plugin plugins/tiny/.claude-plugin plugins/tiny/skills/tiny/scripts \
  plugins/tiny/tests plugins/tiny/evals/basic/graders

DESC="Counts the words in a piece of text."

cat > .claude-plugin/marketplace.json <<JSON
{
  "name": "scratch",
  "description": "A scratch marketplace with one plugin.",
  "owner": {"name": "Scratch"},
  "plugins": [
    {"name": "tiny", "description": "$DESC", "author": {"name": "Scratch"}, "source": "./plugins/tiny"}
  ]
}
JSON

cat > plugins/tiny/.claude-plugin/plugin.json <<JSON
{
  "name": "tiny",
  "version": "0.1.0",
  "description": "$DESC",
  "author": {"name": "Scratch"},
  "license": "MIT"
}
JSON

cat > plugins/tiny/LICENSE <<'TXT'
MIT License

Copyright (c) 2026 Scratch

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
associated documentation files (the "Software"), to deal in the Software without restriction,
including without limitation the rights to use, copy, modify, merge, publish, distribute,
sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or
substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT
NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT
OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
TXT

cat > plugins/tiny/README.md <<'MD'
# tiny

A Claude Code plugin that counts the words in a piece of text. Ask how many words a sentence or
paragraph has, and its skill runs a small Python script on the text and reports the number. It
needs only Python 3, with no other setup.

## Install

```text
/plugin marketplace add ./
/plugin install tiny@scratch
```

## License

MIT. See [LICENSE](LICENSE).
MD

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

cat > plugins/tiny/evals/basic/prompt.md <<'MD'
---
max_turns: 5
timeout_seconds: 120
allowed_tools: [Read, Bash]
---

how many words are in "the quick brown fox"?
MD

cat > plugins/tiny/evals/basic/graders/says-four.md <<'MD'
---
type: llm
---

The reply says the text has 4 words.
MD

cat > pyrightconfig.json <<'JSON'
{
  "include": ["plugins/tiny"],
  "pythonVersion": "3.9"
}
JSON

printf '.dev-runs/\n__pycache__/\norigin.git/\nplugins/*/skills/*-workspace/\n' > .gitignore

mkdir -p .claude
cat > .claude/CLAUDE.md <<'MD'
# scratch

Scripts use the Python 3 standard library. Checks before review:
`python3 -m unittest discover -s plugins/tiny/tests -t plugins/tiny`,
`claude plugin validate --strict .claude-plugin/marketplace.json` and
`claude plugin validate --strict plugins/tiny`.

Pushing to main is fine; never force-push.
MD

git init -q -b main
git config user.name Scratch
git config user.email scratch@example.com
git add -A
git commit -qm "Add the tiny plugin"
git init -q --bare origin.git
git remote add origin origin.git
git push -q -u origin main
