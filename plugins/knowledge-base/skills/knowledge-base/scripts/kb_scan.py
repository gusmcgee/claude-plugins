#!/usr/bin/env python3
"""Enumerate a local pile of files into the capture loop's Step-1 JSON.

The capture loop assumes you can list the corpus with stable ids. For a remote
source that's a scrape; for the most common case — a folder of PDFs, exports, or
notes someone already has — it's this. Output feeds straight into:

    kb_scan.py ~/Downloads/corpus --out /tmp/scan.json
    python3 tools/manifest.py diff   /tmp/scan.json     # what's new
    python3 tools/manifest.py import /tmp/scan.json     # park it all as pending

Usage:
  kb_scan.py DIR [--out FILE] [--id path|hash] [--all] [--ext pdf,docx] [--quiet]

## Choosing an id scheme — this is the decision that matters

  --id path  (default)  the file's path relative to DIR. Stable while nobody
                        renames or moves anything; readable in the manifest; a
                        rename looks like a brand-new item plus an orphan.
Every record carries a "version" token (mtime+size+sha256) so `manifest.py diff` can report not just new files
but captured ones whose bytes have changed since capture.

  --id hash             sha256 of the file's bytes, first 12 hex. Survives any
                        rename or reorganization; changes the moment the file is
                        edited or re-exported, so a corrected v2 looks new.

Rule of thumb: a settled archive you control -> path. Files that arrive with
generated or inconsistent names (downloads, email attachments, exports) -> hash.
Record whichever you pick in manifest.json's id_scheme and never mix the two in
one KB — the manifest can't tell them apart, and half your corpus silently
stops being diffable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

# extension -> the "type" recorded in the manifest
TYPES = {
    ".pdf": "pdf", ".epub": "ebook", ".docx": "doc", ".doc": "doc", ".rtf": "doc",
    ".pptx": "slides", ".ppt": "slides", ".key": "slides",
    ".xlsx": "sheet", ".xls": "sheet", ".csv": "data", ".tsv": "data", ".json": "data",
    ".md": "markdown", ".txt": "text", ".html": "html", ".htm": "html",
    ".eml": "email", ".vtt": "transcript", ".srt": "transcript",
    ".mp3": "audio", ".m4a": "audio", ".wav": "audio",
    ".mp4": "video", ".mov": "video",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".tif": "image", ".tiff": "image",
}
# without --all, only things that plausibly hold content worth converting
DEFAULT_EXTS = {
    ".pdf", ".epub", ".docx", ".doc", ".rtf", ".pptx", ".ppt",
    ".md", ".txt", ".html", ".htm", ".eml", ".mbox", ".vtt", ".srt", ".csv", ".tsv", ".json",
    ".rst", ".org", ".tex", ".ipynb", ".bib",
    ".xlsx", ".xls", ".ods", ".odt", ".odp", ".pages", ".numbers", ".key",
    # Audio, video and archives can't be read directly, but they're sources to triage.
    ".m4a", ".mp3", ".wav", ".mp4", ".mov", ".zip",
}
SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules", ".obsidian", ".Trash"}
SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
# the KB's own bookkeeping is not corpus material, even when scanning sources/; a pile's own
# SOURCES.md or TEMPLATE-NDA.docx is, so these are skipped only inside a KB
KB_FILES = {
    "SOURCES.md", "manifest.json", "CLAUDE.md", "UPDATE-PLAYBOOK.md", "CONNECTIONS.md",
    "manifest.json.bak", "manifest.json.lock",
}
SKIP_PREFIXES = ("TEMPLATE-",)


def in_kb(p: Path) -> bool:
    return any((d / "sources" / "manifest.json").is_file()
               or (d.name == "sources" and (d / "manifest.json").is_file())
               for d in p.parents)


# Older Keynote, Pages and Numbers documents are folders; each one is a single source.
PACKAGES = {".key", ".pages", ".numbers"}


def package_files(p: Path) -> list[Path]:
    """What a package holds, minus the Finder and AppleDouble litter that changes without it."""
    return sorted(f for f in p.rglob("*") if f.is_file() and f.name not in SKIP_NAMES
                  and not any(x.startswith((".", "~$")) for x in f.relative_to(p).parts))


def sha12(p: Path) -> str:
    h = hashlib.sha256()
    files = package_files(p) if p.is_dir() else [p]
    for x in files:
        if x != p:
            h.update(str(x.relative_to(p)).encode() + b"\0")
        with open(x, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    return h.hexdigest()[:12]


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("dir", help="directory to enumerate")
    ap.add_argument("--out", help="write JSON here (default: stdout)")
    ap.add_argument("--id", choices=["path", "hash"], default="path", dest="id_mode")
    ap.add_argument("--all", action="store_true", help="every file type, not just the default source formats")
    ap.add_argument("--ext", help="comma-separated extensions to include, e.g. pdf,docx")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    root = Path(args.dir).expanduser().resolve()
    if not root.is_dir():
        print(f"{root} is not a directory.", file=sys.stderr)
        return 2

    if args.ext:
        exts = {"." + e.strip().lstrip(".").lower() for e in args.ext.split(",") if e.strip()}
    elif args.all:
        exts = None
    else:
        exts = DEFAULT_EXTS

    items, collisions, left_out = [], {}, {}
    unreadable: list[str] = []
    hidden = 0
    for p in sorted(root.rglob("*")):
        parts = p.relative_to(root).parts
        package = p.is_dir() and p.suffix.lower() in PACKAGES
        if not (p.is_file() or package) or SKIP_DIRS & set(parts) or p.name in SKIP_NAMES \
                or any(Path(x).suffix.lower() in PACKAGES for x in parts[:-1]):
            continue
        # Dot-folders (.ipynb_checkpoints, .Trash) hold autosaves, not sources; ~$ files are
        # Office lock files.
        if any(part.startswith(".") or part == "__MACOSX" for part in p.relative_to(root).parts) \
                or p.name.startswith("~$"):
            hidden += 1
            continue
        if (p.name in KB_FILES or p.name.startswith(SKIP_PREFIXES)) and in_kb(p):
            continue
        ext = p.suffix.lower()
        if exts is not None and ext not in exts:
            left_out[ext or "(none)"] = left_out.get(ext or "(none)", 0) + 1
            continue
        # A folder copied from a Mac or a zip may spell "México" decomposed (NFD); without
        # normalizing, the same file gets two ids and a sweep shows a phantom rename.
        rel = unicodedata.normalize("NFC", str(p.relative_to(root)))
        try:
            digest = sha12(p)
        except OSError as e:
            unreadable.append(f"{rel} ({e.strerror})")
            continue
        sid = rel if args.id_mode == "path" else digest
        # Duplicates are found by CONTENT, never by id collision. Keying this on the
        # id made the check structurally dead in `--id path` mode -- where every id is
        # unique by construction -- which is the mode recommended for a settled
        # archive, i.e. exactly the dumped-for-years folder that has duplicates in it.
        collisions.setdefault(digest, []).append(rel)
        st = p.stat()
        # Version token for the `file` source scheme: what changes when the file does.
        # mtime+size is free from the stat we already do, and the content digest is
        # already computed for duplicate detection, so fold it in for an exact token.
        size = sum(f.stat().st_size for f in package_files(p)) if package else st.st_size
        version = f"{int(st.st_mtime)}+{size}+sha256:{digest}"
        items.append({
            "id": sid,
            # Notion exports end every name with a 32-hex page id.
            "name": re.sub(r"\s+", " ", re.sub(r"\s[0-9a-f]{32}$", "", unicodedata.normalize("NFC", p.stem))
                           .replace("_", " ").replace("-", " ")).strip(),
            "type": TYPES.get(ext, ext.lstrip(".") or "file"),
            "path": rel,
            "bytes": size,
            "version": version,
        })

    dupes = {k: v for k, v in collisions.items() if len(v) > 1}
    payload = json.dumps(items, indent=2) + "\n"
    if args.out:
        Path(args.out).expanduser().write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)

    if not args.quiet:
        where = args.out or "stdout"
        by_type: dict[str, int] = {}
        for i in items:
            by_type[i["type"]] = by_type.get(i["type"], 0) + 1
        print(
            f"\n{len(items)} file(s) -> {where}   ids: {args.id_mode}\n  "
            + "  ".join(f"{k}={v}" for k, v in sorted(by_type.items())),
            file=sys.stderr,
        )
        if hidden:
            print(f"\n  Skipped {hidden} hidden, lock or __MACOSX file(s).", file=sys.stderr)
        if unreadable:
            print(f"\n  Couldn't read {len(unreadable)} file(s), so they aren't listed: "
                  + ", ".join(unreadable[:10]), file=sys.stderr)
        if left_out:
            print(
                f"\n  Left out {sum(left_out.values())} file(s) by extension: "
                + "  ".join(f"{k}={v}" for k, v in sorted(left_out.items()))
                + "\n  Re-run with --all (or --ext) if any of those are sources.",
                file=sys.stderr,
            )
        if dupes:
            print(
                f"\n  {len(dupes)} group(s) of DUPLICATE files — identical content under "
                "different names:",
                file=sys.stderr,
            )
            for sid, paths in list(dupes.items())[:10]:
                print(f"    {sid}: {', '.join(paths)}", file=sys.stderr)
            if args.id_mode == "hash":
                tip = "  With hash ids each group is already one id, so the manifest holds it once."
            else:
                tip = "  Capture one and record the others as `skip --notes \"duplicate of ID\"`."
            print(tip, file=sys.stderr)
        print(
            "\n  Next: manifest.py diff FILE, then manifest.py import FILE.\n"
            f"  Record id_scheme={args.id_mode!r} in manifest.json and never mix schemes.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
