"""judge.sh audit: the isolated source auditor and its batched re-audits (DESIGN.md "Verify")."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, cast

from .. import structured
from ..errors import GWError
from ..formats import PieceState, load_piece, save_piece
from . import config, data, prompts, runner, selftest

SUPPORTED = ("yes", "no", "partial")


def load_claims(path: Path) -> List[str]:
    try:
        raw = structured.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise GWError("invalid-file", f"can't read claims from {path}: {e}") from None
    if not isinstance(raw, list):
        raise GWError("invalid-file", "the claims file must be a JSON list of claims")
    claims: List[str] = []
    for i, item in enumerate(raw):
        claim = item.get("claim") if isinstance(item, dict) else item
        if not isinstance(claim, str) or not claim.strip():
            raise GWError("invalid-file", f"claim {i} must be a string or an object with a claim")
        claims.append(claim.strip())
    if not claims:
        raise GWError("invalid-file", "the claims file lists no claims")
    return claims


def ledger(piece: PieceState) -> Dict[str, Any]:
    audit = cast(Dict[str, Any], piece["audit"])
    audit.setdefault("reaudit_log", [])
    return audit


def reaudits_left(piece: PieceState, version_id: str, revision: bool) -> int:
    log = ledger(piece)["reaudit_log"]
    if revision:
        used = sum(1 for e in log if e.get("revision") and e.get("version") == version_id)
        return max(0, config.REAUDITS_PER_REVISION - used)
    used = sum(1 for e in log if not e.get("revision"))
    return max(0, config.REAUDITS_PER_PIECE - used)


def answer(status: str, claims: List[Dict[str, str]], left: int, reason: Optional[str]) -> Dict[str, Any]:
    return {"status": status, "claims": claims, "reaudits_left": left, "reason": reason}


def read_claims(out: runner.Outcome) -> Optional[List[Dict[str, str]]]:
    entries = (out.output or {}).get("claims")
    if not isinstance(entries, list):
        return None
    claims: List[Dict[str, str]] = []
    for e in entries:
        if not isinstance(e, dict) or e.get("supported") not in SUPPORTED or not isinstance(e.get("claim"), str):
            return None
        claims.append({"claim": e["claim"], "source": str(e.get("source") or ""),
                       "supported": e["supported"], "note": str(e.get("note") or "")})
    return claims


def merge(old: List[Dict[str, str]], new: List[Dict[str, str]]) -> List[Dict[str, str]]:
    by_claim = {c["claim"]: c for c in new}
    merged = [by_claim.pop(c["claim"], c) for c in old]
    return merged + [c for c in new if c["claim"] in by_claim]


def count(audit: Dict[str, Any], reaudit: bool, version_id: str, revision: bool, step: int) -> None:
    """Book (or, for a call that never ran, refund) one audit call before it starts, so a killed
    run still counts what it spent."""
    if not reaudit:
        audit["audits"] += step
        return
    audit["reaudits"] += step
    entry = {"version": version_id, "revision": revision}
    if step > 0:
        audit["reaudit_log"].append(entry)
    elif entry in audit["reaudit_log"]:
        audit["reaudit_log"].reverse()
        audit["reaudit_log"].remove(entry)
        audit["reaudit_log"].reverse()


def run_audit(profile: Path, piece_id: str, version_id: str, claims_file: Optional[Path],
              revision: bool = False) -> Dict[str, Any]:
    data.require_profile(profile)
    piece = load_piece(profile, piece_id)
    text = data.version_text(profile, piece, version_id)
    audit = ledger(piece)
    reaudit = claims_file is not None
    claims = load_claims(claims_file) if claims_file is not None else None
    left = reaudits_left(piece, version_id, revision)
    if reaudit and left <= 0:
        return answer("unaudited", [], 0, "the re-audit budget for this piece is spent")
    if not reaudit and audit["audits"] >= config.AUDITS_PER_PIECE:
        return answer("unaudited", [], left, "this piece has had its audit")
    sources = data.sources_dir(profile, piece_id)
    if not sources.is_dir() or not any(p.is_file() for p in sources.rglob("*")):
        return answer("unaudited", [], left, "the piece has no sources to check against")

    state, why = selftest.ensure(profile)
    if state is None:
        return answer("unaudited", [], left, why)

    try:
        folder = runner.fresh_dir("gw-audit-")
    except OSError as e:
        return answer("unaudited", [], left, f"can't make the audit folder ({e})")
    try:
        try:
            (folder / "draft.md").write_text(text, encoding="utf-8")
            shutil.copytree(sources, folder / "sources")
        except OSError as e:
            return answer("unaudited", [], left, f"can't copy the draft and sources for the audit ({e})")
        spec = runner.Spec(system_prompt=prompts.AUDIT_SYSTEM, schema=prompts.AUDIT_SCHEMA,
                           prompt=prompts.audit_prompt(claims), model=config.AUDIT_MODEL,
                           tools=",".join(runner.AUDIT_TOOLS), disallowed_tools=state["disallowed_tools"],
                           disabled_plugins=state["disabled_plugins"], allowed_agents=state["isolated_agents"],
                           extra=[("--restricted", None), ("--max-turns", str(config.AUDIT_MAX_TURNS))],
                           timeout=config.AUDIT_TIMEOUT, cwd=folder)
        count(audit, reaudit, version_id, revision, 1)
        save_piece(profile, piece)
        out = runner.run(spec)
    finally:
        runner.remove_dir(folder)
    if out.result_failure == "os":
        count(audit, reaudit, version_id, revision, -1)
        save_piece(profile, piece)
        return answer("unaudited", [], reaudits_left(piece, version_id, revision), out.detail)

    found = read_claims(out) if out.ok else None
    if found is not None:
        audit["claims"] = merge(audit["claims"], found) if reaudit else found
    save_piece(profile, piece)
    if out.stray_plugins:
        selftest.ensure(profile, out.stray_plugins)
    left = reaudits_left(piece, version_id, revision)
    if found is None:
        reason = out.detail if not out.ok else "the auditor's answer didn't list claims"
        return answer("unaudited", [], left, f"the audit call failed: {reason}")
    return answer("audited", found, left, None)
