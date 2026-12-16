"""judge.sh rewrite: v1's one shared negative control (DESIGN.md "Negative controls", "Stages")."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from .. import frontmatter, paths, store
from ..errors import GWError
from ..formats import load_judge_state
from ..textutil import now
from . import config, data, lineup, prompts, runner, selftest, status


def source_sample(profile: Path, sample_id: Optional[str]) -> data.Sample:
    samples = data.load_samples(profile)
    if sample_id is not None:
        for s in samples:
            if s.id == sample_id:
                if not s.original:
                    raise GWError("refused", f"sample {sample_id} isn't an original")
                return s
        raise GWError("not-found", f"no sample {sample_id}")
    originals = [s for s in samples if s.original and not s.meta.get("refine_only") and s.words > 0]
    if not originals:
        raise GWError("not-found", "the profile has no original samples to build a negative control from")
    return max(originals, key=lambda s: (s.words, s.id))


def run_rewrite(profile: Path, sample_id: Optional[str]) -> Dict[str, Any]:
    data.require_profile(profile)
    version = status.cli_version()
    failed_on = load_judge_state(profile)["negative_failed_cli"]
    if version is not None and failed_on == version:
        raise GWError("refused", f"building the negative control already failed on Claude Code {version}; "
                                 "it gets one attempt per CLI version")
    source = source_sample(profile, sample_id)
    start, end = lineup.pick_excerpt(source.body, config.JUDGE_EXCERPT_WORDS)
    opening = source.body[start:end].strip()
    out: Optional[runner.Outcome] = None
    extra_plugins: list[str] = []
    # A plugin the self-test hadn't disabled yet spoils the call but not the one build attempt:
    # the self-test reruns with it disabled and the rewrite goes again.
    for _ in range(2):
        state, why = selftest.ensure(profile, extra_plugins)
        if state is None:
            raise GWError("self-test-failed", why or "isolated calls can't run")
        out = runner.run(runner.Spec(
            system_prompt=prompts.REWRITE_SYSTEM, schema=prompts.REWRITE_SCHEMA, prompt=prompts.rewrite_prompt(opening),
            model=None, disallowed_tools=state["disallowed_tools"], disabled_plugins=state["disabled_plugins"],
            allowed_agents=state["isolated_agents"]))
        if out.failure != "stray" or not out.stray_plugins or out.problems or out.hook:
            break
        extra_plugins = out.stray_plugins
    assert out is not None
    text = (out.output or {}).get("text") if out.ok else None
    if not isinstance(text, str) or not text.strip():
        if version is not None:
            failed = load_judge_state(profile)
            failed["negative_failed_cli"] = version
            store.write_json(profile, paths.JUDGE, failed)
        raise GWError("claude-failed", f"the rewrite call failed: {out.detail or 'it returned no text'}")
    model = out.model or "unknown"
    meta: Dict[str, frontmatter.Scalar] = {
        "id": data.NEGATIVE_ID, "provenance": "generated", "source_sample": source.id, "model": model,
        "cli_version": version, "built_at": now(),
    }
    store.write_text(profile, data.NEGATIVE_REL, frontmatter.dump(meta, text.strip() + "\n"))
    judge_state = load_judge_state(profile)
    judge_state["rewrite_model"] = model
    judge_state["negative_failed_cli"] = None
    store.write_json(profile, paths.JUDGE, judge_state)
    return {"negative": data.NEGATIVE_ID, "model": model}
