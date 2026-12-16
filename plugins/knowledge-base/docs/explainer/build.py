"""The README diagrams, as SVG. render.py turns them into the PNGs under docs/img/."""
from xml.sax.saxutils import escape as esc


class Fig:
    def __init__(self, w, h, mid, label):
        self.w, self.h, self.mid, self.aria, self.p = w, h, mid, label, []

    def a(self, s):
        self.p.append(s)

    def text(self, x, y, s, cls, anchor='start', extra=''):
        self.a(f'<text class="{cls}" x="{x}" y="{y}" text-anchor="{anchor}"{extra}>{esc(s)}</text>')

    def lines(self, x, y, rows, cls, anchor='start', lh=15):
        for i, s in enumerate(rows):
            self.text(x, y + i * lh, s, cls, anchor)

    def rect(self, x, y, w, h, cls, rx=8):
        self.a(f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}"/>')

    def box(self, cx, cy, w, h, cls, title, sub=None):
        self.rect(cx - w / 2, cy - h / 2, w, h, cls)
        if sub:
            self.text(cx, cy - 3, title, 'bt', 'middle')
            self.text(cx, cy + 12, sub, 'bs', 'middle')
        else:
            self.text(cx, cy + 4, title, 'bt', 'middle')

    def path(self, d, cls='e', arrow=True):
        m = f' marker-end="url(#ah-{self.mid})"' if arrow else ''
        self.a(f'<path class="{cls}" d="{d}"{m}/>')

    def label(self, x, y, s, anchor='middle'):
        self.text(x, y, s, 'el', anchor)

    def svg(self):
        defs = (f'<defs><marker id="ah-{self.mid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
                f'markerHeight="7" orient="auto-start-reverse"><path class="ah" d="M0,0 L10,5 L0,10 z"/></marker></defs>')
        return (f'<svg viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{esc(self.aria)}">{defs}\n'
                + '\n'.join(self.p) + '\n</svg>')


# Alt text, kept word for word in step with the README's <img alt> so both describe the same figure.
ALT = {
    'journey': (
        'One update moving between four lanes: you, Claude, the scripts Claude runs, and the files in '
        'your KB. You ask. Claude lists every source, manifest.py diffs that list and imports the new '
        'ones as pending, Claude fetches each one, files the original and converts it, manifest.py marks '
        'it captured with its version, Claude writes summaries and fixes the gap lists while kb_index '
        'rewrites the index, Claude records connections, and kb_audit runs until clean, then Claude '
        'commits the update and reports back to you.'
    ),
    'layers': (
        'Four layers. CLAUDE.md, the map, is always in context; its index rows point into the derived '
        'docs and its spine points into the connections. L1 sources are never edited and get converted '
        'into L2 derived docs, which can be rebuilt any time. L3 connections are built across the derived '
        "docs and are the one layer that can't be rebuilt. L4 is your own work, written from all three "
        'and never cited as a source. manifest.json and SOURCES.md track the sources, and tools/ holds '
        'six maintenance scripts copied in at setup.'
    ),
    'answer': (
        'A question goes to the map, already in context, whose index row says which file to open, then '
        'the spine, also in context, which shows whether the question touches a thread across documents. '
        'Only for a thread does CONNECTIONS.md get opened; otherwise Claude goes straight to the file. '
        'Claude opens the file and checks the passage, and the answer cites document and section. If a '
        "row is too vague to pick a file, Claude fixes the doc's covers line, re-runs kb_index and keeps "
        "going. If the file doesn't cover it, Claude says so plainly, labels general knowledge, files the "
        'source as pending and offers to capture it.'
    ),
    'stale': (
        "manifest.py diff with --mark-stale sees a captured source's version token moved and adds it to "
        'the stale queue in manifest.json, while it stays marked captured. Claude re-captures it, and '
        'manifest.py status with the new --version takes it off the queue and stamps it recaptured. '
        'Claude re-reads every connection, note and project fact citing it and fixes or deletes the '
        'ones that no longer hold, and manifest.py reviewed clears the stamp. If the re-read gets '
        'skipped, kb_audit flags connection-decay on each one that cites it, on every run, until it '
        'happens.'
    ),
    'feedback': (
        'You report how an answer or draft did. Claude logs the outcome in the verification log and '
        'traces every miss to a cause. A misread means fixing the derived doc. A source that was never '
        'captured gets captured, with gaps that cost something promoted first. Two things conflated '
        'becomes a contrasts connection, the most valuable kind. kb_audit flags an outcome logged with no '
        'cause.'
    ),
}

