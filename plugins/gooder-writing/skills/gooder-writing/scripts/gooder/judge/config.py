"""Every judge number in one place: DESIGN.md "Thresholds", "Judge budget" and "Self-test retries".

The pass rule may still change (a pass relative to a per-preset baseline is untested), so nothing
else in the package hard-codes these.
"""
from __future__ import annotations

from typing import Dict

JUDGE_MODEL = "sonnet"
AUDIT_MODEL = "haiku"
# The probes only check what reaches the model, so they need no judgment and stay on the cheaper model.
PROBE_MODEL = "haiku"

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

CALL_TIMEOUT = 120
AUDIT_TIMEOUT = 300


def max_calls(tier: str) -> int:
    """The judge budget's call cap: every round's judges plus the one replacement."""
    return JUDGES_PER_ROUND[tier] * MAX_ROUNDS + REPLACEMENTS_PER_PIECE
