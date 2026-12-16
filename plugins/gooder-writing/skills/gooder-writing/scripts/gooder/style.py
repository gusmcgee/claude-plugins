"""Style statistics and the v1 style guard (DESIGN.md "style.json", "Style guard", "Build plan").

v1 rejects a fix only for the avoid list, the vocabulary sets and the contraction habit. Ranges are
still computed: `check` turns them into Round 0 hints, and `fixes` logs each accepted fix a range
check would have rejected, which is the evidence open question 4 decides from.
"""
from __future__ import annotations

import bisect
import json
import math
import re
import statistics
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Set, Tuple

from . import frontmatter, paths, presets_md, store, structured
from .errors import GWError
from .formats import load_json_or
from .textutil import normalize, word_count, words

# Thresholds rows "Style windows", "Style ranges", "Statistical style check", "Thin preset" and
# "Contraction habit".
WINDOW_WORDS = 150
WINDOW_STEP = 75
MIN_PARAGRAPH_WORDS = 4
MIN_WINDOWS = 10
THIN_BELOW = 3
STATISTICAL_MIN_WORDS = 150
DOMINANT_SHARE = 0.7
# Not a Thresholds row: with only a few contractible spots, "70% one way" is chance, and a habit read
# from them would reject fixes on no real evidence.
HABIT_MIN_SPOTS = 5
_EPS = 1e-9

# The word lists are fixed and English only. Words whose ordinary uses are mostly not filler or
# hedging ("like", "so", "well", "pretty", "could") are left out: counting them would reject plain
# fixes on noise. Each entry is matched as a whole phrase, ignoring case.
FILLERS: Tuple[str, ...] = (
    "actually", "anyway", "anyways", "basically", "essentially", "frankly", "honestly", "i mean",
    "in fact", "just", "literally", "needless to say", "obviously", "of course", "simply",
    "to be honest", "um", "uh", "you know", "at the end of the day",
)
INTENSIFIERS: Tuple[str, ...] = (
    "absolutely", "awfully", "certainly", "completely", "deeply", "definitely", "entirely",
    "exceptionally", "extremely", "genuinely", "highly", "hugely", "incredibly", "insanely",
    "massively", "quite", "really", "remarkably", "ridiculously", "seriously", "super", "terribly",
    "totally", "truly", "utterly", "very",
)
HEDGES: Tuple[str, ...] = (
    "a bit", "a little", "apparently", "arguably", "fairly", "generally", "i believe", "i feel like",
    "i guess", "i suppose", "i think", "it seems", "kind of", "likely", "maybe", "might",
    "more or less", "perhaps", "possibly", "presumably", "probably", "rather", "seemingly",
    "slightly", "somewhat", "sort of", "to some extent",
)
CATEGORIES: Dict[str, Tuple[str, ...]] = {"fillers": FILLERS, "intensifiers": INTENSIFIERS, "hedges": HEDGES}
_RULE_FOR = {"fillers": "filler", "intensifiers": "intensifier", "hedges": "hedge"}

# Marks are named so style.json, hints and rule output stay readable. Curly and straight double
# quotes are one mark, as are an em dash and "--", and "..." and an ellipsis character, since a
# converting source turns one into the other.
PUNCT: Dict[str, "re.Pattern[str]"] = {
    "period": re.compile(r"(?<![\d.])\.(?![\d.])"),
    "comma": re.compile(r",(?!\d)"),
    "semicolon": re.compile(r";"),
    "colon": re.compile(r"(?<!\d):(?!\d|//)"),
    "question": re.compile(r"\?"),
    "exclamation": re.compile(r"!"),
    "parenthesis": re.compile(r"\("),
    "quote": re.compile("[\"\u201c\u201d]"),
    "em_dash": re.compile("\u2014|(?<!-)--(?!-)"),
    "en_dash": re.compile("\u2013"),
    "spaced_hyphen": re.compile(r"(?<=\S )-(?= )"),
    "ellipsis": re.compile("\u2026|\\.\\.\\."),
    "slash": re.compile(r"(?<![/:])/(?!/)"),
    "ampersand": re.compile(r"&"),
}

