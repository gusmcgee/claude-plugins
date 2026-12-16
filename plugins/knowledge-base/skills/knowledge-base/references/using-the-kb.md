# Using the KB — answering, producing, and the feedback loop

Capture is the cost; this is the return: the moment the KB is *used*.

## Answering from the corpus

Retrieve in this order — it's designed so the cheap step usually ends the search:

1. **The map** (`CLAUDE.md`, already in context). Its index rows exist to tell you which file to
   open without grepping. In a KB split into per-folder `INDEX.md` files, the map names the folder
   and its `INDEX.md` names the file; grep a large one rather than reading it whole. If a row can't do that, the row is badly written — fix its document's `covers:` line and
   re-run `kb_index.py --apply` now.
2. **The spine**, also in context. If the question touches a recurring thread, open
   `connections/CONNECTIONS.md` before answering, not after. Cross-document threads are the one
   thing that *only* this KB knows.
3. **The file itself.** Open it. Read the passage. Confirm the claim is on the page.
4. **Only then**, general knowledge — explicitly labeled as outside the corpus.

Non-negotiables when answering:

- **Verify before citing.** Recalling a fact from a document you captured is not the same as the
  document saying it. If you drafted an answer from memory, say so and go check before sending.
- **Cite document + section**, precisely enough to navigate to: *(Week 3 Notes → Supply Shocks)*,
  *(Smith 2024 → Methods)*. A bare filename is not a citation.
- **Say "the KB doesn't cover this"** plainly, then offer to capture the source that would. A
  confident answer over a known hole is the single worst failure mode a KB has, because it
  destroys the reason to trust every *good* answer.
- **Cross-check sibling material.** Reference keys, worked examples, prior answers, and errata
  often confirm or correct each other. Where two captured documents disagree, that's a
  `contradicts` connection — record it while you're looking at it.

## Producing output (the L4 layer)

Most KBs are built to write something: posts, memos, briefs, papers, answers under someone's
name. That's `my-work/`, and it has its own rules.

**Ghost-writing as the user.** When output goes out under their name, it has to read as theirs:

- Keep a **voice profile** — a KB-native file holding the observable rules (sentence length,
  punctuation they never use, how they open and close, hedges they do and don't use) plus a small
  **corpus of their actual past work**. Samples beat adjectives; two real paragraphs teach more
  than a page of description.
- **Right-size to the brief.** Match the length and effort of the thing being written, including
  hitting a rubric's *minimum* when that's what full credit takes. Over-polishing is its own tell:
  a piece noticeably better-structured than everything else they've written reads as not-theirs.
- **Source only from the corpus.** Every claim and every citation traces to captured material. If
  the argument needs evidence the KB lacks, say so and offer to capture it — never quietly reach
  for general knowledge in a piece that's supposed to be grounded.
- **Never name the scaffolding.** The KB's internal structure — unit numbers, folder names, "the
  index says" — must not surface in the output. Concepts appear as the user's own understanding;
  only genuine external sources appear as references.
- **Match their citation style exactly** (bare parenthetical URLs vs. footnotes vs. author-date).
  This is where ghost-written text most often gives itself away.
- **Save on finalize, unasked.** The moment a piece is done it goes in `my-work/<type>/` with
  frontmatter: date, the brief it answers, and which KB sources it used. Finished work that lives
  only in a chat log is lost work — and today's final draft is tomorrow's voice sample.

## Preferences are rules, and rules live in `CLAUDE.md`

When a preference is stated or a correction given (how to lay out an answer, an ordering, a word
never to use), write it into the project's `CLAUDE.md` **in that same turn**, before continuing,
as a rule someone else could follow, with an example of the right shape. "He likes concise
answers" is not a rule. "List every option in source order, one line each, ✅/❌ per option,
1-based numbering, rationale in a separate block below the list" is.

## Task playbooks

When one *kind* of task recurs — the same genre of question, the same review, the same weekly
deliverable — it earns its own playbook, kept next to the material it serves
(`quizzes/answering-playbook.md`, `filings/response-playbook.md`). Put in it what only experience
teaches: the traps, the patterns in how the material phrases things, the distinctions that get
mixed up, what a good answer has looked like before.

It's KB-native: list it in `manifest.json`'s `audit.ignore`.

`UPDATE-PLAYBOOK.md` is just the first and most important of these: the capture task's playbook.

## The feedback loop

The KB's most valuable entries are the ones written *after* something was checked against reality:
an answer graded, a claim challenged, a draft returned with comments. That outcome is evidence
nothing in the sources contains, and it's gone within a day if you don't write it down.

When an answer gets verified:

1. **Record the outcome** as a row in the map's `## Verification log`: the claim, what turned
   out to be true, and (step 2) the cause. Note the score with the work in `my-work/` too if it
   has one.
2. **Trace every miss to a cause,** and write the cause down — it is the part that transfers.
   The three structural ones: the source was captured but misread (fix the derived doc), the
   source was never captured (a real gap), or two things got conflated (that's a `contrasts`
   connection, and those are the highest-value ones you can write). The map's `## Verification
   log` ships a starter taxonomy of the recurring reasoning failures beneath those; use and extend
   it. `kb_audit.py` flags a logged outcome with no cause.
3. **Promote gaps that cost something.** A gap list where every entry looks equally urgent gets
   ignored. "This gap cost a point on a graded item — pull that source first" gets acted on. Note
   it in the map's **Known gaps** section, and in the manifest entry's `notes` if the source has an
   id (`manifest.py upcoming add` if it doesn't).

Do the same on the way in: if a question the corpus *should* answer turns out to have no source
behind it, that's a capture request, not a shrug. File it as `pending` if it has an id, or with
`manifest.py upcoming add "..."` if it doesn't yet.
