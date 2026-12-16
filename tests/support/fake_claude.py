#!/usr/bin/env python3
"""Stands in for the claude CLI in tests by replaying recorded runs (tests/fixtures/claude/).

Environment:
  FAKE_CLAUDE_LOG      append one JSON line per call: argv, cwd, chosen env vars, stdin, cwd files
  FAKE_CLAUDE_SCRIPT   JSON list of responses for successive -p calls; each is a fixture name or
                       {"fixture", "structured_output", "init", "result", "extra_events", "exit",
                        "stderr", "stdout"} (all but fixture optional; "stdout" replaces the output)
  FAKE_CLAUDE_AUTH     auth fixture suffix for `auth status` (default claude_ai)
  FAKE_CLAUDE_VERSION  what --version prints (default "2.1.345 (Claude Code)")
"""
import json
import os
import re
import sys
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "claude"
SCRIPTS = Path(__file__).resolve().parents[2] / "skills" / "gooder-writing" / "scripts"
LOGGED_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_DISABLE_CLAUDE_MDS",
              "ENABLE_CLAUDEAI_MCP_SERVERS", "CLAUDE_CODE_OAUTH_TOKEN")


def flag_value(argv, name):
    for i, a in enumerate(argv):
        if a == name and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return None


def probe_token(cwd):
    sys.path.insert(0, str(SCRIPTS))
    from gooder.judge.prompts import PROBE_RULE

    pattern = re.escape(PROBE_RULE).replace(re.escape("{token}"), r"(\S+)")
    for name in ("CLAUDE.md", "AGENTS.md"):
        f = Path(cwd) / name
        if f.exists():
            m = re.search(pattern, f.read_text(encoding="utf-8"))
            if m:
                return name, m.group(1)
    return None, None


def default_fixture(argv, cwd):
    schema = flag_value(argv, "--json-schema") or ""
    if (flag_value(argv, "--tools") or "") == "Read,Grep,Glob":
        return "audit"
    if '"text"' in schema:
        return "rewrite"
    if '"answer"' in schema:
        isolated = "--safe-mode" in argv and os.environ.get("CLAUDE_CODE_DISABLE_CLAUDE_MDS") == "1"
        rule_file, _ = probe_token(cwd)
        stem = "agents" if rule_file == "AGENTS.md" else "claude"
        return f"probe_{'isolated' if isolated else 'unisolated'}_{stem}"
    return "judge"


def next_scripted():
    script = os.environ.get("FAKE_CLAUDE_SCRIPT")
    if not script:
        return None
    counter = Path(script + ".n")
    n = int(counter.read_text()) if counter.exists() else 0
    counter.write_text(str(n + 1))
    items = json.loads(Path(script).read_text())
    if n >= len(items):
        sys.stderr.write("fake claude: script exhausted\n")
        raise SystemExit(3)
    item = items[n]
    return {"fixture": item} if isinstance(item, str) else item


def render(spec, cwd):
    if "stdout" in spec:
        return spec["stdout"]
    lines = (FIXTURES / f"{spec['fixture']}.jsonl").read_text().splitlines()
    _, token = probe_token(cwd)
    out = []
    for line in lines:
        if token:
            line = line.replace("{{TOKEN}}", token)
        e = json.loads(line)
        if e.get("type") == "system" and e.get("subtype") == "init":
            e["cwd"] = cwd
            e.update(spec.get("init", {}))
            out.append(json.dumps(e))
            out.extend(json.dumps(x) for x in spec.get("extra_events", []))
            continue
        if e.get("type") == "result":
            if "structured_output" in spec:
                e["structured_output"] = spec["structured_output"]
            e.update(spec.get("result", {}))
        out.append(json.dumps(e))
    return "\n".join(out) + "\n"


def main():
    argv = sys.argv[1:]
    cwd = os.getcwd()
    stdin = sys.stdin.read() if "-p" in argv and not sys.stdin.isatty() else ""
    log = os.environ.get("FAKE_CLAUDE_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"argv": argv, "cwd": cwd, "env": {k: os.environ.get(k) for k in LOGGED_ENV},
                                 "stdin": stdin, "files": sorted(os.listdir(cwd))}) + "\n")
    if "--version" in argv:
        print(os.environ.get("FAKE_CLAUDE_VERSION", "2.1.345 (Claude Code)"))
        return 0
    if "auth" in argv and "status" in argv:
        if "-p" in argv:
            sys.stderr.write("error: unknown option '-p'\n")
            return 1
        auth = os.environ.get("FAKE_CLAUDE_AUTH", "claude_ai")
        if os.environ.get("ANTHROPIC_API_KEY"):
            auth = "api_key"
        sys.stdout.write((FIXTURES / f"auth_{auth}.json").read_text())
        return 0
    if "-p" not in argv:
        sys.stderr.write("fake claude: only -p, --version and auth status are supported\n")
        return 2
    spec = next_scripted() or {"fixture": default_fixture(argv, cwd)}
    sys.stdout.write(render(spec, cwd))
    if spec.get("stderr"):
        sys.stderr.write(spec["stderr"])
    return int(spec.get("exit", 0))


if __name__ == "__main__":
    raise SystemExit(main())