BW, BH = 106, 48  # standard box


def drop(f, cx, y, head, body, w=230):
    """A grey branch box under a step: what happens instead when the step's question comes up."""
    f.rect(cx - w / 2, y, w, 40 + 18 * len(body), 'b b-drop')
    f.text(cx - w / 2 + 16, y + 24, head, 'dh')
    f.lines(cx - w / 2 + 16, y + 46, body, 'dl', lh=18)


# ------------------------------------------------------------------ 1. one update, as swimlanes
def journey():
    W, LH, TOP, FOOT = 1320, 108, 48, 22
    f = Fig(W, TOP + 4 * LH + FOOT, 'j', ALT['journey'])
    lanes = ['you', 'skill', 'tool', 'kb']
    names = {'you': 'You', 'skill': 'Claude', 'tool': 'Scripts', 'kb': 'Your KB'}
    cy = {}
    for i, k in enumerate(lanes):
        y0 = TOP + LH * i
        f.rect(0, y0, W, LH + (FOOT if k == 'kb' else 0), f'lane lane-{k}', rx=0)
        cy[k] = y0 + LH / 2
        f.text(28, cy[k], names[k], 'll', 'middle', f' transform="rotate(-90 28 {cy[k]})"')
        if i:
            f.a(f'<line class="lanesep" x1="0" y1="{y0}" x2="{W}" y2="{y0}"/>')

    def x(c):
        return 100 + (c - 2) * 124 + (20 if c >= 8 else 0)

    for c, n in {2: '1 list', 3: '2 diff', 4: '3-4 fetch', 8: '6 index', 9: '7 connect', 10: '8 audit'}.items():
        f.text(x(c), 30, n, 'num', 'middle')
    f.text(x(6), 30, '5 file + convert', 'num', 'middle')
    f.path(f'M{x(5) - 40},42 V38 H{x(7) + 40} V42', 'e brk', arrow=False)
    top = {k: v - BH / 2 for k, v in cy.items()}
    bot = {k: v + BH / 2 for k, v in cy.items()}
    L, R = (lambda c: x(c) - BW / 2), (lambda c: x(c) + BW / 2)
    xi = x(8) + 30  # kb_index sits right of centre so Claude's own line to CLAUDE.md can pass it

    f.box(x(2), cy['you'], BW, BH, 'b b-you', 'Ask', '"run an update"')
    f.box(x(2), cy['skill'], BW, BH, 'b b-skill', 'Enumerate', 'every id + version')
    f.box(x(2), cy['tool'], BW, BH, 'b b-tool b-opt', 'kb_scan', "if it's on disk")
    f.box(x(3), cy['tool'], BW, BH, 'b b-tool', 'manifest.py', 'diff + import')
    f.box(x(3), cy['kb'], BW, BH, 'b b-kb', 'manifest.json', 'new ones: pending')
    f.box(x(4), cy['skill'], BW, BH, 'b b-skill', 'Fetch + extract', 'the real document')
    f.box(x(5), cy['skill'], BW, BH, 'b b-skill', 'File original', 'byte for byte')
    f.box(x(5), cy['kb'], BW, BH, 'b b-kb', 'sources/', '+ SOURCES.md')
    f.box(x(6), cy['skill'], BW, BH, 'b b-skill', 'Convert', 'clean Markdown')
    f.box(x(6), cy['kb'], BW, BH, 'b b-kb', 'Derived doc', 'from the template')
    f.box(x(7), cy['tool'], BW, BH, 'b b-tool', 'manifest.py', 'captured + version')
    f.box(x(7), cy['kb'], BW, BH, 'b b-kb', 'manifest.json', 'now captured')
    f.box(x(8), cy['skill'], BW, BH, 'b b-skill', 'Covers + gaps', 'covers: in each doc')
    f.box(xi, cy['tool'], 96, BH, 'b b-tool', 'kb_index', 'from covers: lines')
    f.box(x(8), cy['kb'], BW, BH, 'b b-kb', 'CLAUDE.md', 'index, known gaps')
    f.box(x(9), cy['skill'], BW, BH, 'b b-skill', 'Connect', 'new vs captured')
    f.box(x(9), cy['kb'], BW, BH, 'b b-kb', 'connections/', 'file + index row')
    f.box(x(10), cy['tool'], BW, BH, 'b b-tool b-gate', 'kb_audit', 'whole checklist')
    f.box(x(10), cy['skill'], BW, BH, 'b b-skill b-opt', 'Fix findings', 'same pass')
    f.box(x(11), cy['skill'], BW, BH, 'b b-skill', 'Commit + report', 'new, done, blocked')
    f.box(x(11), cy['you'], BW, BH, 'b b-you', 'Read it', "what's left")

    f.path(f'M{x(2)},{bot["you"]} V{top["skill"]}')
    f.path(f'M{x(2)},{top["tool"]} V{bot["skill"]}', 'e dash')
    f.label(x(2) + 8, cy['skill'] + 52, 'list', 'start')
    f.path(f'M{R(2)},{cy["skill"]} H{x(3)} V{top["tool"]}')
    f.label((R(2) + x(3)) / 2 - 4, cy['skill'] - 8, 'JSON')
    f.path(f'M{x(3)},{bot["tool"]} V{top["kb"]}')
    f.label(x(3) + 8, cy['tool'] + 56, 'import', 'start')
    f.path(f'M{R(3)},{cy["tool"]} H{x(4)} V{bot["skill"]}')
    f.label(x(4) + 8, cy['tool'] - 10, 'work list', 'start')
    f.path(f'M{R(4)},{cy["skill"]} H{L(5)}')
    f.path(f'M{x(5)},{bot["skill"]} V{top["kb"]}')
    f.label(x(5) + 8, cy['tool'] + 4, 'saves', 'start')
    f.path(f'M{R(5)},{cy["skill"]} H{L(6)}')
    f.path(f'M{x(6)},{bot["skill"]} V{top["kb"]}')
    f.label(x(6) + 8, cy['tool'] + 56, 'writes', 'start')
    f.path(f'M{x(6) + 26},{bot["skill"]} V{cy["tool"]} H{L(7)}')
    f.label(x(6) + 32, cy['tool'] - 10, 'runs', 'start')
    f.path(f'M{x(7)},{bot["tool"]} V{top["kb"]}')
    f.path(f'M{R(6)},{cy["skill"]} H{L(8)}')
    f.path(f'M{xi},{bot["skill"]} V{top["tool"]}')
    f.label(xi + 8, cy['skill'] + 52, 'runs', 'start')
    f.path(f'M{xi},{bot["tool"]} V{top["kb"]}')
    f.label(xi + 8, cy['tool'] + 56, 'index rows', 'start')
    f.path(f'M{x(8) - 48},{bot["skill"]} V{top["kb"]}')
    f.label(x(8) - 42, cy['tool'] + 44, 'gaps', 'start')
    f.path(f'M{R(8)},{cy["skill"]} H{L(9)}')
    f.path(f'M{x(9)},{bot["skill"]} V{top["kb"]}')
    f.path(f'M{x(8) + 20},{bot["kb"]} V{cy["kb"] + 38} H{x(9) - 20} V{bot["kb"]}', 'e dash')
    f.label((x(8) + x(9)) / 2, cy['kb'] + 56, 'spine points here, if it recurs')
    f.path(f'M{x(9) + 30},{bot["skill"]} V{cy["tool"]} H{L(10)}')
    f.path(f'M{x(10) - 12},{top["tool"]} V{bot["skill"]}', 'e dash')
    f.path(f'M{x(10) + 12},{bot["skill"]} V{top["tool"]}', 'e dash')
    f.label(x(10) - 18, cy['skill'] + 50, 'findings', 'end')
    f.label(x(10) + 18, cy['skill'] + 50, 're-run', 'start')
    f.path(f'M{R(10)},{cy["tool"]} H{x(11)} V{bot["skill"]}')
    f.label(x(11) + 8, cy['skill'] + 52, 'clean', 'start')
    f.path(f'M{x(11)},{top["skill"]} V{bot["you"]}')
    return f.svg()


