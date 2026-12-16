"""state.py voice: show, write-derived, state, forget, dump.

DESIGN.md "voice.md" and "Stated rules". Precedence: stated beats learned beats derived; within a
kind the narrowest scope wins; between stated entries at the same scope the most recent wins.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from . import frontmatter, paths, presets_md, store, structured, voice_md
from .errors import GWError, emit, emit_text
from .formats import AUDIENCES, REGISTERS, load_json_or
from .presets_md import Preset
from .textutil import length_bucket, now
from .voice_md import BASE, Entry, Sections

KIND_RANK = {"derived": 0, "learned": 1, "stated": 2}
QUALIFIER_KEYS = ("genre", "audience", "register")
_PREFIX_FAMILIES = ("signoff-closing:", "signoff-name:", "signoff:", "length:")
_PRESET_PREFIX = voice_md.section_for_preset("")


# ---- labels ---------------------------------------------------------------------------------

def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("ches", "shes", "sses", "xes", "zes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _label_words(label: str) -> List[str]:
    return [_singular(w) for w in re.split(r"[\s_-]+", label.lower()) if w]


def normalize_label(label: str) -> str:
    """Genre labels equal after lowercasing and dropping hyphens and plurals are one label. Spaces
    go too, so "e-mail", "email" and "LinkedIn-posts", "linkedin post" each meet."""
    return "".join(_label_words(label))


def shares_word(a: str, b: str) -> bool:
    return bool(set(_label_words(a)) & set(_label_words(b)))


def map_label(label: str, in_use: List[str]) -> Tuple[str, bool]:
    """The label in use that equals this one, else the label itself as a new one."""
    norm = normalize_label(label)
    for existing in in_use:
        if normalize_label(existing) == norm:
            return existing, False
    return label.strip().lower(), True


# ---- profile reads --------------------------------------------------------------------------

class Sample(NamedTuple):
    id: str
    meta: Dict[str, Any]
    body: str

    @property
    def original(self) -> bool:
        return self.meta.get("provenance") == "original"

    @property
    def genre(self) -> str:
        return str(self.meta.get("genre") or "")

    @property
    def register(self) -> str:
        return str(self.meta.get("register") or "")

    @property
    def audience(self) -> str:
        return str(self.meta.get("audience") or "")

    @property
    def length(self) -> str:
        value = self.meta.get("length")
        return value if isinstance(value, str) and value else length_bucket(self.body)

    @property
    def date(self) -> str:
        value = self.meta.get("date")
        return value if isinstance(value, str) else ""

    @property
    def refine_only(self) -> bool:
        return self.meta.get("refine_only") is True


def load_samples(profile: Path) -> List[Sample]:
    folder = profile / paths.SAMPLES
    if not folder.is_dir():
        return []
    samples: List[Sample] = []
    for path in sorted(folder.glob("*.md")):
        rel = f"{paths.SAMPLES}/{path.name}"
        meta, body = frontmatter.parse(store.read_text(profile, rel), rel)
        samples.append(Sample(str(meta.get("id") or path.stem), dict(meta), body))
    return samples


def load_presets(profile: Path) -> List[Preset]:
    if not (profile / paths.PRESETS).exists():
        return []
    return presets_md.parse(store.read_text(profile, paths.PRESETS))


def load_sections(profile: Path) -> Sections:
    if not profile.is_dir():
        raise GWError("no-profile", f"no profile at {profile}")
    if not (profile / paths.VOICE).exists():
        raise GWError("no-profile", f"no voice.md in {profile}")
    return voice_md.parse(store.read_text(profile, paths.VOICE))


def labels_in_use(profile: Path, sections: Sections, samples: List[Sample], presets: List[Preset]) -> List[str]:
    """Genre labels from samples, presets, the draft index and voice.md qualifiers, first seen first."""
    found: List[str] = [s.genre for s in samples]
    for p in presets:
        found.extend(p["cells"])
    index = load_json_or(profile, paths.INDEX, None)
    if isinstance(index, dict):
        for e in index.get("entries", []):
            if isinstance(e, dict) and isinstance(e.get("cell"), str):
                found.append(e["cell"])
    for entries in sections.values():
        for e in entries:
            g = (e.get("qualifier") or {}).get("genre")
            if isinstance(g, str):
                found.append(g)
    labels: List[str] = []
    seen: set = set()
    for label in found:
        norm = normalize_label(label)
        if norm and norm not in seen:
            seen.add(norm)
            labels.append(label)
    return labels


# ---- precedence -----------------------------------------------------------------------------

class Row(NamedTuple):
    section: str
    pos: int
    entry: Entry


class Request(NamedTuple):
    preset: Optional[str]
    genre: Optional[str]
    register: Optional[str]
    audience: Optional[str]


def rows(sections: Sections) -> List[Row]:
    out: List[Row] = []
    for name, entries in sections.items():
        for e in entries:
            out.append(Row(name, len(out), e))
    return out


def preset_of(section: str) -> Optional[str]:
    return section[len(_PRESET_PREFIX):] if section.startswith(_PRESET_PREFIX) else None


def _norm_trait(trait: str) -> str:
    return " ".join(trait.lower().split())


def norm_key(key: str) -> str:
    """Keys compare ignoring case and spacing after the colon, except sign-off and length keys,
    which keep the person's wording as written."""
    if key.startswith(("signoff", "length:")):
        return key
    prefix, sep, value = key.partition(":")
    if not sep:
        return " ".join(key.lower().split())
    return prefix.strip().lower() + ":" + " ".join(value.split()).lower()


