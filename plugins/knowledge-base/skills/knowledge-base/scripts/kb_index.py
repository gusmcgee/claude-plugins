#!/usr/bin/env python3
"""Generate a KB's index tables from the documents themselves.

The index is the retrieval surface: it decides which file gets opened, so a row
that lies costs an answer. Hand-maintained, it is correct the day it is written
and silently wrong after the next capture somebody half-finishes. Three of its
columns are already in the documents -- title, type, path -- so they should be
read, not retyped. Only the "covers" summary is genuinely written by a human, and
it belongs in the document it describes (frontmatter `covers:`), not in a table
across the repo from it.

  kb_index.py                # report drift between the tables and the files (exit 1 if any)
  kb_index.py --apply        # rewrite the tables from the documents
  kb_index.py --json         # machine-readable findings

The principle is narrower than "one generated table", which is what it was
mistaken for:

    Nothing in an index may be a fact that exists ONLY in the index.

Generation is how that is guaranteed for title/type/path/covers. It says nothing
about how many tables there are or what they are keyed by. A corpus whose
documents come in different shapes -- readings numbered by unit, decks and
quizzes keyed by week -- is honestly indexed by several tables with different key
columns, and forcing it into one flat table does not make it more correct, only
less readable. So an index is configurable: see `audit.indexes` below. What is
NOT configurable is that every row comes from a document, and every document
lands in exactly one index.

Drift means any of:
  missing-row    a derived doc on disk with no row in the table
  dead-row       a row pointing at a file that isn't there
  title-drift    the row's title is not the document's `title:`
  type-drift     the row's type is not the document's `type:`
  covers-drift   the row's summary is not the document's `covers:`
  covers-in-table  the summary exists only in the table — move it into the document
  no-covers      a row whose summary is empty or still a TODO
  no-key         a row in a keyed index whose document lacks that frontmatter field
  unparsed-row   a row in an existing table that no path could be read out of — `--apply`
                 refuses while one exists (`--force` overrides)
  unindexed-doc  a derived doc no configured index covers

The row's label is the document's `title:`, or its `short_title:` when the full name
is too long to scan in a table. Either way the document owns it.

`covers:` in frontmatter wins over whatever the table says -- that is the point of
moving it there. A document with no `covers:` keeps the prose already in the table,
so adopting this on an existing KB loses nothing; run `--apply`, then move the
summaries into the documents at whatever pace suits.

**Reading an existing table is header-driven, not positional.** This matters
entirely for adoption: a hand-written index is rarely in this tool's column order,
and a positional read of `| Week | File | Notes |` silently yields the header as a
row, the link in the title, the prose in the path, and no summary at all -- so the
next --apply overwrites every hand-written summary with a TODO. Columns are matched
by their header name (with the usual synonyms, so a `Notes` or `Contents` column is
recognised as the summary), the path is recovered from whichever cell actually
contains a link, and a row no path can be read out of makes `--apply` refuse
outright rather than being reported and then overwritten anyway.

## Configuring the tables

Default, when `audit.indexes` is absent: one `## Index` section in the map,
covering every content dir, keyed by a row counter. Identical to this script's
behavior before indexes existed.

    "audit": {
      "map_file": "CLAUDE.md",
      "indexes": [
        {"section": "Unit Index",     "dirs": ["units"],  "key": "unit", "key_label": "Unit"},
        {"section": "Lecture Slides", "dirs": ["slides"], "key": "week", "key_label": "Week"},
        {"section": "Quizzes",        "dirs": ["quizzes"],"key": "week", "key_label": "Week"},
        {"file": "papers/INDEX.md", "section": "Index", "dirs": ["papers"]}
      ]
    }

  file       which file holds it (default: `audit.map_file`). Several indexes may
             share one file; each owns its own `## <section>` heading.
  section    the H2 heading, without the `##`. Default "Index".
  dirs       the content dirs it indexes. Default: all of them. Every derived doc
             must be covered by exactly one index, or it is reported.
  key        a frontmatter field for the first column (`week`, `unit`, `docket`).
             Default: a row counter. Keyed tables sort by the key, numerically
             where it looks like a number.
  key_label  that column's header. Default: the key's name, title-cased, or "#".

A corpus past roughly a hundred documents splits the rows out of the map into a
per-folder `INDEX.md` -- that is just several `indexes` entries with different
`file` values. `audit.map_file` stays pointed at the real map either way, because
that is where the facts, the verification log and the spine live and they go on
being checked.

Reads `sources/manifest.json` for `audit.content_dirs`, `audit.ignore`,
`audit.map_file` and `audit.indexes`, exactly as kb_audit.py does.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote, unquote

NON_CONTENT = {
    "sources", "connections", "my-work", "tools", "templates",
    ".git", ".claude", ".github", "node_modules", "__pycache__", ".venv",
}
SKIP_FILE_RE = re.compile(r"^TEMPLATE-")
# A scaffold placeholder ("TODO", "TODO: ..."), not a summary that mentions someone's TODO list.
TODO_RE = re.compile(r"^\s*TODO\s*(?:$|[:\u2014-])")
NEXT_H2_RE = re.compile(r"^##\s", re.MULTILINE)
# A row's File cell is either a bare path or a [text](path) link.
# The target may be wrapped in <...>, hold balanced (parens), and be followed by a "title",
# as CommonMark allows.
# Findings that hold text --apply would drop, so it refuses until they're fixed.
BLOCKING = ("unparsed-row", "unread-column", "dead-summary", "interleaved-text", "duplicate-row")


def cell_path(cell: str) -> str:
    """The local path a cell names: a link target, or a bare or `backticked` .md path.
    External URLs name no file in the KB."""
    m = LINK_RE.search(cell)
    target = m.group(1).strip("<>") if m else cell.strip().strip("`").strip()
    base = target.split("#")[0].strip()
    if not base or re.match(r"[a-z][a-z0-9+.-]*:", base, re.IGNORECASE):
        return ""
    return base if m or base.endswith(".md") else ""


LINK_TEXT_RE = re.compile(r"\[([^\]]*)\]\((?:[^()]|\([^()]*\))*\)")
LINK_RE = re.compile(r"\[[^\]]*\]\(\s*(<[^>]+>|(?:[^()\s]|\([^()\s]*\))+)(?:\s+\"[^\"]*\")?\s*\)")

# Column header -> role. A header matching none of these is taken as the key
# column, which is how `| Week | File | Notes |` reads correctly without being
# told anything about it.
ROLE_ALIASES: dict[str, set[str]] = {
    "title": {"title", "name", "document", "doc"},
    "type": {"type", "kind"},
    "file": {"file", "path", "location", "link"},
    "covers": {"covers", "notes", "contents", "summary", "description", "about", "topics"},
}
KEY_HEADERS = {"#", "no", "num", "index"}  # a counter column, not a real key


def find_root(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    start = Path.cwd()
    for d in [start, *start.parents]:
        if (d / "sources" / "manifest.json").exists():
            return d
    print("No sources/manifest.json found walking up from cwd. Pass ROOT.", file=sys.stderr)
    raise SystemExit(2)


def load_cfg(root: Path) -> dict:
    with open(root / "sources" / "manifest.json", encoding="utf-8") as f:
        return (json.load(f).get("audit") or {})


def content_dirs(root: Path, cfg: dict) -> list[Path]:
    if cfg.get("content_dirs"):
        return [root / d for d in cfg["content_dirs"] if (root / d).is_dir()]
    return [
        d for d in sorted(root.iterdir())
        if d.is_dir() and d.name not in NON_CONTENT and not d.name.startswith(".")
    ]


def derived_docs(root: Path, cfg: dict, only: list[str] | None = None) -> list[Path]:
    """Every derived doc, ordered by folder then filename — the index's order.

    `only` restricts to a subset of content dirs, preserving the configured order
    so a scoped index is ordered the same way the whole-corpus one would be.
    """
    ignore = {(root / p).resolve() for p in cfg.get("ignore", [])}
    # A declared index file (papers/INDEX.md) sits in a content folder but is the
    # KB's own table, not a document to capture or index.
    ignore |= {(root / i["file"]).resolve() for i in cfg.get("indexes") or [] if i.get("file")}
    dirs = content_dirs(root, cfg)
    if only is not None:
        # A declared dir can be a content folder or any folder inside one (papers/sub).
        top = [d for d in dirs if any((root / o).resolve() == d.resolve() for o in only)]
        sub = [root / o for o in only if (root / o).is_dir()
               and all((root / o).resolve() != d.resolve() for d in dirs)]
        dirs = top + sub
    out: list[Path] = []
    for d in dirs:
        for p in sorted(d.rglob("*.md")):
            if p.resolve() in ignore or SKIP_FILE_RE.match(p.name):
                continue
            out.append(p)
    return out


def scalar(val: str) -> str:
    """One YAML scalar: quoted (with its escapes undone) or bare (minus any comment)."""
    val = val.strip()
    # Match the quoted span itself, so a trailing `# comment` (as in the doc
    # template) doesn't leave the quotes in the Index row.
    m = re.match(r'"((?:[^"\\]|\\.)*)"(?:\s+#.*)?$', val)
    if m:
        return m.group(1).replace('\\"', '"').replace("\\\\", "\\")
    m = re.match(r"'((?:[^']|'')*)'(?:\s+#.*)?$", val)
    if m:
        return m.group(1).replace("''", "'")
    return val.split(" #")[0].strip()


def frontmatter(p: Path) -> dict[str, str]:
    """The document's own YAML header, flat scalars only — enough for an index row."""
    text = p.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    out: dict[str, str] = {}
    lines = text[3:end].splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", lines[i])
        i += 1
        if not m:
            continue
        val = m.group(2).strip()
        more = []
        while i < len(lines) and lines[i][:1] in (" ", "\t") and lines[i].strip():
            more.append(lines[i].strip())
            i += 1
        if re.fullmatch(r"[>|][+-]?", val):
            # A block scalar (`covers: >-`) is the indented lines under it, not the marker.
            out[m.group(1)] = " ".join(more)
            continue
        if more and not more[0].startswith("- ") and (not val or val[0] not in "[{"):
            val = " ".join([val, *more])  # a plain or quoted value wrapped onto more lines
        out[m.group(1)] = scalar(val)
    return out


