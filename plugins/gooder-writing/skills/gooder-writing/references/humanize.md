# Humanize: the fix loop

Load this after a judgment comes back `fail` with `calls_left` above 0 and fixes to work on
(pipeline.md, D7). It turns the judge's fixes into edits in the person's voice, filters them, and
judges once more. Commands are written short and leave out `--profile`; run each in its full form
(SKILL.md, "Running scripts"), where "on stdin" is explained too.

## The loop

The judgment's `fixes` are `[{"phrase", "problem"}]`: a phrase from the judged part of the draft
and what reads as generated about it. Every phrase occurs in the latest saved version, which the
working copy still holds.

1. For each fix, write a replacement for `phrase` in the person's voice, as they would write it
   (the D5 samples and `voice show` traits), fixing the `problem`. Keep the rest of the sentence.
2. Drop every fix the refusal list rules out. In refine, also drop any fix outside the spans you
   rewrote, unless the request asked to make the whole text sound less generated; list flagged
   phrases in the person's untouched text after the draft instead.
3. Run the style guard (below) on the rest, given on stdin as
   `[{"phrase": "...", "replacement": "..."}]`. Keep only the `accepted` indexes.
4. Apply the accepted fixes with `state.py working apply --piece P --pairs -`, the pairs on stdin
   with `old` = `phrase` and `new` = `replacement`. Anything in `failed` simply isn't applied.
5. If nothing was applied, the text is unchanged: ship the judged version (`best_version`) and
   stop. Make no second judge call.
6. Check cited sentences (below), run the charset gate (SKILL.md), then
   `state.py version save --piece P` and `judge.sh judge --piece P --version <new version>`.

## Refusal list

Drop a fix that would:

- invent an account of the person's actions, feelings, history or plans ("I spent all weekend on
  this", "I had nearly given up");
- add a fact, time, number or detail not in the request, the sources or the D4 answers;
- remove a citation, a concession or a required element;
- narrow a claim just to dodge a pattern;
- make the person hedgier or more deferential than they write;
- be more ornate than the line it replaces;
- remove a shared tell (a tell catalog pattern `voice show` lists among the person's traits);
- leave the draft with no use of another trait `voice show` lists for this piece's voice, counting
  the round's other kept fixes (the judge sometimes flags the person's own habits as generated);
- touch a `[placeholder]`.

A fix whose problem is a missing specific (`vague: 'the issue'`) isn't applied. The first one
becomes a note after the draft naming the detail that would help: "Saying which repair you're
waiting on would make this more specific."

## Style guard

The judge pushes toward "human"; the guard keeps that push from drifting toward a human who isn't
this person.

```
style_guard.py fixes --text <working copy path> --source <style source> --fixes - --genre G --audience A --register R --piece P
```

The style source, and `--preset` with source `corpus`, are as pipeline.md D5 set them. `--piece`
logs the run in the piece state. Read `accepted` (indexes into your fixes list) and `rejected`
(`{"index", "rule"}`). A fix is rejected for adding a phrase the person avoids (`avoid`), a filler,
intensifier, hedge or punctuation mark their writing never uses (`filler`, `intensifier`, `hedge`,
`punct`), going against their contraction habit (`contraction`), a phrase that isn't in the text
exactly once (`not-found`, `ambiguous`), overlapping another fix (`overlap`), or failing when
applied together with the rest (`together`). Don't rewrite a rejected fix to sneak it past; drop it.

Example. In a bakery owner's email, the judge flags "The new oven came Tuesday and it works."
(problem: flat, no voice). The replacement "The new oven came Tuesday and honestly it works great"
comes back rejected with rule `intensifier`, because the owner never writes "honestly". Drop it;
"The new oven came Tuesday, and it works, which is a relief" might pass.

## Cited sentences

When the piece was audited (verify.md), a fix that changes a cited sentence needs a re-audit before
the next judgment.

- If the last audit result's `reaudits_left` is 0, refuse every fix that touches a cited sentence.
- Otherwise apply them with the rest, save, and run the batched re-audit on the saved version as
  verify.md ("Re-audits") gives it. Revert each fix whose claim regressed (and every such fix if the
  re-audit comes back `unaudited`) with `working apply`, run the charset gate, save again, and judge
  that version.

## After the second judgment

Handle the result as pipeline.md D7 does, except that there's no further fix round: ship
`best_version`, which isn't always the latest, with the generated note if it applies (pipeline.md,
"Notes after the draft"). An `invalid` or `skipped` result ships `best_version` from the first
round.

## Extended tier and revisions

The extended tier (ghostwrite of 300 words or more) runs the same loop. `judge.sh` runs two judges
per round and averages them, so `fixes` may hold up to six. It still allows two rounds; the fifth
call only replaces an invalid judge. Nothing else changes for you.

A revision's judge call (`--revision`) returns no fixes and gets no fix loop (pipeline.md,
Revisions).
