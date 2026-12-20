import sys
from xml.sax.saxutils import escape as esc

OUT = sys.argv[1]


class Fig:
    def __init__(self, w, h, mid, label):
        self.w, self.h, self.mid, self.aria, self.p = w, h, mid, label, []

    def a(self, s):
        self.p.append(s)

    def text(self, x, y, s, cls, anchor='start', extra=''):
        self.a(f'<text class="{cls}" x="{x}" y="{y}" text-anchor="{anchor}"{extra}>{esc(s)}</text>')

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
        body = '\n'.join(self.p)
        if getattr(self, 'dy', 0):
            body = f'<g transform="translate(0,{-self.dy})">\n{body}\n</g>'
        return (f'<svg viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{esc(self.aria)}">{defs}\n'
                + body + '\n</svg>')


# ------------------------------------------------------------------ 1. swimlanes
def journey():
    W, H = 1210, 484
    f = Fig(W, H, 'j', 'One ghostwritten piece moving between four lanes: you, the skill, isolated checks, '
            'and your private profile. You only appear when you ask, answer questions, get the draft, and paste back '
            'what you sent; the skill learns from that and the next draft starts from it.')
    LH = 108
    lanes = [(k, n, 40 + LH * i, 40 + LH * (i + 1)) for i, (k, n) in
             enumerate([('you', 'You'), ('skill', 'The skill'), ('iso', 'Checks'), ('prof', 'Profile')])]
    mid = {}
    for key, name, y0, y1 in lanes:
        f.rect(0, y0, W, y1 - y0, f'lane lane-{key}', rx=0)
        ly = (y0 + y1) / 2
        f.text(28, ly, name, 'll', 'middle', f' transform="rotate(-90 28 {ly})"')
        mid[key] = ly
    for y in (40 + LH, 40 + LH * 2, 40 + LH * 3):
        f.a(f'<line class="lanesep" x1="0" y1="{y}" x2="{W}" y2="{y}"/>')

    BW, BH, X0, DX = 90, 48, 110, 104
    cx = [X0 + i * DX for i in range(11)]
    for i, x in enumerate(cx):
        f.text(x, 26, str(i + 1), 'num', 'middle')

    def B(i, lane, title, sub, cls=None):
        f.box(cx[i], mid[lane], BW, BH, cls or f'b b-{lane}', title, sub)

    top = {k: mid[k] - BH / 2 for k in mid}
    bot = {k: mid[k] + BH / 2 for k in mid}
    L = lambda i: cx[i] - BW / 2
    R = lambda i: cx[i] + BW / 2

    B(0, 'you', 'Ask', 'landlord email')
    B(1, 'skill', 'Pick preset', 'and samples')
    B(1, 'prof', 'Voice notes', '1-2 samples')
    B(2, 'skill', 'Find gaps', 'what is missing')
    B(2, 'you', 'Answer', 'a few questions')
    B(3, 'skill', 'Draft', 'and char check')
    B(4, 'iso', 'Audit', 'only if sources', 'b b-iso b-opt')
    B(5, 'iso', 'Blind judge', '3 unlabeled')
    B(6, 'skill', 'Filter fixes', 'keep it you')
    B(7, 'skill', 'Save', 'best version')
    B(7, 'prof', 'drafts/', 'every version')
    B(8, 'you', 'Get draft', 'ready to send')
    B(9, 'you', 'Paste back', 'what you sent')
    B(10, 'skill', 'Diff edits', 'typed notes')
    B(10, 'prof', 'Promote', 'after 2 pieces')

    f.path(f'M{cx[0]},{bot["you"]} V{mid["skill"]} H{L(1) - 1}')
    f.path(f'M{cx[1]},{top["prof"]} V{bot["skill"] + 1}')
    f.label(cx[1] + 8, (top['prof'] + bot['skill']) / 2 + 4, 'reads', 'start')
    f.path(f'M{R(1)},{mid["skill"]} H{L(2) - 1}')
    f.path(f'M{cx[2] - 10},{top["skill"]} V{bot["you"] + 1}')
    f.path(f'M{cx[2] + 10},{bot["you"]} V{top["skill"] - 1}')
    f.path(f'M{R(2)},{mid["skill"]} H{L(3) - 1}')
    f.path(f'M{R(3)},{mid["skill"]} H{cx[4]} V{top["iso"] - 1}', 'e dash')
    f.path(f'M{R(4)},{mid["iso"]} H{L(5) - 1}')
    f.path(f'M{cx[5]},{top["iso"]} V{mid["skill"] - 10} H{L(6) - 1}')
    f.label(cx[5] - 6, top['iso'] - 24, 'scores,', 'end')
    f.label(cx[5] - 6, top['iso'] - 11, 'phrases', 'end')
    f.path(f'M{cx[6]},{bot["skill"]} V{mid["iso"]} H{R(5) + 1}', 'e dash')
    f.label(cx[6] + 6, mid['iso'] + 18, 're-judge if', 'start')
    f.label(cx[6] + 6, mid['iso'] + 31, 'budget left', 'start')
    f.path(f'M{R(6)},{mid["skill"]} H{L(7) - 1}')
    f.path(f'M{cx[7]},{bot["skill"]} V{top["prof"] - 1}')
    f.label(cx[7] + 8, (bot['skill'] + top['prof']) / 2 + 4, 'saves', 'start')
    f.path(f'M{R(7)},{mid["skill"]} H{cx[8]} V{bot["you"] + 1}')
    f.path(f'M{R(8)},{mid["you"]} H{L(9) - 1}')
    f.path(f'M{R(9)},{mid["you"]} H{cx[10]} V{top["skill"] - 1}')
    f.path(f'M{cx[10]},{bot["skill"]} V{top["prof"] - 1}')
    f.label(cx[10] + 8, (bot['skill'] + top['prof']) / 2 + 4, 'notes', 'start')
    yl = bot['prof'] + 10
    f.path(f'M{cx[10]},{bot["prof"]} V{yl} H{cx[1]} V{bot["prof"] + 1}', 'e dash')
    f.label((cx[1] + cx[10]) / 2, yl + 13, 'your next draft starts from what it learned')
    return f.svg()


