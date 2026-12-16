"""Setup steps 0 and 1, the checkpoints, and the character rules (DESIGN.md "Setup").

Also holds what `samples` and `presets` share with setup: the profile check, intake runs and the
check that keeps the skill's own drafts out of the samples (principle 8).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import sys
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Dict, List, NoReturn, Optional, Set, Tuple

from . import frontmatter, paths, store
from . import index as draft_index
from .errors import GWError, emit
from .textutil import fingerprint, normalize, now, overlap, text_hash, word_count

IGNORED_NAMES = frozenset({".DS_Store", ".localized", "Thumbs.db", "desktop.ini"})
TEXT_EXTENSIONS = frozenset({".txt", ".text", ".md", ".markdown"})
EXPORT_FIRST = {".docx": "Word", ".doc": "Word", ".pages": "Pages", ".rtf": "Rich text", ".odt": "OpenDocument",
                ".pdf": "PDF", ".gdoc": "Google Docs", ".html": "HTML", ".htm": "HTML"}
LAST_STEP = 11
STEP_NAMES = {0: "initialize", 1: "collect", 2: "clean", 3: "vet", 4: "tag", 5: "presets", 6: "self-test",
              7: "negative control", 8: "voice", 9: "style", 10: "character rules", 11: "gaps"}
LEARN_MATCH_WORDS = 20
LEARN_MATCH_SHARE = 0.4


def usage_error(message: str) -> NoReturn:
    sys.stderr.write(f"state.py: error: {message}\n")
    raise SystemExit(2)


def require_profile(profile: Path) -> None:
    """Setup in progress or finished: anything past step 0 needs the folder step 0 made."""
    if not profile.is_dir() or not ((profile / paths.VOICE).exists() or (profile / paths.SETUP_STATE).exists()):
        raise GWError("no-profile", f"no profile at {profile}")


def read_json_file(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as e:
        raise GWError("invalid-file", f"can't read {path}: {e}") from None
    except ValueError as e:
        raise GWError("invalid-file", f"{path} isn't valid JSON: {e}") from None



def init(profile: Path, args: argparse.Namespace) -> None:
    tmp = paths.tmp_profile(profile)
    for path in (profile, tmp):
        # A link would put the profile, or the cleanup's rmtree, somewhere other than the named folder.
        if path.is_symlink():
            raise GWError("refused", f"{path} is a symbolic link; give the folder's real path instead")
    try:
        if profile.exists():
            _check_reusable(profile)
        if tmp.exists():
            shutil.rmtree(tmp)
        profile.parent.mkdir(parents=True, exist_ok=True)
        tmp.mkdir()
        try:
            _build_skeleton(tmp)
            if profile.exists():
                shutil.rmtree(profile)
            os.rename(tmp, profile)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    except OSError as e:
        where = e.filename or profile
        raise GWError("refused", f"couldn't create the profile at {profile}: {e.strerror or e} ({where})") from None
    emit({"profile": str(profile)})


def _check_reusable(profile: Path) -> None:
    if not profile.is_dir():
        raise GWError("refused", f"{profile} is a file, not a folder, so setup can't put the profile there")
    if (profile / paths.SETUP_STATE).exists():
        raise GWError("refused", f"setup already started in {profile}; resume it instead of starting over")
    if (profile / paths.VOICE).exists():
        raise GWError("refused", f"{profile} already holds a profile")
    others = sorted(n for n in os.listdir(profile) if n not in IGNORED_NAMES)
    if others:
        shown = ", ".join(others[:5]) + (", ..." if len(others) > 5 else "")
        raise GWError("refused", f"{profile} already has other files ({shown}), so setup won't use it; "
                                 "pick an empty or new folder, or move those files")


def _build_skeleton(tmp: Path) -> None:
    for src in sorted(paths.TEMPLATES_DIR.iterdir()):
        # charset.json is step 10's to write from the confirmed rules; until then the guards use the
        # template's copy.
        if not src.is_file() or src.name.startswith(".") or src.name == paths.CHARSET:
            continue
        name = ".gitignore" if src.name == "gitignore" else src.name
        store.write_text(tmp, name, src.read_text(encoding="utf-8"))
    store.init_repo(tmp)
    store.write_json(tmp, paths.SETUP_STATE, {"step": 0, "run": None, "data": {}})
    store.commit(tmp, "Start setup")



def load_setup_state(profile: Path) -> Dict[str, Any]:
    if not profile.is_dir():
        raise GWError("no-profile", f"no profile at {profile}")
    if not (profile / paths.SETUP_STATE).exists():
        raise GWError("refused", f"setup isn't in progress in {profile}")
    data = store.read_json(profile, paths.SETUP_STATE)
    if (not isinstance(data, dict) or not isinstance(data.get("step"), int)
            or not isinstance(data.get("data", {}), dict)
            or not isinstance(data.get("run"), (str, type(None)))):
        raise GWError("invalid-file", ".setup-state is damaged; delete it to restart setup")
    return {"step": data["step"], "run": data.get("run"), "data": data.get("data", {})}


def checkpoint(profile: Path, args: argparse.Namespace) -> None:
    step: int = args.step
    if not 0 <= step <= LAST_STEP:
        usage_error(f"--step must be 0-{LAST_STEP}; step 12 is setup finish")
    state = load_setup_state(profile)
    if args.data is not None:
        extra = read_json_file(args.data)
        if not isinstance(extra, dict):
            raise GWError("invalid-file", "--data must hold a JSON object")
        state["data"].update(extra)
    state["step"] = step
    store.write_json(profile, paths.SETUP_STATE, state)
    store.commit(profile, f"Setup step {step}: {STEP_NAMES[step]}")
    emit({"step": step})


def finish(profile: Path, args: argparse.Namespace) -> None:
    load_setup_state(profile)
    store.remove(profile, paths.SETUP_STATE)
    store.remove(profile, paths.INTAKE)
    store.commit(profile, "Finish setup")
    emit({})


def charset_write(profile: Path, args: argparse.Namespace) -> None:
    require_profile(profile)
    data = read_json_file(args.file)
    if not isinstance(data, dict) or set(data) != {"banned", "warned", "exempt_quoted"}:
        raise GWError("invalid-file", "charset file must have exactly banned, warned and exempt_quoted")
    rules: Dict[str, Any] = {}
    for key in ("banned", "warned"):
        chars = data[key]
        if not isinstance(chars, list) or not all(isinstance(c, str) and len(c) == 1 for c in chars):
            raise GWError("invalid-file", f"{key} must be a list of single characters")
        rules[key] = list(dict.fromkeys(chars))
    if set(rules["banned"]) & set(rules["warned"]):
        raise GWError("invalid-file", "a character can't be both banned and warned")
    if not isinstance(data["exempt_quoted"], bool):
        raise GWError("invalid-file", "exempt_quoted must be true or false")
    rules["exempt_quoted"] = data["exempt_quoted"]
    store.write_json(profile, paths.CHARSET, rules)
    store.commit(profile, "Write character rules")
    emit({})



def new_run_id() -> str:
    return "r-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)


def run_dir(run: str) -> str:
    if not re.match(r"^r-[0-9a-z-]+$", run):
        raise GWError("not-found", f"no intake run {run!r}")
    return f"{paths.INTAKE}/{run}"


def load_manifest(profile: Path, run: str) -> Dict[str, Any]:
    rel = f"{run_dir(run)}/manifest.json"
    try:
        data = store.read_json(profile, rel)
    except GWError as e:
        if e.code == "not-found":
            raise GWError("not-found", f"no intake run {run!r}; run setup collect first") from None
        raise
    if not isinstance(data, dict) or not isinstance(data.get("files"), list):
        raise GWError("invalid-file", f"{rel} is damaged; collect the files again")
    return data


def save_manifest(profile: Path, run: str, manifest: Dict[str, Any]) -> None:
    store.write_json(profile, f"{run_dir(run)}/manifest.json", manifest)


def read_writing(path: Path) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """(text, date written if the file says, reason it can't be used) for one intake file."""
    ext = path.suffix.lower()
    if ext in EXPORT_FIRST:
        return None, None, f"{EXPORT_FIRST[ext]} files aren't read yet; export it as plain text"
    if ext and ext not in TEXT_EXTENSIONS and ext != ".eml":
        return None, None, "not plain text, Markdown or email (.eml)"
    try:
        raw = path.read_bytes()
    except OSError as e:
        return None, None, f"can't be opened ({e.strerror or e})"
    date: Optional[str] = None
    if ext == ".eml":
        text, date, reason = _parse_eml(raw)
    else:
        text, reason = _decode(raw)
    if text is not None and not text.strip():
        return None, None, "is empty"
    return (normalize(text) if text is not None else None), date, reason


def _decode(raw: bytes) -> Tuple[Optional[str], Optional[str]]:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16"), None
        except UnicodeDecodeError:
            return None, "isn't readable text"
    if b"\x00" in raw:
        return None, "isn't a text file"
    try:
        return raw.decode("utf-8-sig"), None
    except UnicodeDecodeError:
        return None, "isn't UTF-8 text; save it as UTF-8 and add it again"


WEAK_CHARSETS = frozenset({"us-ascii", "ascii", "latin-1", "latin1", "iso-8859-1", "iso8859-1"})


def _parse_eml(raw: bytes) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw)
        body = msg.get_body(preferencelist=("plain",))
        if body is None:
            if msg.get_body(preferencelist=("html",)) is not None:
                return None, None, "has only an HTML body; export it as plain text"
            return None, None, "has no text body"
        payload = body.get_payload(decode=True)
        charset = (body.get_content_charset() or "").lower()
        flowed = str(body.get_param("format") or "").lower() == "flowed"
        delsp = str(body.get_param("delsp") or "").lower() == "yes"
    except Exception:  # the email package raises many types on malformed input
        return None, None, "couldn't be read as an email"
    if not isinstance(payload, bytes):
        return None, None, "has no text body"
    text = _decode_strict(payload, charset)
    if text is None:
        return None, None, f"uses a text encoding that can't be read (declared {charset or 'none'})"
    text = normalize(text)
    if flowed:
        text = unflow(text, delsp)
    date: Optional[str] = None
    try:
        when = parsedate_to_datetime(str(msg.get("Date", "")))
        date = when.strftime("%Y-%m-%d")
    except (TypeError, ValueError, IndexError):
        pass
    return text, date, None


