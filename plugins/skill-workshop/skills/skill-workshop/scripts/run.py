#!/usr/bin/env python3
"""Track a skill-workshop run: its steps, exit gates, decisions and per-pass scorecard.

State lives in <root>/.dev-runs/<YYYY-MM-DD-slug>/run.json, and <root>/.dev-runs/ACTIVE holds the
open run's id. <root> is the main checkout of the git repo holding $CLAUDE_PROJECT_DIR, else the
cwd, so a session in a linked worktree still finds the run. Gate commands, word counts and diffs
use the run's work checkout (init --work, or the work command; default: the checkout holding the
cwd, else <root>).

Usage:
  run.py init <slug> --task "<text>" --mode new|improve|fix [--budget N] [--plugin plugins/<name>]
              [--work <path>]
  run.py work <path>
  run.py status [--hook]
  run.py next
  run.py advance
  run.py goto <step>
  run.py gate add <id> "<text>" [--cmd "<shell>"]
  run.py gate run [<id>]
  run.py gate <id> pass|fail --evidence "<text>"   (gates without a command)
  run.py gate drop <id> --why "<text>"
  run.py verify
  run.py budget <passes>
  run.py decide "<text>" --provisional|--owner
  run.py decide --resolve <index> ["<answer>"]
  run.py record-pass [--eval-json <file>] [--findings N] [--cold-run-failures N]
  run.py park
  run.py resume <id>
  run.py close [--abandon]
  run.py report [<id>]
  run.py ref <file>[#<heading>]

Plain status and ref print text, and next prints a JSON line followed by the step's text. Every
other command prints one JSON line; status --hook prints SessionStart hook JSON, or nothing when
no run is open. Exit codes: 0 ok, 1 check failed or nothing to do, 2 usage or input error.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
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
DOC_PATTERNS = ("skills/*/SKILL.md", "skills/*/references/*.md")
DEFAULT_BUDGET = 6
EVIDENCE_LINES = 20
REFERENCES = Path(__file__).resolve().parent.parent / "references"
RESUME = "If the owner asks to continue it, read skill-workshop's SKILL.md, then run.py next."


def fail(message: str, code: int = 1) -> NoReturn:
    print(f"run.py: {message}", file=sys.stderr)
    sys.exit(code)


def now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def emit(obj: object) -> None:
    print(json.dumps(obj))


def git(cwd: Path, *args: str) -> str | None:
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def start_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())


def find_root() -> Path:
    common = git(start_dir(), "rev-parse", "--git-common-dir")
    if common is None:
        fail(f"{start_dir()} is not inside a git repo", 2)
    return (start_dir() / common).resolve().parent


def checkout(path: str) -> str:
    top = git(Path(path), "rev-parse", "--show-toplevel")
    return str(Path(top).resolve()) if top else fail(f"{path} is not in a git checkout", 2)


def repo_rel(root: Path, path: str) -> str:
    rel = os.path.relpath(Path(path).resolve() if Path(path).is_absolute() else root / path, root)
    if rel.startswith(".."):
        fail(f"{path} is outside {root}", 2)
    return Path(rel).as_posix()


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def doc_words(run: dict, work: Path) -> dict[str, int]:
    if not run["plugin"]:
        return {}
    return {p.relative_to(work).as_posix(): len(read(p).split())
            for pattern in DOC_PATTERNS for p in sorted((work / run["plugin"]).glob(pattern))}


class Runs:
    def __init__(self) -> None:
        self.root = find_root()
        self.base = self.root / ".dev-runs"

    def active_id(self) -> str:
        return read(self.base / "ACTIVE").strip()

    def load(self, rid: str) -> dict:
        text = read(self.base / rid / "run.json")
        return json.loads(text) if text else fail(f"run {rid} has no run.json", 2)

    def all(self) -> list[dict]:
        return [json.loads(p.read_text(encoding="utf-8"))
                for p in sorted(self.base.glob("*/run.json"))]

    def work(self, run: dict) -> Path:
        return Path(run.get("work") or self.root)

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
        fail(f"run {runs.active_id()} is still open; close or park it first")
    rid = f"{datetime.date.today().isoformat()}-{a.slug}"
    if (runs.base / rid).exists():
        fail(f"run {rid} already exists")
    if a.work:
        work = Path(checkout(a.work))
    else:
        top = git(Path.cwd(), "rev-parse", "--show-toplevel")
        work = Path(top).resolve() if top else runs.root
    run = {"id": rid, "task": a.task, "mode": a.mode, "step": STEPS[a.mode][0],
           "budget_passes": a.budget, "plugin": a.plugin and repo_rel(work, a.plugin),
           "work": str(work), "opened": now(), "closed": None, "abandoned": False, "gates": [],
           "passes": [], "decisions": []}
    (runs.base / rid).mkdir(parents=True)
    runs.save(run)
    runs.set_active(rid)
    emit({"id": rid, "step": run["step"]})


def status_text(run: dict) -> str:
    passing = sum(g["status"] == "pass" for g in run["gates"])
    failing = [g["id"] for g in run["gates"] if g.get("cmd") and g["status"] == "fail"]
    gates = f"{passing}/{len(run['gates'])} passing"
    if failing:
        gates += f"; failing: {', '.join(failing)}"
    verdict = "none"
    if run["passes"]:
        last = run["passes"][-1]
        notes = []
        if last.get("words_delta") is not None:
            notes.append(f"net words {last['words_delta']:+d}")
        if last.get("files_changed") is not None:
            notes.append(f"files changed {len(last['files_changed'])}")
        if last.get("flags"):
            notes.append(f"flags: {', '.join(last['flags'])}")
        verdict = last["verdict"] + (f" ({'; '.join(notes)})" if notes else "")
    owner = [(i, d) for i, d in enumerate(run["decisions"]) if d["kind"] == "owner" and d["open"]]
    lines = [f"An open skill-workshop run: {run['id']} ({run['mode']}): {run['task']}",
             f"Step: {run['step'] or 'all steps done'}",
             f"Budget: {len(run['passes'])}/{run['budget_passes']} passes used",
             f"Gates: {gates}",
             f"Last verdict: {verdict}",
             f"Open owner items: {'none' if not owner else len(owner)}"]
    lines += [f"  [{i}] {d['text']}" for i, d in owner]
    return "\n".join(lines + [RESUME]) + "\n"


def cmd_work(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    run["work"] = checkout(a.path)
    runs.save(run)
    emit({"work": run["work"]})


def cmd_status(runs: Runs, a: argparse.Namespace) -> None:
    if not runs.active_id():
        if a.hook:
            return
        parked = [r for r in runs.all() if not r["closed"]]
        sys.stdout.write("No open skill-workshop run." + "".join(
            f"\n  {r['id']} (step {r['step'] or 'done'}): {r['task']}" for r in parked) + "\n")
        sys.exit(1)
    run = runs.active()
    text = status_text(run)
    (runs.base / run["id"] / "STATUS.md").write_text(text, encoding="utf-8")
    if a.hook:
        # Plain stdout from a SessionStart hook never reaches the model on resume.
        emit({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}})
    else:
        sys.stdout.write(text)


def section(text: str, heading: str) -> str | None:
    m = re.search(rf"^## {re.escape(heading)}[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S | re.I)
    return m.group(1).strip() if m else None


def cmd_next(runs: Runs, a: argparse.Namespace) -> None:
    step = runs.active()["step"]
    emit(step_out(step))
    # Printed here because a sandboxed or prompting session may not be allowed to read the
    # plugin's files from outside the project.
    if step:
        print("\n" + (section(read(REFERENCES / "loop.md"), step) or ""))


def cmd_advance(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    if run["step"] is None:
        emit(step_out(None))
        fail("every step is done")
    steps = STEPS[run["mode"]]
    if run["step"] == steps[0] and not run["gates"]:
        fail(f"add the run's exit gates with gate add before leaving {steps[0]}")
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


def run_gates(gates: list[dict], work: Path) -> list[dict]:
    gates = [g for g in gates if g.get("cmd")]
    for g in gates:
        r = subprocess.run(g["cmd"], shell=True, cwd=work, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, errors="replace")
        tail = r.stdout.rstrip("\n").splitlines()[-EVIDENCE_LINES:]
        g.update(status="pass" if r.returncode == 0 else "fail", exit=r.returncode,
                 evidence="\n".join(tail))
    return gates


def cmd_gate(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    gates = {g["id"]: g for g in run["gates"]}
    failed = False
    if len(a.args) == 2 and a.args[1] in ("pass", "fail"):
        gate = gates.get(a.args[0]) or fail(f"no gate {a.args[0]}", 2)
        if gate.get("cmd"):
            fail(f"gate {gate['id']} has a command; use gate run {gate['id']}", 2)
        if not a.evidence:
            fail("--evidence is required", 2)
        gate.update(status=a.args[1], evidence=a.evidence)
        out: object = gate
    elif len(a.args) == 3 and a.args[0] == "add":
        gate = gates.get(a.args[1])
        if gate is None:
            gate = {"id": a.args[1], "status": "open", "evidence": ""}
            run["gates"].append(gate)
        gate.update(text=a.args[2], cmd=a.cmd)
        out = gate
    elif len(a.args) == 2 and a.args[0] == "drop":
        gate = gates.get(a.args[1]) or fail(f"no gate {a.args[1]}", 2)
        if not a.why:
            fail("--why is required", 2)
        run["gates"].remove(gate)
        run["decisions"].append({"at": now(), "text": f"Dropped gate {gate['id']} "
                                 f"({gate['text']}): {a.why}", "kind": "provisional",
                                 "open": False})
        out = run["decisions"][-1]
    elif a.args[0] == "run" and len(a.args) <= 2:
        picked = [g for g in run["gates"] if len(a.args) == 1 or g["id"] == a.args[1]]
        chosen = run_gates(picked, runs.work(run))
        if len(a.args) == 2 and not chosen:
            fail(f"no gate {a.args[1]} with a command", 2)
        out = {"gates": chosen}
        failed = any(g["status"] == "fail" for g in chosen)
    else:
        fail('usage: gate add <id> "<text>" [--cmd "<shell>"] | gate run [<id>] '
             '| gate <id> pass|fail --evidence "<text>" | gate drop <id> --why "<text>"', 2)
    runs.save(run)
    emit(out)
    if failed:
        sys.exit(1)


def cmd_verify(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    chosen = run_gates(run["gates"], runs.work(run))
    runs.save(run)
    failing = [g["id"] for g in chosen if g["status"] == "fail"]
    emit({"passing": [g["id"] for g in chosen if g["status"] == "pass"], "failing": failing,
          "manual": {g["id"]: g["status"] for g in run["gates"] if not g.get("cmd")}})
    if failing:
        sys.exit(1)


def cmd_budget(runs: Runs, a: argparse.Namespace) -> None:
    if a.passes < 1:
        fail("budget must be at least 1", 2)
    run = runs.active()
    run["budget_passes"] = a.passes
    runs.save(run)
    emit({"budget_passes": a.passes})


def cmd_decide(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    decisions = run["decisions"]
    if a.resolve is not None:
        i = a.resolve
        if not 0 <= i < len(decisions) or decisions[i]["kind"] != "owner":
            fail(f"no owner item at index {i}", 2)
        if not decisions[i]["open"]:
            fail(f"owner item {i} is already resolved")
        decisions[i].update(open=False, answer=a.text)
    else:
        if not a.text:
            fail("decide needs the decision text", 2)
        decisions.append({"at": now(), "text": a.text, "kind": a.kind, "open": a.kind == "owner"})
        i = len(decisions) - 1
    runs.save(run)
    emit({"index": i, **decisions[i]})


def eval_measures(a: argparse.Namespace) -> dict:
    out: dict = {"eval_pass_rate": None, "eval_turns": None, "eval_cost_usd": None,
                 "eval_seconds": None, "eval_cases": None, "eval_sha": None}
    if a.eval_json is None:
        return out
    try:
        raw = Path(a.eval_json).read_bytes()
        out["eval_sha"] = hashlib.sha256(raw).hexdigest()
        doc = json.loads(raw.decode("utf-8"))
        out["eval_pass_rate"] = float(doc["aggregates"]["overallPassRate"])
        out["eval_cases"] = sorted(str(c.get("name")) for c in doc.get("cases", []))
        runs = [r for c in doc.get("cases", []) for r in c.get("arms", {}).get("with", [])]
        for key, field in (("eval_turns", "turns"), ("eval_cost_usd", "costUsd"),
                           ("eval_seconds", "durationSeconds")):
            vals = [r[field] for r in runs if isinstance(r.get(field), (int, float))]
            out[key] = round(sum(vals) / len(vals), 4) if vals else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        fail(f"{a.eval_json} has no aggregates.overallPassRate ({e})", 2)
    return out


def rose(old: dict, new: dict, key: str) -> bool:
    """Eval measures only compare across passes that ran the same cases."""
    return (old.get("eval_cases") == new.get("eval_cases") and old.get(key) is not None
            and new.get(key) is not None and new[key] > old[key])


def new_gate(old: dict, new: dict) -> bool:
    return bool(set(new["passing"]) & set(old.get("failing", [])))


def progressed(rows: list[dict], i: int) -> bool:
    old, new = rows[i - 1], rows[i]
    if new_gate(old, new) or rose(old, new, "eval_pass_rate"):
        return True
    found = [r["blocking_findings"] for r in rows[:i + 1] if r.get("blocking_findings") is not None]
    return new.get("blocking_findings") is not None and len(found) >= 2 and found[-1] < found[-2]


def assess(rows: list[dict]) -> tuple[str, list[str]]:
    """Only two passes without progress stall; the flags send the rest to a reasoned look."""
    cur = rows[-1]
    flags = ["uncommitted"] if cur["uncommitted"] else []
    if len(rows) >= 2:
        prev = rows[-2]
        if not new_gate(prev, cur):
            flags.append("no_gate_progress")
        if cur["eval_sha"] and cur["eval_sha"] == prev.get("eval_sha"):
            flags.append("eval_reused")
        if set(prev.get("files_changed") or []) & set(cur["files_changed"] or []):
            flags.append("same_files_churned")
        if rose(cur, prev, "eval_pass_rate"):
            flags.append("eval_rate_down")
        if rose(prev, cur, "eval_cost_usd"):
            flags.append("cost_up")
    stuck = len(rows) >= 3 and not (progressed(rows, len(rows) - 2)
                                    or progressed(rows, len(rows) - 1))
    verdict = "stalled" if stuck else "first" if len(rows) == 1 else "improved"
    return verdict, sorted(flags)


def cmd_record_pass(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    measures = eval_measures(a)
    work = runs.work(run)
    gates = run_gates(run["gates"], work)
    words = doc_words(run, work)
    lines = 0
    if run["plugin"]:
        plugin = work / run["plugin"]
        lines = sum(len(read(f).splitlines()) for f in plugin.rglob("*.py")
                    if not any(part == "evals" or part.endswith("-workspace")
                               for part in f.relative_to(plugin).parts))
    prev = run["passes"][-1] if run["passes"] else None
    commit = git(work, "rev-parse", "--verify", "-q", "HEAD")
    changed = None
    if prev and prev.get("commit") and commit:
        diff = git(work, "diff", "--name-only", prev["commit"], commit)
        changed = None if diff is None else diff.splitlines()
    docs = sum(words.values())
    row = {"n": len(run["passes"]) + 1, "at": now(), "commit": commit,
           "passing": [g["id"] for g in gates if g["status"] == "pass"],
           "failing": [g["id"] for g in gates if g["status"] == "fail"],
           "words": words, "docs_words": docs,
           "words_delta": None if prev is None else docs - prev["docs_words"],
           "files_changed": changed, "uncommitted": bool(git(work, "status", "--porcelain")),
           "script_lines": lines,
           **measures, "cold_run_failures": a.cold_run_failures,
           "blocking_findings": a.findings}
    row["verdict"], row["flags"] = assess(run["passes"] + [row])
    run["passes"].append(row)
    runs.save(run)
    emit(row)


def cmd_park(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    runs.set_active("")
    emit({"id": run["id"], "parked": True})


def cmd_resume(runs: Runs, a: argparse.Namespace) -> None:
    if runs.active_id() not in ("", a.id):
        fail(f"run {runs.active_id()} is open; park or close it first")
    run = runs.load(a.id)
    if run["closed"]:
        fail(f"run {a.id} is closed")
    runs.set_active(a.id)
    emit({"id": a.id, "parked": False})


def cmd_close(runs: Runs, a: argparse.Namespace) -> None:
    run = runs.active()
    if not a.abandon:
        run_gates(run["gates"], runs.work(run))
        runs.save(run)
        problems = []
        blocking = [g["id"] for g in run["gates"] if g["status"] != "pass"]
        if blocking:
            problems.append(f"gates not passing: {', '.join(blocking)}")
        evals = [p for p in run["passes"] if p.get("eval_pass_rate") is not None]
        if evals and evals[-1]["eval_pass_rate"] < 1:
            problems.append(f"pass {evals[-1]['n']} eval pass rate "
                            f"{evals[-1]['eval_pass_rate']:g} is below 1")
        problems += [f"owner item [{i}] is open: {d['text']}"
                     for i, d in enumerate(run["decisions"]) if d["kind"] == "owner" and d["open"]]
        if problems:
            fail("; ".join(problems) + "; fix them, or close --abandon")
    run["closed"], run["abandoned"] = now(), a.abandon
    runs.save(run)
    runs.set_active("")
    emit({"id": run["id"], "closed": run["closed"], "abandoned": a.abandon})


def gate_text(g: dict) -> str:
    text = f"- {g['id']} ({g['status']}): {g['text']}"
    if not g.get("cmd"):
        return text + f"\n  Evidence: {g['evidence'] or 'none yet'}"
    text += f"\n  Command: `{g['cmd']}`"
    if "exit" not in g:
        return text + " (not run yet)"
    return text + f" (exit {g['exit']})\n\n  ```\n" + "".join(
        f"  {line}\n" for line in g["evidence"].splitlines()) + "  ```\n"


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
            + (f" Answer: {d['answer']}" if d.get("answer") else "") for d in owner] or ["None."]
    out += ["", "## Provisional decisions", ""]
    prov = [d for d in run["decisions"] if d["kind"] == "provisional"][::-1]
    out += [f"- {d['text']} ({d['at']})" for d in prov] or ["None."]
    out += ["", "## Gates", ""]
    out += [gate_text(g) for g in run["gates"]] or ["None."]
    out += ["", "## Scorecard", ""]
    if not run["passes"]:
        out.append("No passes recorded.")
    else:
        cols = ["Pass", "Commit", "Verdict", "Gates passing", "Net words", "Files changed",
                "Docs words", "Flags", "Eval pass rate",
                "Eval mean turns / USD / seconds", "Cold-run failures",
                "Blocking findings", "Script lines"]
        out += ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        for p in run["passes"]:
            delta, changed = p.get("words_delta"), p.get("files_changed")
            found = p.get("blocking_findings")
            cells = [p["n"], (p.get("commit") or "-")[:7], p["verdict"],
                     len(p["passing"]) if "passing" in p else p.get("gates_passing"),
                     "-" if delta is None else f"{delta:+d}",
                     "-" if changed is None else len(changed), p["docs_words"],
                     ", ".join(p.get("flags", [])) or "-",
                     "-" if p["eval_pass_rate"] is None else f"{p['eval_pass_rate']:g}",
                     " / ".join("-" if p.get(k) is None else f"{p[k]:g}"
                                for k in ("eval_turns", "eval_cost_usd", "eval_seconds")),
                     p["cold_run_failures"], "-" if found is None else found,
                     p["script_lines"]]
            out.append("| " + " | ".join(str(c) for c in cells) + " |")
    return "\n".join(out) + "\n"


def cmd_ref(runs: Runs | None, a: argparse.Namespace) -> None:
    name, _, heading = a.target.partition("#")
    text = read(REFERENCES / name)
    if not text:
        fail(f"no {name} in references/; there are "
             + ", ".join(sorted(p.name for p in REFERENCES.glob("*.md"))), 2)
    if heading:
        body = section(text, heading)
        if body is None:
            fail(f"no '## {heading}' in {name}; headings: "
                 + ", ".join(re.findall(r"^## (.+)$", text, re.M)))
        text = body + "\n"
    sys.stdout.write(text)


def cmd_report(runs: Runs, a: argparse.Namespace) -> None:
    rid = a.id or runs.active_id()
    if not rid:
        closed = [r for r in runs.all() if r["closed"]]
        if not closed:
            fail("no open or closed run to report")
        rid = max(closed, key=lambda r: r["closed"])["id"]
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
    s.add_argument("--work")
    add("work", cmd_work).add_argument("path")
    add("status", cmd_status).add_argument("--hook", action="store_true")
    add("next", cmd_next)
    add("advance", cmd_advance)
    add("goto", cmd_goto).add_argument("step")
    s = add("gate", cmd_gate)
    s.add_argument("args", nargs="+")
    s.add_argument("--evidence")
    s.add_argument("--cmd")
    s.add_argument("--why")
    add("verify", cmd_verify)
    add("budget", cmd_budget).add_argument("passes", type=int)
    s = add("decide", cmd_decide)
    s.add_argument("text", nargs="?")
    kind = s.add_mutually_exclusive_group(required=True)
    kind.add_argument("--provisional", dest="kind", action="store_const", const="provisional")
    kind.add_argument("--owner", dest="kind", action="store_const", const="owner")
    kind.add_argument("--resolve", type=int)
    s = add("record-pass", cmd_record_pass)
    s.add_argument("--findings", type=int)
    s.add_argument("--cold-run-failures", type=int, default=0)
    s.add_argument("--eval-json")
    add("park", cmd_park)
    add("resume", cmd_resume).add_argument("id")
    add("close", cmd_close).add_argument("--abandon", action="store_true")
    add("report", cmd_report).add_argument("id", nargs="?")
    add("ref", cmd_ref).add_argument("target", metavar="<file>[#<heading>]")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
        # ref reads only the skill's own files, so it works outside a repo too.
    args.func(None if args.func is cmd_ref else Runs(), args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
