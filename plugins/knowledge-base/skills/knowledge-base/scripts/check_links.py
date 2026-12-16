#!/usr/bin/env python3
"""Link linter for a Markdown knowledge base.

NOT a runtime resolver — a hygiene check. Walks every *.md file under the KB root,
finds each Markdown link `[text](target#anchor)` whose target is a local file (or a
pure in-page `#anchor`), resolves the path relative to the file it appears in, and
verifies:
  * the target file exists, and
  * if an `#anchor` is present, some heading in that file slugifies to it
    (GitHub's rule: lowercase, drop chars that aren't word/space/hyphen,
    spaces -> hyphens, multiple hyphens preserved).

Links inside fenced code blocks and inline code spans are illustrative examples,
not real links, and are skipped.

Prints one line per dangling link as `path:line -> target`. Exit code 1 if any
dangling link is found, else 0. Read-only; run after editing connections and at
the end of every capture sweep — or via kb_audit.py, which folds this in.

Directories to skip beyond the defaults go in sources/manifest.json under
audit.skip_dirs — configuration, so no KB has to fork this file.

Usage:  check_links.py [ROOT] [--quiet]   # ROOT defaults to the KB root found from cwd
"""
from __future__ import annotations

import json
import re
from urllib.parse import unquote
import sys
from pathlib import Path

# [text](target) and ![alt](image) — capture the target. It may be wrapped in <...> and
# followed by a "title", as CommonMark allows.
LINK_RE = re.compile(r'''\[[^\]]*\]\(\s*(<[^>]+>|(?:[^()\s]|\([^()\s]*\))+)(?:\s+"[^"]*")?\s*\)''')
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
# inline code spans (`...`) hold format *examples*, not real links — skip them
CODE_SPAN_RE = re.compile(r"`[^`]*`")
# fenced blocks (``` or ~~~) hold examples too — templates and playbooks are full of
# illustrative links that point nowhere on purpose
FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__", ".obsidian"}
# TEMPLATE-*.md hold placeholder links by design, not real ones
SKIP_FILE_RE = re.compile(r"^TEMPLATE-")


def is_original(root: Path, p: Path) -> bool:
    """An original filed in sources/ keeps its links as published, broken or not;
    it can't be edited to fix them. SOURCES.md is the KB's own and stays checked."""
    rel = p.relative_to(root).parts
    return len(rel) > 1 and rel[0] == "sources" and p.name != "SOURCES.md"


def skip_dirs_for(root: Path) -> set[str]:
    """SKIP_DIRS plus anything the project adds via manifest.json's audit.skip_dirs.

    Configuration, not a code fork: a KB that needs to exclude an extra directory
    says so in its manifest, so tools/ stays refreshable from the skill.
    """
    extra: list[str] = []
    mf = root / "sources" / "manifest.json"
    if mf.exists():
        try:
            extra = (json.loads(mf.read_text(encoding="utf-8")).get("audit") or {}).get(
                "skip_dirs", []
            )
        except (OSError, ValueError):
            extra = []
    return SKIP_DIRS | {str(d) for d in extra}


def find_root(start: Path) -> Path:
    for d in [start, *start.parents]:
        if (d / "sources" / "manifest.json").exists() or (d / ".git").exists():
            return d
    return start


def slugify(heading: str) -> str:
    """Replicate GitHub's heading-anchor slug algorithm."""
    # GitHub slugs the rendered text: [Issues](x.md) and ![alt](x.png) become their text.
    s = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading).strip().lower()
    # strip Markdown emphasis/code markers so `**A**` and `` `A` `` match text A
    s = s.replace("`", "").replace("*", "").replace("_", "")
    # drop anything that isn't a word char, whitespace, or hyphen
    s = re.sub(r"[^\w\s-]", "", s, flags=re.UNICODE)
    # whitespace -> hyphens (multiple hyphens are NOT collapsed, matching GitHub)
    s = re.sub(r"\s", "-", s)
    return s


def headings_of(path: Path) -> set[str]:
    slugs: set[str] = set()
    seen: dict[str, int] = {}
    try:
        fence = None
        for line in path.read_text(encoding="utf-8").splitlines():
            # A "## x" inside a fenced block renders as code, so it's no anchor.
            f = FENCE_RE.match(line)
            if f:
                fence = fence_step(fence, f.group(1))
                continue
            m = None if fence else HEADING_RE.match(line)
            if m:
                # GitHub suffixes repeated headings: methods, methods-1, methods-2.
                base = slugify(m.group(2))
                n = seen.get(base, 0)
                seen[base] = n + 1
                slugs.add(base if n == 0 else f"{base}-{n}")
    except OSError:
        pass
    return slugs


def fence_step(fence: str | None, run: str) -> str | None:
    """CommonMark: only a run of the same character, at least as long, closes a fence."""
    if fence is None:
        return run
    return None if run[0] == fence[0] and len(run) >= len(fence) else fence


def is_local(target: str) -> bool:
    return not target.startswith(("http://", "https://", "mailto:", "tel:", "ftp://", "#!",
                                   "data:", "//"))


def main() -> int:
    if "-h" in sys.argv or "--help" in sys.argv:
        print(__doc__)
        return 0
    argv = [a for a in sys.argv[1:] if a != "--quiet"]
    quiet = "--quiet" in sys.argv
    root = Path(argv[0]).resolve() if argv else find_root(Path.cwd())
    skip = skip_dirs_for(root)
    md_files = sorted(
        p
        for p in root.rglob("*.md")
        if not skip & set(p.relative_to(root).parts) and not SKIP_FILE_RE.match(p.name)
        and not is_original(root, p)
    )
    if not md_files:
        if not quiet:
            print(f"No markdown files under {root}.")
        return 0

    heading_cache: dict[Path, set[str]] = {}
    dangling: list[str] = []

    for md in md_files:
        rel = md.relative_to(root)
        fence: str | None = None
        for lineno, line in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
            m = FENCE_RE.match(line)
            if m:  # opening or closing a fenced block
                fence = fence_step(fence, m.group(1))
                continue
            if fence is not None:  # inside a fenced example — not real links
                continue
            line = CODE_SPAN_RE.sub("", line)  # drop `code` examples before scanning
            for target in LINK_RE.findall(line):
                target = target.strip()
                if target.startswith("<") and target.endswith(">"):
                    target = target[1:-1]
                if not is_local(target):
                    continue
                path_part, _, anchor = target.partition("#")
                if path_part == "":
                    dest = md  # pure in-page anchor
                else:
                    dest = (md.parent / unquote(path_part)).resolve()
                    if not dest.exists():
                        dangling.append(f"{rel}:{lineno} -> {target}  (missing file)")
                        continue
                if anchor and dest.suffix == ".md":
                    if dest not in heading_cache:
                        heading_cache[dest] = headings_of(dest)
                    if slugify(anchor) not in heading_cache[dest]:
                        dangling.append(f"{rel}:{lineno} -> {target}  (missing anchor)")

    if dangling:
        print(f"Dangling links ({len(dangling)}):")
        for d in dangling:
            print(f"  {d}")
        return 1
    if not quiet:
        print(f"OK — no dangling links across {len(md_files)} markdown files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
