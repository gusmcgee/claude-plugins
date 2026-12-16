#!/usr/bin/env python3
"""Health check for a Markdown knowledge base.

The conventions in this skill name twelve ways a KB rots. Most of them are
detectable mechanically, and a rule nobody checks is a rule that stops being
true. This script checks them and prints one finding per problem.

Checks (E = error, W = warning):
  E manifest-disk    captured item with no --file, or a claimed file that is missing
  E index-stale      captured file never mentioned in CLAUDE.md or a declared INDEX.md. Deliberately
                     broad: it also covers docs the index generator skips. For "has a
                     real Index row", see index-gen/missing-row — a file linked from
                     prose elsewhere in the map passes this check but can still be
                     missing from the table.
  E connection-index connections/*.md with no row in connections/CONNECTIONS.md
  E links            dangling links/anchors (delegates to check_links.py)
  W orphan-doc       derived .md on disk that no manifest item points at
  W scaffold-todo    TODO markers left in CLAUDE.md / UPDATE-PLAYBOOK.md / SOURCES.md / id_scheme
  W sweep-date       a "Last full sweep:" date (or, before the first sweep, the scaffold
                     date) older than max_age days (default 30)
  W frontmatter      derived doc with no YAML frontmatter block
  W connection-form  connection file missing type: or naming fewer than two places
  W spine-missing    theme with >=3 connections that CLAUDE.md's spine never links
  W verify-cause     verification-log row that records an outcome but no cause
  W facts-cite       a "Project facts"-style bullet with no source citation
  W gap-stale        a known-upcoming entry not re-checked since the last sweep
  W connection-decay a connection citing a doc re-captured since anyone read it
  W version-missing  captured item with no version token, so diff can never see it change
  W map-size         the map is past ~40,000 characters, loaded on every turn
  W index-leftover   after a split, the map's old ## Index table that nothing maintains
  E index-gen        doc on disk with no Index row, or a row pointing at nothing
  W index-gen        Index row whose title/type/summary disagrees with the document
  W provenance       a doc's id/version/source/withdrawn frontmatter disagrees with the manifest
  W sources-row      a captured doc with no row in sources/SOURCES.md, or a row missing its id

Exit 0 clean, 1 if any error, 2 with --strict if any warning. Read-only.

Usage:
  kb_audit.py [ROOT] [--strict] [--max-age N] [--no-links] [--quiet] [--json]

ROOT defaults to the KB root found by walking up from cwd for sources/manifest.json.
Configure per project by adding an "audit" object to sources/manifest.json:
  "audit": {
    "content_dirs": ["units", "slides"],   # default: top-level dirs minus the non-content ones
    "ignore": ["resources/scratch.md"],    # paths exempt from orphan/frontmatter checks
    "map_file": "CLAUDE.md",               # where the facts, spine, sweep date and log live
    "max_age": 30                          # days before a sweep (or gap entry) is stale
  }
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote, unquote

# Layers that are KB-native or not corpus material: never expected in the manifest.
NON_CONTENT = {
    "sources", "connections", "my-work", "tools", "templates",
    ".git", ".claude", ".github", "node_modules", "__pycache__", ".venv",
}
TODO_RE = re.compile(r"\bTODO\b")
# A KB that documents its own scaffold marker shouldn't report itself: a `TODO`
# inside backticks is prose about the marker, never an unfinished skeleton, which
# writes TODO bare or quoted. Stripped before the scan rather than matched around.
CODE_SPAN_RE = re.compile(r"`[^`]*`")
VERIF_RE = re.compile(r"^#{2,3}\s*Verification log\s*$", re.MULTILINE | re.IGNORECASE)
INDEX_SECTION_RE = re.compile(r"^##\s+Index\s*$", re.MULTILINE)
# Any "<Something> facts" heading: Project/Key facts, but also a course KB's "Course facts"
# or a legal KB's "Case facts". The crib sheet gets named after the corpus, not the tool.
FACTS_RE = re.compile(
    r"^#{2,3}\s*(?:[A-Za-z][\w-]*\s+){0,3}facts\b[^\n]*$", re.MULTILINE | re.IGNORECASE
)
# A citation is *(Document → Section)*, a link into the corpus, or an explicit
# statement that the fact is KB-native (a user decision, not a corpus claim).
# Lazy matches, not [^)]*, so a section like "12-101(a)" or "(c)" can sit inside.
CITE_RE = re.compile(
    r"[*_]\(.*?(?:→|->|>).*?\)[*_]"
    r"|\]\((?!https?:)[^)]+\)"
    r"|[*_]\(.*?(?:KB-native|user, \d{4}-\d{2}-\d{2}).*?\)[*_]"
)
NEXT_H2_RE = re.compile(r"^#{2}\s", re.MULTILINE)
SWEEP_RE = re.compile(r"Last full sweep:\s*(\d{4}-\d{2}-\d{2})")
FRONTMATTER_RE = re.compile(r"\A---\s*$", re.MULTILINE)
THEMES_RE = re.compile(r"^themes:\s*\[(.*?)\]", re.MULTILINE)
TYPE_RE = re.compile(r"^type:\s*(\S+)", re.MULTILINE)
MD_LINK_RE = re.compile(r'''(?<!\!)\[[^\]]*\]\(\s*(<[^>]+>|(?:[^()\s]|\([^()\s]*\))+)(?:\s+"[^"]*")?\s*\)''')


def md_links(text: str) -> list[str]:
    """Link targets in text, with any <...> wrapping removed."""
    return [t.strip("<>") for t in MD_LINK_RE.findall(text)]
SKIP_FILE_RE = re.compile(r"^TEMPLATE-")


def files_of(item: dict) -> list[str]:
    """Every derived path an item claims: the primary "file" plus any "also"."""
    out = [item["file"]] if item.get("file") else []
    out += [f for f in (item.get("also") or []) if f]
    return out


class Findings:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str]] = []

    def add(self, sev: str, check: str, msg: str) -> None:
        self.rows.append((sev, check, msg))

    def errors(self) -> int:
        return sum(1 for s, _, _ in self.rows if s == "E")

    def warnings(self) -> int:
        return sum(1 for s, _, _ in self.rows if s == "W")


def find_root(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    start = Path.cwd()
    for d in [start, *start.parents]:
        if (d / "sources" / "manifest.json").exists():
            return d
    print("No sources/manifest.json found walking up from cwd. Pass ROOT.", file=sys.stderr)
    raise SystemExit(2)


def load_manifest(root: Path) -> dict:
    with open(root / "sources" / "manifest.json", encoding="utf-8") as f:
        return json.load(f)


def audit_cfg(data: dict) -> dict:
    return data.get("audit") or {}


def same_name(a: str, b: str) -> bool:
    """A citation shortens or extends a title, but "Lecture 1" isn't "Lecture 12"."""
    return bool(a and b) and any(re.search(r"(?<!\w)" + re.escape(x) + r"(?!\w)", y)
                                 for x, y in ((a, b), (b, a)))