def family(entry: Entry) -> str:
    """Entries in one family conflict; precedence picks one winner per family for a request."""
    key = entry["key"]
    if key is None:
        return "trait:" + _norm_trait(entry["trait"])
    for prefix in _PREFIX_FAMILIES:
        if key.startswith(prefix):
            return prefix[:-1]
    return norm_key(key)


def narrowness(row: Row) -> Tuple[int, int, int]:
    """A genre or audience qualifier, then a preset's section, then a register (v1's stand-in for
    a register section, which ranks below a preset's)."""
    q = row.entry.get("qualifier") or {}
    return (sum(1 for k in ("genre", "audience") if k in q), 0 if row.section == BASE else 1,
            1 if "register" in q else 0)


def rank(row: Row) -> Tuple[Any, ...]:
    e = row.entry
    recency = e.get("at", "") if e["kind"] == "stated" else ""
    return (KIND_RANK[e["kind"]], narrowness(row), recency, row.pos)


def beats(a: Row, b: Row) -> bool:
    return rank(a) > rank(b)


def _qual_value(key: str, value: str) -> str:
    return normalize_label(value) if key == "genre" else value


def applies(row: Row, req: Request) -> bool:
    if row.section != BASE and preset_of(row.section) != req.preset:
        return False
    for k, v in (row.entry.get("qualifier") or {}).items():
        got = getattr(req, k, None) if k in QUALIFIER_KEYS else None
        if got is None or _qual_value(k, got) != _qual_value(k, v):
            return False
    return True


def covers(w: Row, e: Row) -> bool:
    """w applies to every request e applies to."""
    if w.section != BASE and w.section != e.section:
        return False
    eq = e.entry.get("qualifier") or {}
    for k, v in (w.entry.get("qualifier") or {}).items():
        if k not in eq or _qual_value(k, eq[k]) != _qual_value(k, v):
            return False
    return True


def dead(all_rows: List[Row]) -> set:
    """Positions of entries that some covering entry of their family always beats."""
    out: set = set()
    by_family: Dict[str, List[Row]] = {}
    for r in all_rows:
        by_family.setdefault(family(r.entry), []).append(r)
    for group in by_family.values():
        for e in group:
            if any(w is not e and covers(w, e) and beats(w, e) for w in group):
                out.add(e.pos)
    return out