def _decode_strict(payload: bytes, charset: str) -> Optional[str]:
    """Never substitutes U+FFFD: a sample must keep the person's exact characters."""
    if not charset or charset in WEAK_CHARSETS:
        # Mail clients label UTF-8 and Windows text as ASCII or Latin-1 all the time. Valid UTF-8 is
        # almost never meant as cp1252, and cp1252 is the superset of Latin-1 such text really uses.
        attempts = ["utf-8", "cp1252"]
    else:
        attempts = [charset, "utf-8"]
    for codec in attempts:
        try:
            return payload.decode(codec)
        except (LookupError, UnicodeDecodeError):
            continue
    return None


def unflow(text: str, delsp: bool) -> str:
    """Joins RFC 3676 format=flowed soft breaks and removes space-stuffing."""
    out: List[str] = []
    pending: Optional[str] = None
    pending_depth = 0
    for line in text.split("\n"):
        depth = len(line) - len(line.lstrip(">"))
        content = line[depth:]
        if content.startswith(" "):
            content = content[1:]
        soft = content.endswith(" ") and content != "-- "
        if soft and delsp:
            content = content[:-1]
        if pending is not None and depth != pending_depth:
            out.append(_quoted(pending, pending_depth))
            pending = None
        if pending is None:
            pending, pending_depth = content, depth
        else:
            pending += content
        if not soft:
            out.append(_quoted(pending, pending_depth))
            pending = None
    if pending is not None:
        out.append(_quoted(pending, pending_depth))
    return "\n".join(out)


