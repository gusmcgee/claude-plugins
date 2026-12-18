export const meta = {
  name: '{{PLUGIN}}-review',
  description: 'One wide review round of {{PLUGIN}}: full lenses and, when asked, critics in parallel, one merge, batched verification',
  phases: [
    { title: 'Review', detail: 'lens reviewers and, when asked, critics, in parallel' },
    { title: 'Merge', detail: 'one agent merges duplicates and drops sub-bar findings' },
    { title: 'Verify', detail: 'batched skeptical verification, about 4 findings per verifier' },
  ],
}

// Agents start in the repo root, so a relative run path keeps the owner's home folder out of the prompts.
// The briefs stay in briefs.md and the moving parts in the run folder, so this script rarely changes.
const RUN = args && args.run
if (!RUN) throw new Error('pass args.run: the absolute path of the run folder')
const PASS = (args && args.pass) || 1
const BRIEFS = args && args.briefs
if (!BRIEFS) throw new Error('pass args.briefs: the absolute path of skill-workshop references/briefs.md')
const WHERE = args && args.work ? `in the checkout at ${args.work}` : 'in this checkout'
const MODE = (args && args.mode) || 'improve'
const LENSES_ON = !(args && args.lenses === false)
const CRITICS = Boolean(args && args.critics)
const EVAL_JSON = (args && args.eval_json) || `${RUN}/eval-p${PASS}.json`

const CONTEXT = `Read .claude/CLAUDE.md first, then ${BRIEFS}: its "Shared parts" section and the section for your role named below. The run folder is ${RUN}; its plan.md holds the task, the SETTLED decisions and the owner-data line. Review {{PLUGIN_PATH}} ${WHERE}. Don't edit any file. Report only. Cite file:line.`
const lens = (key, name, extra = '', agentType) =>
  ({ key, agentType, prompt: `ROLE: the "${name}" lens, under "Review lenses" in briefs.md.${extra}` })

const LENSES = {
  improve: [
    lens('correctness', 'Correctness'),
    lens('docs', 'Docs'),
    lens('coldrun', 'Cold run', ` Run the eval with \`--json ${EVAL_JSON}\`; that file is the one you may write.`),
  ],
  new: [
    lens('correctness', 'Correctness'),
    lens('docs', 'Docs'),
    lens('platform', 'Claude Code claims', '', 'claude-code-guide'),
    lens('person', 'The person and cost'),
    ...(args && args.dryrun ? [lens('dryrun', 'Build dry run')] : []),
  ],
}[MODE]
const CRITIC_VIEWS = [
  { key: 'vehicle', question: 'The vehicle: is each part carried by the right thing: skill text, script, workflow or hook?' },
  { key: 'product', question: 'The product: does it do the job for the person using it, in real use?' },
  { key: 'simplest', question: 'The simplest version: what would a tenth of it look like, and what would be lost?' },
  { key: 'safeguards', question: 'Missing safeguards: what fails silently, gets gamed or drifts, and what cheap check would catch it?' },
]

const FINDINGS = {
  type: 'object',
  properties: {
    findings: { type: 'array', items: { type: 'object', properties: {
      severity: { type: 'string', enum: ['blocker', 'major', 'minor'] },
      location: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } },
      required: ['severity', 'location', 'problem', 'evidence', 'fix'] } },
    verdict: { type: 'string' },
  },
  required: ['findings', 'verdict'],
}
const IDEAS = {
  type: 'object',
  properties: {
    ideas: { type: 'array', items: { type: 'object', properties: {
      decision: { type: 'string' }, instead: { type: 'string' }, costs: { type: 'string' }, buys: { type: 'string' },
      cheap_test: { type: 'string' }, wrong_design: { type: 'boolean' } },
      required: ['decision', 'instead', 'costs', 'buys', 'cheap_test', 'wrong_design'] } },
  },
  required: ['ideas'],
}
const MERGED = {
  type: 'object',
  properties: {
    merged: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, sources: { type: 'array', items: { type: 'string' } },
      severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, location: { type: 'string' },
      problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' },
      platform: { type: 'boolean', description: 'true if verifying needs the Claude Code docs' } },
      required: ['id', 'sources', 'severity', 'location', 'problem', 'evidence', 'fix', 'platform'] } },
    dropped: { type: 'array', items: { type: 'object', properties: { problem: { type: 'string' }, why: { type: 'string' } }, required: ['problem', 'why'] } },
  },
  required: ['merged', 'dropped'],
}
const VERDICTS = {
  type: 'object',
  properties: {
    verdicts: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, refuted: { type: 'boolean' }, confidence: { type: 'string', enum: ['high', 'medium', 'low'] },
      severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, reason: { type: 'string' },
      better_fix: { type: 'string' } }, required: ['id', 'refuted', 'confidence', 'severity', 'reason'] } },
  },
  required: ['verdicts'],
}