def resolve(sections: Sections, req: Request) -> Dict[str, Row]:
    """The winning entry of each family for this request; a winning "not this" entry drops it."""
    best: Dict[str, Row] = {}
    for r in rows(sections):
        if applies(r, req):
            fam = family(r.entry)
            if fam not in best or beats(r, best[fam]):
                best[fam] = r
    return {f: r for f, r in best.items() if not r.entry.get("negated")}


def key_value(entry: Entry) -> str:
    key = entry["key"] or ""
    _, _, value = key.partition(":")
    return value


def resolve_signoff(sections: Sections, req: Request, preset: Optional[Preset],
                    member_registers: List[str]) -> Dict[str, Any]:
    """D4: the full sign-off that wins among stated and learned `signoff:` entries, else the
    preset's for the request's register (else its most common register's). Winning closing-only or
    name-only entries come back separately for the drafter to apply, unless a stated full sign-off
    beats them."""
    won = resolve(sections, req)
    full = won.get("signoff")
    if full is not None and full.entry["kind"] == "derived":
        full = None
    text: Optional[str] = None
    source: Optional[str] = None
    if full is not None:
        text, source = key_value(full.entry), full.entry["kind"]
    elif preset is not None and preset["signoffs"]:
        signoffs = preset["signoffs"]
        register = req.register if req.register in signoffs else None
        if register is None:
            counts = {r: member_registers.count(r) for r in signoffs}
            register = max(signoffs, key=lambda r: counts.get(r, 0))
        text, source = signoffs[register], "preset"
    parts: Dict[str, Optional[str]] = {"closing": None, "name": None}
    for part in parts:
        r = won.get(f"signoff-{part}")
        if r is None or r.entry["kind"] == "derived":
            continue
        if full is not None and full.entry["kind"] == "stated" and beats(full, r):
            continue
        parts[part] = key_value(r.entry)
    return {"text": text, "from": source, **parts}


def resolve_length(sections: Sections, req: Request) -> Optional[str]:
    r = resolve(sections, req).get("length")
    if r is None or r.entry["kind"] != "stated":
        return None
    return key_value(r.entry) or r.entry["trait"]


def resolve_avoid(sections: Sections, req: Request) -> List[str]:
    won = resolve(sections, req)
    return sorted(key_value(r.entry).strip() for f, r in won.items()
                  if f.startswith("avoid:") and r.entry["kind"] == "stated")


def avoid_lists(sections: Sections) -> Dict[str, Any]:
    """style.json's `avoid` from the stated `avoid:` entries: items carry their qualifier, and a
    "not this" entry that beats an avoid for some requests is listed as a lift item."""
    all_rows = rows(sections)
    gone = dead(all_rows)
    live = [r for r in all_rows if r.entry["kind"] == "stated" and r.pos not in gone
            and (r.entry["key"] or "").startswith("avoid:")]
    avoided = {key_value(r.entry).strip() for r in live if not r.entry.get("negated")}
    out: Dict[str, Any] = {"base": [], "presets": {}}
    for r in live:
        phrase = key_value(r.entry).strip()
        lift = bool(r.entry.get("negated"))
        if not phrase or (lift and phrase not in avoided):
            continue
        item: Dict[str, Any] = {"phrase": phrase, "qualifier": r.entry.get("qualifier") or None,
                                "at": r.entry.get("at", "")}
        if lift:
            item["lift"] = True
        pid = preset_of(r.section)
        (out["base"] if pid is None else out["presets"].setdefault(pid, [])).append(item)
    return out


def _sync_avoid(profile: Path, sections: Sections) -> None:
    avoid = avoid_lists(sections)
    style: Any = load_json_or(profile, paths.STYLE, None)
    if not isinstance(style, dict):
        if not avoid["base"] and not avoid["presets"]:
            return
        style = {"version": 1}
    if style.get("avoid") == avoid:
        return
    style["avoid"] = avoid
    store.write_json(profile, paths.STYLE, style)


