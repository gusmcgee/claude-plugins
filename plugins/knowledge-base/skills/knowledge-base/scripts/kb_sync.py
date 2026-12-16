#!/usr/bin/env python3
"""Keep a KB's tools/ in step with the knowledge-base skill.

kb_init.py copies the scripts *into* the KB so it works without the skill
installed. The cost of that is drift: improve a script in the skill and every KB
built from it keeps running last year's copy, silently. This is the upgrade path.

  kb_sync.py                 # report drift between this KB's tools/ and the skill
  kb_sync.py --apply         # overwrite the KB's copies with the skill's
  kb_sync.py --reverse       # show what the KB has that the skill doesn't (diff only)

The skill is resolved in this order, first hit wins:

  1. --skill-dir PATH
  2. <kb-root>/.claude/skills/knowledge-base/   (vendored — travels with the KB)
  3. $KB_SKILL_DIR
  4. ~/.claude/skills/knowledge-base/           (personal install)
  5. ~/.claude/plugins/cache/*/knowledge-base/   (plugin install, newest version)

Vendored first, deliberately: a KB that someone clones has no personal install to
sync from, and a KB that ships its own skill should upgrade from the copy that
travels with it. To upgrade a vendored skill, copy a newer one over
<kb-root>/.claude/skills/knowledge-base/ and re-run this.

Local filename conventions are preserved: a KB that calls it tools/check-links.py
keeps that name. Run from inside the KB, or pass --root.

If a tool differs because the KB *needed* a change, that change belongs upstream
in the skill (or in manifest.json config), not in the local copy — otherwise
--apply will overwrite it on the next upgrade. `--reverse` prints the diff so you
can port it before that happens.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

HOME_SKILL = Path.home() / ".claude" / "skills" / "knowledge-base"
PLUGIN_CACHE = Path.home() / ".claude" / "plugins" / "cache"
VENDORED = Path(".claude") / "skills" / "knowledge-base"
SCRIPTS = ("manifest.py", "check_links.py", "kb_audit.py", "kb_index.py", "kb_scan.py",
           "kb_sync.py")


def find_root(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    start = Path.cwd()
    for d in [start, *start.parents]:
        if (d / "sources" / "manifest.json").exists():
            return d
    print("No sources/manifest.json found walking up from cwd. Pass --root.", file=sys.stderr)
    raise SystemExit(2)


def plugin_skill() -> Path | None:
    """The skill inside the most recently installed version of the knowledge-base plugin.

    Old versions can linger in the cache next to the current one, so newest wins.
    """
    found = PLUGIN_CACHE.glob("*/knowledge-base/*/skills/knowledge-base")
    found = [p for p in found if (p / "scripts").is_dir()]
    return max(found, key=lambda p: p.parent.parent.stat().st_mtime) if found else None


def skill_dir(explicit: str | None, root: Path) -> tuple[Path, str]:
    """Locate the skill: explicit -> vendored in the KB -> $KB_SKILL_DIR -> personal
    install -> plugin install.

    Vendored beats personal because a cloned KB has no ~/.claude to sync from, and a
    KB that carries its own skill should upgrade from the copy that travels with it.
    """
    candidates: list[tuple[Path, str]] = []
    if explicit:
        candidates.append((Path(explicit).expanduser(), "--skill-dir"))
    else:
        candidates.append((root / VENDORED, "vendored in this KB"))
        if os.environ.get("KB_SKILL_DIR"):
            candidates.append((Path(os.environ["KB_SKILL_DIR"]).expanduser(), "$KB_SKILL_DIR"))
        candidates.append((HOME_SKILL, "personal install"))
        candidates.append(
            (plugin_skill() or PLUGIN_CACHE / "*" / "knowledge-base" / "*" / "skills" / "knowledge-base",
             "plugin install")
        )

    for p, origin in candidates:
        if (p / "scripts").is_dir():
            return p.resolve(), origin

    print(
        "No skill scripts found. Looked in:\n  "
        + "\n  ".join(f"{p}/scripts  ({origin})" for p, origin in candidates)
        + "\nPass --skill-dir PATH.",
        file=sys.stderr,
    )
    raise SystemExit(2)


def local_for(tools: Path, name: str) -> Path | None:
    """The KB's copy of a skill script, under whichever naming it uses."""
    for cand in (name, name.replace("_", "-")):
        if (tools / cand).exists():
            return tools / cand
    return None