# ------------------------------------------------------------------ 2. blind test
def blind():
    W, H = 920, 300
    f = Fig(W, H, 'b', 'The judge sees three unlabeled pieces: your draft, a real sample of your writing, and an '
            'AI-written piece. It scores each for how likely AI wrote it. Example: draft 34, real sample 28, AI-written piece 81. '
            'The draft passes because it is within 15 of your real writing, and the judge counts because the AI piece '
            'scored at least 20 above your real writing.')
    cards = [('your draft', 40), ('a real sample', 120), ('an AI piece', 200)]
    for i, (truth, y) in enumerate(cards):
        f.rect(24, y - 30, 176, 60, 'b b-paper', rx=6)
        f.text(52, y + 9, '?', 'qmark', 'middle')
        f.text(76, y - 2, f'Piece {"ABC"[i]}', 'bt')
        f.text(76, y + 14, f'really: {truth}', 'bs')
    f.text(24, 268, 'shuffled, no labels, no hint', 'el', 'start')
    f.text(24, 282, 'about what is being tested', 'el', 'start')
    for y in (40, 120, 200):
        f.path(f'M200,{y} C228,{y} 228,120 256,120', 'e', arrow=(y == 120))
    f.box(328, 120, 140, 64, 'b b-iso', 'Judge', 'never seen your profile')
    f.path('M398,120 H455')
    x0, x1 = 550, 880
    sc = lambda v: x0 + (x1 - x0) * v / 100
    f.text(x0, 22, 'chance AI wrote it (example scores)', 'el', 'start')
    for v in (0, 50, 100):
        f.a(f'<line class="grid" x1="{sc(v)}" y1="30" x2="{sc(v)}" y2="232"/>')
        f.text(sc(v), 248, str(v), 'el', 'middle')
    bars = [('Your draft', 34, 70, 'bar bar-draft'), ('Real sample', 28, 130, 'bar bar-real'),
            ('AI piece', 81, 190, 'bar bar-ai')]
    for name, v, y, cls in bars:
        f.text(x0 - 10, y + 5, name, 'bt', 'end')
        f.rect(x0, y - 13, sc(v) - x0, 26, cls, rx=4)
        f.text(sc(v) + 8, y + 5, str(v), 'val', 'start')
    f.path(f'M{sc(34) + 34},70 H{sc(34) + 44} V130 H{sc(28) + 34}', 'e brk', arrow=False)
    f.text(sc(34) + 52, 96, 'gap 6: passes', 'em', 'start')
    f.text(sc(34) + 52, 110, '(15 or less)', 'el', 'start')
    f.path(f'M{sc(81) + 34},190 H{sc(81) + 44} V138', 'e brk', arrow=False)
    f.text(sc(81) + 2, 160, '53 apart: this', 'el', 'end')
    f.text(sc(81) + 2, 174, 'judge counts (20+)', 'el', 'end')
    return f.svg()