_APOS = "['\u2018\u2019]"
_SENT_END = re.compile("[.!?\u2026]+[\"')\\]\u201d\u2019]*(?=\\s|$)")
_PARA = re.compile(r"\n[ \t]*\n")

_PRONOUN_WILL = r"(?:i|you|we|they|he|she|it|that|there)"
_PRONOUN_IS = r"(?:it|that|there|what|here|where|who|he|she)"
# An expanded form at the end of a clause ("Yes, I am.", "that is, ...") can't be contracted.
_OPEN = r"(?!\s*(?:[.!?,;:)\u2014]|$))"
_CONTRACTED = [re.compile(p, re.IGNORECASE) for p in (
    rf"(?<![\w'\u2019])[a-z]+n{_APOS}t\b",
    rf"\bi{_APOS}m\b",
    rf"\b(?:you|we|they){_APOS}re\b",
    rf"\b{_PRONOUN_WILL}{_APOS}ll\b",
    rf"\b{_PRONOUN_IS}{_APOS}s\b",
)]
# "is not", "are not" and "will not" are counted by the first pattern, so the pronoun patterns skip
# them rather than count one contractible spot twice.
_EXPANDED = [re.compile(p, re.IGNORECASE) for p in (
    r"\b(?:do|does|did|is|are|was|were|have|has|had|will|would|should|could)\s+not\b",
    r"\bcannot\b",
    r"\bcan\s+not\b",
    rf"\bi\s+am\b{_OPEN}",
    rf"\b(?:you|we|they)\s+are\b(?!\s+not\b){_OPEN}",
    rf"\b{_PRONOUN_WILL}\s+will\b(?!\s+not\b){_OPEN}",
    rf"\b{_PRONOUN_IS}\s+is\b(?!\s+not\b){_OPEN}",
)]

_phrase_cache: Dict[str, "re.Pattern[str]"] = {}


def phrase_pattern(phrase: str) -> "re.Pattern[str]":
    """A whole-phrase, case-insensitive match where any whitespace run and either apostrophe match."""
    pattern = _phrase_cache.get(phrase)
    if pattern is None:
        parts: List[str] = []
        for chunk in re.split(r"(\s+)", phrase.strip()):
            if not chunk:
                continue
            if chunk.isspace():
                parts.append(r"\s+")
            else:
                parts.append(_APOS.join(re.escape(piece) for piece in re.split(_APOS, chunk)))
        pattern = re.compile(r"(?<![\w'\u2019])" + "".join(parts) + r"(?![\w'\u2019])", re.IGNORECASE)
        _phrase_cache[phrase] = pattern
    return pattern


def count_phrase(text: str, phrase: str) -> int:
    return len(phrase_pattern(phrase).findall(text))


def contraction_counts(text: str) -> Tuple[int, int]:
    contracted = sum(len(p.findall(text)) for p in _CONTRACTED)
    expanded = sum(len(p.findall(text)) for p in _EXPANDED)
    return contracted, expanded


def habit(contracted: int, expanded: int) -> Optional[str]:
    spots = contracted + expanded
    if spots < HABIT_MIN_SPOTS:
        return None
    share = contracted / spots
    if share >= DOMINANT_SHARE:
        return "contracted"
    if share <= 1 - DOMINANT_SHARE:
        return "expanded"
    return None


def vocab_counts(text: str) -> Dict[str, Dict[str, int]]:
    out = {cat: {p: count_phrase(text, p) for p in items} for cat, items in CATEGORIES.items()}
    out["punct"] = {name: len(rx.findall(text)) for name, rx in PUNCT.items()}
    return out