def skill_version(skill: Path) -> str:
    """The plugin release this skill ships in, or "" for a copy outside a plugin."""
    try:
        return json.loads((skill.parent.parent / ".claude-plugin" / "plugin.json")
                          .read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return ""


def templates_digest(skill: Path) -> str:
    """A KB's map and playbook can fall behind the templates between releases too."""
    h = hashlib.sha256()
    for t in sorted((skill / "templates").glob("*.tmpl")):
        h.update(t.name.encode() + b"\0" + t.read_bytes())
    return h.hexdigest()[:12]


def template_note(root: Path, skill: Path) -> None:
    """kb_sync refreshes tools/, but CLAUDE.md and the playbook are the KB's own once
    filled in, so newer templates can only be merged by hand."""
    new = skill_version(skill)
    digest = templates_digest(skill)
    try:
        m = json.loads((root / "sources" / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    old, old_digest = m.get("kb_version", ""), m.get("kb_templates", "")
    if (old_digest and old_digest != digest) or (not old_digest and new and old != new):
        print(
            f"\nTemplates: this KB's map and playbook predate the skill's templates (KB "
            f"{old or 'unversioned'}, skill {new or 'unversioned'}). Scaffold a throwaway KB "
            "with kb_init.py and the same --layout and --source-scheme, diff its CLAUDE.md, "
            "UPDATE-PLAYBOOK.md, templates/ and the headers of sources/SOURCES.md and "
            "connections/CONNECTIONS.md against this KB's, merge what's new by hand, then set "
            f'"kb_version": "{new}" and "kb_templates": "{digest}" in sources/manifest.json.'
        )


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--root", help="KB root (default: search upward)")
    ap.add_argument(
        "--skill-dir",
        help="skill location (default: vendored in the KB, then $KB_SKILL_DIR, then ~/.claude, "
        "then the plugin install)",
    )
    ap.add_argument("--apply", action="store_true", help="overwrite the KB's copies")
    ap.add_argument("--reverse", action="store_true", help="diff local against skill, don't write")
    args = ap.parse_args()

    root = find_root(args.root)
    skill, origin = skill_dir(args.skill_dir, root)
    tools = root / "tools"
    tools.mkdir(exist_ok=True)

    same, stale, missing = [], [], []
    for name in SCRIPTS:
        src = skill / "scripts" / name
        if not src.exists():
            continue
        dst = local_for(tools, name)
        if dst is None:
            missing.append((name, src))
        elif dst.read_bytes() == src.read_bytes():
            same.append(dst.name)
        else:
            stale.append((dst, src))

    if args.reverse:
        for dst, src in stale:
            print(f"\n=== {dst.name}: local vs skill ===")
            sys.stdout.writelines(
                difflib.unified_diff(
                    src.read_text(encoding="utf-8").splitlines(keepends=True),
                    dst.read_text(encoding="utf-8").splitlines(keepends=True),
                    fromfile=f"skill/{src.name}", tofile=f"tools/{dst.name}",
                )
            )
        if not stale:
            print("No differences to show.")
        return 0

    if args.apply:
        for dst, src in stale:
            shutil.copy2(src, dst)
            dst.chmod(0o755)
            print(f"  updated  tools/{dst.name}")
        for name, src in missing:
            dst = tools / name
            shutil.copy2(src, dst)
            dst.chmod(0o755)
            print(f"  added    tools/{dst.name}")
        if not stale and not missing:
            print("Already current — nothing to apply.")
        else:
            print(f"\nSynced from {skill}. Re-run tools/kb_audit.py to confirm nothing broke.")
            # This run used the OLD kb_sync's list of scripts. If the skill has since
            # added one, this pass replaced kb_sync.py but could not know to copy it.
            if any(dst.name.replace("-", "_") == "kb_sync.py" for dst, _ in stale):
                print(
                    "kb_sync.py itself was updated — run it once more, in case the new "
                    "version ships scripts this one didn't know about."
                )
        template_note(root, skill)
        return 0

    print(f"skill: {skill}  ({origin})")
    if same:
        print(f"current ({len(same)}): " + ", ".join(sorted(same)))
    for dst, _ in stale:
        print(f"STALE     tools/{dst.name}  — differs from the skill's copy")
    for name, _ in missing:
        print(f"MISSING   tools/{name}  — the skill ships it, this KB doesn't have it")
    if stale or missing:
        print(
            "\nRun with --apply to refresh (--reverse first if a local copy was "
            "deliberately edited — port the change upstream instead)."
        )
        template_note(root, skill)
        return 1
    print("\nAll tools match the skill.")
    template_note(root, skill)
    return 0


if __name__ == "__main__":
    sys.exit(main())