# ---- validation -----------------------------------------------------------------------------

def _read_json_arg(path: Path) -> Any:
    try:
        return structured.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise GWError("invalid-file", f"can't read {path}: {e}") from None


def _check_entry(entry: Entry, where: str) -> Entry:
    trait = entry["trait"]
    if not trait or "\n" in trait or trait != trait.strip():
        raise GWError("invalid-file", f"{where}: trait must be one non-empty line")
    parsed = voice_md.parse(voice_md.dump({BASE: [entry]}))[BASE]
    if parsed != [entry]:
        raise GWError("invalid-file", f"{where}: trait can't be stored as written (does it hold JSON?)")
    return entry


def _derived_from(raw: Any, where: str) -> Entry:
    if not isinstance(raw, dict) or not isinstance(raw.get("trait"), str):
        raise GWError("invalid-file", f"{where}: expected an object with a trait")
    key = raw.get("key")
    evidence = raw.get("evidence", 0)
    sources = raw.get("sources", [])
    if (key is not None and not isinstance(key, str)) or not isinstance(evidence, int) \
            or not isinstance(sources, list) or not all(isinstance(s, str) for s in sources):
        raise GWError("invalid-file", f"{where}: key, evidence or sources has the wrong type")
    entry: Entry = {"trait": raw["trait"].strip(), "kind": "derived", "key": key or None,
                    "evidence": evidence, "sources": list(sources)}
    return _check_entry(entry, where)


def _suppresses(n: Entry, d: Entry) -> bool:
    if n["key"] is not None and d["key"] is not None:
        return n["key"].lower() == d["key"].lower()
    return _norm_trait(n["trait"]) == _norm_trait(d["trait"])


def _bad_args(message: str) -> None:
    sys.stderr.write(f"state.py: error: {message}\n")
    raise SystemExit(2)


def _preset_ids(presets: List[Preset]) -> List[str]:
    return [p["id"] for p in presets]


# ---- commands -------------------------------------------------------------------------------

def show(profile: Path, args: argparse.Namespace) -> None:
    sections = load_sections(profile)
    preset: Optional[str] = args.preset
    if preset is None:
        names = [BASE] + sorted(n for n in sections if n != BASE)
    else:
        name = voice_md.section_for_preset(preset)
        if name not in sections and preset not in _preset_ids(load_presets(profile)):
            raise GWError("not-found", f"no preset {preset!r}")
        names = [BASE, name]
    gone = dead(rows(sections))
    live: Sections = {}
    for r in rows(sections):
        if r.section in names and r.pos not in gone and not (args.no_derived and r.entry["kind"] == "derived"):
            live.setdefault(r.section, []).append(r.entry)
    empty = "No stated or learned voice entries yet.\n" if args.no_derived else "No voice entries yet.\n"
    emit_text(voice_md.plain(live, names) or empty)


def write_derived(profile: Path, args: argparse.Namespace) -> None:
    data = _read_json_arg(args.file)
    if not isinstance(data, dict) or set(data) - {"base", "presets"}:
        raise GWError("invalid-file", 'expected {"base": [...], "presets": {"<id>": [...]}}')
    sections = load_sections(profile)
    known = _preset_ids(load_presets(profile))
    targets: Dict[str, List[Entry]] = {}
    if "base" in data:
        if not isinstance(data["base"], list):
            raise GWError("invalid-file", "base must be a list of entries")
        targets[BASE] = [_derived_from(x, f"base[{i}]") for i, x in enumerate(data["base"])]
    presets_raw = data.get("presets", {})
    if not isinstance(presets_raw, dict):
        raise GWError("invalid-file", "presets must map preset ids to lists of entries")
    for pid, items in presets_raw.items():
        if pid not in known:
            raise GWError("not-found", f"no preset {pid!r} in presets.md")
        if not isinstance(items, list):
            raise GWError("invalid-file", f"presets.{pid} must be a list of entries")
        targets[voice_md.section_for_preset(pid)] = [
            _derived_from(x, f"presets.{pid}[{i}]") for i, x in enumerate(items)]
    nots = [r for r in rows(sections) if r.entry.get("negated") and not r.entry.get("qualifier")]
    written = suppressed = 0
    for name, derived in targets.items():
        blockers = [r.entry for r in nots if r.section in (BASE, name)]
        fresh = [d for d in derived if not any(_suppresses(n, d) for n in blockers)]
        suppressed += len(derived) - len(fresh)
        written += len(fresh)
        sections[name] = fresh + [e for e in sections.get(name, []) if e["kind"] != "derived"]
    store.write_text(profile, paths.VOICE, voice_md.dump(sections))
    emit({"entries": written, "suppressed": suppressed})


