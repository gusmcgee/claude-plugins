export const meta = {
  name: '{{PLUGIN}}-review',
  description: 'One review pass of {{PLUGIN}}: blind lenses and critics in parallel, one merge, batched verification',
  phases: [
    { title: 'Review', detail: 'lens reviewers and, when asked, critics, in parallel' },
    { title: 'Merge', detail: 'one agent merges duplicates and drops sub-bar findings' },
    { title: 'Verify', detail: 'batched skeptical verification, about 4 findings per verifier' },
  ],
}

// Agents start in the repo root, so a relative run path keeps the owner's home folder out of the prompts.
// The script stays fixed while plan.md changes: agents read settled decisions and the plan from the run folder.
const RUN = (args && args.run) || '.dev-runs/{{RUN_ID}}'
const PASS = (args && args.pass) || 1
const BASE = (args && args.base) || 'HEAD~1'
const FULL = Boolean(args && args.full)
const CRITICS = Boolean(args && args.critics)

const CONTEXT = `Read .claude/CLAUDE.md first, then ${RUN}/plan.md. The plugin is {{PLUGIN_PATH}}. The settled decisions in plan.md are SETTLED: don't argue against them; flag only text that contradicts them. plan.md's owner-data line says which of the owner's data you may read; everything else of theirs is off-limits. Don't edit any file. Report only. Cite file:line.`
const BAR = `{{BAR_BLOCK}}`
const RULES = `${CONTEXT}\n${BAR}`

// Mid-run passes run the diff lenses; the last pass before Done runs the full lenses. Prompts come from briefs.md.
const DIFF_LENSES = [
  { key: 'diff', prompt: `LENS: diff reviewer. Review \`git diff ${BASE}..HEAD\`. {{DIFF_REVIEWER_BRIEF}} Report only what a command or transcript line reproduces, and quote it.` },
  { key: 'coldrun', prompt: `LENS: cold run. {{COLD_RUN_BRIEF}}` },
]
const FULL_LENSES = [
  { key: 'docs-scripts', prompt: `LENS: docs against scripts. {{BRIEF}}` },
  { key: 'docs-docs', prompt: `LENS: docs against docs. {{BRIEF}}` },
  { key: 'platform', agentType: 'claude-code-guide', prompt: `LENS: Claude Code claims. {{BRIEF}}` },
]
const CRITIC_VIEWS = [
  { key: 'vehicle', prompt: `VANTAGE POINT: the vehicle. {{BRIEF}}` },
  { key: 'product', prompt: `VANTAGE POINT: the product for its user. {{BRIEF}}` },
  { key: 'simplest', prompt: `VANTAGE POINT: the simplest version. {{BRIEF}}` },
  { key: 'safeguards', prompt: `VANTAGE POINT: missing safeguards. {{BRIEF}}` },
]
const CRITIC = `You are a critic. {{CRITICS_BRIEF}}`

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

const lenses = FULL ? FULL_LENSES : DIFF_LENSES

phase('Review')
const results = await parallel([
  ...lenses.map(l => () => agent(`${RULES}\n${l.prompt}`, { label: `p${PASS}:${l.key}`, phase: 'Review', schema: FINDINGS, agentType: l.agentType })
    .then(r => r && ({ lens: l.key, ...r }))),
  ...(CRITICS ? CRITIC_VIEWS : []).map(c => () => agent(`${CONTEXT}\n${CRITIC}\n${c.prompt}`, { label: `p${PASS}:critic:${c.key}`, phase: 'Review', schema: IDEAS })
    .then(r => r && ({ critic: c.key, ...r }))),
])
const got = results.filter(Boolean)
const pool = got.filter(r => r.lens).flatMap(r => r.findings.map(f => ({ ...f, lens: r.lens })))
const critics = got.filter(r => r.critic).flatMap(r => r.ideas.map(i => ({ ...i, critic: r.critic })))
log(`pass ${PASS}: ${pool.length} findings from ${lenses.length} lenses, ${critics.length} critic ideas`)

let merged = { merged: [], dropped: [] }
if (pool.length) {
  phase('Merge')
  merged = await agent(`${RULES}\nYou are the triage editor for one review pass. (1) Merge findings that describe the same problem, keeping the best fix and every source lens. (2) Drop anything below the BAR or against a settled decision, with a one-line reason. (3) Mark platform=true when checking it needs the Claude Code docs. Give each merged finding an id like m1.\n\nFINDINGS:\n${JSON.stringify(pool)}`,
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
  agent(`${RULES}\n{{VERIFIER_BRIEF}}\n\nCLAIMS:\n${JSON.stringify(b.map(f => ({ id: f.id, severity: f.severity, location: f.location, problem: f.problem, evidence: f.evidence, fix: f.fix })))}`,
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
  survived, refuted, triage_dropped: merged.dropped,
  critics, wrong_design: critics.filter(c => c.wrong_design),
  verdicts_by_lens: got.filter(r => r.verdict).map(r => ({ lens: r.lens, verdict: r.verdict })),
}