# ------------------------------------------------------------------ 3. fix filter
def filt():
    W, H = 1000, 210
    f = Fig(W, H, 'f', 'Fixes pass through two filters before anything changes: the refusal list drops fixes that '
            'invent facts or things you did, cut citations, or make you hedgier or fancier; the style guard drops fixes '
            'that add a filler, hedge or punctuation mark you never use or a phrase you banned, or flip your contractions. What survives is applied '
            'and re-judged if budget is left.')
    y = 70
    f.box(90, y, 150, 60, 'b b-iso', 'Judge flags', 'up to 3 phrases')
    f.path('M165,70 H204')
    f.box(280, y, 150, 60, 'b b-skill', 'Skill rewrites', 'one fix per phrase')
    f.path('M355,70 H394')
    f.box(470, y, 150, 60, 'b b-gate', 'Refusal list', 'is it honest?')
    f.path('M545,70 H584')
    f.box(660, y, 150, 60, 'b b-gate', 'Style guard', 'is it still you?')
    f.path('M735,70 H789')
    f.box(880, y, 180, 60, 'b b-skill', 'Apply survivors', 're-judge if budget left')
    for x, lines in ((470, ['invents a fact or deed', 'cuts a citation', 'hedgier or fancier']),
                     (660, ['adds a filler you never use', 'adds a phrase you banned', 'flips your contractions'])):
        f.path(f'M{x},100 V131')
        f.rect(x - 85, 132, 170, 82, 'b b-drop', rx=6)
        f.text(x - 72, 152, 'dropped if it', 'el', 'start')
        for k, ln in enumerate(lines):
            f.text(x - 72, 170 + k * 15, ln, 'bs', 'start')
    f.dy = 22
    return f.svg()


# ------------------------------------------------------------------ 4. learning loop
def learn():
    W, H = 1000, 276
    f = Fig(W, H, 'l', 'Learning loop: the draft it showed you is compared with your final version. Each change, '
            'from a word swap to a cut opener, becomes a typed note. A note waits until it shows up in two separate '
            'pieces to different people, then joins your voice notes with a git commit, and the next draft starts '
            'from it.')
    y = 74
    nodes = [(80, 'Draft shown', 'saved copy', 'b b-skill'), (250, 'Your final', 'pasted or edited', 'b b-you'),
             (420, 'Word diff', 'vs. the shown draft', 'b b-skill'), (590, 'Typed note', 'one per change', 'b b-skill'),
             (760, 'Pending', '2 pieces, 2 people', 'b b-prof'), (920, 'Voice notes', 'plus a git commit', 'b b-prof')]
    for x, t, s, c in nodes:
        f.box(x, y, 136 if x != 920 else 130, 58, c, t, s)
    for (xa, *_), (xb, *_) in zip(nodes, nodes[1:]):
        wa = 136 if xa != 920 else 130
        wb = 136 if xb != 920 else 130
        f.path(f'M{xa + wa / 2},{y} H{xb - wb / 2 - 1}')
    f.path(f'M920,{y + 29} V158 H80 V{y + 30}', 'e dash')
    f.label(500, 174, 'the next draft starts from your voice notes')
    f.text(590, 124, 'swap: utilize -> use', 'chip', 'middle')
    f.text(590, 139, 'cut: the opener', 'chip', 'middle')
    f.rect(24, 196, 952, 86, 'b b-drop', rx=8)
    f.text(44, 220, 'Never learned from', 'bt', 'start')
    items = ['"make it shorter" and other requests', 'a plain "thanks" or no reply',
             'a draft you took unchanged', 'changed facts, names or numbers', 'fast-path text like commit messages',
             'other people\'s text in a thread']
    for k, it in enumerate(items):
        col, row = k % 3, k // 3
        f.text(44 + col * 310, 244 + row * 20, it, 'bs', 'start')
    f.dy = 24
    return f.svg()


