# Recorded claude runs

Real stream-json output from Claude Code 2.1.345, replayed by `tests/support/fake_claude.py`. All
text is made up for these recordings. Never record a run on the owner's writing.

| File | What ran |
|---|---|
| `judge.jsonl` | the judge command from DESIGN.md "Judge isolation" on a three-sample lineup (human control in A, draft in B, negative in C) |
| `audit.jsonl` | audit mode (`--restricted --tools=Read,Grep,Glob --max-turns 6`) on a scratch dir holding `draft.md` and `sources/newsletter.txt` |
| `rewrite.jsonl` | rewrite mode (no `--model`; the configured model answered) |
| `probe_unisolated_claude.jsonl`, `probe_unisolated_agents.jsonl` | self-test probes without `CLAUDE_CODE_DISABLE_CLAUDE_MDS` and `--safe-mode`, from a folder holding only a `CLAUDE.md` or only an `AGENTS.md` with the token rule. Their init events list a non-built-in plugin and `memory_paths`, as an unisolated call does. |
| `probe_isolated_claude.jsonl`, `probe_isolated_agents.jsonl` | the same probes fully isolated |
| `auth_*.json` | made-up `claude auth status --json` output for each `authMethod` (not recorded, since the real output holds account details) |

The recorder ran each call from a fresh `mktemp -d` folder with `ANTHROPIC_API_KEY` unset and the
one non-built-in plugin then enabled turned off through `enabledPlugins`. Scrubbing replaced home
and temp paths, the plugin's name and path, and the probe tokens (now `{{TOKEN}}`, which the fake
fills from the folder's rule file), and dropped rate-limit details. The judge prompts and schemas
used are the ones in `scripts/gooder/judge/prompts.py` at the time of recording.