const lenses = LENSES_ON ? LENSES : []
const critics = CRITICS ? CRITIC_VIEWS : []

phase('Review')
const results = await parallel([
  ...lenses.map(l => () => agent(`${CONTEXT}\n${l.prompt}`, { label: `p${PASS}:${l.key}`, phase: 'Review', schema: FINDINGS, agentType: l.agentType })
    .then(r => r && ({ lens: l.key, ...r }))),
  ...critics.map(c => () => agent(`${CONTEXT}\nROLE: a critic, under "Critics" in briefs.md. Your vantage point: ${c.question}`, { label: `p${PASS}:critic:${c.key}`, phase: 'Review', schema: IDEAS })
    .then(r => r && ({ critic: c.key, ...r }))),
])
const got = results.filter(Boolean)
const missing = [...lenses.map(l => l.key), ...critics.map(c => `critic:${c.key}`)]
  .filter(k => !got.some(r => r.lens === k || `critic:${r.critic}` === k))
const pool = got.filter(r => r.lens).flatMap(r => r.findings.map(f => ({ ...f, lens: r.lens })))
const ideas = got.filter(r => r.critic).flatMap(r => r.ideas.map(i => ({ ...i, critic: r.critic })))
log(`pass ${PASS}: ${pool.length} findings from ${lenses.length} lenses, ${ideas.length} critic ideas, missing: ${missing.join(', ') || 'none'}`)

let merged = { merged: [], dropped: [] }
if (pool.length) {
  phase('Merge')
  merged = await agent(`${CONTEXT}\nYou are the triage editor for one review round. (1) Merge findings that describe the same problem, keeping the best fix and every source lens. (2) Drop anything below the BAR in briefs.md or against a settled decision, with a one-line reason. (3) Mark platform=true when checking it needs the Claude Code docs. Give each merged finding an id like m1.\n\nFINDINGS:\n${JSON.stringify(pool)}`,
    { label: `p${PASS}:merge`, phase: 'Merge', schema: MERGED })
  if (!merged) merged = { merged: pool.map((f, i) => ({ id: `m${i + 1}`, sources: [f.lens], platform: f.lens === 'platform', ...f })), dropped: [] }
}

const chunk = (arr, n) => arr.reduce((acc, x, i) => (i % n ? acc[acc.length - 1].push(x) : acc.push([x]), acc), [])
const batches = [
  ...chunk(merged.merged.filter(f => f.platform), 4).map(b => ({ b, type: 'claude-code-guide' })),
  ...chunk(merged.merged.filter(f => !f.platform), 4).map(b => ({ b, type: undefined })),
]

phase('Verify')
const vres = await parallel(batches.map(({ b, type }, i) => () =>
  agent(`${CONTEXT}\nROLE: the batched verifier, under "Batched verifier" in briefs.md.\n\nCLAIMS:\n${JSON.stringify(b.map(f => ({ id: f.id, severity: f.severity, location: f.location, problem: f.problem, evidence: f.evidence, fix: f.fix })))}`,
    { label: `p${PASS}:verify:${i + 1}`, phase: 'Verify', schema: VERDICTS, agentType: type })))
const verdicts = Object.fromEntries(vres.filter(Boolean).flatMap(v => v.verdicts).map(v => [v.id, v]))

const survived = [], refuted = []
for (const f of merged.merged) {
  const v = verdicts[f.id]
  if (v && !v.refuted && v.confidence !== 'low') survived.push({ ...f, severity: v.severity, fix: v.better_fix || f.fix, verifier_reason: v.reason })
  else refuted.push({ id: f.id, problem: f.problem, why: v ? v.reason : 'no verdict returned' })
}
const count = s => survived.filter(f => f.severity === s).length
return {
  pass: PASS,
  counts: { raw: pool.length, merged: merged.merged.length, triage_dropped: merged.dropped.length, blocker: count('blocker'), major: count('major'), minor: count('minor') },
  survived, refuted, triage_dropped: merged.dropped, missing,
  critics: ideas, wrong_design: ideas.filter(c => c.wrong_design),
  eval_json: lenses.some(l => l.key === 'coldrun') ? EVAL_JSON : null,
  verdicts_by_lens: got.filter(r => r.verdict).map(r => ({ lens: r.lens, verdict: r.verdict })),
}