def split_row(line: str) -> list[str]:
    # escape() writes a literal pipe as \|, so only an unescaped pipe ends a cell.
    body = line.strip().strip("|")
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", body)]


def is_divider(cells: list[str]) -> bool:
    return bool(cells) and set("".join(cells)) <= set("-: ")


def header_name(cell: str) -> str:
    """A header cell reduced to letters and digits, except a bare `#`, which is a
    column name in its own right (the default counter, or a key_label)."""
    return "#" if cell.strip() == "#" else re.sub(r"[^a-z0-9]+", "", cell.lower())


def map_header(cells: list[str]) -> dict[str, int]:
    """Column roles by header name: {"title": 1, "file": 3, ...}.

    Anything unrecognised becomes the key column, which is what makes a foreign
    table readable: `| Week | File | Notes |` yields key=0, file=1, covers=2.
    """
    roles: dict[str, int] = {}
    spare: list[int] = []
    for i, cell in enumerate(cells):
        name = header_name(cell)
        if not name:
            continue
        for role, aliases in ROLE_ALIASES.items():
            if name in aliases and role not in roles:
                roles[role] = i
                break
        else:
            # "What it covers", "Short summary": a phrase naming the summary is the summary.
            if "covers" not in roles and re.search(r"cover|summar", name):
                roles["covers"] = i
            else:
                spare.append(i)
    # `| # | Week | ... |`: the counter loses to a real column for the key role.
    real = [i for i in spare if header_name(cells[i]) not in KEY_HEADERS]
    if real or spare:
        roles["key"] = (real or spare)[0]
    return roles


