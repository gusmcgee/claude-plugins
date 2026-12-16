#!/usr/bin/env python3
"""Scaffold a knowledge base: layer folders, indexes, manifest, and tools.

Creates the four-layer structure described in the knowledge-base skill:
  sources/      immutable originals + manifest.json + SOURCES.md
  <content>/    derived clean Markdown, one folder per KIND of material
  connections/  the connection graph + CONNECTIONS.md
  my-work/      the user's own output
  templates/    the document + connection templates, so conventions are visible locally
  tools/        manifest.py, check_links.py, kb_audit.py, kb_index.py, kb_scan.py,
                kb_sync.py
                (copied in — the KB works without the skill; kb_sync.py refreshes them)
  CLAUDE.md, UPDATE-PLAYBOOK.md, .gitignore

The generated CLAUDE.md and UPDATE-PLAYBOOK.md contain TODO markers. They are a
skeleton, not a deliverable — fill them in for the specific project immediately
after running this.

Three things are elicited rather than baked in, because they are what makes a KB
about *this* material and not the last one:
  --layout         the content folders (a preset, or --folders for custom)
  --claim-types    the kinds of claim this corpus mixes, which conflating produces
                   confidently wrong answers; generated into CLAUDE.md as a rule.
                   "none" for a corpus that genuinely has one kind of claim.
  --source-scheme  what a source id and a version token look like here, so
                   staleness is detectable rather than remembered.

Usage:
  kb_init.py TARGET_DIR --name "Project Name"
             [--layout research|course|corpus|project|legal|intel|archive|custom]
             [--folders a,b,c] [--group-label week] [--categories x,y,z]
             [--claim-types "Label=where;Label=where" | none]
             [--source-scheme drive|git|http|file|doi|api] [--force]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATES = SKILL_DIR / "templates"

# What a source id and a version token look like, per kind of source. The concept
# ("is my copy still the current one?") is universal; the spelling is not. Item 9
# of the skill's own backlog: source scheme + source-native version token, with
# adapters, instead of one hardcoded Drive assumption.
SOURCE_SCHEMES: dict[str, dict[str, str]] = {
    "drive": {"id": "drive:/<folder>/<file>", "version": "Drive modifiedTime (RFC 3339)"},
    "git": {"id": "<repo>@<path>", "version": "commit SHA touching that path"},
    "http": {"id": "canonical URL", "version": "ETag, else Last-Modified, else body sha256; a revision marker in the page if those churn"},
    "file": {"id": "path relative to the pile root (or the first 12 hex of its sha256 if names churn)",
             "version": "mtime+size+sha256, as kb_scan.py writes it"},
    "doi": {"id": "DOI", "version": "publisher version / preprint vN"},
    "api": {"id": "record id", "version": "TODO: the API's own updated_at / revision field"},
}

# Claim taxonomies. The *pattern* — separate the kinds of claim and say which one
# you're making — is universal; these buckets are not, which is why they are a
# preset and not a fixture. Each entry is (label, where that claim lives).
CLAIM_TYPES: dict[str, list[tuple[str, str]]] = {
    "research": [
        ("What a study reports", "`papers/` — the finding as its authors stated it"),
        ("What a method assumes", "`background/` — conditions under which it holds"),
        ("What our own data shows", "`data/` — our measurement, not the literature's"),
        ("What we concluded", "`notes/`, `connections/` — synthesis; ours to revise"),
    ],
    "course": [
        # A graded key outranks everything, including a reading that says otherwise:
        # it is the grader's own scoring of this exact question. Leaving it out is why
        # a course KB keeps re-litigating a unit against a key it already lost to.
        ("What a graded key scored", "`quizzes/` — the grader's own answer; settles ties"),
        ("What the syllabus requires", "`syllabus/` — graded, non-negotiable"),
        ("What an assignment is graded on", "`assignments/` — the rubric, not the topic"),
        ("What a reading or lecture argues", "`units/`, `slides/` — an author's claim"),
        ("What I concluded", "`my-work/`, `connections/` — mine, and revisable"),
    ],
    "corpus": [
        ("What a primary document says", "`documents/` — the text itself"),
        ("What a commentator argues", "`commentary/` — a reading of the text, not the text"),
        ("What I concluded", "`summaries/`, `connections/` — mine, and revisable"),
    ],
    "project": [
        ("What the client asked for", "`client/` — stated intent; the authority on scope"),
        ("What the org or course requires", "`project-docs/` — deadlines, deliverables, process"),
        ("What a standard requires", "`standards/` — not negotiable by either of the above"),
        ("What the team decided", "`design/` — a decision, not a requirement; it can change"),
        ("What prior art does", "`baseline/`, `research/` — evidence, never itself a requirement"),
    ],
    "legal": [
        ("What the statute says", "`statutes/` — enacted text"),
        ("What the regulation says", "`regulations/` — binding, but subordinate to statute"),
        ("What a court held", "`cases/` — holding vs. dicta, and note which"),
        ("What an agency says informally", "`regulations/` — guidance, persuasive not binding"),
        ("What commentary argues", "`commentary/` — treatises, law reviews, CRS: persuasive at most"),
        ("What we argued or concluded", "`filings/`, `memos/` — our position, not authority"),
    ],
    "intel": [
        ("What a vendor claims", "`vendors/` — marketing, unverified by definition"),
        ("What an analyst reports", "`analysts/` — secondhand, and usually vendor-briefed"),
        ("What the field saw", "`field/` — win/loss, customer reports; anecdote with a date"),
        ("What we measured ourselves", "`measurements/` — the only claim we can stand behind"),
    ],
    "archive": [],
}

LAYOUTS: dict[str, dict] = {
    "research": {
        "folders": {
            "papers": "Converted primary literature, one file per paper",
            "notes": "Claude's reading notes and synthesis written against the papers (the user's own notes are sources)",
            "background": "Context material: surveys, textbook chapters, primers",
            "data": "Dataset documentation and analysis notes (not raw data)",
        },
        "native": ["notes"],
        "group_label": "phase",
        "categories": ["primary", "background", "method", "data", "admin"],
        "source_scheme": "doi",
    },
    "course": {
        "folders": {
            "units": "Readings/lectures as clean Markdown",
            "slides": "Slide decks as Markdown",
            "assignments": "Assignment specs and rubrics",
            "quizzes": "Practice quizzes and worked answers",
            "syllabus": "Syllabus, grading, schedule, policies",
        },
        "group_label": "week",
        "categories": ["policy", "reading", "slides", "quiz", "assignment", "resource-optional", "admin"],
        "source_scheme": "http",
    },
    "corpus": {
        "folders": {
            "documents": "Converted primary documents",
            "commentary": "Secondary analysis and commentary",
            "summaries": "Digests and cross-document synthesis",
        },
        "group_label": "volume",
        "categories": ["primary", "secondary", "reference", "admin"],
        "source_scheme": "http",
    },
    "project": {
        "folders": {
            "client": "What the client or sponsor actually asked for: agendas, minutes, notes. "
                      "The record of stated intent — what requirements trace back to",
            "project-docs": "Project documents: spec, reports, slides, timeline. **Mixed "
                            "authorship** — check each document's header for whose claim it is",
            "standards": "External standards and criteria the work is measured against",
            "baseline": "Teardown of the incumbent being improved on: what it does and where it fails",
            "design": "The team's own design decisions and the reasoning behind each",
            "research": "Prior art and external evidence. Context on the problem space — "
                        "not a basis to build from",
        },
        "group_label": "iteration",
        "categories": ["client", "project", "standard", "baseline", "design", "prior-art", "admin"],
        "source_scheme": "drive",
    },
    "legal": {
        "folders": {
            "statutes": "Statutory text as enacted, one file per provision or act",
            "regulations": "Regulations, rules, and agency guidance",
            "cases": "Decisions and orders, one file per case",
            "filings": "Briefs, motions, and correspondence",
            "memos": "Internal analysis written against the authorities",
            "commentary": "Secondary sources: treatises, law reviews, CRS reports, explainers",
        },
        "native": ["memos"],
        "group_label": "matter",
        "categories": ["statute", "regulation", "case", "commentary", "filing", "internal", "admin"],
        "source_scheme": "http",
    },
    "intel": {
        "folders": {
            "vendors": "One file per competitor: positioning, pricing, capabilities as claimed",
            "analysts": "Analyst notes and press coverage",
            "field": "Win/loss notes, customer reports, deal debriefs",
            "measurements": "Our own benchmarks and hands-on evaluation",
        },
        "group_label": "quarter",
        "categories": ["vendor", "analyst", "field", "measurement", "admin"],
        "source_scheme": "http",
    },
    "archive": {
        "folders": {
            "documents": "Converted documents, one file per item",
            "correspondence": "Letters, email threads, messages",
            "media": "Notes on photos, audio and video — the media itself stays in sources/",
            "people": "One file per person, place, or recurring subject",
        },
        "native": ["people"],
        "group_label": "year",
        "categories": ["document", "correspondence", "media", "admin"],
        "source_scheme": "file",
    },
}


def slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-") or "kb"


def parse_claim_types(raw: str) -> list[tuple[str, str]]:
    """"Label=where it lives;Label=where it lives" -> [(label, where), ...]"""
    out = []
    for chunk in raw.split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        label, _, where = chunk.partition("=")
        out.append((label.strip(), where.strip() or "TODO: where this claim lives"))
    return out


def claim_rule(claims: list[tuple[str, str]], declined: bool = False) -> str:
    """Rule 4 of CLAUDE.md, generated around this corpus's own claim taxonomy.

    The ✅/❌ pair and the folder caveat are the parts that make the rule land, so
    they are generated as TODOs rather than omitted — kb_audit.py's scaffold-todo
    check then refuses to call the KB finished until they are written for real.
    """
    if declined:
        # Explicitly "none": a decision, not an omission. No TODO — the audit should not
        # nag forever about a question that was asked and answered.
        return "\n".join([
            "4. *One kind of claim.* This corpus was set up as making a single kind of claim, so",
            "   there is no taxonomy to label answers against. If that stops being true — a",
            "   commentary layer, an internal memo, your own synthesis filed next to the sources —",
            "   name the kinds here and say which one each answer is making.",
        ])
    if not claims:
        return "\n".join([
            "4. TODO: does this corpus mix *kinds* of claim (what an authority requires vs. what a",
            "   commentator argues vs. what you concluded)? If so, name them here and say which one",
            "   an answer is making — conflating two kinds is the failure this rule exists to stop.",
            "   If it genuinely has one kind, replace this rule with a line saying so.",
        ])
    lines = [
        "4. **Separate the kinds of claim, and label which one you're making.** This material mixes",
        "   them constantly, and conflating any two produces confidently wrong answers:",
    ]
    for label, where in claims:
        lines.append(f"   - **{label}** — {where}.")
    lines += [
        "   TODO: for each, say what it outranks and what it cannot settle — that ordering is the",
        "   whole point of the taxonomy, and it is project-specific.",
        '   "X requires this" and "X recommends this" are different claims with different',
        "   consequences. Say which one you mean.",
        "   - ✅ TODO: an answer naming its claim type and its authority.",
        "   - ❌ TODO: the same answer with the claim type dropped — what it misleads the reader into.",
        "   **Folder is a strong hint, not proof.** TODO: name the document here whose folder and",
        "   claim type disagree (most corpora have one), or state plainly that none does.",
    ]
    return "\n".join(lines)


def render(tmpl: str, subs: dict[str, str]) -> str:
    out = tmpl
    for k, v in subs.items():
        out = out.replace("{{" + k + "}}", v)
    return out


def keep(dest: Path) -> None:
    """Save a file --force is about to replace as <name>.bak (then .bak2, ...), never
    overwriting an earlier backup, so a second --force can't lose the original."""
    if not dest.exists():
        return
    bak, n = dest.with_name(dest.name + ".bak"), 1
    while bak.exists():
        n += 1
        bak = dest.with_name(f"{dest.name}.bak{n}")
    shutil.copy2(dest, bak)