# ------------------------------------------------------------------ 2. the four layers
def layers():
    W, H = 1100, 400
    f = Fig(W, H, 'l', ALT['layers'])
    f.rect(40, 20, W - 80, 64, 'b b-kb')
    f.text(W / 2, 46, 'CLAUDE.md, the map', 'bt', 'middle')
    f.text(W / 2, 64, 'always in context: rules, folder map, index rows, connections spine, project facts, '
           'known gaps, verification log', 'bs', 'middle')
    cols = [
        ('L1  sources/', 'never edited', ['originals, byte for byte', 'PDFs, exports, snapshots'], 'kb'),
        ('L2  papers/, units/ ...', 'regenerable', ['clean Markdown made from', 'each source, rebuilt any', 'time from L1'], 'kb'),
        ('L3  connections/', "can't be rebuilt", ['how docs relate, across', 'the corpus. Kept in its', 'own folder, out of L2'], 'kb'),
        ('L4  my-work/', 'yours', ['drafts, memos, papers', 'written from L1 to L3.', 'Never cited as a source'], 'you'),
    ]
    bw, bh, gap, y0 = 200, 128, 76, 156
    xs = [40 + i * (bw + gap) for i in range(4)]
    for (title, rule, body, kind), x0 in zip(cols, xs):
        f.rect(x0, y0, bw, bh, f'b b-{kind}')
        f.text(x0 + 16, y0 + 26, title, 'bt')
        f.text(x0 + 16, y0 + 44, rule.upper(), 'tag')
        f.lines(x0 + 16, y0 + 70, body, 'bs', lh=16)
    for i, lab in enumerate(['convert', 'connect']):
        x1, x2 = xs[i] + bw, xs[i + 1]
        f.path(f'M{x1},{y0 + bh / 2} H{x2}')
        f.label((x1 + x2) / 2, y0 + bh / 2 - 10, lab)
    jy = y0 + bh + 34
    for x0 in (xs[0] + bw - 30, xs[1] + bw / 2, xs[2] + bw / 2):
        f.path(f'M{x0},{y0 + bh} V{jy}', 'e', arrow=False)
    f.path(f'M{xs[0] + bw - 30},{jy} H{xs[3] + bw / 2} V{y0 + bh}')
    f.label(xs[2] + bw + 12, jy - 8, 'write from all three', 'start')
    for i, lab in ((1, 'index rows point here'), (2, 'spine points here')):
        cx = xs[i] + bw / 2
        f.path(f'M{cx},84 V{y0}')
        f.label(cx + 8, 124, lab, 'start')
    sy = y0 + bh + 44
    c1, c2 = xs[0] + 40, xs[0] + 160
    f.path(f'M{xs[0] + bw / 2},{y0 + bh} V{sy}', 'e', arrow=False)
    f.label(xs[0] + bw / 2 + 8, y0 + bh + 20, 'tracked in', 'start')
    f.path(f'M{c1},{sy} H{c2}', 'e', arrow=False)
    for cx, (t, s) in ((c1, ('manifest.json', 'what is captured')), (c2, ('SOURCES.md', 'where to re-fetch'))):
        f.path(f'M{cx},{sy} V{sy + 14}')
        f.box(cx, sy + 38, 112, 44, 'b b-kb', t, s)
    f.box(xs[2] + bw + gap / 2, sy + 38, 320, 44, 'b b-tool', 'tools/',
          'six maintenance scripts, copied in at setup')
    return f.svg()