# ------------------------------------------------------------------ 5. presets as cells
def cells():
    W, H = 1000, 348
    f = Fig(W, H, 'c', 'Your writing sorted by kind (email, message, essay) and formality (casual, neutral, formal). '
            'Each preset owns some of those cells: work email owns neutral and formal email, texts owns casual and '
            'neutral messages, essays owns neutral and formal essays. An email to your roommate lands in the empty '
            'casual email cell, so its layout and sign-off come from the work email preset and its tone and word '
            'choice from all your casual writing.')
    gx, cw, gy, rh = 150, 140, 64, 62
    regs = ['casual', 'neutral', 'formal']
    kinds = ['email', 'message', 'essay']
    counts = {('email', 'casual'): 0, ('email', 'neutral'): 9, ('email', 'formal'): 5,
              ('message', 'casual'): 12, ('message', 'neutral'): 3, ('message', 'formal'): 0,
              ('essay', 'casual'): 0, ('essay', 'neutral'): 2, ('essay', 'formal'): 4}
    f.rect(gx + cw / 2 - 34, gy - 32, 68, 24, 'pool', rx=12)
    owned = {(0, 1), (0, 2), (1, 0), (1, 1), (2, 1), (2, 2)}
    for i in range(3):
        for j in range(3):
            if (i, j) not in owned:
                f.rect(gx + cw * j + 4, gy + rh * i + 4, cw - 8, rh - 8, 'cell cell-pool' if j == 0 else 'cell', rx=8)
    for j, r in enumerate(regs):
        f.text(gx + cw * j + cw / 2, gy - 16, r, 'bt', 'middle')
    yb = gy + rh * 3 + 6
    f.path(f'M{gx + 10},{yb} V{yb + 8} H{gx + cw - 10} V{yb}', 'e brk2', arrow=False)
    presets = [('Work email', 0, 1, 2), ('Texts', 1, 0, 1), ('Essays', 2, 1, 2)]
    for name, row, c0, c1 in presets:
        x0, x1 = gx + cw * c0 + 4, gx + cw * (c1 + 1) - 4
        y0 = gy + rh * row + 4
        f.rect(x0, y0, x1 - x0, rh - 8, 'preset', rx=8)
        f.text(x0 + 10, y0 + 16, name, 'pname', 'start')
    f.rect(gx + 4, gy + 4, cw - 8, rh - 8, 'b b-target', rx=8)
    for i, k in enumerate(kinds):
        f.text(gx - 16, gy + rh * i + rh / 2 + 4, k, 'bt', 'end')
        for j, r in enumerate(regs):
            n = counts[(k, r)]
            x, y = gx + cw * j + cw / 2, gy + rh * i + rh / 2
            f.text(x, y + 8, f'{n} pieces' if n else 'none', 'bs' if n else 'el', 'middle')
    f.rect(gx + cw / 2 - 78, gy + rh * 3 + 18, 156, 24, 'pool', rx=12)
    f.text(gx + cw / 2, gy + rh * 3 + 34, 'all your casual writing', 'em2', 'middle')
    f.box(820, 70, 230, 56, 'b b-you', 'Email to your roommate', 'kind: email, tone: casual')
    f.path('M820,98 V215')
    f.label(828, 160, 'no casual emails', 'start')
    f.label(828, 174, 'of yours yet', 'start')
    f.box(820, 244, 230, 56, 'b b-skill', 'Email layout, casual voice', 'sign-off from emails, tone from texts')
    ex = gx + cw * 3 - 4
    f.path(f'M{ex},{gy + rh / 2} H{660} V232 H{704}')
    f.label(668, 150, 'layout,', 'start')
    f.label(668, 164, 'sign-off', 'start')
    f.path(f'M{gx + cw / 2},{gy + rh * 3 + 14} V{gy + rh * 3 + 18}', 'e brk2', arrow=False)
    f.path(f'M{gx + cw / 2},{gy + rh * 3 + 42} V{312} H{820} V{273}')
    f.label((150 + 140 / 2 + 820) / 2, 328, 'tone, word choice, which habits count as yours')
    return f.svg()


PATHS = [
    ('Example', 'a quick Slack reply or a commit message', '"tighten my cover letter"', '"write my landlord about the heat"'),
    ('Reads your profile', 'base voice and your sign-offs', 'yes', 'yes'),
    ('Asks you questions', 'missing facts only', 'only what would change it', 'only what would change it'),
    ('Pulls your samples', 'no', 'yes', 'yes'),
    ('Voice rewrite pass', 'no', 'no', 'yes'),
    ('Source audit', 'no', 'only sentences it rewrote', 'only with sources you gave'),
    ('Blind judge calls', '0', '0 for light edits, else up to 3', 'up to 3; up to 5 at 300+ words'),
    ('Touches your own words', 'n/a', 'only what you asked', 'n/a'),
    ('Saves a draft and learns', 'no', 'yes', 'yes'),
    ('Where the result goes', 'the reply, in a block ready to copy', 'a saved copy, or the file itself if you named one (with the usual diff)', 'a saved copy you can send from'),
]

SETUP = [
    ('Point at a folder', 'and say where it came from', False),
    ('Scan', 'hidden instructions flagged', False),
    ('Tag', 'kind of writing, tone, audience, lines you didn\'t write', False),
    ('Stop 1, if needed: check', 'a grouped summary: who, what kind, how formal, what was cut', True),
    ('Stop 2: confirm', 'presets, your name and sign-offs, character rules', True),
    ('Test the judge', 'proves it starts with nothing', False),
    ('AI comparisons', 'one AI piece per preset', False),
    ('Voice notes', 'only where you differ from AI', False),
    ('Style ranges', 'sentence length, punctuation', False),
    ('Gaps', 'what it still needs from you', False),
]

RULES = [
    ('It writes how you write, never what you did.', 'Facts come from you. Anything missing gets asked for, or marked [like this] if you say to just write it.'),
    ('It never makes up something you did.', 'Filler is fine. "I spent a week on this" is not.'),
    ('Your edited version is final.', 'It changes your text only as far as you ask, and your small slips stay.'),
    ('It won\'t trade quality for a better score.', 'No hedging, no extra deference, no fancier lines, and it never cuts a citation to pass the judge.'),
    ('Only your own writing teaches it.', 'Samples teach style, never facts, and nothing it drafted ever becomes a sample, however much you edited it.'),
    ('What you tell it beats what it guessed.', 'A rule you state outranks anything it learned or measured, and you can ask what it knows or make it forget.'),
    ('Your project\'s rules come first.', 'Rubrics, citation styles and style guides come from what you say, the project\'s CLAUDE.md, or files you name.'),
    ('It tells you when it is guessing.', 'Thin coverage gets said plainly instead of papered over.'),
]


