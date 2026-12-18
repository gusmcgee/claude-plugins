#!/usr/bin/env python3
"""Track a skill-workshop run: its steps, exit gates, decisions and per-pass scorecard.

State lives in <root>/.dev-runs/<YYYY-MM-DD-slug>/run.json, and <root>/.dev-runs/ACTIVE holds the
open run's id. <root> is the main checkout of the git repo holding $CLAUDE_PROJECT_DIR, else the
cwd, so a session in a linked worktree still finds the run.

Usage:
  run.py init <slug> --task "<text>" --mode new|improve|fix [--budget N] [--plugin plugins/<name>]
  run.py status [--hook]
  run.py next
  run.py advance
  run.py goto <step>
  run.py gate add <id> "<text>"
  run.py gate <id> pass|fail --evidence "<text>"
  run.py limit <path> <words>
  run.py decide "<text>" --provisional|--owner
  run.py decide --resolve <index>
  run.py record-pass --blocker N --major N --minor N [--eval-pass-rate F] [--cold-run-failures N]
  run.py close [--abandon]
  run.py report

Every command but plain status prints one JSON line; status --hook prints SessionStart hook
JSON, or nothing when no run is open. Exit codes: 0 ok, 1 check failed or nothing to do,
2 usage or input error.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

STEPS = {
    "new": ["plan", "touchpoint-1", "spikes", "implement", "review", "test", "stop", "ship",
            "report"],
    "improve": ["plan", "touchpoint-1", "implement", "review", "test", "stop", "ship", "report"],
    "fix": ["reproduce", "fix", "review", "report"],
}
SKILL_LIMIT = 1000
REFERENCE_LIMIT = 800
DEFAULT_BUDGET = 6
RESUME = "If the owner asks to continue it, read skill-workshop's SKILL.md, then run.py next."


def fail(message: str, code: int = 1) -> NoReturn:
    print(f"run.py: {message}", file=sys.stderr)
    sys.exit(code)


def now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def emit(obj: object) -> None:
    print(json.dumps(obj))


def find_root() -> Path:
    start = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())
    r = subprocess.run(["git", "-C", str(start), "rev-parse", "--git-common-dir"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        fail(f"{start} is not inside a git repo", 2)
    return (start / r.stdout.strip()).resolve().parent


def work_root() -> Path:
    """The checkout being edited, which is a linked worktree when the loop works in one."""
    start = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())
    r = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"],
                       capture_output=True, text=True)
    return Path(r.stdout.strip()).resolve() if r.returncode == 0 else find_root()


def repo_rel(root: Path, path: str) -> str:
    rel = os.path.relpath(Path(path).resolve() if Path(path).is_absolute() else root / path, root)
    if rel.startswith(".."):
        fail(f"{path} is outside {root}", 2)
    return Path(rel).as_posix()


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


class Runs:
    def __init__(self) -> None:
        self.root = find_root()
        self.base = self.root / ".dev-runs"

    def active_id(self) -> str:
        return read(self.base / "ACTIVE").strip()

    def load(self, rid: str) -> dict:
        text = read(self.base / rid / "run.json")
        return json.loads(text) if text else fail(f"run {rid} has no run.json", 2)

    def active(self) -> dict:
        rid = self.active_id()
        if not rid:
            fail("no open run")
        return self.load(rid)

    def save(self, run: dict) -> None:
        (self.base / run["id"] / "run.json").write_text(json.dumps(run, indent=2) + "\n",
                                                        encoding="utf-8")

    def set_active(self, rid: str) -> None:
        (self.base / "ACTIVE").write_text(rid + "\n" if rid else "", encoding="utf-8")


def step_out(step: str | None) -> dict:
    return {"step": step, "read": f"references/loop.md#{step}"} if step else {"step": None}


def cmd_init(runs: Runs, a: argparse.Namespace) -> None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", a.slug):
        fail("slug must be lowercase letters, digits and hyphens", 2)
    if runs.active_id():
        fail(f"run {runs.active_id()} is still open; close it first")
    rid = f"{datetime.date.today().isoformat()}-{a.slug}"
    if (runs.base / rid).exists():
        fail(f"run {rid} already exists")
    limits: dict[str, int] = {}
    plugin = None
    if a.plugin:
        plugin = repo_rel(runs.root, a.plugin)
        pdir = runs.root / plugin
        if not pdir.is_dir():
            fail(f"{a.plugin} is not a folder", 2)
        for pattern, default in (("skills/*/SKILL.md", SKILL_LIMIT),
                                 ("skills/*/references/*.md", REFERENCE_LIMIT)):
            for p in sorted(pdir.glob(pattern)):
                limits[repo_rel(runs.root, str(p))] = max(default, len(read(p).split()))
    run = {"id": rid, "task": a.task, "mode": a.mode, "step": STEPS[a.mode][0],
           "budget_passes": a.budget, "plugin": plugin, "opened": now(), "closed": None,
           "abandoned": False, "gates": [], "word_limits": limits, "passes": [], "decisions": []}
    (runs.base / rid).mkdir(parents=True)
    runs.save(run)
    runs.set_active(rid)
    emit({"id": rid, "step": run["step"], "word_limits": limits})


def status_text(run: dict) -> str:
    passing = sum(g["status"] == "pass" for g in run["gates"])
    verdict = run["passes"][-1]["verdict"] if run["passes"] else "none"
    owner = [(i, d) for i, d in enumerate(run["decisions"]) if d["kind"] == "owner" and d["open"]]
    lines = [f"An open skill-workshop run: {run['id']} ({run['mode']}): {run['task']}",
             f"Step: {run['step'] or 'all steps done'}",
             f"Budget: {len(run['passes'])}/{run['budget_passes']} passes used",
             f"Gates: {passing}/{len(run['gates'])} passing",
             f"Last verdict: {verdict}",
             f"Open owner items: {'none' if not owner else len(owner)}"]
    lines += [f"  [{i}] {d['text']}" for i, d in owner]
    return "\n".join(lines + [RESUME]) + "\n"


def cmd_status(runs: Runs, a: argparse.Namespace) -> None:
    if a.hook and not runs.active_id():
        return
    run = runs.active()
    text = status_text(run)
    (runs.base / run["id"] / "STATUS.md").write_text(text, encoding="utf-8")
    if a.hook:
        # Plain stdout from a SessionStart hook never reaches the model on resume.
        emit({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}})
    else:
        sys.stdout.write(text)


def cmd_next(runs: Runs, a: argparse.Namespace) -> None:
    emit(step_out(runs.active()["step"]))


def cmd_advance(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    if run["step"] is None:
        emit(step_out(None))
        fail("every step is done")
    steps = STEPS[run["mode"]]
    i = steps.index(run["step"]) + 1
    run["step"] = steps[i] if i < len(steps) else None
    runs.save(run)
    emit(step_out(run["step"]))


def cmd_goto(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    if a.step not in STEPS[run["mode"]]:
        fail(f"{a.step} is not a step of {run['mode']} mode", 2)
    run["step"] = a.step
    runs.save(run)
    emit(step_out(a.step))


def cmd_gate(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    gates = {g["id"]: g for g in run["gates"]}
    if len(a.args) == 3 and a.args[0] == "add":
        gid, text = a.args[1], a.args[2]
        if gid in gates:
            fail(f"gate {gid} already exists", 2)
        gate = {"id": gid, "text": text, "status": "open", "evidence": ""}
        run["gates"].append(gate)
    elif len(a.args) == 2 and a.args[1] in ("pass", "fail"):
        if a.args[0] not in gates:
            fail(f"no gate {a.args[0]}", 2)
        if not a.evidence:
            fail("--evidence is required", 2)
        gate = gates[a.args[0]]
        gate.update(status=a.args[1], evidence=a.evidence)
    else:
        fail('usage: gate add <id> "<text>" | gate <id> pass|fail --evidence "<text>"', 2)
    runs.save(run)
    emit(gate)


def cmd_limit(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    path = repo_rel(runs.root, a.path)
    run["word_limits"][path] = a.words
    runs.save(run)
    emit({"path": path, "words": a.words})


def cmd_decide(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    decisions = run["decisions"]
    if a.resolve is not None:
        if a.text is not None:
            fail("--resolve takes no text", 2)
        i = a.resolve
        if not 0 <= i < len(decisions) or decisions[i]["kind"] != "owner":
            fail(f"no owner item at index {i}", 2)
        if not decisions[i]["open"]:
            fail(f"owner item {i} is already resolved")
        decisions[i]["open"] = False
    else:
        if not a.text:
            fail("decide needs the decision text", 2)
        decisions.append({"at": now(), "text": a.text, "kind": a.kind, "open": a.kind == "owner"})
        i = len(decisions) - 1
    runs.save(run)
    emit({"index": i, **decisions[i]})


def improved(new: dict, old: dict) -> bool:
    def serious(p: dict) -> int:
        return p["findings"]["blocker"] + p["findings"]["major"]
    return (new["gates_passing"] > old["gates_passing"] or serious(new) < serious(old)
            or new["cold_run_failures"] < old["cold_run_failures"])


def cmd_record_pass(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    limits = run["word_limits"]
    work = work_root()
    words = {p: len(read(work / p).split()) for p in limits}
    lines = 0
    if run.get("plugin"):
        lines = sum(len(read(f).splitlines()) for f in (work / run["plugin"]).rglob("*.py")
                    if not any(part.endswith("-workspace") for part in f.parts))
    row = {"n": len(run["passes"]) + 1, "at": now(),
           "gates_passing": sum(g["status"] == "pass" for g in run["gates"]),
           "findings": {"blocker": a.blocker, "major": a.major, "minor": a.minor},
           "eval_pass_rate": a.eval_pass_rate, "cold_run_failures": a.cold_run_failures,
           "docs_words": sum(words.values()), "script_lines": lines,
           "over_limit": sorted(p for p, limit in limits.items() if words[p] > limit)}
    history = run["passes"] + [row]
    if row["over_limit"] or (len(history) >= 3 and not improved(history[-2], history[-3])
                             and not improved(history[-1], history[-3])):
        row["verdict"] = "stalled"
    elif len(history) == 1:
        row["verdict"] = "first"
    else:
        row["verdict"] = "improved"
    run["passes"].append(row)
    runs.save(run)
    emit(row)


def cmd_close(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    run["closed"], run["abandoned"] = now(), a.abandon
    runs.save(run)
    runs.set_active("")
    emit({"id": run["id"], "closed": run["closed"], "abandoned": a.abandon})


def report_text(run: dict) -> str:
    closed = run["closed"] or "still open"
    if run.get("abandoned"):
        closed += " (abandoned)"
    out = [f"# Run report: {run['id']}", "", f"Task: {run['task']}",
           f"Mode: {run['mode']}. Opened {run['opened']}, closed {closed}.", "",
           "## Owner items", ""]
    owner = sorted((d for d in run["decisions"] if d["kind"] == "owner"),
                   key=lambda d: not d["open"])
    out += [f"- [{'open' if d['open'] else 'resolved'}] {d['text']} ({d['at']})"
            for d in owner] or ["None."]
    out += ["", "## Provisional decisions", ""]
    prov = [d for d in run["decisions"] if d["kind"] == "provisional"][::-1]
    out += [f"- {d['text']} ({d['at']})" for d in prov] or ["None."]
    out += ["", "## Gates", ""]
    out += [f"- {g['id']} ({g['status']}): {g['text']}\n  Evidence: {g['evidence'] or 'none yet'}"
            for g in run["gates"]] or ["None."]
    out += ["", "## Scorecard", ""]
    if not run["passes"]:
        out.append("No passes recorded.")
    else:
        out += ["| Pass | Verdict | Gates passing | Blocker | Major | Minor | Eval pass rate "
                "| Cold-run failures | Docs words | Script lines | Over limit |",
                "|---|---|---|---|---|---|---|---|---|---|---|"]
        for p in run["passes"]:
            f = p["findings"]
            rate = "-" if p["eval_pass_rate"] is None else f"{p['eval_pass_rate']:g}"
            cells = [p["n"], p["verdict"], p["gates_passing"], f["blocker"], f["major"],
                     f["minor"], rate, p["cold_run_failures"], p["docs_words"],
                     p["script_lines"], ", ".join(p["over_limit"]) or "-"]
            out.append("| " + " | ".join(str(c) for c in cells) + " |")
    return "\n".join(out) + "\n"


def cmd_report(runs: Runs, a: argparse.Namespace) -> None:
    rid = runs.active_id()
    if not rid:
        found = [json.loads(p.read_text(encoding="utf-8")) for p in runs.base.glob("*/run.json")]
        if not found:
            fail("no runs found")
        rid = max(found, key=lambda r: (r["opened"], r["id"]))["id"]
    run = runs.load(rid)
    path = runs.base / rid / "REPORT.md"
    path.write_text(report_text(run), encoding="utf-8")
    emit({"path": str(path)})


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="run.py", description="Track a skill-workshop run.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name: str, func: object) -> argparse.ArgumentParser:
        s = sub.add_parser(name)
        s.set_defaults(func=func)
        return s

    s = add("init", cmd_init)
    s.add_argument("slug")
    s.add_argument("--task", required=True)
    s.add_argument("--mode", required=True, choices=sorted(STEPS))
    s.add_argument("--budget", type=int, default=DEFAULT_BUDGET)
    s.add_argument("--plugin")
    add("status", cmd_status).add_argument("--hook", action="store_true")
    add("next", cmd_next)
    add("advance", cmd_advance)
    add("goto", cmd_goto).add_argument("step")
    s = add("gate", cmd_gate)
    s.add_argument("args", nargs="+")
    s.add_argument("--evidence")
    s = add("limit", cmd_limit)
    s.add_argument("path")
    s.add_argument("words", type=int)
    s = add("decide", cmd_decide)
    s.add_argument("text", nargs="?")
    kind = s.add_mutually_exclusive_group(required=True)
    kind.add_argument("--provisional", dest="kind", action="store_const", const="provisional")
    kind.add_argument("--owner", dest="kind", action="store_const", const="owner")
    kind.add_argument("--resolve", type=int)
    s = add("record-pass", cmd_record_pass)
    for name in ("--blocker", "--major", "--minor"):
        s.add_argument(name, type=int, required=True)
    s.add_argument("--eval-pass-rate", type=float)
    s.add_argument("--cold-run-failures", type=int, default=0)
    add("close", cmd_close).add_argument("--abandon", action="store_true")
    add("report", cmd_report)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    args.func(Runs(), args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
