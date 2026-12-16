# Stated rules, asking what it knows, forgetting

Read this when the person states a general rule about their own writing, asks what the skill knows
about their writing, or asks it to forget something. Commands are written short and leave out
`--profile`; run each in its full form (SKILL.md, "Running scripts"), where "on stdin" is explained
too. Each of these can come alongside a writing request; handle it, then carry on with the request.

## A stated rule

A clearly general statement about the person's own writing ("I never say 'circle back'", "I sign
off with S on texts", "no exclamation marks with my boss", "keep LinkedIn posts short") takes effect
at once, on any path. A request about the piece in hand ("make it shorter") is a revision, not a
rule.

1. Pick the scope: a preset it names, else base voice. A genre ("LinkedIn posts"), an audience
   ("my boss": `superior`) or a register ("casual") becomes a qualifier; a rule takes a genre or an
   audience, not both, plus optionally a register.
2. Pick the key: `avoid:<phrase>` for a word or phrase to avoid (lowercase), `signoff:<full
   sign-off as written>`, `signoff-closing:<closing>` or `signoff-name:<name>` for a sign-off given
   only in part, `length:<as they said it>` for length, else a short lowercase key naming the habit
   (`punct:no exclamation marks`).
3. Run `state.py voice state --file -` with the entry on stdin:
   `{"trait": "...", "key": "...", "preset": <id or null>, "qualifier": {...}, "not": false}`.
   It commits. Read `scope` (with a genre: `genre_new`, `similar_labels`) and `overrides`.
4. Confirm in one line that names the scope, so they can narrow it: "Got it, for everything." Name
   any narrower rule in `overrides` that still wins: "Got it, for everything except emails to your
   boss." For a genre you haven't seen from them (`genre_new`), say so and name similar labels: "Got
   it, for notes, which I haven't seen from you before; or did you mean meeting notes?" For a
   sign-off, show the full sign-off you'd now write, from `presets show` and the rule: "Got it:
   emails end 'Thanks, S'."

Example. "No exclamation marks with my boss" names no preset, so it goes on base voice with an
audience qualifier: `{"trait": "No exclamation marks to their boss", "key": "punct:no exclamation
marks", "preset": null, "qualifier": {"audience": "superior"}, "not": false}`. Confirm with "Got it,
for anything to your boss."

## A character rule

A rule about a character for everything ("I do use em dashes", "never use semicolons") changes the
character rules instead. Run `state.py charset show` for the current rules (`charset`), then run
`state.py charset write --file -` with the full changed set on stdin as `{"banned": [...],
"warned": [...], "exempt_quoted": true}`, characters as `\u` escapes where needed. It commits.
Confirm in one line ("Got it, em dashes are fine from now on.").

## Asking what it knows

Run `state.py voice show`, `state.py presets show` (both text), `state.py voice show --preset <id>`
for each preset `presets show` lists, and `state.py charset show`, and tell
them in plain words: their general habits, then each kind of writing with its sign-off, then the
characters you never use for them. Never quote samples. What it knows comes from their samples and
the rules they've told it; their kept versions aren't learned from yet.

## Forgetting

For "forget X", find the entry with `state.py voice dump` (`trait`, `key`, `section`), then run
`state.py voice forget --key K` (or `--trait TEXT` when it has no key). It commits and prints
`removed`; `not-found` means nothing matched, so say so. A habit drawn from their samples is
recorded as "not this", so a later rebuild won't bring it back. Forgetting a character rule changes
the character rules as above. Confirm in one line.