# ------------------------------------------------------------------ 3. answering a question
def answer():
    W, H = 1180, 300
    f = Fig(W, H, 'a', ALT['answer'])
    y, w = 86, 160
    xs = [95, 290, 485, 680, 875, 1075]
    steps = [
        ('b b-you', 'Question', 'in plain English'),
        ('b b-kb', 'The map', 'in context: which file'),
        ('b b-kb', 'The spine', 'in context: a thread?'),
        ('b b-kb b-opt', 'CONNECTIONS.md', 'opened for a thread'),
        ('b b-skill', 'Open the file', 'check the passage'),
        ('b b-skill', 'Answer', 'cites doc + section'),
    ]
    for cx, (cls, t, s) in zip(xs, steps):
        f.box(cx, y, w, 56, cls, t, s)
    for i, (a, b) in enumerate(zip(xs, xs[1:])):
        f.path(f'M{a + w / 2},{y} H{b - w / 2}', 'e dash' if i in (2, 3) else 'e')
    f.path(f'M{xs[2]},{y - 28} V{y - 58} H{xs[4]} V{y - 28}')
    f.label(xs[3], y - 66, 'no thread: straight to the file')
    by = y + 84
    f.path(f'M{xs[1]},{y + 28} V{by}')
    f.label(xs[1] + 8, y + 60, 'row too vague', 'start')
    drop(f, xs[1], by, 'Fix the row', ['edit its covers: line, then', 'kb_index --apply, keep going'], w=220)
    f.path(f'M{xs[1] + 110},{by + 38} H{xs[2]} V{y + 28}')
    f.path(f'M{xs[4]},{y + 28} V{by}')
    f.label(xs[4] + 8, y + 60, 'not covered', 'start')
    drop(f, xs[4], by, 'Say so plainly', ['label general knowledge,', 'file the source as pending,',
                                          'offer to capture it'], w=220)
    return f.svg()


