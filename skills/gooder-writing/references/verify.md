# Verify: the source audit

Load this at D6 (pipeline.md): the piece makes claims or citations and the person gave at least one
source for this request. A blind auditor checks each claim against those sources; you fix what it
can't support. Commands are written short and leave out `--profile`; run each in its full form
(SKILL.md, "Running scripts"), where "on stdin" is explained too.

## Sources

Sources are only what the person gave for this request: files they name and text they paste. Never
add a source of your own. The skill reads no links: ask the person to paste the page's text, and
after "just write it" list that claim as unsourced.

Store each source in the piece before drafting:

- a file: `state.py sources add --piece P --file <path>`;
- pasted text: `state.py sources add --piece P --text - --name "<short name>"` with the text on
  stdin, exactly as pasted.

Run `scan_injection.py` on each as for reference text (pipeline.md, D2). A source that isn't plain
text (`sources add` fails on a Word file or PDF) gets a request to paste its text or save it as
plain text.

## The audit

1. Draft with the sources open, using only what they say. Run Round 0 and save (pipeline.md) first,
   so the audit sees the text the judge will start from.
2. Run `judge.sh audit --piece P --version V`. Read `status`, `claims` (each `claim`, `source`,
   `supported` as `yes`, `no` or `partial`, and `note`), `reaudits_left` and `reason`.
3. For each claim marked `no` or `partial`, reword it to what its source supports when the source
   makes that clear. Never cut the claim or its citation. When the source doesn't settle it, leave
   the wording and list the claim as unsettled.
4. If you reworded anything, apply it with `working apply`, run the charset gate (SKILL.md) and
   `state.py version save --piece P` before judging.

**When `status` is `unaudited`** (the isolation self-test hasn't passed, the call failed or hit its
turn cap, or the piece already had its audit), don't retry. Check each claim against the sources
yourself, fix it the same way, and say after the draft that the sources weren't independently
checked.

**Refine.** Only cited sentences you rewrote count. If you rewrote none, run no audit, unless the
person asked for a source check. Otherwise run the audit and act only on claims in sentences you
rewrote; the person's own sentences stay as they wrote them.

## Re-audits

A piece gets one audit and one batched re-audit, plus one batched re-audit per revision that
touches a cited sentence. Pass the claims to check, as they now read, on stdin as a JSON list of
strings (`["The garden fed 40 families last summer [2]", ...]`):

- inside the fix loop (humanize.md): `judge.sh audit --piece P --version V --claims -`; revert each
  fix whose claim regressed (`yes` to `partial` or `no`, or `partial` to `no`), and every fix it
  checked if it comes back `unaudited`;
- for a revision that rewrote or added cited sentences: `judge.sh audit --piece P --version V
  --claims - --revision`; list any claim that isn't `yes`. Never rerun the full audit.

Once `reaudits_left` is 0, refuse every humanize fix that touches a cited sentence.

## Before shipping

Every cited sentence changed since the audit was re-audited, reverted, or is listed as unsettled.
Then add, after the draft, only what applies, in plain words:

- claims changed: what you reworded to match its source;
- unsettled: claims a source doesn't clearly support;
- unsourced: claims with no source the person gave, or a link whose text they didn't paste.

Example: "I changed '40 families' to 'about 30 families' to match the county report. The volunteer
count isn't in any of the sources you gave me."
