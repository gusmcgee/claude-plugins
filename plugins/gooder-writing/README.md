# gooder-writing

A Claude Code skill that writes as you. It drafts and edits in your own voice, checks its drafts
with a judge that has never seen your profile, and gets better from what you actually send.

> **Status:** v1 is built on the `build/v1` branch and I'm testing it now. It isn't released yet.
> [DESIGN.md](DESIGN.md) is the spec the whole skill gets built from. It ships in two stages. The
> first writes, checks drafts and sources, and takes the rules you state. Learning from what you
> send, presets split by formality, an AI comparison piece for each preset, reshaping presets after
> setup, and Word or PDF intake come in the second.

## One piece, start to finish

Here's a ghostwritten email to a landlord, followed through the four places the work happens. You
only show up in the yellow lane. The checks run as separate Claude sessions that start with nothing,
so your profile, your other skills and the conversation can't sway them.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/journey-dark.png">
  <img alt="One ghostwritten email moving between four lanes: you, the skill, isolated checks and your profile. You ask, answer a few questions, get the draft and paste back what you sent; the skill learns from that and the next draft starts from it." src="docs/img/journey-light.png">
</picture>

Solid lines happen every time. Dashed lines and boxes happen only sometimes (the audit only runs
when you gave sources) or on a later piece. Steps 6 and 7 can loop once, within a fixed budget, and
you get the best-scoring version, which isn't always the last one. The dashed line along the bottom
is the whole point: what you send back shapes the next draft.

## Three ways in

The skill sorts every request before it does anything. Short messages that aren't for a boss or the
public, plus commit messages and code comments, take the fast path and get almost nothing. Your own
writing gets light touches. A piece written from scratch gets the full treatment.

| | Fast path | Refine | Ghostwrite |
|---|---|---|---|
| For example | a quick Slack reply or a commit message | "tighten my cover letter" | "write my landlord about the heat" |
| Reads your profile | base voice, the closest preset's notes, and your sign-offs | yes | yes |
| Asks you questions | missing facts only | only what would change it | only what would change it |
| Pulls your samples | no | yes | yes |
| Voice rewrite pass | no | no | yes |
| Source audit | no | only cited sentences it rewrote, with sources you gave | only with sources you gave |
| Blind judge calls | 0 | 0 for light edits, else up to 3 | up to 3, or up to 5 at 300+ words |
| Touches your own words | n/a | only what you asked | n/a |
| Saves a draft and learns | no | yes | yes |
| Where the result goes | the reply, in a code block ready to copy, or the file itself if you named one | a saved copy, or the file itself if you named one | a saved copy you can send from, or the file itself if you named one |

## Your kinds of writing

Every sample gets tagged with what kind of writing it is and how formal it is. Groups of those
become your presets, named however you want, and each preset owns its own slice of the grid so no
sample ever counts twice. There are no fixed categories. Grant proposals, Slack messages and wedding
toasts all work, and you can add, split, merge or rename presets by asking.

When a request lands somewhere your samples don't cover, the skill splits the job. Layout, greeting
and sign-off come from the closest kind of writing. Tone comes from everything you've written at
that level of formality.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/presets-dark.png">
  <img alt="A grid of kinds of writing (email, message, essay) by formality (casual, neutral, formal). Work email, texts and essays each own some cells. An email to your roommate lands in the empty casual email cell, so its layout and sign-off come from the work email preset and its tone from all your casual writing." src="docs/img/presets-light.png">
</picture>

The counts are an example. A kind of writing at one level of formality can become its own preset
once you've given it two pieces, if you agree, and until then it borrows from the closest one. The
skill says plainly when it has little to go on. When you ask it to polish something you wrote in a
kind of writing it has little of, it offers to keep your original as a sample. It asks whether you
had AI help first, and kept pieces start counting the next time you add samples (once three are
waiting, it offers to do that). Ignore the offer and nothing happens.

## The blind test

A separate Claude model (Sonnet) reads three unlabeled pieces and guesses how likely it is that AI
wrote each one. One is your draft, one is something you actually wrote, and one is an AI-written
piece on a topic you've written about. The draft passes when the judge rates it about the same as
your real writing. If the judge can't tell the AI piece from your real writing, its verdict gets
thrown out.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/blind-test-dark.png">
  <img alt="Three shuffled pieces go to a judge that has never seen your profile. Example scores: your draft 34, a real sample 28, an AI-written piece 81. The draft passes because it is within 15 of your real writing, and the judge counts because the AI piece scored at least 20 above it." src="docs/img/blind-test-light.png">
</picture>

The scores are an example. The judge is told any number of the pieces might involve AI (none or all
included) and nothing about your style. Long pieces get judged on one 800-word excerpt so each check
stays small.

When a draft doesn't pass, the judge points at phrases. Pushing text toward "sounds human" could
just as easily push it toward a human who isn't you, so every suggested fix goes through two filters
first.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/fix-filter-dark.png">
  <img alt="Judge flags phrases, the skill rewrites each one, then the refusal list drops fixes that invent a fact, cut a citation or make you hedgier or fancier, and the style guard drops fixes that add a filler, hedge or punctuation mark you never use, add a phrase you banned, or flip your contractions. What survives is applied and re-judged if budget is left." src="docs/img/fix-filter-light.png">