# ------------------------------------------------------------------ 4. a source changes
def stale():
    W, H = 1230, 250
    f = Fig(W, H, 's', ALT['stale'])
    y, w = 56, 160
    xs = [90 + 210 * i for i in range(6)]
    steps = [
        ('b b-tool', 'manifest.py diff', '--mark-stale'),
        ('b b-kb', 'Stale queue', 'in manifest.json'),
        ('b b-skill', 'Re-capture', 'fetch + convert again'),
        ('b b-tool', 'manifest.py status', 'captured, new --version'),
        ('b b-skill', 'Re-read claims', 'fix or delete if wrong'),
        ('b b-tool', 'manifest.py reviewed', 'clears the stamp'),
    ]
    for cx, (cls, t, s) in zip(xs, steps):
        f.box(cx, y, w, 56, cls, t, s)
    for a, b in zip(xs, xs[1:]):
        f.path(f'M{a + w / 2},{y} H{b - w / 2}')
    ay = y + 150
    f.box(xs[4], ay, w, 56, 'b b-tool b-gate b-opt', 'kb_audit', 'connection-decay')
    f.path(f'M{xs[3]},{y + 28} V{ay} H{xs[4] - w / 2}', 'e dash')
    f.label(xs[3] + 8, y + 96, 'if the re-read', 'start')
    f.label(xs[3] + 8, y + 110, 'gets skipped', 'start')
    f.path(f'M{xs[4]},{ay - 28} V{y + 28}', 'e dash')
    f.label(xs[4] + 8, y + 90, 'flags each citing', 'start')
    f.label(xs[4] + 8, y + 104, 'doc or fact, every run', 'start')
    return f.svg()