def _overlaps(a: Row, b: Row, presets: List[Preset]) -> bool:
    """Whether some request could match both entries."""
    qa = a.entry.get("qualifier") or {}
    qb = b.entry.get("qualifier") or {}
    for k in set(qa) & set(qb):
        if _qual_value(k, qa[k]) != _qual_value(k, qb[k]):
            return False
    pa, pb = preset_of(a.section), preset_of(b.section)
    if pa is not None and pb is not None and pa != pb:
        return False
    pid = pa or pb
    genre = qa.get("genre") or qb.get("genre")
    if pid is not None and genre is not None:
        owners = [p["id"] for p in presets if normalize_label(genre) in {normalize_label(c) for c in p["cells"]}]
        if owners and pid not in owners:
            return False
    return True


def _describe(row: Row) -> Dict[str, Any]:
    e = row.entry
    out: Dict[str, Any] = {"trait": e["trait"], "key": e["key"], "preset": preset_of(row.section),
                           "qualifier": e.get("qualifier") or {}}
    if e.get("negated"):
        out["not"] = True
    return out


def state(profile: Path, args: argparse.Namespace) -> None:
    raw = _read_json_arg(args.file)
    if not isinstance(raw, dict):
        raise GWError("invalid-file", "expected one entry object")
    extra = set(raw) - {"trait", "key", "preset", "qualifier", "not"}
    if extra:
        raise GWError("invalid-file", f"unknown fields: {', '.join(sorted(extra))}")
    trait, key, preset = raw.get("trait"), raw.get("key"), raw.get("preset")
    qualifier = raw.get("qualifier") or {}
    negated = raw.get("not", False)
    if not isinstance(trait, str) or not isinstance(key, str) or not key.strip():
        raise GWError("invalid-file", "a stated entry needs a trait and an observation key")
    if (preset is not None and not isinstance(preset, str)) or not isinstance(qualifier, dict) \
            or not isinstance(negated, bool):
        raise GWError("invalid-file", "preset, qualifier or not has the wrong type")
    sections = load_sections(profile)
    presets = load_presets(profile)
    if preset is not None and preset not in _preset_ids(presets):
        raise GWError("not-found", f"no preset {preset!r} in presets.md")
    clean_q: Dict[str, str] = {}
    new_label: Optional[bool] = None
    similar: List[str] = []
    for k, v in qualifier.items():
        if k not in QUALIFIER_KEYS or not isinstance(v, str) or not v.strip():
            raise GWError("invalid-file", f"qualifier {k!r} isn't genre, audience or register")
        if (k == "register" and v not in REGISTERS) or (k == "audience" and v not in AUDIENCES):
            raise GWError("invalid-file", f"qualifier {k} can't be {v!r}")
        if k == "genre" and "audience" in qualifier:
            raise GWError("invalid-file", "a stated rule takes a genre or an audience qualifier, not both")
        if k == "genre":
            labels = labels_in_use(profile, sections, load_samples(profile), presets)
            v, new_label = map_label(v, labels)
            similar = [lb for lb in labels if normalize_label(lb) != normalize_label(v) and shares_word(lb, v)]
        clean_q[k] = v
    key = norm_key(key.strip())
    entry: Entry = {"trait": trait.strip(), "kind": "stated", "key": key, "evidence": 1, "sources": []}
    if clean_q:
        entry["qualifier"] = clean_q
    entry["at"] = now()
    if negated:
        entry["negated"] = True
    _check_entry(entry, "entry")

    section = BASE if preset is None else voice_md.section_for_preset(preset)
    fam = family(entry)
    kept: List[Entry] = []
    replaced = 0
    for e in sections.get(section, []):
        if e["kind"] == "stated" and family(e) == fam and _same_qualifier(e, entry):
            replaced += 1
            continue
        kept.append(e)
    sections[section] = kept + [entry]
    all_rows = rows(sections)
    new_row = next(r for r in all_rows if r.entry is entry)
    overrides = [_describe(r) for r in all_rows
                 if r.entry is not entry and r.entry["kind"] == "stated" and family(r.entry) == fam
                 and narrowness(r) > narrowness(new_row) and _overlaps(r, new_row, presets)]
    store.write_text(profile, paths.VOICE, voice_md.dump(sections))
    _sync_avoid(profile, sections)
    store.commit(profile, f"State a voice rule: {_short(entry['trait'])}")
    scope: Dict[str, Any] = {"preset": preset, "qualifier": clean_q}
    if "genre" in clean_q:
        scope.update(genre_new=new_label, similar_labels=similar)
    emit({"scope": scope, "overrides": overrides, "replaced": replaced})