def _quoted(content: str, depth: int) -> str:
    return (">" * depth + " " + content) if depth else content


def _walk(folder: Path) -> List[Tuple[str, Path]]:
    found: List[Tuple[str, Path]] = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            if name.startswith(".") or name in IGNORED_NAMES:
                continue
            path = Path(dirpath) / name
            if path.is_file():
                found.append((path.relative_to(folder).as_posix(), path))
    return found


def _sort_time(path: Path, date: Optional[str]) -> float:
    if date:
        try:
            return datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            pass
    return path.stat().st_mtime


DraftPrint = Tuple[str, Set[str]]


def draft_prints(profile: Path) -> List[DraftPrint]:
    """(kind, 3-gram fingerprint) of every stored version and refine input, pruned ones included."""
    prints: List[DraftPrint] = []
    for e in draft_index.load(profile)["entries"]:
        fp: Set[str] = set(e.get("fingerprint") or [])
        if e.get("path"):
            try:
                fp = set(fingerprint(store.read_text(profile, f"{paths.DRAFTS}/{e['path']}")))
            except GWError:
                pass
        if fp:
            prints.append((e["kind"], fp))
    return prints


def draft_match(prints: List[DraftPrint], text: str) -> Optional[str]:
    """Why text can't be a sample because the skill drafted it, or None (DESIGN.md "Adding samples")."""
    if not prints or word_count(text) < LEARN_MATCH_WORDS:
        return None
    fp = set(fingerprint(text))
    best_version = max((overlap(fp, p) for k, p in prints if k == "version"), default=0.0)
    best_input = max((overlap(fp, p) for k, p in prints if k == "refine-input"), default=0.0)
    if best_version >= LEARN_MATCH_SHARE and best_input <= best_version:
        return "matches a draft the skill wrote, so it isn't original writing"
    return None


def body_key(text: str) -> str:
    return text_hash(text.strip())


