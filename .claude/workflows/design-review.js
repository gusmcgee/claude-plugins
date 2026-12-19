export const meta = {
  name: 'design-review',
  description: 'Lean review round of gooder-writing DESIGN.md: 3 lens reviewers + build dry run, one merge/dedupe pass, batched verification',
  phases: [
    { title: 'Review', detail: '3 lens reviewers and a build dry run, in parallel' },
    { title: 'Merge', detail: 'one agent merges duplicates and drops sub-bar findings' },
    { title: 'Verify', detail: 'batched skeptical verification, about 4 findings per verifier' },
  ],
}

// Agents start in the repo root, so a relative path keeps the owner's home folder out of the repo.
const DOC = 'plugins/gooder-writing/DESIGN.md'
const SETTLED = `SETTLED decisions (never argue against these; only flag text that contradicts them): Claude Code only; ships as a Claude Code plugin in the gusmcgee marketplace (the gusmcgee/claude-plugins monorepo), with the profile in its own git repo outside the plugin at ~/.claude/gooder-writing/ by default (owner decision; the spike showed pre-approved script writes there don't prompt); one person per install; AI-detection judge only, no authorship judge; the style guard filters fixes and never blocks; at most 3 judge calls per piece (5 for ghostwrites of 300+ words) plus 1 per substantive revision, all on Sonnet (owner decision after the judge-signal spike; the self-test probes and the auditor stay on Haiku); the skill asks content questions conversationally (grouped where it can, follow-ups allowed) but never about its own internals. Also owner-decided (don't argue the choice, only flag text that implements it badly): open genre labels with presets that own (genre, register) cells; the person can state voice rules directly, ask what the skill knows, and forget entries; no automatic re-check, expiry or digest of learned entries; register pools supply tone when the primary preset lacks the request's register; structural and length learning; a named project file is written with Claude Code's own file tools on every version; with no profile, a real first request gets a setup offer that says how long setup takes and is written right after setup (or written low confidence if declined); long pieces are judged on one excerpt; a habit seen with only one recipient stays pending; a new request to the same person starts a fresh piece unless it points back to an old one; judge calls bill whatever the person normally uses with no notice or question (ANTHROPIC_API_KEY is removed from judge calls when a subscription login exists, so a shell-only key never bills judge calls when a subscription login exists, even if the person's own session uses that key; a key from settings or saved by /login still bills judge calls; accepted by the owner); when a refine piece's voice source is thin or its genre has no preset, the skill offers once to keep the person's original as a sample (asked about AI help, queued, folded in by the next add-samples run, no model call at offer time); the build ships in two stages as the Build plan's Stages section sets out (v1 includes verify with the auditor and keeps matched finals for v2 to learn from), and builders and reviewers run as parallel subagents, with agent teams only where workers must talk repeatedly; a request whose facts can't fill its asked length gets one ask for more specifics before drafting, and after that ask the draft is written to the length without inventing (owner decision after the eval rounds); a judge fix may not strip the draft's last use of one of the person's own voice traits, and the machine-written note leaves those spots out (owner raised no objection after the calibration run); structured stdin data is block-style YAML, never JSON (platform constraint: Claude Code prompts on a brace followed by a quote even for pre-approved commands); samples are cleaned by authorship, not patterns: the tagger marks whole lines the person didn't write, with a reason, a script removes exactly those lines, cuts past 40% of a file's words wait for the person, and every cut is named to them in plain words (owner decision after a regex cleaner deleted a memo's body); setup's last step offers to add a user-level Skill(gooder-writing:gooder-writing) allow rule, since the skill's allowed-tools make Claude Code ask before each model use of it until the person picks don't ask again in that folder.`
const BAR = `BAR FOR A FINDING: DESIGN.md is a design kernel, not an implementation spec, and it is already long. Only report something if two competent builders reading the doc would ship visibly different behavior for the person, a different runtime cost, or a broken product. Gaps a competent builder would fill sensibly on their own (exact flags, field lists, message wording, script internals, edge cases with an obvious answer) are NOT findings. Prefer fixes that cut or merge text over fixes that add it; a fix that adds more than about two sentences must be worth it. Severity: blocker = wrong, self-contradictory or unbuildable as written; should-fix = a real gap that changes behavior, cost or the person's experience. Don't report nits.`
const RULES = `Read ${DOC} in full. It is the design kernel for a Claude Code skill that writes in its installer's own voice and learns from their edits. Review the doc itself, not the code built from it. Do NOT edit any file; report only. Do NOT read plugins/gooder-writing/NOTES.md or anything under ~/.claude/skills/; the doc must stand alone. ${SETTLED}\n${BAR}\nCite line numbers. For each finding give a concrete, tight fix (exact replacement or added sentence). Mark big_picture=true only if the fix changes what the person experiences, runtime cost, or a settled decision.`