# ------------------------------------------------------------------ 5. learning from a checked answer
def feedback():
    W, H = 1000, 300
    f = Fig(W, H, 'f', ALT['feedback'])
    yc, w = 145, 170
    xs = [95, 305, 515]
    f.box(xs[0], yc, w, 56, 'b b-you', 'You report back', 'a grade, a correction')
    f.box(xs[1], yc, w, 56, 'b b-skill', 'Log the outcome', 'verification log')
    f.box(xs[2], yc, w, 56, 'b b-skill', 'Trace each miss', 'to its cause')
    f.path(f'M{xs[0] + w / 2},{yc} H{xs[1] - w / 2}')
    f.path(f'M{xs[1] + w / 2},{yc} H{xs[2] - w / 2}')
    bx = 880
    for y, lab, t, s in ((55, 'misread', 'Fix the derived doc', 'from its source'),
                         (145, 'never captured', 'Capture it', 'costly gaps promoted'),
                         (235, 'two things conflated', 'Contrasts connection', 'the most valuable kind')):
        f.path(f'M{xs[2] + w / 2},{yc} H630 V{y} H{bx - w / 2}')
        f.label(642, y - 8, lab, 'start')
        f.box(bx, y, w, 56, 'b b-skill', t, s)
    f.box(xs[2], yc + 110, w, 48, 'b b-tool b-gate b-opt', 'kb_audit', 'log row with no cause')
    f.path(f'M{xs[2]},{yc + 86} V{yc + 28}', 'e dash')
    f.label(xs[2] + 8, yc + 60, 'flags', 'start')
    return f.svg()


STYLE = '''<style>
:root {
  --bg: #f4f5f9; --surface: #ffffff; --ink: #1b2131; --muted: #586176; --line: #d3d8e4;
  --you: #b88a00; --you-bg: #fff2bf;
  --tool: #0e7a6b; --tool-bg: #e2f3ef;
  --kb: #7444b0; --kb-bg: #f0e9fb;
  --skill: #3345b5; --skill-bg: #eef0fb;
}
:root[data-theme="dark"] {
  --bg: #0f121b; --surface: #171c29; --ink: #e5e8f1; --muted: #9aa3b8; --line: #2d3446;
  --you: #e6c34a; --you-bg: #352d10; --tool: #4fc3b0; --tool-bg: #0f2e2a;
  --kb: #b996f2; --kb-bg: #261d3a; --skill: #9aa8ff; --skill-bg: #1c2240;
  color-scheme: dark;
}
svg text { font-family: "Inter", -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; }
svg .lane { stroke: none; }
svg .lane-you { fill: var(--you-bg); opacity: .45; }
svg .lane-skill { fill: var(--skill-bg); opacity: .45; }
svg .lane-tool { fill: var(--tool-bg); opacity: .55; }
svg .lane-kb { fill: var(--kb-bg); opacity: .55; }
svg .lanesep { stroke: var(--line); stroke-width: 1; }
svg .ll { font-size: 13px; font-weight: 700; fill: var(--ink); letter-spacing: .02em; }
svg .num { font: 600 11px "JetBrains Mono", ui-monospace, Menlo, monospace; fill: var(--muted); }
svg .b { fill: var(--surface); stroke-width: 1.5; }
svg .b-you { fill: var(--you-bg); stroke: var(--you); }
svg .b-skill { stroke: var(--skill); }
svg .b-tool { fill: var(--tool-bg); stroke: var(--tool); }
svg .b-kb { fill: var(--kb-bg); stroke: var(--kb); }
svg .b-opt { stroke-dasharray: 5 4; }
svg .b-gate { stroke-width: 3; }
svg .brk { stroke: var(--muted); }
svg .b-drop { fill: var(--bg); stroke: var(--muted); stroke-width: 1.2; }
svg .bt { font-size: 12px; font-weight: 600; fill: var(--ink); }
svg .bs { font-size: 10.5px; fill: var(--muted); }
svg .tag { font: 600 10px "JetBrains Mono", ui-monospace, Menlo, monospace; fill: var(--muted); letter-spacing: .06em; }
svg .dh { font-size: 11px; font-weight: 600; fill: var(--muted); }
svg .dl { font-size: 11px; fill: var(--muted); }
svg .e { fill: none; stroke: var(--ink); stroke-width: 1.3; }
svg .dash { stroke-dasharray: 5 4; }
svg .ah { fill: var(--ink); }
svg .el { font-size: 10.5px; font-weight: 500; fill: var(--muted); }
</style>'''

FIGS = [('journey', journey), ('layers', layers), ('answer', answer), ('stale', stale), ('feedback', feedback)]