def section_span(text: str, section: str) -> tuple[str, int] | None:
    """The body of `## <section>` and the file line number of its heading."""
    head = re.compile(r"^##\s+" + re.escape(section) + r"\s*$", re.MULTILINE)
    m = head.search(text)
    if not m:
        return None
    rest = text[m.end():]
    nxt = NEXT_H2_RE.search(rest)
    return (rest[: nxt.start()] if nxt else rest), text[: m.end()].count("\n")


def parse_table(text: str, section: str = "Index") -> tuple[list[dict], tuple[int, int] | None]:
    """Existing rows of one index section, plus the table's line span.

    Header-driven: the first non-divider row names the columns, and every data row
    is read through that mapping. A row whose path can't be recovered is returned
    with an empty path and reported by the caller rather than silently becoming a
    row about nothing.
    """
    found = section_span(text, section)
    if not found:
        return [], None
    body, start = found

    rows: list[dict] = []
    roles: dict[str, int] | None = None
    headers: list[str] = []
    names: list[str] = []
    unread: list[int] = []  # columns no role claims, kept only to warn before dropping them
    key_real = False  # a key column that isn't just a row counter
    first = last = None
    for i, line in enumerate(body.splitlines()):
        if not line.strip().startswith("|"):
            continue
        cells = split_row(line)
        if first is None:
            first = start + i
        last = start + i
        if is_divider(cells):
            continue
        if roles is not None and [header_name(c) for c in cells] == names:
            continue  # the header repeated where a table was split in two
        if roles is None:  # the header row, whatever it is called
            roles = map_header(cells)
            names = [header_name(c) for c in cells]
            unread = [j for j, n in enumerate(names)
                      if n and n not in KEY_HEADERS and j not in roles.values()]
            k = roles.get("key")
            key_real = k is not None and names[k] not in KEY_HEADERS
            headers = cells
            continue
        if not any(cells):
            continue  # scaffold placeholder

        def at(role: str) -> str:
            i = (roles or {}).get(role, -1)
            return cells[i] if 0 <= i < len(cells) else ""

        # The path lives in the File cell, but a foreign table may have no column
        # we recognise as File at all, so fall back to whichever cell names a local
        # .md file, then to any local link. No path at all reports the row as unparsed
        # rather than treating its prose as a filename and dropping it as a dead row.
        path = cell_path(at("file"))
        if not path:
            found = [p for p in map(cell_path, cells) if p]
            path = next((p for p in found if p.endswith(".md")), found[0] if found else "")
        rows.append({
            "key": at("key"),
            # A title cell that is itself a link ([Complaint](x.md)) means its link text.
            "title": LINK_TEXT_RE.sub(r"\1", at("title")),
            "type": at("type"),
            "path": path,
            "covers": at("covers"),
            "cells": cells,
            "unread": [(headers[j], cells[j]) for j in unread if j < len(cells) and cells[j]],
            "key_real": key_real,
            "key_header": headers[roles["key"]] if "key" in roles else "",
        })
    return rows, ((first, last) if first is not None and last is not None else None)