def content_dirs(root: Path, cfg: dict) -> list[Path]:
    if cfg.get("content_dirs"):
        return [root / d for d in cfg["content_dirs"] if (root / d).is_dir()]
    return [
        d for d in sorted(root.iterdir())
        if d.is_dir() and d.name not in NON_CONTENT and not d.name.startswith(".")
    ]


def derived_docs(root: Path, cfg: dict) -> list[Path]:
    ignore = {(root / p).resolve() for p in cfg.get("ignore", [])}
    # A declared index file (papers/INDEX.md) sits in a content folder but is the
    # KB's own table, not a document to capture or index.
    ignore |= {(root / i["file"]).resolve() for i in cfg.get("indexes") or [] if i.get("file")}
    out: list[Path] = []
    for d in content_dirs(root, cfg):
        for p in sorted(d.rglob("*.md")):
            if p.resolve() in ignore or SKIP_FILE_RE.match(p.name):
                continue
            out.append(p)
    return out


def check_manifest_disk(root: Path, data: dict, f: Findings) -> None:
    for i in data.get("items", []):
        if i.get("status") != "captured":
            continue
        paths = files_of(i)
        who = f"id={i.get('id')} ({i.get('name', '')})"
        if not paths:
            f.add("E", "manifest-disk", f"{who} is captured but records no file")
        for rel in paths:
            if not (root / rel).exists():
                f.add("E", "manifest-disk", f"{who} -> {rel} (file missing)")


def index_files(root: Path, cfg: dict) -> list[Path]:
    """Every file that holds index rows: the map, plus any `audit.indexes` targets.

    A corpus past ~100 docs splits its rows into per-folder INDEX.md files. Checking
    only `map_file` then reports every one of them as unindexed, so the documented
    growth path would look like a broken KB.
    """
    out = [root / (cfg.get("map_file") or "CLAUDE.md")]
    for spec in cfg.get("indexes") or []:
        p = root / (spec.get("file") or cfg.get("map_file") or "CLAUDE.md")
        if p not in out:
            out.append(p)
    return out


