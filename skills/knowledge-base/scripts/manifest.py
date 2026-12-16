#!/usr/bin/env python3
"""Capture-status manifest for a knowledge base.

sources/manifest.json is the single source of truth for "have we captured this
source yet." It replaces hand-diffing an enumeration against prose indexes, which
drift silently as a corpus grows. sources/SOURCES.md remains the place for
canonical source URLs and access caveats; this file tracks capture STATUS per
stable source id, and is meant to be mutated only through this script so it stays
well-formed and sorted.

Usage:
  manifest.py diff SCRAPE.json          # ids new in an enumeration + captured ids whose
                                        #   version token has moved since capture
  manifest.py diff --ids ids.txt        # same, from a newline-delimited id list
  manifest.py diff SCRAPE.json --mark-stale   # record the version drift as a re-capture list
  manifest.py import SCRAPE.json        # seed every new id as pending, in one shot
  manifest.py pending [--category C]    # everything not yet captured, grouped
  manifest.py list [--status S] [--category C]
  manifest.py show ID
  manifest.py stats                     # counts by status and category; coverage
  manifest.py check                     # captured items whose --file is missing on disk
  manifest.py upcoming add "text"        # known-upcoming items that have no id yet
  manifest.py upcoming list             # with the date each was last re-checked
  manifest.py upcoming remove 2 | --match "Week 7"
  manifest.py upcoming touch            # re-affirm all of them as still true
  manifest.py reviewed ID               # connections citing a re-captured doc re-read
  manifest.py status ID STATUS [--file F] [--also F ...] [--no-also] [--version V]
                                [--url U] [--path P] [--notes N] [--withdrawn DATE]
                                [--name N] [--type T] [--category C] [--group G]

The normal sweep is: `diff` to see the work list, `import` to park it all as
pending so nothing stays untriaged, then `status ID captured|skip` per item as you
work through it. Every write stamps the manifest's "updated" date.

One source sometimes yields more than one derived doc (a long page split into two
files, an appendix broken out). `--file` names the primary one; repeat `--also
PATH` for the rest. Every path in both is verified by `check` and by kb_audit.py,
so a second derived doc can't go untracked.

SCRAPE.json is a JSON array of {"id":..., "name":..., "type":..., "version":...}
objects — the shape the capture loop's Step 1 enumeration produces.
STATUS is one of: captured, pending, skip.

"version" is the source's own version token, whatever that is for this corpus:
a Drive modifiedTime, a commit SHA, an ETag, mtime+hash, a publisher version.
The manifest's "source_scheme" / "version_token" fields record which. Storing it at
capture time is what makes staleness *detectable* rather than remembered: `diff`
compares the enumerated token against the stored one and reports captured items
whose source has moved. `--mark-stale` writes that to the items, so `pending` lists
them as a re-capture queue and the next `status ID captured --version NEW` clears it.

The manifest is located by walking up from --root (default: cwd) for
sources/manifest.json; override with --manifest PATH or $KB_MANIFEST.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Iterator

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows has no fcntl; runs unlocked there
    fcntl = None

VALID_STATUS = {"captured", "pending", "skip"}

FIELDS = ("name", "type", "group", "category", "status", "file", "url", "version", "notes",
          "withdrawn", "path")


def files_of(item: dict) -> list[str]:
    """Every derived path an item claims: the primary --file plus any --also."""
    out = [item["file"]] if item.get("file") else []
    out += [f for f in (item.get("also") or []) if f]
    return out


def find_manifest(explicit: str | None, root: str | None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    if os.environ.get("KB_MANIFEST"):
        return Path(os.environ["KB_MANIFEST"]).expanduser().resolve()
    start = Path(root).resolve() if root else Path.cwd()
    for d in [start, *start.parents]:
        candidate = d / "sources" / "manifest.json"
        if candidate.exists():
            return candidate
    print(
        "No sources/manifest.json found walking up from "
        f"{start}. Pass --manifest PATH or run from inside the KB.",
        file=sys.stderr,
    )
    raise SystemExit(2)


def load(path: Path) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        backup = path.with_name(path.name + ".bak")
        hint = f" The last good copy is {backup.name}." if backup.exists() else ""
        sys.exit(f"{path} is not valid JSON ({e}).{hint}")


@contextmanager
def locked(path: Path) -> Iterator[None]:
    """Hold an exclusive lock for a whole load-edit-save, so parallel subagents or
    sessions updating the manifest queue up instead of overwriting each other."""
    if fcntl is None:
        yield
        return
    try:
        lock = open(path.with_name(path.name + ".lock"), "w")
    except OSError:  # a read-only checkout can still be read
        yield
        return
    with lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def save(path: Path, data: dict) -> None:
    data["updated"] = date.today().isoformat()

    def sort_key(item: dict):
        i = str(item.get("id", ""))
        return (0, int(i), "") if i.isdigit() else (1, 0, i)

    data["items"].sort(key=sort_key)
    # Write beside it and swap in, so a crash mid-write can't leave half a file,
    # and keep the previous version as .bak.
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    # mkstemp makes the file owner-only; keep the manifest's usual permissions.
    os.chmod(tmp, path.stat().st_mode & 0o777 if path.exists() else 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    if path.exists():
        # Copy, not move: the manifest must exist at every instant, or a process
        # just starting can't find it.
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    os.replace(tmp, path)


SHA_RE = re.compile(r"sha256:([0-9a-f]+)$")


def same_version(a: str, b: str) -> bool:
    """Tokens that carry a content hash (kb_scan's mtime+size+sha256) are compared
    on the hash alone: a copy, clone or restore changes mtime without changing a byte."""
    ha, hb = SHA_RE.search(a), SHA_RE.search(b)
    if ha and hb:
        return ha.group(1) == hb.group(1)
    return a == b


def categories_of(data: dict) -> set[str] | None:
    cats = data.get("categories")
    return set(cats) if cats else None


def group_label(data: dict) -> str:
    return data.get("group_label") or "group"


def group_of(data: dict, item: dict):
    """Group value, tolerating manifests that key it by its label (e.g. "week")."""
    v = item.get("group")
    if v in (None, ""):
        v = item.get(group_label(data))
    return v


def read_scrape(args: argparse.Namespace) -> list[dict]:
    if args.ids:
        with open(args.ids, encoding="utf-8") as f:
            return [{"id": line.strip()} for line in f if line.strip()]
    if not args.scrape:
        sys.exit("Give an enumeration file (JSON) or --ids FILE.")
    if not Path(args.scrape).is_file():
        sys.exit(f"No enumeration file at {args.scrape}.")
    with open(args.scrape, encoding="utf-8") as f:
        scraped = json.load(f)
    if isinstance(scraped, dict):  # tolerate {"items": [...]}
        scraped = scraped.get("items", [])
    return scraped


def cmd_diff(data: dict, path: Path, args: argparse.Namespace) -> int:
    by_id = {str(i["id"]): i for i in data["items"]}
    seen: set[str] = set()
    new_items: list[dict] = []
    changed: list[tuple[dict, str]] = []
    reverted = False
    # Several items can share a stored path (each edit under hash ids skips the last id);
    # the captured one is the file's current owner.
    by_path = {str(i["path"]): i for i in sorted(
        (i for i in data["items"] if i.get("path")), key=lambda i: i.get("status") == "captured")}
    moved: list[tuple[dict, str]] = []
    scraped = read_scrape(args)
    # Under hash ids duplicates share an id, one record per copy.
    paths_of: dict[str, set[str]] = {}
    path_at: dict[str, str] = {}
    for s in scraped:
        paths_of.setdefault(str(s.get("id") or ""), set()).add(str(s.get("path") or ""))
        if s.get("path"):
            path_at[str(s["path"])] = str(s.get("id") or "")
    for s in scraped:
        sid = str(s.get("id") or "")
        if not sid or sid in seen:
            continue
        seen.add(sid)
        item = by_id.get(sid)
        if item is None:
            new_items.append(s)
            continue
        live_path = str(s.get("path") or "")
        # If another id now sits at the stored path, the file was edited there and these
        # bytes are an old copy that survived elsewhere, not a move.
        if item.get("path") and live_path and item["path"] not in paths_of[sid] \
                and item["path"] not in path_at and item.get("status") == "captured":
            moved.append((item, " or ".join(sorted(paths_of[sid]))))
        # Version drift: the source has moved since we captured it. Only meaningful
        # for items we actually captured, and only when both tokens are present —
        # a missing token is a gap in the capture, not evidence of a change.
        live = str(s.get("version") or "")
        stored = str(item.get("version") or "")
        if (item.get("status") == "captured" and not item.get("withdrawn") and live and stored
                and not same_version(live, stored)):
            changed.append((item, live))
        elif args.mark_stale and item.get("stale") and live and same_version(live, stored):
            item.pop("stale")  # the source went back to what was captured
            reverted = True
    # The enumeration is complete by design, so a tracked id missing from it has been
    # removed, renamed or withdrawn upstream and is still being cited as current.
    gone = [i for i in data["items"]
            if i.get("status") in ("captured", "pending") and str(i["id"]) not in seen
            and not i.get("withdrawn")]
    # A session that stops after diff would otherwise forget these entirely.
    lost = [i for i in gone if i.get("status") == "captured" and i.get("stale") != "missing"]
    if args.mark_stale and lost:
        for i in lost:
            i["stale"] = "missing"
        reverted = True
    if reverted and not changed:
        save(path, data)

    skipped_gone = sum(1 for i in data["items"] if i.get("status") == "skip"
                       and str(i["id"]) not in seen and not str(i["id"]).startswith("http"))
    if skipped_gone:
        print(f"({skipped_gone} skipped id(s) are gone from this enumeration too; nothing to do.)\n")
    if gone:
        print(f"{len(gone)} tracked id(s) MISSING from this enumeration (removed, renamed or "
              "withdrawn upstream?):")
        by_sha = {m.group(1): s for s in new_items if (m := SHA_RE.search(str(s.get("version") or "")))}
        for i in gone:
            print(f"  id={str(i['id']):<12} status={i.get('status'):<9} {i.get('name', '')}")
            m = SHA_RE.search(str(i.get("version") or ""))
            if m and m.group(1) in by_sha:
                print(f"      same bytes as NEW id={by_sha[m.group(1)]['id']}: a rename")
            p = str(i.get("path") or "")
            back = by_id.get(path_at.get(p, "")) if p else None
            if back is None and p not in path_at:
                # A replaced file restored under its old name or bytes: the skipped id
                # that shares this doc is back in the pile.
                back = next((o for o in data["items"] if o.get("status") == "skip"
                             and str(o["id"]) in seen and set(files_of(o)) & set(files_of(i))), None)
            if back is not None and back is not i:
                print(f"      its path now holds tracked id={back['id']} ({back.get('status')}): "
                      "reverted to that version? Capture that id again and skip this one.")
        print("Check each at the source. A rename under path ids shows up as one missing id plus "
              "one new id; "
              "a withdrawn captured one gets `status ID captured --withdrawn YYYY-MM-DD --notes "
              "'...'`, and a pending one that's gone gets `status ID skip --notes '...'` (see the "
              "playbook's Step 2, or the skill's capture-loop.md).\n")

    if moved:
        print(f"{len(moved)} captured id(s) MOVED in the pile (same content, new path):")
        for item, live_path in moved:
            print(f"  id={str(item['id']):<12} {item['path']}  ->  {live_path}")
        print("Update each doc's `source:`, its SOURCES.md row and the original's path in "
              "sources/, then `manifest.py status ID captured --path NEW`.\n")

    if not new_items and not changed:
        print("No new ids and no version drift." if gone
              else "No new ids, no version drift — nothing to triage.")
        return 0

    if new_items:
        print(f"{len(new_items)} NEW id(s) not in {path.name}:")
        for s in new_items:
            print(f"  id={str(s['id']):<12} type={str(s.get('type', '')):<10} name={s.get('name', '')}")
            was = by_path.get(str(s.get("path") or ""))
            if was is not None and was.get("status") == "captured" and str(was["id"]) != str(s["id"]):
                kept = sorted(paths_of.get(str(was["id"]), set()))
                print(f"      at {s['path']}, where captured id={was['id']} was: edited under "
                      "hash ids? (playbook Step 2)"
                      + (f" Its old bytes survive at {', '.join(kept)}." if kept else ""))
        print(
            "\nFor each: capture it and run"
            "\n`manifest.py status ID captured --file PATH --version TOKEN` (an id that"
            "\nwasn't imported also needs --name, --type and --category),"
            "\nor mark it `manifest.py status ID skip --name ... --type ... --category CATEGORY"
            " --notes 'why'` if it isn't real content."
        )

    if changed:
        print(f"\n{len(changed)} CAPTURED id(s) whose source has changed since capture:")
        for item, live in changed:
            print(f"  id={str(item['id']):<12} {item.get('name', '')}")
            print(f"      captured at {item.get('version')}  ->  now {live}")
        if args.mark_stale:
            for item, live in changed:
                item["stale"] = live
            save(path, data)
            print("\nMarked stale — `manifest.py pending` now lists them as a re-capture queue.")
        else:
            print(
                "\nRe-capture each, then `manifest.py status ID captured --version NEW_TOKEN`."
                "\nRun with --mark-stale to record the queue so it survives this session."
            )
    return 0


def _print_grouped(data: dict, items: list[dict]) -> None:
    label = group_label(data)
    by_cat: dict[str, list[dict]] = {}
    for i in items:
        by_cat.setdefault(i.get("category") or "uncategorized", []).append(i)
    for cat in sorted(by_cat):
        print(f"\n## {cat}")
        rows = sorted(
            by_cat[cat],
            key=lambda x: (str(group_of(data, x) or ""), str(x["id"])),
        )
        for i in rows:
            gv = group_of(data, i)
            g = f"{label} {gv}" if gv not in (None, "") else "—"
            note = f" — {i['notes']}" if i.get("notes") else ""
            print(f"  [{g}] {i['name']} (id={i['id']}){note}")


def cmd_import(data: dict, path: Path, args: argparse.Namespace) -> int:
    """Park every unknown id in the manifest as pending, so nothing stays untriaged."""
    known = {str(i["id"]) for i in data["items"]}
    added = []
    for s_ in read_scrape(args):
        sid = str(s_.get("id") or "")
        if not sid or sid in known:
            continue
        known.add(sid)
        entry: dict[str, object] = {f: "" for f in FIELDS}
        entry["id"] = sid
        entry["name"] = s_.get("name") or ""
        entry["type"] = s_.get("type") or ""
        entry["category"] = args.category or s_.get("category") or ""
        entry["group"] = args.group if args.group is not None else s_.get("group")
        entry["status"] = args.status
        entry["version"] = s_.get("version") or ""
        entry["url"] = s_.get("url") or ""
        entry["notes"] = args.notes or ""
        # Under hash ids the path is the only thing tying an id to where the file sits.
        entry["path"] = s_.get("path") if s_.get("path") not in (None, sid) else ""
        data["items"].append(entry)
        added.append(entry)

    if not added:
        print("No new ids — manifest already covers the enumeration.")
        return 0
    if args.dry_run:
        print(f"Would add {len(added)} id(s) as {args.status}:")
    else:
        save(path, data)
        print(f"Added {len(added)} id(s) as {args.status}:")
    for e in added:
        print(f"  id={e['id']:<12} type={e['type']:<10} {e['name']}")
    if not args.dry_run:
        print("\nNow triage each to `captured --file PATH` or `skip --notes 'why'`.")
    return 0


def cmd_stats(data: dict, path: Path, args: argparse.Namespace) -> int:
    items = data["items"]
    by_status: dict[str, int] = {}
    by_cat: dict[str, dict[str, int]] = {}
    for i in items:
        st = i.get("status", "?")
        by_status[st] = by_status.get(st, 0) + 1
        cat = i.get("category") or "uncategorized"
        by_cat.setdefault(cat, {})[st] = by_cat.setdefault(cat, {}).get(st, 0) + 1

    print(f"{data.get('project') or path.parent.parent.name} — manifest updated {data.get('updated', '?')}")
    print(f"  {len(items)} item(s): " + "  ".join(f"{k}={v}" for k, v in sorted(by_status.items())))
    print("\n  category            captured  pending  skip")
    for cat in sorted(by_cat):
        c = by_cat[cat]
        print(f"  {cat:<20}{c.get('captured', 0):>8}{c.get('pending', 0):>9}{c.get('skip', 0):>6}")
    if data.get("known_upcoming"):
        print(f"\n  {len(data['known_upcoming'])} known upcoming item(s) with no id yet")
    triaged = by_status.get("captured", 0) + by_status.get("skip", 0)
    if items:
        print(f"\n  triaged: {triaged}/{len(items)} ({100 * triaged // len(items)}%)")
    return 0


def _upcoming_rows(data: dict) -> list[dict]:
    """known_upcoming as {text, checked} rows, accepting the bare-string form.

    Entries used to be plain strings, which is why they went stale invisibly: a
    sentence saying "not captured yet" stays readable forever and nothing marks the
    day it stopped being true. Carrying a `checked` date makes "is this still
    true?" a mechanical question kb_audit.py can ask after every sweep.
    """
    out = []
    for e in data.get("known_upcoming", []):
        out.append({"text": e, "checked": ""} if isinstance(e, str) else dict(e))
    return out


def cmd_upcoming(data: dict, path: Path, args: argparse.Namespace) -> int:
    rows = _upcoming_rows(data)
    today = date.today().isoformat()

    if args.op == "list":
        if not rows:
            print("No known-upcoming entries.")
            return 0
        for n, r in enumerate(rows, 1):
            stamp = r.get("checked") or "never re-checked"
            print(f"  [{n}] ({stamp}) {r['text']}")
        return 0

    if args.op == "clear":
        n = len(rows)
        data["known_upcoming"] = []
        save(path, data)
        print(f"Cleared {n} known-upcoming entry/entries.")
        return 0

    if args.op == "touch":
        # Re-affirm every entry as still true. Only honest right after actually
        # reading them against what the sweep just captured, which is the point:
        # the audit nags until someone does, and this is how they say they did.
        if args.match:
            hit = [r for r in rows if args.match.lower() in r["text"].lower()]
            if not hit:
                print(f"Nothing matches {args.match!r}.", file=sys.stderr)
                return 2
            for r in hit:
                r["checked"] = today
            data["known_upcoming"] = rows
            save(path, data)
            print(f"Re-checked {len(hit)} entry/entries as of {today}.")
            return 0
        for r in rows:
            r["checked"] = today
        data["known_upcoming"] = rows
        save(path, data)
        print(f"Re-checked all {len(rows)} entry/entries as of {today}.")
        return 0

    if args.op == "remove":
        if args.match is None and args.text is None:
            print("upcoming remove needs an index (1-based) or --match TEXT", file=sys.stderr)
            return 2
        if args.match:
            keep = [r for r in rows if args.match.lower() not in r["text"].lower()]
            gone = len(rows) - len(keep)
            if not gone:
                print(f"Nothing matches {args.match!r}.", file=sys.stderr)
                return 2
        else:
            try:
                n = int(args.text)
            except ValueError:
                print(f"{args.text!r} is not an index; use --match for text.", file=sys.stderr)
                return 2
            if not 1 <= n <= len(rows):
                print(f"Index {n} out of range (1..{len(rows)}).", file=sys.stderr)
                return 2
            keep = [r for i, r in enumerate(rows, 1) if i != n]
            gone = 1
        data["known_upcoming"] = keep
        save(path, data)
        print(f"Removed {gone} entry/entries; {len(keep)} left.")
        return 0

    if not args.text:
        print("upcoming add requires TEXT", file=sys.stderr)
        return 2
    if any(r["text"] == args.text for r in rows):
        print("Already listed.")
        return 0
    rows.append({"text": args.text, "checked": today})
    data["known_upcoming"] = rows
    save(path, data)
    print(f"Added: {args.text}")
    return 0


def cmd_reviewed(data: dict, path: Path, args: argparse.Namespace) -> int:
    """Record that the connections citing a re-captured doc have been re-read.

    The counterpart to the `recaptured` stamp: a claim built on a source can stop
    being true without any link breaking, so the obligation is dated rather than
    inferred, and this is how it is discharged.
    """
    for i in data["items"]:
        if str(i["id"]) == args.id:
            if not i.get("recaptured"):
                print(f"id={args.id} has no outstanding re-capture to review.")
                return 0
            i.pop("recaptured", None)
            i["connections_reviewed"] = date.today().isoformat()
            save(path, data)
            print(f"id={args.id}: connections reviewed as of {i['connections_reviewed']}.")
            return 0
    print(f"id {args.id} not in manifest.", file=sys.stderr)
    return 1


def cmd_pending(data: dict, path: Path, args: argparse.Namespace) -> int:
    items = [i for i in data["items"] if i.get("status") == "pending"]
    stale = [i for i in data["items"]
             if i.get("stale") and i.get("status") == "captured" and not i.get("withdrawn")]
    if args.category:
        items = [i for i in items if i.get("category") == args.category]
        stale = [i for i in stale if i.get("category") == args.category]

    upcoming = data.get("known_upcoming") and not args.category
    if not items and not stale and not upcoming:
        print("Nothing pending" + (f" in category {args.category!r}." if args.category else "."))
        return 0
    if items:
        _print_grouped(data, items)
    if stale:
        # Captured, but the source moved underneath it — as real a gap as an
        # uncaptured item, and invisible unless it is listed next to them.
        print("\n## stale (captured, but the source has changed since)")
        for i in sorted(stale, key=lambda x: str(x["id"])):
            print(f"  {i.get('name', '')} (id={i['id']})")
            print(f"      captured at {i.get('version')}  ->  now {i['stale']}")
    if not args.category and data.get("known_upcoming"):
        print("\n## known upcoming (no id yet)")
        for r in _upcoming_rows(data):
            stamp = r.get("checked") or "never re-checked"
            print(f"  - [{stamp}] {r['text']}")
    return 0


def cmd_list(data: dict, path: Path, args: argparse.Namespace) -> int:
    items = data["items"]
    if args.status:
        items = [i for i in items if i.get("status") == args.status]
    if args.category:
        items = [i for i in items if i.get("category") == args.category]
    if not items:
        print("No matching items.")
        return 0
    _print_grouped(data, items)
    counts: dict[str, int] = {}
    for i in data["items"]:
        counts[i.get("status", "?")] = counts.get(i.get("status", "?"), 0) + 1
    print("\n" + "  ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    return 0


def cmd_show(data: dict, path: Path, args: argparse.Namespace) -> int:
    for i in data["items"]:
        if str(i["id"]) == args.id:
            print(json.dumps(i, indent=2))
            return 0
    print(f"id {args.id} not found in manifest.", file=sys.stderr)
    return 1


def cmd_check(data: dict, path: Path, args: argparse.Namespace) -> int:
    repo = path.parent.parent
    problems: list[str] = []
    for i in data["items"]:
        if i.get("status") != "captured":
            continue
        paths = files_of(i)
        if not paths:
            problems.append(f"  id={i['id']} captured but no --file recorded ({i['name']})")
        for f in paths:
            if not (repo / f).exists():
                problems.append(f"  id={i['id']} -> {f}  (file missing) ({i['name']})")
    if problems:
        print(f"Manifest/disk mismatches ({len(problems)}):")
        print("\n".join(problems))
        return 1
    n = sum(1 for i in data["items"] if i.get("status") == "captured")
    print(f"OK — all {n} captured item(s) point at a file that exists.")
    return 0


def map_facts(data: dict, repo: Path) -> str:
    """The map's facts sections, which cite docs by title as often as by link."""
    p = repo / ((data.get("audit") or {}).get("map_file") or "CLAUDE.md")
    text = p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""
    return "\n".join(m.group(0) for m in re.finditer(
        r"^#{2,3}\s*(?:[A-Za-z][\w-]*\s+){0,3}facts\b.*?(?=^##\s|\Z)", text,
        re.MULTILINE | re.IGNORECASE | re.DOTALL))


def cited_by_connection(data: dict, repo: Path, paths: list[str]) -> bool:
    """Connections, native docs (person sheets, notes) and the map's facts are what a
    change can falsify."""
    names = {Path(p).name for p in paths}
    readers = [c.read_text(encoding="utf-8", errors="replace")
               for c in (repo / "connections").glob("*.md") if c.name != "CONNECTIONS.md"]
    for d in (data.get("audit") or {}).get("native") or []:
        readers += [c.read_text(encoding="utf-8", errors="replace")
                    for c in (repo / d.strip("/")).rglob("*.md")]
    if any(n in r for r in readers for n in names):
        return True
    facts = map_facts(data, repo).lower()
    cited = {c.strip() for c in re.findall(r"[*_]\((.*?)\s*(?:→|->|>)", facts)}
    for p in paths:
        doc = repo / p
        head = doc.read_text(encoding="utf-8", errors="replace")[:2000] if doc.is_file() else ""
        for m in re.finditer(r'^(?:title|short_title):\s*["\']?(.+?)["\']?\s*$', head, re.MULTILINE):
            if any(same_name(c, m.group(1).lower()) for c in cited):
                return True
    return any(re.search(r"(?<![\w.-])" + re.escape(n.lower()) + r"(?![\w.-])", facts) for n in names)


def same_name(a: str, b: str) -> bool:
    """A citation shortens or extends a title, but "Lecture 1" isn't "Lecture 12"."""
    return bool(a and b) and any(re.search(r"(?<!\w)" + re.escape(x) + r"(?!\w)", y)
                                 for x, y in ((a, b), (b, a)))


def joins_doc(data: dict, sid: str, paths: list[str], version: str) -> bool:
    """A newly captured id writing into a doc other captured items already claim (a new
    chat day into a channel doc) changes that doc as surely as a re-capture does. The same
    bytes under a new id are a rename, which changes nothing the connections rest on."""
    others = [i for i in data["items"] if str(i["id"]) != sid and i.get("status") == "captured"
              and set(paths) & {*([i["file"]] if i.get("file") else []), *(i.get("also") or [])}]
    # A doc fed by several ids: a rename matches one of them, not all.
    return bool(others) and not any(
        version and same_version(version, str(i.get("version") or "")) for i in others)


JOIN_NOTE = ("New material in a doc that's already captured: re-read the connections citing it, "
             "then `manifest.py reviewed {id}`.")


def cmd_status(data: dict, path: Path, args: argparse.Namespace) -> int:
    cats = categories_of(data)
    if args.category and cats and args.category not in cats:
        print(
            f"category '{args.category}' not in this manifest's categories: "
            f"{sorted(cats)}. Add it to manifest.json's \"categories\" first.",
            file=sys.stderr,
        )
        return 1

    # Paths are compared as strings everywhere, so ./papers/a.md must become papers/a.md.
    if args.file:
        args.file = os.path.normpath(args.file)
    if args.path:
        args.path = os.path.normpath(args.path)
    if args.also:
        args.also = [os.path.normpath(a) for a in args.also if a]
    for i in data["items"]:
        if str(i["id"]) == args.id:
            was_captured = i.get("status") == "captured"
            old_also = sorted(i.get("also") or [])
            moved = (args.file is not None and args.file != i.get("file")) or (
                args.version is not None and args.version != i.get("version"))
            i["status"] = args.status
            for f in FIELDS:
                v = getattr(args, f, None)
                if f != "status" and v is not None:
                    i[f] = v
            if args.no_also:
                i.pop("also", None)
            if args.also:
                i["also"] = sorted({*(i.get("also") or []), *(a for a in args.also if a)})
            # A renamed or dropped split-off doc changes what connections link to.
            moved = moved or sorted(i.get("also") or []) != old_also
            if (args.version or args.withdrawn or args.status == "skip") and i.get("stale"):
                # Re-captured at the version that made it stale: the queue entry is spent.
                i.pop("stale", None)
            # Only a new file, version or set of --also docs is a re-capture; --notes alone
            # changes nothing the connections rest on.
            # A withdrawn source asks the same question of its connections as a new version.
            if was_captured and args.status == "captured" and (moved or args.withdrawn):
                # A RE-capture: the derived doc just changed under the connections
                # built on it. Links still resolve, so nothing is broken and nothing
                # would ever flag it -- stamp the date so kb_audit.py can ask whether
                # anyone re-read the reasoning. connections/ is the one layer that
                # can't be regenerated, which makes this its only safety net.
                i["recaptured"] = date.today().isoformat()
                print(f"Re-capture noted ({i['recaptured']}): re-read the connections citing "
                      f"this doc, then `manifest.py reviewed {args.id}`.")
            elif not was_captured and args.status == "captured" \
                    and cited_by_connection(data, path.parent.parent, files_of(i)) and joins_doc(data, args.id, ([i["file"]] if i.get("file") else []) + (i.get("also") or []),
                                  str(i.get("version") or "")):
                i["recaptured"] = date.today().isoformat()
                print(JOIN_NOTE.format(id=args.id))
            save(path, data)
            print(f"Updated id={args.id} -> status={args.status}.")
            return 0

    missing = [f for f in ("name", "type", "category") if not getattr(args, f)]
    if missing:
        print(
            f"id {args.id} not in manifest; creating a new entry requires "
            f"--{', --'.join(missing)}.",
            file=sys.stderr,
        )
        return 1
    entry = {"id": args.id}
    entry.update({f: (getattr(args, f, None) or "") for f in FIELDS})
    entry["status"] = args.status
    entry["group"] = args.group if args.group else None
    if args.also:
        entry["also"] = sorted(set(args.also))
    if args.status == "captured" and cited_by_connection(data, path.parent.parent, files_of(entry)) \
            and joins_doc(data, args.id, ([args.file] if args.file else []) + (args.also or []),
                                                 args.version or ""):
        entry["recaptured"] = date.today().isoformat()
        print(JOIN_NOTE.format(id=args.id))
    data["items"].append(entry)
    save(path, data)
    print(f"Added new id={args.id} (status={args.status}).")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--manifest", help="path to manifest.json (default: search upward)")
    p.add_argument("--root", help="directory to start the upward search from")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("diff", help="ids from an enumeration not yet in the manifest")
    d.add_argument("scrape", nargs="?", help="JSON array of {id,name,type}")
    d.add_argument("--ids", help="newline-delimited id list instead of JSON")
    d.add_argument(
        "--mark-stale", action="store_true",
        help="record version drift on the items, so `pending` lists a re-capture queue",
    )
    d.set_defaults(func=cmd_diff)

    im = sub.add_parser("import", help="seed every new id from an enumeration as pending")
    im.add_argument("scrape", nargs="?", help="JSON array of {id,name,type}")
    im.add_argument("--ids", help="newline-delimited id list instead of JSON")
    im.add_argument("--status", default="pending", choices=sorted(VALID_STATUS))
    im.add_argument("--category", help="category for every imported id")
    im.add_argument("--group", help="group (week/phase/volume) for every imported id")
    im.add_argument("--notes")
    im.add_argument("--dry-run", action="store_true")
    im.set_defaults(func=cmd_import)

    stt = sub.add_parser("stats", help="counts by status and category")
    stt.set_defaults(func=cmd_stats)

    up = sub.add_parser("upcoming", help="known items that have no stable id yet")
    up.add_argument("op", choices=["add", "list", "remove", "touch", "clear"])
    up.add_argument("text", nargs="?", help="the entry (add), or its 1-based index (remove)")
    up.add_argument("--match", help="select by substring instead of index (remove, touch)")
    up.set_defaults(func=cmd_upcoming)

    rv = sub.add_parser("reviewed", help="connections citing a re-captured doc have been re-read")
    rv.add_argument("id")
    rv.set_defaults(func=cmd_reviewed)

    pe = sub.add_parser("pending", help="list everything not yet captured")
    pe.add_argument("--category")
    pe.set_defaults(func=cmd_pending)

    ls = sub.add_parser("list", help="list items, optionally filtered")
    ls.add_argument("--status", choices=sorted(VALID_STATUS))
    ls.add_argument("--category")
    ls.set_defaults(func=cmd_list)

    sh = sub.add_parser("show", help="print one manifest entry")
    sh.add_argument("id")
    sh.set_defaults(func=cmd_show)

    ck = sub.add_parser("check", help="verify captured items point at files that exist")
    ck.set_defaults(func=cmd_check)

    st = sub.add_parser("status", help="update (or insert) one manifest entry")
    st.add_argument("id")
    st.add_argument("status", choices=sorted(VALID_STATUS))
    st.add_argument("--file", help="the primary derived doc for this source")
    st.add_argument("--path", help="where the source sits in the pile (hash ids: lets diff spot moves)")
    st.add_argument(
        "--also", action="append",
        help="an additional derived doc from the same source (repeatable)",
    )
    st.add_argument(
        "--no-also", action="store_true",
        help="forget the item's --also paths first (a re-capture that dropped a split doc)",
    )
    st.add_argument(
        "--withdrawn", metavar="DATE",
        help="the source was removed or withdrawn upstream on DATE; diff stops listing it as missing",
    )
    st.add_argument("--url")
    st.add_argument(
        "--version",
        help="the source's own version token at capture time (see manifest source_scheme); "
             "setting it clears any stale mark",
    )
    st.add_argument("--notes")
    st.add_argument("--name")
    st.add_argument("--type")
    st.add_argument("--category")
    st.add_argument("--group", help="week/phase/volume this item belongs to")
    st.set_defaults(func=cmd_status)

    args = p.parse_args()
    path = find_manifest(args.manifest, args.root)
    with locked(path):
        data = load(path)
        return args.func(data, path, args)


if __name__ == "__main__":
    sys.exit(main())