def sample_hashes(profile: Path, skip: Optional[Set[str]] = None) -> Dict[str, str]:
    """Body hash -> sample id for the samples on disk, leaving out the ids in skip."""
    found: Dict[str, str] = {}
    folder = profile / paths.SAMPLES
    if not folder.is_dir():
        return found
    for path in sorted(folder.glob("*.md")):
        if skip and path.stem in skip:
            continue
        _, body = frontmatter.parse(store.read_text(profile, f"{paths.SAMPLES}/{path.name}"), path.name)
        found.setdefault(body_key(body), path.stem)
    return found


def _staged_name(n: int, rel: str) -> str:
    stem = re.sub(r"[^a-z0-9]+", "-", Path(rel).stem.lower()).strip("-")[:40] or "file"
    return f"files/{n:03d}-{stem}.txt"


def collect(profile: Path, args: argparse.Namespace) -> None:
    require_profile(profile)
    folder = Path(os.path.expanduser(str(args.folder))).absolute()
    if not folder.is_dir():
        raise GWError("not-found", f"{folder} isn't a folder")
    if args.max_files < 1 or args.max_words < 1:
        usage_error("--max-files and --max-words must be at least 1")
    run = new_run_id()
    base = run_dir(run)
    known = sample_hashes(profile)
    prints = draft_prints(profile)
    seen: Dict[str, str] = {}
    staged: List[Dict[str, Any]] = []
    report: List[Dict[str, Any]] = []

    def stage(name: str, text: str, date: Optional[str], queue: Optional[Dict[str, Any]]) -> None:
        rel = _staged_name(len(staged) + 1, name)
        store.write_text(profile, f"{base}/{rel}", text)
        words = word_count(text)
        staged.append({"name": name, "file": rel, "words": words, "date": date, "queue": queue})
        report.append({"name": name, "words": words, "status": "ok", "reason": None, "path": str(profile / base / rel)})
        seen[body_key(text)] = name

    # Kept refine originals come first and sit outside the intake caps (DESIGN.md "Keeping refine
    # originals"); the queue is capped at a few items anyway.
    for meta, body in _queue_items(profile):
        qid = str(meta["id"])
        kept = str(meta.get("kept_at") or "")
        stage(f"queue/{qid}", body, kept[:10] or None,
              {k: meta.get(k) for k in ("id", "piece", "kept_at", "provenance", "source", "converts", "genre",
                                         "register")})

    candidates: List[Tuple[float, str, str, Optional[str]]] = []
    unreadable: List[Dict[str, Any]] = []
    for name, path in _walk(folder):
        text, date, reason = read_writing(path)
        if text is None:
            unreadable.append({"name": name, "words": None, "status": "unreadable", "reason": reason, "path": None})
        else:
            candidates.append((_sort_time(path, date), name, text, date))
    candidates.sort(key=lambda c: (-c[0], c[1]))

    files_used = 0
    words_used = 0
    over: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    for _, name, text, date in candidates:
        words = word_count(text)
        key = body_key(text)
        why: Optional[str] = None
        if key in known:
            why = f"same text as sample {known[key]}"
        elif key in seen:
            why = f"same text as {seen[key]}"
        else:
            why = draft_match(prints, text)
        if why:
            rejected.append({"name": name, "words": words, "status": "rejected", "reason": why, "path": None})
            continue
        if files_used >= args.max_files:
            over.append({"name": name, "words": words, "status": "over-intake", "path": None,
                         "reason": f"past the {args.max_files}-file limit for one run; the most recent are used"})
            continue
        if words_used + words > args.max_words:
            over.append({"name": name, "words": words, "status": "over-intake", "path": None,
                         "reason": f"past the {args.max_words:,}-word limit for one run; the most recent are used"})
            continue
        files_used += 1
        words_used += words
        stage(name, text, date, None)

    save_manifest(profile, run, {"run": run, "created": now(), "folder": str(folder), "files": staged,
                                 "added": {}})
    if (profile / paths.SETUP_STATE).exists():
        state = load_setup_state(profile)
        state["run"] = run
        store.write_json(profile, paths.SETUP_STATE, state)
    emit({"run": run, "files": report + over + rejected + unreadable})


def _queue_items(profile: Path) -> List[Tuple[Dict[str, frontmatter.Scalar], str]]:
    folder = profile / paths.QUEUE
    if not folder.is_dir():
        return []
    items: List[Tuple[Dict[str, frontmatter.Scalar], str]] = []
    for path in folder.glob("*.md"):
        meta, body = frontmatter.parse(store.read_text(profile, f"{paths.QUEUE}/{path.name}"), path.name)
        meta.setdefault("id", path.stem)
        items.append((meta, body))
    items.sort(key=lambda item: (str(item[0].get("kept_at") or ""), str(item[0]["id"])))
    return items
