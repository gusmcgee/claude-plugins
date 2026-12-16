"""One isolated `claude -p` call: command, environment, auth preflight and checks (DESIGN.md "Judge isolation")."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .. import paths
from . import config

ISOLATION_ENV = {"CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "ENABLE_CLAUDEAI_MCP_SERVERS": "false"}
STRUCTURED = "StructuredOutput"
AUDIT_TOOLS = ("Read", "Grep", "Glob")

# Flags whose value is a list. The preflight writes them as --flag=value so the list doesn't
# swallow the `auth` subcommand that follows.
LIST_FLAGS = frozenset({"--tools", "--disallowedTools", "--allowedTools", "--mcp-config", "--add-dir"})

_API_ERROR = re.compile(
    r"API Error|overloaded|rate.?limit|usage limit|quota|credit balance|authenticat|unauthori[sz]ed|"
    r"invalid api key|not logged in|/login|\b(?:401|403|429|500|502|503|529)\b|ECONNREFUSED|ENOTFOUND|"
    r"ETIMEDOUT|EAI_AGAIN|ECONNRESET|EPERM|sandbox|network|fetch failed|getaddrinfo|socket hang up|"
    r"unable to connect",
    re.IGNORECASE)

Flag = Tuple[str, Optional[str]]


class Spec:
    """What one call runs: its flags (without -p), environment changes and init expectations."""

    def __init__(self, *, system_prompt: str, schema: Dict[str, Any], prompt: str,
                 model: Optional[str], disallowed_tools: Sequence[str] = (),
                 disabled_plugins: Sequence[str] = (), isolated: bool = True, tools: str = "",
                 extra: Sequence[Flag] = (), allowed_agents: Optional[Sequence[str]] = None,
                 timeout: int = config.CALL_TIMEOUT, cwd: Optional[Path] = None) -> None:
        self.prompt = prompt
        self.model = model
        self.isolated = isolated
        self.tools = tools
        self.allowed_agents = None if allowed_agents is None else set(allowed_agents)
        self.timeout = timeout
        self.cwd = cwd
        settings: Dict[str, Any] = {"disableAllHooks": True}
        if isolated and disabled_plugins:
            settings["enabledPlugins"] = {name: False for name in sorted(set(disabled_plugins))}
        disallowed = ",".join(["mcp__*", *sorted(set(disallowed_tools) - {STRUCTURED})])
        flags: List[Flag] = []
        if isolated:
            flags.append(("--safe-mode", None))
        flags.append(("--settings", json.dumps(settings, separators=(",", ":"))))
        if model is not None:
            flags.append(("--model", model))
        flags += [
            ("--tools", tools), ("--disallowedTools", disallowed), ("--disable-slash-commands", None),
            ("--strict-mcp-config", None), ("--mcp-config", '{"mcpServers":{}}'),
            ("--system-prompt", system_prompt), ("--no-session-persistence", None),
            ("--output-format", "stream-json"), ("--verbose", None), ("--include-hook-events", None),
            ("--json-schema", json.dumps(schema, separators=(",", ":"))),
        ]
        flags += list(extra)
        self.flags = flags

    def argv(self) -> List[str]:
        out = [paths.claude_bin(), "-p"]
        for flag, value in self.flags:
            out.append(flag)
            if value is not None:
                out.append(value)
        return out

    def preflight_argv(self) -> List[str]:
        out = [paths.claude_bin()]
        for flag, value in self.flags:
            if value is None:
                out.append(flag)
            elif flag in LIST_FLAGS:
                out.append(f"{flag}={value}")
            else:
                out += [flag, value]
        return out + ["auth", "status", "--json"]

    def env(self) -> Dict[str, str]:
        env = dict(os.environ)
        env.update({"ENABLE_CLAUDEAI_MCP_SERVERS": "false"})
        if self.isolated:
            env.update(ISOLATION_ENV)
        else:
            env.pop("CLAUDE_CODE_DISABLE_CLAUDE_MDS", None)
        return env

    def expected_tools(self) -> set[str]:
        return {STRUCTURED, *(t for t in self.tools.split(",") if t)}


class Outcome:
    """A call's result. `failure` is None for a usable result, else one of: cli (the CLI rejected
    the call or ran badly), api (an API or network error), init, hook, result, stray (a tool or
    plugin the isolation should have removed)."""

    def __init__(self) -> None:
        self.failure: Optional[str] = None
        self.detail = ""
        self.init: Optional[Dict[str, Any]] = None
        self.output: Optional[Dict[str, Any]] = None
        self.stray_tools: List[str] = []
        self.stray_plugins: List[str] = []
        self.problems: List[str] = []
        self.hook = False
        self.result_failure: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.failure is None

    @property
    def model(self) -> Optional[str]:
        model = self.init.get("model") if self.init else None
        return model if isinstance(model, str) else None

    @property
    def agents(self) -> List[str]:
        agents = self.init.get("agents") if self.init else None
        return [a for a in agents if isinstance(a, str)] if isinstance(agents, list) else []

    def fail(self, kind: str, detail: str) -> "Outcome":
        if self.failure is None:
            self.failure, self.detail = kind, detail
        return self

    def fail_result(self, kind: str, detail: str) -> "Outcome":
        """A failure of the call itself (cli, api or result), kept apart from what the init and
        hook checks found, which the self-test weighs differently."""
        self.result_failure = kind
        if self.failure is None:
            self.detail = detail
        return self.fail(kind, detail)


_preflight_cache: Dict[Tuple[str, ...], bool] = {}
_preflight_lock = threading.Lock()


def unset_key(spec: Spec, env: Dict[str, str], cwd: Path) -> bool:
    """Whether to drop ANTHROPIC_API_KEY for this call: only for a subscription login.

    Under -p a set key outranks the person's login, so `claude auth status --json` runs with the
    key unset and the call's own flags in front, and the key stays unset only when the login is
    claude.ai, or an OAuth token with no gateway token set.
    """
    if not env.get("ANTHROPIC_API_KEY"):
        return False
    argv = spec.preflight_argv()
    key = (*argv, "isolated" if spec.isolated else "plain")
    with _preflight_lock:
        if key in _preflight_cache:
            return _preflight_cache[key]
    probe_env = {k: v for k, v in env.items() if k != "ANTHROPIC_API_KEY"}
    try:
        proc = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=cwd,
                              env=probe_env, timeout=60)
        status = json.loads(proc.stdout) if proc.returncode == 0 else {}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        status = {}
    method = status.get("authMethod") if isinstance(status, dict) else None
    drop = method == "claude.ai" or (method == "oauth_token" and not env.get("ANTHROPIC_AUTH_TOKEN"))
    with _preflight_lock:
        _preflight_cache[key] = drop
    return drop


def call_root() -> Optional[str]:
    """Where each call's fresh folder goes. Claude Code skips project files under its own session
    temp even unisolated, which would hide a leak, so a TMPDIR inside it is passed over for /tmp."""
    base = os.environ.get("TMPDIR")
    if base and any(re.fullmatch(r"claude-\d+", part) for part in Path(base).parts):
        return "/tmp" if os.path.isdir("/tmp") else None
    return base or None


def fresh_dir(prefix: str = "gw-call-") -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix, dir=call_root()))


def run(spec: Spec) -> Outcome:
    """Run one call from its own fresh folder (spec.cwd if the caller made one) and check it."""
    own = spec.cwd is None
    cwd = fresh_dir() if spec.cwd is None else spec.cwd
    try:
        env = spec.env()
        if unset_key(spec, env, cwd):
            env.pop("ANTHROPIC_API_KEY", None)
        try:
            proc = subprocess.run(spec.argv(), input=spec.prompt, capture_output=True, text=True, cwd=cwd,
                                  env=env, timeout=spec.timeout)
        except FileNotFoundError:
            return Outcome().fail_result("cli", f"can't run {paths.claude_bin()}")
        except subprocess.TimeoutExpired:
            return Outcome().fail_result("api", f"the call timed out after {spec.timeout} seconds")
        return check(spec, proc.stdout, proc.stderr, proc.returncode)
    finally:
        if own:
            shutil.rmtree(cwd, ignore_errors=True)


def run_parallel(specs: Sequence[Spec]) -> List[Outcome]:
    """Run the calls of one round at once; results come back in the order given."""
    results: List[Optional[Outcome]] = [None] * len(specs)

    def work(i: int) -> None:
        try:
            results[i] = run(specs[i])
        except Exception as e:  # a thread must never take the round down with it
            results[i] = Outcome().fail_result("cli", f"call failed: {e}")

    threads = [threading.Thread(target=work, args=(i,)) for i in range(len(specs))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return [r if r is not None else Outcome().fail_result("cli", "call didn't finish") for r in results]


def parse_events(stdout: str) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def is_hook_event(event: Dict[str, Any]) -> bool:
    return any("hook" in str(event.get(k, "")).lower() for k in ("type", "subtype"))


def check(spec: Spec, stdout: str, stderr: str, code: int) -> Outcome:
    out = Outcome()
    events = parse_events(stdout)
    out.init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), None)
    result = next((e for e in reversed(events) if e.get("type") == "result"), None)
    if result is None:
        text = (stderr or stdout).strip()[:300]
        return out.fail_result("api" if _API_ERROR.search(text) else "cli", text or f"claude exited with {code}")
    if out.init is None:
        return out.fail_result("cli", "the call printed no init event")
    if spec.isolated:
        check_init(spec, out)
        hooks = [e for e in events if is_hook_event(e)]
        if hooks:
            out.hook = True
            out.fail("hook", f"a hook ran ({hooks[0].get('subtype') or hooks[0].get('type')})")
    if result.get("subtype") != "success" or result.get("is_error") is not False:
        text = str(result.get("result") or result.get("subtype") or "")[:300]
        if result.get("is_error") and (_API_ERROR.search(text) or result.get("api_error_status")):
            return out.fail_result("api", text)
        return out.fail_result("result", f"the call ended with {result.get('subtype')}: {text}".strip())
    output = result.get("structured_output")
    if not isinstance(output, dict):
        return out.fail_result("result", "the call returned no structured_output")
    out.output = output
    return out


def check_init(spec: Spec, out: Outcome) -> None:
    init = out.init or {}
    tools = [t for t in init.get("tools") or [] if isinstance(t, str)]
    out.stray_tools = sorted(set(tools) - spec.expected_tools())
    plugins = init.get("plugins") or []
    out.stray_plugins = sorted({str(p.get("source") or p.get("name")) for p in plugins
                                if isinstance(p, dict) and p.get("path") != "builtin"})
    if init.get("mcp_servers"):
        out.problems.append("MCP servers loaded")
    if init.get("skills"):
        out.problems.append("skills loaded")
    commands = [c for c in init.get("slash_commands") or [] if isinstance(c, str)]
    skill_commands = [c for c in commands if is_skill_command(c)]
    if skill_commands:
        out.problems.append("skill commands: " + ", ".join(skill_commands))
    if "memory_paths" in init:
        out.problems.append("memory loaded")
    if spec.model is not None and spec.model.lower() not in str(init.get("model", "")).lower():
        out.problems.append(f"model {init.get('model')!r} isn't {spec.model}")
    if spec.allowed_agents is not None:
        custom = sorted(set(out.agents) - spec.allowed_agents)
        if custom:
            out.problems.append("custom agents: " + ", ".join(custom))
    if out.problems:
        out.fail("init", "; ".join(out.problems))
    elif out.stray_tools or out.stray_plugins:
        out.fail("stray", "; ".join(
            [f"tools: {', '.join(out.stray_tools)}"] * bool(out.stray_tools)
            + [f"plugins: {', '.join(out.stray_plugins)}"] * bool(out.stray_plugins)))


def is_skill_command(name: str) -> bool:
    """Built-in commands may appear in slash_commands; plugin-namespaced names, this skill and the
    person's own skills may not."""
    bare = name.lstrip("/")
    return ":" in bare or bare == "gooder-writing" or bare in user_skill_names()


def user_skill_names() -> set[str]:
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    skills = Path(base) / "skills"
    try:
        return {p.name for p in skills.iterdir() if p.is_dir()}
    except OSError:
        return set()
