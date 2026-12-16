"""Shapes of the JSON files scripts share (docs/contracts.md "Shared files") and their defaults."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Literal, TypedDict, cast

from . import paths, store
from .errors import GWError

Register = Literal["casual", "neutral", "formal"]
Audience = Literal["self", "friend", "peer", "superior", "junior", "public", "unknown"]
REGISTERS: tuple[str, ...] = ("casual", "neutral", "formal")
AUDIENCES: tuple[str, ...] = ("self", "friend", "peer", "superior", "junior", "public", "unknown")
LENGTHS: tuple[str, ...] = ("short", "medium", "long")
PROVENANCES: tuple[str, ...] = ("original", "assisted")
POSTURES: tuple[str, ...] = ("ghostwrite", "refine")
TIERS: tuple[str, ...] = ("fast", "standard", "extended")


class Charset(TypedDict):
    banned: list[str]
    warned: list[str]
    exempt_quoted: bool


class JudgeState(TypedDict):
    cli_version: str | None
    result: Literal["pass", "fail", "inconclusive"] | None
    inconclusive_runs: int
    tested_at: str | None
    disallowed_tools: list[str]
    disabled_plugins: list[str]
    agents_md_config_hash: str | None
    rewrite_model: str | None
    error: str | None
    isolated_agents: list[str]
    negative_failed_cli: str | None


def default_judge_state() -> JudgeState:
    return {
        "cli_version": None, "result": None, "inconclusive_runs": 0, "tested_at": None,
        "disallowed_tools": [], "disabled_plugins": [], "agents_md_config_hash": None,
        "rewrite_model": None, "error": None, "isolated_agents": [], "negative_failed_cli": None,
    }


class VoiceSource(TypedDict):
    kind: Literal["preset", "register"]
    id: str


class VersionRef(TypedDict):
    id: str
    n: int
    parent: str | None
    hash: str
    created: str


class LineupSample(TypedDict):
    id: str
    text: str


class Excerpt(TypedDict):
    version: str
    start: int
    end: int


class Lineup(TypedDict):
    human_control: LineupSample
    negative: LineupSample
    excerpt: Excerpt | None


class JudgeCall(TypedDict):
    order: str
    p_ai: dict[str, int]
    valid: bool
    fixes: list[dict[str, str]]


class JudgeRound(TypedDict):
    version: str
    judges: list[JudgeCall]
    gap: float | None


class JudgeLedger(TypedDict):
    calls: int
    replacements: int
    rounds: list[JudgeRound]
    best: str | None
    revision_calls: int


class AuditLedger(TypedDict):
    audits: int
    reaudits: int
    claims: list[dict[str, str]]


class PieceState(TypedDict):
    id: str
    created: str
    posture: str
    genre: str
    register: str
    audience: str
    context_key: str
    primary_preset: str | None
    voice_source: VoiceSource | None
    low_confidence: bool
    named_file: str | None
    tier: str
    d5_ids: list[str]
    versions: list[VersionRef]
    lineup: Lineup | None
    judge: JudgeLedger
    audit: AuditLedger
    range_log: list[dict[str, Any]]
    offers: dict[str, bool]
    input_pasted: bool | None


class FinalRecord(TypedDict):
    path: str
    baseline: str
    source: str
    converts: bool
    register: str
    banned_used: list[str]
    kept_at: str
    learned: bool


class IndexEntry(TypedDict):
    version_id: str
    parent_id: str | None
    piece_id: str
    hash: str
    cell: str
    voice_source: str
    posture: str
    tier: str
    length_target: float | None
    context_key: str
    created: str
    path: str | None
    pruned: bool
    fingerprint: list[str] | None
    kind: Literal["version", "refine-input"]
    final: FinalRecord | None


class Index(TypedDict):
    version: int
    entries: list[IndexEntry]


def load_json_or(profile: Path, rel: str, default: Any) -> Any:
    try:
        return store.read_json(profile, rel)
    except GWError as e:
        if e.code == "not-found":
            return default
        raise


def load_judge_state(profile: Path) -> JudgeState:
    data = load_json_or(profile, paths.JUDGE, None)
    state = default_judge_state()
    if isinstance(data, dict):
        for key in state:
            if key in data:
                state[key] = data[key]  # type: ignore[literal-required]
    return state


def load_charset(profile: Path | None) -> Charset:
    if profile is not None:
        data = load_json_or(profile, paths.CHARSET, None)
        if data is not None:
            return _check_charset(data, paths.CHARSET)
    import json

    template = paths.TEMPLATES_DIR / "charset.json"
    return _check_charset(json.loads(template.read_text(encoding="utf-8")), str(template))


def _check_charset(data: Any, where: str) -> Charset:
    if (not isinstance(data, dict) or not isinstance(data.get("banned"), list)
            or not isinstance(data.get("warned"), list) or not isinstance(data.get("exempt_quoted"), bool)):
        raise GWError("invalid-file", f"{where} must have banned, warned and exempt_quoted")
    return cast(Charset, data)


def load_piece(profile: Path, piece_id: str) -> PieceState:
    return cast(PieceState, store.read_json(profile, f"{paths.DRAFTS}/{piece_id}/state.json"))


def save_piece(profile: Path, piece: PieceState) -> None:
    store.write_json(profile, f"{paths.DRAFTS}/{piece['id']}/state.json", piece)
