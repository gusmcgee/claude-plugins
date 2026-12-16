"""judge.sh judge: one judge round on a piece's lineup (DESIGN.md "Humanize")."""
from __future__ import annotations

import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, cast

from ..errors import GWError
from ..formats import JudgeRound, JudgeState, Lineup, PieceState, load_piece, save_piece
from ..textutil import word_count
from . import config, data, lineup, prompts, runner, scoring, selftest
from .masking import Masker

ROLES = {"D": "draft", "H": "human", "N": "negative"}
LABELS = "ABC"


def draw_order() -> str:
    """Which role sits in A, B and C, e.g. "HDN": a fresh shuffle for every judge."""
    order = list(ROLES)
    random.SystemRandom().shuffle(order)
    return "".join(order)


def result(verdict: str, piece: PieceState, *, gap: Optional[float] = None, valid: int = 0,
           fixes: Optional[List[Dict[str, str]]] = None, reason: Optional[str] = None,
           revision: bool = False) -> Dict[str, Any]:
    ledger = piece["judge"]
    return {"verdict": verdict, "gap": gap, "round": len(ledger["rounds"]), "valid": valid,
            "calls_left": calls_left(piece, revision), "fixes": fixes or [], "best_version": ledger["best"],
            "reason": reason}


def budget_rounds(piece: PieceState) -> int:
    return sum(1 for r in piece["judge"]["rounds"] if not cast(Dict[str, Any], r).get("revision"))


def has_revision_round(piece: PieceState) -> bool:
    return any(cast(Dict[str, Any], r).get("revision") for r in piece["judge"]["rounds"])


def calls_left(piece: PieceState, revision: bool) -> int:
    """Calls the judge budget still allows. Once a revision has been judged the budget is closed:
    a revision gets its one call and no fix round."""
    if revision or piece["tier"] not in config.JUDGES_PER_ROUND or has_revision_round(piece):
        return 0
    if budget_rounds(piece) >= config.MAX_ROUNDS:
        return 0
    return max(0, config.max_calls(piece["tier"]) - piece["judge"]["calls"])


def eligible_controls(profile: Path, piece: PieceState, negative_source: Optional[str]) -> Tuple[List[data.Sample], List[data.Sample]]:
    """Originals the human control may come from: (from the voice source, from the whole corpus)."""
    skip = set(piece["d5_ids"]) | ({negative_source} if negative_source else set())
    corpus = [s for s in data.load_samples(profile)
              if s.original and not s.meta.get("refine_only") and s.id not in skip and s.words > 0]
    source = piece["voice_source"]
    if source is None:
        return [], corpus
    if source["kind"] == "register":
        return [s for s in corpus if s.meta.get("register") == source["id"]], corpus
    cells = set(data.preset_cells(profile, source["id"]))
    return [s for s in corpus if s.meta.get("genre") in cells], corpus


def choose_lineup(profile: Path, piece: PieceState, draft_words: int) -> Tuple[Optional[Lineup], Optional[str]]:
    negative = data.load_negative(profile)
    if negative is None or not negative["text"].strip():
        return None, "there's no negative control yet (judge.sh rewrite builds it)"
    neg_source = negative["meta"].get("source_sample")
    preferred, corpus = eligible_controls(profile, piece, str(neg_source) if neg_source else None)
    pool = preferred or corpus
    if not pool:
        return None, "no original sample is free to serve as the human control"
    human = min(pool, key=lambda s: (abs(s.words - draft_words), s.id))
    return {"human_control": {"id": human.id, "text": human.body},
            "negative": {"id": data.NEGATIVE_ID, "text": negative["text"]},
            "excerpt": None}, None


def place_excerpt(profile: Path, piece: PieceState, version_id: str, text: str, revision: bool) -> Tuple[int, int]:
    """The judged span of this version: the last excerpt carried over when every change since falls
    inside it, else a fresh pick that prefers what changed (a revision's edits, a refine's rewrites)."""
    current = piece["lineup"]["excerpt"] if piece["lineup"] else None
    if current is not None:
        if current["version"] == version_id:
            return current["start"], current["end"]
        if not revision:
            try:
                old = data.version_text(profile, piece, current["version"])
            except GWError:
                old = None
            if old is not None:
                moved = lineup.relocate(old, (current["start"], current["end"]), text)
                if moved is not None:
                    return moved
    prefer: List[Tuple[int, int]] = []
    parent = data.version_parent(piece, version_id)
    base = data.refine_input(profile, piece)
    if revision and parent is not None:
        try:
            base = data.version_text(profile, piece, parent)
        except GWError:
            pass
    if base is not None:
        prefer = lineup.changed_spans(base, text)
    return lineup.pick_excerpt(text, config.JUDGE_EXCERPT_WORDS, prefer)