def check_index(root: Path, data: dict, cfg: dict, f: Findings) -> None:
    files = index_files(root, cfg)
    if not files[0].exists():
        f.add("E", "index-stale", f"{files[0].name} not found — the KB has no map")
        return
    text = "\n".join(p.read_text(encoding="utf-8") for p in files if p.exists())

    # Where a generated index owns a document, `index-gen` reports a missing row in
    # richer terms, so reporting it twice is noise. index-stale keeps the cases
    # index-gen cannot see: captured files outside the content dirs entirely.
    generated = bool(cfg.get("indexes")) or bool(INDEX_SECTION_RE.search(text))
    covered = {str(p.relative_to(root)) for p in derived_docs(root, cfg)} if generated else set()

    for i in data.get("items", []):
        if i.get("status") != "captured":
            continue
        for rel in files_of(i):
            if not (root / rel).exists() or rel in text or rel in covered:
                continue
            where = files[0].name if len(files) == 1 else f"any of {len(files)} index files"
            f.add(
                "E", "index-stale",
                f"{rel} is captured but never appears in {where} "
                f"(id={i.get('id')}) — add its folder to audit.content_dirs, then run kb_index.py --apply",
            )


def fm_fields(p: Path) -> dict[str, str]:
    """Flat `key: value` frontmatter, quotes and trailing comments removed."""
    text = p.read_text(encoding="utf-8", errors="replace")
    end = text.find("\n---", 3)
    if not text.startswith("---") or end == -1:
        return {}
    out: dict[str, str] = {}
    for line in text[3:end].splitlines():
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not m:
            continue
        v = m.group(2).strip()
        q = re.match(r'^"((?:[^"\\]|\\.)*)"|^\'([^\']*)\'', v)
        # A real ETag is quoted, so its YAML double-quoted form escapes the quotes.
        out[m.group(1)] = (re.sub(r'\\(.)', r'\1', q.group(1)) if q.group(1) is not None
                           else q.group(2)) if q \
            else re.sub(r"\s+#.*$", "", v)
    return out


def check_provenance(root: Path, data: dict, f: Findings) -> None:
    """A doc's id/version/source/withdrawn frontmatter repeats the manifest, and goes
    stale on every rename or re-capture unless something compares them."""
    claims: dict[str, list[dict]] = {}
    for i in data.get("items", []):
        if i.get("status") == "captured":
            for rel in files_of(i):
                claims.setdefault(rel, []).append(i)
    srcs = root / "sources" / "SOURCES.md"
    listed = srcs.read_text(encoding="utf-8", errors="replace") if srcs.exists() else None
    for rel, items in sorted(claims.items()):
        p = root / rel
        if not p.is_file():
            continue
        fm = fm_fields(p)
        real = {k: v for k, v in fm.items() if v and "TODO" not in v}
        ids = {str(i["id"]) for i in items}
        if "id" in real and real["id"] not in ids:
            f.add("W", "provenance", f"{rel} says id: {real['id']!r}, but the manifest "
                  f"has {', '.join(sorted(ids))} — update the doc's frontmatter")
        stored = items[0].get("version")
        if len(items) == 1 and "version" in real and stored and real["version"] != stored:
            f.add("W", "provenance", f"{rel} says version: {real['version']!r}, but the "
                  f"manifest has {stored!r} — update the doc's frontmatter")
        if all(i.get("withdrawn") for i in items) and "withdrawn" not in fm:
            f.add("W", "provenance", f"{rel}: its source is withdrawn — add `withdrawn:` "
                  "and start `covers:` with \"Withdrawn:\" (playbook Step 2)")
        src = real.get("source", "")
        if src.startswith("sources/") and not (root / src).exists():
            f.add("W", "provenance", f"{rel} says source: {src!r}, which doesn't exist")
        if listed is not None:
            # Whole names only: meeting-notes.md's row isn't notes.md's.
            names = {Path(rel).name, quote(Path(rel).name)}
            rows = [ln for ln in listed.splitlines()
                    if any(re.search(rf"(?<![\w.-]){re.escape(n)}(?![\w.-])", ln) for n in names)]
            if not rows:
                f.add("W", "sources-row", f"{rel} has no row in sources/SOURCES.md")
            # A table cell escapes "|" as "\|", and a path id may hold one.
            elif not any(v in ln for ln in rows for i in ids
                         for v in (i, quote(i), i.replace("|", "\\|"))):
                f.add("W", "sources-row", f"{rel}'s row in sources/SOURCES.md doesn't name its "
                      f"source id ({', '.join(sorted(ids))}) — a rename left it behind?")


def check_orphans(root: Path, data: dict, cfg: dict, f: Findings) -> None:
    # A skipped id (renamed or replaced) no longer vouches for the doc it once claimed.
    claimed = {rel for i in data.get("items", []) if i.get("status") != "skip"
               for rel in files_of(i)}
    # Folders of KB-written docs (research notes, memos) have no source to claim them.
    native = [d.strip("/") + "/" for d in cfg.get("native") or []]
    for p in derived_docs(root, cfg):
        rel = str(p.relative_to(root))
        if rel not in claimed and not rel.startswith(tuple(native)):
            f.add(
                "W", "orphan-doc",
                f"{rel} is not pointed at by any manifest item — "
                "record it (manifest.py status), or list its folder in audit.native if the "
                "KB writes these docs itself",
            )