def percentile(values: Sequence[float], q: float) -> float:
    s = sorted(values)
    k = (len(s) - 1) * q
    lo = math.floor(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def _word_starts(text: str) -> List[int]:
    # Each word begins with a letter or digit and the text between words has none, so searching on
    # from the previous word's end finds the word itself, never an earlier copy.
    starts: List[int] = []
    pos = 0
    for word in words(text):
        start = text.index(word, pos)
        starts.append(start)
        pos = start + len(word)
    return starts


class _Doc:
    """Word positions with each word's sentence and paragraph, for windowed measures."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.starts = _word_starts(text)
        para_ends = [m.start() for m in _PARA.finditer(text)]
        sent_ends = sorted({m.end() for m in _SENT_END.finditer(text)} | set(para_ends))
        self.sent_of = [bisect.bisect_right(sent_ends, s) for s in self.starts]
        self.para_of = [bisect.bisect_right(para_ends, s) for s in self.starts]
        self.sent_len: Dict[int, int] = {}
        self.para_len: Dict[int, int] = {}
        for s, p in zip(self.sent_of, self.para_of):
            self.sent_len[s] = self.sent_len.get(s, 0) + 1
            self.para_len[p] = self.para_len.get(p, 0) + 1

    def _body_paragraphs(self, paras: Set[int]) -> List[int]:
        # A greeting or sign-off line ("Hi Rosa," / "Best, Sam") is a paragraph of a few words; left
        # in, it pulls every email's paragraph length down and the hint asks for padding.
        lengths = [self.para_len[p] for p in paras]
        body = [n for n in lengths if n >= MIN_PARAGRAPH_WORDS]
        return body or lengths

    def windows(self) -> List[Dict[str, Optional[float]]]:
        n = len(self.starts)
        out: List[Dict[str, Optional[float]]] = []
        for first in range(0, n - WINDOW_WORDS + 1, WINDOW_STEP):
            last = first + WINDOW_WORDS
            span = self.text[self.starts[first]:self.starts[last] if last < n else len(self.text)]
            sents = set(self.sent_of[first:last])
            paras = set(self.para_of[first:last])
            contracted, expanded = contraction_counts(span)
            feats: Dict[str, Optional[float]] = {
                # A sentence or paragraph the window cuts still counts at its full length, so the
                # cut doesn't drag every window's measure down.
                "sentence_length": statistics.mean(self.sent_len[s] for s in sents),
                "paragraph_length": statistics.mean(self._body_paragraphs(paras)),
                "contraction_rate": contracted / (contracted + expanded) if contracted + expanded else None,
            }
            for name, rx in PUNCT.items():
                feats[f"punct_per_1000.{name}"] = len(rx.findall(span)) * 1000 / WINDOW_WORDS
            out.append(feats)
        return out


def draft_features(text: str) -> Dict[str, float]:
    """Each ranged feature as the median over the draft's style windows; empty below one window."""
    windows = _Doc(text).windows()
    out: Dict[str, float] = {}
    if not windows:
        return out
    for feature in windows[0]:
        values = [w[feature] for w in windows if w[feature] is not None]
        if values:
            out[feature] = float(statistics.median(v for v in values if v is not None))
    return out


def ranges_from(windows: List[Dict[str, Optional[float]]]) -> Optional[Dict[str, Optional[List[float]]]]:
    if len(windows) < MIN_WINDOWS:
        return None
    out: Dict[str, Optional[List[float]]] = {}
    for feature in windows[0]:
        values = [v for v in (w[feature] for w in windows) if v is not None]
        out[feature] = ([round(percentile(values, 0.1), 2), round(percentile(values, 0.9), 2)]
                        if len(values) >= MIN_WINDOWS else None)
    return out


def stats(texts: Sequence[str]) -> Dict[str, Any]:
    windows: List[Dict[str, Optional[float]]] = []
    found: Dict[str, Set[str]] = {cat: set() for cat in (*CATEGORIES, "punct")}
    contracted = expanded = 0
    for text in texts:
        windows.extend(_Doc(text).windows())
        for cat, counts in vocab_counts(text).items():
            found[cat].update(item for item, n in counts.items() if n)
        c, e = contraction_counts(text)
        contracted += c
        expanded += e
    return {
        "ranges": ranges_from(windows),
        "vocab": {cat: sorted(items) for cat, items in found.items()},
        "contraction_habit": habit(contracted, expanded),
        "windows": len(windows),
    }


def _originals(profile: Path) -> List[Tuple[str, str]]:
    folder = profile / paths.SAMPLES
    out: List[Tuple[str, str]] = []
    if not folder.is_dir():
        return out
    for path in sorted(folder.glob("*.md")):
        rel = f"{paths.SAMPLES}/{path.name}"
        meta, body = frontmatter.parse(store.read_text(profile, rel), rel)
        # refine_only samples stay in: it only keeps them out of human controls.
        if meta.get("provenance") == "original":
            out.append((str(meta.get("genre") or "").lower(), body))
    return out


def compute(profile: Path) -> Dict[str, Any]:
    if not profile.is_dir():
        raise GWError("no-profile", f"no profile at {profile}")
    originals = _originals(profile)
    presets = presets_md.parse(store.read_text(profile, paths.PRESETS)) if (profile / paths.PRESETS).exists() else []
    corpus = stats([text for _, text in originals])
    entries: Dict[str, Dict[str, Any]] = {}
    for preset in presets:
        cells = {c.lower() for c in preset["cells"]}
        texts = [text for genre, text in originals if genre in cells]
        entry = stats(texts)
        entry["thin"] = len(texts) < THIN_BELOW
        entries[preset["id"]] = entry
    # voice state and forget own the avoid block; recomputing only carries it through.
    old = load_json_or(profile, paths.STYLE, None)
    avoid = old.get("avoid") if isinstance(old, dict) and isinstance(old.get("avoid"), dict) else None
    avoid = avoid or {"base": [], "presets": {}}
    store.write_json(profile, paths.STYLE, {"version": 1, "corpus": corpus, "presets": entries, "avoid": avoid})
    windows = {"corpus": corpus["windows"]}
    windows.update({pid: e["windows"] for pid, e in entries.items()})
    return {"presets": [p["id"] for p in presets], "windows": windows}


def load_style(profile: Path) -> Dict[str, Any]:
    if not profile.is_dir():
        raise GWError("no-profile", f"no profile at {profile}")
    data = store.read_json(profile, paths.STYLE)
    if not isinstance(data, dict) or not isinstance(data.get("corpus"), dict):
        raise GWError("invalid-file", f"{paths.STYLE} has no corpus section")
    return data


class Source(NamedTuple):
    vocab: Dict[str, List[str]]
    habit: Optional[str]
    ranges: Optional[Dict[str, Optional[List[float]]]]
    avoid: List[str]


Request = Dict[str, Optional[str]]


def _applies(item: Dict[str, Any], request: Request) -> bool:
    from .voice import normalize_label

    qualifier = item.get("qualifier") or {}
    for key, want in qualifier.items():
        have = request.get(key)
        if have is None:
            return False
        if key == "genre":
            if normalize_label(str(have)) != normalize_label(str(want)):
                return False
        elif str(have).lower() != str(want).lower():
            return False
    return True


def _narrowness(item: Dict[str, Any], in_preset: bool) -> Tuple[int, int, int, str]:
    q = item.get("qualifier") or {}
    return (sum(1 for k in ("genre", "audience") if k in q), 1 if in_preset else 0,
            1 if "register" in q else 0, str(item.get("at") or ""))


def resolve_avoid(avoid_block: Dict[str, Any], source_id: str, request: Request) -> List[str]:
    """The phrases to avoid for this request, by the rule in docs/contracts.md "style.json": among a
    phrase's applying items the narrowest wins, then the newest, and it is avoided unless that
    winner is a lift."""
    scopes: List[Tuple[bool, List[Any]]] = [(False, list(avoid_block.get("base") or []))]
    if source_id != "corpus":
        scopes.append((True, list((avoid_block.get("presets") or {}).get(source_id) or [])))
    winners: Dict[str, Tuple[Tuple[int, int, int, str], Dict[str, Any]]] = {}
    for in_preset, items in scopes:
        for item in items:
            if not (isinstance(item, dict) and isinstance(item.get("phrase"), str) and _applies(item, request)):
                continue
            folded = item["phrase"].lower()
            rank = _narrowness(item, in_preset)
            if folded not in winners or rank >= winners[folded][0]:
                winners[folded] = (rank, item)
    return [item["phrase"] for _, item in winners.values() if not item.get("lift")]


def resolve_source(style: Dict[str, Any], source_id: str, request: Optional[Request] = None,
                   avoid_preset: Optional[str] = None) -> Source:
    """The voice source's sets: a non-thin preset's own, else the corpus's (v1 has no register pools).

    `avoid_preset` names the preset whose avoid items apply when it isn't the voice source: a
    register voice source takes the corpus's sets but its piece still has a primary preset.
    """
    corpus: Dict[str, Any] = style["corpus"]
    entry = corpus
    if source_id != "corpus":
        presets: Dict[str, Any] = style.get("presets") or {}
        # A preset missing from style.json (step 9 interrupted after a preset change) uses the corpus.
        if source_id in presets and not presets[source_id].get("thin"):
            entry = presets[source_id]
    avoid = resolve_avoid(style.get("avoid") or {}, avoid_preset or source_id, request or {})
    return Source(vocab=entry.get("vocab") or {}, habit=entry.get("contraction_habit"),
                  ranges=entry.get("ranges") or corpus.get("ranges"), avoid=avoid)


def _distance(value: float, rng: List[float]) -> float:
    # Ranges are stored to 2 decimals, so a value is compared at that precision too.
    value = round(value, 2)
    lo, hi = rng
    return lo - value if value < lo - _EPS else value - hi if value > hi + _EPS else 0.0


def _sentence_at(text: str, offset: int) -> str:
    ends = sorted({m.end() for m in _SENT_END.finditer(text)} | {m.start() for m in _PARA.finditer(text)})
    i = bisect.bisect_right(ends, offset)
    start = ends[i - 1] if i > 0 else 0
    end = ends[i] if i < len(ends) else len(text)
    return " ".join(text[start:end].split())


def check(style: Dict[str, Any], source_id: str, text: str, request: Optional[Request] = None,
          avoid_preset: Optional[str] = None) -> Dict[str, Any]:
    src = resolve_source(style, source_id, request, avoid_preset)
    hints: List[Dict[str, Any]] = []
    if src.ranges and word_count(text) >= STATISTICAL_MIN_WORDS:
        feats = draft_features(text)
        for feature, rng in src.ranges.items():
            if rng is not None and feature in feats and _distance(feats[feature], rng) > 0:
                hints.append({"feature": feature, "value": round(feats[feature], 2), "range": rng})
    found: List[Tuple[int, Dict[str, str]]] = []
    for phrase in src.avoid:
        for m in phrase_pattern(phrase).finditer(text):
            found.append((m.start(), {"phrase": phrase, "sentence": _sentence_at(text, m.start())}))
    found.sort(key=lambda item: item[0])
    return {"words": word_count(text), "hints": hints, "avoid_hits": [hit for _, hit in found]}


def load_fixes(path: Path) -> List[Dict[str, str]]:
    try:
        data = structured.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise GWError("invalid-file", f"can't read fixes from {path}: {e}") from None
    if not isinstance(data, list):
        raise GWError("invalid-file", "fixes file must be a JSON list of {phrase, replacement}")
    out: List[Dict[str, str]] = []
    for i, item in enumerate(data):
        if (not isinstance(item, dict) or not isinstance(item.get("phrase"), str)
                or not isinstance(item.get("replacement"), str)):
            raise GWError("invalid-file", f"fix {i} must be an object with string phrase and replacement")
        out.append({"phrase": normalize(item["phrase"]), "replacement": normalize(item["replacement"])})
    return out


def violation(base: str, fixed: str, src: Source) -> Optional[str]:
    """The first v1 rule `fixed` breaks relative to `base`, or None."""
    for phrase in src.avoid:
        if count_phrase(fixed, phrase) > count_phrase(base, phrase):
            return "avoid"
    for cat, items in CATEGORIES.items():
        allowed = set(src.vocab.get(cat) or [])
        for item in items:
            if item not in allowed and count_phrase(fixed, item) > count_phrase(base, item):
                return _RULE_FOR[cat]
    allowed = set(src.vocab.get("punct") or [])
    for name, rx in PUNCT.items():
        if name not in allowed and len(rx.findall(fixed)) > len(rx.findall(base)):
            return "punct"
    if src.habit:
        c0, e0 = contraction_counts(base)
        c1, e1 = contraction_counts(fixed)
        if (src.habit == "contracted" and e1 > e0) or (src.habit == "expanded" and c1 > c0):
            return "contraction"
    return None


class _Candidate(NamedTuple):
    fix_index: int
    start: int
    end: int
    replacement: str
    shift: float
    edit: int

    def key(self) -> Tuple[float, int, int]:
        return (self.shift, self.edit, self.start)


def _apply(text: str, fixes: Sequence[_Candidate]) -> str:
    out: List[str] = []
    pos = 0
    for c in sorted(fixes, key=lambda c: c.start):
        out.append(text[pos:c.start])
        out.append(c.replacement)
        pos = c.end
    out.append(text[pos:])
    return "".join(out)


def check_fixes(style: Dict[str, Any], source_id: str, text: str, fixes: Sequence[Dict[str, str]],
                request: Optional[Request] = None, avoid_preset: Optional[str] = None) -> Dict[str, Any]:
    """Test each fix alone against the base text, then the accepted set together (DESIGN.md "Style guard").

    Every fix is located and judged against the untouched base text, so the result doesn't depend
    on the order of the fixes file.
    """
    src = resolve_source(style, source_id, request, avoid_preset)
    ranged = bool(src.ranges) and word_count(text) >= STATISTICAL_MIN_WORDS
    before = draft_features(text) if ranged else {}
    rejected: List[Dict[str, Any]] = []
    candidates: List[_Candidate] = []
    range_hits: Dict[int, List[Dict[str, Any]]] = {}
    for i, fix in enumerate(fixes):
        phrase = fix["phrase"]
        found = text.count(phrase) if phrase else 0
        if found != 1:
            rejected.append({"index": i, "rule": "not-found" if found == 0 else "ambiguous"})
            continue
        start = text.index(phrase)
        fixed = text[:start] + fix["replacement"] + text[start + len(phrase):]
        rule = violation(text, fixed, src)
        if rule:
            rejected.append({"index": i, "rule": rule})
            continue
        shift = 0.0
        if ranged and src.ranges:
            after = draft_features(fixed)
            hits: List[Dict[str, Any]] = []
            for feature, rng in src.ranges.items():
                if rng is None or feature not in before or feature not in after:
                    continue
                width = rng[1] - rng[0]
                shift += abs(after[feature] - before[feature]) / (width if width > _EPS else 1.0)
                if _distance(after[feature], rng) > _distance(before[feature], rng) + _EPS:
                    hits.append({"feature": feature, "before": round(before[feature], 2),
                                 "after": round(after[feature], 2), "range": rng})
            if hits:
                range_hits[i] = hits
        edit = word_count(phrase) + word_count(fix["replacement"])
        candidates.append(_Candidate(i, start, start + len(phrase), fix["replacement"], shift, edit))

    # Two fixes on overlapping spans can't both apply; the smaller shift stays.
    kept: List[_Candidate] = []
    for c in sorted(candidates, key=_Candidate.key):
        if any(c.start < k.end and k.start < c.end for k in kept):
            rejected.append({"index": c.fix_index, "rule": "overlap"})
        else:
            kept.append(c)
    while kept and violation(text, _apply(text, kept), src):
        drop = max(kept, key=_Candidate.key)
        kept.remove(drop)
        rejected.append({"index": drop.fix_index, "rule": "together"})

    range_log = [
        {"index": c.fix_index, "phrase": fixes[c.fix_index]["phrase"], "replacement": c.replacement,
         "source": source_id, "features": range_hits[c.fix_index]}
        for c in sorted(kept, key=lambda c: c.fix_index) if c.fix_index in range_hits
    ]
    return {"accepted": sorted(c.fix_index for c in kept),
            "rejected": sorted(rejected, key=lambda r: r["index"]), "range_log": range_log}