def _same_qualifier(a: Entry, b: Entry) -> bool:
    qa = a.get("qualifier") or {}
    qb = b.get("qualifier") or {}
    return set(qa) == set(qb) and all(_qual_value(k, qa[k]) == _qual_value(k, qb[k]) for k in qa)


def _short(text: str, limit: int = 60) -> str:
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def _key_matches(entry_key: Optional[str], key: str) -> bool:
    return entry_key is not None and norm_key(entry_key) == norm_key(key)


def forget(profile: Path, args: argparse.Namespace) -> None:
    key: Optional[str] = args.key
    trait: Optional[str] = args.trait
    if (key is None) == (trait is None):
        _bad_args("voice forget takes exactly one of --key or --trait")
    sections = load_sections(profile)
    removed = 0
    added_not = False
    stamp = now()
    for name in list(sections):
        kept: List[Entry] = []
        gone: List[Entry] = []
        for e in sections[name]:
            hit = _key_matches(e["key"], key) if key is not None else _norm_trait(e["trait"]) == _norm_trait(trait or "")
            (gone if hit else kept).append(e)
        removed += len(gone)
        for e in gone:
            if e["kind"] != "derived" or any(x.get("negated") and _suppresses(x, e) for x in kept):
                continue
            kept.append({"trait": e["trait"], "kind": "stated", "key": e["key"], "evidence": 1, "sources": [],
                         "at": stamp, "negated": True})
            added_not = True
        sections[name] = kept
    if not removed:
        raise GWError("not-found", "no voice entry matches")
    store.write_text(profile, paths.VOICE, voice_md.dump(sections))
    _sync_avoid(profile, sections)
    store.commit(profile, f"Forget a voice entry: {_short(key if key is not None else trait or '')}".replace("\n", " "))
    emit({"removed": removed, "not_entry": added_not})


def dump(profile: Path, args: argparse.Namespace) -> None:
    entries: List[Dict[str, Any]] = []
    for r in rows(load_sections(profile)):
        e = r.entry
        item: Dict[str, Any] = {"section": r.section, "preset": preset_of(r.section), "trait": e["trait"],
                                "kind": e["kind"], "key": e["key"], "evidence": e["evidence"],
                                "sources": e["sources"]}
        if "qualifier" in e:
            item["qualifier"] = e["qualifier"]
        if "at" in e:
            item["at"] = e["at"]
        if e.get("negated"):
            item["not"] = True
        entries.append(item)
    emit({"entries": entries})