def check_frontmatter(root: Path, cfg: dict, f: Findings) -> None:
    for p in derived_docs(root, cfg):
        head = p.read_text(encoding="utf-8")[:400]
        if not head.startswith("---"):
            f.add("W", "frontmatter", f"{p.relative_to(root)} has no YAML frontmatter (provenance)")


def check_todos(root: Path, data: dict, cfg: dict, f: Findings) -> None:
    extra = [str(p.relative_to(root)) for p in index_files(root, cfg)[1:]]
    for name in (cfg.get("map_file") or "CLAUDE.md", "UPDATE-PLAYBOOK.md",
                 "sources/SOURCES.md", *extra):
        p = root / name
        if not p.exists():
            f.add("W", "scaffold-todo", f"{name} is missing")
            continue
        hits = [
            n for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
            if TODO_RE.search(CODE_SPAN_RE.sub("", line))
        ]
        if hits:
            shown = ", ".join(str(h) for h in hits[:6]) + (" …" if len(hits) > 6 else "")
            f.add("W", "scaffold-todo", f"{name} still has {len(hits)} TODO marker(s) at line(s) {shown}")
    if TODO_RE.search(str(data.get("id_scheme", ""))):
        f.add("W", "scaffold-todo", "manifest id_scheme is still a TODO — decide the stable id")
    for field, why in (
        ("source_scheme", "what kind of source this is (drive/git/http/file/doi/api)"),
        ("version_token", "the source-native token that changes when the source changes"),
    ):
        if field in data and TODO_RE.search(str(data.get(field, ""))):
            f.add("W", "scaffold-todo", f"manifest {field} is still a TODO — decide {why}")


def check_sweep_date(root: Path, cfg: dict, max_age: int, f: Findings) -> None:
    p = root / (cfg.get("map_file") or "CLAUDE.md")
    if not p.exists():
        return
    text = p.read_text(encoding="utf-8")
    m = SWEEP_RE.search(text)
    if not m:
        fresh = re.search(r"Last full sweep:\s*none yet(?:\s*\(scaffolded (\d{4}-\d{2}-\d{2})\))?",
                          text)
        if fresh:
            # Ages like a dated line from the day the KB was made: a new KB fed one item
            # at a time is fine, one that has gone max_age days without a sweep isn't.
            if not fresh.group(1):
                # A map from before the scaffold date was written: nothing to age it by.
                f.add("W", "sweep-date", f"no full sweep yet and no scaffold date in {p.name} — "
                      "write `(scaffolded YYYY-MM-DD)` after 'none yet', or date the line once "
                      "a sweep has triaged every id")
                return
            try:
                made = datetime.strptime(fresh.group(1), "%Y-%m-%d").date()
            except ValueError:
                f.add("W", "sweep-date", f"unparseable scaffold date {fresh.group(1)!r}")
                return
            age = (date.today() - made).days
            if age > max_age:
                f.add("W", "sweep-date", f"no full sweep in the {age} days since this KB was "
                      "scaffolded — run an update")
            return
        f.add("W", "sweep-date", f"no 'Last full sweep: YYYY-MM-DD' line in {p.name}")
        return
    try:
        swept = datetime.strptime(m.group(1), "%Y-%m-%d").date()
    except ValueError:
        f.add("W", "sweep-date", f"unparseable sweep date {m.group(1)!r}")
        return
    age = (date.today() - swept).days
    if age > max_age:
        f.add("W", "sweep-date", f"last full sweep was {age} days ago ({swept}) — run an update")


def check_gap_freshness(root: Path, data: dict, cfg: dict, max_age: int, f: Findings) -> None:
    """A known-upcoming entry nobody has re-read since the last sweep.

    Anti-drift rule 1 says prose gap lists drift, and this was the one rule with no
    check behind it — which is exactly how it failed in practice: a sweep captured
    four of the things the gap list was still telling the next sweep to go find, and
    the audit stayed clean the whole time, because "not captured yet" is a sentence
    that reads just as true the day after it stops being true.

    Semantics can't be inferred from the prose, so the obligation is dated instead:
    every entry carries `checked`, a sweep re-affirms them with
    `manifest.py upcoming touch` (or removes the ones it just resolved), and an entry
    older than the sweep that followed it is reported. The question becomes "did
    anyone look?", which is answerable.
    """
    rows = data.get("known_upcoming") or []
    if not rows:
        return
    mp = root / (cfg.get("map_file") or "CLAUDE.md")
    swept = None
    if mp.exists():
        m = SWEEP_RE.search(mp.read_text(encoding="utf-8"))
        if m:
            try:
                swept = datetime.strptime(m.group(1), "%Y-%m-%d").date()
            except ValueError:
                swept = None

    for e in rows:
        text = e if isinstance(e, str) else (e.get("text") or "")
        stamp = "" if isinstance(e, str) else (e.get("checked") or "")
        label = text[:70]
        if not stamp:
            f.add(
                "W", "gap-stale",
                f"known-upcoming “{label}” has never been re-checked — confirm it is still "
                "true (`manifest.py upcoming touch`) or remove it",
            )
            continue
        try:
            checked = datetime.strptime(stamp, "%Y-%m-%d").date()
        except ValueError:
            f.add("W", "gap-stale", f"known-upcoming “{label}” has unparseable checked date {stamp!r}")
            continue
        if swept and checked < swept:
            f.add(
                "W", "gap-stale",
                f"known-upcoming “{label}” was last re-checked {checked}, before the "
                f"{swept} sweep — that sweep may already have captured it",
            )
        elif (date.today() - checked).days > max_age:
            f.add(
                "W", "gap-stale",
                f"known-upcoming “{label}” unverified for {(date.today() - checked).days} days",
            )