</picture>

The style guard measures against your own writing and only filters fixes. It never blocks a draft.

## How it learns

Paste back what you actually sent (or edit the saved draft file) and the skill compares it with what
it showed you. Each change becomes a small typed note, like a word swap, a new sign-off, or a bigger
move like cutting the opener or trimming a third. One edit could just be a mood, so a note only
joins your voice once it shows up in two separate pieces to different people. Every update is a git
commit, so any of it can be undone.

Habits land where they belong. A word habit you only show in work emails stays with work emails,
one that shows up across your casual writing applies to casual writing, and one you show everywhere
becomes part of your base voice. Structure habits (openers, sign-offs, length) always stay with the
kind of writing they came from. If you want one everywhere, just tell it.

Your profile (samples, voice notes, saved drafts) is its own private git repo in a folder you
choose, `~/.claude/gooder-writing/` by default, so plugin updates and uninstalls never touch it.
It can also sit inside a repo you already keep, like a dotfiles repo: its commits only ever take
files from the profile folder.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/learning-dark.png">
  <img alt="Learning loop: the draft shown is compared with your final, each change becomes a typed note, notes wait until two separate pieces to different people agree, then join your voice notes with a git commit. Never learned from: requests like make it shorter, a plain thanks, a draft taken unchanged, changed facts, fast-path text, other people's text." src="docs/img/learning-light.png">
</picture>

For a kind of writing it has no samples of yet, word habits still count but structure waits. The
skill tells you once that a couple of samples, or a rule you state, would let it learn.

## Or just tell it

You don't have to wait for it to notice. Say how you write and it takes effect right away, with a
one-line answer that says where the rule applies so you can narrow it. A rule you state beats
anything it learned, and if it clashes with something more specific you said before, the answer
tells you.

```text
> I never say "circle back"
  Got it, for everything. It stays out of drafts and fixes.

> I sign off with G
  Got it: emails end "Thanks, G", formal emails end "Best regards, G".

> no exclamation marks with my boss
  Got it, for anything you write to your boss.

> what do you know about how I write?
  Your voice notes and character rules, in plain words.

> forget the semicolon one
  Done. It comes back only if your edits show it again.
```

## Install

In Claude Code:

```text
/plugin marketplace add gusmcgee/claude-plugins
/plugin install gooder-writing@gusmcgee
```

Then run `/reload-plugins`. Your profile goes in `~/.claude/gooder-writing/` unless you change it
under `/plugin`, Installed, Configure options.

## First run

With no profile yet, the skill offers to build one from a folder of your writing, or you can ask
for it yourself ("set up gooder-writing from ~/writing"). A few pieces of each kind you care about
is enough to start. It stops for you at most twice, and every step is saved, so an interrupted
setup picks up where it left off. Whatever you asked for in the meantime still gets written.

1. Point it at a folder of your writing (plain text, Markdown or `.eml` email files) and say where
   it came from (Gmail, school, a blog) and whether any of it had AI help.
2. It scans for hidden instructions and flags them.
3. It reads each piece, tags it by kind, formality and audience, and marks the lines you didn't
   write (quoted replies, forwards, signature blocks, assignment questions). A script cuts those
   lines and changes nothing else.
4. **You check** a grouped summary (who, what kind, how formal) and what was cut, and fix anything
   it got wrong. A cut that would take out more than 40% of a piece waits for your yes. When nothing
   needs an answer, this comes with the next stop instead of its own.
5. **You confirm** the presets, their names and sign-offs (including the name you sign with), and
   the character rules.
6. It tests that the judge really starts with nothing.
7. It writes one AI piece on the topic of one of your samples, to compare against.
8. It writes voice notes, only where you differ from that AI piece.
9. It measures your style (sentence length, punctuation, contractions).
10. It tells you what it still needs from you.
11. It offers to change one setting so Claude Code stops asking before it uses the skill in each
    new folder.

## Ground rules

- **It writes how you write, never what you did.** Facts come from you. Anything missing gets asked
  for, or marked `[like this]` if you say to just write it. If you ask for more length than your
  facts can fill, it asks you for a bit more first.
- **It never makes up something you did.** Filler is fine. "I spent a week on this" is not.
- **Your edited version is final.** It changes your text only as far as you ask, and your small
  slips stay.
- **It won't trade quality for a better score.** No more hedging or deference than you use, no
  fancier lines, and it never cuts a citation to pass the judge.
- **Only your own writing teaches it.** Samples teach style, never facts, and nothing it drafted
  ever becomes a sample, however much you edited it.
- **What you tell it beats what it guessed.** A rule you state outranks anything it learned or
  measured, and you can ask what it knows or make it forget.
- **Your project's rules come first.** Rubrics, citation styles and style guides come from what you
  say, the project's CLAUDE.md, or files you name.
- **It tells you when it's guessing.** Thin coverage gets said plainly instead of papered over.

## Design

Everything above is a summary. [DESIGN.md](DESIGN.md) has the full spec: thresholds, the judge's
isolation and self-test, the learning rules, open questions, and how changes to the design get made.