def judge_spec(state: JudgeState, texts: Dict[str, str], order: str) -> runner.Spec:
    samples = [(LABELS[i], texts[role]) for i, role in enumerate(order)]
    return runner.Spec(system_prompt=prompts.JUDGE_SYSTEM, schema=prompts.JUDGE_SCHEMA,
                       prompt=prompts.judge_prompt(samples), model=config.JUDGE_MODEL,
                       disallowed_tools=state["disallowed_tools"], disabled_plugins=state["disabled_plugins"],
                       allowed_agents=state["isolated_agents"])


def read_scores(out: runner.Outcome, order: str) -> Tuple[Optional[Dict[str, int]], List[Dict[str, str]]]:
    """p_ai by role and the draft's fixes, or None when the output doesn't cover A, B and C once each."""
    entries = (out.output or {}).get("samples")
    if not isinstance(entries, list):
        return None, []
    by_label: Dict[str, Dict[str, Any]] = {}
    for e in entries:
        label = e.get("sample") if isinstance(e, dict) else None
        if isinstance(label, str) and len(label) == 1 and label in LABELS and label not in by_label:
            by_label[label] = cast(Dict[str, Any], e)
    if set(by_label) != set(LABELS):
        return None, []
    scores: Dict[str, int] = {}
    fixes: List[Dict[str, str]] = []
    for i, role in enumerate(order):
        entry = by_label[LABELS[i]]
        p = entry.get("p_ai")
        if isinstance(p, bool) or not isinstance(p, (int, float)) or not 0 <= p <= 100:
            return None, []
        scores[ROLES[role]] = int(round(p))
        if role == "D":
            for f in (entry.get("fixes") or [])[:config.FIXES_PER_JUDGE]:
                if isinstance(f, dict) and isinstance(f.get("phrase"), str) and f["phrase"].strip():
                    fixes.append({"phrase": f["phrase"], "problem": str(f.get("problem") or "")})
    return scores, fixes


class Call:
    def __init__(self, order: str, out: runner.Outcome) -> None:
        self.order = order
        self.out = out
        self.scores, self.fixes = read_scores(out, order) if out.ok else (None, [])
        self.error = None if out.ok else out.detail
        if out.ok and self.scores is None:
            self.error = "the judge's answer didn't score samples A, B and C"
        self.valid = False

    def record(self, masker: Masker, marks: lineup.Placeholders) -> Dict[str, Any]:
        return {"order": self.order, "p_ai": self.scores or {}, "valid": self.valid,
                "fixes": shown_fixes(self.fixes, masker, marks) if self.valid else [], "error": self.error}


def shown_fixes(fixes: List[Dict[str, str]], masker: Masker, marks: lineup.Placeholders) -> List[Dict[str, str]]:
    """Fixes in the shown text's terms: masks undone, then D4 substitutions mapped back to their
    [placeholder]; a fix that can't be mapped back is dropped."""
    out: List[Dict[str, str]] = []
    for f in fixes:
        phrase = marks.restore(masker.unmask(f["phrase"]))
        if phrase is not None:
            out.append({"phrase": phrase, "problem": masker.unmask(f["problem"])})
    return out


def run_calls(state: JudgeState, texts: Dict[str, str], n: int) -> List[Call]:
    orders = [draw_order() for _ in range(n)]
    outs = runner.run_parallel([judge_spec(state, texts, o) for o in orders])
    return [Call(o, out) for o, out in zip(orders, outs)]


def best_version(piece: PieceState) -> Optional[str]:
    """The lowest-gap judged version since the last revision (a revision is what the person asked
    for, so nothing before it can ship instead); the later one on a tie."""
    rounds = [cast(Dict[str, Any], r) for r in piece["judge"]["rounds"]]
    start = max((i for i, r in enumerate(rounds) if r.get("revision")), default=0)
    best: Optional[Tuple[float, int, str]] = None
    for i, r in enumerate(rounds[start:], start):
        if r.get("gap") is None:
            continue
        key = (float(r["gap"]), -i, str(r["version"]))
        if best is None or key < best:
            best = key
    if best is None:
        return str(rounds[start]["version"]) if rounds and rounds[start].get("revision") else None
    return best[2]


