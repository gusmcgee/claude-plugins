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
from pathlib import Path
from typing import Any, Dict, List, NoReturn, Optional, Set, Tuple

from . import eml, formats, frontmatter, paths, store, structured
from . import index as draft_index
from .errors import GWError, emit
from .textutil import fingerprint, normalize, now, overlap, text_hash, word_count

IGNORED_NAMES = frozenset({".DS_Store", ".localized", "Thumbs.db", "desktop.ini"})
TEXT_EXTENSIONS = frozenset({".txt", ".text", ".md", ".markdown"})
EXPORT_FIRST = {".docx": "Word", ".doc": "Word", ".pages": "Pages", ".rtf": "Rich text", ".odt": "OpenDocument",
                ".pdf": "PDF", ".gdoc": "Google Docs", ".html": "HTML", ".htm": "HTML"}
LAST_STEP = 11
# Step 2 (clean) is retired: the tagger marks lines to cut at step 4. The numbers stay so a setup
# started on an older version resumes at the right step.
STEP_NAMES = {0: "initialize", 1: "collect", 2: "clean", 3: "vet", 4: "tag", 5: "presets", 6: "self-test",
              7: "negative control", 8: "voice", 9: "style", 10: "character rules", 11: "gaps"}
# Setups from 0.2.0 on keep staged files as collected and mark their state with this format. An
# older one rewrote them by pattern at step 2, so its run can't be cut afresh and is collected again.
SETUP_FORMAT = 2
STALE_STEPS = frozenset({2, 3, 4})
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
        return structured.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as e:
        raise GWError("invalid-file", f"can't read {path}: {e}") from None
    except ValueError as e:
        raise GWError("invalid-file", f"{path} isn't valid JSON or YAML: {e}") from None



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
    store.write_json(tmp, paths.SETUP_STATE, {"step": 0, "run": None, "data": {}, "format": SETUP_FORMAT})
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
    state = {"step": data["step"], "run": data.get("run"), "data": data.get("data", {})}
    if isinstance(data.get("format"), int):
        state["format"] = data["format"]
    return state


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


def status(profile: Path, args: argparse.Namespace) -> None:
    if not profile.is_dir():
        raise GWError("no-profile", f"no profile at {profile}")
    if not (profile / paths.SETUP_STATE).exists():
        emit({"setup": None, "recollect": False, "intake": None})
        return
    state = load_setup_state(profile)
    emit({"setup": state, "recollect": "format" not in state and state["step"] in STALE_STEPS,
          "intake": _intake(profile, state["run"])})


def _intake(profile: Path, run: Optional[str]) -> Optional[Dict[str, Any]]:
    """The folder and staged files of setup's intake run, so a resume needn't ask for the folder again."""
    if not run:
        return None
    try:
        manifest = load_manifest(profile, run)
    except GWError:
        return None
    base = profile / run_dir(run)
    return {"folder": manifest.get("folder"),
            "files": [{"name": f["name"], "path": str(base / f["file"])} for f in manifest["files"]],
            "tags": manifest.get("tags")}


def finish(profile: Path, args: argparse.Namespace) -> None:
    load_setup_state(profile)
    store.remove(profile, paths.SETUP_STATE)
    store.remove(profile, paths.INTAKE)
    store.commit(profile, "Finish setup")
    emit({})


def _codepoint(value: Any) -> Any:
    # The skill can't type an invisible character into a command, and names them as setup does.
    if isinstance(value, str) and re.fullmatch(r"[Uu]\+[0-9A-Fa-f]{4,6}", value):
        return chr(int(value[2:], 16))
    return value


def charset_write(profile: Path, args: argparse.Namespace) -> None:
    require_profile(profile)
    data = read_json_file(args.file)
    if not isinstance(data, dict) or set(data) != {"banned", "warned", "exempt_quoted"}:
        raise GWError("invalid-file", "charset file must have exactly banned, warned and exempt_quoted")
    rules: Dict[str, Any] = {}
    for key in ("banned", "warned"):
        chars = data[key]
        if isinstance(chars, list):
            chars = [_codepoint(c) for c in chars]
        if not isinstance(chars, list) or not all(isinstance(c, str) and len(c) == 1 for c in chars):
            raise GWError("invalid-file", f"{key} must be a list of single characters or U+XXXX codes")
        rules[key] = list(dict.fromkeys(chars))
    if set(rules["banned"]) & set(rules["warned"]):
        raise GWError("invalid-file", "a character can't be both banned and warned")
    if not isinstance(data["exempt_quoted"], bool):
        raise GWError("invalid-file", "exempt_quoted must be true or false")
    rules["exempt_quoted"] = data["exempt_quoted"]
    store.write_json(profile, paths.CHARSET, rules)
    store.commit(profile, "Write character rules")
    emit({})


def charset_show(profile: Path, args: argparse.Namespace) -> None:
    require_profile(profile)
    source = "profile" if (profile / paths.CHARSET).exists() else "template"
    emit({"source": source, "charset": formats.load_charset(profile)})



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