const LENSES = [
  { key: 'design', prompt: `LENS: design soundness. (a) Internal consistency: numbers vs the Thresholds table, cross-references, terms used before or without definition or defined two ways, contradictions between sections. (b) Buildability: plan every file in Layout from the doc alone and report each place you'd have to guess in a way that changes behavior or cost (inputs no step produces, data stored nowhere, ambiguous rules where builders diverge visibly).` },
  { key: 'platform', agentType: 'claude-code-guide', prompt: `LENS: Claude Code platform claims. Check every claim about Claude Code against CURRENT official docs (code.claude.com/docs: skills, cli-reference, headless, permissions, permission-modes, settings, env-vars, hooks) and local \`claude --help\` / \`claude --version\` (never run anything that calls a model or changes settings). Cover install/loading, protected paths and permission modes, allowed-tools, every judge-isolation flag and env var, the init-event fields checked, structured_output, --restricted, the self-test design, and claude -p auth. Report only claims that are wrong or would make the build fail, with evidence (URL or help text) and the exact replacement text.` },
  { key: 'person', prompt: `LENS: the person's experience and runtime cost. Walk through as the installer: install and setup, a short fast-path message, a ghostwritten email, a long essay with sources, a refine of their own text, a "make it shorter" revision, pasting back their sent version, editing the saved draft, adding samples, a Claude Code update, each permission mode. Count subprocess model calls and main-model context per path against the Cost discipline section. Flag friction, surprises, questions about internals (forbidden), silent failures, anything that keeps text from being ready to send, and any cost the doc doesn't budget.` },
]

const FINDINGS = {
  type: 'object',
  properties: {
    findings: { type: 'array', items: { type: 'object', properties: {
      severity: { type: 'string', enum: ['blocker', 'should-fix'] },
      lines: { type: 'string' }, title: { type: 'string' }, problem: { type: 'string' }, fix: { type: 'string' },
      big_picture: { type: 'boolean' } }, required: ['severity', 'lines', 'title', 'problem', 'fix', 'big_picture'] } },
    clean_summary: { type: 'string' },
  },
  required: ['findings', 'clean_summary'],
}
const DRYRUN = {
  type: 'object',
  properties: {
    plan: { type: 'string', description: 'concise file-by-file build plan' },
    questions: { type: 'array', items: { type: 'object', properties: {
      question: { type: 'string' }, lines: { type: 'string' }, changes_behavior_or_cost: { type: 'boolean' },
      suggested_answer: { type: 'string' } }, required: ['question', 'lines', 'changes_behavior_or_cost', 'suggested_answer'] } },
  },
  required: ['plan', 'questions'],
}
const MERGED = {
  type: 'object',
  properties: {
    merged: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, sources: { type: 'array', items: { type: 'string' } },
      severity: { type: 'string', enum: ['blocker', 'should-fix'] }, lines: { type: 'string' },
      title: { type: 'string' }, problem: { type: 'string' }, fix: { type: 'string' }, big_picture: { type: 'boolean' },
      platform: { type: 'boolean', description: 'true if verifying needs the Claude Code docs' } },
      required: ['id', 'sources', 'severity', 'lines', 'title', 'problem', 'fix', 'big_picture', 'platform'] } },
    dropped: { type: 'array', items: { type: 'object', properties: { title: { type: 'string' }, why: { type: 'string' } }, required: ['title', 'why'] } },
  },
  required: ['merged', 'dropped'],
}
const VERDICTS = {
  type: 'object',
  properties: {
    verdicts: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, refuted: { type: 'boolean' }, confidence: { type: 'string', enum: ['high', 'medium', 'low'] },
      severity: { type: 'string', enum: ['blocker', 'should-fix', 'nit'] }, reason: { type: 'string' },
      better_fix: { type: 'string' } }, required: ['id', 'refuted', 'confidence', 'severity', 'reason'] } },
  },
  required: ['verdicts'],
}

const round = (args && args.round) || 10