def run_judge(profile: Path, piece_id: str, version_id: str, revision: bool) -> Dict[str, Any]:
    data.require_profile(profile)
    piece = load_piece(profile, piece_id)
    text = data.version_text(profile, piece, version_id)
    ledger = piece["judge"]
    tier = piece["tier"]
    if tier not in config.JUDGES_PER_ROUND:
        return result("skipped", piece, reason=f"a {tier} piece isn't judged", revision=revision)
    rounds = [cast(Dict[str, Any], r) for r in ledger["rounds"]]
    if revision:
        judged = {r["version"] for r in rounds if r.get("revision")}
        if any(v in judged for v in lineage(piece, version_id)):
            return result("budget-spent", piece, revision=True,
                          reason="this revision has had its judge call, and a revision gets no fix round")
        want = config.REVISION_CALLS
    else:
        want = min(config.JUDGES_PER_ROUND[tier], calls_left(piece, False))
        if want <= 0:
            closed = has_revision_round(piece)
            return result("budget-spent", piece, reason="a judged revision closes the judge budget" if closed
                          else "the judge budget for this piece is spent")

    state, why = selftest.ensure(profile)
    if state is None:
        return result("skipped", piece, reason=why, revision=revision)
    if piece["lineup"] is None:
        chosen, why = choose_lineup(profile, piece, word_count(text))
        if chosen is None:
            return result("skipped", piece, reason=why, revision=revision)
        piece["lineup"] = chosen
    lineup_now = piece["lineup"]
    assert lineup_now is not None

    start, end = place_excerpt(profile, piece, version_id, text, revision)
    lineup_now["excerpt"] = {"version": version_id, "start": start, "end": end}
    judged_text = text[start:end].strip()
    target = word_count(judged_text)
    marks = lineup.Placeholders(judged_text)
    masker = Masker()
    draft, human, negative = masker.mask_all([
        marks.text,
        lineup.cut_to_length(lineup_now["human_control"]["text"], target),
        lineup.cut_to_length(lineup_now["negative"]["text"], target),
    ])
    texts = {"D": draft, "H": human, "N": negative}

    unstarted: List[str] = []

    def batch(n: int, judge_state: JudgeState) -> List[Call]:
        """Run n calls, booking them in the saved ledger first so a killed run still counts them;
        calls that never started (no folder or process) are refunded and left out."""
        book(piece, revision, n)
        save_piece(profile, piece)
        ran = run_calls(judge_state, texts, n)
        kept = [c for c in ran if c.out.result_failure != "os"]
        unstarted.extend(c.out.detail for c in ran if c.out.result_failure == "os")
        if len(kept) < n:
            book(piece, revision, len(kept) - n)
            save_piece(profile, piece)
        return kept

    calls = batch(want, state)
    if not calls:
        return result("skipped", piece, reason=f"the judge couldn't run: {unstarted[0]}", revision=revision)
    stray = sorted({p for c in calls for p in c.out.stray_plugins})
    stopped: Optional[str] = None
    if stray:
        state, why = selftest.ensure(profile, stray)
        if state is None:
            stopped = why
    score(calls)
    replace = (not revision and stopped is None and state is not None
               and any(not c.valid for c in calls)
               and ledger["replacements"] < config.REPLACEMENTS_PER_PIECE
               and ledger["calls"] < config.max_calls(tier))
    if replace and state is not None:
        ledger["replacements"] += 1
        extra = batch(1, state)
        if not extra:
            ledger["replacements"] -= 1
        calls += extra
    _, gap, verdict = score(calls)

    record = {"version": version_id, "judges": [c.record(masker, marks) for c in calls], "gap": gap,
              "revision": revision}
    ledger["rounds"].append(cast(JudgeRound, record))
    ledger["best"] = best_version(piece)
    save_piece(profile, piece)

    fixes: List[Dict[str, str]] = []
    seen = set()
    for c in calls if not revision else []:
        if c.valid:
            for f in c.record(masker, marks)["fixes"]:
                if f["phrase"] not in seen:
                    seen.add(f["phrase"])
                    fixes.append(f)
    reason = None
    if verdict == "invalid":
        reason = stopped or "no judge in this round scored the controls apart; the draft couldn't be checked"
    return result(verdict, piece, gap=gap, valid=sum(1 for c in calls if c.valid), fixes=fixes,
                  reason=reason, revision=revision)


def score(calls: List[Call]) -> Tuple[List[bool], Optional[float], str]:
    used = [c for c in calls if c.scores is not None]
    valid, gap, verdict = scoring.score_round([c.scores for c in used if c.scores is not None])
    for c, ok in zip(used, valid):
        c.valid = ok
    return valid, gap, verdict


def book(piece: PieceState, revision: bool, n: int) -> None:
    ledger = piece["judge"]
    if revision:
        ledger["revision_calls"] += n
    else:
        ledger["calls"] += n


def lineage(piece: PieceState, version_id: str) -> List[str]:
    """The version and its parents back to the first draft."""
    chain: List[str] = []
    current: Optional[str] = version_id
    while current is not None and current not in chain:
        chain.append(current)
        current = data.version_parent(piece, current)
    return chain