def read_writing(path: Path) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """(text, date written if the file says, an email's From, reason it can't be used) for one intake file."""
    ext = path.suffix.lower()
    if ext in EXPORT_FIRST:
        return None, None, None, f"{EXPORT_FIRST[ext]} files aren't read yet; export it as plain text"
    if ext and ext not in TEXT_EXTENSIONS and ext != ".eml":
        return None, None, None, "not plain text, Markdown or email (.eml)"
    try:
        raw = path.read_bytes()
    except OSError as e:
        return None, None, None, f"can't be opened ({e.strerror or e})"
    date: Optional[str] = None
    sender: Optional[str] = None
    if eml.is_email(raw, path.name):
        text, date, reason = eml.parse(raw)
        sender = eml.sender(raw)
    else:
        text, reason = _decode(raw)
    if text is not None and not text.strip():
        return None, None, None, "is empty"
    return (normalize(text) if text is not None else None), date, sender, reason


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


def load_left_out(profile: Path) -> Dict[str, str]:
    """Staged-text hash -> name of each file an earlier add left out."""
    if not (profile / paths.LEFT_OUT).exists():
        return {}
    data = store.read_json(profile, paths.LEFT_OUT)
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def sample_hashes(profile: Path, skip: Optional[Set[str]] = None) -> Dict[str, str]:
    """Body hash, and hash of the staged file it was cut from, -> sample id for the samples on disk,
    leaving out the ids in skip."""
    found: Dict[str, str] = {}
    folder = profile / paths.SAMPLES
    if not folder.is_dir():
        return found
    for path in sorted(folder.glob("*.md")):
        if skip and path.stem in skip:
            continue
        meta, body = frontmatter.parse(store.read_text(profile, f"{paths.SAMPLES}/{path.name}"), path.name)
        found.setdefault(body_key(body), path.stem)
        if isinstance(meta.get("staged_hash"), str):
            found.setdefault(str(meta["staged_hash"]), path.stem)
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
    in_setup = (profile / paths.SETUP_STATE).exists()
    if in_setup:
        _drop_previous_run(profile)
    run = new_run_id()
    base = run_dir(run)
    known = sample_hashes(profile)
    # A setup redo offers everything again; later adds skip what the person already left out.
    left_out = {} if in_setup else load_left_out(profile)
    prints = draft_prints(profile)
    seen: Dict[str, str] = {}
    staged: List[Dict[str, Any]] = []
    report: List[Dict[str, Any]] = []

    def stage(name: str, text: str, date: Optional[str], queue: Optional[Dict[str, Any]],
              sender: Optional[str] = None) -> None:
        rel = _staged_name(len(staged) + 1, name)
        store.write_text(profile, f"{base}/{rel}", text)
        words = word_count(text)
        staged.append({"name": name, "file": rel, "words": words, "date": date, "queue": queue,
                       **({"from": sender} if sender else {})})
        report.append({"name": name, "words": words, "status": "ok", "reason": None, "path": str(profile / base / rel)})
        seen[body_key(text)] = name

    # Kept refine originals come first and sit outside the intake caps (DESIGN.md "Keeping refine
    # originals"); the queue is capped at a few items anyway.
    for meta, body in [] if args.retake else _queue_items(profile):
        qid = str(meta["id"])
        kept = str(meta.get("kept_at") or "")
        stage(f"queue/{qid}", body, kept[:10] or None,
              {k: meta.get(k) for k in ("id", "piece", "kept_at", "provenance", "source", "converts", "genre",
                                         "register")})

    candidates: List[Tuple[float, str, str, Optional[str], Optional[str]]] = []
    unreadable: List[Dict[str, Any]] = []
    for name, path in _walk(folder):
        if args.retake and name not in args.retake:
            continue
        text, date, sender, reason = read_writing(path)
        if text is None:
            unreadable.append({"name": name, "words": None, "status": "unreadable", "reason": reason, "path": None})
        else:
            candidates.append((_sort_time(path, date), name, text, date, sender))
    candidates.sort(key=lambda c: (-c[0], c[1]))
    missing = set(args.retake) - {c[1] for c in candidates} - {u["name"] for u in unreadable}
    if missing:
        raise GWError("not-found", f"no file named {', '.join(sorted(missing))} in {folder}")

    files_used = 0
    words_used = 0
    over: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    for _, name, text, date, sender in candidates:
        words = word_count(text)
        key = body_key(text)
        why: Optional[str] = None
        if key in known:
            why = f"same text as sample {known[key]}"
        elif key in left_out and not args.retake:
            why = "left out when samples were added before"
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
        stage(name, text, date, None, sender)

    save_manifest(profile, run, {"run": run, "created": now(), "folder": str(folder), "files": staged,
                                 "added": {}})
    if in_setup:
        state = load_setup_state(profile)
        state["run"] = run
        state["format"] = SETUP_FORMAT
        # The last run's samples are gone, so a resume must not skip past vetting and tagging this run.
        state["step"] = min(state["step"], 1)
        store.write_json(profile, paths.SETUP_STATE, state)
    emit({"run": run, "files": report + over + rejected + unreadable})


def _drop_previous_run(profile: Path) -> None:
    """During setup a new collect replaces the last run: the samples it added go, so a redo can't
    store the same writing twice (DESIGN.md "Setup", resuming)."""
    previous = load_setup_state(profile)["run"]
    if not previous:
        return
    try:
        added = load_manifest(profile, previous).get("added")
    except GWError:
        return
    for sid in added.values() if isinstance(added, dict) else []:
        if isinstance(sid, str) and re.match(r"^[a-z0-9-]+$", sid):
            store.remove(profile, f"{paths.SAMPLES}/{sid}.md")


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
