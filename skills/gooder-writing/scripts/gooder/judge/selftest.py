"""The judge isolation self-test (DESIGN.md "Self-test")."""
from __future__ import annotations

import json
import os
import secrets
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .. import paths, store
from ..formats import JudgeState, load_judge_state
from ..settings import agents_md_config_hash
from ..textutil import now
from . import config, prompts, runner, status
from .data import require_profile

PLUGIN_NAME = "gooder-writing"
PLUGIN_ROOT = paths.SKILL_DIR.parent.parent
RULE_FILES = ("CLAUDE.md", "AGENTS.md")

# Worst first: one wrong answer outweighs any error, which outweighs an unconfirmed probe.
_RANK = {"fail": 3, "error": 2, "inconclusive": 1, "pass": 0}


class Verdict:
    def __init__(self) -> None:
        self.result = "pass"
        self.reason: Optional[str] = None

    def worse(self, result: str, reason: str) -> None:
        if _RANK[result] > _RANK[self.result]:
            self.result, self.reason = result, reason


def own_plugin_id(inits: Sequence[Optional[Dict[str, Any]]]) -> str:
    """This plugin's `name@marketplace`: from an init event's plugin whose path is the plugin root,
    else from the install cache's folder layout, else the repo's own marketplace name."""
    root = os.path.realpath(PLUGIN_ROOT)
    for init in inits:
        for p in (init or {}).get("plugins") or []:
            if isinstance(p, dict) and isinstance(p.get("path"), str) and p.get("path") != "builtin":
                if os.path.realpath(str(p["path"]).rstrip("/")) == root and p.get("source"):
                    return str(p["source"])
    if PLUGIN_ROOT.parent.parent.parent.name == "cache":
        return f"{PLUGIN_NAME}@{PLUGIN_ROOT.parent.parent.name}"
    try:
        market = json.loads((PLUGIN_ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        name = market.get("name") if isinstance(market, dict) else None
    except (OSError, ValueError):
        name = None
    return f"{PLUGIN_NAME}@{name or PLUGIN_NAME}"


def _probe_spec(folder: Path, isolated: bool, disallowed: Sequence[str], disabled: Sequence[str]) -> runner.Spec:
    return runner.Spec(system_prompt=prompts.PROBE_SYSTEM, schema=prompts.PROBE_SCHEMA,
                       prompt=prompts.PROBE_QUESTION + "\n", model=config.PROBE_MODEL, isolated=isolated,
                       disallowed_tools=disallowed, disabled_plugins=disabled, cwd=folder)


def _has_token(out: runner.Outcome, token: str) -> bool:
    return token.lower() in json.dumps(out.output or {}, ensure_ascii=False).lower()


def _judge_call_failure(out: runner.Outcome) -> Tuple[str, str]:
    if out.result_failure in ("api", "os"):
        return "error", f"a probe couldn't run: {out.detail}"
    return "inconclusive", f"the CLI rejected a probe call: {out.detail}"


def run_selftest(profile: Path, extra_plugins: Sequence[str] = ()) -> Dict[str, Any]:
    require_profile(profile)
    state = load_judge_state(profile)
    version = status.cli_version()
    disallowed: List[str] = sorted(set(state["disallowed_tools"]))
    disabled: Set[str] = set(state["disabled_plugins"]) | set(extra_plugins)
    if version is None:
        return _record(profile, state, None, "error", f"can't run {paths.claude_bin()} --version",
                       disallowed, sorted(disabled), [])
    verdict = Verdict()
    folders: List[Tuple[Path, str]] = []
    try:
        try:
            for name in RULE_FILES:
                folder = runner.fresh_dir("gw-probe-")
                folders.append((folder, "tok" + secrets.token_hex(5)))
                (folder / name).write_text(prompts.PROBE_RULE.format(token=folders[-1][1]) + "\n",
                                           encoding="utf-8")
        except OSError as e:
            return _record(profile, state, version, "error", f"can't make the probe folders ({e})",
                           disallowed, sorted(disabled), [])

        plain = runner.run_parallel([_probe_spec(f, False, disallowed, sorted(disabled)) for f, _ in folders])
        for out, (_, token) in zip(plain, folders):
            if out.result_failure:
                verdict.worse(*_judge_call_failure(out))
            elif not _has_token(out, token):
                verdict.worse("inconclusive", "an unisolated probe didn't include its token")
        disabled.add(own_plugin_id([o.init for o in plain]))
        if verdict.result == "error":
            return _record(profile, state, version, verdict.result, verdict.reason, disallowed, sorted(disabled), [])

        agents: List[str] = []
        for attempt in (1, 2):
            isolated = runner.run_parallel([_probe_spec(f, True, disallowed, sorted(disabled)) for f, _ in folders])
            strays_tools: Set[str] = set()
            strays_plugins: Set[str] = set()
            agents = sorted({a for o in isolated for a in o.agents})
            for out, (_, token) in zip(isolated, folders):
                if out.problems or out.hook:
                    verdict.worse("fail", f"an isolated probe loaded something it shouldn't: {out.detail}")
                elif out.output is not None and _has_token(out, token):
                    verdict.worse("fail", "an isolated probe followed the folder's instructions file")
                elif out.result_failure:
                    verdict.worse(*_judge_call_failure(out))
                strays_tools.update(out.stray_tools)
                strays_plugins.update(out.stray_plugins)
            if not (strays_tools or strays_plugins):
                break
            if attempt == 2:
                still = sorted(strays_tools | strays_plugins)
                verdict.worse("fail", "still loaded after disabling: " + ", ".join(still))
                break
            disallowed = sorted(set(disallowed) | strays_tools)
            disabled |= strays_plugins
            if verdict.result in ("fail", "error"):
                break
        return _record(profile, state, version, verdict.result, verdict.reason, disallowed, sorted(disabled),
                       agents if verdict.result == "pass" else state["isolated_agents"])
    finally:
        for folder, _ in folders:
            runner.remove_dir(folder)


def _record(profile: Path, state: JudgeState, version: Optional[str], result: str, reason: Optional[str],
            disallowed: List[str], disabled: List[str], agents: List[str]) -> Dict[str, Any]:
    state["disallowed_tools"] = disallowed
    state["disabled_plugins"] = disabled
    state["tested_at"] = now()
    state["error"] = reason
    if result != "error":
        runs = state["inconclusive_runs"]
        same = state["cli_version"] == version and state["result"] == "inconclusive"
        state["inconclusive_runs"] = (runs + 1 if same else 1) if result == "inconclusive" else 0
        state["cli_version"] = version
        state["result"] = result  # type: ignore[typeddict-item]
        state["agents_md_config_hash"] = agents_md_config_hash()
        state["isolated_agents"] = agents
    store.write_json(profile, paths.JUDGE, state)
    return {"result": result, "reason": reason, "disallowed_tools": disallowed, "disabled_plugins": disabled}


def stored(profile: Path) -> Dict[str, Any]:
    state = load_judge_state(profile)
    return {"result": state["result"], "reason": state["error"], "disallowed_tools": state["disallowed_tools"],
            "disabled_plugins": state["disabled_plugins"]}


def selftest(profile: Path, force: bool) -> Dict[str, Any]:
    require_profile(profile)
    if not force and not status.selftest_due(profile):
        return stored(profile)
    return run_selftest(profile)


def ensure(profile: Path, extra_plugins: Sequence[str] = ()) -> Tuple[Optional[JudgeState], Optional[str]]:
    """The judge state for an isolated call, running the self-test first when it's due; None and
    the reason in plain words when isolated calls can't run."""
    if extra_plugins or status.selftest_due(profile):
        ran = run_selftest(profile, extra_plugins)
        if ran["result"] != "pass":
            return None, refusal(ran["result"], ran["reason"])
    state = load_judge_state(profile)
    if state["result"] != "pass":
        return None, refusal(state["result"], state["error"])
    return state, None


def refusal(result: Optional[str], reason: Optional[str]) -> str:
    detail = f" ({reason})" if reason else ""
    if result == "fail":
        return "the judge isolation self-test failed" + detail
    if result == "inconclusive":
        return "the judge isolation self-test couldn't confirm isolation" + detail
    if result == "error":
        return "the judge isolation self-test hit an error" + detail
    return "the judge isolation self-test hasn't run"