phase('Review')
const reviews = await parallel([
  ...LENSES.map(l => () => agent(`${RULES}\n${l.prompt}`, { label: `r${round}:${l.key}`, phase: 'Review', schema: FINDINGS, agentType: l.agentType })
    .then(r => r && ({ lens: l.key, ...r }))),
  () => agent(`${RULES}\nTASK: build dry run. Write a concise file-by-file implementation plan for everything in the doc's Layout and Build plan, from the doc alone. Then list every question you would need answered before building. For each, say whether the answer would change behavior the person sees or runtime cost (true) or is a low-level builder's call (false), and suggest an answer.`,
    { label: `r${round}:dryrun`, phase: 'Review', schema: DRYRUN }).then(r => r && ({ lens: 'dryrun', ...r })),
])
const got = reviews.filter(Boolean)
const dry = got.find(r => r.lens === 'dryrun') || null
const raw = got.filter(r => r.lens !== 'dryrun').flatMap(r => r.findings.map(f => ({ ...f, lens: r.lens })))
const dryAsFindings = dry ? dry.questions.filter(q => q.changes_behavior_or_cost).map(q => ({
  severity: 'should-fix', lines: q.lines, title: q.question, problem: `Build dry run could not answer this from the doc: ${q.question}`,
  fix: q.suggested_answer, big_picture: false, lens: 'dryrun' })) : []
const pool = [...raw, ...dryAsFindings]
log(`round ${round}: ${raw.length} reviewer findings + ${dryAsFindings.length} dry-run questions that matter`)

let merged = { merged: [], dropped: [] }
if (pool.length) {
  phase('Merge')
  merged = await agent(`${RULES}\nYou are the triage editor for one review round. Below are all findings from several independent reviewers plus questions from a build dry run, as JSON. (1) Merge findings that describe the same underlying problem into one, keeping the best fix and listing every source lens. (2) Drop anything below the BAR above, or that conflicts with a settled or provisional decision, with a one-line reason. (3) Mark platform=true when checking it needs the Claude Code docs. Check the doc text yourself where needed; don't verify in depth, a separate verifier does that. Give each merged finding a short id like m1, m2.\n\nFINDINGS:\n${JSON.stringify(pool)}`,
    { label: `r${round}:merge`, phase: 'Merge', schema: MERGED })
  if (!merged) merged = { merged: pool.map((f, i) => ({ id: `m${i + 1}`, sources: [f.lens], platform: f.lens === 'platform', ...f })), dropped: [] }
}
log(`merged to ${merged.merged.length}; dropped ${merged.dropped.length} at triage`)

const chunk = (arr, n) => arr.reduce((acc, x, i) => (i % n ? acc[acc.length - 1].push(x) : acc.push([x]), acc), [])
const plat = merged.merged.filter(f => f.platform)
const rest = merged.merged.filter(f => !f.platform)
const batches = [...chunk(plat, 4).map(b => ({ b, type: 'claude-code-guide' })), ...chunk(rest, 4).map(b => ({ b, type: undefined }))]

phase('Verify')
const vres = await parallel(batches.map(({ b, type }, i) => () =>
  agent(`${RULES}\nYou are a skeptical verifier. For EACH claimed problem below, try hard to REFUTE it against the actual doc text: already handled elsewhere, a misreading, a low-level builder's call the doc rightly leaves open, below the bar, or a conflict with a settled or provisional decision. Only if it survives, confirm it, give your own severity, and improve the fix if you can (prefer cutting text to adding it). Default to refuted=true with low confidence if unsure. Return one verdict per id.\n\nCLAIMS:\n${JSON.stringify(b.map(f => ({ id: f.id, severity: f.severity, lines: f.lines, title: f.title, problem: f.problem, fix: f.fix })))}`,
    { label: `r${round}:verify:${i + 1}`, phase: 'Verify', schema: VERDICTS, agentType: type })))
const verdicts = Object.fromEntries(vres.filter(Boolean).flatMap(v => v.verdicts).map(v => [v.id, v]))

const survived = [], refuted = []
for (const f of merged.merged) {
  const v = verdicts[f.id]
  if (v && !v.refuted && v.confidence !== 'low' && v.severity !== 'nit') survived.push({ ...f, severity: v.severity, fix: v.better_fix || f.fix, verifier_reason: v.reason })
  else refuted.push({ id: f.id, title: f.title, why: v ? v.reason : 'no verdict returned' })
}
return {
  round,
  counts: { raw: raw.length, dryrun_questions: dry ? dry.questions.length : 0, dryrun_material: dryAsFindings.length, merged: merged.merged.length, triage_dropped: merged.dropped.length, survived: survived.length },
  survived, refuted, triage_dropped: merged.dropped,
  clean: got.filter(r => r.clean_summary).map(r => ({ lens: r.lens, summary: r.clean_summary })),
  dryrun_plan: dry ? dry.plan : null,
  dryrun_minor_questions: dry ? dry.questions.filter(q => !q.changes_behavior_or_cost).map(q => q.question) : [],
}