def templates_digest(skill: Path) -> str:
    """A KB's map and playbook can fall behind the templates between releases too."""
    h = hashlib.sha256()
    for t in sorted((skill / "templates").glob("*.tmpl")):
        h.update(t.name.encode() + b"\0" + t.read_bytes())
    return h.hexdigest()[:12]


def skill_version(skill: Path) -> str:
    """The plugin release this skill ships in, or "" for a copy outside a plugin."""
    try:
        return json.loads((skill.parent.parent / ".claude-plugin" / "plugin.json")
                          .read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return ""


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("target", help="directory to scaffold (created if absent)")
    p.add_argument("--name", required=True, help="human-readable project name")
    p.add_argument("--layout", default="research", choices=[*LAYOUTS, "custom"])
    p.add_argument("--folders", help="custom content folders, comma-separated (layout=custom)")
    p.add_argument("--group-label", help="what items are grouped by: week, phase, volume, sprint")
    p.add_argument("--categories", help="manifest categories, comma-separated")
    p.add_argument(
        "--claim-types",
        help='kinds of claim this corpus mixes: "Label=where it lives;Label=where it lives". '
             '"none" for a corpus with one kind of claim. Default: the layout\'s preset',
    )
    p.add_argument(
        "--source-scheme", choices=sorted(SOURCE_SCHEMES),
        help="what a source id and version token look like here (default: the layout's preset)",
    )
    p.add_argument("--force", action="store_true", help="scaffold into a dir that already has a CLAUDE.md (replaced files are kept as .bak; a KB with captured items is never overwritten)")
    args = p.parse_args()

    if args.layout == "custom":
        if not args.folders:
            print("--layout custom requires --folders a,b,c", file=sys.stderr)
            return 2
        folders = {f.strip(): "TODO: describe" for f in args.folders.split(",") if f.strip()}
        group_label = args.group_label or "group"
        categories = [c.strip() for c in (args.categories or "primary,reference,admin").split(",")]
        preset_claims: list[tuple[str, str]] = []
        preset_scheme = None
    else:
        spec = LAYOUTS[args.layout]
        folders = dict(spec["folders"])
        overrode_folders = bool(args.folders)
        if overrode_folders:
            folders = {f.strip(): "TODO: describe" for f in args.folders.split(",") if f.strip()}
        group_label = args.group_label or spec["group_label"]
        categories = (
            [c.strip() for c in args.categories.split(",")] if args.categories else list(spec["categories"])
        )
        # A preset taxonomy points at the preset's folders. If those were replaced,
        # its pointers name directories that don't exist — worse than no taxonomy,
        # because it reads as authoritative. Fall back to asking, unless the caller
        # supplied their own --claim-types.
        preset_claims = [] if overrode_folders else list(CLAIM_TYPES.get(args.layout, []))
        preset_scheme = spec.get("source_scheme")

    declined = bool(args.claim_types) and args.claim_types.strip().lower() == "none"
    if args.claim_types is None:
        claims = preset_claims
    elif declined:
        claims = []
    else:
        claims = parse_claim_types(args.claim_types)

    scheme = args.source_scheme or preset_scheme
    spelling = SOURCE_SCHEMES.get(scheme or "", {})

    root = Path(args.target).expanduser().resolve()
    existing = root / "sources" / "manifest.json"
    if existing.exists():
        try:
            old = json.loads(existing.read_text(encoding="utf-8"))
            live = bool(old.get("items") or old.get("known_upcoming"))
        except ValueError:
            live = True
        if live:
            # --force is for a folder that happens to have a CLAUDE.md, never for a KB
            # with captured work in it: re-scaffolding would reset its manifest.
            print(
                f"{root} is already a knowledge base with items in its manifest — kb_init never "
                "overwrites one, even with --force. Refresh its tools with tools/kb_sync.py.",
                file=sys.stderr,
            )
            return 1
    if (root / "CLAUDE.md").exists() and not args.force:
        print(
            f"{root}/CLAUDE.md already exists — refusing to overwrite. Pass --force if you mean it.",
            file=sys.stderr,
        )
        return 1

    today = date.today().isoformat()
    subs = {
        "NAME": args.name,
        "DATE": today,
        "SLUG": slugify(args.name),
        "CLAIM_RULE": claim_rule(claims, declined),
        "VERSION_TOKEN": spelling.get("version", "TODO: this source's own version token"),
    }

    # --- folders ---
    for d in ["sources", "connections", "my-work", "templates", "tools", *folders]:
        (root / d).mkdir(parents=True, exist_ok=True)
        if not any((root / d).iterdir()):
            (root / d / ".gitkeep").touch()  # so a clone keeps the folders the map lists

    # --- directory map for CLAUDE.md ---
    rows = [
        "| `sources/` | **Original, untouched** files + `SOURCES.md` (canonical URLs) + "
        "`manifest.json` (capture-status ground truth; items change only via `tools/manifest.py`, config fields by hand). "
        "Convert from here; never edit. |"
    ]
    rows += [f"| `{name}/` | {desc} |" for name, desc in folders.items()]
    rows += [
        "| `connections/` | The connection graph: one file per relationship + `CONNECTIONS.md`. KB-native. |",
        "| `my-work/` | **The user's own output**, subfoldered by type. Not corpus material — keep separate. |",
        "| `templates/` | The document + connection templates this KB files to. |",
        "| `tools/` | `manifest.py` (capture status), `kb_audit.py` (whole-KB health check), "
        "`kb_index.py` (generate the Index from the docs), `check_links.py` (link linter), "
        "`kb_scan.py` (enumerate a local pile), `kb_sync.py` (refresh these from the skill). |",
    ]
    subs["DIR_MAP"] = "\n".join(rows)

    # --- templated files ---
    for tmpl_name, dest in [
        ("CLAUDE.md.tmpl", root / "CLAUDE.md"),
        ("UPDATE-PLAYBOOK.md.tmpl", root / "UPDATE-PLAYBOOK.md"),
        ("SOURCES.md.tmpl", root / "sources" / "SOURCES.md"),
        ("CONNECTIONS.md.tmpl", root / "connections" / "CONNECTIONS.md"),
    ]:
        keep(dest)
        dest.write_text(render((TEMPLATES / tmpl_name).read_text(encoding="utf-8"), subs), encoding="utf-8")

    # Templates travel with the KB so the conventions are visible locally. They live in
    # templates/, never in sources/ — sources/ holds originals only and is never edited.
    keep(root / "templates" / "TEMPLATE-document.md")
    (root / "templates" / "TEMPLATE-document.md").write_text(
        render((TEMPLATES / "doc.md.tmpl").read_text(encoding="utf-8"), {**subs, "ID": "TODO", "TITLE": "TODO", "CAPTURED": "YYYY-MM-DD"}),
        encoding="utf-8",
    )
    keep(root / "templates" / "TEMPLATE-connection.md")
    (root / "templates" / "TEMPLATE-connection.md").write_text(
        (TEMPLATES / "connection.md.tmpl").read_text(encoding="utf-8"), encoding="utf-8"
    )

    # L4 is the point of the whole thing; say so where the user will see it.
    keep(root / "my-work" / "README.md")
    (root / "my-work" / "README.md").write_text(
        f"# {args.name} — my work\n\n"
        "Output written *using* the KB: drafts, posts, memos, papers. Subfolder by type.\n\n"
        "- Not corpus material. Never cited as a source, never converted into the content layers.\n"
        "- Every file opens with frontmatter: date, the brief/prompt it answers, and the KB\n"
        "  sources it drew on — so a later reader can retrace the claim.\n"
        "- Saved here the moment a piece is final, without being asked.\n",
        encoding="utf-8",
    )

    gitignore = root / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(
            ".DS_Store\n__pycache__/\n*.pyc\n.venv/\n*.scratch.json\nsources/manifest.json.lock\n*.bak\n*.bak[0-9]*\n",
            encoding="utf-8",
        )

    # Connections can't be rebuilt from the sources, so a new KB starts under version
    # control. Nothing is committed here; each sweep commits its own work.
    setup_notes = []
    if shutil.which("git"):
        inside = subprocess.run(["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
                                capture_output=True).returncode == 0
        if not inside and subprocess.run(["git", "init", "-q", str(root)]).returncode == 0:
            setup_notes.append("Ran git init (nothing committed yet).")
    settings = root / ".claude" / "settings.json"
    if not settings.exists():
        settings.parent.mkdir(exist_ok=True)
        settings.write_text(
            json.dumps({"permissions": {"allow": ["Bash(python3 tools/*)"]}}, indent=2) + "\n",
            encoding="utf-8",
        )
        setup_notes.append("Wrote .claude/settings.json so `python3 tools/*` runs without "
                           "permission prompts in this KB.")

    # --- manifest ---
    manifest = {
        "_comment": (
            "Single source of truth for capture status. Change items via tools/manifest.py — "
            "use `manifest.py status` so the list stays well-formed and sorted. The config "
            "fields (id_scheme, source_scheme, version_token, categories, audit) are yours to "
            "edit by hand. See UPDATE-PLAYBOOK.md Steps 2 and 5."
        ),
        "project": args.name,
        "updated": today,
        "id_scheme": (
            f"{scheme}: {spelling['id']}" if spelling
            else "TODO: what uniquely and stably identifies a source here (URL, DOI, record id, file hash)"
        ),
        "source_scheme": scheme or "TODO: drive | git | http | file | doi | api",
        "version_token": (
            spelling.get("version") if spelling
            else "TODO: the source-native token that changes when the source changes"
        ),
        "group_label": group_label,
        "categories": categories,
        "audit": {
            "_comment": (
                "tools/kb_audit.py config. content_dirs (optional): where derived docs live; "
                "left out, it's every top-level dir that isn't a layer folder, so a folder you "
                "add later is picked up. ignore: paths exempt from the "
                "orphan/frontmatter checks — KB-native docs that live inside a content folder, "
                "like a task playbook. native: folders of docs the KB writes itself (research "
                "notes, memos) — indexed like any doc but needing no manifest item. map_file: where the facts, verification log, spine and "
                "sweep date are checked — keep it on the real map even after the index rows move "
                "out. indexes: optional; one `## Index` over everything by default, or declare "
                "several, each with its own section, dirs, and key (any frontmatter field, e.g. "
                "week or unit) — see the skill's references/conventions.md."
            ),
            "ignore": [],
            "native": [] if args.folders else LAYOUTS.get(args.layout, {}).get("native", []),
            "map_file": "CLAUDE.md",
        },
        "items": [],
        "known_upcoming": [],
    }
    # kb_sync compares this against the skill to say when the map and playbook predate it.
    version = skill_version(Path(__file__).resolve().parent.parent)
    if version:
        manifest["kb_version"] = version
    manifest["kb_templates"] = templates_digest(Path(__file__).resolve().parent.parent)
    keep(root / "sources" / "manifest.json")
    (root / "sources" / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

    # --- tools ---
    for script in ("manifest.py", "check_links.py", "kb_audit.py", "kb_index.py",
                   "kb_scan.py", "kb_sync.py"):
        keep(root / "tools" / script)
        shutil.copy2(SKILL_DIR / "scripts" / script, root / "tools" / script)
        (root / "tools" / script).chmod(0o755)

    print(f"Scaffolded {args.name} at {root}\n")
    print("  " + "\n  ".join(sorted(p.name + "/" for p in root.iterdir() if p.is_dir())))
    for note in setup_notes:
        print(note)
    print("\nNext (do these now, don't leave the skeleton):")
    print("  1. Fill CLAUDE.md's mandate, framing, project facts, and directory map — no TODOs left.")
    if claims:
        print("     Rule 4's claim taxonomy is seeded but its ordering and ✅/❌ pair are TODO: write")
        print("     them, or the rule is a list of labels nobody can apply.")
    elif not declined:
        print("     Rule 4 asks whether this corpus mixes kinds of claim: answer it, writing the")
        print("     buckets out (or regenerate with --claim-types).")
    print("  2. Fill UPDATE-PLAYBOOK.md Steps 1-4 with how this material actually arrives.")
    print("  3. Check manifest.json's id_scheme / source_scheme / version_token against the real")
    print("     source — the preset is a guess, and version_token is what makes staleness detectable.")
    print("  4. Capture the first sources; `python3 tools/manifest.py pending` shows the gap list.")
    print("  5. `python3 tools/kb_audit.py --strict` — unfilled TODOs are warnings, so")
    print("     --strict is what actually fails on them. Finish until it is clean.")
    print("\nAlready have the files? `python3 tools/kb_scan.py DIR --out /tmp/scan.json --id path`")
    print("(or --id hash; pick one and never mix), then `manifest.py import /tmp/scan.json")
    print("--category CATEGORY` to park the whole pile as pending. See SKILL.md's Adopt section.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