def page():
    path_rows = '\n'.join(
        f'<tr><th scope="row">{esc(a)}</th><td>{esc(b)}</td><td>{esc(c)}</td><td>{esc(d)}</td></tr>'
        for a, b, c, d in PATHS[1:])
    ex = PATHS[0]
    setup = '\n'.join(
        f'<li class="{"stop" if s else ""}"><b>{esc(t)}</b><span>{esc(d)}</span></li>' for t, d, s in SETUP)
    rules = '\n'.join(f'<li><b>{esc(a)}</b> <span>{esc(b)}</span></li>' for a, b in RULES)
    return f'''<title>gooder-writing Pipeline</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Instrument+Serif&family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap">
<style>
/* Layout: a reading column for prose, wider bands for the diagrams, which scroll sideways on phones. */
:root {{
  --bg: #f4f5f9; --surface: #ffffff; --ink: #1b2131; --muted: #586176; --line: #d3d8e4;
  --accent: #3345b5;
  --you: #b88a00; --you-bg: #fff2bf;
  --iso: #0e7a6b; --iso-bg: #e2f3ef;
  --prof: #7444b0; --prof-bg: #f0e9fb;
  --skill: #3345b5; --skill-bg: #eef0fb;
  --drop: #9a3b3b;
  --display: "Instrument Serif", Georgia, "Times New Roman", serif;
  --sans: "Inter", -apple-system, "Segoe UI", Helvetica, Arial, sans-serif;
  --mono: "JetBrains Mono", ui-monospace, Menlo, Consolas, monospace;
}}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
    --bg: #0f121b; --surface: #171c29; --ink: #e5e8f1; --muted: #9aa3b8; --line: #2d3446;
    --accent: #9aa8ff; --you: #e6c34a; --you-bg: #352d10; --iso: #4fc3b0; --iso-bg: #0f2e2a;
    --prof: #b996f2; --prof-bg: #261d3a; --skill: #9aa8ff; --skill-bg: #1c2240; --drop: #e08a8a;
    color-scheme: dark;
  }}
}}
:root[data-theme="dark"] {{
  --bg: #0f121b; --surface: #171c29; --ink: #e5e8f1; --muted: #9aa3b8; --line: #2d3446;
  --accent: #9aa8ff; --you: #e6c34a; --you-bg: #352d10; --iso: #4fc3b0; --iso-bg: #0f2e2a;
  --prof: #b996f2; --prof-bg: #261d3a; --skill: #9aa8ff; --skill-bg: #1c2240; --drop: #e08a8a;
  color-scheme: dark;
}}
body {{
  background: var(--bg); color: var(--ink); font-family: var(--sans); font-size: 16px; line-height: 1.6;
  padding-left: max(16px, env(safe-area-inset-left, 0px));
  padding-right: max(16px, env(safe-area-inset-right, 0px));
}}
main {{ max-width: 1180px; margin: 0 auto; padding-block: 48px 72px; display: flex; flex-direction: column; gap: 64px; }}
.prose {{ max-width: 68ch; display: flex; flex-direction: column; gap: 12px; }}
header {{ display: flex; flex-direction: column; gap: 14px; }}
.kicker {{ font: 600 12px var(--mono); letter-spacing: .08em; text-transform: uppercase; color: var(--accent); }}
h1 {{ font: 400 clamp(38px, 6vw, 60px)/1.04 var(--display); margin: 0; text-wrap: balance; letter-spacing: -.01em; }}
h1 em {{ font-style: italic; background: linear-gradient(transparent 62%, var(--you-bg) 62%); padding: 0 .08em; }}
h2 {{ font: 400 32px/1.15 var(--display); margin: 0; text-wrap: balance; }}
p {{ margin: 0; }}
.lede {{ font-size: 18px; color: var(--muted); }}
section {{ display: flex; flex-direction: column; gap: 20px; min-width: 0; }}
code {{ font-family: var(--mono); font-size: .88em; }}
.facts {{ display: flex; flex-wrap: wrap; gap: 10px 28px; font-size: 14px; color: var(--muted); }}
.facts b {{ color: var(--ink); font-weight: 600; }}

figure {{ margin: 0; display: flex; flex-direction: column; gap: 12px; min-width: 0; }}
.frame {{ overflow-x: auto; background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 18px; }}
.frame svg {{ display: block; width: 100%; height: auto; min-width: 760px; }}
.frame.wide svg {{ min-width: 980px; }}
figcaption {{ font-size: 14px; color: var(--muted); max-width: 76ch; }}

svg text {{ font-family: var(--sans); }}
svg .lane {{ stroke: none; }}
svg .lane-you {{ fill: var(--you-bg); opacity: .45; }}
svg .lane-skill {{ fill: var(--skill-bg); opacity: .45; }}
svg .lane-iso {{ fill: var(--iso-bg); opacity: .55; }}
svg .lane-prof {{ fill: var(--prof-bg); opacity: .55; }}
svg .lanesep {{ stroke: var(--line); stroke-width: 1; }}
svg .ll {{ font-size: 13px; font-weight: 700; fill: var(--ink); letter-spacing: .02em; }}
svg .lld {{ font-size: 11px; fill: var(--muted); }}
svg .num {{ font: 600 11px var(--mono); fill: var(--muted); }}
svg .b {{ fill: var(--surface); stroke-width: 1.5; }}
svg .b-you {{ fill: var(--you-bg); stroke: var(--you); }}
svg .b-skill {{ stroke: var(--skill); }}
svg .b-iso {{ fill: var(--iso-bg); stroke: var(--iso); }}
svg .b-prof {{ fill: var(--prof-bg); stroke: var(--prof); }}
svg .b-opt {{ stroke-dasharray: 5 4; }}
svg .b-gate {{ stroke: var(--ink); stroke-width: 1.8; }}
svg .b-paper {{ stroke: var(--line); }}
svg .b-drop {{ fill: var(--bg); stroke: var(--line); }}
svg .bt {{ font-size: 12px; font-weight: 600; fill: var(--ink); }}
svg .bs {{ font-size: 10.5px; fill: var(--muted); }}
svg .e {{ fill: none; stroke: var(--ink); stroke-width: 1.3; }}
svg .dash {{ stroke-dasharray: 5 4; }}
svg .brk {{ stroke: var(--muted); }}
svg .ah {{ fill: var(--ink); }}
svg .el {{ font-size: 10.5px; font-weight: 500; fill: var(--muted); }}
svg .em {{ font-size: 11.5px; font-weight: 700; fill: var(--iso); }}
svg .qmark {{ font: 400 34px var(--display); fill: var(--muted); }}
svg .grid {{ stroke: var(--line); stroke-dasharray: 2 3; }}
svg .bar-draft {{ fill: var(--skill); }}
svg .bar-real {{ fill: var(--you); }}
svg .bar-ai {{ fill: var(--muted); opacity: .55; }}
svg .val {{ font: 600 12px var(--mono); fill: var(--ink); }}
svg .chip {{ font: 500 11px var(--mono); fill: var(--prof); }}
svg .pool {{ fill: var(--skill-bg); stroke: var(--skill); stroke-width: 1; }}
svg .brk2 {{ stroke: var(--skill); }}
svg .preset {{ fill: var(--prof-bg); stroke: var(--prof); stroke-width: 1.5; }}
svg .cell {{ fill: var(--surface); stroke: var(--line); stroke-width: 1; }}
svg .cell-pool {{ fill: var(--skill-bg); }}
svg .pname {{ font: 600 10.5px var(--mono); fill: var(--prof); }}
svg .b-target {{ fill: none; stroke: var(--you); stroke-width: 2; }}
svg .em2 {{ font-size: 11px; font-weight: 600; fill: var(--skill); }}

.term {{ background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 18px 20px; font: 500 14px/1.55 var(--mono); display: flex; flex-direction: column; gap: 12px; max-width: 43rem; box-sizing: border-box; overflow-x: auto; }}
.term .ex {{ align-self: flex-start; font: 600 11px var(--mono); letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }}
.term div {{ display: flex; flex-direction: column; gap: 2px; min-width: 0; }}
.term .me {{ color: var(--ink); }}
.term .me::before {{ content: "> "; color: var(--you); font-weight: 600; }}
.term .it {{ color: var(--muted); padding-left: 2ch; }}

.legend {{ display: flex; flex-wrap: wrap; gap: 8px 22px; font-size: 13px; color: var(--muted); margin-bottom: -8px; }}
.legend span {{ display: inline-flex; align-items: center; gap: 8px; }}
.legend i {{ width: 16px; height: 12px; border-radius: 3px; border: 1.5px solid; }}
.k-you {{ background: var(--you-bg); border-color: var(--you) !important; }}
.k-skill {{ background: var(--surface); border-color: var(--skill) !important; }}
.k-iso {{ background: var(--iso-bg); border-color: var(--iso) !important; }}
.k-prof {{ background: var(--prof-bg); border-color: var(--prof) !important; }}
.k-pool {{ background: var(--skill-bg); border-color: var(--skill) !important; border-radius: 6px !important; }}
.k-target {{ background: transparent; border-color: var(--you) !important; }}

.tablewrap {{ overflow-x: auto; border: 1px solid var(--line); border-radius: 12px; background: var(--surface); }}
table {{ border-collapse: collapse; width: 100%; min-width: 680px; font-size: 14.5px; }}
th, td {{ text-align: left; vertical-align: top; padding: 11px 14px; border-bottom: 1px solid var(--line); }}
tbody tr:last-child th, tbody tr:last-child td {{ border-bottom: 0; }}
thead th {{ font: 400 22px var(--display); color: var(--ink); background: var(--bg); }}
thead th small {{ display: block; font: 400 13px var(--sans); color: var(--muted); }}
tbody th {{ font-weight: 600; width: 24%; }}
td {{ color: var(--muted); }}

ol.setup {{ list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 10px; counter-reset: s; }}
ol.setup li {{ counter-increment: s; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; display: flex; flex-direction: column; gap: 3px; min-width: 0; }}
ol.setup li::before {{ content: counter(s); font: 600 11px var(--mono); color: var(--muted); }}
ol.setup li.stop {{ background: var(--you-bg); border-color: var(--you); }}
ol.setup li.stop::before {{ content: "you"; color: var(--you); letter-spacing: .06em; text-transform: uppercase; }}
ol.setup b {{ font-weight: 600; font-size: 14.5px; }}
ol.setup span {{ font-size: 13px; color: var(--muted); }}

ul.rules {{ margin: 0; padding: 0; list-style: none; display: grid; grid-template-columns: repeat(auto-fit, minmax(min(420px, 100%), 1fr)); gap: 18px 40px; }}
ul.rules li {{ border-top: 2px solid var(--ink); padding-top: 10px; display: flex; flex-direction: column; gap: 4px; }}
ul.rules b {{ font: 400 21px/1.25 var(--display); }}
ul.rules span {{ font-size: 14px; color: var(--muted); }}
.status {{ font-size: 13px; color: var(--muted); border-top: 1px solid var(--line); padding-top: 16px; }}
</style>

<main>
  <header>
    <div class="kicker">gooder-writing</div>
    <h1>Writing that sounds like <em>you</em> wrote it</h1>
    <p class="lede prose">A Claude Code skill that drafts and edits in your own voice, checks each draft with a judge that has never seen your profile, and gets better from what you actually send.</p>
    <div class="facts">
      <span><b>You see</b> questions when something is missing, then the draft</span>
      <span><b>Judge calls</b> 0 to 5 per piece</span>
      <span><b>Your profile</b> a private git repo in its own folder, never touched by updates</span>
    </div>
  </header>

  <section>
    <div class="prose">
      <h2>One piece, start to finish</h2>
      <p>Here is a ghostwritten email to a landlord, followed across the four places the work happens. You only show up in the yellow lane. The checks run as separate Claude sessions that start with nothing, so they can't be swayed by your profile, your other skills, or this conversation.</p>
    </div>
    <div class="legend" aria-hidden="true">
      <span><i class="k-you"></i>you</span><span><i class="k-skill"></i>the skill</span>
      <span><i class="k-iso"></i>isolated check</span><span><i class="k-prof"></i>your profile</span>
    </div>
    <figure>
      <div class="frame wide">
{journey()}
      </div>
      <figcaption>Steps run left to right. Solid lines happen every time; dashed lines and boxes happen only sometimes, or on a later piece. The audit (5) only happens when you gave sources. Steps 6 and 7 can loop once or twice, within a fixed budget, and the best-scoring version is the one you get. The dashed line along the bottom is the point of the whole thing: what you send back shapes the next draft.</figcaption>
    </figure>
  </section>

  <section>
    <div class="prose">
      <h2>Three ways in</h2>
      <p>The skill sorts every request before it does anything. Short messages that aren't for a boss or the public, plus commit messages and code comments, take the fast path and get almost nothing. Your own writing gets light touches. A piece written from nothing gets the full treatment.</p>
    </div>
    <div class="tablewrap">
      <table>
        <thead><tr><th></th><th>Fast path<small>for example, {esc(ex[1])}</small></th><th>Refine<small>for example, {esc(ex[2])}</small></th><th>Ghostwrite<small>for example, {esc(ex[3])}</small></th></tr></thead>
        <tbody>
{path_rows}
        </tbody>
      </table>
    </div>
  </section>

  <section>
    <div class="prose">
      <h2>Your kinds of writing</h2>
      <p>Every sample you give it is tagged with what kind of writing it is and how formal it is. Groups of those become your presets, named however you like. Each preset owns its own slice of the grid, so no sample ever counts twice.</p>
      <p>When you ask for something your samples don't quite cover, the skill splits the job. The layout, greeting and sign-off come from the closest kind of writing. The tone comes from everything you've written at that level of formality.</p>
    </div>
    <div class="legend" aria-hidden="true">
      <span><i class="k-prof"></i>a preset</span><span><i class="k-pool"></i>all writing at one formality</span><span><i class="k-target"></i>where the request lands</span>
    </div>
    <figure>
      <div class="frame">
{cells()}
      </div>
      <figcaption>Example counts. A kind of writing gets its own preset once you've given it two pieces; until then it borrows from the closest one. You can add, split, merge or rename presets by asking, and the skill says plainly where it has little to go on.</figcaption>
    </figure>
  </section>

  <section>
    <div class="prose">
      <h2>The blind test</h2>
      <p>A small model reads three unlabeled pieces and guesses how likely it is that AI wrote each one. One is your draft, one is something you really wrote, and one is an AI rewrite of your writing. The draft passes when the judge rates it about the same as your real writing. If the judge can't tell the AI rewrite from your real writing, its verdict is thrown out.</p>
    </div>
    <figure>
      <div class="frame">
{blind()}
      </div>
      <figcaption>The scores are an example. The judge is told any number of the pieces might involve AI, including none or all, and nothing about your style. Long pieces are judged on one 800-word excerpt so each check stays small.</figcaption>
    </figure>
    <div class="prose">
      <p>When a draft doesn't pass, the judge points at phrases. Pushing text toward "sounds human" could easily push it toward a human who isn't you, so every suggested fix goes through two filters first.</p>
    </div>
    <figure>
      <div class="frame">
{filt()}
      </div>
      <figcaption>The style guard measures against your own writing: the words you actually use, your contraction habit, your sentence and paragraph lengths. It only filters fixes. It never blocks a draft.</figcaption>
    </figure>
  </section>

  <section>
    <div class="prose">
      <h2>How it learns</h2>
      <p>Paste back what you actually sent, or edit the saved draft file, and the skill compares it with what it showed you. Each change becomes a small, typed note: a word swap, a sign-off, or a bigger move like cutting the opener or trimming a third. One edit could be a mood, so a note only joins your voice once it shows up in two separate pieces to different people. Every update is a git commit, so any of it can be undone.</p>
      <p>Habits land where they belong. A word habit you only show in work emails stays with work emails; one you show in all your casual writing applies to casual writing; one you show everywhere becomes part of your base voice. Structure habits (openers, sign-offs, length) always stay with the kind of writing they came from. If you want one everywhere, just tell it.</p>
    </div>
    <figure>
      <div class="frame">
{learn()}
      </div>
      <figcaption>For a kind of writing it has no samples of yet, word habits still count, but structure waits: the skill tells you once that a couple of samples, or a rule you state, would let it learn.</figcaption>
    </figure>
  </section>

  <section>
    <div class="prose">
      <h2>Or just tell it</h2>
      <p>You don't have to wait for it to notice. Say how you write and it takes effect right away, with a one-line answer that says where the rule applies so you can narrow it. A rule you state beats anything it learned, and if it clashes with something more specific you said before, the answer tells you.</p>
    </div>
    <div class="term" role="group" aria-label="Example exchanges in Claude Code">
      <span class="ex">Example</span>
      <div><span class="me">I never say "circle back"</span><span class="it">Got it, for everything. It stays out of drafts and fixes.</span></div>
      <div><span class="me">I sign off with G</span><span class="it">Got it: emails end "Thanks, G", formal emails end "Best regards, G".</span></div>
      <div><span class="me">no exclamation marks with my boss</span><span class="it">Got it, for emails to your boss.</span></div>
      <div><span class="me">what do you know about how I write?</span><span class="it">Your voice notes and character rules, in plain words.</span></div>
      <div><span class="me">forget the semicolon one</span><span class="it">Done. It comes back only if your edits show it again.</span></div>
    </div>
  </section>

  <section>
    <div class="prose">
      <h2>First run</h2>
      <p>With no profile yet, the skill offers to build one from a folder of your writing. A few pieces of each kind you care about is enough to start. It stops for you at most twice, and every step is saved, so an interrupted setup picks up where it left off. Whatever you asked for in the meantime still gets written.</p>
      <p>There are no fixed categories. Your presets come from whatever you actually write, whether that's grant proposals, Slack messages or wedding toasts, and you can add, split, merge or rename them any time by asking.</p>
    </div>
    <ol class="setup">
{setup}
    </ol>
  </section>

  <section>
    <div class="prose"><h2>Ground rules</h2></div>
    <ul class="rules">
{rules}
    </ul>
  </section>

  <p class="status">Built from DESIGN.md as of December 15, 2026, after nine review rounds and follow-up checks. It ships as a Claude Code plugin; five decisions are still provisional, and nothing is built yet.</p>
</main>
'''


open(OUT, 'w').write(page())
print('ok')