def check_connections(root: Path, cfg: dict, f: Findings) -> None:
    cdir = root / "connections"
    index = cdir / "CONNECTIONS.md"
    if not cdir.is_dir():
        return
    index_text = index.read_text(encoding="utf-8") if index.exists() else ""
    if not index.exists():
        f.add("E", "connection-index", "connections/CONNECTIONS.md is missing")

    map_path = root / (cfg.get("map_file") or "CLAUDE.md")
    map_text = map_path.read_text(encoding="utf-8") if map_path.exists() else ""
    themes: dict[str, list[str]] = {}

    linked = {Path(t.split("#")[0]).name for t in md_links(index_text)}
    cells = {c.strip().strip("`*") for line in index_text.splitlines() if line.startswith("|")
             for c in line.strip("|").split("|")}
    for p in sorted(cdir.glob("*.md")):
        if p.name == "CONNECTIONS.md" or SKIP_FILE_RE.match(p.name):
            continue
        text = p.read_text(encoding="utf-8")
        # A row means a link to the file or a cell naming it, not the stem turning up
        # inside some other connection's name.
        if p.name not in linked and p.stem not in cells and p.name not in cells:
            f.add("E", "connection-index", f"connections/{p.name} has no row in CONNECTIONS.md")
        if not TYPE_RE.search(text):
            f.add("W", "connection-form", f"connections/{p.name} has no `type:` in frontmatter")
        # Two sections of one document are two endpoints, so count anchors, not files.
        endpoints = {t for t in md_links(text) if t.split("#")[0].endswith(".md")}
        if len(endpoints) < 2:
            f.add(
                "W", "connection-form",
                f"connections/{p.name} links {len(endpoints)} place(s) — "
                "a connection names two endpoints (two documents, or two sections of one)",
            )
        tm = THEMES_RE.search(text)
        if tm:
            for t in (x.strip().strip("'\"") for x in tm.group(1).split(",")):
                if t:
                    themes.setdefault(t, []).append(p.name)

    for theme, files in sorted(themes.items()):
        if len(files) < 3:
            continue
        if not any(fn in map_text for fn in files):
            f.add(
                "W", "spine-missing",
                f"theme '{theme}' has {len(files)} connections but no spine line in "
                f"{(cfg.get('map_file') or 'CLAUDE.md')} — it has earned one",
            )


def check_connection_decay(root: Path, data: dict, cfg: dict, f: Findings) -> None:
    """Connections citing a doc that has been re-captured since anyone read them.

    connections/ is the only layer that can't be regenerated, and re-converting a
    changed source deliberately doesn't touch it. The cost of that safety is this:
    a `contrasts` resting on a distinction the source has since dropped goes on
    asserting itself with both of its links resolving perfectly, so neither the link
    checker nor anything else notices. A claim can rot without breaking.

    Semantics aren't checkable, so the obligation is dated, exactly as with
    known-upcoming entries: `manifest.py status ID captured` on an already-captured
    item stamps `recaptured`, and `manifest.py reviewed ID` clears it once the
    connections have actually been re-read.
    """
    # Native docs (a person sheet, reading notes, a memo) quote sources the same way
    # connections do, and rot the same way.
    readers = [p for p in sorted((root / "connections").glob("*.md")) if p.name != "CONNECTIONS.md"]
    for d in cfg.get("native") or []:
        readers += sorted((root / d.strip("/")).rglob("*.md"))
    if not readers:
        return
    # Several ids can claim one doc (a chat channel's days); name them all at once.
    pending: dict[str, list[tuple[str, str]]] = {}
    for i in data.get("items", []):
        if i.get("recaptured"):
            for rel in files_of(i):
                pending.setdefault(rel, []).append((str(i.get("id")), i["recaptured"]))
    if not pending:
        return
    for p in readers:
        text = p.read_text(encoding="utf-8")
        # Resolve each link to a KB path: two folders can each hold an 01-intro.md,
        # so a bare filename match flags connections that cite the other one.
        cited = set()
        for target in md_links(text):
            target = unquote(target.split("#")[0].strip())
            if not target or "://" in target:
                continue
            try:
                cited.add(str((p.parent / target).resolve().relative_to(root.resolve())))
            except ValueError:
                continue
        for rel, stamps in pending.items():
            if str(Path(rel)) not in cited:
                continue
            ids = " ".join(ident for ident, _ in stamps)
            f.add(
                "W", "connection-decay",
                f"{p.relative_to(root)} cites {rel}, re-captured {max(w for _, w in stamps)} "
                f"(id={ids}) — re-read the claim (the links still resolve either way), then "
                f"`manifest.py reviewed` each id",
            )


