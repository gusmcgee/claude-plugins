"""Every judge number in one place: DESIGN.md "Thresholds", "Judge budget" and "Self-test retries".

The judge model, pass rule and judges per round are expected to change once the owner settles the
judge-signal spike's findings (a Sonnet judge and a pass rule relative to a per-preset baseline are
the likely fix), so nothing else in the package hard-codes them.
"""
from __future__ import annotations

from typing import Dict

JUDGE_MODEL = "haiku"
AUDIT_MODEL = "haiku"
PROBE_MODEL = JUDGE_MODEL

PASS_GAP = 15.0
VALIDITY_MARGIN = 20

JUDGES_PER_ROUND: Dict[str, int] = {"standard": 1, "extended": 2}
MAX_ROUNDS = 2
REPLACEMENTS_PER_PIECE = 1
REVISION_CALLS = 1
FIXES_PER_JUDGE = 3

JUDGE_EXCERPT_WORDS = 800

AUDITS_PER_PIECE = 1
REAUDITS_PER_PIECE = 1
REAUDITS_PER_REVISION = 1
AUDIT_MAX_TURNS = 6

SELF_TEST_RETRIES = 2

CALL_TIMEOUT = 300
AUDIT_TIMEOUT = 600


def max_calls(tier: str) -> int:
    """The judge budget's call cap: every round's judges plus the one replacement."""
    return JUDGES_PER_ROUND[tier] * MAX_ROUNDS + REPLACEMENTS_PER_PIECE