def escape(cell: str) -> str:
    return cell.replace("|", "\\|").strip()


def sort_key(fm: dict[str, str], path: Path, field: str | None) -> tuple:
    """Keyed tables sort by their key, numerically when it looks like a number."""
    if not field:
        return (0, 0.0, "")
    raw = (fm.get(field) or "").strip()
    m = re.match(r"^\s*(\d+(?:\.\d+)?)", raw)
    if m:
        return (0, float(m.group(1)), str(path))
    return (1, 0.0, raw.lower() or str(path))


def to_root(root: Path, index_file: str, rows: list[dict]) -> None:
    """Links are written relative to the file the table lives in (papers/INDEX.md
    links to x.md, not papers/x.md); read them back as paths from the KB root."""
    idx_dir = (root / index_file).parent
    for r in rows:
        if not r["path"]:
            continue
        link = unquote(r["path"])
        target = os.path.normpath(idx_dir / link)
        if not Path(target).exists() and (root / link).exists():
            # A hand-written INDEX.md often links from the KB root instead.
            target = os.path.normpath(root / link)
        try:
            r["path"] = str(Path(target).relative_to(root))
        except ValueError:
            pass


def build_one(
    root: Path, cfg: dict, spec: dict, existing: list[dict], pool: dict[str, dict] | None = None
) -> tuple[list[str], list[tuple[str, str, str]]]:
    """One index table as it should be, plus a finding per drift found building it."""
    key_field = spec.get("key")
    key_label = spec.get("key_label") or (key_field.title() if key_field else "#")
    header = f"| {key_label} | Title | Type | File | Covers |"
    # Dashes aligned to the header's own cell widths, so the raw Markdown stays
    # readable in a diff instead of turning into ragged pipes.
    divider = re.sub(r"[^|]", "-", header)

    idx_dir = (root / spec["file"]).parent
    by_path = {r["path"]: r for r in existing if r["path"]}
    docs = derived_docs(root, cfg, spec.get("dirs"))
    docs = sorted(docs, key=lambda p: sort_key(frontmatter(p), p, key_field))

    seen: set[str] = set()
    lines = [header, divider]
    findings: list[tuple[str, str, str]] = []

    for n, p in enumerate(docs, 1):
        rel = str(p.relative_to(root))
        seen.add(rel)
        # A template placeholder (covers: "TODO") is no value, so it never beats a real
        # summary in the table.
        fm = {k: v for k, v in frontmatter(p).items()
              if not (k in ("title", "short_title", "type", "covers") and TODO_RE.search(v))}
        # A row filed under another declared section still carries its summary over.
        old = by_path.get(rel) or (pool or {}).get(rel)
        # `short_title` is what the index shows when the document's own name is too
        # long to scan in a table. The document still owns both — the index owns neither.
        title = fm.get("short_title") or fm.get("title") or (old or {}).get("title") or p.stem
        typ = fm.get("type") or (old or {}).get("type") or ""
        covers = fm.get("covers") or (old or {}).get("covers") or "TODO: one-line covers summary"

        # The old row's key column is this index's key only if it carries the same label;
        # otherwise it's some other column the header guess picked up.
        # A `#` header reads as a row counter, never as a key worth carrying over.
        key_match = bool(old) and old.get("key_real", False) and header_name(
            old.get("key_header", "")) in {header_name(key_label), header_name(key_field or "")}
        if key_field:
            key = (fm.get(key_field) or "").strip()
            if not key:
                # Shown from the old row so nothing vanishes, but still reported: a key
                # that lives only in the table is the fact-only-in-the-index this forbids.
                key = (old or {}).get("key", "") if key_match else ""
                findings.append((
                    "no-key", rel,
                    f"keyed index wants `{key_field}:` in the document's frontmatter",
                ))
        else:
            key = str(n)

        # A summary carried over from another table still leaves this one without a row.
        own = by_path.get(rel)
        if own is None:
            findings.append(("missing-row", rel, f"on disk but absent from '{spec['section']}'"))
        else:
            old = own
            if old["title"] and title and old["title"] != title:
                findings.append((
                    "title-drift", rel,
                    f"Index says {old['title']!r}, doc says {title!r} — fix the doc's `title:`, "
                    "or add a `short_title:` if the index label is deliberately shorter",
                ))
            if old["type"] and typ and old["type"] != typ:
                findings.append(("type-drift", rel, f"Index says {old['type']!r}, doc says {typ!r}"))
            if fm.get("covers") and old["covers"] and fm["covers"] != old["covers"]:
                findings.append(("covers-drift", rel, "Index summary differs from the doc's `covers:`"))
            elif not fm.get("covers") and old["covers"] and not TODO_RE.search(old["covers"]):
                # The table is carrying prose the document should own. Harmless while
                # adopting this on an existing KB — a migration checklist, not a fault —
                # but after migration it means a `covers:` was dropped and the row is
                # now the only copy.
                findings.append((
                    "covers-in-table", rel,
                    "summary lives only in the Index — move it into the doc's `covers:`",
                ))
        # A column whose value is already in the doc's frontmatter under the same name, or
        # that only repeats the doc's own title (a "Reading" column), loses nothing.
        titles = {(fm.get(k) or "").strip() for k in ("title", "short_title")} - {""}
        lost = " | ".join(f"{h}={v}" for h, v in (old or {}).get("unread", [])
                          if (fm.get(header_name(h)) or "").strip() != v.strip()
                          and LINK_TEXT_RE.sub(r"\1", v).strip() not in titles
                          and cell_path(v) != rel)
        key_in_fm = bool(old) and ((fm.get(header_name(old.get("key_header", ""))) or "").strip()
                                   == (old or {}).get("key")
                                   or LINK_TEXT_RE.sub(r"\1", (old or {}).get("key", "")).strip()
                                   in titles
                                   or cell_path((old or {}).get("key", "")) == rel)
        if old and old.get("key_real") and old["key"] and not (key_field and key_match) \
                and not key_in_fm:
            # The default index renumbers its first column, and a keyed one fills it from
            # frontmatter, so any other real column there would vanish.
            lost = " | ".join(x for x in (f"{old['key_header']}={old['key']}", lost) if x)
        if lost:
            findings.append((
                "unread-column", rel,
                f"--apply would drop {lost[:70]!r}: move what matters into the doc's frontmatter "
                "(`covers:`, or a field you declare as the index `key`), then remove the column",
            ))
        if not covers or TODO_RE.search(covers):
            findings.append(("no-covers", rel, "no 'covers…' summary — the row can't earn its place"))

        link = Path(os.path.relpath(p, idx_dir)).as_posix()
        # Percent-encoded so a ( ) or space in a filename can't end the link early.
        href = quote(link)
        lines.append(
            f"| {escape(key)} | {escape(title)} | {escape(typ)} | [{link}]({href}) | {escape(covers)} |"
        )

    for r in existing:
        if not r["path"]:
            # Reported, never dropped: a row we cannot read is the one case where
            # --apply would destroy prose that exists nowhere else.
            shown = " | ".join(c for c in r["cells"] if c)[:70]
            findings.append((
                "unparsed-row", f"{spec['file']}: {spec['section']}",
                f"no file path in row “{shown}” — --apply would drop whatever it says",
            ))
        elif r["path"] not in seen:
            if (root / r["path"]).is_file():
                findings.append(("moved-row", r["path"], f"listed under '{spec['section']}', but "
                                 "this section's dirs don't cover it; --apply moves it to the "
                                 "section that does, summary included"))
            else:
                findings.append(("dead-row", r["path"],
                                 "Index row points at a file that isn't there"))
    return lines, findings