def check_versions(data: dict, f: Findings) -> None:
    """A captured item with no version token is invisible to `manifest.py diff`'s
    drift check forever, so a source that changes never shows up as stale."""
    scheme = str(data.get("source_scheme") or "")
    if not scheme or TODO_RE.search(scheme):
        return
    missing = [str(i["id"]) for i in data.get("items", [])
               if i.get("status") == "captured" and not i.get("version")]
    if missing:
        shown = ", ".join(missing[:5]) + (" …" if len(missing) > 5 else "")
        f.add("W", "version-missing",
              f"{len(missing)} captured item(s) with no version token ({shown}) — "
              "`manifest.py status ID captured --version TOKEN`")


MAP_LIMIT = 40_000


def check_map_size(root: Path, cfg: dict, f: Findings) -> None:
    """The map is loaded on every turn, so its size is a cost paid every turn."""
    p = root / (cfg.get("map_file") or "CLAUDE.md")
    if p.exists() and (n := len(p.read_text(encoding="utf-8"))) > MAP_LIMIT:
        f.add("W", "map-size",
              f"{p.name} is {n:,} characters, loaded on every turn — split the index into "
              "per-folder INDEX.md files: one audit.indexes entry per file, each with its dirs")


def check_leftover_index(root: Path, cfg: dict, f: Findings) -> None:
    """After a split into declared indexes, the map's old `## Index` rows are no
    longer generated or checked, and go stale without anything saying so."""
    specs = cfg.get("indexes") or [{"section": "Index"}]
    map_name = cfg.get("map_file") or "CLAUDE.md"
    p = root / map_name
    if not p.exists():
        return
    declared = {s.get("section") or "Index" for s in specs if (s.get("file") or map_name) == map_name}
    text = p.read_text(encoding="utf-8")
    for m in re.finditer(r"^##\s+(.+?)\s*$", text, re.MULTILINE):
        heading = m.group(1)
        if heading in declared:
            continue
        body = NEXT_H2_RE.split(text[m.end():], maxsplit=1)[0]
        header = next((ln for ln in body.splitlines() if ln.strip().startswith("|")), "")
        # A section named as an index (the same rule kb_index adopts by) whose table still
        # names docs, by link or bare path. Links to INDEX.md files are a pointer list.
        docs = [x.split("#")[0] for x in md_links(body)]
        if header:
            docs += re.findall(r"\|\s*`?([^|`\s]+\.md)(?:#[^|`\s]*)?`?\s*(?=\|)", body)
        if re.search(r"index", heading, re.IGNORECASE) and any(
                d.endswith(".md") and not d.endswith("INDEX.md") for d in docs):
            f.add("W", "index-leftover",
                  f"{map_name} still has a '## {heading}' table, but nothing generates "
                  "it — replace it with a short list pointing at where the index "
                  "now lives")


def check_verification_log(root: Path, cfg: dict, f: Findings) -> None:
    """A verification-log row without a cause is a war story, not machinery.

    The individual miss is trivia; the *cause* is the reusable part and the easiest
    to skip, which is exactly why it gets checked. A KB with no verification log at
    all is not a finding — it may not have verified anything yet.
    """
    p = root / (cfg.get("map_file") or "CLAUDE.md")
    if not p.exists():
        return
    text = p.read_text(encoding="utf-8")
    m = VERIF_RE.search(text)
    if not m:
        return
    section = text[m.end():]
    nxt = NEXT_H2_RE.search(section)
    if nxt:
        section = section[: nxt.start()]

    cause_col: int | None = None
    claim_col = 1
    for line in section.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if cells and set("".join(cells)) <= set("-: "):
            continue  # separator row
        if cause_col is None:  # header row
            lower = [c.lower() for c in cells]
            cause_col = lower.index("cause") if "cause" in lower else len(cells) - 1
            if "claim" in lower:
                claim_col = lower.index("claim")
            continue
        if not any(cells):
            continue  # empty placeholder row from the scaffold
        cause = cells[cause_col] if cause_col < len(cells) else ""
        if not cause or TODO_RE.search(cause):
            claim = (cells[claim_col] if claim_col < len(cells) else "") or next(
                (c for c in cells if c), ""
            )
            f.add(
                "W", "verify-cause",
                f"verification-log row \u201c{claim[:70]}\u201d records no cause — "
                "the cause is the part that transfers to the next miss",
            )


def check_facts_citations(root: Path, data: dict, cfg: dict, f: Findings) -> None:
    """Every fact in the map's facts section names where it came from.

    This section is read *instead of* the corpus — it short-circuits retrieval — so
    an uncited fact that silently stops being true is unfalsifiable without
    re-reading everything. Same rule the answers follow, applied to the crib sheet.
    A bullet may also cite KB-native provenance (the user, a decision) as long as it
    says so; what is not allowed is nothing at all.
    """
    p = root / (cfg.get("map_file") or "CLAUDE.md")
    if not p.exists():
        return
    text = p.read_text(encoding="utf-8")
    sections = []
    for m in FACTS_RE.finditer(text):
        rest = text[m.end():]
        nxt = NEXT_H2_RE.search(rest)
        sections.append(rest[: nxt.start()] if nxt else rest)
    if not sections:
        return
    section = "\n".join(sections)

    # A bullet is its "- " line plus the indented continuation lines under it.
    bullets: list[list[str]] = []
    for line in section.splitlines():
        if re.match(r"^\s*[-*]\s", line):
            depth = len(line) - len(line.lstrip())
            if depth == 0 or not bullets:
                bullets.append([line])
            else:
                bullets[-1].append(line)  # sub-bullet: cited as part of its parent
        elif bullets and line.startswith((" ", "\t")) and line.strip():
            bullets[-1].append(line)
        elif not line.strip():
            continue
    # The facts are read instead of the corpus, so a re-captured source they cite needs
    # the same re-check a connection gets. They cite by title as often as by link.
    stamped: dict[str, list[tuple[str, str]]] = {}
    for i in data.get("items", []):
        if i.get("recaptured"):
            for rel in files_of(i):
                if (root / rel).is_file():
                    stamped.setdefault(rel, []).append((str(i["id"]), i["recaptured"]))
    titles = {rel: {v.lower() for k, v in fm_fields(root / rel).items()
                    if k in ("title", "short_title") and v} for rel in stamped}
    for b in bullets:
        blob = " ".join(b)
        cited_titles = {c.strip().lower() for c in re.findall(r"[*_]\((.*?)\s*(?:→|->|>)", blob)}
        linked = {str(Path(unquote(t.split("#")[0])).as_posix()) for t in md_links(blob)}
        for rel, stamps in stamped.items():
            if rel in linked or any(same_name(c, t) for t in titles[rel] | {Path(rel).stem}
                                    for c in cited_titles):
                label = re.sub(r"^\s*[-*]\s*", "", b[0]).strip()
                f.add("W", "connection-decay",
                      f"fact \u201c{label[:60]}\u201d cites {rel}, re-captured "
                      f"{max(w for _, w in stamps)} — re-check it, then `manifest.py reviewed` "
                      f"{' '.join(i for i, _ in stamps)}")
        if CITE_RE.search(blob):
            continue
        label = re.sub(r"^\s*[-*]\s*", "", b[0]).strip()
        f.add(
            "W", "facts-cite",
            f"fact \u201c{label[:70]}\u201d cites nothing — name the document + section it "
            "came from, or say plainly that it is KB-native",
        )


def _sibling_script(root: Path, name: str) -> Path | None:
    """A helper script, preferring the KB's own copy over the skill's."""
    for cand in (root / "tools" / name, root / "tools" / name.replace("_", "-"),
                 Path(__file__).resolve().parent / name):
        if cand.exists():
            return cand
    return None