def index_specs(cfg: dict) -> list[dict]:
    """Configured indexes, else the historical single `## Index` over everything."""
    raw = cfg.get("indexes")
    if not raw:
        return [{"file": cfg.get("map_file") or "CLAUDE.md", "section": "Index",
                 "dirs": None, "key": None, "key_label": "#"}]
    out = []
    for spec in raw:
        out.append({
            "file": spec.get("file") or cfg.get("map_file") or "CLAUDE.md",
            "section": spec.get("section") or "Index",
            "dirs": spec.get("dirs"),
            "key": spec.get("key"),
            "key_label": spec.get("key_label"),
        })
    return out


def coverage_findings(root: Path, cfg: dict, specs: list[dict]) -> list[tuple[str, str, str]]:
    """Derived docs no index claims, and docs claimed by more than one."""
    everything = {str(p.relative_to(root)) for p in derived_docs(root, cfg)}
    claimed: dict[str, list[str]] = {}
    one_file = len({s["file"] for s in specs}) == 1
    for spec in specs:
        for p in derived_docs(root, cfg, spec.get("dirs")):
            label = spec["section"] if one_file else f"{spec['file']}: {spec['section']}"
            claimed.setdefault(str(p.relative_to(root)), []).append(label)
    out = []
    for rel in sorted(everything - set(claimed)):
        out.append((
            "unindexed-doc", rel,
            "no configured index covers this folder — add it to an `audit.indexes` entry",
        ))
    for rel, sections in sorted(claimed.items()):
        if len(sections) > 1:
            out.append((
                "double-indexed", rel,
                f"claimed by {len(sections)} indexes ({', '.join(sections)}) — scope their `dirs`",
            ))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("root", nargs="?", help="KB root (default: search upward)")
    ap.add_argument("--apply", action="store_true", help="rewrite the index tables")
    ap.add_argument("--json", action="store_true", help="emit findings as JSON")
    ap.add_argument("--quiet", action="store_true", help="only the summary line")
    ap.add_argument(
        "--force", action="store_true",
        help="rewrite even when a row can't be read (destroys whatever it says)",
    )
    args = ap.parse_args()

    root = find_root(args.root)
    cfg = load_cfg(root)
    specs = index_specs(cfg)

    findings: list[tuple[str, str, str]] = []
    rows_on_file = rows_on_disk = 0
    # Group by file so a file holding several index sections is read once and
    # written once, with later spans still valid after an earlier rewrite.
    edits: dict[Path, list[tuple[tuple[int, int], list[str]]]] = {}
    missing_sections: list[tuple[str, str]] = []

    parsed: list[tuple[dict, Path, list[dict], tuple[int, int]]] = []
    for spec in specs:
        path = root / spec["file"]
        if not path.exists():
            missing_sections.append((spec["file"], spec["section"]))
            continue
        text = path.read_text(encoding="utf-8")
        existing, span = parse_table(text, spec["section"])
        if span is None:
            missing_sections.append((spec["file"], spec["section"]))
            continue
        to_root(root, spec["file"], existing)
        stray = [ln.strip() for ln in text.splitlines()[span[0]:span[1] + 1]
                 if ln.strip() and not ln.strip().startswith("|")]
        if stray:
            findings.append((
                "interleaved-text", spec["file"],
                f"'## {spec['section']}' has text between its table rows ('{stray[0][:60]}'); "
                "--apply rewrites the whole span and would delete it — move it above or below "
                "the table"))
        seen: dict[str, str] = {}
        for r in existing:
            c = (r.get("covers") or "").strip()
            if not r["path"] or not c or TODO_RE.search(c):
                continue
            if r["path"] in seen and seen[r["path"]] != c:
                findings.append((
                    "duplicate-row", r["path"],
                    f"two rows hold different summaries ('{seen[r['path']][:40]}', '{c[:40]}'); "
                    "--apply keeps one row — merge them into the doc's `covers:` first"))
            seen.setdefault(r["path"], c)
        parsed.append((spec, path, existing, span))
    # Every row on file, from every section, so splitting one table into several keeps the
    # summaries of rows that land in a different section than the one they were under.
    pool: dict[str, dict] = {}
    map_name = cfg.get("map_file") or "CLAUDE.md"
    if (root / map_name).exists():
        # The map's old index tables after a split: their rows may hold the only copy of a
        # summary, so read them before the sections are replaced by hand.
        map_text = (root / map_name).read_text(encoding="utf-8")
        declared = {s["section"] for s in specs if s["file"] == map_name}
        for heading in re.findall(r"^##\s+(.+?)\s*$", map_text, re.MULTILINE):
            if heading in declared:
                continue
            old_rows, _ = parse_table(map_text, heading)
            # Only a section named as an index counts; guessing from a table's columns
            # swept in gaps and log tables that link docs.
            if "index" not in heading.lower():
                continue
            old_rows = [r for r in old_rows if r["path"]]
            to_root(root, map_name, old_rows)
            pool.update({r["path"]: r for r in old_rows})
    pool.update({r["path"]: r for _, _, ex, _ in parsed for r in ex if r["path"]})
    for spec, path, existing, span in parsed:
        lines, found = build_one(root, cfg, spec, existing, pool)
        findings += found
        rows_on_file += len([r for r in existing if r["path"]])
        rows_on_disk += len(lines) - 2
        edits.setdefault(path, []).append((span, lines))

    findings += coverage_findings(root, cfg, specs)
    # A moved row only keeps its summary if some section takes the doc; if none does, the
    # summary would vanish with it, so that row joins the ones --apply refuses over.
    claimed = {str(p.relative_to(root)) for s in specs for p in derived_docs(root, cfg, s.get("dirs"))}
    ignored = {str(Path(i)) for i in cfg.get("ignore", [])}

    def stranded(kind: str, where: str, why: str) -> tuple[str, str, str]:
        if kind != "moved-row" or where in claimed:
            return kind, where, why
        if where in ignored:
            return ("ignored-row", where,
                    "listed in audit.ignore, so it's not a document to index; --apply drops the row")
        covers = (pool.get(where) or {}).get("covers", "")
        if covers and not TODO_RE.search(covers):
            return ("unread-column", where,
                    "listed under an index, but no declared section's dirs cover it, so --apply "
                    f"would drop its row and summary {covers[:50]!r} — add its folder to an "
                    "index's dirs, or move the summary into the doc's `covers:`")
        return ("dead-row", where, "listed under an index, but no declared section's dirs cover "
                "it; --apply drops the row")

    findings = [stranded(*f) for f in findings]

    def dead_with_summary(kind: str, where: str, why: str) -> tuple[str, str, str]:
        # A row pointing at no file still holds the only copy of its summary — typically a
        # hand index adopted from a pile, whose links name pile paths rather than the docs.
        covers = (pool.get(where) or {}).get("covers", "")
        if kind == "dead-row" and covers and not TODO_RE.search(covers) \
                and not (root / where).is_file() and covers.strip() not in doc_covers:
            return ("dead-summary", where,
                    f"row points at a file that isn't there but holds the summary {covers[:50]!r}; "
                    "--apply would drop it — point its File cell at the derived doc's path in the "
                    "KB (a hand index kept beside a pile names pile paths), or delete the row "
                    "(for a doc you renamed, `--force` does that)")
        return kind, where, why

    # A summary some doc's `covers:` already holds (a renamed or re-split doc) isn't lost.
    doc_covers = {(frontmatter(p).get("covers") or "").strip() for p in derived_docs(root, cfg)}
    findings = [dead_with_summary(*f) for f in findings]

    for fname, section in missing_sections:
        why = (f"no '## {section}' heading with a table under it — add the heading and a "
               "`| # | Title | Type | File | Covers |` header (key_label replaces #) first")
        if not (root / fname).exists():
            why = (f"the file doesn't exist yet — create it with a '## {section}' heading and a "
                   "`| # | Title | Type | File | Covers |` header (key_label replaces #)")
        findings.append(("missing-section", fname, why))
        print(f"{fname}: {why}", file=sys.stderr)
    if missing_sections and not edits and not args.json:
        return 2

    if args.apply and missing_sections and not args.force:
        # Rows bound for a missing section would be dropped along with their summaries.
        print("REFUSING to rewrite: create the missing index section(s) above first.",
              file=sys.stderr)
        return 2

    if args.apply:
        # A row no path could be read out of is the one case where regenerating
        # destroys prose that exists nowhere else, so this refuses rather than
        # warning and then doing it anyway. Reporting a risk and then taking it
        # is not a safeguard.
        unparsed = [f for f in findings if f[0] in BLOCKING]
        if args.force:
            findings = [f for f in findings if f not in unparsed]
        if unparsed and not args.force:
            print(
                f"REFUSING to rewrite: {len(unparsed)} index row(s) hold text --apply would drop, "
                "and it exists nowhere else.",
                file=sys.stderr,
            )
            for _, where, why in unparsed:
                print(f"  {where}: {why}", file=sys.stderr)
            print(
                "\nFix each one as its message says first.\n"
                "Pass --force to overwrite them anyway.",
                file=sys.stderr,
            )
            return 2
        changed = []
        for path, parts in edits.items():
            before = path.read_text(encoding="utf-8")
            src = before.splitlines()
            # Bottom-up, so each span is still accurate when it is replaced.
            for (first, last), lines in sorted(parts, key=lambda t: -t[0][0]):
                src = src[:first] + lines + src[last + 1:]
            if "\n".join(src) + "\n" != before:
                path.write_text("\n".join(src) + "\n", encoding="utf-8")
                changed.append(path)
        if changed:
            where = ", ".join(sorted(str(p.relative_to(root)) for p in changed))
            print(f"Rewrote {rows_on_disk} row(s) across {sum(len(v) for v in edits.values())} "
                  f"index section(s) in {where}.")
        else:
            print("Index already matches the documents; nothing rewritten.")
        # The rewrite takes rows and their title, type and covers from the documents,
        # so those findings are settled; what's left needs someone to edit a document.
        settled = ("missing-row", "dead-row", "moved-row", "ignored-row", "title-drift",
                   "type-drift", "covers-drift")
        left = [f for f in findings if f[0] not in settled]
        if left:
            print(f"{len(left)} thing(s) still want a human:")
            for kind, where, why in left:
                print(f"  {kind:<15} {where}  — {why}")
        return 1 if missing_sections else 0

    if args.json:
        print(json.dumps(
            {"root": str(root), "rows": rows_on_disk,
             "findings": [{"kind": k, "path": p, "why": w} for k, p, w in findings]},
            indent=2,
        ))
        return 1 if findings else 0

    if not args.quiet:
        for kind, where, why in findings:
            print(f"  {kind:<14} {where}  — {why}")
    print(
        f"Index: {rows_on_file} row(s) on file, {rows_on_disk} doc(s) on disk, "
        f"{len(findings)} drift(s) across {len(specs)} section(s)."
    )
    if findings:
        unparsed = [f for f in findings if f[0] in BLOCKING]
        if unparsed:
            print(
                f"REFUSING to recommend --apply blind: {len(unparsed)} row(s) hold text it would drop, "
                "and rewriting would drop what they say. Fix or remove those rows first."
            )
        elif missing_sections:
            print("Create the missing index section(s) first; --apply refuses until they exist.")
        else:
            print("Run with --apply to regenerate (hand-written summaries are preserved).")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