def check_generated_index(root: Path, f: Findings) -> None:
    """Delegate the Index/disk comparison to kb_index.py, which owns that format.

    Severity follows who can still be misled: a row pointing at nothing, or a
    document the index never mentions, makes the map lie about what exists — error.
    A title or summary that disagrees with its document is a warning: the file is
    findable, the description is just stale.
    """
    script = _sibling_script(root, "kb_index.py")
    if script is None:
        return  # KB predates kb_index; kb_sync.py will add it
    try:
        r = subprocess.run(
            [sys.executable, str(script), str(root), "--json"],
            capture_output=True, text=True, timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as e:  # pragma: no cover
        f.add("W", "index-gen", f"could not run {script.name}: {e}")
        return
    if r.returncode == 2:  # no Index section / no map file — other checks cover that
        return
    try:
        data = json.loads(r.stdout or "{}")
    except json.JSONDecodeError:
        f.add("W", "index-gen", f"{script.name} produced no usable output")
        return
    # A missing section hides every document it should list: the coverage check
    # counts them as covered, and there's no table to report rows against.
    hard = {"missing-row", "dead-row", "dead-summary", "unindexed-doc", "missing-section"}
    for item in data.get("findings", []):
        sev = "E" if item.get("kind") in hard else "W"
        f.add(sev, "index-gen", f"{item.get('path')}: {item.get('kind')} — {item.get('why')}")


def check_links(root: Path, f: Findings) -> None:
    script = Path(__file__).resolve().parent / "check_links.py"
    local = root / "tools" / "check_links.py"
    hyphen = root / "tools" / "check-links.py"
    for cand in (local, hyphen, script):
        if cand.exists():
            script = cand
            break
    try:
        r = subprocess.run(
            [sys.executable, str(script), str(root)], capture_output=True, text=True, timeout=120
        )
    except (OSError, subprocess.SubprocessError) as e:  # pragma: no cover
        f.add("W", "links", f"could not run {script.name}: {e}")
        return
    if r.returncode != 0:
        for line in r.stdout.splitlines():
            line = line.strip()
            if line and not line.startswith("Dangling links"):
                f.add("E", "links", line)


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("root", nargs="?", help="KB root (default: search upward for sources/manifest.json)")
    p.add_argument("--strict", action="store_true", help="exit non-zero on warnings too")
    p.add_argument("--max-age", type=int,
                   help="days before a sweep is stale (default: audit.max_age, else 30)")
    p.add_argument("--no-links", action="store_true", help="skip the link checker")
    p.add_argument("--quiet", action="store_true", help="print only the summary line")
    p.add_argument("--json", action="store_true", help="emit findings as JSON")
    args = p.parse_args()

    root = find_root(args.root)
    data = load_manifest(root)
    cfg = audit_cfg(data)
    f = Findings()

    check_manifest_disk(root, data, f)
    check_index(root, data, cfg, f)
    check_orphans(root, data, cfg, f)
    check_provenance(root, data, f)
    check_frontmatter(root, cfg, f)
    check_todos(root, data, cfg, f)
    max_age = args.max_age if args.max_age is not None else int(cfg.get("max_age", 30))
    check_sweep_date(root, cfg, max_age, f)
    check_gap_freshness(root, data, cfg, max_age, f)
    check_connections(root, cfg, f)
    check_connection_decay(root, data, cfg, f)
    check_verification_log(root, cfg, f)
    check_versions(data, f)
    check_leftover_index(root, cfg, f)
    check_map_size(root, cfg, f)
    check_facts_citations(root, data, cfg, f)
    check_generated_index(root, f)
    if not args.no_links:
        check_links(root, f)

    counts: dict[str, int] = {}
    for i in data.get("items", []):
        counts[i.get("status", "?")] = counts.get(i.get("status", "?"), 0) + 1

    if args.json:
        print(json.dumps({
            "root": str(root),
            "errors": f.errors(),
            "warnings": f.warnings(),
            "manifest": counts,
            "findings": [
                {"severity": sev, "check": check, "message": msg} for sev, check, msg in f.rows
            ],
        }, indent=2))
        if f.errors():
            return 1
        return 2 if (args.strict and f.warnings()) else 0

    if not args.quiet:
        if f.rows:
            order = {"E": 0, "W": 1}
            by_check: dict[str, list[tuple[str, str]]] = {}
            for sev, check, msg in f.rows:
                by_check.setdefault(check, []).append((sev, msg))
            # A group is as severe as its worst row, so an error never hides under a W heading.
            worst = {c: min((s for s, _ in rows), key=order.__getitem__)
                     for c, rows in by_check.items()}
            for check in sorted(by_check, key=lambda c: (order[worst[c]], c)):
                rows = sorted(by_check[check], key=lambda r: order[r[0]])
                print(f"\n{worst[check]}  {check}  ({len(rows)})")
                for sev, msg in rows:
                    mark = "E " if sev == "E" and worst[check] == "E" and len(rows) > 1 else ""
                    print(f"     {mark}{msg}")
            print()
        else:
            print("No findings.\n")

    tally = "  ".join(f"{k}={v}" for k, v in sorted(counts.items())) or "empty"
    # The stale queue is work, not a defect, so it isn't a finding; still, a clean audit
    # shouldn't read as "nothing to do" while it waits.
    if stale := sum(1 for i in data.get("items", []) if i.get("stale")):
        tally += f"  stale={stale} (manifest.py pending)"
    print(f"{root.name}: {f.errors()} error(s), {f.warnings()} warning(s)  |  manifest: {tally}")
    if f.errors():
        return 1
    if args.strict and f.warnings():
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
